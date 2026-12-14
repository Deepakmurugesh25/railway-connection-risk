# Small Delays, Large Consequences

**Network-aware machine learning for missed connection risk in German regional rail**

Research evidence repository for supervisor review. The study constructs timing-based connection opportunities from the public Deutsche Bahn dataset (January and February 2025). It compares timetable and network features, temporal and geographical generalisation, and local train-holding counterfactuals. It does **not** measure actual passenger journeys or demonstrate field effectiveness.

## Key results

| Evaluation cohort | Connections | AP | ROC-AUC | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| January original test | 10,468 | 0.3938 | 0.8281 | 35.16% | 54.98% | 0.4289 |
| February original stations | 70,898 | 0.3976 | 0.8254 | 35.26% | 55.77% | 0.4320 |
| February additional stations | 562,207 | 0.1873 | 0.8213 | 6.87% | 89.23% | 0.1276 |

Frozen primary model: `C_upstream_schedule__Random_Forest`. AP denotes average precision. The external station sample has lower precision at the unchanged threshold; the primary model is not retrospectively reselected.

![Geographical comparison](evidence/PHASE_23/FIGURES/22_02_geographical_comparison.png)

The historical February replay uses 70,898 opportunities (a subset already included in the temporal cohort), with 6,624 timing-based failures. The risk-aware policy potentially preserves 3,470 (52.39%) but exceeds its pooled validation holding target. The timetable-aware policy potentially preserves 3,209 (48.45%) within its pooled target, but exceeds it at Hannover separately. These are counterfactual local connection benefits, not passenger savings.

![Historical replay](evidence/PHASE_24B/24_01_historical_policy_tradeoff.png)

## Repository map

- Numbered Python scripts: original research workflow; preserved names/bytes for path and hash dependencies.
- `evidence/PHASE_23`: consolidated tables, 39 figures, reports, manifests and limitations.
- `evidence/PHASE_24B`: historical replay tables, report and two figures.
- `dataset_manifest.json`: source URLs inferred from dataset structure, local filenames and recorded checksums.
- `requirements.txt`: versions recorded in the original Windows environment.
- `verify_evidence.py`: read-only checks of exported evidence; no modelling.
- `download_data.py`: optional data retrieval with SHA256 validation.

## Quick review (no datasets or package installs required)

```powershell
python verify_evidence.py
```

Review the [final findings](evidence/PHASE_23/extended_research_report.txt), [limitations](evidence/PHASE_23/research_limitations.txt), and [historical replay report](evidence/PHASE_24B/historical_replay_report.txt).

## Reproduction notes

Use a fresh Windows working directory and Python 3.13 as recorded in `evidence/PHASE_23/EVIDENCE/15/environment.json`. Keep scripts at the root. Install `requirements.txt` if the exact versions are available; do not silently substitute versions. Original February download files are not included. `python download_data.py --month 2025-01` downloads the January pair and rejects different bytes. Run January phases 01–20 with only the January inputs present (the original scripts discover Parquet files recursively). Then run `python download_data.py --month 2025-02` before Phase 21B. The download helper has not been network-tested in this environment.

Run 01–10, then 11, 11A, 11B, 12–16 in numerical order, followed by 17, 18A–C, 19, 20, 21B–C, 22A–B, 23 and 24B. Phase 21A and 24A were interactive audits, not standalone scripts; their outcomes are documented in the evidence. Some later scripts enforce hashes of the original run and will intentionally stop if recreated outputs differ. Preserve the original local datasets, predictions, and model files for exact replay. The full pipeline has **not** been rerun from this packaged checkout. This export supports reproducibility review, not a guarantee of byte-identical end-to-end reruns.

## Data and academic integrity

Data source: [piebro/deutsche-bahn-data](https://huggingface.co/datasets/piebro/deutsche-bahn-data), reported CC BY 4.0. Original datasets and fitted model binaries are excluded; download only from the source and verify checksums. No code licence is assigned in this package; the researcher must confirm distribution rights. Keep the repository private until university/supervisor approval and review for sensitive material. AI assistance in code, analysis, editing and documentation must be disclosed as required by the university; the GISMA handbook restricts AI use in final assignments unless expressly permitted. This README is a review aid, not a signed originality declaration.

## Limitations

Timing proxies are not observed passenger trips. Earlier horizons have restricted coverage; additional stations are not a nationwide test. January exploratory comparisons reuse test data. Reported final timings may contain existing dispatcher interventions. Local holding costs do not model capacity or propagated delays. Field validation is outstanding. See the full limitations files.
