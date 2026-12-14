
from pathlib import Path
import duckdb

print("RAILWAY EVENT INTEGRATION ANALYSIS")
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


# 1. Investigate repeated railway events

for table in ["planned", "changed"]:
    report(f"REPEATED EVENTS: {table}", f"""
        WITH events AS (
            SELECT id, eva, COUNT(*) AS records
            FROM {table}
            GROUP BY id, eva
        )
        SELECT
            COUNT(*) AS unique_events,
            COUNT(*) FILTER (
                WHERE records > 1
            ) AS repeated_events,
            MAX(records) AS maximum_records_per_event,
            ROUND(AVG(records), 2) AS average_records
        FROM events
    """)


# 2. Check conflicting scheduled times

report("PLANNED TIME CONSISTENCY", """
    WITH events AS (
        SELECT
            id,
            eva,
            COUNT(DISTINCT arrival_planned_time) AS arrivals,
            COUNT(DISTINCT departure_planned_time) AS departures
        FROM planned
        GROUP BY id, eva
    )
    SELECT
        COUNT(*) AS total_events,
        COUNT(*) FILTER (
            WHERE arrivals > 1
        ) AS conflicting_arrivals,
        COUNT(*) FILTER (
            WHERE departures > 1
        ) AS conflicting_departures
    FROM events
""")


# 3. Investigate historical delay updates

report("CHANGE UPDATE COVERAGE", """
    WITH events AS (
        SELECT
            id,
            eva,
            COUNT(DISTINCT snapshot_timestamp) AS snapshots,
            COUNT(DISTINCT arrival_change_time) AS arrivals,
            COUNT(DISTINCT departure_change_time) AS departures
        FROM changed
        GROUP BY id, eva
    )
    SELECT
        COUNT(*) AS total_events,
        COUNT(*) FILTER (
            WHERE snapshots > 1
        ) AS multiple_snapshots,
        COUNT(*) FILTER (
            WHERE arrivals > 0
        ) AS events_with_arrival_updates,
        COUNT(*) FILTER (
            WHERE departures > 0
        ) AS events_with_departure_updates,
        COUNT(*) FILTER (
            WHERE arrivals > 1
        ) AS multiple_arrival_times,
        COUNT(*) FILTER (
            WHERE departures > 1
        ) AS multiple_departure_times
    FROM events
""")


# 4. Check conflicting updates within a snapshot

report("SNAPSHOT CONSISTENCY", """
    WITH updates AS (
        SELECT
            id,
            eva,
            snapshot_timestamp,
            COUNT(DISTINCT arrival_change_time) AS arrivals,
            COUNT(DISTINCT departure_change_time) AS departures
        FROM changed
        GROUP BY id, eva, snapshot_timestamp
    )
    SELECT
        COUNT(*) AS event_snapshots,
        COUNT(*) FILTER (
            WHERE arrivals > 1
        ) AS conflicting_arrival_updates,
        COUNT(*) FILTER (
            WHERE departures > 1
        ) AS conflicting_departure_updates
    FROM updates
""")


# 5. Check regional train event matching

report("REGIONAL TRAIN EVENT MATCHING", """
    WITH p AS (
        SELECT DISTINCT id, eva
        FROM planned
        WHERE train_type IN (
            'RE', 'RB', 'S', 'ME',
            'NWB', 'ENO', 'erx', 'WFB'
        )
    ),
    c AS (
        SELECT DISTINCT id, eva
        FROM changed
    )
    SELECT
        COUNT(*) AS regional_events,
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


# 6. Check timestamp data types

for table in ["planned", "changed"]:
    report(f"TIMESTAMP TYPES: {table}", f"""
        SELECT column_name, column_type
        FROM (DESCRIBE SELECT * FROM {table})
        WHERE column_name LIKE '%time%'
    """)

con.close()

print("\nEVENT INTEGRATION ANALYSIS COMPLETED")
