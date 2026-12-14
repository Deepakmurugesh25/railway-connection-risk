
from pathlib import Path
import duckdb

print("RAILWAY OUTLIER VALIDATION")
print("=" * 60)

root = Path(__file__).resolve().parent
folder = root / "PROCESSED_DATASETS"

source = folder / "train_event_outcomes.parquet"

con = duckdb.connect()

con.read_parquet(str(source)).create_view("events")


def report(title, query):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)

    result = con.execute(query).fetchdf()
    print(result.to_string(index=False))


# 1. Analyse arrival and departure delay distributions

for event in ["arrival", "departure"]:

    delay = f"{event}_delay_minutes"

    report(f"{event.upper()} DELAY DISTRIBUTION", f"""
        SELECT
            COUNT({delay}) AS available_delays,
            MIN({delay}) AS minimum_delay,
            ROUND(AVG({delay}), 2) AS mean_delay,
            MEDIAN({delay}) AS median_delay,
            ROUND(QUANTILE_CONT({delay}, 0.01), 2)
                AS percentile_1,
            ROUND(QUANTILE_CONT({delay}, 0.95), 2)
                AS percentile_95,
            ROUND(QUANTILE_CONT({delay}, 0.99), 2)
                AS percentile_99,
            MAX({delay}) AS maximum_delay
        FROM events
    """)


# 2. Identify abnormal delay ranges

for event in ["arrival", "departure"]:

    delay = f"{event}_delay_minutes"

    report(f"{event.upper()} DELAY RANGE ANALYSIS", f"""
        SELECT
            COUNT(*) FILTER (
                WHERE {delay} IS NULL
            ) AS missing_delay,

            COUNT(*) FILTER (
                WHERE {delay} < -60
            ) AS below_minus_60,

            COUNT(*) FILTER (
                WHERE {delay} >= -60 AND {delay} < -10
            ) AS minus_60_to_minus_10,

            COUNT(*) FILTER (
                WHERE {delay} >= -10 AND {delay} < 0
            ) AS early_events,

            COUNT(*) FILTER (
                WHERE {delay} = 0
            ) AS zero_delay,

            COUNT(*) FILTER (
                WHERE {delay} > 0 AND {delay} <= 5
            ) AS small_delays,

            COUNT(*) FILTER (
                WHERE {delay} > 5 AND {delay} <= 60
            ) AS moderate_delays,

            COUNT(*) FILTER (
                WHERE {delay} > 60 AND {delay} <= 180
            ) AS severe_delays,

            COUNT(*) FILTER (
                WHERE {delay} > 180
            ) AS above_180_minutes

        FROM events
    """)


# 3. Investigate extreme negative arrival delays

report("EXTREME NEGATIVE ARRIVAL DELAYS", """
    SELECT
        id,
        station_name,
        train_type,
        train_number,
        arrival_planned_time,
        final_reported_arrival,
        arrival_update_snapshot,
        arrival_delay_minutes
    FROM events
    WHERE arrival_delay_minutes < -60
    ORDER BY arrival_delay_minutes
    LIMIT 20
""")


# 4. Investigate extreme positive arrival delays

report("EXTREME POSITIVE ARRIVAL DELAYS", """
    SELECT
        id,
        station_name,
        train_type,
        train_number,
        arrival_planned_time,
        final_reported_arrival,
        arrival_update_snapshot,
        arrival_delay_minutes
    FROM events
    WHERE arrival_delay_minutes > 180
    ORDER BY arrival_delay_minutes DESC
    LIMIT 20
""")


# 5. Investigate temporal outcome coverage

for event in ["arrival", "departure"]:

    report(f"{event.upper()} TIMESTAMP VALIDATION", f"""
        SELECT
            COUNT({event}_delay_minutes)
                AS available_delays,

            COUNT(*) FILTER (
                WHERE {event}_delay_minutes IS NOT NULL
                AND {event}_update_snapshot
                    < {event}_planned_time
            ) AS updates_before_scheduled_time,

            COUNT(*) FILTER (
                WHERE {event}_delay_minutes IS NOT NULL
                AND {event}_update_snapshot
                    >= {event}_planned_time
            ) AS updates_at_or_after_scheduled_time,

            COUNT(*) FILTER (
                WHERE {event}_delay_minutes IS NOT NULL
                AND {event}_update_snapshot
                    >= final_reported_{event}
            ) AS updates_at_or_after_reported_time

        FROM events
    """)


# 6. Investigate candidate cleaning thresholds

for event in ["arrival", "departure"]:

    delay = f"{event}_delay_minutes"

    report(f"{event.upper()} THRESHOLD SENSITIVITY", f"""
        SELECT
            COUNT({delay}) AS original_delay_values,

            COUNT(*) FILTER (
                WHERE {delay} BETWEEN -5 AND 180
            ) AS within_minus5_to_180,

            COUNT(*) FILTER (
                WHERE {delay} BETWEEN -10 AND 180
            ) AS within_minus10_to_180,

            COUNT(*) FILTER (
                WHERE {delay} BETWEEN -15 AND 360
            ) AS within_minus15_to_360

        FROM events
    """)

con.close()

print("\nNO ORIGINAL RECORDS MODIFIED")
print("OUTLIER VALIDATION COMPLETED")
