# Final verification checklist

Deepak Murugesh, GH1039545 • Passenger impact edition • 18 December 2026

## Dissertation and supporting evidence

- [x] Created separate PDF and Word files. Preserved the original title, GISMA cover, programme, supervisor, declaration, AI disclosure, acknowledgements and dedication.
- [x] Both PDF and Word pagination checked at 81 pages. The PDF has eight front pages and 73 numbered pages. The separate abstract is page ii. The Word desktop count across the six chapters is 16,676 words. The institutional count may differ.
- [x] Updated the abstract, scope, methodology, February results, operational discussion, limitations, conclusion and appendices. See Sections 4.7, 5.8, 6.2–6.4 and Appendix C.6. Preserved the reported classification failures.
- [x] Rendered both versions. Checked 117 Word navigation targets and 32 external link occurrences across formats. Compared 44 figure images with the source images and checked all 17 Word tables against the generated master. New charts appear in the separate seven-page evaluation.
- [x] Compared the GitHub main revision to local commit 402377eafc00c44383f9972955795b59d452b68d. Earlier dissertation links still identify the archived study version. The extension is local, with no push or release.
- [x] Reran repository checks for 78 source records, 335 dataset hashes, 15 predictors, the model digest, three historical cohorts, two 17 December forecast batches and policy replays. No fitting. The near-tie difference at additional stations rounds to 0.1873 in both versions.
- [x] Reproduced the extension in a fresh output directory with 23 byte-identical result files. Separately checked the cohort, timetable alternatives, route sensitivity and linked downstream exposures in DuckDB. Six evaluation boundary tests passed using isolated test fixtures.
- [x] Verified the service-date exception for the later RE2. Checked both the planned earlier interchange and reported Hannover timings. Kept the destination and timing benefit conditional.
- [x] Verified all 225 predictor values and 15 score decisions from 13 new plan snapshots. The 18 December batch was frozen before the two scheduled arrivals with three alerts and no cutoff violations. Later station updates are recorded separately and do not change this edition.
- [x] Reviewed a 24-entry source inventory, with publication rights distinguished from access. Only the existing operational archive, public railway reports and regional timetable were used in the substantive estimates. No raw passenger records or arbitrary passenger weights were introduced.

## Limits remaining

- [ ] **Actual passenger effect remains unmeasured.** The field audit returned zero assignments and zero observations. The model was never used to direct a service. There are no attributable baseline or intervention rates, reduction percentages, observed passenger-minute savings or passenger confidence intervals.
- [ ] **The 18 December follow-up is separate.** Forecasts at closure cannot be counted as evaluated. The planned last poll is at 14:45 CET or 19:15 IST, subject to network and computer availability. The dated reports show what was actually received.
- [ ] **Institutional status remains unresolved.** Approval for secondary-data work and permission for the reported use of AI were not established by the available documentation. The declaration remains unsigned. The review does not certify compliance, originality, similarity scores or a university decision. No submission was made.

