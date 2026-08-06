# Corruption, Repair, and Recovery Report

## RAG metrics comparison

| Metric | Baseline | Corrupted | Repaired |
| --- | ---: | ---: | ---: |
| samples | 7 | 7 | 7 |
| retrieval_hit_rate | 1.0000 | 0.5714 | 1.0000 |
| mean_token_f1 | 1.0000 | 0.3099 | 1.0000 |
| judge_accuracy | N/A | N/A | N/A |
| mean_judge_score | N/A | N/A | N/A |
| judge_samples | 0 | 0 | 0 |
| judge_mode | not_configured | not_configured | not_configured |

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

Dropping a frozen ground-truth document has the strongest retrieval impact because the relevant paper no longer exists in the candidate corpus. Noise can lower semantic rank, while blank fields, stale dates, and duplicates primarily damage answer quality or observability signals.
