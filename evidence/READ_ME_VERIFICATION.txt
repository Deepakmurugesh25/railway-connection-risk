Research evidence handover: Phases 23 and 24B

This package preserves the two uploaded result archives as separate folders.
Phase 23: 39 figures and its original evidence, manifests and reports.
Phase 24B: 2 new figures and historical replay evidence (41 figures in total).

Independent checks performed on exported Phase 24B evidence:
- ZIP integrity; 13 pooled policy rows (12 frozen policies plus baseline), 39 station rows.
- Policy parameters matched the earlier Phase 20 export.
- Pooled and station counts, reduction percentages, holding cost and budget flags recalculated.
- All additive station totals match pooled totals.
- Phase 20 policy CSV and Phase 21 February prediction Parquet SHA256 hashes match the recorded Phase 24B hashes.
- Both new PNGs visually inspected (approximately 300 DPI).
- 30 PASS lines in the supplied report; not a new independent execution of those checks.

Not independently reproduced: underlying February passenger_connections.parquet hash and row-level historical replay (the local source file is not included in the exported evidence).
The historical replay covers 70,898 constructed connection opportunities at the three original pilot stations, not actual observed passenger journeys.
Recorded timing baseline: 6,624 proxy failures.
Highest reduction: risk_5_0, 3,470 potential connections preserved (52.3853%), 42,815 extra local holding minutes; exceeds pooled 3.75-minute budget.
Highest reduction within its pooled target among tested policies: slack_4_10, 3,209 (48.4450%), 39,528 extra holding minutes. This policy exceeds the target at Hannover when assessed separately.
Five of the twelve frozen policies exceed their pooled February holding budgets.
Historical counterfactual replay does not demonstrate causal or field-measured passenger disruption reduction. Phase 24C remains outstanding and requires operator collaboration and appropriate approvals.
