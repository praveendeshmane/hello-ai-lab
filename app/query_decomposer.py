"""Deterministic decomposition of independent questions."""

import re


QUESTION_BOUNDARY = re.compile(
    r"\s+and\s+"
    r"(?=(?:what|when|where|who|why|how|which)\b)",
    flags=re.IGNORECASE,
)


def decompose_query(
    question: str,
    max_parts: int = 3,
) -> list[str]:
    """
    Split independent question clauses.

    Preserve ordinary compound phrases.
    Avoid uncontrolled decomposition.
    """

    if max_parts < 1:
        raise ValueError("max_parts must be positive")

    question = question.strip()

    if not question:
        return []

    parts = QUESTION_BOUNDARY.split(question)

    if len(parts) == 1:
        return [question]

    if len(parts) > max_parts:
        return [question]

    result = []

    for part in parts:

        part = part.strip().rstrip(".,;?").strip()

        if not part:
            continue

        part = part[0].upper() + part[1:]

        result.append(f"{part}?")

    return result