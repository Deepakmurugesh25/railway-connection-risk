
from pathlib import Path
import duckdb

print("TRAIN EVENT OUTCOME ANALYSIS")
print("=" * 60)

root = Path(__file__).resolve().parent
folder = root / "PROCESSED_DATASETS"

planned = folder / "regional_planned_events.parquet"
integrated = folder / "integrated_railway_events.parquet"

con = duckdb.connect()

con.read_parquet(str(planned)).create_view("planned")
con.read_parquet(str(integrated)).create_view("integrated")


# 1. Consolidate historical train updates

con.execute("""
    CREATE TEMP TABLE event_updates AS
    SELECT
        id,
        eva,

        COUNT(change_snapshot_timestamp)
            AS update_count,

        MIN(change_snapshot_timestamp)
            AS first_change_snapshot,

        MAX(change_snapshot_timestamp)
            AS last_change_snapshot,

        ARG_MAX(
            arrival_change_time,
            change_snapshot_timestamp
        ) AS final_reported_arrival,

        ARG_MAX(
            departure_change_time,
            change_snapshot_timestamp
        ) AS final_reported_departure,

        MAX(change_snapshot_timestamp) FILTER (
            WHERE arrival_change_time IS NOT NULL
        ) AS arrival_update_snapshot,

        MAX(change_snapshot_timestamp) FILTER (
            WHERE departure_change_time IS NOT NULL
        ) AS departure_update_snapshot,

        BOOL_OR(
            COALESCE(arrival_change_status = 'c', FALSE)
            OR arrival_cancellation_time IS NOT NULL
        ) AS arrival_cancellation_seen,

        BOOL_OR(
            COALESCE(departure_change_status = 'c', FALSE)
            OR departure_cancellation_time IS NOT NULL
        ) AS departure_cancellation_seen

    FROM integrated
    GROUP BY id, eva
""")


# 2. Construct event-level outcomes

con.execute("""
    CREATE TEMP TABLE train_outcomes AS
    SELECT
        p.*,
        u.update_count,
        u.first_change_snapshot,
        u.last_change_snapshot,
        u.final_reported_arrival,
        u.final_reported_departure,
        u.arrival_update_snapshot,
        u.departure_update_snapshot,

        u.arrival_cancellation_seen
            OR COALESCE(p.arrival_planned_status = 'c', FALSE)
            AS arrival_cancellation_seen,

        u.departure_cancellation_seen
            OR COALESCE(p.departure_planned_status = 'c', FALSE)
            AS departure_cancellation_seen

    FROM planned p
    LEFT JOIN event_updates u
        ON p.id = u.id
        AND p.eva = u.eva
""")


# 3. Calculate reported train delays

con.execute("""
    CREATE TEMP TABLE train_delays AS
    SELECT
        *,

        CASE
            WHEN NOT arrival_cancellation_seen
            THEN DATE_DIFF(
                'second',
                arrival_planned_time,
                final_reported_arrival
            ) / 60.0
        END AS arrival_delay_minutes,

        CASE
            WHEN NOT departure_cancellation_seen
            THEN DATE_DIFF(
                'second',
                departure_planned_time,
                final_reported_departure
            ) / 60.0
        END AS departure_delay_minutes

    FROM train_outcomes
""")


# 4. Outcome coverage report

print("\nTRAIN OUTCOME COVERAGE")

print(con.execute("""
    SELECT
        COUNT(*) AS total_events,

        COUNT(final_reported_arrival)
            AS reported_arrivals,

        COUNT(final_reported_departure)
            AS reported_departures,

        COUNT(arrival_delay_minutes)
            AS valid_arrival_delay_values,

        COUNT(departure_delay_minutes)
            AS valid_departure_delay_values,

        COUNT(*) FILTER (
            WHERE arrival_cancellation_seen
        ) AS arrival_cancellation_flags,

        COUNT(*) FILTER (
            WHERE departure_cancellation_seen
        ) AS departure_cancellation_flags

    FROM train_delays
""").fetchdf().to_string(index=False))


# 5. Delay statistics

print("\nREPORTED DELAY STATISTICS")

print(con.execute("""
    SELECT
        ROUND(AVG(arrival_delay_minutes), 2)
            AS mean_arrival_delay,

        ROUND(MEDIAN(arrival_delay_minutes), 2)
            AS median_arrival_delay,

        ROUND(AVG(departure_delay_minutes), 2)
            AS mean_departure_delay,

        ROUND(MEDIAN(departure_delay_minutes), 2)
            AS median_departure_delay,

        MIN(arrival_delay_minutes)
            AS minimum_arrival_delay,

        MAX(arrival_delay_minutes)
            AS maximum_arrival_delay

    FROM train_delays
""").fetchdf().to_string(index=False))


# 6. Investigate snapshot timing

print("\nSNAPSHOT TIMING DIAGNOSTICS")

print(con.execute("""
    SELECT
        COUNT(*) FILTER (
            WHERE first_change_snapshot
                < arrival_planned_time
        ) AS first_snapshot_before_arrival,

        COUNT(*) FILTER (
            WHERE first_change_snapshot
                < departure_planned_time
        ) AS first_snapshot_before_departure,

        COUNT(*) FILTER (
            WHERE arrival_update_snapshot
                < last_change_snapshot
        ) AS arrival_update_older_than_latest_snapshot,

        COUNT(*) FILTER (
            WHERE departure_update_snapshot
                < last_change_snapshot
        ) AS departure_update_older_than_latest_snapshot

    FROM train_delays
""").fetchdf().to_string(index=False))


# 7. Save event-level dataset

con.table("train_delays").write_parquet(
    str(folder / "train_event_outcomes.parquet")
)

con.close()

print("\nTRAIN EVENT OUTCOMES SAVED")
print("TRAIN EVENT OUTCOME ANALYSIS COMPLETED")
