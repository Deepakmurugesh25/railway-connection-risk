# Small Delays, Large Consequences: A Network-Aware Machine Learning Framework for Predicting Missed Passenger Connections and Assessing Downstream Journey Risk in German Regional Rail

## Dissertation and passenger impact evaluation · 18 December 2026

[Dissertation PDF](Impact_Edition/Deepak_Murugesh_GH1039545_Dissertation.pdf) · [Editable Word document](Impact_Edition/Deepak_Murugesh_GH1039545_Dissertation.docx) · [Abstract](Impact_Edition/Deepak_Murugesh_GH1039545_Abstract.pdf) · [Complete package](Impact_Edition/GH1039545_Impact_Edition.zip)

[Passenger impact report](Impact_Edition/Passenger_Impact_Evaluation.pdf) · [Verification checklist](Impact_Edition/Verification_Checklist.md) · [Research code and data tables](Passenger_Impact/) · [Source inventory](Passenger_Impact/inventory.csv) · [Code ZIP](Impact_Edition/GitHub_ready_Passenger_Impact.zip)

The February simulation restored 3,209 of 6,624 short transfer intervals (48.45%). Actual passenger disruption reduction remains unmeasured. The 18 December forecast extension records 15 forecasts at closure. Subsequent follow-up is separate.

The files and checksums preserve the edition as prepared before upload. References to local publication status in the archived checklist and supplement describe that earlier point in time. This private commit adds those files to the repository. The declaration remains unsigned.

## Research baseline

This private repository contains the complete dissertation evidence on its main branch. The [original study revision](https://github.com/Deepakmurugesh25/railway-connection-risk/tree/2fb9b821780fa443860abc457b853b3617f309c5) identifies the archived model and live pilot. The current edition adds the supplementary evidence and corrects the candidate and fitted predictor counts. The regional study centres on Hannover Hbf, Hildesheim Hbf and Göttingen. Its outcome is a reported gap below five minutes for a potential transfer. Individual boarding was unobserved.

## Dissertation evidence and data access

- The [secondary evidence folder](data/auxiliary/README.md) contains two contact-free GTFS.DE extracts and a nine-year Hannover long-distance series. The extracts reproduce the original identifier tests. The annual percentages are contextual only.
- [The fitted registry](RESULTS/ml_model_registry.json) and [candidate configurations](RESULTS/final_ml_feature_configuration.json) explain Table 4.2. The four configurations proposed 12, 22, 15 and 28 inputs. Removing the constant network_available column where present left 12, 21, 15 and 27. The selected Random Forest retained all 15 inputs.
- Eleven additional large files are distributed in the [original private data release](https://github.com/Deepakmurugesh25/railway-connection-risk/releases/tag/thesis-data-20261218) as Large_railway_data.zip. Restore them with the commands in the reproduction guide.
- The [updated inventory](data/metadata/datasets.csv) lists 335 distributed files tracked here, 11 large files and two unmodified diagnostic sources retained separately. The original data release contains its original inventory. No field outcomes or approvals were added.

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

## Simulated benefit and observed outcomes

The February replay reuses the 70,898 original-station pairs. Of 6,624 timing failures, a risk-aware policy could preserve 3,470 under local holding assumptions. It exceeded its pooled validation budget. A timetable-aware policy preserved 3,209 of 6,624 timing failures (48.45%) in simulation. It satisfied the pooled holding budget and exceeded the Hannover budget. In the primary live sample, none of the tested policies could close the observed shortfalls within the five-minute cap. These counts describe simulations. No field intervention, control service or passenger outcomes were observed. Actual passenger disruption reduction remains unmeasured. The [passenger evidence assessment](PHASE_26_FIELD_READINESS/README.md) records the available sources and the requirements for an actual effect estimate.

![Holding costs and preserved opportunities](evidence/PHASE_24B/24_01_historical_policy_tradeoff.png)

## Attribution and use

Read [data attribution and licence scope](DATA_SOURCES.md) before reuse. This branch is a research record. A full retraining run, a multicentre operational rollout and a causal passenger study are outside the verified checks. University rules on ethics, AI assistance, disclosure and authorship still apply. The private manuscript, credentials, approval correspondence and signed documents are excluded.
