# Phase 26 | Passenger field study readiness

**17 December 2026 · Field effect unavailable.** The [original passenger file](<../continuation/Phase 26 - Actual Passenger Disruption Reduction/03_DATA_TEMPLATES/passenger_outcomes_TEMPLATE.csv>) has a header and zero observations. The [protocol](<../continuation/Phase 26 - Actual Passenger Disruption Reduction/02_PROTOCOL/field_protocol.md>) identifies itself as an unapproved draft. The local approval folder contains only drafts, excluded here. No evidence of implementation or a passenger comparison was found. The [read-only audit](audit_field.py) therefore leaves the effect and interval undefined. Zero observations cannot establish zero effect.

The [historical replay](../evidence/PHASE_24B/historical_replay_report.txt) counts possible transfers under hypothetical holds. It cannot establish who intended to transfer, boarded or arrived late. [DB connection assessments](https://developer-docs.deutschebahn.com/doku/ris-connections-10686902) report predicted feasibility and dispatch status. [Bundestag reply 21/2573, question 5](https://dserver.bundestag.de/btd/21/025/2102573.pdf#page=5) gives annual passenger-weighted long-distance figures for Hannover and reports a regional passenger data gap. Neither links this intervention to passenger outcomes.

## Public evidence and outcome status

The Lower Saxony government reported in parliamentary printed paper 18/10669 that it had no counts of failed scheduled transfers for the requested 2020–2021 period. The 2025 federal response also reported that regional passenger missed-connection information was unavailable to DB InfraGO. The nine Hannover long-distance rates are retained in the [context table](../data/auxiliary/Hannover_long_distance_context_2016_2024.csv). They cannot identify an effect of the regional framework.

The historical replay estimates a potential benefit of 3,209 restored timing opportunities out of 6,624 (48.45%) under its pooled budget. In the prospective primary batch, all three timing failures remained unrecoverable under the five-minute hold cap. There were zero verified regional passenger outcomes or assigned operational intervention groups in the study. A passenger effect estimate and its sign are therefore unknown.

Source: [Lower Saxony parliament, document 18/10669](https://www.landtag-niedersachsen.de/drucksachen/drucksachen_18_12500/10501-11000/18-10669.pdf#page=10) and [Federal parliament, document 21/2573, question 5](https://dserver.bundestag.de/btd/21/025/2102573.pdf#page=5).

## Proposed design for review

Before any pilot, obtain the applicable GISMA ethics clearance, supervisor review and operator permission. Freeze eligibility, consent and data handling, safe actions, overrides, power, follow-up, cancellation rules and observation dates. This proposal has no operational authority.

Within each station, match comparable time blocks by weekday, time and expected demand. Randomly assign one block in each pair to standard practice and the other to framework support. Freeze the assignment register before outcomes. Separate blocks sufficiently to limit spillovers. Review shared trains, passengers and disruptions across blocks and stations.

| Blank register | Required fields |
|---|---|
| [Assignments](assignments_TEMPLATE.csv) | One row per planned block. Use a unique cluster ID, station EVA (Hannover Hbf 8000152, Hildesheim Hbf 8000169, Göttingen 8000128), globally unique pair ID shared by its two blocks, UTC start and end in `YYYY-MM-DDTHH:MM:SSZ`, and `control` or `intervention`. |
| [Outcomes](outcomes_TEMPLATE.csv) | One row per assigned block, including empty blocks. Give cluster ID and integer counts of eligible passengers, verified outcomes, verified misses, departures where staff received framework support and departures with a framework override. Keep unobserved results unknown. |

Use one pre-identified intended transfer per eligible passenger, ascertained independently of assignment. Count a verified failure to board the intended service, including a confirmed cancellation, as a miss. Operators must retain independent verification and deduplication records. Keep identifiers and ticket data out of both exports. Record waiting time, final delay, onboard impacts and propagated delays separately to assess net harm.

## Proposed primary analysis

Pool passengers by assigned arm, retaining overrides. With complete follow-up, **benefit in percentage points = 100 × (standard misses / standard eligible − intervention misses / intervention eligible)**. Positive values favour support. Report each station's arm sizes and follow-up alongside the pooled result.

The [auditor](audit_field.py) rejects duplicate, overlapping, unmatched or inconsistent records. Missing blocks or absent station-arm denominators prevent comparison. With incomplete follow-up and known denominators, it reports only worst-case bounds. For the lower bound all unknown intervention outcomes are misses and all unknown control outcomes successes. Reverse those assignments for the upper bound. These bounds describe missingness only.

For complete outcomes, resample whole matched pairs within stations 10,000 times, seed 20261217. Recompute the pooled contrast and use its 2.5th and 97.5th percentiles. This approximate interval assumes independent, representative pairs within sites. Withhold it for fewer than 20 pairs per site, boundary station-arm rates, control exposure, absent intervention exposure or a degenerate bootstrap. The proposed floor is a reporting safeguard. Determine power separately using baseline risk, cluster sizes, intracluster correlation and target benefit. Verify assignment, coverage, independence and spillovers before interpretation. See [matched cluster inference](https://www.sciencedirect.com/science/article/pii/S0304407624002185) and [cluster trial design](https://pmc.ncbi.nlm.nih.gov/articles/PMC10555937/).

Run `python -B audit_field.py` here to repeat the kit audit. For separately verified aggregate files use `python -B audit_field.py --assignments assignments.csv --outcomes outcomes.csv`. The script only reads files and prints JSON. The present check covered blank inputs and rejection of the historical replay and a missing register. No populated field analysis has been tested on passenger observations.
