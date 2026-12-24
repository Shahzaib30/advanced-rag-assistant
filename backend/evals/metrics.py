"""Scoring rules for the evaluation. All deterministic, so a score can be reproduced and argued with."""

import re

from app.schemas import Chunk

REFUSAL = re.compile(
    r"(do not|don't|doesn't|does not|didn't|not) (\w+ )?"
    r"(have|mention|specif|includ|provid|contain|state|list|find|know)"
    r"|no (specific )?(information|mention|details)|not (mentioned|specified|listed|available|provided)"
    r"|unable to|can only (help|answer|assist)|isn't (mentioned|listed|covered)",
    re.IGNORECASE,
)


def evidence_rank(chunks: list[Chunk], evidence: list[str]) -> int | None:
    """How many results must be read before all the evidence has been seen."""
    seen = ""
    for rank, chunk in enumerate(chunks, start=1):
        seen += chunk.search_text + "\n"
        if all(snippet in seen for snippet in evidence):
            return rank
    return None


def is_self_contained(chunks: list[Chunk], evidence: list[str], subject: str | None) -> bool:
    """Whether one retrieved chunk holds the fact and also names what the fact is about."""
    needed = [*evidence, subject] if subject else evidence
    return any(all(snippet in chunk.search_text for snippet in needed) for chunk in chunks)


def answer_is_correct(case: dict, answer: str) -> bool:
    answer = answer.replace("’", "'")
    if case["type"] == "unanswerable":
        return bool(REFUSAL.search(answer))
    return all(re.search(pattern, answer, re.IGNORECASE) for pattern in case["answer"])
