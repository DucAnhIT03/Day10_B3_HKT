# Checkpoint C2 — Clean Data & Frozen Evaluation Set

Status: **PASS**

| Evidence | Value |
| --- | --- |
| Crossref API items | 24 |
| Parsed raw records | 24 |
| Clean records | 24 |
| Frozen questions | 7 |
| Unique ground-truth documents | 3 |
| Test-set SHA-256 | `036377B42E442681192F0C6DAA4EC21CA6DA9419EF923116012F8060C3BBAA43` |

## Why the test set is frozen

The questions, reference answers, and ground-truth document IDs must remain identical across baseline, corrupted, and repaired evaluations. Otherwise a metric change could come from a different or easier test set instead of the data state being measured.

## Missing ground-truth document policy

An unexpected missing ID in baseline or repaired data is a broken evaluation contract: stop the pipeline, restore the document from the audited raw snapshot, rebuild the index, and evaluate again. During controlled corruption, keep the frozen question and score the missing document as a retrieval miss. Never silently delete the question or replace its ID.
