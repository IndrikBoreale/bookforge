from pydantic import BaseModel, Field

from app.bible.models import Entity


class SearchQuery(BaseModel):
    # Plain text, never a regular expression: user input is always escaped
    query: str = Field(min_length=1, max_length=200)
    case_sensitive: bool = False
    whole_word: bool = True


class SearchHit(BaseModel):
    chapter: int
    title: str
    chapter_status: str
    start: int
    before: str
    match: str
    after: str


class SearchResult(BaseModel):
    hits: list[SearchHit]
    total: int
    chapters: int
    # More hits exist than are listed
    truncated: bool


class ReplaceRequest(SearchQuery):
    replacement: str = Field(max_length=200)
    # Chapters to change; None = every chapter with a hit
    chapters: list[int] | None = None


class ReplaceResult(BaseModel):
    replaced: int
    chapters: list[int]
    # Approved chapters that lost their approval and need a new check and approval
    unlocked: list[int]


class RenameRequest(BaseModel):
    new_name: str = Field(min_length=1, max_length=120)
    # Keep the old name as an alias of the entry
    keep_alias: bool = False


class RenameResult(ReplaceResult):
    entity: Entity
    # Replacements outside the chapter texts (summaries, plans, outline, timeline, Bible)
    book_fields: int
