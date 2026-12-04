from pydantic import BaseModel, Field


class ImportStatus(BaseModel):
    """Progress of the chapter summaries and Bible suggestions of an imported book."""

    total: int = Field(description="Imported chapters.")
    done: int = Field(description="Imported chapters that are processed (approved).")
    running: bool
    error: str | None = Field(default=None, description="Error code of the last run.")
    interrupted: bool = Field(
        default=False, description="The last run stopped with the backend (restart, crash)."
    )


class ImportState(BaseModel):
    """The processing state kept in the project (import_state.json) across restarts."""

    running_since: str | None = None
    error: str | None = None
