# Voice profiles and dialogue check

Spec for how characters speak: a profile per character and a check of a chapter's dialogue. Status and decisions: [roadmap](../roadmap/index.md).

## Voice profile
- A field `voice` of a Story Bible entry (`app/bible/models.py` `Voice`, JSON column in the project's and the series' `entities` table): `style` (word choice, sentence length, tone), `address`, `habits`, `avoid`, `examples`. All optional; an empty profile counts as none. The UI offers it for confirmed characters.
- It moves with the entry: into the series Bible (promotion), back into a volume that leaves the series, and a rename also changes names inside it. Per-volume overrides of the series Bible do not cover it. Edits of the entry form leave it unchanged.
- A filled profile is part of the entry's line in the Bible text of prompts (`generation/context.py` `voice_line`), so drafts, rewrites and reviews know it. Entries without a profile give the same text as before, so their prompt cache holds.

## Suggest a profile
- `POST /api/projects/{slug}/voices/suggest` `{entity_id}` (negative for a series Bible entry): one Claude call (profile and cost action `voice_suggest`). It returns a profile and saves nothing; the author edits it in the form and saves it with the entry.
- Material: from approved chapters, every paragraph with speech that names the character or stands next to one that does, with its neighbours; at most 40 passages, spread evenly. None: `voices.no_dialogue`, without a call.

## Check the dialogue of a chapter
- `POST /api/projects/{slug}/chapters/{n}/voices/check`: one Claude call (`voice_check`) with the chapter text and the profiles of the characters it names. No such character: `voices.no_profiles`, without a call. Not for translation projects.
- Kept are findings whose character has a profile and whose quote is found in the text, at most 12. Each becomes an open issue of the chapter with source and category `voice`; the quote is the exact text. So the marks in the editor, auto-fix, "Fix error" and dismissing work as for other findings.
- A new check removes the chapter's open voice findings that are gone and never brings back a dismissed one. Dismissed voice findings stay out of the whole-book review's ignore list.
- The check changes no text and no approval. Nothing runs automatically: not after a draft or approval, not in the autopilot.

## Code map
- `backend/app/voices/` (`service.py`, `models.py`, `call_profiles.py`), prompts `voices.yaml`, router `api/voices.py`, migrations `*_voice.py`.
- UI: `VoiceProfile` in `BibleTab` and `SeriesBiblePanel`, `VoiceCheck` in `ChapterCheckSection`; client `voicesApi.ts`, texts `voices.json`.
- Tests: `backend/tests/test_voices.py`, offline e2e `frontend/e2e/16-voices.spec.ts`.
