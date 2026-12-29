"""Odd text must not keep the backend busy: the patterns that read answers and blurbs stay fast."""

import random
import re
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
        (rules.check_blurb, "a." * (LONG // 2)),
        (rules.check_blurb, "a-" * (LONG // 2)),
        (rules.check_blurb, "." * LONG),
        (rules.check_blurb, "a@" * (LONG // 2)),
    ],
    ids=[
        "fence",
        "fence-inside",
        "tag-spaces",
        "tag-zeros",
        "markdown",
        "keyword",
        "blurb-dotted",
        "blurb-dashes",
        "blurb-dots",
        "blurb-at",
    ],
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


# What the contact patterns were before they read a run of characters only once
OLD_URL_RE = re.compile(r"(https?://|www\.)\S+|\b[\w.-]+\.(com|de|net|org|io|at|ch)\b", re.I)
OLD_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


def test_contacts_are_found_as_before():
    pieces = ["a", "Mara", "ü", "_", "7", ".", "..", "-", "+", "@", " ", "\n", "/", "(", "!"]
    pieces += ["com", "de", "DE", "io", "www.", "https://", "http:/", "x.de", "a@b.c"]
    pick = random.Random(572)
    found = {True: 0, False: 0}
    for _ in range(30_000):
        text = "".join(pick.choices(pieces, k=pick.randint(1, 9)))
        for old, new in ((OLD_URL_RE, rules.URL_RE), (OLD_EMAIL_RE, rules.EMAIL_RE)):
            expected = bool(old.search(text))
            assert bool(new.search(text)) == expected, (text, new.pattern)
            found[expected] += 1
    assert min(found.values()) > 5_000  # Both answers are really compared


@pytest.mark.parametrize(
    ("blurb", "contact"),
    [
        ("Mehr auf mara-lindqvist.de.", True),
        ("Mehr auf ...skarvik.com!", True),
        ("Schreib an ada+buch@post.example.", True),
        ("Schreib an -ada@post.example", True),
        ("Ende. Der Turm.Dev", False),
        ("Sie wartete... und wartete", False),
        ("mara@turm", False),
    ],
)
def test_contacts_in_a_blurb(blurb, contact):
    assert ("contact" in [issue.code for issue in rules.check_blurb(blurb)]) is contact
