"""Zentrale Konfiguration. Werte kommen aus Umgebungsvariablen bzw. der Datei .env."""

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
    # Modell-IDs bewusst konfigurierbar, damit neue Modelle ohne Codeänderung nutzbar sind.
    bookforge_model_writer: str = "claude-opus-5-5"
    bookforge_model_analysis: str = "claude-opus-5-5"

    bookforge_data: Path = Field(default=REPO_ROOT / "data")
    languagetool_url: str = "http://localhost:8010"
    # Ein Stilmodell-Server je Genre. STYLE_MODEL_URL bleibt als gemeinsamer Fallback.
    style_model_url: str | None = None
    style_model_url_fantasy: str = "http://localhost:8020"
    style_model_url_scifi: str = "http://localhost:8021"
    default_book_language: str = "de"

    # Kontext-Sync über ein privates Git-Repo (leer = aus), siehe docs/sync.md.
    bookforge_sync_repo: str = ""
    bookforge_sync_branch: str = "main"
    bookforge_device_name: str = Field(default_factory=platform.node)

    @property
    def sync_configured(self) -> bool:
        return bool(self.bookforge_sync_repo.strip())

    def style_model_url_for(self, genre: str) -> str:
        if self.style_model_url:
            return self.style_model_url
        return self.style_model_url_scifi if genre == "scifi" else self.style_model_url_fantasy

    @property
    def api_key_configured(self) -> bool:
        return self.anthropic_api_key is not None and bool(
            self.anthropic_api_key.get_secret_value().strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
