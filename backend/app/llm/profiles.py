"""Call profiles: which Claude model role and effort each kind of call uses.

One table instead of `model=`/`effort=` literals spread over the services, so a cost or
quality change is one edit here and the estimators (which read the same table) follow it.
The model role names a setting `bookforge_model_<role>` in `app/config.py`; it is resolved
at call time, so `.env` and test overrides apply. Role `None` means the user picks the model
(beta reader runs); such a call passes its model and takes only the effort from here.
"""

from dataclasses import dataclass
from typing import Literal, TypedDict

from app.config import get_settings
from app.llm.client import Effort

Role = Literal["writer", "analysis", "review", "fast"]


@dataclass(frozen=True)
class Profile:
    role: Role | None
    effort: Effort


class CallArgs(TypedDict):
    model: str
    effort: Effort


PROFILES: dict[str, Profile] = {
    # Chapter writing (M3, M16, M29)
    "draft": Profile("writer", "high"),
    "passage_variant": Profile("writer", "high"),
    "rewrite_passage": Profile("writer", "medium"),
    "scene_plan": Profile("writer", "medium"),
    "clarify": Profile("analysis", "medium"),
    # After a draft or an approval. Routine extraction and summarising runs on the cheaper
    # review model; learning stays on analysis because its rules go into every later prompt.
    "entity_extraction": Profile("review", "low"),
    "chapter_summary": Profile("review", "low"),
    "outline_tracking": Profile("review", "low"),
    "timeline_propose": Profile("review", "low"),
    "learning": Profile("analysis", "medium"),
    # Checks and reviews
    "timeline_check": Profile("analysis", "medium"),
    "timeline_script": Profile("analysis", "medium"),
    "book_review": Profile("analysis", "high"),
    "craft": Profile("analysis", "medium"),
    "script_review": Profile("analysis", "medium"),
    # Planning and project setup
    "outline_generate": Profile("analysis", "high"),
    "outline_derive": Profile("analysis", "high"),
    "prefill": Profile("analysis", "low"),
    "style_guideline": Profile("analysis", "medium"),
    "marketing": Profile("analysis", "medium"),
    "series_recap": Profile("analysis", "low"),
    # Auto-fix (M20)
    "autofix_propose": Profile("writer", "medium"),
    "autofix_locate": Profile("fast", "low"),
    "autofix_verify": Profile("fast", "low"),
    # Autopilot (M19); review and verify models can be overridden in its settings
    "autopilot_draft": Profile("writer", "high"),
    "autopilot_passage": Profile("writer", "medium"),
    "autopilot_review": Profile("review", "medium"),
    "autopilot_verify": Profile("review", "low"),
    # Beta readers (M21); the run's model is the user's choice
    "beta_personas": Profile("analysis", "low"),
    "beta_recap": Profile(None, "low"),
    "beta_reaction": Profile(None, "medium"),
    "beta_report": Profile(None, "medium"),
    # Translation
    "translation_chapter": Profile("writer", "medium"),
    "translation_book": Profile("writer", "medium"),
    "translation_glossary": Profile("analysis", "low"),
    # Style model (M8)
    "finetune_dataset": Profile("writer", "low"),
}


def role_model(role: Role) -> str:
    return getattr(get_settings(), f"bookforge_model_{role}")


def model(name: str) -> str:
    """The configured model of a profile; raises for profiles whose model the user picks."""
    role = PROFILES[name].role
    if role is None:
        raise ValueError(f"Call profile {name!r} has no default model")
    return role_model(role)


def effort(name: str) -> Effort:
    return PROFILES[name].effort


def kwargs(name: str, chosen: str | None = None) -> CallArgs:
    """`model` and `effort` for `llm.complete/complete_json/stream/batch_request`.
    chosen: a model the user picked, used instead of the profile's default."""
    return {"model": chosen or model(name), "effort": effort(name)}
