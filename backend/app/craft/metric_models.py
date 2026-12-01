"""Result models of the craft metrics (app/craft/metrics.py)."""

from typing import Literal

from pydantic import BaseModel

MarkerKind = Literal["adverb", "filter_word", "repetition", "sentence_start", "pov"]
Person = Literal["first", "third", "unknown"]


class Marker(BaseModel):
    kind: MarkerKind
    offset: int
    length: int
    text: str
    message_key: str
    message_params: dict = {}


class SceneMetrics(BaseModel):
    index: int
    offset: int
    length: int
    word_count: int
    dialogue_ratio: float
    sentence_length_mean: float
    paragraph_count: int
    person: Person
    viewpoint: str | None


class Segment(BaseModel):
    """A slice of about a tenth of the chapter, the basis of the pacing chart."""

    index: int
    offset: int
    word_count: int
    sentence_length_mean: float
    dialogue_ratio: float
    paragraph_length_mean: float


class CraftMetrics(BaseModel):
    word_count: int
    sentence_count: int
    paragraph_count: int
    dialogue_ratio: float
    sentence_length_mean: float
    sentence_length_p90: float
    sentence_length_histogram: dict[str, int]
    paragraph_length_mean: float
    lexical_variety: float
    adverbs_per_1000: float
    filter_words_per_1000: float
    repetitions_per_1000: float
    person: Person
    scenes: list[SceneMetrics]
    segments: list[Segment]
    top_adverbs: list[tuple[str, int]]
    top_filter_words: list[tuple[str, int]]
    top_repetitions: list[tuple[str, int]]
    markers: list[Marker]
