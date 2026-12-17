"""Phase 26. Read-only audit of a draft protocol or matched station-block aggregates.

The default audit reads the original kit plus the local blank registers. For a
future study use both --assignments and --outcomes. Never reads train timings
as passenger outcomes. All output goes to stdout. No packages required.
"""
import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = (HERE.parent / "continuation"
       / "Phase 26 - Actual Passenger Disruption Reduction")
SITES = {"8000152": "Hannover Hbf", "8000169": "Hildesheim Hbf", "8000128": "Göttingen"}
ARMS = ("control", "intervention")
ASSIGN = "cluster_id station_eva pair_id start_utc end_utc assigned_arm".split()
OUT = "cluster_id eligible observed missed supported_departures overrides".split()
PASSENGER = ("study_id cluster_id assigned_arm eligible_transfer missed_intended_connection "
             "final_destination_delay_minutes waiting_minutes followup_complete").split()
MIN_PAIRS, REPS, SEED = 20, 10000, 20261217


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        if rows.fieldnames != fields:
            raise ValueError(f"{path.name} requires exactly {','.join(fields)}")
        for r in rows:
            if None in r or any(not x or x.strip() != x for x in r.values()):
                raise ValueError(f"{path.name} line {rows.line_num} has a missing or invalid field")
            yield r


def inspect_kit(kit):
    p = kit / "02_PROTOCOL/field_protocol.md"
    f = kit / "03_DATA_TEMPLATES/passenger_outcomes_TEMPLATE.csv"
    helper = kit / "04_PYTHON/descriptive_effect.py"
    return {
        "protocol_heading": p.read_text(encoding="utf-8-sig").splitlines()[0],
        "passenger_template_data_rows": sum(1 for _ in records(f, PASSENGER)),
        "approval_folder_filenames_only": sorted(q.name for q in (kit / "01_APPROVALS").glob("*") if q.is_file()),
        "sha256": {str(q): digest(q) for q in (p, f, helper)},
        "limits": "File checks only. Approval, assignment and field delivery cannot be inferred.",
    }


def read_registers(a, o):
    roster, counts = {}, {}
    pairs, windows = defaultdict(dict), defaultdict(list)
    for r in records(a, ASSIGN):
        cid, pair, arm = r["cluster_id"], r["pair_id"], r["assigned_arm"]
        site = r["station_eva"].removeprefix("0")
        if cid in roster or site not in SITES or arm not in ARMS:
            raise ValueError("Duplicate cluster, unknown station or invalid arm")
        if arm in pairs[pair]:
            raise ValueError("Pair IDs must be unique across sites with one cluster per arm")
        start, end = [datetime.strptime(r[k], "%Y-%m-%dT%H:%M:%SZ") for k in ("start_utc", "end_utc")]
        if end <= start:
            raise ValueError("Block must end after it starts")
        windows[site].append((start, end))
        pairs[pair][arm] = cid
        roster[cid] = (site, arm)
    for blocks in windows.values():
        blocks.sort()
        if any(b[0] < a[1] for a, b in zip(blocks, blocks[1:])):
            raise ValueError("Overlapping blocks within station")
    strata = defaultdict(list)
    for key in sorted(pairs):
        pair = pairs[key]
        if set(pair) != set(ARMS) or len({roster[c][0] for c in pair.values()}) != 1:
            raise ValueError("Each pair must have both arms at one station")
        strata[roster[pair['control']][0]].append(tuple(pair[k] for k in ARMS))
    for r in records(o, OUT):
        cid = r["cluster_id"]
        if cid in counts or cid not in roster:
            raise ValueError("Duplicate or unassigned outcome cluster")
        if not all(re.fullmatch(r"[0-9]+", r[k]) for k in OUT[1:]):
            raise ValueError("Counts must be non-negative integers")
        values = tuple(int(r[k]) for k in OUT[1:])
        if not values[2] <= values[1] <= values[0]:
            raise ValueError("Expected missed <= observed <= eligible")
        counts[cid] = values
    return roster, counts, strata


def arm_summary(ids, counts):
    present = [counts[c] for c in ids if c in counts]
    if not present:
        return dict(assigned_blocks=len(ids), missing_blocks=len(ids), eligible=None,
                    observed=None, missed=None, unknown_outcomes=None, followup_pct=None,
                    supported_departures=None, overrides=None, zero_eligible_blocks=None)
    d = {k: sum(v[i] for v in present) for i, k in enumerate(OUT[1:])}
    n = d["eligible"]
    d.update(assigned_blocks=len(ids), missing_blocks=len(ids)-len(present),
             zero_eligible_blocks=sum(v[0] == 0 for v in present),
             unknown_outcomes=n-d["observed"],
             followup_pct=100*d["observed"]/n if n else None)
    return d


def paired_interval(strata, counts):
    """Approximate conditional interval, for independent matched pairs within sites."""
    rng = random.Random(SEED)
    draws = []
    for _ in range(REPS):
        nc = ni = mc = mi = 0
        for site in SITES:
            pairs = strata[site]
            for c, i in rng.choices(pairs, k=len(pairs)):
                nc += counts[c][0]
                ni += counts[i][0]
                mc += counts[c][2]
                mi += counts[i][2]
        if not nc or not ni:
            return None
        draws.append(100*(mc/nc-mi/ni))
    draws.sort()
    lo, hi = draws[249], draws[9749]  # 2.5% and 97.5% nearest ranks of 10,000
    return [lo, hi] if hi > lo else None


def assess(a, o):
    roster, counts, strata = read_registers(a, o)
    by_site = {}
    for site, name in SITES.items():
        by_site[name] = {"pairs": len(strata[site])}
        for arm in ARMS:
            ids = [cid for cid, val in roster.items() if val == (site, arm)]
            by_site[name][arm] = arm_summary(ids, counts)
    res = dict(status="incomplete", assignments=len(roster), outcome_rows=len(counts),
               missing_blocks=len(roster)-len(counts), stations=by_site,
               benefit_pp=None, approximate_95pct_interval_pp=None,
               missing_outcome_bounds_pp=None, warnings=[],
               register_sha256={str(q): digest(q) for q in (a, o)})
    if not roster:
        res["status"] = "no_assigned_clusters_or_passenger_observations"
        return res
    if res["missing_blocks"]:
        res["warnings"].append("Entire block missing. Reported counts cover returned blocks only.")
        return res
    if any(not s[arm]["eligible"] for s in by_site.values() for arm in ARMS):
        res["warnings"].append("At least one station-arm lacks an eligible denominator.")
        return res
    for s in by_site.values():
        c, i = s["control"], s["intervention"]
        s["balance_control_minus_intervention"] = {
            "eligible_count": c["eligible"] - i["eligible"],
            "followup_pp": c["followup_pct"] - i["followup_pct"],
        }
    c, i = [arm_summary([cid for cid, (_, x) in roster.items() if x == arm], counts) for arm in ARMS]
    res["pooled"] = dict(zip(ARMS, (c, i)))
    if c["supported_departures"] or c["overrides"]:
        res["warnings"].append("Control exposure recorded. Audit contamination and retain assigned arms.")
    if not i["supported_departures"]:
        res["warnings"].append("No supported departures recorded in intervention arm.")
    if c["unknown_outcomes"] or i["unknown_outcomes"]:
        res["status"] = "missing_followup_bounds_only"
        res["missing_outcome_bounds_pp"] = [
            100*(c["missed"]/c["eligible"] - (i["missed"]+i["unknown_outcomes"])/i["eligible"]),
            100*((c["missed"]+c["unknown_outcomes"])/c["eligible"] - i["missed"]/i["eligible"])]
        return res
    res["status"] = "descriptive_assigned_arm_comparison"
    res["benefit_pp"] = 100*(c["missed"]/c["eligible"] - i["missed"]/i["eligible"])
    if min(map(len, strata.values())) < MIN_PAIRS:
        res["warnings"].append("Below the proposed minimum of 20 independent pairs per station.")
    if any(s[arm]["missed"] in (0, s[arm]["eligible"]) for s in by_site.values() for arm in ARMS):
        res["warnings"].append("Boundary event rate in at least one station-arm.")
    if not res["warnings"]:
        res["approximate_95pct_interval_pp"] = paired_interval(strata, counts)
        if res["approximate_95pct_interval_pp"] is None:
            res["warnings"].append("Degenerate or undefined bootstrap. No interval.")
    return res


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kit", type=Path, default=KIT)
    p.add_argument("--assignments", type=Path)
    p.add_argument("--outcomes", type=Path)
    args = p.parse_args()
    if bool(args.assignments) != bool(args.outcomes):
        p.error("Supply both aggregate registers or neither")
    report = {"scope": "Readiness and descriptive checks only. No causal inference or approval verification."}
    if not args.assignments:
        report["original_kit"] = inspect_kit(args.kit)
    report["cluster_audit"] = assess(args.assignments or HERE/"assignments_TEMPLATE.csv",
                                     args.outcomes or HERE/"outcomes_TEMPLATE.csv")
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, csv.Error, IndexError) as err:
        sys.exit(f"Audit stopped. No effect reported. {err}")
