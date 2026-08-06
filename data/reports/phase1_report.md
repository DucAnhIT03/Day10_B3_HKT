# Phase 1 Baseline Report

## Source and corpus

| Field | Value |
| --- | --- |
| source_api | Crossref REST API |
| source_query | agentic retrieval augmented generation large language model |
| source_filter | from-pub-date:2026-02-07,has-abstract:true |
| source_refreshed | False |
| raw_records | 24 |
| clean_records | 24 |
| test_samples | 10 |
| embedding_model | sentence-transformers/all-MiniLM-L6-v2 |
| embedding_dimensions | 384 |
| chroma_collection | papers-baseline |
| run_at_utc | 2026-08-06T04:10:10.489244+00:00 |

## RAG evaluation

| Metric | Value |
| --- | ---: |
| samples | 10 |
| retrieval_hit_rate | 1.0000 |
| mean_token_f1 | 1.0000 |
| judge_accuracy | 1.0000 |
| mean_judge_score | 5 |
| judge_mode | heuristic_fallback |
| ragas | {"skipped": "Set RUN_RAGAS=1 to enable the slower Ragas pass."} |

## Metric interpretation

- **Retrieval hit rate** measures the retrieval/vector-search component: a question is a hit when at least one expected `ground_truth_doc_ids` value appears in the top-k documents returned by ChromaDB. It does not, by itself, prove that the final answer is correct.
- **Token F1** measures lexical overlap between the generated answer and the frozen ground truth. Even when retrieval finds the correct paper, an LLM may paraphrase, add context, omit words, or use different word forms, so a semantically correct answer can score below 1.0.
- A Token F1 of 1.0 is possible only when the compared token content matches exactly. If this baseline reaches 1.0 in heuristic-fallback mode, it reflects deterministic extraction from the source text and should not be assumed for free-form LLM answers.

## Data quality

Overall status: **PASS**

| Check | Dimension | Status | Observed | Expected |
| --- | --- | --- | --- | --- |
| row_count | volume | PASS | 24 | > 0 |
| paper_id_completeness | completeness | PASS | {"complete_rows": 24, "total_rows": 24} | 100% non-blank |
| title_completeness | completeness | PASS | {"complete_rows": 24, "total_rows": 24} | 100% non-blank |
| summary_completeness | completeness | PASS | {"complete_rows": 24, "total_rows": 24} | 100% non-blank |
| text_for_embedding_completeness | completeness | PASS | {"complete_rows": 24, "total_rows": 24} | 100% non-blank |
| published_completeness | completeness | PASS | {"complete_rows": 24, "total_rows": 24} | 100% non-blank |
| paper_id_uniqueness | uniqueness | PASS | {"duplicate_rows": 0, "total_rows": 24} | 0 duplicates |
| summary_min_length | validity | PASS | {"minimum_chars": 826, "short_rows": 0} | >= 100 characters |
| publication_freshness | freshness | PASS | {"maximum_age_days": 175, "missing_age_rows": 0, "stale_rows": 0} | all age_days <= 180 |

## Freshness

Overall status: **PASS**

| Field | Value |
| --- | --- |
| generated_at | 2026-08-06T04:10:14.689004+00:00 |
| freshness_threshold_days | 180 |
| latest_published | 2026-08-01 |
| oldest_published | 2026-02-12 |
| maximum_age_days | 175 |
| missing_published_rows | 0 |
| stale_rows | 0 |
| total_rows | 24 |
| is_fresh | True |
| status | PASS |

## Baseline conclusion

The clean corpus passed all configured quality and freshness gates and is the reference state for subsequent corruption and repair experiments.
