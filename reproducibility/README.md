# Reproducing the evidence

Use an isolated checkout with Python 3.13. The original software ran on Windows. The standard checks work without an internet connection or third-party packages. Run commands from the repository root.

```text
python -B reproducibility/verify.py
python -m pip install -r requirements.txt
python -B reproducibility/verify.py --replay
python -B reproducibility/verify.py --trusted-model --replay
```

The last command loads a serialised joblib model. Use it only with the trusted research checkout and independently verified digest. Loading untrusted pickles can execute code. The program checks the original SHA-256 `007a960730145f82f6fadb25cd87ed6c8b79948f70656f5a3376ec538a36e228` before loading. No fitting occurs in the verifier.

## What each check does

1. **Basic** checks the source map, each included dataset, Python syntax, retained evidence, original locks, registry, model digest and scorer. It reconstructs primary reported outcomes from 26 IRIS plans and 53 updates. It also confirms the empty field registers produce an undefined effect.
2. **Replay** runs six isolated outcome tests and synthetic API checks, reconstructs the later exploratory outcomes and compares the February and two December simulations with the committed tables. It uses a temporary directory because the original scripts refuse to overwrite results. Changes in timestamps are expected. It makes no requests to DB.
3. **Trusted model** checks the January time split and identifiers, matches feature rows and outcomes by station and two event IDs, re-scores the three historical cohorts and both locked batches and checks the original decisions. It reports AP and AUC using the archived probabilities and the fresh probabilities separately. Scores are compared to an absolute tolerance of 1e-12. For additional stations the archived AP is 0.187274599698 and a repeat gave 0.187296133992. Near ties can change ranking when probabilities differ at floating-point precision. Both round to 0.1873. The four-place comparisons and the decision checks remain separate.
4. **Large plan tables**, if the supplement is available, support a deeper audit of mapping and input reconstruction. Run `python -B reproducibility/restore_large.py PATH_TO_ZIP` in a fresh checkout. Then run `python -B PHASE_25_IRIS_PILOT_20261217/verify_mapping.py` and `python -B PHASE_25_IRIS_PILOT_20261217/verify_live_features.py`. The latter also requires the trusted model. Existing unequal files are refused.

## Code map

| Location | Role |
|---|---|
| Numbered files in the root | Original 01–24B sequence, with original names and bytes. Use 11, 11A, 11B and 18A–C in order. |
| evidence/PHASE_23/EVIDENCE | Generated 21B and 22A script variants and retained audits. Some historical paths refer to the original study directory. |
| continuation/Phase25_Continuation | Earlier OpenBoards diagnostic, Windows launchers, mocked tests and feature scorer. |
| continuation/Phase 25 - Live Operational Validation | Original model contract, data collection alternatives, parity checks and evaluator. |
| PHASE_25_IRIS_PILOT_20261217 | Capture code, schedule adapter, locks, reports, boundary tests and primary and exploratory assessments. |
| LIVE_PILOT_POLICY_REPLAY_20261218 | Later counterfactual replay on each shadow batch. |
| PHASE_26_FIELD_READINESS and continuation/Phase 26 - Actual Passenger Disruption Reduction | Draft protocol, empty registers, descriptive helper and field evidence audit. |
| SUBMISSION_SUPPORT_2026-12-17 | GTFS.DE feasibility checks and redacted document preparation utilities. The latter depend on private manuscripts, the supplied template, optional PDF tools and local fonts. |
| reproducibility | Portable verification and supplement restoration. |

Phases 21A and 24A were interactive checks. Phase 27 integrates the evidence. No standalone Phase 27 modelling program was found. A [source map](source_map.csv) lists 78 local source occurrences. The work, kit and Phase25_Continuation prefixes identify the study directory, the phases 25–27 package and the separately extracted continuation. The source and release digests are both retained. Identical working and evidence files can share a path. Git also contains the earlier download and evidence checks.

### Adaptations and safeguards

The 30 original numbered scripts were checked byte for byte. The release adapts 21 source occurrences for relative paths, anonymous document labels, API safeguards, launcher portability or digest checking. The locked protocol still records the original machine-specific adapter digest. The exported watcher checks that recorded digest and pins the exact portable adapter separately. No prediction, threshold, dated report or protocol was re-signed. The original code hashes in the final report refer to the collection environment. Use the source map for the exported scripts. The source checker and release manifests provide consistency checks, not independent evidence of recording time.

The IRIS collector and prediction scripts are date-specific research records. Never use them to recreate a past forecast. Use the offline verifier. Optional authenticated OpenBoards tools require a valid subscription and private local input. Test fixtures cover success and HTTP 401 branches without real credentials. The pilot used public IRIS evidence. An authenticated success is not claimed.

### Rebuilding from raw inputs

Use a second empty workspace containing root code, requirements and the root dataset manifest, with no generated outputs. Run `python download_data.py --month 2025-01`, then numbered stages 01–20. Only then add February with `python download_data.py --month 2025-02` and proceed through 21B, 21C, 22A, 22B, 23 and 24B. The early scripts recursively discover input files. Some later stages intentionally require original hashes. The historical modelling scripts include training and may create or replace outputs. Do not execute them in an evidence checkout. Raw retrieval depends on current upstream availability. The checks above use archived predictions and original fitted parameters and do not establish end-to-end retraining equivalence.

The file [datasets.csv](../data/metadata/datasets.csv) distinguishes direct inclusions, larger inputs and two original contact-bearing feeds kept outside Git, and the supplemental derivatives in the current repository edition. The [schema](../data/metadata/parquet_schema.csv) records column types. The model registry and protocol define predictor order. An EVA is a station code. Treat it as text to preserve leading zeroes. A pair key is EVA, arrival event ID and departure event ID. The timing proxy is one for a reported transfer gap below five minutes. A cancellation or missing observation is excluded from binary evaluation. No field benefit can be estimated from these rows.

## Supplementary evidence checks

Run `python -B reproducibility/verify_auxiliary.py` from the repository root for a read-only check of the derivatives. This uses the original study validators in a temporary directory. It does not retrieve the changing feeds or call the passenger field evaluator with aggregate statistics.
