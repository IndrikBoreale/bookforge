"""Central configuration. Values come from environment variables or the .env file."""

import platform
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    anthropic_api_key: SecretStr | None = None
    # Model IDs are configurable on purpose so new models can be used without code changes.
    bookforge_model_writer: str = "claude-opus-5-5"
    bookforge_model_analysis: str = "claude-opus-5-5"
    # Cheaper model for evaluation steps (M19 autopilot review)
    bookforge_model_review: str = "claude-sonnet-5-5"
    # M32: editorial review and timeline check, compared with the analysis model before the switch
    bookforge_model_check: str = "claude-sonnet-5-6"
    # Fast model for small picks (M20: locating the passage of a finding)
    bookforge_model_fast: str = "claude-haiku-5-5"
    # M32: clarifying questions and scene plan read the draft's cached book block. Their JSON is
    # then described in the prompt instead of enforced by the API (generation/plan_call.py). On
    # since stage 1 of the comparison passed (docs/features/costs.md); off: the request from before.
    bookforge_plan_shares_cache: bool = True

    bookforge_data: Path = Field(default=REPO_ROOT / "data")
    languagetool_url: str = "http://localhost:8010"
    # One style model server per style family (StyleFamily in projects/models.py).
    # STYLE_MODEL_URL, if set, overrides all of them.
    style_model_url: str | None = None
    style_model_url_fantasy: str = "http://localhost:8020"
    style_model_url_scifi: str = "http://localhost:8021"
    style_model_url_suspense: str = "http://localhost:8022"
    style_model_url_romance: str = "http://localhost:8023"
    style_model_url_literary: str = "http://localhost:8024"
    style_model_url_light: str = "http://localhost:8025"
    default_book_language: str = "de"

    # Style-model retraining in WSL2 (M22): distribution (empty = default) and free VRAM
    # required before a run starts.
    finetune_wsl_distro: str = ""
    finetune_min_free_vram_gb: float = 10.0

    # Context sync via a private Git repo (empty = off), see docs/sync.md.
    bookforge_sync_repo: str = ""
    bookforge_sync_branch: str = "main"
    bookforge_device_name: str = Field(default_factory=platform.node)

    # Offline fake of Claude for tests and demos (app/llm/fake.py): no API calls, placeholder
    # text only. Counts as a configured API key so every Claude flow is reachable.
    bookforge_fake_llm: bool = False

    @property
    def sync_configured(self) -> bool:
        return bool(self.bookforge_sync_repo.strip())

    def style_model_url_for(self, family: str) -> str:
        """Server URL of a style model family (one of STYLE_FAMILIES)."""
        if self.style_model_url:
            return self.style_model_url
        return getattr(self, f"style_model_url_{family}")

    @property
    def api_key_configured(self) -> bool:
        if self.bookforge_fake_llm:
            return True
        return self.anthropic_api_key is not None and bool(
            self.anthropic_api_key.get_secret_value().strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
