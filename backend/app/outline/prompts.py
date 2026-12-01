"""Prompt texts for outline, plot threads and setups per book language
(app/prompts/<lang>/outline.yaml)."""

from app.prompts import load_prompts

T = load_prompts("outline")
