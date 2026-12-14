
from pathlib import Path
import duckdb

print("PASSENGER CONNECTION CONSTRUCTION")
print("=" * 60)

root = Path(__file__).resolve().parent
folder = root / "PROCESSED_DATASETS"

source = Path('C:\\THESIS GISMA UNIVERSITY OF APPLIED SCIENCES\\MASTER THESIS 2026\\PHASE_21B_FEBRUARY_PREPROCESSING\\PROCESSED_DATASETS\\train_event_outcomes.parquet')

con = duckdb.connect()

con.read_parquet(str(source)).create_view("events")


# 1. Define experimental transfer assumptions

MIN_TRANSFER = 5
MAX_TRANSFER = 60

MIN_DELAY = -10
MAX_DELAY = 180


# 2. Select pilot railway stations

con.execute("""
    CREATE TEMP TABLE selected_events AS
    SELECT
        *,
        REGEXP_REPLACE(id, '-[0-9]+$', '') AS trip_id
    FROM events
    WHERE LPAD(CAST(eva AS VARCHAR), 8, '0') IN ('08000049', '08000050', '08002549', '08098549', '08003200', '08006552')
""")


# 3. Construct potential passenger connections

con.execute(f"""
    CREATE TEMP TABLE connections AS
    SELECT
        a.eva,
        a.station_name,

        a.id AS arrival_event_id,
        d.id AS departure_event_id,

        a.trip_id AS arrival_trip_id,
        d.trip_id AS departure_trip_id,

        a.train_type AS arrival_train_type,
        d.train_type AS departure_train_type,

        a.train_number AS arrival_train_number,
        d.train_number AS departure_train_number,

        a.arrival_line_number,
        d.departure_line_number,

        a.arrival_planned_time,
        d.departure_planned_time,

        a.final_reported_arrival,
        d.final_reported_departure,

        a.arrival_delay_minutes,
        d.departure_delay_minutes,

        a.arrival_planned_platform,
        d.departure_planned_platform,

        a.snapshot_timestamp AS arrival_plan_snapshot,
        d.snapshot_timestamp AS departure_plan_snapshot,

        a.arrival_update_snapshot,
        d.departure_update_snapshot,

        a.arrival_cancellation_seen,
        d.departure_cancellation_seen,

        DATE_DIFF(
            'second',
            a.arrival_planned_time,
            d.departure_planned_time
        ) / 60.0 AS scheduled_transfer_minutes,

        DATE_DIFF(
            'second',
            a.final_reported_arrival,
            d.final_reported_departure
        ) / 60.0 AS reported_transfer_minutes

    FROM selected_events a

    INNER JOIN selected_events d
        ON a.eva = d.eva

        AND a.trip_id <> d.trip_id

        AND d.departure_planned_time
            >= a.arrival_planned_time
            + INTERVAL '{MIN_TRANSFER} minutes'

        AND d.departure_planned_time
            <= a.arrival_planned_time
            + INTERVAL '{MAX_TRANSFER} minutes'

    WHERE a.arrival_planned_time IS NOT NULL
      AND d.departure_planned_time IS NOT NULL
      AND a.arrival_planned_time >= TIMESTAMP '2025-02-01'
      AND a.arrival_planned_time < TIMESTAMP '2025-03-01'
      AND d.departure_planned_time < TIMESTAMP '2025-03-01'
""")


# 4. Validate connection outcome quality

con.execute(f"""
    CREATE TEMP TABLE validated_connections AS
    SELECT
        *,

        CASE
            WHEN arrival_cancellation_seen
              OR departure_cancellation_seen
            THEN 'cancellation_evidence'

            WHEN arrival_delay_minutes IS NULL
              OR departure_delay_minutes IS NULL
              OR arrival_update_snapshot IS NULL
              OR departure_update_snapshot IS NULL
            THEN 'missing_outcome'

            WHEN arrival_delay_minutes
                NOT BETWEEN {MIN_DELAY} AND {MAX_DELAY}
              OR departure_delay_minutes
                NOT BETWEEN {MIN_DELAY} AND {MAX_DELAY}
            THEN 'outside_delay_threshold'

            WHEN arrival_update_snapshot
                < GREATEST(
                    arrival_planned_time,
                    final_reported_arrival
                )
              OR departure_update_snapshot
                < GREATEST(
                    departure_planned_time,
                    final_reported_departure
                )
            THEN 'timing_uncertain'

            ELSE 'eligible_outcome_proxy'

        END AS outcome_quality

    FROM connections
""")


# 5. Construct missed connection labels

con.execute(f"""
    CREATE TEMP TABLE passenger_connections AS
    SELECT
        *,

        scheduled_transfer_minutes
            - {MIN_TRANSFER}
            AS scheduled_transfer_buffer,

        CASE
            WHEN outcome_quality
                <> 'eligible_outcome_proxy'
            THEN NULL

            WHEN reported_transfer_minutes
                < {MIN_TRANSFER}
            THEN 1

            ELSE 0

        END AS missed_connection,

        CASE
            WHEN arrival_planned_platform IS NULL
              OR departure_planned_platform IS NULL
            THEN NULL

            WHEN arrival_planned_platform
                = departure_planned_platform
            THEN 1

            ELSE 0

        END AS same_planned_platform

    FROM validated_connections
""")


# 6. Display connection dataset summary

print("\nCONNECTION DATASET SUMMARY")

print(con.execute("""
    SELECT
        COUNT(*) AS total_candidate_connections,

        COUNT(missed_connection)
            AS labelled_connections,

        COUNT(*) FILTER (
            WHERE missed_connection = 1
        ) AS missed_connections,

        COUNT(*) FILTER (
            WHERE missed_connection = 0
        ) AS feasible_connections,

        COUNT(*) FILTER (
            WHERE missed_connection IS NULL
        ) AS unlabelled_connections,

        ROUND(
            100.0 * AVG(missed_connection), 2
        ) AS missed_connection_percentage

    FROM passenger_connections
""").fetchdf().to_string(index=False))


# 7. Report outcome quality

print("\nCONNECTION OUTCOME QUALITY")

print(con.execute("""
    SELECT
        outcome_quality,
        COUNT(*) AS connections
    FROM passenger_connections
    GROUP BY outcome_quality
    ORDER BY connections DESC
""").fetchdf().to_string(index=False))


# 8. Station-level connection analysis

print("\nSTATION LEVEL CONNECTION ANALYSIS")

print(con.execute("""
    SELECT
        station_name,

        COUNT(*) AS candidate_connections,

        COUNT(missed_connection)
            AS labelled_connections,

        SUM(missed_connection)
            AS missed_connections,

        ROUND(
            100.0 * AVG(missed_connection), 2
        ) AS missed_percentage

    FROM passenger_connections
    GROUP BY station_name
    ORDER BY candidate_connections DESC
""").fetchdf().to_string(index=False))


# 9. Small delay impact analysis

print("\nARRIVAL DELAY AND CONNECTION RISK")

print(con.execute("""
    WITH delay_groups AS (
        SELECT
            missed_connection,

            CASE
                WHEN arrival_delay_minutes < 0
                THEN '01 Early arrival'

                WHEN arrival_delay_minutes = 0
                THEN '02 On time'

                WHEN arrival_delay_minutes <= 5
                THEN '03 Small delay: 1-5 min'

                WHEN arrival_delay_minutes <= 10
                THEN '04 Delay: 6-10 min'

                WHEN arrival_delay_minutes <= 30
                THEN '05 Delay: 11-30 min'

                ELSE '06 Delay: over 30 min'

            END AS delay_group

        FROM passenger_connections
        WHERE missed_connection IS NOT NULL
    )

    SELECT
        delay_group,
        COUNT(*) AS connections,
        SUM(missed_connection) AS missed_connections,
        ROUND(
            100.0 * AVG(missed_connection), 2
        ) AS missed_percentage

    FROM delay_groups
    GROUP BY delay_group
    ORDER BY delay_group

""").fetchdf().to_string(index=False))


# 10. Export the passenger connection dataset

con.table("passenger_connections").write_parquet(
    str(folder / "passenger_connections.parquet")
)

con.close()

print("\nPASSENGER CONNECTION DATASET SAVED")
print("PASSENGER CONNECTION CONSTRUCTION COMPLETED")
