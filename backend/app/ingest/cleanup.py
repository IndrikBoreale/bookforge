import re

# Silbentrennung am Zeilenende: "Leucht-\nturm" -> "Leuchtturm".
# Echte Bindestriche vor Großbuchstaben ("Nord-\nSüd") bleiben erhalten.
_HYPHEN_BREAK = re.compile(r"([^\W\d_])[-‐]\n\s*([a-zäöüß])")
_COMPOUND_BREAK = re.compile(r"([^\W\d_])[-‐]\n\s*([A-ZÄÖÜ])")


def dehyphenate(text: str) -> str:
    text = _HYPHEN_BREAK.sub(r"\1\2", text)
    return _COMPOUND_BREAK.sub(r"\1-\2", text)


def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("­", "")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def join_wrapped_lines(text: str) -> str:
    """Zeilenumbrüche innerhalb eines Absatzes (PDF-Umbruch) zu Leerzeichen machen."""
    paragraphs = re.split(r"\n\s*\n", text)
    return "\n\n".join(" ".join(p.split("\n")).strip() for p in paragraphs if p.strip())
