"""Prompt texts per book language (app/prompts/<lang>/generation.yaml). German is the default."""

from app.prompts import load_prompts

ENTITY_LABELS = load_prompts("generation", "entity_labels")
T = load_prompts("generation", "prompts")
