"""Topic and conceptual deduplication across titles, concepts, and learning objectives."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable

from content_platform.utils.hashing import hash_text

_STOPWORDS = frozenset({
    "a", "an", "the", "and", "or", "for", "in", "on", "to", "of", "with",
    "how", "why", "what", "when", "using", "vs", "versus", "explained", "guide",
})


def normalize_tokens(text: str) -> list[str]:
    """Normalize text into meaningful lowercase alphanumeric tokens."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w for w in words if w not in _STOPWORDS]


def concept_fingerprint(topic: str, learning_objective: str = "") -> str:
    """Compute a stable fingerprint for the underlying concept."""
    tokens = sorted(set(normalize_tokens(f"{topic} {learning_objective}")))
    return hash_text(" ".join(tokens))[:16]


@dataclass(frozen=True)
class DuplicationCheckResult:
    """Result of checking a candidate topic against existing history."""

    is_duplicate: bool
    reason: str | None = None
    matched_topic: str | None = None
    similarity: float = 0.0


class TopicDeduplicator:
    """Detects exact title, similar title, same concept, and same learning objective."""

    def __init__(self, similarity_threshold: float = 0.72) -> None:
        self.similarity_threshold = similarity_threshold

    @staticmethod
    def _token_jaccard(a: Iterable[str], b: Iterable[str]) -> float:
        sa, sb = set(a), set(b)
        if not sa or not sb:
            return 0.0
        return len(sa & sb) / len(sa | sb)

    def check(
        self,
        candidate_topic: str,
        candidate_objective: str,
        existing_items: list[dict[str, str]],
    ) -> DuplicationCheckResult:
        """Check whether candidate_topic/objective duplicates an existing item."""
        cand_norm = candidate_topic.strip().lower()
        cand_tokens = normalize_tokens(candidate_topic)
        cand_obj_tokens = normalize_tokens(candidate_objective)
        cand_fp = concept_fingerprint(candidate_topic, candidate_objective)

        for item in existing_items:
            ex_topic = item.get("topic", "")
            ex_obj = item.get("learning_objective", "")
            ex_fp = item.get("concept_fingerprint") or concept_fingerprint(ex_topic, ex_obj)

            if ex_topic.strip().lower() == cand_norm:
                return DuplicationCheckResult(True, "exact_title", ex_topic, 1.0)

            if cand_fp == ex_fp:
                return DuplicationCheckResult(True, "same_concept", ex_topic, 1.0)

            seq_ratio = SequenceMatcher(None, cand_norm, ex_topic.strip().lower()).ratio()
            tok_ratio = self._token_jaccard(cand_tokens, normalize_tokens(ex_topic))
            title_sim = max(seq_ratio, tok_ratio)
            if title_sim >= self.similarity_threshold:
                return DuplicationCheckResult(True, "similar_title", ex_topic, round(title_sim, 3))

            if cand_obj_tokens and ex_obj:
                obj_sim = self._token_jaccard(cand_obj_tokens, normalize_tokens(ex_obj))
                if obj_sim >= self.similarity_threshold:
                    return DuplicationCheckResult(True, "same_learning_objective", ex_topic, round(obj_sim, 3))

        return DuplicationCheckResult(False)
