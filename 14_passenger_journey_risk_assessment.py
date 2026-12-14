
from pathlib import Path
from collections import defaultdict
import json

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


print("PASSENGER JOURNEY RISK ASSESSMENT")
print("=" * 70)


# 1. Research folders

root = Path(__file__).resolve().parent

folder = root / "PROCESSED_DATASETS"
results = root / "RESULTS"
figures = root / "FIGURES"
raw = root / "DATASETS"

results.mkdir(exist_ok=True)
figures.mkdir(exist_ok=True)


# 2. Load frozen model registry

with open(
    results / "ml_model_registry.json",
    encoding="utf-8"
) as file:

    registry = json.load(file)

primary_model = registry["best_validation_model"]

threshold = float(
    registry["models"][primary_model]["threshold"]
)

print("\nPRIMARY MODEL")
print(primary_model)

print("Frozen classification threshold:", threshold)


# 3. Load saved predictions

validation = pd.read_parquet(
    results / "ml_validation_predictions.parquet"
)

test = pd.read_parquet(
    results / "ml_test_predictions.parquet"
)

validation = validation.loc[
    validation["model_name"] == primary_model
].copy()

test = test.loc[
    test["model_name"] == primary_model
].copy().reset_index(drop=True)

assert len(validation) == 9022
assert len(test) == 10468

keys = [
    "eva",
    "arrival_event_id",
    "departure_event_id"
]

assert not validation.duplicated(keys).any()
assert not test.duplicated(keys).any()

for data in [validation, test]:

    assert data["actual_proxy_label"].isin([0, 1]).all()

    assert data["risk_score"].between(0, 1).all()

    expected = (
        data["risk_score"] >= threshold
    ).astype(int)

    assert expected.eq(data["predicted_label"]).all()

print("\nPREDICTION DATA VERIFIED")
print("Validation connections:", len(validation))
print("Test connections:", len(test))


# 4. Define validation-based risk categories

below_threshold = validation.loc[
    validation["risk_score"] < threshold,
    "risk_score"
]

assert len(below_threshold) > 0

low_boundary = float(
    below_threshold.median()
)

risk_order = [
    "Low",
    "Medium",
    "High"
]

def classify_risk(scores):

    return np.select(
        [
            scores < low_boundary,
            scores < threshold
        ],
        [
            "Low",
            "Medium"
        ],
        default="High"
    )

validation["risk_category"] = classify_risk(
    validation["risk_score"]
)

test["risk_category"] = classify_risk(
    test["risk_score"]
)

print("\nVALIDATION-DEFINED RISK BOUNDARIES")
print("Low risk below:", low_boundary)
print("High risk from:", threshold)


# 5. Risk category statistics

def risk_summary(data, partition):

    table = data.groupby(
        "risk_category"
    ).agg(

        connections=(
            "actual_proxy_label", "size"
        ),

        missed_connections=(
            "actual_proxy_label", "sum"
        ),

        mean_risk_score=(
            "risk_score", "mean"
        )
    ).reindex(risk_order)

    table["connections"] = (
        table["connections"].fillna(0).astype(int)
    )

    table["missed_connections"] = (
        table["missed_connections"]
        .fillna(0).astype(int)
    )

    table["observed_missed_percentage"] = (

        100 * table["missed_connections"]

        / table["connections"].replace(0, np.nan)
    )

    table["connection_percentage"] = (
        100 * table["connections"] / len(data)
    )

    table["partition"] = partition

    return table.reset_index()


risk_table = pd.concat(
    [
        risk_summary(validation, "validation"),
        risk_summary(test, "test")
    ],
    ignore_index=True
)

print("\nCONNECTION RISK CLASSIFICATION")

print(
    risk_table.round(4).to_string(index=False)
)

risk_table.to_csv(
    results / "journey_risk_categories.csv",
    index=False
)


# 6. Station-wise risk assessment

test["high_risk_flag"] = (
    test["risk_category"] == "High"
).astype(int)

station_risk = test.groupby(
    "station_name"
).agg(

    connections=(
        "actual_proxy_label", "size"
    ),

    observed_missed_connections=(
        "actual_proxy_label", "sum"
    ),

    high_risk_connections=(
        "high_risk_flag", "sum"
    ),

    mean_risk_score=(
        "risk_score", "mean"
    )
).reset_index()

station_risk["observed_missed_percentage"] = (

    100 * station_risk["observed_missed_connections"]

    / station_risk["connections"]
)

station_risk["high_risk_percentage"] = (

    100 * station_risk["high_risk_connections"]

    / station_risk["connections"]
)

print("\nSTATION-LEVEL JOURNEY RISK")

print(
    station_risk.round(4).to_string(index=False)
)

station_risk.to_csv(
    results / "journey_station_risk.csv",
    index=False
)


# 7. Scheduled transfer buffer analysis

test["arrival_planned_time"] = pd.to_datetime(
    test["arrival_planned_time"]
)

test["departure_planned_time"] = pd.to_datetime(
    test["departure_planned_time"]
)

test["transfer_minutes"] = (

    test["departure_planned_time"]

    - test["arrival_planned_time"]

).dt.total_seconds() / 60

assert test["transfer_minutes"].notna().all()

assert (test["transfer_minutes"] >= 5).all()

MIN_TRANSFER = 5

test["available_slack_minutes"] = (
    test["transfer_minutes"] - MIN_TRANSFER
)

test["transfer_group"] = pd.cut(

    test["transfer_minutes"],

    bins=[0, 10, 15, 20, 30, 60, np.inf],

    labels=[
        "5-10 min",
        ">10-15 min",
        ">15-20 min",
        ">20-30 min",
        ">30-60 min",
        ">60 min"
    ],

    include_lowest=True
)

buffer_risk = test.groupby(
    "transfer_group",
    observed=True
).agg(

    connections=(
        "actual_proxy_label", "size"
    ),

    missed_connections=(
        "actual_proxy_label", "sum"
    ),

    mean_risk_score=(
        "risk_score", "mean"
    )
).reset_index()

buffer_risk["missed_percentage"] = (

    100 * buffer_risk["missed_connections"]

    / buffer_risk["connections"]
)

print("\nTRANSFER BUFFER RISK")

print(
    buffer_risk.round(4).to_string(index=False)
)

buffer_risk.to_csv(
    results / "journey_transfer_buffer_risk.csv",
    index=False
)


# 8. Simulate small arrival delays
#
# Assumptions:
# Incoming train arrives late by d minutes.
# Outgoing train departs on schedule.
# Minimum required transfer time is five minutes.
# No ML model is retrained.

delay_scenarios = [
    0, 1, 2, 3, 4, 5,
    10, 15, 30
]

scenario_records = []

for delay in delay_scenarios:

    remaining = (
        test["transfer_minutes"] - delay
    )

    missed = remaining < MIN_TRANSFER

    scenario_records.append({

        "arrival_delay_minutes": delay,

        "connections": len(test),

        "simulated_missed_connections":
            int(missed.sum()),

        "simulated_feasible_connections":
            int((~missed).sum()),

        "simulated_missed_percentage":
            100 * missed.mean(),

        "minimum_transfer_minutes":
            MIN_TRANSFER
    })

scenario_table = pd.DataFrame(
    scenario_records
)

print("\nSMALL-DELAY SIMULATION")

print(
    scenario_table.round(4).to_string(index=False)
)

scenario_table.to_csv(
    results / "journey_delay_scenarios.csv",
    index=False
)


# 9. Station-specific delay simulations

station_scenarios = []

for station, subset in test.groupby(
    "station_name"
):

    for delay in delay_scenarios:

        missed = (

            subset["transfer_minutes"] - delay

            < MIN_TRANSFER
        )

        station_scenarios.append({

            "station_name": station,

            "arrival_delay_minutes": delay,

            "connections": len(subset),

            "simulated_missed_connections":
                int(missed.sum()),

            "simulated_missed_percentage":
                100 * missed.mean()
        })

station_scenarios = pd.DataFrame(
    station_scenarios
)

station_scenarios.to_csv(
    results / "journey_station_delay_scenarios.csv",
    index=False
)


# 10. Identify the original planned timetable
#
# Select by verified schema rather than filename.

required_columns = [

    "id",
    "eva",
    "train_type",
    "departure_planned_time",
    "departure_planned_path",
    "departure_line_number"
]

planned_files = []

for path in raw.rglob("*.parquet"):

    schema = set(
        pq.ParquetFile(path).schema_arrow.names
    )

    if (

        set(required_columns).issubset(schema)

        and "departure_change_time" not in schema
    ):

        planned_files.append(path)

print("\nPLANNED TIMETABLE FILES")

for path in planned_files:

    print(path.name)

assert len(planned_files) == 1, (
    "Expected one original planned timetable. "
    "Check the DATASETS folder."
)


# 11. Normalise identifiers and route signatures

def normalise_eva(value):

    if pd.isna(value):

        return ""

    text = str(value).strip()

    if text.endswith(".0"):

        text = text[:-2]

    return text.lstrip("0")


def normalise_text(value):

    if pd.isna(value):

        return ""

    return str(value).strip()


def route_signature(value):

    if isinstance(
        value, (list, tuple, np.ndarray)
    ):

        return tuple(

            str(stop).strip()

            for stop in value

            if not pd.isna(stop)
            and str(stop).strip()
        )

    if isinstance(value, str):

        value = value.strip()

        if value in ["", "[]", "None", "nan"]:

            return ()

        return (value,)

    return ()


pilot_stations = set(
    test["eva"].map(normalise_eva)
)

regional_types = {
    "S", "RE", "RB", "NWB",
    "ME", "erx", "WFB", "ENO"
}


# 12. Extract comparable regional departures

route_records = []

parquet = pq.ParquetFile(
    planned_files[0]
)

for batch in parquet.iter_batches(

    batch_size=100000,

    columns=required_columns
):

    frame = batch.to_pandas()

    frame["station_key"] = frame["eva"].map(
        normalise_eva
    )

    frame = frame.loc[

        frame["station_key"].isin(pilot_stations)

        & frame["train_type"].isin(regional_types)

        & frame["departure_planned_time"].notna()

        & frame["id"].notna()
    ].copy()

    for row in frame.itertuples(index=False):

        path_signature = route_signature(
            row.departure_planned_path
        )

        line = normalise_text(
            row.departure_line_number
        )

        if not path_signature or not line:

            continue

        route_records.append({

            "station_key": row.station_key,

            "event_id": str(row.id).strip(),

            "departure_time": pd.Timestamp(
                row.departure_planned_time
            ),

            "train_type": row.train_type,

            "line": line,

            "route_signature": path_signature
        })

routes = pd.DataFrame(

    route_records,

    columns=[
        "station_key",
        "event_id",
        "departure_time",
        "train_type",
        "line",
        "route_signature"
    ]

).drop_duplicates()

print("\nROUTE COVERAGE BEFORE AMBIGUITY CHECK")

print("Regional departure records:", len(routes))


# 13. Remove ambiguous event schedules

event_keys = [
    "station_key",
    "event_id"
]

ambiguous = routes.duplicated(

    event_keys,

    keep=False
)

print(
    "Ambiguous departure records excluded:",
    int(ambiguous.sum())
)

routes = routes.loc[
    ~ambiguous
].copy()


# 14. Construct comparable departure groups
#
# Same station, train category, line and
# recorded planned path signature.
#
# Retrospective timetable analysis only.

event_lookup = {}

service_groups = defaultdict(list)

for row in routes.itertuples(index=False):

    group_key = (

        row.station_key,

        row.train_type,

        row.line,

        row.route_signature
    )

    event_lookup[

        (
            row.station_key,
            row.event_id
        )

    ] = (
        group_key,
        row.departure_time
    )

    service_groups[group_key].append(

        (
            row.departure_time.value,
            row.event_id
        )
    )

service_times = {}
service_ids = {}

for group, departures in service_groups.items():

    departures.sort()

    service_times[group] = np.array(

        [item[0] for item in departures],

        dtype=np.int64
    )

    service_ids[group] = [
        item[1] for item in departures
    ]

print(
    "Comparable service groups:",
    len(service_groups)
)


# 15. Find alternative scheduled departures
#
# Maximum search horizon: 180 minutes.
# No claim that an alternative actually operated.
# Missing alternatives remain missing.

MAX_WAIT = 180

def find_alternative(
    group,
    original_time,
    original_id,
    ready_time
):

    earliest = max(

        original_time.value + 1,

        ready_time.value
    )

    times = service_times[group]

    ids = service_ids[group]

    position = np.searchsorted(

        times,
        earliest,
        side="left"
    )

    while position < len(times):

        if ids[position] != original_id:

            wait = (

                times[position]

                - original_time.value

            ) / 60_000_000_000

            if wait > MAX_WAIT:

                return np.nan

            return float(wait)

        position += 1

    return np.nan


# 16. Match test connections to timetable

test["route_identified"] = False

test["next_comparable_departure_gap_minutes"] = np.nan

matched_groups = {}

for i, row in test.iterrows():

    station = normalise_eva(row["eva"])

    event_id = str(
        row["departure_event_id"]
    ).strip()

    event_key = (
        station,
        event_id
    )

    if event_key not in event_lookup:

        continue

    group, timetable_time = event_lookup[
        event_key
    ]

    original_time = row["departure_planned_time"]

    if timetable_time != original_time:

        continue

    test.at[i, "route_identified"] = True

    matched_groups[i] = group

    gap = find_alternative(

        group,

        original_time,

        event_id,

        original_time
    )

    test.at[
        i,
        "next_comparable_departure_gap_minutes"
    ] = gap


# 17. Downstream consequence coverage

gap_column = (
    "next_comparable_departure_gap_minutes"
)

test["alternative_identified"] = (
    test[gap_column].notna()
)

missed_test = test.loc[
    test["actual_proxy_label"] == 1
].copy()

identified_missed = missed_test.loc[
    missed_test["alternative_identified"]
].copy()

print("\nALTERNATIVE SERVICE COVERAGE")

print(
    "Test connections:",
    len(test)
)

print(
    "Route signatures identified:",
    int(test["route_identified"].sum())
)

print(
    "Comparable later departures identified:",
    int(test["alternative_identified"].sum())
)

print(
    "Potentially missed test connections:",
    len(missed_test)
)

print(
    "Missed connections with alternatives:",
    len(identified_missed)
)

print(
    "Missed connections without identified alternatives:",
    len(missed_test) - len(identified_missed)
)

print("\nCONDITIONAL SCHEDULED DEPARTURE GAP")

print(
    identified_missed[gap_column]
    .describe()
    .round(4)
)

coverage = pd.DataFrame([{

    "test_connections": len(test),

    "route_identified":
        int(test["route_identified"].sum()),

    "alternative_identified":
        int(test["alternative_identified"].sum()),

    "missed_proxy_connections":
        len(missed_test),

    "missed_with_alternative":
        len(identified_missed),

    "missed_without_alternative":
        len(missed_test) - len(identified_missed),

    "mean_departure_gap_minutes":
        identified_missed[gap_column].mean(),

    "median_departure_gap_minutes":
        identified_missed[gap_column].median()
}])

coverage.to_csv(

    results / "journey_alternative_coverage.csv",

    index=False
)


# 18. Downstream impact of simulated small delays
#
# A replacement departure must occur after
# simulated arrival plus five transfer minutes.

impact_records = []

for delay in [1, 2, 3, 4, 5, 10, 15, 30]:

    vulnerable = test.loc[

        test["transfer_minutes"] - delay

        < MIN_TRANSFER
    ]

    for i, row in vulnerable.iterrows():

        extra_wait = np.nan

        if i in matched_groups:

            ready_time = (

                row["arrival_planned_time"]

                + pd.Timedelta(
                    minutes=delay + MIN_TRANSFER
                )
            )

            extra_wait = find_alternative(

                matched_groups[i],

                row["departure_planned_time"],

                str(row["departure_event_id"]).strip(),

                ready_time
            )

        impact_records.append({

            "eva": row["eva"],

            "station_name": row["station_name"],

            "arrival_event_id":
                row["arrival_event_id"],

            "departure_event_id":
                row["departure_event_id"],

            "simulated_arrival_delay": delay,

            "scheduled_transfer_minutes":
                row["transfer_minutes"],

            "risk_category":
                row["risk_category"],

            "risk_score":
                row["risk_score"],

            "route_identified":
                i in matched_groups,

            "additional_scheduled_wait_minutes":
                extra_wait
        })

impact_columns = [

    "eva",
    "station_name",
    "arrival_event_id",
    "departure_event_id",
    "simulated_arrival_delay",
    "scheduled_transfer_minutes",
    "risk_category",
    "risk_score",
    "route_identified",
    "additional_scheduled_wait_minutes"
]

impact = pd.DataFrame(

    impact_records,

    columns=impact_columns
)

impact["alternative_found"] = (

    impact["additional_scheduled_wait_minutes"]

    .notna()
)

impact.to_parquet(

    results / "journey_simulated_impacts.parquet",

    index=False
)

impact_summary = impact.groupby(

    "simulated_arrival_delay"

).agg(

    simulated_missed_connections=(
        "departure_event_id", "size"
    ),

    alternatives_identified=(
        "alternative_found", "sum"
    ),

    mean_extra_wait_minutes=(
        "additional_scheduled_wait_minutes", "mean"
    ),

    median_extra_wait_minutes=(
        "additional_scheduled_wait_minutes", "median"
    ),

    maximum_extra_wait_minutes=(
        "additional_scheduled_wait_minutes", "max"
    )

).reset_index()

impact_summary["alternatives_not_identified"] = (

    impact_summary["simulated_missed_connections"]

    - impact_summary["alternatives_identified"]
)

impact_summary["alternative_coverage_percentage"] = (

    100 * impact_summary["alternatives_identified"]

    / impact_summary["simulated_missed_connections"]
)

print("\nSIMULATED DOWNSTREAM JOURNEY IMPACT")

print(
    impact_summary.round(4).to_string(index=False)
)

impact_summary.to_csv(

    results / "journey_downstream_impact_summary.csv",

    index=False
)


# 19. Station-level alternative coverage

alternative_station = test.groupby(

    "station_name"

).agg(

    connections=(
        "actual_proxy_label", "size"
    ),

    route_identified=(
        "route_identified", "sum"
    ),

    alternatives_identified=(
        "alternative_identified", "sum"
    ),

    median_departure_gap_minutes=(
        gap_column, "median"
    )

).reset_index()

alternative_station["coverage_percentage"] = (

    100 * alternative_station["alternatives_identified"]

    / alternative_station["connections"]
)

print("\nSTATION ALTERNATIVE SERVICE COVERAGE")

print(

    alternative_station.round(4)

    .to_string(index=False)
)

alternative_station.to_csv(

    results / "journey_station_alternatives.csv",

    index=False
)


# 20. Save connection-level assessment

test.to_parquet(

    results / "passenger_journey_risk_assessment.parquet",

    index=False
)


# 21. Figure helper

figure_count = 0

def save_figure(fig, filename):

    global figure_count

    fig.tight_layout()

    fig.savefig(

        figures / filename,

        dpi=300,

        bbox_inches="tight"
    )

    plt.close(fig)

    figure_count += 1

    print("Figure saved:", filename)


# 22. Figure 1: Risk category outcomes

test_risk = risk_table.loc[
    risk_table["partition"] == "test"
]

fig, ax = plt.subplots(figsize=(9, 6))

ax.bar(

    test_risk["risk_category"],

    test_risk["observed_missed_percentage"],

    color=["#287D61", "#D5A042", "#B95B50"]
)

ax.set_ylabel("Observed proxy missed connections (%)")

ax.set_xlabel("Validation-defined risk category")

ax.set_title(
    "Missed-Connection Outcomes by Risk Category"
)

save_figure(

    fig,

    "14_01_risk_categories.png"
)


# 23. Figure 2: Station-level risk

fig, ax = plt.subplots(figsize=(10, 6))

station_risk.set_index(

    "station_name"

)[[

    "observed_missed_percentage",

    "high_risk_percentage"

]].rename(columns={

    "observed_missed_percentage":
        "Observed missed proxies",

    "high_risk_percentage":
        "High-risk classifications"

}).plot(

    kind="bar",

    ax=ax
)

ax.set_ylabel("Connections (%)")

ax.set_xlabel("Pilot station")

ax.set_title("Station-Level Connection Risk")

ax.tick_params(axis="x", rotation=10)

save_figure(

    fig,

    "14_02_station_journey_risk.png"
)


# 24. Figure 3: Transfer buffer vulnerability

fig, ax = plt.subplots(figsize=(10, 6))

ax.bar(

    buffer_risk["transfer_group"].astype(str),

    buffer_risk["missed_percentage"],

    color="#527BA5"
)

ax.set_ylabel("Observed missed proxies (%)")

ax.set_xlabel("Scheduled transfer time")

ax.set_title(
    "Scheduled Transfer Time and Connection Risk"
)

save_figure(

    fig,

    "14_03_transfer_buffer_risk.png"
)


# 25. Figure 4: Small-delay impact

fig, ax = plt.subplots(figsize=(10, 6))

ax.plot(

    scenario_table["arrival_delay_minutes"],

    scenario_table["simulated_missed_percentage"],

    marker="o",

    color="#B95B50"
)

ax.axvspan(

    1, 5,

    alpha=0.15,

    color="#D5A042",

    label="Small-delay interval"
)

ax.set_xlabel("Simulated arrival delay (minutes)")

ax.set_ylabel("Simulated missed connections (%)")

ax.set_title(
    "Connection Vulnerability under Arrival Delays"
)

ax.legend()

ax.grid(alpha=0.2)

save_figure(

    fig,

    "14_04_small_delay_impact.png"
)


# 26. Figure 5: Station delay sensitivity

fig, ax = plt.subplots(figsize=(10, 6))

for station, subset in station_scenarios.groupby(

    "station_name"
):

    ax.plot(

        subset["arrival_delay_minutes"],

        subset["simulated_missed_percentage"],

        marker="o",

        label=station
    )

ax.set_xlabel("Simulated arrival delay (minutes)")

ax.set_ylabel("Simulated missed connections (%)")

ax.set_title(
    "Station-Specific Delay Vulnerability"
)

ax.legend()

save_figure(

    fig,

    "14_05_station_delay_sensitivity.png"
)


# 27. Figure 6: Comparable departure gaps

fig, ax = plt.subplots(figsize=(10, 6))

known_gaps = identified_missed[gap_column].dropna()

if len(known_gaps) > 0:

    ax.hist(

        known_gaps,

        bins=20,

        color="#527BA5",

        edgecolor="white"
    )

else:

    ax.text(

        0.5, 0.5,

        "No comparable alternatives identified",

        ha="center",

        va="center",

        transform=ax.transAxes
    )

ax.set_xlabel(
    "Next comparable scheduled departure gap (minutes)"
)

ax.set_ylabel("Potentially missed connections")

ax.set_title(
    "Conditional Scheduled Recovery Opportunity"
)

save_figure(

    fig,

    "14_06_alternative_departure_gaps.png"
)


# 28. Figure 7: Simulated additional waiting

fig, ax = plt.subplots(figsize=(10, 6))

available_impact = impact_summary.loc[

    impact_summary["alternatives_identified"] > 0
]

if len(available_impact) > 0:

    ax.plot(

        available_impact["simulated_arrival_delay"],

        available_impact["median_extra_wait_minutes"],

        marker="o",

        label="Median"
    )

    ax.plot(

        available_impact["simulated_arrival_delay"],

        available_impact["mean_extra_wait_minutes"],

        marker="s",

        label="Mean"
    )

    ax.legend()

else:

    ax.text(

        0.5, 0.5,

        "Insufficient alternative service coverage",

        ha="center",

        va="center",

        transform=ax.transAxes
    )

ax.set_xlabel("Simulated arrival delay (minutes)")

ax.set_ylabel("Additional scheduled wait (minutes)")

ax.set_title(
    "Conditional Downstream Waiting-Time Scenarios"
)

save_figure(

    fig,

    "14_07_downstream_waiting_time.png"
)


# 29. Save research assumptions

summary = {

    "primary_model": primary_model,

    "test_connections": len(test),

    "validation_connections": len(validation),

    "low_risk_boundary": low_boundary,

    "high_risk_boundary": threshold,

    "minimum_transfer_minutes": MIN_TRANSFER,

    "alternative_search_horizon_minutes":
        MAX_WAIT,

    "delay_scenarios": delay_scenarios,

    "route_identified_connections":
        int(test["route_identified"].sum()),

    "alternative_identified_connections":
        int(test["alternative_identified"].sum()),

    "missed_proxy_connections":
        len(missed_test),

    "missed_with_alternatives":
        len(identified_missed),

    "research_figures":
        figure_count,

    "model_retraining_performed":
        False,

    "test_threshold_optimisation_performed":
        False,

    "probability_calibration_performed":
        False,

    "alternative_service_definition":

        "Same station, regional train category, "
        "line and recorded planned path signature.",

    "limitations": [

        "Candidate connections are not passenger counts.",

        "Missed outcomes are timing-based proxies.",

        "Risk categories are relative score categories.",

        "Model scores are not explicitly calibrated.",

        "Alternative timetable analysis is retrospective.",

        "Comparable scheduled services are not confirmed "
        "operated replacement trains.",

        "Simulations assume outgoing trains depart on time.",

        "Five minutes is an assumed minimum transfer time.",

        "Missing alternatives remain unknown.",

        "Waiting-time estimates are conditional on coverage.",

        "Dataset boundaries may censor later departures.",

        "Actual passenger destinations are unknown.",

        "Final destination arrival delays are not measured.",

        "Selection bias and limited pilot station coverage."
    ]
}

with open(

    results / "journey_risk_assessment_summary.json",

    "w",

    encoding="utf-8"

) as file:

    json.dump(

        summary,

        file,

        indent=4
    )


# 30. Final research summary

print("\n" + "=" * 70)

print("PASSENGER JOURNEY RISK ASSESSMENT SUMMARY")

print("Test connections:", len(test))

print("Primary model:", primary_model)

print(
    "Risk categories generated:",
    len(risk_order)
)

print(
    "Delay scenarios investigated:",
    len(delay_scenarios)
)

print(
    "Route signatures identified:",
    int(test["route_identified"].sum())
)

print(
    "Comparable alternatives identified:",
    int(test["alternative_identified"].sum())
)

print(
    "Research figures generated:",
    figure_count
)

print("NO MODEL RETRAINING PERFORMED")

print("NO TEST THRESHOLD OPTIMISATION PERFORMED")

print("VALIDATION RISK BOUNDARIES PRESERVED")

print("CONNECTION RISK RESULTS SAVED")

print("SMALL DELAY SCENARIOS SAVED")

print("ALTERNATIVE SERVICE COVERAGE SAVED")

print("DOWNSTREAM WAITING TIME SCENARIOS SAVED")

print("ORIGINAL DATASETS PRESERVED")

print("PASSENGER JOURNEY RISK ASSESSMENT COMPLETED")
