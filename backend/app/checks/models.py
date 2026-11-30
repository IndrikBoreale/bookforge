from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

IssueKind = Literal[
    "spelling", "grammar", "style", "typography", "sentence_length", "forbidden_word", "name"
]
LanguageToolStatus = Literal["ok", "unavailable"]


class Issue(BaseModel):
    kind: IssueKind
    offset: int
    length: int
    text: str
    rule_id: str
    # Eigene Prüfungen liefern einen Message-Key für die Oberfläche,
    # LanguageTool liefert fertigen Text in der Buchsprache.
    message_key: str | None = None
    message_params: dict = Field(default_factory=dict)
    message: str = ""
    replacements: list[str] = Field(default_factory=list)

    @property
    def key(self) -> str:
        return issue_key(self.rule_id, self.text)


def issue_key(rule_id: str, text: str) -> str:
    return f"{rule_id}|{' '.join(text.split()).casefold()}"


class CheckReport(BaseModel):
    chapter: int
    content_hash: str
    languagetool: LanguageToolStatus
    issues: list[Issue]
    counts: dict[str, int]
    checked_at: datetime


class IgnoreRequest(BaseModel):
    rule_id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class DictionaryAdd(BaseModel):
    word: str = Field(min_length=1, max_length=100)
