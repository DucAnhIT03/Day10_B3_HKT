# Corruption, Repair, and Recovery Report

## RAG metrics comparison

| Metric | Baseline | Corrupted | Repaired |
| --- | ---: | ---: | ---: |
| samples | 7 | 7 | 7 |
| retrieval_hit_rate | 1.0000 | 0.5714 | 1.0000 |
| mean_token_f1 | 1.0000 | 0.3099 | 1.0000 |
| judge_accuracy | 1.0000 | 0.2857 | 1.0000 |
| mean_judge_score | 5 | 2.1429 | 5 |
| judge_mode | heuristic_fallback | heuristic_fallback | heuristic_fallback |

## Observability comparison

| Signal | Baseline | Corrupted | Repaired |
| --- | --- | --- | --- |
| Quality status | PASS | FAIL | PASS |
| Failed quality checks | None | summary_completeness, paper_id_uniqueness, summary_min_length, publication_freshness | None |
| Freshness status | PASS | FAIL | PASS |
| Stale rows | 0 | 1 | 0 |
| Maximum age (days) | 175 | 9714 | 175 |

## Impact and recovery

- Retrieval hit rate dropped by **0.4286** after corruption.
- Mean token F1 dropped by **0.6901** after corruption.
- Repair recovered **0.4286** retrieval-hit-rate points.
- Repair restored the baseline RAG metrics and all observability gates.

## Corruption interpretation

Dropping a document referenced by the frozen `ground_truth_doc_ids` has the strongest direct retrieval impact because the relevant paper no longer exists in the candidate corpus, so no embedding or ranking improvement can return it. Noise can lower semantic rank, while blank fields, stale dates, and duplicates primarily damage answer quality or observability signals.

## Why repair uses the raw snapshot

Repair must rebuild from the persisted raw snapshot instead of fetching Crossref again. The snapshot is the immutable, auditable source used by the baseline, so it isolates corruption as the experiment's only changed variable. A live API can add, remove, or update records and can also be unavailable or rate-limited; using it would make any apparent recovery non-reproducible and impossible to attribute solely to the repair logic.
