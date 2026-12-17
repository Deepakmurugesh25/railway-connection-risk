"""Reconstruct the frozen schedule features independently from the 2025 archive.

Run with Python and DuckDB. Only the local plan tables, archived feature keys,
predictors and registry are read. There are no network calls or model fits.
"""
import hashlib
import json
from pathlib import Path

import duckdb


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
REGISTRY = ROOT / "RESULTS/ml_model_registry.json"
MODEL = "C_upstream_schedule__Random_Forest"
INPUTS = {
    "January": (
        ROOT / "PROCESSED_DATASETS/regional_planned_events.parquet",
        ROOT / "PROCESSED_DATASETS/final_ml_dataset.parquet",
    ),
    "February": (
        ROOT / "PHASE_21B_FEBRUARY_PREPROCESSING/PROCESSED_DATASETS/regional_planned_events.parquet",
        ROOT / "PHASE_21C_TEMPORAL_VALIDATION/february_features.parquet",
    ),
}
PILOTS = ("08000128", "08000152", "08000169")
NUMERIC = [
    "scheduled_transfer_minutes", "arrival_hour", "departure_hour", "day_of_week",
    "is_weekend", "is_peak_hour", "hour_sin", "hour_cos", "upstream_available",
    "upstream_sequence_gap", "upstream_scheduled_travel_minutes",
]
CATEGORICAL = ["eva", "arrival_train_type", "departure_train_type", "platform_group"]
FEATURES = NUMERIC + CATEGORICAL


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def record(db, sql):
    cursor = db.execute(sql)
    columns = [c[0] for c in cursor.description]
    row, = cursor.fetchall()
    return dict(zip(columns, row))


def histogram(db, table, column):
    rows = db.execute(f"SELECT {column}, count(*) FROM {table} GROUP BY 1 ORDER BY 1").fetchall()
    return {"missing" if k is None else str(k): v for k, v in rows}


def distribution(db, table):
    missing = ", ".join(f"count_if({c} IS NULL) AS {c}" for c in FEATURES)
    return {
        "connections": db.execute(f"SELECT count(*) FROM {table}").fetchall()[0][0],
        "null_counts": record(db, f"SELECT {missing} FROM {table}"),
        "counts": {c: histogram(db, table, c) for c in CATEGORICAL + [
            "upstream_available", "upstream_sequence_gap", "is_peak_hour", "is_weekend"
        ]},
        "minutes_excluding_nulls": {
            c: record(db, f"""SELECT min({c}) AS minimum, median({c}) AS median,
                               max({c}) AS maximum FROM {table}""")
            for c in ["scheduled_transfer_minutes", "upstream_scheduled_travel_minutes"]
        },
    }


def audit(db, month, plans, features):
    db.read_parquet(str(plans)).create_view("plan", replace=True)
    db.read_parquet(str(features)).create_view("saved", replace=True)
    reference = "upstream_eva" if month == "January" else "NULL::VARCHAR"
    saved_features = ", ".join(f"{c} AS ref_{c}" for c in FEATURES)
    # Keep evaluation keys fixed. The following calculations use no saved predictor
    # other than the station key, which is also checked against the joined plans.
    db.execute(f"""
        CREATE OR REPLACE TEMP TABLE cohort AS
        SELECT eva, arrival_event_id, departure_event_id, prediction_time,
               {reference} AS ref_upstream_eva, {saved_features} FROM saved
    """)
    coverage = record(db, f"""
        SELECT count(*) AS regional_events, count(DISTINCT eva) AS stations,
               count_if(snapshot_timestamp = date_trunc('hour', coalesce(
                   arrival_planned_time, departure_planned_time))) AS snapshot_at_event_hour,
               count_if(eva IN {PILOTS} AND arrival_planned_time IS NOT NULL) AS pilot_arrivals,
               count_if(eva IN {PILOTS} AND arrival_planned_time IS NOT NULL
                   AND len(arrival_planned_path) = regexp_extract(id, '-([0-9]+)$', 1)::INT - 1)
                   AS pilot_arrivals_with_complete_path_length
        FROM plan
    """)
    db.execute(f"""
        CREATE OR REPLACE TEMP TABLE pilot AS
        SELECT eva, id, train_type, snapshot_timestamp, arrival_planned_time,
            departure_planned_time, arrival_planned_path, arrival_planned_platform,
            departure_planned_platform, regexp_extract(id, '-([0-9]+)$', 1)::INT AS seq,
            regexp_replace(id, '-[0-9]+$', '') AS trip FROM plan WHERE eva IN {PILOTS}
    """)
    # The January XML name dictionary is held fixed across both months. The largest
    # eligible path index is nearest. Never resolve a tie by an arbitrary EVA.
    db.execute("""
        CREATE OR REPLACE TEMP TABLE nearest AS
        WITH entries AS (
            SELECT eva, id, seq, unnest(arrival_planned_path) AS station,
                   generate_subscripts(arrival_planned_path, 1) AS ix
            FROM pilot WHERE arrival_planned_time IS NOT NULL
                           AND len(arrival_planned_path) = seq - 1
        )
        SELECT e.eva, e.id, e.seq - e.ix AS gap, count(DISTINCT n.eva) AS choices,
               min(n.eva) AS expected_eva
        FROM entries e JOIN stations n ON e.station = n.xml_station_name AND e.eva <> n.eva
        GROUP BY e.eva, e.id, e.seq, e.ix
        QUALIFY row_number() OVER (PARTITION BY e.eva, e.id ORDER BY e.ix DESC) = 1
    """)
    db.execute("""
        CREATE OR REPLACE TEMP TABLE reconstructed AS
        WITH pairs AS (
            SELECT c.*, a.eva AS mapped_eva, a.trip AS incoming, d.trip AS outgoing,
                   a.arrival_planned_time AS arr, d.departure_planned_time AS dep,
                   a.snapshot_timestamp AS a_known, d.snapshot_timestamp AS d_known,
                   a.train_type AS a_type, d.train_type AS d_type,
                   nullif(trim(a.arrival_planned_platform), '') AS ap,
                   nullif(trim(d.departure_planned_platform), '') AS dp,
                   len(a.arrival_planned_path) = a.seq - 1 AS complete,
                   n.gap, n.choices, n.expected_eva,
                   u.snapshot_timestamp AS u_known,
                   coalesce(u.departure_planned_time, u.arrival_planned_time) AS stop_end,
                   coalesce(u.arrival_planned_time, u.departure_planned_time) AS stop_start
            FROM cohort c
            LEFT JOIN pilot a ON a.eva=c.eva AND a.id=c.arrival_event_id
            LEFT JOIN pilot d ON d.eva=c.eva AND d.id=c.departure_event_id
            LEFT JOIN nearest n ON a.eva=n.eva AND a.id=n.id
            LEFT JOIN plan u ON n.choices=1 AND n.expected_eva=u.eva
                AND u.id=concat(a.trip, '-', a.seq - n.gap)
        ), checked AS (
            SELECT *, arr - INTERVAL '15 minutes' AS cutoff,
                   date_diff('second', arr, dep)/60.0 AS sched,
                   hour(arr) AS ah, hour(dep) AS dh, isodow(arr)-1 AS dow,
                   CASE WHEN NOT coalesce(complete, false) THEN 'incomplete_path'
                        WHEN gap IS NULL THEN 'none_in_archive'
                        WHEN choices<>1 THEN 'ambiguous_name'
                        WHEN u_known IS NULL OR stop_end IS NULL THEN 'missing_upstream_plan'
                        WHEN u_known>cutoff THEN 'late_upstream_plan'
                        WHEN stop_start>stop_end OR stop_end>arr THEN 'invalid_upstream_time'
                        ELSE 'confirmed' END AS status
            FROM pairs
        )
        SELECT *, sched AS calc_scheduled_transfer_minutes, ah AS calc_arrival_hour,
               dh AS calc_departure_hour, dow AS calc_day_of_week,
               (dow>=5)::INT AS calc_is_weekend,
               (ah BETWEEN 7 AND 9 OR ah BETWEEN 16 AND 18)::INT AS calc_is_peak_hour,
               sin(2*pi()*ah/24) AS calc_hour_sin, cos(2*pi()*ah/24) AS calc_hour_cos,
               (status='confirmed')::INT AS calc_upstream_available,
               CASE WHEN status='confirmed' THEN gap END AS calc_upstream_sequence_gap,
               CASE WHEN status='confirmed' THEN date_diff('second',stop_end,arr)/60.0 END
                   AS calc_upstream_scheduled_travel_minutes,
               mapped_eva AS calc_eva, a_type AS calc_arrival_train_type,
               d_type AS calc_departure_train_type,
               CASE WHEN ap IS NULL OR dp IS NULL THEN 'Unknown'
                    WHEN ap=dp THEN 'Same' ELSE 'Different' END AS calc_platform_group
        FROM checked
    """)
    checks = record(db, """
        SELECT count(*) AS rows_checked,
            count(DISTINCT (eva,arrival_event_id,departure_event_id)) AS distinct_keys,
            count_if(cutoff=prediction_time AND a_known<=cutoff AND d_known<=cutoff
                AND incoming<>outgoing AND sched BETWEEN 5 AND 60) AS valid_schedule_and_cutoff,
            count_if(gap IS NOT NULL) AS path_name_hits,
            count_if(status='confirmed' AND gap=ref_upstream_sequence_gap
                AND calc_upstream_scheduled_travel_minutes=ref_upstream_scheduled_travel_minutes)
                AS confirmed_gap_and_minutes_exact,
            count_if(status IN ('none_in_archive', 'confirmed')) AS resolved_without_abstention
        FROM reconstructed
    """)
    if month == "January":
        checks["upstream_eva_disagreements"] = db.execute("""
            SELECT count_if((CASE WHEN status='confirmed' THEN expected_eva END)
                IS DISTINCT FROM ref_upstream_eva) FROM reconstructed
        """).fetchall()[0][0]
    else:
        # Diagnose month boundaries without adding January plans to the
        # February reconstruction, which would change the reference cohort.
        checks["missing_context_followup"] = record(db, """
            WITH missing AS (
                SELECT DISTINCT eva, arrival_event_id, arr, expected_eva,
                    concat(incoming, '-', regexp_extract(arrival_event_id,
                        '-([0-9]+)$', 1)::INT - gap) AS expected_event
                FROM reconstructed WHERE status='missing_upstream_plan'
            )
            SELECT count(*) AS unique_arrivals,
                   count_if(p.id IS NOT NULL AND p.departure_planned_time <= arr)
                       AS prior_month_plan_found,
                   min(p.departure_planned_time)::VARCHAR AS first_prior_departure,
                   min(arr)::VARCHAR AS first_pilot_arrival
            FROM missing m LEFT JOIN dictionary_plan p
              ON m.expected_eva=p.eva AND m.expected_event=p.id
        """)
    tests = []
    for column in FEATURES:
        check = f"calc_{column} IS DISTINCT FROM ref_{column}"
        if column in ("hour_sin", "hour_cos"):
            check = f"({check}) AND coalesce(abs(calc_{column}-ref_{column})>1e-12,true)"
        tests.append(f"count_if({check}) AS {column}")
    mismatch = record(db, "SELECT " + ", ".join(tests) + " FROM reconstructed")
    archived = distribution(db, "saved")
    if month == "January":
        db.execute("CREATE OR REPLACE TEMP VIEW training AS SELECT * FROM saved WHERE split='train'")
        archived["training_only"] = distribution(db, "training")
    n = archived["connections"]
    passed = n > 0 and n == checks["rows_checked"] == checks["distinct_keys"] == checks["valid_schedule_and_cutoff"]
    passed = passed and not any(mismatch.values()) and not checks.get("upstream_eva_disagreements", 0)
    return {
        "archive": coverage,
        "archived_predictors": archived,
        "upstream_status_by_connection": histogram(db, "reconstructed", "status"),
        "checks": checks,
        "archived_value_mismatches": mismatch,
        "archived_features_reproduced": passed,
    }


def main():
    spec = json.loads(REGISTRY.read_text(encoding="utf-8-sig"))["models"][MODEL]
    if spec["numeric_features"] != NUMERIC or spec["categorical_features"] != CATEGORICAL:
        raise ValueError("Unexpected predictor contract")
    sources = [REGISTRY] + [path for paths in INPUTS.values() for path in paths]
    report = {
        "scope": "Archived selected connections at the three pilot EVAs. No live predictions or outcomes.",
        "model": MODEL,
        "duckdb": duckdb.__version__,
        "sha256": {p.relative_to(ROOT).as_posix(): digest(p) for p in sources},
        "interpretation": [
            "Incoming and outgoing event IDs and EVA fix the archived cohort. The EVA check confirms a matching plan key.",
            "The nearest different January archive station in the planned arrival path proposes an upstream ID. The matching plan supplies the departure time, or arrival if departure is absent.",
            "Archive comparison treats unconfirmed upstream context as unavailable. Live scoring must abstain on incomplete, ambiguous or unverified paths. A complete path with no monitored station supports unavailable context.",
            "The February export omits upstream EVA. Only January permits a direct check of that extra identifier.",
            "The archive uses timezone-naive plan snapshots at the scheduled stop hour. This check cannot establish prospective receipt time or daylight-saving handling.",
            "Counts are connection-weighted. Nulls and the platform category Unknown are separate. Sine and cosine use absolute tolerance 1e-12. Other features require equality including missingness.",
        ],
    }
    with duckdb.connect(":memory:") as db:
        db.read_parquet(str(INPUTS["January"][0])).create_view("dictionary_plan")
        db.execute("CREATE TEMP TABLE stations AS SELECT DISTINCT eva,xml_station_name FROM dictionary_plan")
        report["dictionary"] = record(db, """
            SELECT count(DISTINCT eva) AS evas, count(DISTINCT xml_station_name) AS xml_names FROM stations
        """)
        for month, paths in INPUTS.items():
            report[month] = audit(db, month, *paths)
    content = json.dumps(report, indent=2, allow_nan=False, ensure_ascii=False) + "\n"
    path = HERE / "mapping_audit.json"
    if path.exists():
        if path.read_text(encoding="utf-8") != content:
            raise FileExistsError("The audit differs from the saved evidence. The original was preserved.")
    else:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(content)
    for month in INPUTS:
        print(month, report[month]["checks"], report[month]["upstream_status_by_connection"])
    if not all(report[month]["archived_features_reproduced"] for month in INPUTS):
        raise SystemExit("Archived feature check failed")


if __name__ == "__main__":
    main()
