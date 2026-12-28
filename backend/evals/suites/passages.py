"""Stage 3: passage rewrites, rated blind by the owner (app/generation/passage.py)."""

import json

from app.chapters.models import PassageRequest
from app.errors import AppError
from app.generation import passage
from evals.arms import OPUS_55, OPUS_56, SONNET_56, Arm
from evals.cases import Case, span
from evals.suites.blind_base import BlindSuite, Sheet

CONTEXT_WORDS = 130


def passage_text(slug: str, case: Case, variants: int = 1) -> str:
    """The (first) rewrite of the case's passage, as the editor would show it."""
    assert case.book.passage is not None
    start, end = span(case.text, case.book.passage)
    request = PassageRequest(
        content=case.text,
        start=start,
        end=end,
        instruction=case.book.passage.instruction,
        variants=variants,
    )
    stream = passage.stream_passage(slug, case.number, request)
    events = [json.loads(e.removeprefix("data: ")) for e in stream if e.startswith("data: ")]
    last = events[-1]
    if last["type"] != "done":
        raise AppError(502, last.get("code", "unknown"))
    return last["text"]


class PassageSuite(BlindSuite):
    name = "passages"
    title = "Passage rewrites, rated blind"
    section = "passage"
    profile = "passage_variant"
    arms = [
        Arm(OPUS_55, "high", output=3500),
        Arm(OPUS_55, "medium", output=2200),
        Arm(OPUS_56, "medium", output=2200),
        Arm(SONNET_56, "medium", output=2200),
    ]
    limit_usd = 6.0
    pass_marks = [
        "rated as good or better in at least 9 of 12 cases",
        "no factual, name or joining error",
    ]

    def call(self, slug: str, case: Case) -> str:
        return passage_text(slug, case)

    def sheet(self, case: Case) -> Sheet:
        assert case.book.passage is not None
        start, end = span(case.text, case.book.passage)
        before, after = case.text[:start].split(), case.text[end:].split()
        return Sheet(
            task=[
                ("Instruction", case.book.passage.instruction),
                ("Original passage", case.text[start:end]),
            ],
            before=" ".join(["…", *before[-CONTEXT_WORDS:]]) if before else "",
            after=" ".join([*after[:CONTEXT_WORDS], "…"]) if after else "",
        )
