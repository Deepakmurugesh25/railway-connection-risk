"""Create a verification figure for offline replay of the frozen January test scores."""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

parser = argparse.ArgumentParser()
parser.add_argument("--research-root", type=Path, required=True)
parser.add_argument("--phase-root", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
if args.output.exists():
    parser.error(f"Refusing to overwrite existing figure: {args.output}")

scored = pd.read_csv(args.phase_root / "06_PREDICTIONS" / "phase25_offline_replay_scores_2026-12-17.csv", dtype={"eva": "string"})
recorded = pd.read_parquet(args.research_root / "RESULTS" / "ml_test_predictions.parquet")
recorded = recorded.loc[recorded["model_name"] == "C_upstream_schedule__Random_Forest"].copy()
recorded["eva"] = recorded["eva"].astype("string")
keys = ["eva", "arrival_event_id", "departure_event_id"]
matched = scored.merge(
    recorded[keys + ["risk_score", "predicted_label"]],
    on=keys,
    how="outer",
    validate="one_to_one",
    suffixes=("_replayed", "_stored"),
    indicator=True,
)
if len(matched) == 0 or not matched["_merge"].eq("both").all():
    raise SystemExit("Stored and replayed records do not match one-to-one")
old = matched["risk_score_stored"].to_numpy(dtype=float)
new = matched["risk_score_replayed"].to_numpy(dtype=float)
if not np.isfinite(old).all() or not np.isfinite(new).all():
    raise SystemExit("Non-finite probability scores")
delta = new - old
max_delta = float(np.abs(delta).max())
threshold = float(scored["classification_threshold"].iloc[0])
class_differences = int(((new >= threshold).astype(int) != matched["predicted_label"].to_numpy(dtype=int)).sum())
if class_differences:
    raise SystemExit("Replayed classifications do not match stored frozen-threshold classifications")

fig, (left, right) = plt.subplots(1, 2, figsize=(11.2, 4.8), gridspec_kw={"width_ratios": [1.35, 1]})
left.scatter(old, new, s=7, alpha=0.28, color="#176b87", linewidths=0, rasterized=True)
left.plot([0, 1], [0, 1], linestyle="--", linewidth=1.2, color="#cb4b35", label="Identity line")
left.set(xlim=(0, 1), ylim=(0, 1), xlabel="Stored January test probability", ylabel="Offline replay probability", title="Stored vs replayed scores")
left.set_aspect("equal", adjustable="box")
left.grid(True, alpha=0.2)
left.legend(frameon=False, loc="lower right")
left.text(
    0.04, 0.96,
    f"n = {len(matched):,}\nmax |difference| = {max_delta:.2e}\nthreshold disagreements = {class_differences}",
    transform=left.transAxes, ha="left", va="top", fontsize=9,
    bbox={"boxstyle": "round,pad=0.4", "facecolor": "white", "edgecolor": "#cccccc", "alpha": 0.9},
)
right.hist(delta * 1e16, bins=np.arange(-2.75, 3.26, 0.5), color="#176b87", edgecolor="white")
right.axvline(0, color="#cb4b35", linestyle="--", linewidth=1.2)
right.set(xlabel="Replay − stored score (×10⁻¹⁶)", ylabel="Test rows", title="Floating-point score differences")
right.grid(axis="y", alpha=0.2)
fig.suptitle("Frozen Random Forest artifact parity — offline replay", fontsize=14, y=1.02)
fig.text(0.5, -0.02, "Historical January test rows; no retraining, tuning, live feed or outcome labels used as predictors.", ha="center", fontsize=9, color="#444444")
fig.tight_layout()
args.output.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(args.output, dpi=300, bbox_inches="tight")
plt.close(fig)
print(f"Figure created: {args.output}")
print(f"rows={len(matched)} max_abs_difference={max_delta:.17g} threshold_class_differences={class_differences}")
