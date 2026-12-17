"""Score candidate rows with the frozen registry model; this script never fits a model."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("--research-root", type=Path, required=True)
parser.add_argument("--input", type=Path, required=True, help="CSV or Parquet with the original 15 predictor columns")
parser.add_argument("--output", type=Path, required=True, help="New CSV path; existing files are never overwritten")
parser.add_argument("--mode", choices=("live_shadow", "offline_replay"), required=True)
args = parser.parse_args()

root = args.research_root.resolve()
source = args.input.resolve()
out = args.output.resolve()
if out.exists():
    parser.error(f"Refusing to overwrite existing output: {out}")
if source == out:
    parser.error("Input and output paths must differ")
registry_path = root / "RESULTS" / "ml_model_registry.json"
registry = json.loads(registry_path.read_text(encoding="utf-8-sig"))
model_name = "C_upstream_schedule__Random_Forest"
spec = registry["models"][model_name]
features = list(spec["numeric_features"]) + list(spec["categorical_features"])
if spec.get("predictor_count") != 15 or len(features) != 15 or len(set(features)) != 15:
    raise SystemExit("Frozen registry does not define the expected 15 unique predictors")
model_path = root / spec["model_file"]
with model_path.open("rb") as stream:
    model_sha = hashlib.file_digest(stream, "sha256").hexdigest()
model = joblib.load(model_path)
model_features = list(getattr(model, "feature_names_in_", []))
if model_features != features or getattr(model, "n_features_in_", None) != 15:
    raise SystemExit("Loaded model feature contract does not match the frozen registry")

if source.suffix.lower() == ".parquet":
    data = pd.read_parquet(source)
elif source.suffix.lower() == ".csv":
    data = pd.read_csv(source, dtype={"eva": "string"})
else:
    parser.error("Input must be .csv or .parquet")
missing = [column for column in features if column not in data.columns]
if missing:
    raise SystemExit("Required frozen predictor columns missing: " + ", ".join(missing))
if data.empty:
    raise SystemExit("No candidate rows; no scores computed")

live_started = dt.datetime.now(dt.timezone.utc)
feature_received = scheduled_arrival = cutoff = None
if args.mode == "live_shadow":
    live_fields = ["eva", "arrival_event_id", "departure_event_id", "latest_feature_received_utc", "scheduled_arrival_utc"]
    absent = [column for column in live_fields if column not in data.columns]
    if absent:
        raise SystemExit("Live shadow mode requires: " + ", ".join(absent))
    keys = data[["eva", "arrival_event_id", "departure_event_id"]]
    if keys.isna().any().any() or keys.astype("string").apply(lambda col: col.str.strip().eq("")).any().any() or keys.astype("string").duplicated().any():
        raise SystemExit("Live shadow event identifiers must be complete and unique")
    def parse_timezone_aware(values, column):
        parsed = []
        for value in values:
            try:
                timestamp = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            except ValueError as error:
                raise SystemExit(f"Invalid ISO timestamp in {column}") from error
            if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise SystemExit(f"Timezone required in {column}")
            parsed.append(timestamp)
        return pd.to_datetime(parsed, utc=True)

    feature_received = parse_timezone_aware(data["latest_feature_received_utc"], "latest_feature_received_utc")
    scheduled_arrival = parse_timezone_aware(data["scheduled_arrival_utc"], "scheduled_arrival_utc")
    if (feature_received > pd.Timestamp(live_started)).any():
        raise SystemExit("A feature receipt timestamp is later than scoring start")
    cutoff = scheduled_arrival - pd.Timedelta(minutes=15)

scores = np.asarray(model.predict_proba(data.loc[:, features])[:, 1], dtype=float)
logged_at = dt.datetime.now(dt.timezone.utc)
if args.mode == "live_shadow":
    if (feature_received > pd.Timestamp(logged_at)).any() or (pd.Timestamp(logged_at) > cutoff).any():
        raise SystemExit("Live shadow scoring missed the frozen 15-minute cutoff; no output written")
if len(scores) != len(data) or not np.isfinite(scores).all() or ((scores < 0) | (scores > 1)).any():
    raise SystemExit("Model produced invalid probability scores")

identifiers = [
    "eva", "arrival_event_id", "departure_event_id", "arrival_trip_id", "departure_trip_id",
    "arrival_planned_time", "departure_planned_time", "prediction_time", "split",
]
columns = [column for column in identifiers if column in data.columns]
result = data.loc[:, columns].copy()
if args.mode == "live_shadow":
    result["latest_feature_received_utc"] = feature_received.astype("string")
    result["scheduled_arrival_utc"] = scheduled_arrival.astype("string")
    result["cutoff_utc"] = cutoff.astype("string")
    result["prediction_logged_utc"] = logged_at.isoformat()
result["risk_score"] = scores
result["predicted_positive"] = (scores >= float(spec["threshold"])).astype("int8")
result["classification_threshold"] = float(spec["threshold"])
result["model_name"] = model_name
result["model_sha256"] = model_sha
result["scored_at_utc"] = logged_at.isoformat()
result["scoring_mode"] = args.mode
out.parent.mkdir(parents=True, exist_ok=True)
result.to_csv(out, index=False)
print(json.dumps({
    "rows_scored": len(result),
    "model_name": model_name,
    "predictor_count": len(features),
    "model_sha256": model_sha,
    "threshold": float(spec["threshold"]),
    "scoring_mode": args.mode,
    "output": str(out),
}, indent=2))

