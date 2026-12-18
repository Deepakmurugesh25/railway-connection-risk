# Passenger impact evaluation

Supplement to Deepak Murugesh, GH1039545, *Small Delays, Large Consequences: A Network-Aware Machine Learning Framework for Predicting Missed Passenger Connections and Assessing Downstream Journey Risk in German Regional Rail*. Prepared on 18 December 2026 for the private research repository. The supplement has no remote commit. The dissertation refers to the earlier code and data separately.

## Main finding

The February timetable rule restored 3,209 of 6,624 short intervals in simulation. The study did not hold trains or observe passengers. The field audit returned zero assignments, zero outcome rows and null effects. No public source located links an implemented use of this prototype to passenger outcomes under comparable service. A zero denominator cannot support an effect estimate.

The prospective primary test missed all three short gaps. One exploratory short gap at Hannover could have reached five minutes with four extra minutes. Under a specific regional journey to Göttingen, this would have offered departure 68 minutes earlier than the next comparable scheduled train. An earlier interchange at Sarstedt makes demand for a hold at Hannover uncertain. The 18 December extension contains forecasts at closure only.

## Reproduce the fixed analysis

Use the trusted private [research revision](https://github.com/Deepakmurugesh25/railway-connection-risk/tree/402377eafc00c44383f9972955795b59d452b68d) with its [large file supplement](https://github.com/Deepakmurugesh25/railway-connection-risk/releases/tag/thesis-data-20261218) restored in the original paths. Python 3.13 and the versions in the repository requirements file were used. Use a fresh output directory and keep assertions enabled. These commands illustrate the layout when the supplement sits directly inside the research checkout. Replace ".." with the path to the restored checkout for other layouts. No GitHub token or API key is needed for local reproduction.

```text
python -B analyse.py .. repeat
python -B verify.py .. repeat
python -B figures.py repeat
python -B score_check.py .. --trusted-model
python -B forecast_18/test_evaluation.py
python -B report.py repeat repeat/Impact.pdf
```

The report needs ReportLab, Pillow and Windows Calibri and Times New Roman. Its narrative describes this dated edition and includes checks against the dated output. It does not update automatically for other experiments. Only load a trusted model. The replay verifies the model digest before loading. No model is fitted.

The source inventory in inventory.csv includes study eligibility and reuse notes. The numbered sources in the report follow the same order. See SEARCH.md for the search scope. search.py repeats the optional public Figshare metadata queries when given a new JSON path. Web results change over time.

## Output map

- results/inputs.json records research file digests. repository_replay.txt records the frozen model and original project replay. Score differences around machine precision changed one tie-sensitive average precision estimate for the additional stations. The additional-stations estimate rounds to 0.1873 in both runs.
- results/availability.csv, alternatives.csv and search_windows.csv describe matches from departures in the original three stations. The alternative must leave after the planned departure, within three hours and at least five minutes after the reported incoming time. It must match the departure category, line and full onward path. Exclude the two original trips and known cancellations. The scheduled difference uses the later scheduled departure minus the reported departure with the simulated hold added. The reported difference substitutes the later reported time and does not check whether that alternative was actually boarded. A blank is unknown. The boundary flag identifies possible right censoring.
- results/daily.csv and bootstrap.json resample prediction dates jointly across sites. The ratio pools counts before division. Dependence over dates, model selection, true walking times and passenger demand remain outside the range.
- results/route_check.csv groups all pairs by an exact shared stop name. The revised trigger in screen.csv excludes such pairs from triggering a hold but includes every affected pair in the overall restoration count. This was explored after examining the Hannover case. Shared names can be ambiguous and a shared stop need not be usable.
- results/propagation.csv, exposed.csv, external_stress.csv and external_exposures.csv trace the original timetable rule only. At a later monitored arrival the most recent qualifying upstream hold on the same trip contributes a fixed residual from zero to four minutes. Several pairs may share a train. The analysis does not iterate new decisions, model scarcity or add residuals from multiple holds. External pairs come from the separate 562,207-pair sample. Do not divide their losses by the original three-site denominator or present a combined passenger effect.
- results/hannover.json, direct_services.csv and earlier_interchange.csv reconstruct the 17 December scenario. GTFS stop names, times and lines identify a timetable pattern without proving that GTFS trip identifiers equal IRIS train identifiers. The first later direct regional train applies by calendar exception. Break-even values divide train delays valued at one passenger-minute per minute by conditional journey gains. The threshold is a ratio to affected onboard load, without observed weights or monetary valuations.
- results/field.json records undefined passenger estimands. Results include three charts as SVG and 300 dpi PNG. No survey weights, personal data or fabricated field rows were added.

## Forecast audit

forecast_18 contains derived schedules, scores, checksums, plan metadata and verification code. The complete raw archive stays in the original local PHASE_25_EXTENSION_20261218 directory. This is a separate dated experiment. The decision log uses UTC and the timetable uses Europe/Berlin time. No third-party timestamp certification is claimed. The initial Hannover change response had an HTTP date in the same whole second as lock closure. Its exact digest is excluded in evaluate.py and the later replacement is used. It cannot provide an outcome before train movement.

score_check.py can verify the 15 scores from the included inputs without the XML. For a full plan reconstruction use forecast_18/verify_live_features.py with two path arguments, the trusted research checkout and the original local extension directory containing original_xml. To re-evaluate stored changes, set IRIS_18_ARCHIVE to that original local directory and run forecast_18/evaluate.py. This writes a new timestamped report there. follow_up.py accepts the same local directory as its first argument and displays the latest report as HTML. With --monitor it checks for updates until 14:49 CET on the study date.

The dated collectors and locking script document how the forecasts were produced. Do not run them to recreate a past prediction. The portable copy replaces a local kit path, adds archive selection to capture.py and watch.py, and takes explicit paths for verification. The original lock records the hashes of the original local adapters. Only that original archive passes its adapter integrity check. Neither the source evidence nor the recorded hashes were rewritten for distribution. Preserve bytes during checkout.

## Attribution and use

February train data from Deutsche Bahn via [piebro](https://huggingface.co/datasets/piebro/deutsche-bahn-data), adapted into metrics, joins and figures under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Regional schedule excerpts adapted from [GTFS.DE](https://www.gtfs.de/en/feeds/de_rv/) and [DELFI e.V.](https://www.delfi.de) under CC BY 4.0. Feed credits include erixx and DB Regio AG Nord. Only timetable rows are used, with no route geometry. No real-time GTFS extract is redistributed here.

IRIS reports are attributed to Deutsche Bahn AG and DB InfraGO AG. The [Timetables catalogue](https://developers.deutschebahn.com/db-api-marketplace/apis-test/product/228354) describes CC BY 4.0. The direct IRIS endpoint is distinct. This package excludes raw extension XML. The data are transformed and no endorsement is implied. Other sources are cited only. No new public licence for the thesis or model is granted.

The project has no identified implemented intervention, assigned comparison groups or verified passenger outcomes. No assertion of ethics clearance or AI permission is made. The author remains responsible for the university declaration.

