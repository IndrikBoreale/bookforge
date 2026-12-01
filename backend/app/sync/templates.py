"""Style templates: reuse a project's style profile across devices.

Sources are not stored via local library IDs but via sync ID (own texts)
or fingerprint (also reference books, whose text never leaves the device)."""

import json
import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.db import connect, row_to_dict
from app.errors import not_found
from app.library import store as library
from app.projects import store as projects
from app.projects.models import Project, ProjectUpdate, StyleProfile, StyleSource, StyleTargets


class TemplateSource(BaseModel):
    sync_id: str | None = None
    fingerprint: str | None = None
    title: str
    kind: Literal["own", "reference"]
    weight: float | None = None


class TemplateProfile(BaseModel):
    sources: list[TemplateSource] = Field(default_factory=list)
    preferred_words: list[str] = Field(default_factory=list)
    forbidden_words: list[str] = Field(default_factory=list)
    guideline: str = ""
    guideline_generated_at: datetime | None = None


class StyleTemplate(BaseModel):
    id: str
    name: str
    language: Literal["de", "en"]
    profile: TemplateProfile
    style: StyleTargets
    naming_rules: list[str]
    created_at: datetime
    updated_at: datetime
    missing: list[str] = Field(
        default_factory=list, description="Quellen, die auf diesem Gerät fehlen."
    )


class TemplateSave(BaseModel):
    name: str = Field(min_length=1, max_length=120)


def _resolve(sources: list[TemplateSource]) -> tuple[list[StyleSource], list[str]]:
    with connect() as conn:
        rows = conn.execute("SELECT id, sync_id, fingerprint FROM library_items").fetchall()
    by_sync = {r["sync_id"]: r["id"] for r in rows if r["sync_id"]}
    by_print = {r["fingerprint"]: r["id"] for r in rows if r["fingerprint"]}
    if any(s.fingerprint and s.fingerprint not in by_print for s in sources):
        # Fingerprints are only computed when needed.
        for r in rows:
            if not r["fingerprint"]:
                value = library.fingerprint(r["id"])
                if value:
                    by_print[value] = r["id"]
    resolved, missing = [], []
    for source in sources:
        item_id = by_sync.get(source.sync_id) or by_print.get(source.fingerprint)
        if item_id is None:
            missing.append(source.title)
        else:
            resolved.append(StyleSource(item_id=item_id, weight=source.weight))
    return resolved, missing


def _row(row, with_missing: bool = True) -> StyleTemplate:
    row = row_to_dict(row, json_fields=("profile", "style", "naming_rules"))
    profile = TemplateProfile.model_validate(row["profile"])
    return StyleTemplate(
        id=row["sync_id"],
        name=row["name"],
        language=row["language"],
        profile=profile,
        style=StyleTargets.model_validate(row["style"]),
        naming_rules=row["naming_rules"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        missing=_resolve(profile.sources)[1] if with_missing else [],
    )


def list_templates() -> list[StyleTemplate]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM style_templates ORDER BY name COLLATE NOCASE").fetchall()
    return [_row(r) for r in rows]


def get_template(template_id: str) -> StyleTemplate:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM style_templates WHERE sync_id = ?", (template_id,)
        ).fetchone()
    if row is None:
        raise not_found("template.not_found", id=template_id)
    return _row(row)


def save_from_project(slug: str, data: TemplateSave) -> StyleTemplate:
    """Save a template from the project; same name and language overwrites."""
    project = projects.get_project(slug)
    items = {item.id: item for item in library.list_items()}
    sources = []
    for source in project.style_profile.sources:
        item = items.get(source.item_id)
        if item is None:
            continue
        with connect() as conn:
            sync_id = conn.execute(
                "SELECT sync_id FROM library_items WHERE id = ?", (item.id,)
            ).fetchone()["sync_id"]
        sources.append(
            TemplateSource(
                sync_id=sync_id if item.kind == "own" else None,
                fingerprint=library.fingerprint(item.id),
                title=item.title,
                kind=item.kind,
                weight=source.weight,
            )
        )
    profile = TemplateProfile(
        sources=sources,
        **project.style_profile.model_dump(exclude={"sources"}),
    )
    now = datetime.now(UTC).isoformat()
    name = data.name.strip()
    with connect() as conn:
        existing = conn.execute(
            "SELECT sync_id, created_at FROM style_templates WHERE name = ? AND language = ?",
            (name, project.language),
        ).fetchone()
        sync_id = existing["sync_id"] if existing else uuid.uuid4().hex
        conn.execute(
            "INSERT OR REPLACE INTO style_templates (sync_id, name, language, profile, style,"
            " naming_rules, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sync_id,
                name,
                project.language,
                profile.model_dump_json(),
                project.style.model_dump_json(),
                json.dumps(project.naming_rules, ensure_ascii=False),
                existing["created_at"] if existing else now,
                now,
            ),
        )
    return get_template(sync_id)


def delete_template(template_id: str) -> None:
    get_template(template_id)
    with connect() as conn:
        conn.execute("DELETE FROM style_templates WHERE sync_id = ?", (template_id,))


def apply(template_id: str, project: Project) -> Project:
    template = get_template(template_id)
    sources, _ = _resolve(template.profile.sources)
    profile = StyleProfile(
        sources=sources,
        **template.profile.model_dump(exclude={"sources"}),
    )
    return projects.update_project(
        project.slug,
        ProjectUpdate(
            style_profile=profile, style=template.style, naming_rules=template.naming_rules
        ),
    )
