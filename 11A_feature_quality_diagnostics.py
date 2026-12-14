
from pathlib import Path
import pandas as pd
import numpy as np
import duckdb

print("FEATURE QUALITY DIAGNOSTICS")
print("=" * 70)

# 1. Locate research datasets

root = Path(__file__).resolve().parent
folder = root / "PROCESSED_DATASETS"

connections = pd.read_parquet(
    folder / "passenger_connections.parquet"
)

ml = pd.read_parquet(
    folder / "machine_learning_dataset.parquet"
)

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

raw_files = [
    str(p)
    for p in (root / "DATASETS").rglob("*.parquet")
    if p.parent.name.upper().startswith("DATASET 1")
]

if not raw_files:
    raise RuntimeError(
        "Original planned dataset not found."
    )

con = duckdb.connect()

con.read_parquet(raw_files).create_view(
    "raw_planned"
)

def report(title, table):

    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

    if isinstance(table, pd.DataFrame):
        print(table.to_string(index=False))
    else:
        print(table)


# 2. Prepare timestamps and identifiers

for col in [
    "arrival_planned_time",
    "departure_planned_time",
    "arrival_plan_snapshot",
    "departure_plan_snapshot"
]:
    connections[col] = pd.to_datetime(
        connections[col]
    )

for col in [
    "eva",
    "arrival_event_id",
    "departure_event_id"
]:
    connections[col] = (
        connections[col].astype("string")
    )

connections["prediction_time"] = (
    connections["arrival_planned_time"]
    - pd.Timedelta(minutes=15)
)

connections["arrival_schedule_known"] = (
    connections["arrival_plan_snapshot"]
    <= connections["prediction_time"]
)

connections["departure_schedule_known"] = (
    connections["departure_plan_snapshot"]
    <= connections["prediction_time"]
)

connections["both_schedules_known"] = (
    connections["arrival_schedule_known"]
    & connections["departure_schedule_known"]
)

print("\nOriginal candidate connections:", len(connections))
print("Final ML connections:", len(ml))


# 3. Investigate schedule availability

summary = []

for col in [
    "arrival_schedule_known",
    "departure_schedule_known",
    "both_schedules_known"
]:

    available = int(connections[col].sum())

    summary.append({
        "schedule_check": col,
        "available": available,
        "unavailable": len(connections) - available,
        "available_percentage": round(
            100 * available / len(connections), 4
        )
    })

report(
    "SCHEDULE AVAILABILITY",
    pd.DataFrame(summary)
)


# 4. Identify reasons for schedule exclusion

connections["schedule_status"] = np.select(
    [
        connections["arrival_plan_snapshot"].isna()
        | connections["departure_plan_snapshot"].isna(),

        ~connections["arrival_schedule_known"]
        & ~connections["departure_schedule_known"],

        ~connections["arrival_schedule_known"],

        ~connections["departure_schedule_known"]
    ],
    [
        "missing_snapshot",
        "both_snapshots_late",
        "arrival_snapshot_late",
        "departure_snapshot_late"
    ],
    default="both_available"
)

report(
    "SCHEDULE EXCLUSION REASONS",
    connections["schedule_status"]
    .value_counts()
    .rename_axis("reason")
    .reset_index(name="connections")
)


# 5. Investigate snapshot timing

for role in ["arrival", "departure"]:

    lead = (
        connections["prediction_time"]
        - connections[f"{role}_plan_snapshot"]
    ).dt.total_seconds() / 60

    report(
        f"{role.upper()} SNAPSHOT LEAD TIME",
        lead.describe(
            percentiles=[
                0.01, 0.05, 0.25,
                0.50, 0.75, 0.95, 0.99
            ]
        )
    )

    print("Negative lead time means snapshot")
    print("was captured after the prediction cutoff.")


# 6. Schedule availability by station

station_summary = connections.groupby(
    "station_name"
).agg(
    candidate_connections=(
        "both_schedules_known", "size"
    ),
    available_connections=(
        "both_schedules_known", "sum"
    )
).reset_index()

station_summary["available_percentage"] = (
    100 * station_summary["available_connections"]
    / station_summary["candidate_connections"]
).round(4)

report(
    "SCHEDULE AVAILABILITY BY STATION",
    station_summary
)


# 7. Investigate different prediction horizons
# Availability diagnostics only, not model evaluation.

horizon_summary = []

for horizon in [0, 5, 15, 30, 60]:

    cutoff = (
        connections["arrival_planned_time"]
        - pd.Timedelta(minutes=horizon)
    )

    available = (
        (connections["arrival_plan_snapshot"] <= cutoff)
        & (
            connections["departure_plan_snapshot"]
            <= cutoff
        )
    )

    horizon_summary.append({
        "horizon_minutes": horizon,
        "available_connections": int(available.sum()),
        "available_percentage": round(
            available.mean() * 100, 4
        )
    })

report(
    "PREDICTION HORIZON AVAILABILITY",
    pd.DataFrame(horizon_summary)
)


# 8. Compare processed snapshots against
# the earliest matching original snapshots.

for role in ["arrival", "departure"]:

    event_col = f"{role}_event_id"
    time_col = f"{role}_planned_time"

    keys = connections[
        ["eva", event_col, time_col]
    ].drop_duplicates().rename(
        columns={
            event_col: "event_id",
            time_col: "planned_time"
        }
    )

    con.register("event_keys", keys)

    earliest = con.execute(f"""
        SELECT
            k.eva,
            k.event_id,
            k.planned_time,

            MIN(r.snapshot_timestamp)
                AS earliest_snapshot

        FROM event_keys k

        LEFT JOIN raw_planned r
            ON CAST(r.id AS VARCHAR) = k.event_id

            AND CAST(r.eva AS VARCHAR) = k.eva

            AND r.{role}_planned_time
                = k.planned_time

        GROUP BY
            k.eva,
            k.event_id,
            k.planned_time
    """).fetchdf()

    con.unregister("event_keys")

    earliest = earliest.rename(
        columns={
            "event_id": event_col,
            "planned_time": time_col,
            "earliest_snapshot":
                f"{role}_earliest_raw_snapshot"
        }
    )

    connections = connections.merge(
        earliest,
        on=["eva", event_col, time_col],
        how="left",
        validate="many_to_one"
    )

    raw_col = f"{role}_earliest_raw_snapshot"

    connections[raw_col] = pd.to_datetime(
        connections[raw_col]
    )

    raw_known = (
        connections[raw_col]
        <= connections["prediction_time"]
    )

    connections[f"{role}_raw_known"] = raw_known

    recovered = (
        ~connections[f"{role}_schedule_known"]
        & raw_known
    )

    report(
        f"{role.upper()} RAW SNAPSHOT COMPARISON",
        pd.DataFrame([{
            "matching_raw_snapshot": int(
                connections[raw_col].notna().sum()
            ),

            "processed_available": int(
                connections[f"{role}_schedule_known"].sum()
            ),

            "raw_available": int(raw_known.sum()),

            "potentially_recoverable": int(
                recovered.sum()
            )
        }])
    )


# 9. Combined raw schedule recovery

raw_both = (
    connections["arrival_raw_known"]
    & connections["departure_raw_known"]
)

recovered_both = (
    raw_both
    & ~connections["both_schedules_known"]
)

report(
    "COMBINED RAW SNAPSHOT RECOVERY",
    pd.DataFrame([{
        "processed_both_available": int(
            connections["both_schedules_known"].sum()
        ),

        "raw_both_available": int(raw_both.sum()),

        "potentially_recoverable_connections": int(
            recovered_both.sum()
        ),

        "raw_available_percentage": round(
            raw_both.mean() * 100, 4
        )
    }])
)


# 10. Investigate selection bias
# Use training-period labels only.

development = connections[
    (
        connections["prediction_time"]
        >= pd.Timestamp("2025-01-08")
    )
    & (
        connections["prediction_time"]
        < pd.Timestamp("2025-01-22")
    )
    & connections["missed_connection"].isin([0, 1])
].copy()

# Ensure training labels were available
# before the validation period.

outcome_columns = [
    "arrival_update_snapshot",
    "departure_update_snapshot",
    "final_reported_arrival",
    "final_reported_departure"
]

for col in outcome_columns:
    development[col] = pd.to_datetime(
        development[col]
    )

label_time = development[
    outcome_columns
].max(axis=1, skipna=False)

development = development[
    label_time < pd.Timestamp("2025-01-22")
].copy()

bias = development.groupby(
    "both_schedules_known"
)["missed_connection"].agg(
    connections="count",
    missed_connections="sum"
).reset_index()

bias["missed_percentage"] = (
    100 * bias["missed_connections"]
    / bias["connections"]
).round(4)

report(
    "TRAINING-PERIOD SELECTION BIAS",
    bias
)


# 11. Investigate feature missingness
# using only the training partition.

train = ml[ml["split"] == "train"].copy()

train = train.reset_index(drop=True)

feature_names = [
    "upstream_available",
    "downstream_available",
    "upstream_sequence_gap",
    "downstream_sequence_gap",
    "upstream_betweenness",
    "downstream_betweenness",
    "upstream_pagerank",
    "downstream_pagerank",
    "upstream_edge_frequency",
    "downstream_edge_frequency"
]

missing_summary = []

for feature in feature_names:

    missing_summary.append({
        "feature": feature,
        "missing": int(train[feature].isna().sum()),

        "missing_percentage": round(
            train[feature].isna().mean() * 100, 4
        ),

        "distinct_nonmissing_values":
            train[feature].nunique()
    })

report(
    "TRAINING NETWORK FEATURE MISSINGNESS",
    pd.DataFrame(missing_summary)
)

print(
    "\nExisting upstream context:",
    int(train["upstream_available"].sum())
)

print(
    "Existing downstream context:",
    int(train["downstream_available"].sum())
)


# 12. Prepare original route context

for col in [
    "eva",
    "arrival_event_id",
    "departure_event_id",
    "arrival_trip_id",
    "departure_trip_id"
]:
    train[col] = train[col].astype("string")

for col in [
    "prediction_time",
    "arrival_planned_time",
    "departure_planned_time"
]:
    train[col] = pd.to_datetime(train[col])

trip_ids = pd.DataFrame({
    "trip_id": pd.concat([
        train["arrival_trip_id"],
        train["departure_trip_id"]
    ]).dropna().drop_duplicates()
})

con.register("training_trips", trip_ids)

raw_routes = con.execute("""
    SELECT
        CAST(r.id AS VARCHAR) AS id,

        CAST(r.eva AS VARCHAR) AS eva,

        r.arrival_planned_time,
        r.departure_planned_time,

        MIN(r.snapshot_timestamp)
            AS snapshot_timestamp

    FROM raw_planned r

    INNER JOIN training_trips t

        ON REGEXP_REPLACE(
            CAST(r.id AS VARCHAR),
            '-[0-9]+$',
            ''
        ) = t.trip_id

    GROUP BY
        r.id,
        r.eva,
        r.arrival_planned_time,
        r.departure_planned_time
""").fetchdf()

con.unregister("training_trips")

print("\nRaw training route records:", len(raw_routes))


# 13. Prepare route datasets

def prepare_routes(data):

    data = data.copy()

    parts = data["id"].astype("string").str.extract(
        r"^(.*)-([0-9]+)$"
    )

    data["trip_id"] = parts[0]

    data["sequence"] = pd.to_numeric(
        parts[1], errors="coerce"
    )

    data["stop_eva"] = data["eva"].astype("string")

    data["plan_snapshot"] = pd.to_datetime(
        data["snapshot_timestamp"]
    )

    arrival = pd.to_datetime(
        data["arrival_planned_time"]
    )

    departure = pd.to_datetime(
        data["departure_planned_time"]
    )

    data["stop_start"] = arrival.combine_first(
        departure
    )

    data["stop_end"] = departure.combine_first(
        arrival
    )

    data = data.dropna(
        subset=[
            "trip_id",
            "sequence",
            "stop_eva",
            "plan_snapshot",
            "stop_start",
            "stop_end"
        ]
    )

    data = data[
        data["stop_end"] >= data["stop_start"]
    ]

    return data[[
        "trip_id",
        "sequence",
        "stop_eva",
        "plan_snapshot",
        "stop_start",
        "stop_end"
    ]]


processed_routes = prepare_routes(planned)

original_routes = prepare_routes(raw_routes)


# 14. Diagnose route context availability

def route_diagnostics(routes, role, source):

    event_col = f"{role}_event_id"
    trip_col = f"{role}_trip_id"
    time_col = f"{role}_planned_time"

    query = train[[
        event_col,
        trip_col,
        "eva",
        "prediction_time",
        time_col
    ]].copy()

    query["query_id"] = query.index

    query["current_sequence"] = pd.to_numeric(
        query[event_col].str.extract(
            r"-([0-9]+)$",
            expand=False
        ),
        errors="coerce"
    )

    joined = query.merge(
        routes,
        left_on=trip_col,
        right_on="trip_id",
        how="inner"
    )

    matching_trip = joined["query_id"].nunique()

    joined = joined[
        joined["eva"] != joined["stop_eva"]
    ].copy()

    other_station = joined["query_id"].nunique()

    if role == "arrival":

        joined = joined[
            (
                joined["sequence"]
                < joined["current_sequence"]
            )
            & (
                joined["stop_end"]
                <= joined[time_col]
            )
        ].copy()

    else:

        joined = joined[
            (
                joined["sequence"]
                > joined["current_sequence"]
            )
            & (
                joined["stop_start"]
                >= joined[time_col]
            )
        ].copy()

    ordered = joined["query_id"].nunique()

    joined = joined[
        joined["plan_snapshot"]
        <= joined["prediction_time"]
    ].copy()

    before_cutoff = joined["query_id"].nunique()

    joined["gap"] = (
        joined["sequence"]
        - joined["current_sequence"]
    ).abs()

    minimum_gap = joined.groupby(
        "query_id"
    )["gap"].transform("min")

    nearest = joined[
        joined["gap"] == minimum_gap
    ].copy()

    station_count = nearest.groupby(
        "query_id"
    )["stop_eva"].transform("nunique")

    nearest = nearest[station_count == 1]

    unambiguous = nearest["query_id"].nunique()

    return {
        "source": source,

        "route_role": role,

        "training_connections": len(query),

        "matching_trip": matching_trip,

        "other_station_found": other_station,

        "valid_order_and_time": ordered,

        "available_before_cutoff": before_cutoff,

        "unambiguous_context": unambiguous,

        "coverage_percentage": round(
            100 * unambiguous / len(query), 4
        )
    }


route_results = []

for role in ["arrival", "departure"]:

    route_results.append(
        route_diagnostics(
            processed_routes,
            role,
            "processed"
        )
    )

    route_results.append(
        route_diagnostics(
            original_routes,
            role,
            "original_raw"
        )
    )

report(
    "ROUTE CONTEXT DIAGNOSTICS",
    pd.DataFrame(route_results)
)


# 15. Check snapshot collection patterns

report(
    "ORIGINAL PLANNED SNAPSHOT HOURS",
    con.execute("""
        SELECT
            EXTRACT(
                HOUR FROM snapshot_timestamp
            ) AS snapshot_hour,

            COUNT(*) AS records,

            COUNT(
                DISTINCT snapshot_timestamp
            ) AS distinct_snapshots

        FROM raw_planned

        GROUP BY snapshot_hour

        ORDER BY snapshot_hour
    """).fetchdf()
)

con.close()

print("\n" + "=" * 70)
print("SCHEDULE AVAILABILITY INVESTIGATED")
print("RAW SNAPSHOT COMPARISON COMPLETED")
print("ROUTE CONTEXT COVERAGE INVESTIGATED")
print("TRAINING SELECTION BIAS INVESTIGATED")
print("NO ORIGINAL DATASETS MODIFIED")
print("FEATURE QUALITY DIAGNOSTICS COMPLETED")
