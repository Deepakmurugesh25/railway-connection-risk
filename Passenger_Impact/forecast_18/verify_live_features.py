"""Verify the locked 18 December 2026 pilot directly from the saved plan XML.

Run with Python, DuckDB, pandas, joblib and the original scikit-learn version.
No collector, feature adapter, outcome file, network connection or model fit is used.
"""
import csv
import datetime as dt
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import joblib
import pandas as pd
import sklearn


HERE = Path(__file__).resolve().parent
import sys
ROOT = Path(sys.argv[1]).resolve()
HERE = Path(sys.argv[2]).resolve()
REGISTRY = ROOT / "RESULTS/ml_model_registry.json"
PLANS = ROOT / "PROCESSED_DATASETS/regional_planned_events.parquet"
MODEL = "C_upstream_schedule__Random_Forest"
MODEL_FILE = ROOT / "MODELS" / (MODEL + ".joblib")
MODEL_HASH = "007a960730145f82f6fadb25cd87ed6c8b79948f70656f5a3376ec538a36e228"
LOCK_HASH = "bda3f154e9e32081b02758e8732dfcc1a65fadd5edddefceeda757fe1edff6bd"
ARCHIVE_HASH = "0930feb2acadbb6d6e02a551c1851c6a3564086941cca56e282d4d5562bd619d"
BERLIN = ZoneInfo("Europe/Berlin")
ISO = dt.datetime.fromisoformat
KEY = ("eva", "arrival_event_id", "departure_event_id")
TOL = 1e-12


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def table(filename):
    with (HERE / filename).open(encoding="utf-8-sig", newline="") as stream:
        items = list(csv.DictReader(stream))
    result = {tuple(row[k] for k in KEY): row for row in items}
    check(len(result) == len(items) > 0, f"Empty or duplicate keys in {filename}")
    return result


def planned(text):
    if not text:
        return None
    stamp = dt.datetime.strptime(text, "%y%m%d%H%M").replace(tzinfo=BERLIN)
    check(stamp.date() == dt.date(2026, 12, 18), "Unexpected pilot date")
    return stamp


def read_events(protocol, names):
    manifest = protocol["plan_hashes"]
    events, metadata = {}, {}
    for path in sorted((HERE / "original_xml").glob("plan_*.xml")):
        meta = read(path.with_suffix(".json"))
        url = meta["url"]
        if url not in manifest:
            continue
        eva, received = meta["eva"], ISO(meta["received"])
        check(url not in metadata and sha(path) == meta["sha256"] == manifest[url],
              f"Duplicate or changed plan {path.name}")
        check(url == protocol["source"] + f"plan/{int(eva)}/{meta['hour']}"
              and ISO(meta["start"]) <= received <= ISO(protocol["created_utc"])
              and abs((ISO(meta["server_date"]) - received).total_seconds()) < 120,
              f"Invalid metadata for {path.name}")
        tree = ET.parse(path).getroot()
        check(tree.tag == "timetable" and tree.get("station") == meta["station"]
              and eva in names[meta["station"]], f"Station mismatch in {path.name}")
        metadata[url] = sha(path.with_suffix(".json"))
        for stop in tree.findall("s"):
            label = stop.find("tl")
            if label is None or label.get("c") not in protocol["region_types"]:
                continue
            sid = stop.attrib["id"]
            trip, seq = sid.rsplit("-", 1)
            a, d = (node.attrib if node is not None else {}
                    for node in (stop.find("ar"), stop.find("dp")))
            row = dict(eva=eva, id=sid, trip=trip, seq=int(seq), kind=label.get("c"),
                       arr=planned(a.get("pt")), dep=planned(d.get("pt")),
                       ap=a.get("pp", "").strip(), dp=d.get("pp", "").strip(),
                       path=a["ppth"].split("|") if a.get("ppth") else [],
                       a_cancel=a.get("ps") == "c", d_cancel=d.get("ps") == "c",
                       received=received, digest=meta["sha256"])
            if (eva, sid) not in events or received < events[eva, sid]["received"]:
                events[eva, sid] = row
    check(metadata.keys() == manifest.keys(), "Some locked plans are absent")
    return list(events.values()), metadata


def resolve_upstream(arrival, events, names):
    # Select from captured trip events by sequence first, independently of ppth.
    before = [s for s in events if s["trip"] == arrival["trip"]
              and s["eva"] != arrival["eva"] and s["seq"] < arrival["seq"]
              and (s["arr"] or s["dep"]) <= (s["dep"] or s["arr"]) <= arrival["arr"]]
    latest = max((s["seq"] for s in before), default=None)
    nearest = [s for s in before if s["seq"] == latest]
    check(len(nearest) <= 1, "Ambiguous upstream sequence")
    u = nearest[0] if nearest else None
    # Cross-check that a still nearer monitored station has not gone uncollected.
    check(len(arrival["path"]) == arrival["seq"] - 1, "Incomplete path")
    for seq, name in reversed(list(enumerate(arrival["path"], 1))):
        ev = names[name] - {arrival["eva"]}
        if ev:
            check(u and ev == {u["eva"]} and u["seq"] == seq, "Unverified upstream plan")
            return u
    check(u is None, "Trip sequence contradicts complete path")
    return None


def rebuild(events, names, protocol):
    lower, upper = map(ISO, protocol["window_berlin_half_open"])
    result = {}
    for a in events:
        if a["eva"] not in protocol["planned_sites"] or not a["arr"] or not lower <= a["arr"] < upper:
            continue
        u = resolve_upstream(a, events, names)
        t = a["arr"]
        cutoff = t - dt.timedelta(minutes=15)
        for d in events:
            if not d["dep"] or d["eva"] != a["eva"] or d["trip"] == a["trip"]:
                continue
            minutes = (d["dep"] - t).total_seconds() / 60
            if not 5 <= minutes <= 60:
                continue
            check(a["ap"] and d["dp"], "Missing planned platform in locked cohort")
            source = [a, d] + ([u] if u else [])
            latest = max(s["received"] for s in source)
            historical = all((s["arr"] or s["dep"]).replace(minute=0) <= cutoff for s in source)
            x = dict(scheduled_transfer_minutes=minutes, arrival_hour=t.hour,
                     departure_hour=d["dep"].hour, day_of_week=t.weekday(),
                     is_weekend=int(t.weekday() > 4), is_peak_hour=int(t.hour in (7, 8, 9, 16, 17, 18)),
                     hour_sin=math.sin(math.pi*t.hour/12), hour_cos=math.cos(math.pi*t.hour/12),
                     upstream_available=int(u is not None),
                     upstream_sequence_gap=a["seq"]-u["seq"] if u else None,
                     upstream_scheduled_travel_minutes=(t-(u["dep"] or u["arr"])).total_seconds()/60 if u else None,
                     eva=a["eva"], arrival_train_type=a["kind"], departure_train_type=d["kind"],
                     platform_group="Same" if a["ap"] == d["dp"] else "Different")
            key = a["eva"], a["id"], d["id"]
            check(key not in result, "Duplicate generated key")
            result[key] = (x, a, d, u, latest, cutoff, historical)
    return result


def verify():
    check(sha(HERE / "predictions_lock.json") == LOCK_HASH and sha(PLANS) == ARCHIVE_HASH,
          "Prediction lock or archived station source changed")
    lock = read(HERE / "predictions_lock.json")
    closed = ISO(lock["closed_utc"])
    expected = {"protocol.json", "inputs.csv", "exclusions.json", "predictions.csv"}
    check(lock["sha256"].keys() == expected and
          all(sha(HERE / k) == v for k, v in lock["sha256"].items()), "Locked files changed")
    protocol = read(HERE / "protocol.json")
    check(read(HERE / "exclusions.json") == [], "This audit expects the frozen zero-exclusion cohort")
    check(sha(REGISTRY) == protocol["hashes"]["model_registry"]
          and sha(MODEL_FILE) == MODEL_HASH == protocol["hashes"]["frozen_model"], "Model or registry changed")
    spec = read(REGISTRY)["models"][MODEL]
    columns = spec["numeric_features"] + spec["categorical_features"]
    check(len(columns) == 15 and columns == protocol["features"]
          and spec["threshold"] == protocol["threshold"], "Feature contract changed")
    names = defaultdict(set)
    with duckdb.connect(":memory:") as db:
        for eva, name in db.execute("SELECT DISTINCT eva,xml_station_name FROM read_parquet(?)",
                                    [str(PLANS)]).fetchall():
            names[name].add(eva)
    events, metadata = read_events(protocol, names)
    rebuilt = rebuild(events, names, protocol)
    inputs, predictions = table("inputs.csv"), table("predictions.csv")
    check(inputs.keys() == predictions.keys() == rebuilt.keys(), "Candidate key mismatch")
    leads, waits, log_leads, log_waits = [], [], [], []
    for key, (x, a, d, u, latest, cutoff, historical) in rebuilt.items():
        i, p = inputs[key], predictions[key]
        digest = hashlib.sha256(json.dumps(x, sort_keys=True, allow_nan=False).encode()).hexdigest()
        check(i["features_sha256"] == digest, f"Feature hash mismatch {key}")
        for col, value in x.items():
            if value is None:
                ok = i[col] == ""
            elif isinstance(value, str):
                ok = i[col] == value
            else:
                ok = float(i[col]) == value
            check(ok, f"CSV value mismatch {key} {col}")
        check(i["a_sha"] == a["digest"] and i["d_sha"] == d["digest"]
              and i["u_sha"] == (u["digest"] if u else "")
              and i["upstream_event_id"] == (u["id"] if u else "")
              and i["upstream_eva"] == (u["eva"] if u else "")
              and int(i["archive_hour_compatible"]) == historical
              and int(i["planned_cancellation"]) == (a["a_cancel"] or d["d_cancel"]),
              f"Source linkage mismatch {key}")
        for row in (i, p):
            check(row["arrival_trip_id"] == a["trip"] and row["departure_trip_id"] == d["trip"]
                  and ISO(row["arrival_planned_time"]) == ISO(row["scheduled_arrival_utc"]) == a["arr"]
                  and ISO(row["departure_planned_time"]) == d["dep"]
                  and ISO(row["prediction_time"]) == cutoff
                  and ISO(row["latest_feature_received_utc"]) == latest, f"Timing mismatch {key}")
        logged = ISO(p["prediction_logged_utc"])
        check(latest <= logged == ISO(p["scored_at_utc"]) <= closed <= cutoff == ISO(p["cutoff_utc"]),
              f"Cutoff violation {key}")
        check(p["model_name"] == MODEL and p["model_sha256"] == MODEL_HASH
              and p["scoring_mode"] == "live_shadow"
              and float(p["classification_threshold"]) == spec["threshold"], "Score metadata mismatch")
        leads.append((a["arr"] - closed).total_seconds()/60)
        waits.append((closed - latest).total_seconds())
        log_leads.append((a["arr"] - logged).total_seconds()/60)
        log_waits.append((logged - latest).total_seconds())
    model = joblib.load(MODEL_FILE)
    check(list(model.feature_names_in_) == columns and list(model.classes_) == [0, 1], "Unexpected model")
    matrix = pd.DataFrame([rebuilt[key][0] for key in predictions])[columns]
    with joblib.parallel_backend("sequential", n_jobs=1):
        scores = model.predict_proba(matrix)[:, 1]
    errors = [abs(float(score) - float(p["risk_score"])) for score, p in zip(scores, predictions.values())]
    flags = [int(score >= spec["threshold"]) for score in scores]
    check(len(scores) == len(predictions) and all(e <= TOL for e in errors), "Score mismatch")
    check(flags == [int(p["predicted_positive"]) for p in predictions.values()], "Flag mismatch")
    return {
        "scope": "Reconstruction of the locked IRIS pilot features and predictions from saved plans only.",
        "checks_passed": True,
        "model": MODEL, "threshold": spec["threshold"], "sklearn": sklearn.__version__,
        "sha256": {"prediction_lock": LOCK_HASH, "station_dictionary_source": ARCHIVE_HASH,
                   "model": MODEL_HASH, "registry": sha(REGISTRY)},
        "locked_plan_count": len(metadata),
        "plan_metadata_sha256_at_verification": metadata,
        "matched_candidate_keys": len(rebuilt), "matched_feature_hashes": len(rebuilt),
        "matched_feature_values": len(rebuilt)*len(columns),
        "station_counts": dict(Counter(protocol["planned_sites"][k[0]] for k in rebuilt)),
        "upstream_available": int(matrix.upstream_available.sum()),
        "archive_hour_compatible": sum(line[-1] for line in rebuilt.values()),
        "scheduled_arrival_lead_minutes_at_log_min_max": [min(log_leads), max(log_leads)],
        "scheduled_arrival_lead_minutes_at_lock_min_max": [min(leads), max(leads)],
        "last_input_receipt_to_log_seconds_min_max": [min(log_waits), max(log_waits)],
        "last_input_receipt_to_lock_seconds_min_max": [min(waits), max(waits)],
        "cutoff_violations": 0, "positive_flags": sum(flags), "flag_disagreements": 0,
        "max_absolute_score_difference": max(errors), "score_tolerance": TOL,
        "caveats": [
            "The raw timetable XML hashes are in the locked protocol. Metadata hashes are recorded here at verification. A local clock and file hashes cannot independently certify capture time.",
            "The prediction_time column denotes the 15-minute cutoff. Lead time uses the actual prediction log or the later lock time. Receipt-to-lock time includes batching.",
            "This verifies reproducibility within the captured plans. No outcomes, predictive performance or passenger effects were assessed."
        ],
    }


if __name__ == "__main__":
    report = verify()
    out = HERE / "live_features_audit.json"
    if out.exists():
        check(read(out) == report, "The current audit differs from the original, which was preserved")
    else:
        with out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
    print(json.dumps({k: v for k, v in report.items() if not isinstance(v, dict)}, indent=2))
