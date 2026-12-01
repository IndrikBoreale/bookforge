"""Prompt texts for series support, per book language (app/prompts/<lang>/series.yaml)."""

from app.prompts import load_prompts

S = load_prompts("series")
