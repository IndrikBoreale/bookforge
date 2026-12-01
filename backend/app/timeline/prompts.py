"""Prompt texts for timeline and character state, per book language
(app/prompts/<lang>/timeline.yaml)."""

from app.prompts import load_prompts

FIELD_LABELS = load_prompts("timeline", "field_labels")
T = load_prompts("timeline", "prompts")
