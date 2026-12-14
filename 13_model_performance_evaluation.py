
from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    ConfusionMatrixDisplay,
    roc_curve,
    precision_recall_curve
)

from sklearn.calibration import calibration_curve
from sklearn.inspection import permutation_importance


print("FINAL MODEL PERFORMANCE EVALUATION")
print("=" * 70)


# 1. Research folders

root = Path(__file__).resolve().parent

folder = root / "PROCESSED_DATASETS"
results = root / "RESULTS"
figures = root / "FIGURES"

results.mkdir(exist_ok=True)
figures.mkdir(exist_ok=True)


# 2. Load frozen model configuration

with open(
    results / "ml_model_registry.json",
    encoding="utf-8"
) as file:

    registry = json.load(file)

with open(
    results / "final_ml_feature_configuration.json",
    encoding="utf-8"
) as file:

    config = json.load(file)

SEED = registry["random_seed"]

target = registry["target"]

primary_model = registry["best_validation_model"]

model_registry = registry["models"]

assert len(model_registry) == 12

assert registry["test_data_loaded"] is False

assert registry["selection_metric"] == "average_precision"

assert primary_model in model_registry

print("\nVALIDATION-SELECTED PRIMARY MODEL")
print(primary_model)


# 3. Load reserved test dataset

test = pd.read_parquet(
    folder / "final_ml_test.parquet"
)

validation = pd.read_parquet(
    folder / "final_ml_validation.parquet"
)

assert len(test) == 10468

assert len(validation) == 9022

assert test["split"].eq("test").all()

assert validation["split"].eq("validation").all()

assert test[target].isin([0, 1]).all()

assert test[target].nunique() == 2

test["prediction_time"] = pd.to_datetime(
    test["prediction_time"]
)

assert (
    test["prediction_time"]
    >= pd.Timestamp("2025-01-27")
).all()

assert (
    test["prediction_time"]
    < pd.Timestamp("2025-02-01")
).all()

assert (
    pd.to_datetime(
        validation["prediction_time"]
    ).max()
    < test["prediction_time"].min()
)

assert not test.duplicated([
    "eva",
    "arrival_event_id",
    "departure_event_id"
]).any()

test = test.reset_index(drop=True)

y_test = test[target].astype(int).to_numpy()

y_val = validation[target].astype(int).to_numpy()

print("\nTEST DATASET VERIFICATION")

print("Test connections:", len(test))

print("Positive cases:", int(y_test.sum()))

print("Negative cases:", int((y_test == 0).sum()))

print("Positive rate:", round(y_test.mean(), 6))

print("First prediction:", test["prediction_time"].min())

print("Last prediction:", test["prediction_time"].max())

print(
    "No-skill AP reference:",
    round(y_test.mean(), 6)
)

print(
    "Majority-class accuracy:",
    round(max(y_test.mean(), 1-y_test.mean()), 6)
)


# 4. Reproduce original feature data types

def prepare_features(data, numeric, categorical):

    X = data[numeric + categorical].copy()

    for col in numeric:

        X[col] = pd.to_numeric(
            X[col],
            errors="raise"
        ).astype(float)

    for col in categorical:

        values = X[col].astype("string")

        X[col] = (
            values.astype(object)
            .where(values.notna(), np.nan)
        )

    return X


# 5. Evaluation metrics

def evaluate(y_true, scores, threshold):

    predictions = (
        scores >= threshold
    ).astype(int)

    tn, fp, fn, tp = confusion_matrix(
        y_true,
        predictions,
        labels=[0, 1]
    ).ravel()

    both_classes = len(np.unique(y_true)) == 2

    return {

        "connections": len(y_true),

        "positive_cases": int(y_true.sum()),

        "positive_rate": float(y_true.mean()),

        "threshold": float(threshold),

        "accuracy": float(
            accuracy_score(y_true, predictions)
        ),

        "balanced_accuracy": (
            float(balanced_accuracy_score(
                y_true, predictions
            ))
            if both_classes else np.nan
        ),

        "precision": float(
            precision_score(
                y_true,
                predictions,
                zero_division=0
            )
        ),

        "recall": float(
            recall_score(
                y_true,
                predictions,
                zero_division=0
            )
        ),

        "f1": float(
            f1_score(
                y_true,
                predictions,
                zero_division=0
            )
        ),

        "roc_auc": (
            float(roc_auc_score(y_true, scores))
            if both_classes else np.nan
        ),

        "average_precision": (
            float(average_precision_score(
                y_true, scores
            ))
            if both_classes else np.nan
        ),

        "brier_score": float(
            brier_score_loss(y_true, scores)
        ),

        "true_negatives": int(tn),

        "false_positives": int(fp),

        "false_negatives": int(fn),

        "true_positives": int(tp)
    }


# 6. Helper function for saving figures

def save_figure(fig, filename):

    fig.tight_layout()

    fig.savefig(
        figures / filename,
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)

    print("Figure saved:", filename)


# 7. Evaluate all saved model pipelines

test_results = []

test_predictions = []

station_results = []

scores_by_model = {}

thresholds_by_model = {}

loaded_models = {}

allowed_features = set(config["final_features"])

constant_features = set(
    config["constant_training_features"]
)

for number, (name, specification) in enumerate(
    model_registry.items(),
    start=1
):

    print("\n" + "-" * 70)

    print(
        f"EVALUATING MODEL {number}/12:",
        name,
        flush=True
    )

    numeric = specification["numeric_features"]

    categorical = specification[
        "categorical_features"
    ]

    features = numeric + categorical

    assert target not in features

    assert "split" not in features

    assert set(features).issubset(allowed_features)

    assert not set(features) & constant_features

    threshold = float(specification["threshold"])

    assert 0 <= threshold <= 1

    X_test = prepare_features(
        test,
        numeric,
        categorical
    )

    # Load only our own locally saved model files.

    pipeline = joblib.load(
        root / specification["model_file"]
    )

    assert np.array_equal(
        pipeline.classes_,
        np.array([0, 1])
    )

    # No model fitting or threshold optimisation.

    scores = pipeline.predict_proba(
        X_test
    )[:, 1]

    assert np.isfinite(scores).all()

    assert ((scores >= 0) & (scores <= 1)).all()

    scores_by_model[name] = scores

    thresholds_by_model[name] = threshold

    loaded_models[name] = pipeline

    metrics = evaluate(
        y_test,
        scores,
        threshold
    )

    test_results.append({

        "model_name": name,

        "experiment": specification["experiment"],

        "algorithm": specification["algorithm"],

        "predictor_count": len(features),

        "validation_average_precision":
            specification["validation_average_precision"],

        "primary_validation_model":
            name == primary_model,

        **metrics
    })

    print("Accuracy:", round(metrics["accuracy"], 6))

    print("Precision:", round(metrics["precision"], 6))

    print("Recall:", round(metrics["recall"], 6))

    print("F1-score:", round(metrics["f1"], 6))

    print("ROC-AUC:", round(metrics["roc_auc"], 6))

    print(
        "Average Precision:",
        round(metrics["average_precision"], 6)
    )

    print(
        "Brier score:",
        round(metrics["brier_score"], 6)
    )

    # Save connection-level predictions for Phase 14.

    metadata = [
        col for col in config["metadata"]
        if col in test.columns
    ]

    metadata += [
        col for col in [
            "eva",
            "scheduled_transfer_minutes",
            "upstream_available"
        ]
        if col not in metadata
    ]

    predictions = test[metadata].copy()

    predictions["model_name"] = name

    predictions["actual_proxy_label"] = y_test

    predictions["risk_score"] = scores

    predictions["classification_threshold"] = threshold

    predictions["predicted_label"] = (
        scores >= threshold
    ).astype(int)

    test_predictions.append(predictions)

    # Station-wise model evaluation.

    for station, subset in test.groupby(
        "station_name"
    ):

        idx = subset.index.to_numpy()

        station_metrics = evaluate(
            y_test[idx],
            scores[idx],
            threshold
        )

        station_results.append({

            "model_name": name,

            "experiment": specification["experiment"],

            "algorithm": specification["algorithm"],

            "station_name": station,

            **station_metrics
        })


# 8. Generate complete test leaderboard

leaderboard = pd.DataFrame(test_results)

assert len(leaderboard) == 12

leaderboard = leaderboard.sort_values(
    "average_precision",
    ascending=False,
    kind="stable"
).reset_index(drop=True)

leaderboard.insert(
    0,
    "descriptive_test_rank",
    np.arange(1, len(leaderboard) + 1)
)

display_columns = [
    "descriptive_test_rank",
    "experiment",
    "algorithm",
    "predictor_count",
    "accuracy",
    "precision",
    "recall",
    "f1",
    "roc_auc",
    "average_precision",
    "brier_score"
]

print("\n" + "=" * 70)

print("FINAL TEST PERFORMANCE LEADERBOARD")

print(
    leaderboard[display_columns]
    .round(6)
    .to_string(index=False)
)

print(
    "\nTest ranking is descriptive only."
)

print(
    "Primary model remains selected by validation."
)

leaderboard.to_csv(
    results / "ml_test_results.csv",
    index=False
)

pd.concat(
    test_predictions,
    ignore_index=True
).to_parquet(
    results / "ml_test_predictions.parquet",
    index=False
)

station_table = pd.DataFrame(station_results)

station_table.to_csv(
    results / "ml_station_test_results.csv",
    index=False
)

leaderboard[[
    "model_name",
    "true_negatives",
    "false_positives",
    "false_negatives",
    "true_positives"
]].to_csv(
    results / "ml_test_confusion_matrices.csv",
    index=False
)


# 9. Primary model performance

primary = leaderboard.loc[
    leaderboard["model_name"] == primary_model
].iloc[0]

print("\nPRIMARY MODEL TEST RESULTS")

print("Primary model:", primary_model)

for metric in [
    "accuracy",
    "balanced_accuracy",
    "precision",
    "recall",
    "f1",
    "roc_auc",
    "average_precision",
    "brier_score"
]:

    print(
        metric,
        ":",
        round(primary[metric], 6)
    )

primary.to_frame().T.to_csv(
    results / "ml_primary_model_test_results.csv",
    index=False
)


# 10. Figure 1: Test average precision leaderboard

plot_data = leaderboard.sort_values(
    "average_precision"
)

labels = (
    plot_data["experiment"].str[0]
    + " - "
    + plot_data["algorithm"].str.replace("_", " ")
)

fig, ax = plt.subplots(figsize=(11, 8))

bars = ax.barh(
    labels,
    plot_data["average_precision"],
    color=[
        "#287D61" if name == primary_model
        else "#527BA5"
        for name in plot_data["model_name"]
    ]
)

ax.bar_label(
    bars,
    fmt="%.3f",
    padding=4
)

ax.axvline(
    y_test.mean(),
    color="grey",
    linestyle="--",
    label="No-skill AP reference"
)

ax.set_xlim(
    0,
    min(
        1,
        plot_data["average_precision"].max() + 0.12
    )
)

ax.set_xlabel("Average Precision")

ax.set_title(
    "Held-out Test Performance of 12 Model Configurations"
)

ax.legend()

save_figure(
    fig,
    "13_01_test_average_precision.png"
)


# 11. Figure 2: ROC curves

fig, axes = plt.subplots(
    2, 2,
    figsize=(12, 10)
)

for ax, experiment in zip(
    axes.flat,
    config["experiments"]
):

    for name, spec in model_registry.items():

        if spec["experiment"] != experiment:

            continue

        scores = scores_by_model[name]

        fpr, tpr, _ = roc_curve(
            y_test,
            scores
        )

        auc = roc_auc_score(
            y_test,
            scores
        )

        ax.plot(
            fpr,
            tpr,
            label=(
                spec["algorithm"].replace("_", " ")
                + f" ({auc:.3f})"
            )
        )

    ax.plot(
        [0, 1],
        [0, 1],
        linestyle="--",
        color="grey"
    )

    ax.set_title(experiment.replace("_", " "))

    ax.set_xlabel("False positive rate")

    ax.set_ylabel("True positive rate")

    ax.legend(fontsize=8, loc="lower right")

fig.suptitle("Test ROC Curves")

save_figure(
    fig,
    "13_02_test_roc_curves.png"
)


# 12. Figure 3: Precision-recall curves

fig, axes = plt.subplots(
    2, 2,
    figsize=(12, 10)
)

for ax, experiment in zip(
    axes.flat,
    config["experiments"]
):

    for name, spec in model_registry.items():

        if spec["experiment"] != experiment:

            continue

        scores = scores_by_model[name]

        precision, recall, _ = precision_recall_curve(
            y_test,
            scores
        )

        ap = average_precision_score(
            y_test,
            scores
        )

        ax.plot(
            recall,
            precision,
            label=(
                spec["algorithm"].replace("_", " ")
                + f" ({ap:.3f})"
            )
        )

    ax.axhline(
        y_test.mean(),
        color="grey",
        linestyle="--"
    )

    ax.set_title(experiment.replace("_", " "))

    ax.set_xlabel("Recall")

    ax.set_ylabel("Precision")

    ax.legend(fontsize=8)

    ax.set_ylim(0, 1.05)

fig.suptitle("Test Precision-Recall Curves")

save_figure(
    fig,
    "13_03_test_precision_recall_curves.png"
)


# 13. Figure 4: Primary model confusion matrix

primary_scores = scores_by_model[primary_model]

primary_threshold = thresholds_by_model[primary_model]

primary_predictions = (
    primary_scores >= primary_threshold
).astype(int)

fig, ax = plt.subplots(figsize=(7, 6))

ConfusionMatrixDisplay.from_predictions(

    y_test,

    primary_predictions,

    labels=[0, 1],

    display_labels=[
        "Feasible",
        "Potentially missed"
    ],

    cmap="Blues",

    colorbar=False,

    ax=ax
)

ax.set_title(
    "Validation-selected Primary Model\n"
    "Held-out Test Confusion Matrix"
)

save_figure(
    fig,
    "13_04_primary_confusion_matrix.png"
)


# 14. Figure 5: Probability reliability analysis
# No probability calibration model is fitted.

calibration_records = []

primary_algorithm = model_registry[
    primary_model
]["algorithm"]

fig, ax = plt.subplots(figsize=(9, 7))

ax.plot(
    [0, 1],
    [0, 1],
    linestyle="--",
    color="grey",
    label="Perfect calibration"
)

for name, spec in model_registry.items():

    if spec["algorithm"] != primary_algorithm:

        continue

    scores = scores_by_model[name]

    observed, predicted = calibration_curve(
        y_test,
        scores,
        n_bins=10,
        strategy="quantile"
    )

    ax.plot(
        predicted,
        observed,
        marker="o",
        label=spec["experiment"]
    )

    for p, o in zip(predicted, observed):

        calibration_records.append({

            "model_name": name,

            "mean_predicted_score": float(p),

            "observed_positive_fraction": float(o)
        })

ax.set_xlabel("Mean predicted risk score")

ax.set_ylabel("Observed positive-label fraction")

ax.set_title(
    "Reliability of Uncalibrated Model Scores"
)

ax.legend()

save_figure(
    fig,
    "13_05_probability_reliability.png"
)

pd.DataFrame(calibration_records).to_csv(
    results / "ml_test_calibration_curve.csv",
    index=False
)


# 15. Compare network feature contributions

comparison_records = []

pairs = [

    (
        "B_station_network",
        "A_baseline"
    ),

    (
        "C_upstream_schedule",
        "A_baseline"
    ),

    (
        "D_network_aware",
        "A_baseline"
    ),

    (
        "D_network_aware",
        "C_upstream_schedule"
    )
]

for algorithm in [
    "Logistic_Regression",
    "Random_Forest",
    "XGBoost"
]:

    for enhanced, reference in pairs:

        enhanced_name = f"{enhanced}__{algorithm}"

        reference_name = f"{reference}__{algorithm}"

        enhanced_row = leaderboard.loc[
            leaderboard["model_name"] == enhanced_name
        ].iloc[0]

        reference_row = leaderboard.loc[
            leaderboard["model_name"] == reference_name
        ].iloc[0]

        comparison_records.append({

            "algorithm": algorithm,

            "enhanced_experiment": enhanced,

            "reference_experiment": reference,

            "enhanced_model": enhanced_name,

            "reference_model": reference_name,

            "delta_average_precision": (
                enhanced_row["average_precision"]
                - reference_row["average_precision"]
            ),

            "delta_roc_auc": (
                enhanced_row["roc_auc"]
                - reference_row["roc_auc"]
            ),

            "delta_f1": (
                enhanced_row["f1"]
                - reference_row["f1"]
            )
        })

comparisons = pd.DataFrame(comparison_records)

comparisons.to_csv(
    results / "ml_network_feature_comparison.csv",
    index=False
)

print("\nNETWORK FEATURE COMPARISON")

print(
    comparisons[[
        "algorithm",
        "enhanced_experiment",
        "reference_experiment",
        "delta_average_precision",
        "delta_roc_auc",
        "delta_f1"
    ]].round(6).to_string(index=False)
)


# 16. Figure 6: Network contribution comparison

network_comparison = comparisons[
    comparisons["reference_experiment"] == "A_baseline"
].pivot(
    index="enhanced_experiment",
    columns="algorithm",
    values="delta_average_precision"
)

fig, ax = plt.subplots(figsize=(11, 7))

network_comparison.plot(
    kind="bar",
    ax=ax
)

ax.axhline(
    0,
    color="black",
    linewidth=1
)

ax.set_title(
    "Change in Test Average Precision Relative to Baseline"
)

ax.set_ylabel("Difference in Average Precision")

ax.set_xlabel("Feature experiment")

ax.tick_params(
    axis="x",
    rotation=15
)

ax.legend(title="Algorithm")

save_figure(
    fig,
    "13_06_network_feature_contribution.png"
)


# 17. Figure 7: Station-wise primary model performance

primary_station = station_table[
    station_table["model_name"] == primary_model
].copy()

print("\nPRIMARY MODEL STATION-WISE PERFORMANCE")

print(
    primary_station[[
        "station_name",
        "connections",
        "positive_rate",
        "average_precision",
        "roc_auc",
        "f1"
    ]].round(6).to_string(index=False)
)

fig, ax = plt.subplots(figsize=(10, 6))

primary_station.set_index(
    "station_name"
)[[
    "average_precision",
    "roc_auc",
    "f1"
]].plot(
    kind="bar",
    ax=ax
)

ax.set_ylim(0, 1.05)

ax.set_ylabel("Performance score")

ax.set_xlabel("Pilot railway station")

ax.set_title(
    "Station-wise Test Performance of Primary Model"
)

ax.tick_params(axis="x", rotation=10)

save_figure(
    fig,
    "13_07_station_performance.png"
)


# 18. Exploratory paired day-block bootstrap
#
# Entire prediction dates are sampled together.
# Only five dates are available, so uncertainty
# intervals are descriptive and potentially unstable.

days = test["prediction_time"].dt.normalize()

day_groups = [
    np.flatnonzero(days.eq(day).to_numpy())
    for day in sorted(days.unique())
]

rng = np.random.default_rng(SEED)

N_BOOTSTRAP = 500

bootstrap_records = []

comparison_bootstrap = []

print("\nDAY-BLOCK BOOTSTRAP")

print("Available day blocks:", len(day_groups))

print("Planned bootstrap replicates:", N_BOOTSTRAP)

for replicate in range(N_BOOTSTRAP):

    sampled_days = rng.integers(
        0,
        len(day_groups),
        size=len(day_groups)
    )

    idx = np.concatenate([
        day_groups[i]
        for i in sampled_days
    ])

    y = y_test[idx]

    if len(np.unique(y)) != 2:

        continue

    replicate_ap = {}

    for name, scores in scores_by_model.items():

        ap = average_precision_score(
            y,
            scores[idx]
        )

        replicate_ap[name] = ap

        bootstrap_records.append({

            "replicate": replicate,

            "model_name": name,

            "average_precision": float(ap)
        })

    for record in comparison_records:

        enhanced_name = record["enhanced_model"]

        reference_name = record["reference_model"]

        comparison_bootstrap.append({

            "replicate": replicate,

            "enhanced_model": enhanced_name,

            "reference_model": reference_name,

            "delta_average_precision": (
                replicate_ap[enhanced_name]
                - replicate_ap[reference_name]
            )
        })

    if (replicate + 1) % 100 == 0:

        print(
            "Bootstrap completed:",
            replicate + 1,
            flush=True
        )


# 19. Summarise exploratory uncertainty intervals

boot = pd.DataFrame(bootstrap_records)

intervals = []

for name, subset in boot.groupby("model_name"):

    values = subset["average_precision"]

    observed_ap = leaderboard.loc[
        leaderboard["model_name"] == name,
        "average_precision"
    ].iloc[0]

    intervals.append({

        "model_name": name,

        "observed_average_precision": observed_ap,

        "lower_95_percentile":
            np.percentile(values, 2.5),

        "upper_95_percentile":
            np.percentile(values, 97.5),

        "valid_replicates": len(values),

        "day_blocks": len(day_groups),

        "interpretation":
            "Exploratory; only five test-day blocks"
    })

interval_table = pd.DataFrame(intervals)

interval_table.to_csv(
    results / "ml_test_bootstrap_intervals.csv",
    index=False
)

paired_boot = pd.DataFrame(comparison_bootstrap)

paired_intervals = []

for keys, subset in paired_boot.groupby([
    "enhanced_model",
    "reference_model"
]):

    values = subset["delta_average_precision"]

    paired_intervals.append({

        "enhanced_model": keys[0],

        "reference_model": keys[1],

        "lower_95_percentile":
            np.percentile(values, 2.5),

        "upper_95_percentile":
            np.percentile(values, 97.5),

        "valid_replicates": len(values),

        "day_blocks": len(day_groups)
    })

pd.DataFrame(paired_intervals).to_csv(
    results / "ml_paired_network_bootstrap.csv",
    index=False
)

print("\nPRIMARY MODEL EXPLORATORY AP INTERVAL")

print(
    interval_table[
        interval_table["model_name"] == primary_model
    ].to_string(index=False)
)


# 20. Feature importance analysis
#
# Permutation importance is computed on validation
# data for interpretation, not further model selection.

importance_records = []

network_counterpart = (
    "D_network_aware__" + primary_algorithm
)

importance_models = list(dict.fromkeys([
    primary_model,
    network_counterpart
]))

for name in importance_models:

    print(
        "\nPERMUTATION IMPORTANCE:",
        name,
        flush=True
    )

    spec = model_registry[name]

    numeric = spec["numeric_features"]

    categorical = spec["categorical_features"]

    X_val = prepare_features(
        validation,
        numeric,
        categorical
    )

    importance = permutation_importance(

        loaded_models[name],

        X_val,

        y_val,

        scoring="average_precision",

        n_repeats=5,

        random_state=SEED,

        n_jobs=1
    )

    for feature, mean, std in zip(
        numeric + categorical,
        importance.importances_mean,
        importance.importances_std
    ):

        importance_records.append({

            "model_name": name,

            "feature": feature,

            "mean_ap_decrease": float(mean),

            "permutation_std": float(std),

            "evaluation_partition": "validation"
        })

importance_table = pd.DataFrame(
    importance_records
)

importance_table.to_csv(
    results / "ml_validation_permutation_importance.csv",
    index=False
)

primary_importance = importance_table[
    importance_table["model_name"] == primary_model
].sort_values(
    "mean_ap_decrease"
)

fig, ax = plt.subplots(figsize=(10, 8))

ax.barh(
    primary_importance["feature"],
    primary_importance["mean_ap_decrease"],
    xerr=primary_importance["permutation_std"],
    color="#527BA5"
)

ax.axvline(
    0,
    color="black",
    linewidth=1
)

ax.set_xlabel(
    "Mean decrease in validation Average Precision"
)

ax.set_title(
    "Primary Model Permutation Feature Importance"
)

save_figure(
    fig,
    "13_08_validation_feature_importance.png"
)

print("\nPRIMARY MODEL TOP FEATURES")

print(
    primary_importance.sort_values(
        "mean_ap_decrease",
        ascending=False
    ).head(10).to_string(index=False)
)


# 21. Figure 9: Validation versus test performance

fig, ax = plt.subplots(figsize=(12, 8))

comparison_plot = leaderboard.copy()

comparison_plot["label"] = (
    comparison_plot["experiment"].str[0]
    + " - "
    + comparison_plot["algorithm"].str.replace("_", " ")
)

comparison_plot.set_index(
    "label"
)[[
    "validation_average_precision",
    "average_precision"
]].rename(
    columns={
        "validation_average_precision": "Validation",
        "average_precision": "Test"
    }
).plot(
    kind="barh",
    ax=ax
)

ax.set_xlabel("Average Precision")

ax.set_title(
    "Validation and Chronological Test Performance"
)

save_figure(
    fig,
    "13_09_validation_vs_test.png"
)


# 22. Save evaluation configuration

evaluation_summary = {

    "primary_model": primary_model,

    "test_connections": len(test),

    "positive_test_connections": int(y_test.sum()),

    "test_positive_rate": float(y_test.mean()),

    "models_evaluated": len(leaderboard),

    "primary_test_average_precision":
        float(primary["average_precision"]),

    "primary_test_roc_auc":
        float(primary["roc_auc"]),

    "primary_test_f1":
        float(primary["f1"]),

    "primary_test_accuracy":
        float(primary["accuracy"]),

    "no_skill_average_precision":
        float(y_test.mean()),

    "model_retraining_performed": False,

    "test_threshold_optimisation_performed": False,

    "probability_calibration_performed": False,

    "bootstrap_replicates": N_BOOTSTRAP,

    "bootstrap_day_blocks": len(day_groups),

    "feature_importance_partition": "validation",

    "research_limitations": [

        "Outcomes represent timing-based connection proxies",

        "Eligible connection selection bias",

        "Only three pilot stations evaluated",

        "Only five chronological test dates",

        "Day-block bootstrap intervals are exploratory",

        "Dependence may extend across day boundaries",

        "Earlier dataset-wide exploratory analysis included test dates",

        "Risk scores are not explicitly calibrated",

        "Correlated predictors may affect permutation importance",

        "Snapshot provenance requires verification",

        "No external or unseen-station validation"
    ]
}

with open(
    results / "ml_test_evaluation_summary.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        evaluation_summary,
        file,
        indent=4
    )


# 23. Final execution summary

print("\n" + "=" * 70)

print("MODEL PERFORMANCE EVALUATION SUMMARY")

print("Test connections:", len(test))

print("Models evaluated:", len(leaderboard))

print("Primary model:", primary_model)

print(
    "Primary test AP:",
    round(primary["average_precision"], 6)
)

print(
    "Primary test ROC-AUC:",
    round(primary["roc_auc"], 6)
)

print(
    "Primary test F1:",
    round(primary["f1"], 6)
)

print(
    "Primary test accuracy:",
    round(primary["accuracy"], 6)
)

print("NO MODEL RETRAINING PERFORMED")

print("NO TEST THRESHOLD OPTIMISATION PERFORMED")

print("VALIDATION-SELECTED PRIMARY MODEL PRESERVED")

print("TEST PREDICTIONS SAVED")

print("STATION PERFORMANCE RESULTS SAVED")

print("NETWORK FEATURE COMPARISONS SAVED")

print("EXPLORATORY BOOTSTRAP INTERVALS SAVED")

print("FEATURE IMPORTANCE RESULTS SAVED")

print("9 RESEARCH FIGURES GENERATED")

print("MODEL PERFORMANCE EVALUATION COMPLETED")
