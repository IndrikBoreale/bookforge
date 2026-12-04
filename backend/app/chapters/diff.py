"""Prose diff between two chapter texts: sentences first, then words within changed sentences.

A line-based code diff marks a whole paragraph as changed when one word differs. Here
sentences are aligned first and changed sentence groups are compared word by word. If a
group was rewritten almost entirely, it is shown as one deletion and one insertion, which
reads better than a word salad of small changes.
"""

import difflib
import re

from app.chapters import store
from app.chapters.history import AI_KINDS
from app.chapters.models import DiffRequest, DiffResult, DiffSegment
from app.text.analysis import words

# Split after sentence-ending punctuation (also behind closing quotes) and at line breaks.
# The whitespace stays with the preceding chunk, so the chunks add up to the original text.
# Only where a match ends matters, so a line break needs no leading [ \t]* (which would
# make long runs of spaces quadratic to scan).
_BOUNDARY = re.compile(r"(?<=[.!?…:;“”\"»«’])[ \t]+|\n\s*")
_TOKEN = re.compile(r"\s+|[\w’'-]+|[^\w\s]", re.UNICODE)
# Below this similarity a changed sentence group is shown as rewritten as a whole
MIN_WORD_DIFF_RATIO = 0.35


def _chunks(text: str) -> list[str]:
    chunks, last = [], 0
    for match in _BOUNDARY.finditer(text):
        if match.end() > last:
            chunks.append(text[last : match.end()])
            last = match.end()
    if last < len(text):
        chunks.append(text[last:])
    return chunks


def _push(segments: list[DiffSegment], op: str, text: str) -> None:
    if not text:
        return
    if segments and segments[-1].op == op:
        segments[-1].text += text
    else:
        segments.append(DiffSegment(op=op, text=text))


def _word_diff(a: str, b: str) -> list[DiffSegment]:
    ta, tb = _TOKEN.findall(a), _TOKEN.findall(b)
    matcher = difflib.SequenceMatcher(a=ta, b=tb, autojunk=False)
    if matcher.ratio() < MIN_WORD_DIFF_RATIO:
        return [DiffSegment(op="delete", text=a), DiffSegment(op="insert", text=b)]
    ops = matcher.get_opcodes()
    # Changes separated only by whitespace are merged into one change: "old red" → "new
    # blue" reads better than four alternating pieces.
    out: list[DiffSegment] = []
    pending_del, pending_ins = "", ""
    for idx, (tag, i1, i2, j1, j2) in enumerate(ops):
        old, new = "".join(ta[i1:i2]), "".join(tb[j1:j2])
        if tag == "equal":
            between = 0 < idx < len(ops) - 1
            if between and not old.strip() and (pending_del or pending_ins):
                pending_del += old
                pending_ins += new
                continue
            _push(out, "delete", pending_del)
            _push(out, "insert", pending_ins)
            pending_del = pending_ins = ""
            _push(out, "equal", new)
        else:
            pending_del += old
            pending_ins += new
    _push(out, "delete", pending_del)
    _push(out, "insert", pending_ins)
    return out


def diff_texts(a: str, b: str) -> list[DiffSegment]:
    """Segments that rebuild a (equal + delete) and b (equal + insert) in order."""
    ca, cb = _chunks(a), _chunks(b)
    ka, kb = [c.strip() for c in ca], [c.strip() for c in cb]
    segments: list[DiffSegment] = []
    matcher = difflib.SequenceMatcher(a=ka, b=kb, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old, new = "".join(ca[i1:i2]), "".join(cb[j1:j2])
        if tag == "equal":
            if old == new:
                _push(segments, "equal", new)
            else:  # only whitespace differs
                for part in _word_diff(old, new):
                    _push(segments, part.op, part.text)
        elif tag == "delete":
            _push(segments, "delete", old)
        elif tag == "insert":
            _push(segments, "insert", new)
        else:
            for part in _word_diff(old, new):
                _push(segments, part.op, part.text)
    return segments


def changed_words(segments: list[DiffSegment]) -> tuple[int, int]:
    """(added, removed) words."""
    added = sum(len(words(s.text)) for s in segments if s.op == "insert")
    removed = sum(len(words(s.text)) for s in segments if s.op == "delete")
    return added, removed


def chapter_diff(slug: str, number: int, req: DiffRequest) -> DiffResult:
    """Default: the latest Claude version that differs from the target vs. the current text."""
    to_version = req.to_version
    if req.to_text is not None:
        to_version, target = None, req.to_text
    elif to_version is not None:
        target = store.get_version(slug, number, to_version).content
    else:
        versions = store.list_versions(slug, number)
        to_version = versions[0].version if versions else None
        target = store.current_content(slug, number)

    from_version = req.from_version
    if req.from_text is not None:
        from_version, source = None, req.from_text
    elif from_version is not None:
        source = store.get_version(slug, number, from_version).content
    else:
        source, candidates = "", []
        for v in store.list_versions(slug, number):  # newest first
            if v.kind in AI_KINDS and (to_version is None or v.version <= to_version):
                candidates.append(v.version)
        for version in candidates:
            source = store.get_version(slug, number, version).content
            from_version = version
            if source.strip() != target.strip():
                break

    segments = diff_texts(source, target)
    added, removed = changed_words(segments)
    return DiffResult(
        from_version=from_version,
        to_version=to_version,
        segments=segments,
        added_words=added,
        removed_words=removed,
    )
