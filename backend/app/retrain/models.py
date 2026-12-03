from pydantic import BaseModel


class StyleModelVersion(BaseModel):
    id: str
    manual: bool
    active: bool
    trained_at: str | None = None
    train_examples: int | None = None
    base_model: str | None = None


class StyleModelVersions(BaseModel):
    active: str | None
    previous: str | None
    versions: list[StyleModelVersion]
    # Only set after activate/rollback: whether the running style server loaded the version.
    reloaded: bool | None = None
