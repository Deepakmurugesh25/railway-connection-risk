# Small Delays, Large Consequences

**Network-aware machine learning for missed connection risk in German regional rail**

This private research branch covers Hannover Hbf, Hildesheim Hbf and Göttingen. Its unit of analysis is a possible transfer between two trains. A reported transfer gap below five minutes defines a timing failure. The data cannot tell us whether an individual passenger intended to transfer or actually boarded.

## Start here

- [Reproduction guide and test scope](reproducibility/README.md)
- [Every local source file mapped to a Git path](reproducibility/source_map.csv)
- [Dataset inventory](data/metadata/datasets.csv) and [Parquet column types](data/metadata/parquet_schema.csv)
- [Historical results](evidence/PHASE_23/primary_model_comparison.csv) and [historical policy simulation](evidence/PHASE_24B/historical_policy_metrics.csv)
- [Prospective pilot](PHASE_25_IRIS_PILOT_20261217/FINDINGS.md), [policy results](LIVE_PILOT_POLICY_REPLAY_20261218/policy_results.csv) and [passenger evidence assessment](PHASE_26_FIELD_READINESS/README.md)

From the repository root, run `python -B reproducibility/verify.py` with Python 3.13 for the read-only, standard-library review. No database account, credentials or network access are required. The model is loaded only with the explicit trusted-model option below.

## What was measured

| Cohort | Evaluated pairs | Average precision | ROC AUC | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| January 2025 test | 10,468 | 0.3938 | 0.8281 | 35.16% | 54.98% |
| February, original stations | 70,898 | 0.3976 | 0.8254 | 35.26% | 55.77% |
| February, additional stations | 562,207 | 0.1873 | 0.8213 | 6.87% | 89.23% |

The Random Forest uses the frozen 15-predictor schedule configuration and the original threshold of 0.18959134120963123. The two February cohorts test different questions. Lower precision at additional stations limits the case for transfer to new locations.

![Results across station groups](evidence/PHASE_23/FIGURES/22_02_geographical_comparison.png)

## Live shadow pilot on 17 December 2026

| Batch | Locked | Eligible | True positives | False positives | True negatives | False negatives |
|---|---:|---:|---:|---:|---:|---:|
| Primary | 84 | 82 | 0 | 27 | 52 | 3 |
| Later exploratory | 31 | 28 | 1 | 10 | 17 | 0 |

All three primary timing failures went undetected. The exploratory run began after interim results and shared five events with the primary batch. Analyse it separately. The observations cover one evening and reported times may include forecasts. No alerts were sent to passengers or dispatchers.

## Interpreting the policy experiments

The February replay reuses the 70,898 original-station pairs. Of 6,624 timing failures, a risk-aware policy could preserve 3,470 under local holding assumptions. It exceeded its pooled validation budget. A timetable-aware policy preserved 3,209 within its pooled budget but exceeded the Hannover budget. In the primary live sample, none of the tested policies could close the observed shortfalls within the five-minute cap. These counts describe simulations. No field intervention, control service or passenger outcomes were observed. Actual passenger disruption reduction remains unmeasured.

![Holding costs and preserved opportunities](evidence/PHASE_24B/24_01_historical_policy_tradeoff.png)

## Attribution and use

Read [data attribution and licence scope](DATA_SOURCES.md) before reuse. This branch is a research record. A full retraining run, a multicentre operational rollout and a causal passenger study are outside the verified checks. University rules on ethics, AI assistance, disclosure and authorship still apply. The private manuscript, credentials, approval correspondence and signed documents are excluded.
