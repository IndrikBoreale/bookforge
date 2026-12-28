"""Odd text must not keep the backend busy: the patterns that read answers and blurbs stay fast."""

import time

import pytest

from app.llm.described import unfenced
from app.marketing import rules, service

LONG = 20_000
LIMIT = 1.0  # seconds; the backtracking patterns took longer, the current ones a few ms


@pytest.mark.parametrize(
    ("read", "text"),
    [
        (unfenced, "```" + " " * 3_000 + "x"),
        (unfenced, "```x" + " " * LONG + "x"),
        (rules.strip_unsupported_tags, "<" + " " * LONG),
        (rules.strip_unsupported_tags, "<" + "0" * 3 * LONG),
        (rules.html_to_markdown, "<" + " " * LONG),
        (service._clean_keyword, "<" + " " * LONG),
    ],
    ids=["fence", "fence-inside", "tag-spaces", "tag-zeros", "markdown", "keyword"],
)
def test_odd_text_is_read_quickly(read, text):
    start = time.perf_counter()
    read(text)
    assert time.perf_counter() - start < LIMIT


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('```json\n{"a": 1}\n```', '{"a": 1}'),
        ('  ```\n{"a": 1}```\n', '{"a": 1}'),
        ("``````", ""),
        ("`````", "`````"),
        ('```json\n{"a": 1}', '```json\n{"a": 1}'),
        ('{"a": 1}', '{"a": 1}'),
    ],
)
def test_unfenced(text, expected):
    assert unfenced(text) == expected


def test_tags_with_spaces_are_still_read():
    assert rules.strip_unsupported_tags('< / P >< b class="x">A< br / >< div >') == "</p><b>A<br>"
    assert rules.html_to_markdown("< p >< B >A< / b >< br />B< / p >") == "**A**\nB"
