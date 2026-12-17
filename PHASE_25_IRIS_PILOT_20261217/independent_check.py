"""Offline audit of the 17 December 2026 pilot, using only the standard library.

Run python -B independent_check.py for the snapshot named by latest.json.
An optional report directory name (YYYYMMDDTHHMMSSffffffZ) selects an older
snapshot. The forecast lock is pinned below. No evidence files are changed.
This tests local consistency, not external time attestation or train operation.
"""
import csv
import hashlib
import io
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
RAW = BASE / "original_xml"
LOCK_HASH = "7034957675675f60156a21980a02d8dd27c964ee040b204469f134769dfddea8"
KEY = ("eva", "arrival_event_id", "departure_event_id")
ROLES = (("ar", "arrival"), ("dp", "departure"))
MIN = timedelta(minutes=1)
CET = timezone(timedelta(hours=1))  # This batch is entirely in December in Germany.


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def checked(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, f"SHA-256 mismatch for {path.name}")
    return data


def instant(value):
    stamp = datetime.fromisoformat(value)
    require(stamp.utcoffset() is not None, f"Naive timestamp {value}")
    return stamp


def iris(value):
    require(re.fullmatch(r"26121[78][0-9]{4}", value), f"Invalid pilot timestamp {value}")
    return datetime.strptime(value, "%y%m%d%H%M").replace(tzinfo=CET)


def records(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def index(data):
    rows = {}
    for row in records(data):
        key = tuple(row[k] for k in KEY)
        require(all(key) and key not in rows, f"Missing or duplicate pair {key}")
        rows[key] = row
    return rows


def xml(meta_file, meta):
    body = checked(meta_file.with_suffix(".xml"), meta["sha256"])
    require(len(body) == meta["bytes"] < 5_000_000 and b"<!DOCTYPE" not in body,
            f"Unexpected XML content in {meta_file.name}")
    tree = ET.fromstring(body)
    require(tree.tag == "timetable" and tree.get("station") == meta["station"]
            and tree.get("eva", meta["eva"]).zfill(8) == meta["eva"]
            and len(tree.findall("s")) == meta["stops"], f"Wrong station or size in {meta_file.name}")
    start, received, server = map(instant, (meta["start"], meta["received"], meta["server_date"]))
    require(start <= received and abs(received - server) < 2 * MIN, f"Clock mismatch in {meta_file.name}")
    return tree, start, received, server


def forecast_events(protocol, inputs, forecasts, closed):
    """Re-establish planned times, relevant cancellations and the pre-event lock."""
    plans = {}
    urls = set()
    for path in RAW.glob("plan_*.json"):
        meta = json.loads(path.read_bytes())
        url = meta["url"]
        if url not in protocol["plan_hashes"]:
            continue
        require(url not in urls and meta["sha256"] == protocol["plan_hashes"][url]
                and url == protocol["source"] + f"plan/{int(meta['eva'])}/{meta['hour']}",
                f"Plan mismatch {path.name}")
        urls.add(url)
        tree, _, receipt, _ = xml(path, meta)
        require(receipt <= instant(protocol["created_utc"]), f"Late plan {path.name}")
        plans[meta["sha256"]] = (meta["eva"], tree, receipt)
    require(urls == set(protocol["plan_hashes"]), "Missing locked timetable")
    begin, end = map(instant, protocol["window_berlin_half_open"])
    low, high = protocol["scheduled_gap_minutes_inclusive"]
    events = {}
    require(inputs and inputs.keys() == forecasts.keys(), "Locked inputs and forecast keys differ")
    for pair, row in inputs.items():
        eva, arrival, departure = pair
        prediction = forecasts[pair]
        at, dt = map(instant, (row["arrival_planned_time"], row["departure_planned_time"]))
        cutoff = at - 15 * MIN
        require(begin <= at < end and low <= (dt-at)/MIN <= high
                and (dt-at)/MIN == float(row["scheduled_transfer_minutes"])
                and row["station"] == protocol["planned_sites"][eva]
                and arrival.rsplit("-", 1)[0] != departure.rsplit("-", 1)[0],
                f"Ineligible schedule {pair}")
        cancelled = False
        for role, name in ROLES:
            event = row[name + "_event_id"]
            planned = instant(row[name + "_planned_time"])
            number, kind = row[name + "_number"], row[name + "_train_type"]
            station, tree, _ = plans[row[role[0] + "_sha"]]
            stops = [s for s in tree.findall("s") if s.get("id") == event]
            require(station == eva and len(stops) == 1 and kind in protocol["region_types"],
                    f"Ambiguous planned stop {event}")
            stop = stops[0]
            leg, train = stop.find(role), stop.find("tl")
            require(leg is not None and iris(leg.get("pt")) == planned and train is not None
                    and (train.get("c"), train.get("n")) == (kind, number)
                    and instant(prediction[name + "_planned_time"]) == planned,
                    f"Plan identity mismatch {event}")
            key = (eva, event, role)
            spec = (planned, kind, number, leg.get("ps") == "c")
            require(events.setdefault(key, spec) == spec, f"Inconsistent plan {key}")
            cancelled |= spec[3]
        require(int(row["planned_cancellation"]) == cancelled, f"Planned cancellation mismatch {pair}")
        latest = max(plans[row[col]][2] for col in ("a_sha", "d_sha", "u_sha") if row[col])
        logged = instant(prediction["prediction_logged_utc"])
        require(latest == instant(row["latest_feature_received_utc"]) == instant(prediction["latest_feature_received_utc"])
                and latest <= instant(protocol["created_utc"]) <= logged <= closed <= cutoff
                and logged == instant(prediction["scored_at_utc"])
                and cutoff == instant(row["prediction_time"]) == instant(prediction["cutoff_utc"])
                and at == instant(prediction["scheduled_arrival_utc"]), f"Forecast chronology {pair}")
        score = float(prediction["risk_score"])
        threshold = protocol["threshold"]
        require(prediction["model_sha256"] == protocol["hashes"]["frozen_model"]
                and prediction["scoring_mode"] == "live_shadow" and 0 <= score <= 1
                and float(prediction["classification_threshold"]) == threshold
                and int(prediction["predicted_positive"]) == (score >= threshold), f"Forecast mismatch {pair}")
    return events


def follow_up(protocol, events, sources, closed, as_of):
    """Only use receipts belonging to this snapshot, even during ongoing collection."""
    deadline = instant(protocol["followup_end_berlin"]) + 3 * MIN
    by_receipt = {(r["eva"], r["received"]): r for r in sources}
    require(len(by_receipt) == len(sources) and max(instant(s["received"]) for s in sources) == as_of,
            "Repeated source or invalid report cutoff")
    history = {event: [] for event in events}
    cancelled = {event for event, spec in events.items() if spec[3]}
    station_times = {station: [] for station in protocol["planned_sites"].values()}
    for path in sorted(RAW.glob("fchg_*.json")):
        meta = json.loads(path.read_bytes())
        eva = meta["eva"]
        if not closed < instant(meta["received"]) <= as_of:
            continue
        recorded = by_receipt.pop((eva, meta["received"]), None)
        comparable = {k: "" if v is None else str(v) for k, v in meta.items()}
        require(recorded == comparable and meta["station"] == protocol["planned_sites"][eva]
                and meta["kind"] == "fchg" and meta["url"] == protocol["source"] + f"fchg/{int(eva)}",
                f"Unlisted or conflicting source {path.name}")
        tree, start, received, server = xml(path, meta)
        earliest = min(start, received, server)
        require(closed < earliest and received <= deadline, f"Outside reporting window {path.name}")
        station_times[meta["station"]].append(meta["received"])
        seen = set()
        for stop in tree.findall("s"):
            for role, _ in ROLES:
                key = (eva, stop.get("id"), role)
                if key not in events or stop.find(role) is None:
                    continue
                leg, train = stop.find(role), stop.find("tl")
                planned, kind, number, _ = events[key]
                require(key not in seen and len(stop.findall(role)) == 1
                        and stop.get("eva", eva).zfill(8) == eva
                        and (train is None or (train.get("c", kind), train.get("n", number)) == (kind, number))
                        and (not leg.get("pt") or iris(leg.get("pt")) == planned),
                        f"Contradictory event identity {key} in {path.name}")
                seen.add(key)
                if leg.get("cs") == "c" or leg.get("ps") == "c" or leg.get("clt"):
                    cancelled.add(key)
                if leg.get("ct"):
                    history[key].append((received, earliest, iris(leg.get("ct")), meta["sha256"]))
    require(not by_receipt, "Listed sources missing or outside snapshot")
    results = {}
    for key, reports in history.items():
        latest = max(reports, default=None)
        planned = events[key][0]
        if key in cancelled:
            state = "cancellation"
        elif not latest:
            state = "no_reported_time"
        elif not -10 <= (latest[2] - planned) / MIN <= 180:
            state = "outside_delay_threshold"
        elif latest[1] < max(planned, latest[2]):
            state = "awaiting_post_event_report"
        else:
            state = "eligible"
        results[key] = state, len(reports), latest
    return results, {name: sorted(values) for name, values in station_times.items()}


def compare_pairs(inputs, forecasts, events, reported, evaluation, closed):
    require(reported.keys() == inputs.keys(), "Report and input cohorts differ")
    output = []
    eligible = set()
    priority = ["cancellation", "no_reported_time", "outside_delay_threshold",
                "awaiting_post_event_report", "eligible"]
    for key, row in inputs.items():
        eva, ar, dp = key
        prediction, saved = forecasts[key], reported[key]
        require(all(saved[k] == v for k, v in prediction.items()), f"Forecast copied incorrectly {key}")
        require(all(saved[k] == row[k] for k in ("station", "archive_hour_compatible", "planned_cancellation",
                "scheduled_transfer_minutes", "arrival_number", "departure_number")), f"Inputs differ {key}")
        lead = (instant(row["arrival_planned_time"]) - closed) / MIN
        require(math.isclose(float(saved["lead_minutes_at_lock"]), lead, abs_tol=1e-10), f"Lead time {key}")
        legs = [events[eva, ar, "ar"], events[eva, dp, "dp"]]
        for (role, _), (state, count, latest) in zip(ROLES, legs):
            require(saved[role + "_state"] == state and int(saved[role + "_n_reports"]) == count,
                    f"Report count or state {role} {key}, expected {count}, {state}")
            for pos, col in enumerate(("receipt_utc", "earliest_clock_utc", "reported_time", "source_sha256")):
                value = saved[role + "_" + col]
                if pos < 3 and value:
                    value = instant(value)
                require(value == (latest[pos] if latest else ""), f"Latest {role} {col} mismatch {key}")
        state = min((leg[0] for leg in legs), key=priority.index)
        require(saved["state"] == state, f"Pair state mismatch {key}, expected {state}")
        label = None
        if state == "eligible":
            eligible.add(key)
            gap = (legs[1][2][2] - legs[0][2][2]).total_seconds()
            label = int(gap < 300)
            require(float(saved["reported_gap_minutes"]) == gap / 60
                    and saved["actual_proxy_label"] == str(label)
                    and instant(saved["outcome_observed_utc"]) == max(leg[2][0] for leg in legs),
                    f"Timing label mismatch {key}")
            require(key in evaluation and all(saved[k] == v for k, v in evaluation[key].items()),
                    f"Evaluation mismatch {key}")
        else:
            require(not any(saved[k] for k in ("reported_gap_minutes", "actual_proxy_label", "outcome_observed_utc")),
                    f"Unexpected label on excluded pair {key}")
        output.append(dict(station=row["station"], archive=int(row["archive_hour_compatible"]),
                           score=float(prediction["risk_score"]), flag=int(prediction["predicted_positive"]),
                           short=-float(row["scheduled_transfer_minutes"]), state=state, label=label,
                           arrival=(eva, ar), departure=(eva, dp)))
    require(eligible == evaluation.keys(), "Evaluation cohort mismatch")
    return output


def ranking(rows, field):
    """Stepwise AP at distinct score thresholds and pairwise ROC AUC with half-credit ties."""
    pos = [r[field] for r in rows if r["label"] == 1]
    neg = [r[field] for r in rows if r["label"] == 0]
    if not pos or not neg:
        return None, None
    ap = sum(sum(x >= p for x in pos) / sum(x >= p for x in pos + neg) for p in pos) / len(pos)
    auc = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg) / (len(pos) * len(neg))
    return ap, auc


def metrics(rows):
    valid = [r for r in rows if r["label"] is not None]
    counts = Counter((r["label"], r["flag"]) for r in valid)
    tn, fp, fn, tp = [counts[v] for v in [(0, 0), (0, 1), (1, 0), (1, 1)]]
    ap, auc = ranking(valid, "score")
    sap, sauc = ranking(valid, "short")
    out = dict(locked=len(rows), eligible=len(valid), coverage=len(valid)/len(rows),
               flags=sum(r["flag"] for r in rows), evaluated_flags=tp + fp,
               states=dict(Counter(r["state"] for r in rows)),
               positive=(tp + fn if valid else None), average_precision=ap, roc_auc=auc,
               shortest_gap_ap=sap, shortest_gap_auc=sauc,
               precision=tp/(tp+fp) if tp+fp else None, recall=tp/(tp+fn) if tp+fn else None,
               f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None)
    for name, n in zip(("tp", "tn", "fp", "fn"), (tp, tn, fp, fn)):
        out[name] = n if valid else None
    for role in ("arrival", "departure"):
        out[role + "s"] = len({r[role] for r in rows})
        out["evaluated_" + role + "s"] = len({r[role] for r in valid})
    return out


def verify_metrics(expected, saved, group):
    for name, value in expected.items():
        other = saved[name]
        if isinstance(value, float) and other is not None:
            require(math.isclose(value, other, abs_tol=1e-12, rel_tol=0), f"{group} {name} mismatch")
        else:
            require(value == other, f"{group} {name} mismatch, expected {value}, got {other}")


def audit(report_id=None):
    lock = json.loads(checked(BASE / "predictions_lock.json", LOCK_HASH))
    closed = instant(lock["closed_utc"])
    locked = {k: checked(BASE / k, v) for k, v in lock["sha256"].items()}
    protocol = json.loads(locked["protocol.json"])
    inputs, forecasts = index(locked["inputs.csv"]), index(locked["predictions.csv"])
    events = forecast_events(protocol, inputs, forecasts, closed)
    pointer = None
    if report_id is None:
        pointer = json.loads((BASE / "latest.json").read_bytes())
        report_id = Path(pointer["report"]).name
        require(pointer["report"].rstrip("/") == "reports/" + report_id, "Invalid report pointer")
    require(re.fullmatch(r"20261217T[0-9]{12}Z", report_id), "Invalid report identifier")
    path = BASE / "reports" / report_id
    digest = pointer["summary_sha256"] if pointer else hashlib.sha256((path / "summary.json").read_bytes()).hexdigest()
    summary = json.loads(checked(path / "summary.json", digest))
    as_of = instant(summary["as_of_utc"])
    require(summary["lock"] == lock and summary["threshold"] == protocol["threshold"]
            and summary["followup_end_berlin"] == protocol["followup_end_berlin"]
            and closed < as_of <= instant(summary["computed_utc"]), "Report timing or lock mismatch")
    hashes = summary["sha256"]
    data = {k: checked(path / k, hashes[k]) for k in
            ("sources.csv", "all_pairs.csv", "evaluation.csv", "departure_clusters.csv")}
    sources = records(data["sources.csv"])
    legs, receipts = follow_up(protocol, events, sources, closed, as_of)
    require(receipts == summary["site_receipts"], "Site receipt mismatch")
    rows = compare_pairs(inputs, forecasts, legs, index(data["all_pairs.csv"]), index(data["evaluation.csv"]), closed)
    pooled = metrics(rows)
    verify_metrics(pooled, summary["all"], "pooled")
    for station in protocol["planned_sites"].values():
        subset = [r for r in rows if r["station"] == station]
        verify_metrics(metrics(subset), summary["by_station"][station], station)
    verify_metrics(metrics([r for r in rows if r["archive"]]), summary["archive_hour_compatible"], "archive")
    if pointer:
        require(pointer["stage"] == summary["stage"] and instant(pointer["last_receipt"]) == as_of
                and pointer["snapshots"] == len(sources), "Latest pointer mismatch")
        verify_metrics(pooled, pointer, "latest")
    return dict(ok=True, report=report_id, stage=summary["stage"], as_of_utc=as_of.isoformat(),
                summary_sha256=digest, locked_plans=len(protocol["plan_hashes"]), change_snapshots=len(sources),
                matched_pairs=len(rows), matched_leg_histories=len(legs), outcomes=pooled,
                scope="Local consistency check of the reported-time proxy only.")


if __name__ == "__main__":
    try:
        require(len(sys.argv) <= 2, "Expected zero or one report identifier")
        result = audit(*sys.argv[1:])
    except Exception as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}))
        sys.exit(1)
    print(json.dumps(result, indent=2, allow_nan=False))
