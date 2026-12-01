"""Prompt texts for the editorial review, per book language (app/prompts/<lang>/craft.yaml)."""

from app.prompts import load_prompts

T = load_prompts("craft")
