"""Deterministic check for a narrow standalone arithmetic grammar."""

import operator
import re
from dataclasses import replace

from .providers import Answer
from .schema import Chat

EXPRESSION = re.compile(
    r"\s*(?:what is\s+|quanto fa\s+)?([0-9]{1,8})\s*([+*×-])\s*([0-9]{1,8})\s*\??\s*",
    re.IGNORECASE,
)
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "×": operator.mul}


def verify_review(q: Chat, final: Answer) -> tuple[Answer, str]:
    if len(q.messages) != 1 or q.nexus.context or q.nexus.memory:
        return final, "unverified"
    match = EXPRESSION.fullmatch(q.messages[-1].content)
    if not match:
        return final, "unverified"
    a, op, b = match.groups()
    expected = str(OPS[op](int(a), int(b)))
    if final.text.strip() == expected:
        return final, "arithmetic_match"
    if len(expected) > q.max_tokens:
        return final, "insufficient_output_budget"
    # The provider's billed usage stays unchanged. Expose the substitution to callers.
    return replace(final, text=expected, finish="stop"), "calculator_override"


def format_integer(answer: Answer) -> Answer:
    """Extract one unambiguous integer without evaluating the question or using labels."""
    from .schema import BackendError

    text = answer.text.strip()
    # Do not silently accept a prefix that was cut off during generation.
    if answer.finish != "stop":
        raise BackendError("incomplete numeric output")
    match = re.fullmatch(
        r"(?:(?:[+-]?[0-9]+\s*[+*/×-]\s*[+-]?[0-9]+\s*(?:=|is|equals))\s*|"
        r"(?:(?:[A-Za-z'-]+ ){1,16}(?:is|equals)|(?:answer|result)\s*:)\s*)?([+-]?[0-9]+)\.?",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        raise BackendError("ambiguous numeric output")
    return replace(answer, text=match[1].removeprefix("+"))
