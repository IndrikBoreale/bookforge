from typing import Literal

from pydantic import BaseModel, Field

from app.bible.models import Voice


class SuggestRequest(BaseModel):
    # Story Bible entry; negative for an entry of the series Bible
    entity_id: int


class VoiceCheckResult(BaseModel):
    """What a dialogue check did; the findings themselves are open issues of the chapter."""

    # Characters with a voice profile that the chapter names
    characters: list[str]
    findings: int


class VoiceDraft(BaseModel):
    """Claude's answer when it suggests a profile: `Voice` without its length limits."""

    style: str
    address: str
    habits: list[str]
    avoid: list[str]
    examples: list[str]

    def voice(self) -> Voice:
        return Voice(
            style=self.style.strip()[:2000],
            address=self.address.strip()[:500],
            habits=self.habits[:5],
            avoid=self.avoid[:5],
            examples=self.examples[:3],
        )


class VoiceFinding(BaseModel):
    character: str
    severity: Literal["low", "medium", "high"]
    quote: str
    explanation: str
    suggestion: str


class VoiceFindings(BaseModel):
    """Claude's answer to a dialogue check."""

    findings: list[VoiceFinding] = Field(default_factory=list)
