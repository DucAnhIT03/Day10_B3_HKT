from __future__ import annotations

import re
from dataclasses import dataclass

from core.config import Settings
from core.utils import first_sentence
from retrieval.index import LocalEmbeddingIndex, SearchResult


@dataclass(frozen=True)
class AnswerResult:
    question: str
    answer: str
    retrieved_doc_ids: list[str]
    retrieved_contexts: list[str]
    retrieved_titles: list[str]
    retrieval_mode: str
    answer_mode: str
    answer_source_doc_id: str
    answer_source_field: str


def _extract_answer(question: str, top_result: SearchResult) -> tuple[str, str]:
    lowered = question.lower()
    metadata = top_result.metadata
    if "who authored" in lowered or "list the authors" in lowered:
        return metadata["authors_joined"], "authors_joined"
    if (
        "when was" in lowered
        or "publication date" in lowered
        or "published on" in lowered
    ):
        return metadata["published"], "published"
    if "what categories" in lowered:
        return metadata["categories_joined"], "categories_joined"
    return first_sentence(metadata["summary"]), "summary"


def answer_question(
    question: str,
    settings: Settings,
    index: LocalEmbeddingIndex,
    top_k: int | None = None,
) -> AnswerResult:
    title_match = re.search(r"'([^']+)'", question)
    exact = index.lookup(title_match.group(1)) if title_match else None
    retrieved = index.search(question, top_k=top_k)
    retrieval_mode = "semantic_vector"
    if exact:
        retrieval_mode = "semantic_vector_plus_exact_title"
        exact_result = SearchResult(
            paper_id=exact["paper_id"],
            title=exact["title"],
            score=1.0,
            content=exact["content"],
            metadata=exact["metadata"],
        )
        deduped = [exact_result] + [
            item for item in retrieved if item.paper_id != exact_result.paper_id
        ]
        retrieved = deduped[: (top_k or settings.top_k)]
    if not retrieved:
        answer = "I don't know from the indexed corpus."
        answer_source_field = ""
        answer_source_doc_id = ""
        answer_mode = "no_supported_answer"
    else:
        answer, answer_source_field = _extract_answer(question, retrieved[0])
        answer_source_doc_id = retrieved[0].paper_id
        answer_mode = "extractive_from_persisted_crossref_record"
    return AnswerResult(
        question=question,
        answer=answer,
        retrieved_doc_ids=[item.paper_id for item in retrieved],
        retrieved_contexts=[item.content for item in retrieved],
        retrieved_titles=[item.title for item in retrieved],
        retrieval_mode=retrieval_mode,
        answer_mode=answer_mode,
        answer_source_doc_id=answer_source_doc_id,
        answer_source_field=answer_source_field,
    )
