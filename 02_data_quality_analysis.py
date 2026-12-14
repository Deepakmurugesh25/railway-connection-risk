
from pathlib import Path
import duckdb

print("RAILWAY DATA QUALITY ANALYSIS")
print("=" * 60)

files = list(Path("DATASETS").rglob("*.parquet"))

planned = next(
    f for f in files if "PLANNED" in f.parent.name.upper()
)

changed = next(
    f for f in files if "CHANGES" in f.parent.name.upper()
)

con = duckdb.connect()

con.read_parquet(str(planned)).create_view("planned")
con.read_parquet(str(changed)).create_view("changed")


def report(title, query):
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)
    print(con.execute(query).fetchdf().to_string(index=False))


# 1. Record counts and unique events

for table in ["planned", "changed"]:
    report(f"RECORD COUNTS: {table}", f"""
        SELECT
            COUNT(*) AS total_rows,
            COUNT(DISTINCT (id, eva)) AS unique_events,
            COUNT(DISTINCT eva) AS stations,
            COUNT(DISTINCT snapshot_timestamp) AS snapshots
        FROM {table}
    """)


# 2. Train categories

report("TRAIN CATEGORIES", """
    SELECT train_type, COUNT(*) AS records
    FROM planned
    GROUP BY train_type
    ORDER BY records DESC
""")


# 3. Missing values in planned data

report("PLANNED DATA COMPLETENESS", """
    SELECT
        COUNT(*) AS total_rows,
        COUNT(*) - COUNT(id) AS missing_id,
        COUNT(*) - COUNT(eva) AS missing_station,
        COUNT(*) - COUNT(train_type) AS missing_type,
        COUNT(*) - COUNT(arrival_planned_time)
            AS missing_arrival,
        COUNT(*) - COUNT(departure_planned_time)
            AS missing_departure
    FROM planned
""")


# 4. Missing values in changed data

report("CHANGED DATA COMPLETENESS", """
    SELECT
        COUNT(*) AS total_rows,
        COUNT(*) - COUNT(arrival_change_time)
            AS missing_arrival,
        COUNT(*) - COUNT(departure_change_time)
            AS missing_departure,
        COUNT(arrival_cancellation_time)
            AS arrival_cancellation_records,
        COUNT(departure_cancellation_time)
            AS departure_cancellation_records
    FROM changed
""")


# 5. Selected station coverage

report("SELECTED STATION COVERAGE", """
    SELECT
        station_name,
        train_type,
        COUNT(*) AS records
    FROM planned
    WHERE (
        station_name ILIKE 'Hannover Hbf%'
        OR station_name ILIKE 'Hildesheim Hbf%'
        OR station_name ILIKE 'G%ttingen%'
    )
    GROUP BY station_name, train_type
    ORDER BY station_name, records DESC
""")


# 6. Historical snapshot coverage

for table in ["planned", "changed"]:
    report(f"SNAPSHOT COVERAGE: {table}", f"""
        SELECT
            MIN(snapshot_timestamp) AS first_snapshot,
            MAX(snapshot_timestamp) AS last_snapshot,
            COUNT(DISTINCT snapshot_timestamp)
                AS distinct_snapshots
        FROM {table}
    """)

    report(f"SNAPSHOT HOURS: {table}", f"""
        SELECT
            EXTRACT(HOUR FROM
                CAST(snapshot_timestamp AS TIMESTAMP)
            ) AS snapshot_hour,
            COUNT(DISTINCT snapshot_timestamp)
                AS snapshots
        FROM {table}
        GROUP BY snapshot_hour
        ORDER BY snapshot_hour
    """)


# 7. Match planned and changed events

report("DATASET MATCHING", """
    WITH p AS (
        SELECT DISTINCT id, eva
        FROM planned
        WHERE id IS NOT NULL AND eva IS NOT NULL
    ),
    c AS (
        SELECT DISTINCT id, eva
        FROM changed
        WHERE id IS NOT NULL AND eva IS NOT NULL
    )
    SELECT
        COUNT(*) AS planned_events,
        COUNT(c.id) AS matched_events,
        COUNT(*) - COUNT(c.id) AS unmatched_events,
        ROUND(
            100.0 * COUNT(c.id) / NULLIF(COUNT(*), 0),
            2
        ) AS match_percentage
    FROM p
    LEFT JOIN c
        ON p.id = c.id AND p.eva = c.eva
""")

con.close()

print("\nDATA QUALITY ANALYSIS COMPLETED")
