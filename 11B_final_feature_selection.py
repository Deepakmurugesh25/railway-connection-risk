
from pathlib import Path
import json
import pandas as pd
import numpy as np

print("FINAL FEATURE SELECTION")
print("=" * 70)


# 1. Locate research datasets

root = Path(__file__).resolve().parent

folder = root / "PROCESSED_DATASETS"
results = root / "RESULTS"

results.mkdir(exist_ok=True)

df = pd.read_parquet(
    folder / "machine_learning_dataset.parquet"
)

with open(
    results / "ml_feature_configuration.json",
    encoding="utf-8"
) as file:

    original_config = json.load(file)

print("\nOriginal ML connections:", len(df))


# 2. Define baseline features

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

baseline_features = (
    baseline_numeric
    + baseline_categorical
)


# 3. Define station network features

station_network = [
    "in_degree",
    "out_degree",
    "in_degree_centrality",
    "out_degree_centrality",
    "betweenness_centrality",
    "pagerank",
    "incoming_service_frequency",
    "outgoing_service_frequency",
    "historical_station_events",
    "network_available"
]


# 4. Define upstream route features

upstream_schedule = [
    "upstream_available",
    "upstream_sequence_gap",
    "upstream_scheduled_travel_minutes"
]

upstream_graph = [
    "upstream_betweenness",
    "upstream_pagerank",
    "upstream_edge_frequency"
]

upstream_features = (
    upstream_schedule
    + upstream_graph
)


# 5. Exclude unsupported downstream features

excluded_features = [
    "downstream_available",
    "downstream_sequence_gap",
    "downstream_scheduled_travel_minutes",
    "downstream_betweenness",
    "downstream_pagerank",
    "downstream_edge_frequency"
]

print("\nEXCLUDED DOWNSTREAM FEATURES")

for feature in excluded_features:

    print(feature)

print(
    "\nReason: insufficient downstream "
    "route coverage in training data."
)


# 6. Define experimental configurations

experiments = {

    "A_baseline": {

        "numeric": baseline_numeric,

        "categorical": baseline_categorical
    },

    "B_station_network": {

        "numeric":
            baseline_numeric
            + station_network,

        "categorical": baseline_categorical
    },

    "C_upstream_schedule": {

        "numeric":
            baseline_numeric
            + upstream_schedule,

        "categorical": baseline_categorical
    },

    "D_network_aware": {

        "numeric":
            baseline_numeric
            + station_network
            + upstream_features,

        "categorical": baseline_categorical
    }
}

final_numeric = (
    baseline_numeric
    + station_network
    + upstream_features
)

final_features = (
    final_numeric
    + baseline_categorical
)

target = "missed_connection"


# 7. Preserve research metadata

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
    "split"
]

export_columns = (
    metadata
    + final_features
    + [target]
)


# 8. Validate feature configuration

missing_columns = [
    col for col in export_columns
    if col not in df.columns
]

if missing_columns:

    raise RuntimeError(
        f"Missing required columns: {missing_columns}"
    )

original_features = (
    original_config["baseline_numeric"]
    + original_config["baseline_categorical"]
    + original_config["network_numeric"]
)

assert set(original_features) == (
    set(final_features)
    | set(excluded_features)
)

assert len(final_features) == 28

assert len(set(final_features)) == 28

assert len(export_columns) == len(
    set(export_columns)
)

assert original_config[
    "prediction_horizon_minutes"
] == 15

assert original_config["target"] == target

assert len(df) == 47153

print("\nFEATURE CONFIGURATION VERIFIED")


# 9. Prevent target leakage

forbidden = {

    "missed_connection",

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

    "arrival_event_id",

    "departure_event_id",

    "arrival_trip_id",

    "departure_trip_id",

    "prediction_time",

    "split"
}

for name, configuration in experiments.items():

    features = (
        configuration["numeric"]
        + configuration["categorical"]
    )

    assert not (
        set(features) & forbidden
    ), f"Forbidden feature in {name}"

    assert not (
        set(features) & set(excluded_features)
    )

    assert len(features) == len(set(features))

    assert set(features).issubset(
        set(final_features)
    )

print("FEATURE ALLOWLIST CHECKS PASSED")


# 10. Verify chronological data partitions

df["prediction_time"] = pd.to_datetime(
    df["prediction_time"]
)

periods = {

    "train": (
        "2025-01-08",
        "2025-01-22"
    ),

    "validation": (
        "2025-01-22",
        "2025-01-27"
    ),

    "test": (
        "2025-01-27",
        "2025-02-01"
    )
}

expected_counts = {
    "train": 27663,
    "validation": 9022,
    "test": 10468
}

assert set(df["split"].unique()) == set(periods)

print("\nCHRONOLOGICAL DATASET VERIFICATION")

trip_sets = {}

for split, dates in periods.items():

    subset = df[df["split"] == split]

    start = pd.Timestamp(dates[0])

    end = pd.Timestamp(dates[1])

    assert len(subset) == expected_counts[split]

    assert (
        subset["prediction_time"] >= start
    ).all()

    assert (
        subset["prediction_time"] < end
    ).all()

    trip_sets[split] = (

        set(subset["arrival_trip_id"])

        | set(subset["departure_trip_id"])
    )

    print(
        split,
        "| Connections:", len(subset),
        "| First:", subset["prediction_time"].min(),
        "| Last:", subset["prediction_time"].max()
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

assert not df.duplicated(
    [
        "eva",
        "arrival_event_id",
        "departure_event_id"
    ]
).any()

print("\nCHRONOLOGICAL SPLIT CHECKS PASSED")
print("JOURNEY OVERLAP CHECKS PASSED")


# 11. Perform training-only feature audit

train = df[df["split"] == "train"].copy()

assert train[target].isin([0, 1]).all()

assert train[target].nunique() == 2

audit_records = []

for feature in final_features:

    missing = int(
        train[feature].isna().sum()
    )

    distinct = int(
        train[feature].nunique()
    )

    audit_records.append({

        "feature": feature,

        "missing_values": missing,

        "missing_percentage": round(
            100 * missing / len(train),
            4
        ),

        "distinct_nonmissing_values":
            distinct,

        "constant_in_training":
            distinct <= 1
    })

audit = pd.DataFrame(audit_records)

print("\nTRAINING-ONLY FEATURE QUALITY AUDIT")

print(
    audit.to_string(index=False)
)

print("\nCONSTANT OR ALL-MISSING TRAINING FEATURES")

constant_features = audit.loc[
    audit["constant_in_training"],
    "feature"
].tolist()

print(constant_features)

numeric_values = train[
    final_numeric
].to_numpy(
    dtype=float,
    na_value=np.nan
)

assert not np.isinf(numeric_values).any()

assert not train[
    final_features
].isna().all().any()


# 12. Investigate station feature redundancy

print("\nSTATION NETWORK FEATURE REDUNDANCY")

for feature in station_network:

    within_station = (
        train.groupby("eva")[feature]
        .nunique()
        .max()
    )

    print(
        feature,
        "| Maximum distinct values within station:",
        within_station
    )

print(
    "\nStatic station features may duplicate "
    "station identity information."
)


# 13. Report upstream feature coverage

upstream_count = int(
    train["upstream_available"].sum()
)

upstream_percentage = round(
    100 * upstream_count / len(train),
    4
)

print("\nTRAINING UPSTREAM COVERAGE")

print(
    "Available upstream connections:",
    upstream_count
)

print(
    "Upstream availability percentage:",
    upstream_percentage
)

print(
    "Missing values preserved for "
    "training-only preprocessing."
)


# 14. Report experimental feature groups

experiment_records = []

for name, configuration in experiments.items():

    n_numeric = len(
        configuration["numeric"]
    )

    n_categorical = len(
        configuration["categorical"]
    )

    experiment_records.append({

        "experiment": name,

        "numeric_features": n_numeric,

        "categorical_features": n_categorical,

        "total_features":
            n_numeric + n_categorical
    })

experiment_summary = pd.DataFrame(
    experiment_records
)

print("\nFINAL EXPERIMENTAL CONFIGURATIONS")

print(
    experiment_summary.to_string(index=False)
)


# 15. Export the final ML dataset

final_data = df[
    export_columns
].copy()

final_data = final_data.sort_values(
    "prediction_time"
)

final_data.to_parquet(
    folder / "final_ml_dataset.parquet",
    index=False
)

for split in ["train", "validation", "test"]:

    subset = final_data[
        final_data["split"] == split
    ]

    subset.to_parquet(

        folder / f"final_ml_{split}.parquet",

        index=False
    )


# 16. Save final experiment configuration

configuration = {

    "prediction_horizon_minutes": 15,

    "target": target,

    "baseline_numeric": baseline_numeric,

    "baseline_categorical":
        baseline_categorical,

    "station_network_features":
        station_network,

    "upstream_schedule_features":
        upstream_schedule,

    "upstream_graph_features":
        upstream_graph,

    "final_numeric_features":
        final_numeric,

    "final_features":
        final_features,

    "excluded_features":
        excluded_features,

    "constant_training_features":
        constant_features,

    "metadata": metadata,

    "experiments": experiments,

    "algorithms": [

        "Logistic Regression",

        "Random Forest",

        "XGBoost"
    ],

    "random_seed": 42,

    "missing_value_policy":

        "Fit numeric median imputation on "
        "training data only. Preserve "
        "availability indicators. Fit categorical "
        "encoding on training data only.",

    "research_limitations": [

        "Selection bias in eligible connections",

        "Incomplete upstream route coverage",

        "Insufficient downstream route coverage",

        "Static station features may be redundant",

        "Outcome labels represent timing-based proxies",

        "Snapshot provenance requires verification",

        "Chronological holdout is not external validation"
    ]
}

with open(

    results / "final_ml_feature_configuration.json",

    "w",

    encoding="utf-8"

) as file:

    json.dump(
        configuration,
        file,
        indent=4
    )


# 17. Save research audit tables

audit.to_csv(

    results / "final_feature_quality_audit.csv",

    index=False
)

experiment_summary.to_csv(

    results / "ml_experiment_configurations.csv",

    index=False
)

print("\n" + "=" * 70)

print("FINAL DATASET SUMMARY")

print("Total ML connections:", len(final_data))

print("Baseline features:", len(baseline_features))

print("Station network features:", len(station_network))

print("Upstream features:", len(upstream_features))

print("Excluded features:", len(excluded_features))

print("Final predictor features:", len(final_features))

print("Experimental feature groups:", len(experiments))

print("Machine learning algorithms: 3")

print("Total model configurations:", len(experiments) * 3)

print("\nNO IMPUTATION OR SCALING PERFORMED")
print("NO MODEL TRAINING PERFORMED")
print("PREVIOUS DATASETS PRESERVED")
print("FINAL ML DATASETS SAVED")
print("FINAL EXPERIMENT CONFIGURATION SAVED")
print("FINAL FEATURE SELECTION COMPLETED")
