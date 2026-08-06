# Checkpoint C2 — Clean Data & Frozen Evaluation Set

Status: **PASS**

| Evidence | Value |
| --- | --- |
| Crossref API items | 24 |
| Parsed raw records | 24 |
| Clean records | 24 |
| Frozen questions | 10 |
| Unique ground-truth documents | 4 |
| Test-set SHA-256 | `3DA6E5856BF4B648107AD40075AEB540A0FF6124C365147450D4C21BFC3D09E5` |

## Why the test set is frozen

The questions, reference answers, and ground-truth document IDs must remain identical across baseline, corrupted, and repaired evaluations. Otherwise a metric change could come from a different or easier test set instead of the data state being measured.

## Missing ground-truth document policy

An unexpected missing ID in baseline or repaired data is a broken evaluation contract: stop the pipeline, restore the document from the audited raw snapshot, rebuild the index, and evaluate again. During controlled corruption, keep the frozen question and score the missing document as a retrieval miss. Never silently delete the question or replace its ID.
