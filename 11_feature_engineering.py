
from pathlib import Path
import json
import pandas as pd
import numpy as np

print("FEATURE ENGINEERING AND LEAKAGE PREVENTION")
print("=" * 60)

# 1. Locate research datasets

root = Path(__file__).resolve().parent

folder = root / "PROCESSED_DATASETS"
results = root / "RESULTS"

results.mkdir(exist_ok=True)

df = pd.read_parquet(
    folder / "passenger_connections.parquet"
)

network = pd.read_parquet(
    folder / "station_network_features.parquet"
)

print("Original candidate connections:", len(df))


# 2. Prepare identifiers and timestamps

for col in [
    "eva",
    "arrival_event_id",
    "departure_event_id",
    "arrival_trip_id",
    "departure_trip_id"
]:
    df[col] = df[col].astype("string")

time_columns = [
    "arrival_planned_time",
    "departure_planned_time",
    "arrival_plan_snapshot",
    "departure_plan_snapshot",
    "arrival_update_snapshot",
    "departure_update_snapshot",
    "final_reported_arrival",
    "final_reported_departure"
]

for col in time_columns:
    df[col] = pd.to_datetime(df[col])

assert not df.duplicated(
    ["eva", "arrival_event_id", "departure_event_id"]
).any(), "Duplicate connection identifiers detected."


# 3. Establish prediction cutoff

PREDICTION_HORIZON = 15

df["prediction_time"] = (
    df["arrival_planned_time"]
    - pd.Timedelta(
        minutes=PREDICTION_HORIZON
    )
)

# Both planned train records must have
# been captured before the prediction cutoff.

known_schedule = (
    df["arrival_plan_snapshot"].notna()
    & df["departure_plan_snapshot"].notna()
    & (
        df["arrival_plan_snapshot"]
        <= df["prediction_time"]
    )
    & (
        df["departure_plan_snapshot"]
        <= df["prediction_time"]
    )
)

print("\nSCHEDULE AVAILABILITY AUDIT")

print(
    "Schedule available before cutoff:",
    int(known_schedule.sum())
)

print(
    "Schedule unavailable before cutoff:",
    int((~known_schedule).sum())
)

df = df[known_schedule].copy()

df = df.dropna(
    subset=[
        "eva",
        "arrival_trip_id",
        "departure_trip_id"
    ]
)


# 4. Establish chronological data split

TRAIN_START = pd.Timestamp("2025-01-08")
VALID_START = pd.Timestamp("2025-01-22")
TEST_START = pd.Timestamp("2025-01-27")
STUDY_END = pd.Timestamp("2025-02-01")

df["split"] = np.select(
    [
        (df["prediction_time"] >= TRAIN_START)
        & (df["prediction_time"] < VALID_START),

        (df["prediction_time"] >= VALID_START)
        & (df["prediction_time"] < TEST_START),

        (df["prediction_time"] >= TEST_START)
        & (df["prediction_time"] < STUDY_END)
    ],
    [
        "train",
        "validation",
        "test"
    ],
    default="excluded"
)

df = df[df["split"] != "excluded"].copy()

print(
    "\nCandidates after chronological split:",
    len(df)
)


# 5. Prevent overlapping journeys across splits

arrival_trips = df[
    ["arrival_trip_id", "split"]
].rename(
    columns={"arrival_trip_id": "trip_id"}
)

departure_trips = df[
    ["departure_trip_id", "split"]
].rename(
    columns={"departure_trip_id": "trip_id"}
)

trip_splits = pd.concat(
    [arrival_trips, departure_trips],
    ignore_index=True
).drop_duplicates()

overlap = trip_splits.groupby(
    "trip_id"
)["split"].nunique()

overlapping_trips = overlap[
    overlap > 1
].index

before = len(df)

df = df[
    ~df["arrival_trip_id"].isin(overlapping_trips)
    & ~df["departure_trip_id"].isin(overlapping_trips)
].copy()

print("\nJOURNEY OVERLAP AUDIT")

print(
    "Overlapping train journeys:",
    len(overlapping_trips)
)

print(
    "Connections removed:",
    before - len(df)
)


# 6. Select usable outcome labels

before = len(df)

df = df[
    df["missed_connection"].isin([0, 1])
].copy()

print(
    "\nUnlabelled connections removed:",
    before - len(df)
)

df["missed_connection"] = (
    df["missed_connection"].astype(int)
)


# 7. Check label availability across split boundaries

# Outcome timestamps are used ONLY for
# auditing and target preparation.

outcome_times = [
    "arrival_update_snapshot",
    "departure_update_snapshot",
    "final_reported_arrival",
    "final_reported_departure"
]

df["label_available_time"] = df[
    outcome_times
].max(axis=1, skipna=False)

before = len(df)

valid_label_time = (
    df["label_available_time"].notna()
    & (
        (
            (df["split"] == "train")
            & (
                df["label_available_time"]
                < VALID_START
            )
        )
        |
        (
            (df["split"] == "validation")
            & (
                df["label_available_time"]
                < TEST_START
            )
        )
        |
        (df["split"] == "test")
    )
)

df = df[valid_label_time].copy()

print(
    "Unavailable or late labels removed:",
    before - len(df)
)


# 8. Generate scheduled transfer features

df["scheduled_transfer_buffer"] = (
    df["scheduled_transfer_minutes"] - 5
)

df["arrival_hour"] = (
    df["arrival_planned_time"].dt.hour
)

df["departure_hour"] = (
    df["departure_planned_time"].dt.hour
)

df["day_of_week"] = (
    df["arrival_planned_time"].dt.dayofweek
)

df["is_weekend"] = (
    df["day_of_week"] >= 5
).astype(int)

df["is_peak_hour"] = (
    df["arrival_hour"].between(7, 9)
    | df["arrival_hour"].between(16, 18)
).astype(int)

df["hour_sin"] = np.sin(
    2 * np.pi * df["arrival_hour"] / 24
)

df["hour_cos"] = np.cos(
    2 * np.pi * df["arrival_hour"] / 24
)


# 9. Generate planned platform features

arrival_platform = (
    df["arrival_planned_platform"]
    .astype("string")
    .str.strip()
)

departure_platform = (
    df["departure_planned_platform"]
    .astype("string")
    .str.strip()
)

known = (
    arrival_platform.notna()
    & departure_platform.notna()
    & arrival_platform.ne("").fillna(False)
    & departure_platform.ne("").fillna(False)
)

df["platform_group"] = "Unknown"

df.loc[
    known
    & arrival_platform.eq(
        departure_platform
    ).fillna(False),
    "platform_group"
] = "Same"

df.loc[
    known
    & arrival_platform.ne(
        departure_platform
    ).fillna(False),
    "platform_group"
] = "Different"

for col in [
    "arrival_train_type",
    "departure_train_type"
]:
    df[col] = (
        df[col]
        .astype("string")
        .fillna("Unknown")
    )


# 10. Integrate historical station network features

network["eva"] = network["eva"].astype("string")

network_columns = [
    "in_degree",
    "out_degree",
    "in_degree_centrality",
    "out_degree_centrality",
    "betweenness_centrality",
    "pagerank",
    "incoming_service_frequency",
    "outgoing_service_frequency",
    "historical_station_events"
]

before = len(df)

df = df.merge(
    network[["eva"] + network_columns],
    on="eva",
    how="left",
    validate="many_to_one"
)

assert len(df) == before

df["network_available"] = (
    df["pagerank"].notna()
).astype(int)

print("\nNETWORK FEATURE COVERAGE")

print(
    df["network_available"]
    .value_counts()
    .to_string()
)


# 11. Load scheduled journey context

planned = pd.read_parquet(
    folder / "regional_planned_events.parquet",
    columns=[
        "id",
        "eva",
        "snapshot_timestamp",
        "arrival_planned_time",
        "departure_planned_time"
    ]
)

parts = planned["id"].astype("string").str.extract(
    r"^(.*)-([0-9]+)$"
)

planned["trip_id"] = parts[0]

planned["stop_sequence"] = pd.to_numeric(
    parts[1],
    errors="coerce"
)

planned["stop_eva"] = (
    planned["eva"].astype("string")
)

planned["plan_snapshot"] = pd.to_datetime(
    planned["snapshot_timestamp"]
)

planned["stop_start"] = pd.to_datetime(
    planned["arrival_planned_time"]
).combine_first(
    pd.to_datetime(
        planned["departure_planned_time"]
    )
)

planned["stop_end"] = pd.to_datetime(
    planned["departure_planned_time"]
).combine_first(
    pd.to_datetime(
        planned["arrival_planned_time"]
    )
)

planned = planned.dropna(
    subset=[
        "trip_id",
        "stop_sequence",
        "stop_eva",
        "plan_snapshot",
        "stop_start",
        "stop_end"
    ]
)

planned = planned[
    planned["stop_end"] >= planned["stop_start"]
]

planned = planned[
    [
        "trip_id",
        "stop_sequence",
        "stop_eva",
        "plan_snapshot",
        "stop_start",
        "stop_end"
    ]
]


# 12. Derive upstream and downstream route context

def add_route_context(data, role):

    event_col = f"{role}_event_id"
    trip_col = f"{role}_trip_id"
    time_col = f"{role}_planned_time"

    keys = [
        event_col,
        trip_col,
        "eva",
        "prediction_time",
        time_col
    ]

    query = data[keys].drop_duplicates().copy()

    query = query.reset_index(drop=True)

    query["query_id"] = query.index

    query["current_sequence"] = pd.to_numeric(
        query[event_col].str.extract(
            r"-([0-9]+)$",
            expand=False
        ),
        errors="coerce"
    )

    joined = query.merge(
        planned,
        left_on=trip_col,
        right_on="trip_id",
        how="inner"
    )

    # Do not use scheduled stops whose
    # snapshots were captured after prediction.

    joined = joined[
        (
            joined["plan_snapshot"]
            <= joined["prediction_time"]
        )
        & (joined["eva"] != joined["stop_eva"])
    ].copy()

    if role == "arrival":

        prefix = "upstream"

        joined = joined[
            (
                joined["stop_sequence"]
                < joined["current_sequence"]
            )
            & (
                joined["stop_end"]
                <= joined[time_col]
            )
        ].copy()

        joined["context_travel_minutes"] = (
            joined[time_col]
            - joined["stop_end"]
        ).dt.total_seconds() / 60

    else:

        prefix = "downstream"

        joined = joined[
            (
                joined["stop_sequence"]
                > joined["current_sequence"]
            )
            & (
                joined["stop_start"]
                >= joined[time_col]
            )
        ].copy()

        joined["context_travel_minutes"] = (
            joined["stop_start"]
            - joined[time_col]
        ).dt.total_seconds() / 60

    joined["sequence_gap"] = (
        joined["stop_sequence"]
        - joined["current_sequence"]
    ).abs()

    # Find the nearest eligible observed stop.

    nearest_gap = joined.groupby(
        "query_id"
    )["sequence_gap"].transform("min")

    joined = joined[
        joined["sequence_gap"] == nearest_gap
    ].copy()

    # Exclude ambiguous station assignments.

    station_count = joined.groupby(
        "query_id"
    )["stop_eva"].transform("nunique")

    joined = joined[station_count == 1]

    nearest = (
        joined.sort_values("plan_snapshot")
        .drop_duplicates("query_id", keep="last")
    )

    context = query.merge(
        nearest[
            [
                "query_id",
                "stop_eva",
                "sequence_gap",
                "context_travel_minutes"
            ]
        ],
        on="query_id",
        how="left",
        validate="one_to_one"
    )

    context = context[
        keys + [
            "stop_eva",
            "sequence_gap",
            "context_travel_minutes"
        ]
    ].rename(
        columns={
            "stop_eva": f"{prefix}_eva",
            "sequence_gap":
                f"{prefix}_sequence_gap",
            "context_travel_minutes":
                f"{prefix}_scheduled_travel_minutes"
        }
    )

    data = data.merge(
        context,
        on=keys,
        how="left",
        validate="many_to_one"
    )

    data[f"{prefix}_available"] = (
        data[f"{prefix}_eva"].notna()
    ).astype(int)

    return data


df = add_route_context(df, "arrival")

df = add_route_context(df, "departure")


# 13. Integrate upstream and downstream
# historical network characteristics

for prefix in ["upstream", "downstream"]:

    node_features = network[
        [
            "eva",
            "betweenness_centrality",
            "pagerank"
        ]
    ].rename(
        columns={
            "eva": f"{prefix}_eva",

            "betweenness_centrality":
                f"{prefix}_betweenness",

            "pagerank":
                f"{prefix}_pagerank"
        }
    )

    df = df.merge(
        node_features,
        on=f"{prefix}_eva",
        how="left",
        validate="many_to_one"
    )


# 14. Integrate historical edge frequencies

edges = pd.read_csv(
    results / "railway_network_edges.csv",
    dtype={
        "source_eva": "string",
        "target_eva": "string"
    }
)

upstream_edges = edges[
    [
        "source_eva",
        "target_eva",
        "service_frequency"
    ]
].rename(
    columns={
        "source_eva": "upstream_eva",
        "target_eva": "eva",
        "service_frequency":
            "upstream_edge_frequency"
    }
)

df = df.merge(
    upstream_edges,
    on=["upstream_eva", "eva"],
    how="left",
    validate="many_to_one"
)

downstream_edges = edges[
    [
        "source_eva",
        "target_eva",
        "service_frequency"
    ]
].rename(
    columns={
        "source_eva": "eva",
        "target_eva": "downstream_eva",
        "service_frequency":
            "downstream_edge_frequency"
    }
)

df = df.merge(
    downstream_edges,
    on=["eva", "downstream_eva"],
    how="left",
    validate="many_to_one"
)

print("\nROUTE CONTEXT COVERAGE")

for col in [
    "upstream_available",
    "downstream_available",
    "upstream_edge_frequency",
    "downstream_edge_frequency"
]:
    print(
        col,
        "non-missing:",
        int(df[col].notna().sum())
    )

print(
    "Upstream context identified:",
    int(df["upstream_available"].sum())
)

print(
    "Downstream context identified:",
    int(df["downstream_available"].sum())
)


# 15. Define explicit feature groups

baseline_numeric = [
    "scheduled_transfer_minutes",
    "arrival_hour",
    "departure_hour",
    "day_of_week",
    "is_weekend",
    "is_peak_hour",
    "hour_sin",
    "hour_cos"
]

baseline_categorical = [
    "eva",
    "arrival_train_type",
    "departure_train_type",
    "platform_group"
]

route_network_features = [
    "upstream_available",
    "downstream_available",
    "upstream_sequence_gap",
    "downstream_sequence_gap",
    "upstream_scheduled_travel_minutes",
    "downstream_scheduled_travel_minutes",
    "upstream_betweenness",
    "downstream_betweenness",
    "upstream_pagerank",
    "downstream_pagerank",
    "upstream_edge_frequency",
    "downstream_edge_frequency"
]

network_numeric = (
    network_columns
    + ["network_available"]
    + route_network_features
)

target = "missed_connection"

all_features = (
    baseline_numeric
    + baseline_categorical
    + network_numeric
)

metadata = [
    "station_name",
    "arrival_event_id",
    "departure_event_id",
    "arrival_trip_id",
    "departure_trip_id",
    "arrival_planned_time",
    "departure_planned_time",
    "prediction_time",
    "scheduled_transfer_buffer",
    "upstream_eva",
    "downstream_eva",
    "split"
]


# 16. Perform final leakage checks

forbidden = {
    "arrival_delay_minutes",
    "departure_delay_minutes",
    "reported_transfer_minutes",
    "final_reported_arrival",
    "final_reported_departure",
    "arrival_update_snapshot",
    "departure_update_snapshot",
    "arrival_cancellation_seen",
    "departure_cancellation_seen",
    "outcome_quality",
    "label_available_time",
    target
}

assert not (
    set(all_features) & forbidden
)

assert len(all_features) == len(set(all_features))

assert (
    df["arrival_plan_snapshot"]
    <= df["prediction_time"]
).all()

assert (
    df["departure_plan_snapshot"]
    <= df["prediction_time"]
).all()

assert (
    df["prediction_time"] >= TRAIN_START
).all()

assert not df.duplicated(
    ["eva", "arrival_event_id", "departure_event_id"]
).any()

trip_sets = {}

for split in ["train", "validation", "test"]:

    subset = df[df["split"] == split]

    trip_sets[split] = (
        set(subset["arrival_trip_id"])
        | set(subset["departure_trip_id"])
    )

assert not (
    trip_sets["train"]
    & trip_sets["validation"]
)

assert not (
    trip_sets["train"]
    & trip_sets["test"]
)

assert not (
    trip_sets["validation"]
    & trip_sets["test"]
)

print("\nFEATURE LEAKAGE CHECKS PASSED")
print("JOURNEY OVERLAP CHECKS PASSED")


# 17. Report dataset distributions

summary = []

for split in ["train", "validation", "test"]:

    subset = df[df["split"] == split]

    if subset.empty:
        raise RuntimeError(
            f"{split} dataset is empty."
        )

    if subset[target].nunique() != 2:
        raise RuntimeError(
            f"{split} does not contain both classes."
        )

    summary.append({
        "split": split,
        "connections": len(subset),

        "feasible_connections":
            int((subset[target] == 0).sum()),

        "missed_connections":
            int((subset[target] == 1).sum()),

        "missed_percentage":
            round(
                subset[target].mean() * 100,
                4
            ),

        "first_prediction":
            subset["prediction_time"].min(),

        "last_prediction":
            subset["prediction_time"].max()
    })

summary = pd.DataFrame(summary)

print("\nFINAL MACHINE LEARNING DATASETS")

print(summary.to_string(index=False))


# 18. Report missing feature values

missing = pd.DataFrame({
    "feature": all_features,

    "missing_values": [
        int(df[c].isna().sum())
        for c in all_features
    ],

    "missing_percentage": [
        round(df[c].isna().mean() * 100, 4)
        for c in all_features
    ]
})

print("\nFEATURE MISSING VALUE AUDIT")

print(missing.to_string(index=False))


# 19. Save machine learning dataset

export_columns = (
    metadata + all_features + [target]
)

model_data = df[export_columns].copy()

model_data = model_data.sort_values(
    "prediction_time"
)

model_data.to_parquet(
    folder / "machine_learning_dataset.parquet",
    index=False
)

for split in ["train", "validation", "test"]:

    model_data[
        model_data["split"] == split
    ].to_parquet(
        folder / f"ml_{split}.parquet",
        index=False
    )


# 20. Save feature configuration

configuration = {
    "prediction_horizon_minutes":
        PREDICTION_HORIZON,

    "baseline_numeric":
        baseline_numeric,

    "baseline_categorical":
        baseline_categorical,

    "network_numeric":
        network_numeric,

    "target":
        target,

    "metadata":
        metadata
}

with open(
    results / "ml_feature_configuration.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        configuration,
        file,
        indent=4
    )

summary.to_csv(
    results / "ml_dataset_summary.csv",
    index=False
)

missing.to_csv(
    results / "ml_feature_missingness.csv",
    index=False
)

print("\nTotal ML connections:", len(model_data))

print(
    "Baseline features:",
    len(baseline_numeric)
    + len(baseline_categorical)
)

print(
    "Additional network features:",
    len(network_numeric)
)

print("Total predictor features:", len(all_features))

print("\n" + "=" * 60)
print("MACHINE LEARNING DATASETS SAVED")
print("FEATURE CONFIGURATION SAVED")
print("FEATURE ENGINEERING COMPLETED")
