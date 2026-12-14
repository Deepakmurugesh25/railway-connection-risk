
from pathlib import Path
import duckdb
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

print("TRANSFER THRESHOLD SENSITIVITY ANALYSIS")
print("=" * 60)

# 1. Locate research datasets

root = Path(__file__).resolve().parent

folder = root / "PROCESSED_DATASETS"
figures = root / "FIGURES"
results = root / "RESULTS"

figures.mkdir(exist_ok=True)
results.mkdir(exist_ok=True)

source = folder / "train_event_outcomes.parquet"

con = duckdb.connect()

con.read_parquet(str(source)).create_view("events")


# 2. Select the three study stations

con.execute("""
    CREATE TEMP TABLE selected_events AS
    SELECT
        *,
        REGEXP_REPLACE(id, '-[0-9]+$', '') AS trip_id
    FROM events
    WHERE station_name IN (
        'Hannover Hbf',
        'Hildesheim Hbf'
    )
    OR station_name ILIKE 'G%ttingen'
""")


# 3. Reconstruct connections using a 3-60 minute window

data = con.execute("""
    SELECT
        a.station_name,
        a.id AS arrival_event_id,
        d.id AS departure_event_id,

        a.arrival_delay_minutes,
        d.departure_delay_minutes,

        DATE_DIFF(
            'second',
            a.arrival_planned_time,
            d.departure_planned_time
        ) / 60.0 AS scheduled_transfer_minutes,

        DATE_DIFF(
            'second',
            a.final_reported_arrival,
            d.final_reported_departure
        ) / 60.0 AS reported_transfer_minutes,

        CASE
            WHEN a.arrival_cancellation_seen
              OR d.departure_cancellation_seen
            THEN 'cancellation_evidence'

            WHEN a.arrival_delay_minutes IS NULL
              OR d.departure_delay_minutes IS NULL
              OR a.arrival_update_snapshot IS NULL
              OR d.departure_update_snapshot IS NULL
            THEN 'missing_outcome'

            WHEN a.arrival_delay_minutes
                NOT BETWEEN -10 AND 180
              OR d.departure_delay_minutes
                NOT BETWEEN -10 AND 180
            THEN 'outside_delay_threshold'

            WHEN a.arrival_update_snapshot
                < GREATEST(
                    a.arrival_planned_time,
                    a.final_reported_arrival
                )
              OR d.departure_update_snapshot
                < GREATEST(
                    d.departure_planned_time,
                    d.final_reported_departure
                )
            THEN 'timing_uncertain'

            ELSE 'eligible_outcome_proxy'

        END AS outcome_quality

    FROM selected_events a

    INNER JOIN selected_events d
        ON a.eva = d.eva

        AND a.trip_id <> d.trip_id

        AND d.departure_planned_time
            >= a.arrival_planned_time
            + INTERVAL '3 minutes'

        AND d.departure_planned_time
            <= a.arrival_planned_time
            + INTERVAL '60 minutes'

    WHERE a.arrival_planned_time
        >= TIMESTAMP '2025-01-01'

      AND a.arrival_planned_time
        < TIMESTAMP '2025-02-01'

      AND d.departure_planned_time
        < TIMESTAMP '2025-02-01'

""").fetchdf()

con.close()

print("\nReconstructed candidate connections:", len(data))


# 4. Define sensitivity analysis function

def analyse_connections(cohort, threshold):

    eligible = cohort[
        cohort["outcome_quality"]
        == "eligible_outcome_proxy"
    ]

    missed = (
        eligible["reported_transfer_minutes"]
        < threshold
    )

    total = len(eligible)
    missed_count = int(missed.sum())

    small_delay = eligible[
        (eligible["arrival_delay_minutes"] > 0)
        & (eligible["arrival_delay_minutes"] <= 5)
    ]

    small_delay_missed = int(
        (
            small_delay["reported_transfer_minutes"]
            < threshold
        ).sum()
    )

    return {
        "minimum_transfer_minutes": threshold,
        "candidate_connections": len(cohort),
        "labelled_connections": total,
        "unlabelled_connections": len(cohort) - total,
        "missed_connections": missed_count,
        "feasible_connections": total - missed_count,
        "missed_percentage": round(
            100 * missed_count / total, 4
        ) if total else float("nan"),
        "small_delay_connections": len(small_delay),
        "small_delay_missed": small_delay_missed,
        "small_delay_missed_percentage": round(
            100 * small_delay_missed / len(small_delay), 4
        ) if len(small_delay) else float("nan")
    }


# 5. Scenario-specific transfer sensitivity

thresholds = [3, 5, 10]

scenario_results = []

for threshold in thresholds:

    cohort = data[
        data["scheduled_transfer_minutes"]
        >= threshold
    ]

    scenario_results.append(
        analyse_connections(cohort, threshold)
    )

scenario = pd.DataFrame(scenario_results)

print("\nSCENARIO-SPECIFIC SENSITIVITY ANALYSIS")
print(scenario.to_string(index=False))


# 6. Verify the original five-minute baseline

original = pd.read_parquet(
    folder / "passenger_connections.parquet",
    columns=["missed_connection"]
)

baseline = scenario.loc[
    scenario["minimum_transfer_minutes"] == 5
].iloc[0]

assert baseline["candidate_connections"] == len(original)

assert baseline["labelled_connections"] == (
    original["missed_connection"].isin([0, 1]).sum()
)

assert baseline["missed_connections"] == (
    original["missed_connection"].eq(1).sum()
)

print("\nFIVE-MINUTE BASELINE VERIFIED")


# 7. Fixed-cohort sensitivity analysis

common_cohort = data[
    data["scheduled_transfer_minutes"] >= 10
]

fixed_results = []

for threshold in thresholds:

    fixed_results.append(
        analyse_connections(
            common_cohort,
            threshold
        )
    )

fixed = pd.DataFrame(fixed_results)

print("\nFIXED-COHORT SENSITIVITY ANALYSIS")
print("Common scheduled window: 10-60 minutes")
print(fixed.to_string(index=False))


# 8. Station-level sensitivity analysis

station_results = []

for threshold in thresholds:

    cohort = data[
        data["scheduled_transfer_minutes"]
        >= threshold
    ]

    for station, group in cohort.groupby(
        "station_name"
    ):

        row = analyse_connections(
            group,
            threshold
        )

        row["station_name"] = station

        station_results.append(row)

station_summary = pd.DataFrame(
    station_results
)

print("\nSTATION-LEVEL SENSITIVITY ANALYSIS")
print(station_summary.to_string(index=False))


# 9. Save statistical results

scenario.to_csv(
    results / "transfer_sensitivity_scenarios.csv",
    index=False
)

fixed.to_csv(
    results / "transfer_sensitivity_fixed_cohort.csv",
    index=False
)

station_summary.to_csv(
    results / "transfer_sensitivity_by_station.csv",
    index=False
)


# 10. Generate research figure

fig, ax = plt.subplots(figsize=(10, 6))

ax.plot(
    scenario["minimum_transfer_minutes"],
    scenario["missed_percentage"],
    marker="o",
    linewidth=2,
    label="Scenario-specific cohort"
)

ax.plot(
    fixed["minimum_transfer_minutes"],
    fixed["missed_percentage"],
    marker="s",
    linewidth=2,
    linestyle="--",
    label="Fixed 10-60 minute cohort"
)

ax.set_title(
    "Sensitivity of Connection Risk to Transfer Assumptions"
)

ax.set_xlabel("Assumed minimum transfer time (minutes)")
ax.set_ylabel("Potential missed connections (%)")
ax.set_xticks(thresholds)
ax.set_ylim(bottom=0)
ax.grid(alpha=0.25)
ax.legend()

plt.tight_layout()

plt.savefig(
    figures / "figure_09_transfer_sensitivity.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)

print("\n" + "=" * 60)
print("SENSITIVITY STATISTICAL TABLES SAVED")
print("SENSITIVITY RESEARCH FIGURE GENERATED")
print("TRANSFER SENSITIVITY ANALYSIS COMPLETED")
