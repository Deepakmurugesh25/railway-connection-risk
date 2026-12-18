# Secondary sources for the dissertation

[File hashes and source manifest](supplement_manifest.csv) · [Verification script](../../reproducibility/verify_auxiliary.py)

## GTFS.DE and feed contributors

Both extracts come from the original 17 December 2026 captures. Source hashes are preserved in [datasets.csv](../metadata/datasets.csv). These sources tested station and journey identifiers only. The prospective scores and labels used DB IRIS reports.

- [Regional timetable copy](GTFS_DE_regional_20261217_no_contacts.zip) from the [GTFS.DE timetable feed](https://gtfs.de/en/feeds/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The copy drops feed_contact_email, feed_contact_url and attribution_email. Agency names, original attribution organisations and attribution links remain in the archive. The row count sums records across its nine tables, excluding headers.
- [Trip update copy](GTFS_DE_20261217T152248Z_trip_updates.pb) derived from [GTFS.DE real-time data and its listed contributors](https://gtfs.de/en/realtime/). The adaptation is available under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The copy preserves the feed header and 120,273 trip-update entities. It omits all 310 alert entities, which may contain free text and contact details. Its total entity count is correspondingly lower than the original.

Both extracts reproduced all three station stop sets and the trip matching counts below. The station totals can overlap. A trip observed at several stations can appear more than once.

| Site | Real-time trip IDs | Matched static trip IDs | Matched scheduled stop updates |
|---|---:|---:|---:|
| Hannover Hbf | 157 | 97 | 112 |
| Hildesheim Hbf | 30 | 27 | 28 |
| Göttingen | 43 | 42 | 42 |

## Evidence about passengers

[Hannover long-distance series](Hannover_long_distance_context_2016_2024.csv) reproduces the Hannover Hbf row of the [German government's reply, Bundestag 21/2573, question 5, p. 5](https://dserver.bundestag.de/btd/21/025/2102573.pdf#page=5). DB Fernverkehr calculated these person-weighted annual percentages for transfers between its own trains. The reply does not supply an equivalent regional series. The figures have no intervention identifier and cannot be used to calculate the effect of this regional prototype. They are reported in Table C.5 only.

The regional field outcome registers remain empty. A passenger benefit would require linked intended and completed transfers, an implemented policy and comparable normal-service observations. No passengers were contacted and no operational decision was issued.
