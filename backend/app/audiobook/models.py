from typing import Literal

from pydantic import BaseModel, Field, field_validator

ScriptFormat = Literal["ssml", "text"]


class Pronunciation(BaseModel):
    """How one word of the book is spoken."""

    term: str = Field(min_length=1, max_length=80)
    # Spelled the way it sounds, stressed syllable in capitals, e.g. "SKAR-wik"
    spoken: str = Field(default="", max_length=120)
    # International Phonetic Alphabet, without slashes, e.g. "ˈskaʁvɪk"
    ipa: str = Field(default="", max_length=120)

    @field_validator("term", "spoken")
    @classmethod
    def _one_line(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("ipa")
    @classmethod
    def _bare_ipa(cls, v: str) -> str:
        return " ".join(v.split()).strip("/[] ")


class StoredAudiobook(BaseModel):
    lexicon: list[Pronunciation] = Field(default_factory=list, max_length=1000)
    # Named in the opening and closing announcement, if filled in
    narrator: str = Field(default="", max_length=200)


class Audiobook(StoredAudiobook):
    # Approved chapters: they are what the export contains
    chapters: int
    words: int
    # Estimated length of the recording
    minutes: int


class LexiconAnswer(BaseModel):
    """Claude's answer."""

    entries: list["LexiconEntry"]


class LexiconEntry(BaseModel):
    term: str
    spoken: str
    ipa: str
