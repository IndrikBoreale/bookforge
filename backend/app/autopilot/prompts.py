"""Prompt texts of the autopilot, per book language (app/prompts/<lang>/autopilot.yaml)."""

from app.prompts import load_prompts

REVIEW = load_prompts("autopilot", "review")
VERIFY = load_prompts("autopilot", "verify")
REWRITE = load_prompts("autopilot", "rewrite")
