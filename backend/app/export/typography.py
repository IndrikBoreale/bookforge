"""Typographic corrections on export, per book language."""

import re

QUOTES = {"de": ("„", "“", "‚", "‘"), "en": ("“", "”", "‘", "’")}


def _smart_quotes(text: str, language: str) -> str:
    open_d, close_d, open_s, close_s = QUOTES[language]
    out = []
    single_open = False
    for i, ch in enumerate(text):
        prev = text[i - 1] if i else ""
        nxt = text[i + 1] if i + 1 < len(text) else ""
        opening = not prev or prev.isspace() or prev in "([{—–-/„“"
        if ch == '"':
            out.append(open_d if opening else close_d)
        elif ch == "'":
            if opening and nxt.isalnum():
                out.append(open_s)
                single_open = True
            elif prev.isalnum() and nxt.isalnum():
                out.append("’")  # Apostrophe inside a word: Paul's, it's
            elif single_open:
                out.append(close_s)
                single_open = False
            else:
                out.append("’")  # Elision at the end of a word: geht's, runnin'
        else:
            out.append(ch)
    return "".join(out)


def _fix_wrong_quotes(text: str, language: str) -> str:
    if language == "de":
        # Convert English opening quotation marks before a word into German ones
        text = re.sub(r"(^|[\s(])“(?=\w)", r"\1„", text, flags=re.M)
        text = re.sub(r"(?<=[\w.!?,…])”", "“", text)
    else:
        text = text.replace("„", "“")
    return text


def normalize(text: str, language: str) -> str:
    text = _fix_wrong_quotes(text, language)
    text = _smart_quotes(text, language)
    text = re.sub(r"(?<!\.)\.\.\.(?!\.)", "…", text)
    if language == "de":
        text = re.sub(r"(?<=\S) - (?=\S)", " – ", text)
        text = re.sub(r"(?<=\S) -- (?=\S)", " – ", text)
    else:
        text = re.sub(r"(?<=\S) -{1,2} (?=\S)", "—", text)
    text = re.sub(r"(?<=\S)  +(?=\S)", " ", text)
    return text
