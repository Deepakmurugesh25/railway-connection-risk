
from pathlib import Path
import json
import os
import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer

from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from xgboost import XGBClassifier

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    precision_recall_curve,
    confusion_matrix,
    brier_score_loss
)

print("MACHINE LEARNING IMPLEMENTATION")
print("=" * 70)


# 1. Research folders

root = Path(__file__).resolve().parent

folder = root / "PROCESSED_DATASETS"
results = root / "RESULTS"
models = root / "MODELS"

results.mkdir(exist_ok=True)
models.mkdir(exist_ok=True)


# 2. Load final experimental configuration

with open(
    results / "final_ml_feature_configuration.json",
    encoding="utf-8"
) as file:

    config = json.load(file)

SEED = config["random_seed"]

target = config["target"]

experiments = config["experiments"]

constant_features = set(
    config["constant_training_features"]
)

JOBS = min(4, os.cpu_count() or 1)

print("\nSOFTWARE VERSIONS")

print("Pandas:", pd.__version__)
print("NumPy:", np.__version__)
print("Scikit-learn:", sklearn.__version__)
print("XGBoost:", xgboost.__version__)


# 3. Load training and validation datasets only

train = pd.read_parquet(
    folder / "final_ml_train.parquet"
)

validation = pd.read_parquet(
    folder / "final_ml_validation.parquet"
)

assert len(train) == 27663
assert len(validation) == 9022

assert train["split"].eq("train").all()

assert validation["split"].eq(
    "validation"
).all()

assert train[target].isin([0, 1]).all()

assert validation[target].isin([0, 1]).all()

assert train[target].nunique() == 2

assert validation[target].nunique() == 2

assert (
    pd.to_datetime(train["prediction_time"]).max()
    <
    pd.to_datetime(
        validation["prediction_time"]
    ).min()
)

y_train = train[target].astype(int).to_numpy()

y_val = validation[target].astype(int).to_numpy()

print("\nDATASET VERIFICATION")

print("Training connections:", len(train))

print("Validation connections:", len(validation))

print("Training positive cases:", int(y_train.sum()))

print("Validation positive cases:", int(y_val.sum()))

print("Training positive rate:", round(y_train.mean(), 4))

print("Validation positive rate:", round(y_val.mean(), 4))

print("TEST DATASET NOT LOADED")

print("\nCONSTANT PREDICTORS EXCLUDED")

print(sorted(constant_features))


# 4. Prepare data types

def prepare_features(data, numeric, categorical):

    features = numeric + categorical

    X = data[features].copy()

    for col in numeric:

        X[col] = pd.to_numeric(
            X[col], errors="raise"
        ).astype(float)

    for col in categorical:

        values = X[col].astype("string")

        X[col] = (
            values.astype(object)
            .where(values.notna(), np.nan)
        )

    return X


# 5. Build training-only preprocessing

def build_preprocessor(
    numeric,
    categorical,
    algorithm
):

    numeric_steps = [

        (
            "imputer",
            SimpleImputer(strategy="median")
        )
    ]

    if algorithm == "Logistic_Regression":

        numeric_steps.append(
            (
                "scaler",
                StandardScaler()
            )
        )

    numeric_pipeline = Pipeline(
        numeric_steps
    )

    categorical_pipeline = Pipeline([

        (
            "imputer",
            SimpleImputer(
                strategy="constant",
                fill_value="Unknown"
            )
        ),

        (
            "encoder",
            OneHotEncoder(
                handle_unknown="ignore",
                sparse_output=False
            )
        )
    ])

    return ColumnTransformer([

        (
            "numeric",
            numeric_pipeline,
            numeric
        ),

        (
            "categorical",
            categorical_pipeline,
            categorical
        )

    ], remainder="drop")


# 6. Define hyperparameter candidates

parameter_grid = {

    "Logistic_Regression": [

        {"C": 0.1},

        {"C": 1.0},

        {"C": 10.0}
    ],

    "Random_Forest": [

        {
            "n_estimators": 150,
            "max_depth": 8,
            "min_samples_leaf": 10
        },

        {
            "n_estimators": 200,
            "max_depth": 12,
            "min_samples_leaf": 5
        },

        {
            "n_estimators": 250,
            "max_depth": 18,
            "min_samples_leaf": 5
        }
    ],

    "XGBoost": [

        {
            "n_estimators": 150,
            "max_depth": 3,
            "learning_rate": 0.05
        },

        {
            "n_estimators": 200,
            "max_depth": 4,
            "learning_rate": 0.05
        },

        {
            "n_estimators": 300,
            "max_depth": 5,
            "learning_rate": 0.03
        }
    ]
}


# 7. Create machine learning algorithms

def build_model(algorithm, parameters):

    if algorithm == "Logistic_Regression":

        return LogisticRegression(

            max_iter=3000,

            solver="lbfgs",

            random_state=SEED,

            **parameters
        )

    if algorithm == "Random_Forest":

        return RandomForestClassifier(

            random_state=SEED,

            n_jobs=JOBS,

            **parameters
        )

    if algorithm == "XGBoost":

        return XGBClassifier(

            objective="binary:logistic",

            eval_metric="logloss",

            tree_method="hist",

            subsample=0.8,

            colsample_bytree=0.8,

            random_state=SEED,

            n_jobs=JOBS,

            **parameters
        )

    raise ValueError(
        f"Unknown algorithm: {algorithm}"
    )


# 8. Optimise classification threshold
# using validation data only

def select_threshold(y_true, scores):

    precision, recall, thresholds = (
        precision_recall_curve(
            y_true,
            scores
        )
    )

    if len(thresholds) == 0:

        return 0.5

    p = precision[:-1]

    r = recall[:-1]

    f1 = np.divide(

        2 * p * r,

        p + r,

        out=np.zeros_like(p),

        where=(p + r) > 0
    )

    best_index = np.argmax(f1)

    return float(thresholds[best_index])


# 9. Calculate performance metrics

def evaluate(y_true, scores, threshold):

    predictions = (
        scores >= threshold
    ).astype(int)

    tn, fp, fn, tp = confusion_matrix(

        y_true,

        predictions,

        labels=[0, 1]

    ).ravel()

    return {

        "threshold": float(threshold),

        "accuracy": float(
            accuracy_score(y_true, predictions)
        ),

        "balanced_accuracy": float(
            balanced_accuracy_score(
                y_true, predictions
            )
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

        "roc_auc": float(
            roc_auc_score(y_true, scores)
        ),

        "average_precision": float(
            average_precision_score(
                y_true, scores
            )
        ),

        "brier_score": float(
            brier_score_loss(
                y_true, scores
            )
        ),

        "true_negatives": int(tn),

        "false_positives": int(fp),

        "false_negatives": int(fn),

        "true_positives": int(tp)
    }


# 10. Prepare experiment tracking

candidate_results = []

validation_results = []

validation_predictions = []

model_registry = {}

total_configurations = (
    len(experiments) * len(parameter_grid)
)

total_fits = len(experiments) * sum(

    len(grid)

    for grid in parameter_grid.values()
)

print("\nEXPERIMENTAL DESIGN")

print("Feature groups:", len(experiments))

print("Model configurations:", total_configurations)

print("Planned candidate model fits:", total_fits)

print(
    "Validation no-skill AP reference:",
    round(y_val.mean(), 6)
)

print("Hyperparameter selection metric: Average Precision")

print("Threshold selection metric: F1-score")

print("All preprocessing fitted on training data only")


# 11. Train machine learning configurations

configuration_number = 0

for experiment, specification in experiments.items():

    numeric = [

        feature

        for feature in specification["numeric"]

        if feature not in constant_features
    ]

    categorical = [

        feature

        for feature in specification["categorical"]

        if feature not in constant_features
    ]

    features = numeric + categorical

    assert target not in features

    assert "split" not in features

    assert set(features).issubset(
        set(config["final_features"])
    )

    assert not train[features].isna().all().any()

    X_train = prepare_features(

        train,
        numeric,
        categorical
    )

    X_val = prepare_features(

        validation,
        numeric,
        categorical
    )

    print("\n" + "=" * 70)

    print("EXPERIMENT:", experiment)

    print("Predictor features:", len(features))

    for algorithm, candidates in parameter_grid.items():

        configuration_number += 1

        model_name = f"{experiment}__{algorithm}"

        print("\n" + "-" * 70)

        print(
            f"Configuration {configuration_number}"
            f"/{total_configurations}"
        )

        print("Algorithm:", algorithm)

        best_ap = -np.inf

        best_pipeline = None

        best_parameters = None

        best_scores = None

        for candidate_number, parameters in enumerate(
            candidates,
            start=1
        ):

            print(
                f"Training candidate "
                f"{candidate_number}/{len(candidates)}",
                flush=True
            )

            pipeline = Pipeline([

                (
                    "preprocessor",

                    build_preprocessor(

                        numeric,

                        categorical,

                        algorithm
                    )
                ),

                (
                    "classifier",

                    build_model(
                        algorithm,
                        parameters
                    )
                )
            ])

            # Fit using training data only

            pipeline.fit(
                X_train,
                y_train
            )

            # Validation scores

            scores = pipeline.predict_proba(
                X_val
            )[:, 1]

            assert np.isfinite(scores).all()

            ap = average_precision_score(
                y_val,
                scores
            )

            auc = roc_auc_score(
                y_val,
                scores
            )

            candidate_results.append({

                "experiment": experiment,

                "algorithm": algorithm,

                "candidate": candidate_number,

                "parameters": json.dumps(parameters),

                "predictor_count": len(features),

                "validation_average_precision":
                    float(ap),

                "validation_roc_auc":
                    float(auc)
            })

            print(
                "Validation AP:",
                round(ap, 6),
                "| ROC-AUC:",
                round(auc, 6),
                flush=True
            )

            if ap > best_ap:

                best_ap = ap

                best_pipeline = pipeline

                best_parameters = parameters.copy()

                best_scores = scores.copy()


        # 12. Select validation threshold

        threshold = select_threshold(

            y_val,

            best_scores
        )

        metrics = evaluate(

            y_val,

            best_scores,

            threshold
        )

        validation_results.append({

            "model_name": model_name,

            "experiment": experiment,

            "algorithm": algorithm,

            "predictor_count": len(features),

            "best_parameters":
                json.dumps(best_parameters),

            **metrics
        })


        # 13. Save trained model pipeline

        model_path = models / f"{model_name}.joblib"

        joblib.dump(

            best_pipeline,

            model_path,

            compress=3
        )

        model_registry[model_name] = {

            "experiment": experiment,

            "algorithm": algorithm,

            "numeric_features": numeric,

            "categorical_features": categorical,

            "predictor_count": len(features),

            "parameters": best_parameters,

            "threshold": threshold,

            "validation_average_precision":
                float(best_ap),

            "model_file":
                model_path.relative_to(root).as_posix()
        }


        # 14. Preserve validation predictions

        predictions = validation[[

            "eva",

            "station_name",

            "arrival_event_id",

            "departure_event_id",

            "prediction_time"

        ]].copy()

        predictions["model_name"] = model_name

        predictions["actual_proxy_label"] = y_val

        predictions["risk_score"] = best_scores

        predictions["classification_threshold"] = threshold

        predictions["predicted_label"] = (

            best_scores >= threshold

        ).astype(int)

        validation_predictions.append(predictions)

        print("\nSELECTED MODEL RESULTS")

        print("Best parameters:", best_parameters)

        print("Selected threshold:", round(threshold, 6))

        print("Accuracy:", round(metrics["accuracy"], 6))

        print("Precision:", round(metrics["precision"], 6))

        print("Recall:", round(metrics["recall"], 6))

        print("F1-score:", round(metrics["f1"], 6))

        print("ROC-AUC:", round(metrics["roc_auc"], 6))

        print("Average Precision:", round(best_ap, 6))

        print("MODEL PIPELINE SAVED")


# 15. Create validation leaderboard

leaderboard = pd.DataFrame(
    validation_results
)

leaderboard = leaderboard.sort_values(

    "average_precision",

    ascending=False,

    kind="stable"

).reset_index(drop=True)

leaderboard.insert(

    0,

    "validation_rank",

    np.arange(1, len(leaderboard) + 1)
)

assert len(leaderboard) == 12

assert len(candidate_results) == total_fits

assert len(model_registry) == 12

print("\n" + "=" * 70)

print("VALIDATION PERFORMANCE LEADERBOARD")

display_columns = [

    "validation_rank",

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

print(

    leaderboard[display_columns]
    .round(6)
    .to_string(index=False)
)


# 16. Identify best validation model

winner = leaderboard.iloc[0]

print("\nBEST VALIDATION MODEL")

print("Experiment:", winner["experiment"])

print("Algorithm:", winner["algorithm"])

print("Average Precision:", round(
    winner["average_precision"], 6
))

print("ROC-AUC:", round(
    winner["roc_auc"], 6
))

print("F1-score:", round(
    winner["f1"], 6
))


# 17. Save research results

pd.DataFrame(candidate_results).to_csv(

    results / "ml_hyperparameter_search.csv",

    index=False
)

leaderboard.to_csv(

    results / "ml_validation_results.csv",

    index=False
)

pd.concat(

    validation_predictions,

    ignore_index=True

).to_parquet(

    results / "ml_validation_predictions.parquet",

    index=False
)

registry = {

    "random_seed": SEED,

    "target": target,

    "prediction_horizon_minutes":
        config["prediction_horizon_minutes"],

    "selection_metric":
        "average_precision",

    "threshold_metric":
        "f1",

    "best_validation_model":
        winner["model_name"],

    "training_connections":
        len(train),

    "validation_connections":
        len(validation),

    "test_data_loaded": False,

    "probability_calibration_performed": False,

    "software_versions": {

        "pandas": pd.__version__,

        "numpy": np.__version__,

        "scikit_learn": sklearn.__version__,

        "xgboost": xgboost.__version__
    },

    "models": model_registry
}

with open(

    results / "ml_model_registry.json",

    "w",

    encoding="utf-8"

) as file:

    json.dump(

        registry,

        file,

        indent=4
    )


# 18. Final execution summary

print("\n" + "=" * 70)

print("MACHINE LEARNING EXECUTION SUMMARY")

print("Training connections:", len(train))

print("Validation connections:", len(validation))

print("Feature configurations:", len(experiments))

print("Algorithms:", len(parameter_grid))

print("Candidate models fitted:", len(candidate_results))

print("Selected model pipelines:", len(model_registry))

print("TEST DATASET NOT LOADED")

print("PREPROCESSING FITTED ON TRAINING DATA ONLY")

print("HYPERPARAMETERS SELECTED USING VALIDATION DATA")

print("THRESHOLDS SELECTED USING VALIDATION DATA")

print("12 MODEL PIPELINES SAVED")

print("VALIDATION PERFORMANCE RESULTS SAVED")

print("MODEL REGISTRY SAVED")

print("MACHINE LEARNING IMPLEMENTATION COMPLETED")
