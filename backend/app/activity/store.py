"""Append-only event log in project.db (table activity_events)."""

import json
from datetime import UTC, datetime

from app.activity.models import ActivityEvent, ActivityKind
from app.db import row_to_dict
from app.projects.db import connect


def append(slug: str, kind: ActivityKind, chapter: int | None = None, **params: int | str) -> None:
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO activity_events (kind, chapter, params, created_at) VALUES (?, ?, ?, ?)",
            (kind, chapter, json.dumps(params, ensure_ascii=False), datetime.now(UTC).isoformat()),
        )


def latest(slug: str, title: str, limit: int) -> list[ActivityEvent]:
    """The newest events of one project, newest first."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT * FROM activity_events ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
    events = []
    for row in rows:
        data = row_to_dict(row, json_fields=("params",))
        data["params"] = data["params"] or {}
        events.append(ActivityEvent(project=slug, project_title=title, **data))
    return events
