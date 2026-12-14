
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

print("EXPLORATORY DATA ANALYSIS")
print("=" * 60)

# 1. Locate the passenger connection dataset

root = Path(__file__).resolve().parent

source = (
    root
    / "PROCESSED_DATASETS"
    / "passenger_connections.parquet"
)

figures = root / "FIGURES"
results = root / "RESULTS"

figures.mkdir(exist_ok=True)
results.mkdir(exist_ok=True)

df = pd.read_parquet(source)

# 2. Select labelled connection outcomes

data = df[df["missed_connection"].isin([0, 1])].copy()

data["missed_connection"] = (
    data["missed_connection"].astype(int)
)

print("\nDATASET SUMMARY")
print("Total candidate connections:", len(df))
print("Labelled connections:", len(data))
print("Unlabelled connections:", len(df) - len(data))
print("Potentially missed:", data["missed_connection"].sum())

print(
    "Missed connection percentage:",
    round(data["missed_connection"].mean() * 100, 2)
)

# 3. Prepare time variables

data["arrival_planned_time"] = pd.to_datetime(
    data["arrival_planned_time"]
)

data["hour"] = data["arrival_planned_time"].dt.hour
data["date"] = data["arrival_planned_time"].dt.date

# 4. Define a reusable analysis function

def analyse(group, filename, title, xlabel):

    summary = data.groupby(
        group,
        observed=True
    )["missed_connection"].agg(
        connections="count",
        missed_connections="sum"
    ).reset_index()

    summary["missed_percentage"] = (
        100
        * summary["missed_connections"]
        / summary["connections"]
    )

    summary["missed_percentage"] = (
        summary["missed_percentage"].round(2)
    )

    print("\n" + "=" * 60)
    print(title)
    print(summary.to_string(index=False))

    summary.to_csv(
        results / f"{filename}.csv",
        index=False
    )

    fig, ax = plt.subplots(figsize=(11, 6))

    bars = ax.bar(
        summary[group].astype(str),
        summary["missed_percentage"]
    )

    if len(summary) <= 10:
        ax.bar_label(
            bars,
            fmt="%.2f%%",
            padding=3,
            fontsize=9
        )

    ax.set_title(title, fontsize=14)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Potential missed connections (%)")
    ax.grid(axis="y", alpha=0.25)
    ax.margins(y=0.15)

    plt.xticks(rotation=35, ha="right")
    plt.tight_layout()

    plt.savefig(
        figures / f"{filename}.png",
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)


# 5. Arrival delay and connection risk

delay = data["arrival_delay_minutes"]

data["delay_group"] = np.select(
    [
        delay < 0,
        delay == 0,
        delay <= 5,
        delay <= 10,
        delay <= 30
    ],
    [
        "01 Early arrival",
        "02 On time",
        "03 1-5 min",
        "04 6-10 min",
        "05 11-30 min"
    ],
    default="06 Over 30 min"
)

analyse(
    "delay_group",
    "figure_01_arrival_delay_risk",
    "Arrival Delay and Potential Missed Connections",
    "Reported arrival delay"
)


# 6. Station-level connection risk

analyse(
    "station_name",
    "figure_02_station_risk",
    "Connection Risk by Railway Station",
    "Railway station"
)


# 7. Scheduled transfer time analysis

data["transfer_group"] = pd.cut(
    data["scheduled_transfer_minutes"],
    bins=[0, 10, 20, 30, 45, 60],
    labels=[
        "5-10 min",
        ">10-20 min",
        ">20-30 min",
        ">30-45 min",
        ">45-60 min"
    ],
    include_lowest=True
)

analyse(
    "transfer_group",
    "figure_03_transfer_time_risk",
    "Scheduled Transfer Time and Connection Risk",
    "Scheduled transfer duration"
)


# 8. Planned platform analysis

arrival_platform = (
    data["arrival_planned_platform"]
    .astype("string")
    .str.strip()
)

departure_platform = (
    data["departure_planned_platform"]
    .astype("string")
    .str.strip()
)

known = (
    arrival_platform.notna()
    & departure_platform.notna()
    & arrival_platform.ne("").fillna(False)
    & departure_platform.ne("").fillna(False)
)

data["platform_group"] = "Unknown platform"

data.loc[
    known & arrival_platform.eq(
        departure_platform
    ).fillna(False),
    "platform_group"
] = "Same planned platform"

data.loc[
    known & arrival_platform.ne(
        departure_platform
    ).fillna(False),
    "platform_group"
] = "Different planned platform"

analyse(
    "platform_group",
    "figure_04_platform_risk",
    "Planned Platform Assignment and Connection Risk",
    "Planned platform category"
)


# 9. Hourly connection risk

analyse(
    "hour",
    "figure_05_hourly_risk",
    "Hourly Variation in Connection Risk",
    "Scheduled arrival hour"
)


# 10. Daily connection risk

analyse(
    "date",
    "figure_06_daily_risk",
    "Daily Connection Risk in January 2025",
    "Scheduled arrival date"
)


# 11. Train category analysis

analyse(
    "arrival_train_type",
    "figure_07_train_category_risk",
    "Connection Risk by Arriving Train Category",
    "Train category"
)


# 12. Machine learning target distribution

target = (
    data["missed_connection"]
    .value_counts()
    .reindex([0, 1], fill_value=0)
)

target.index = [
    "Feasible connection",
    "Potentially missed connection"
]

print("\nTARGET CLASS DISTRIBUTION")
print(target)

target.to_csv(
    results / "target_class_distribution.csv",
    header=["connections"]
)

fig, ax = plt.subplots(figsize=(8, 6))

bars = ax.bar(target.index, target.values)

ax.bar_label(bars, padding=4, fmt="%d")
ax.set_title("Machine Learning Target Distribution")
ax.set_ylabel("Number of labelled connections")
ax.margins(y=0.15)

plt.tight_layout()

plt.savefig(
    figures / "figure_08_target_distribution.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# 13. Report excluded connection outcomes

quality = df["outcome_quality"].value_counts()

quality.to_csv(
    results / "connection_outcome_quality.csv",
    header=["connections"]
)

print("\nCONNECTION OUTCOME QUALITY")
print(quality)

print("\n" + "=" * 60)
print("8 RESEARCH FIGURES GENERATED")
print("STATISTICAL TABLES SAVED")
print("EXPLORATORY DATA ANALYSIS COMPLETED")
