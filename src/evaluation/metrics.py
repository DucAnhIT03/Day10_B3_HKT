from __future__ import annotations

import os
import sys
import types
from dataclasses import dataclass
from statistics import mean
from typing import Any

from pydantic import BaseModel, Field

from core.config import Settings, require_llm_credentials
from core.utils import normalize_whitespace, read_json, write_json
from retrieval.embeddings import MiniLMEmbeddings
from retrieval.index import LocalEmbeddingIndex
from retrieval.llm import build_llm
from retrieval.qa import answer_question


class JudgeVerdict(BaseModel):
    score: int | None = Field(default=None, ge=1, le=5)
    correct: bool | None = None
    reasoning: str
    mode: str = "llm"


@dataclass(frozen=True)
class EvaluationBundle:
    summary: dict[str, Any]
    answers: list[dict[str, Any]]


def _token_f1(reference: str, prediction: str) -> float:
    ref_tokens = normalize_whitespace(reference).lower().split()
    pred_tokens = normalize_whitespace(prediction).lower().split()
    if not ref_tokens or not pred_tokens:
        return 0.0
    ref_set = set(ref_tokens)
    pred_set = set(pred_tokens)
    overlap = len(ref_set & pred_set)
    if overlap == 0:
        return 0.0
    precision = overlap / len(pred_set)
    recall = overlap / len(ref_set)
    return 2 * precision * recall / (precision + recall)


def _judge_answer(
    settings: Settings, question: str, reference: str, prediction: str
) -> JudgeVerdict:
    prompt = f"""
Evaluate the model answer against the reference answer.

Question: {question}
Reference answer: {reference}
Model answer: {prediction}

Return:
- score from 1 to 5
- correct = true only when the answer is materially correct
- short reasoning
""".strip()
    try:
        require_llm_credentials(settings)
    except RuntimeError as exc:
        return JudgeVerdict(
            reasoning=f"LLM judge was not run: {exc}",
            mode="not_configured",
        )
    try:
        llm = build_llm(settings=settings, temperature=0.0).with_structured_output(
            JudgeVerdict
        )
        return llm.invoke(prompt)
    except Exception as exc:
        return JudgeVerdict(
            reasoning=f"LLM judge failed; no synthetic score was generated: {type(exc).__name__}",
            mode="failed",
        )


def _run_ragas(settings: Settings, answers: list[dict[str, Any]]) -> dict[str, Any]:
    if os.getenv("RUN_RAGAS", "").lower() not in {"1", "true", "yes"}:
        return {"skipped": "Set RUN_RAGAS=1 to enable the slower Ragas pass."}
    try:
        from datasets import Dataset

        if "langchain_community.chat_models.vertexai" not in sys.modules:
            shim = types.ModuleType("langchain_community.chat_models.vertexai")
            shim.ChatVertexAI = type("ChatVertexAI", (), {})
            sys.modules["langchain_community.chat_models.vertexai"] = shim
        from ragas import evaluate
        from ragas.metrics import (
            answer_relevancy,
            context_precision,
            context_recall,
            faithfulness,
        )

        dataset = Dataset.from_dict(
            {
                "question": [item["question"] for item in answers],
                "answer": [item["answer"] for item in answers],
                "ground_truth": [item["ground_truth"] for item in answers],
                "contexts": [item["retrieved_contexts"] for item in answers],
            }
        )
        result = evaluate(
            dataset,
            metrics=[answer_relevancy, context_precision, context_recall, faithfulness],
            llm=build_llm(settings=settings, temperature=0.0),
            embeddings=MiniLMEmbeddings(settings.embedding_model),
        )
        return dict(result)
    except Exception as exc:  # pragma: no cover
        return {"error": f"Ragas evaluation failed: {exc}"}


def evaluate_pipeline(
    settings: Settings,
    index: LocalEmbeddingIndex,
    test_set_path,
    metrics_output_path,
    answers_output_path,
) -> EvaluationBundle:
    test_set = read_json(test_set_path)
    if not isinstance(test_set, list) or not test_set:
        raise ValueError("Evaluation test set must be a non-empty JSON list.")
    answers: list[dict[str, Any]] = []

    for item in test_set:
        result = answer_question(item["question"], settings=settings, index=index)
        judge = _judge_answer(
            settings, item["question"], item["ground_truth"], result.answer
        )
        retrieval_hit = any(
            doc_id in item["ground_truth_doc_ids"]
            for doc_id in result.retrieved_doc_ids
        )
        answers.append(
            {
                "id": item["id"],
                "question_type": item["question_type"],
                "question": item["question"],
                "ground_truth": item["ground_truth"],
                "ground_truth_doc_ids": item["ground_truth_doc_ids"],
                "answer": result.answer,
                "retrieved_doc_ids": result.retrieved_doc_ids,
                "retrieved_contexts": result.retrieved_contexts,
                "retrieval_mode": result.retrieval_mode,
                "answer_mode": result.answer_mode,
                "answer_source_doc_id": result.answer_source_doc_id,
                "answer_source_field": result.answer_source_field,
                "retrieval_hit": retrieval_hit,
                "token_f1": _token_f1(item["ground_truth"], result.answer),
                "judge": judge.model_dump(),
            }
        )

    judged_answers = [
        item
        for item in answers
        if item["judge"].get("mode") == "llm"
        and item["judge"].get("score") is not None
        and item["judge"].get("correct") is not None
    ]
    judge_modes = {item["judge"].get("mode", "failed") for item in answers}
    if judge_modes == {"llm"}:
        judge_mode = "llm"
    elif "llm" in judge_modes:
        judge_mode = "mixed"
    elif judge_modes == {"not_configured"}:
        judge_mode = "not_configured"
    else:
        judge_mode = "unavailable"
    summary = {
        "samples": len(answers),
        "retrieval_hit_rate": mean(
            1.0 if item["retrieval_hit"] else 0.0 for item in answers
        ),
        "mean_token_f1": mean(item["token_f1"] for item in answers),
        "judge_accuracy": (
            mean(1.0 if item["judge"]["correct"] else 0.0 for item in judged_answers)
            if judged_answers
            else None
        ),
        "mean_judge_score": (
            mean(item["judge"]["score"] for item in judged_answers)
            if judged_answers
            else None
        ),
        "judge_samples": len(judged_answers),
        "judge_mode": judge_mode,
    }
    summary["ragas"] = _run_ragas(settings, answers)

    bundle = EvaluationBundle(summary=summary, answers=answers)
    write_json(metrics_output_path, summary)
    write_json(answers_output_path, answers)
    return bundle
