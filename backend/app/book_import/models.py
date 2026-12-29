from pydantic import BaseModel, Field


class ImportStatus(BaseModel):
    """Progress of the chapter summaries and Bible suggestions of an imported book."""

    total: int = Field(description="Imported chapters.")
    done: int = Field(description="Imported chapters that are processed (approved).")
    running: bool
    to_review: int = Field(description="Proposed Bible entries that wait for the author.")
    error: str | None = Field(default=None, description="Error code of the last run.")
    interrupted: bool = Field(
        default=False, description="The last run stopped with the backend (restart, crash)."
    )
