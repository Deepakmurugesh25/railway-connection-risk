
from pathlib import Path
import duckdb

print("RAILWAY DATA CLEANING AND INTEGRATION")
print("=" * 60)

# 1. Locate original datasets

root = Path(__file__).resolve().parent

planned = Path('C:\\THESIS GISMA UNIVERSITY OF APPLIED SCIENCES\\MASTER THESIS 2026\\DATASETS\\FEBRUARY_2025\\PLAN\\data-2025-02.parquet')
changed = Path('C:\\THESIS GISMA UNIVERSITY OF APPLIED SCIENCES\\MASTER THESIS 2026\\DATASETS\\FEBRUARY_2025\\CHANGE\\data-2025-02.parquet')

# 2. Create output folder

output = root / "PROCESSED_DATASETS"
output.mkdir(exist_ok=True)

con = duckdb.connect()

con.read_parquet(str(planned)).create_view("planned")
con.read_parquet(str(changed)).create_view("changed")

# 3. Consolidate planned railway events

con.execute("""
    CREATE TEMP TABLE clean_planned AS
    SELECT *
    FROM planned
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY id, eva
        ORDER BY snapshot_timestamp,
                 arrival_planned_time NULLS LAST,
                 departure_planned_time NULLS LAST
    ) = 1
""")

# 4. Select regional railway services for February 2025

con.execute("""
    CREATE TEMP TABLE regional_planned AS
    SELECT *
    FROM clean_planned
    WHERE train_type IN (
        'RE', 'RB', 'S', 'ME',
        'NWB', 'ENO', 'erx', 'WFB'
    )
    AND (
        (
            arrival_planned_time >= TIMESTAMP '2025-02-01'
            AND arrival_planned_time < TIMESTAMP '2025-03-01'
        )
        OR
        (
            departure_planned_time >= TIMESTAMP '2025-02-01'
            AND departure_planned_time < TIMESTAMP '2025-03-01'
        )
    )
""")

# 5. Integrate planned and changed records
# Preserve all historical change snapshots

con.execute("""
    CREATE TEMP TABLE integrated AS
    SELECT
        p.*,
        c.snapshot_timestamp AS change_snapshot_timestamp,
        c.arrival_change_time,
        c.departure_change_time,
        c.arrival_change_platform,
        c.departure_change_platform,
        c.arrival_change_path,
        c.departure_change_path,
        c.arrival_change_status,
        c.departure_change_status,
        c.arrival_cancellation_time,
        c.departure_cancellation_time,
        CASE
            WHEN c.id IS NULL THEN 0
            ELSE 1
        END AS matched_update
    FROM regional_planned p
    LEFT JOIN changed c
        ON p.id = c.id
        AND p.eva = c.eva
""")

# 6. Display integration statistics

print("\nDATA CLEANING SUMMARY")

for table in [
    "planned",
    "clean_planned",
    "regional_planned",
    "integrated"
]:
    count = con.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]

    print(table, ":", count)

print("\nINTEGRATION QUALITY")

print(con.execute("""
    SELECT
        COUNT(*) AS integrated_records,
        COUNT(DISTINCT (id, eva)) AS unique_events,
        COUNT(DISTINCT (id, eva)) FILTER (
            WHERE matched_update = 1
        ) AS matched_events,
        COUNT(DISTINCT (id, eva)) FILTER (
            WHERE matched_update = 0
        ) AS unmatched_events
    FROM integrated
""").fetchdf().to_string(index=False))

# 7. Check regional train distribution

print("\nREGIONAL TRAIN DISTRIBUTION")

print(con.execute("""
    SELECT
        train_type,
        COUNT(*) AS events
    FROM regional_planned
    GROUP BY train_type
    ORDER BY events DESC
""").fetchdf().to_string(index=False))

# 8. Export processed datasets

con.table("regional_planned").write_parquet(
    str(output / "regional_planned_events.parquet")
)

con.table("integrated").write_parquet(
    str(output / "integrated_railway_events.parquet")
)

con.close()

print("\nPROCESSED DATASETS SAVED")
print("DATA CLEANING AND INTEGRATION COMPLETED")
