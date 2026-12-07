# Editorial craft review

Spec for M17. Status and decisions: [roadmap](../roadmap/index.md).

## M17 Editorial craft review
- Optional "Editorial" panel in the chapter view, triggered by the author before approval. Nothing runs automatically.
- Computed metrics (`backend/app/craft/metrics.py`, no model calls): dialogue share, sentence and paragraph length, scene breakdown (split at `* * *`), pacing over about ten equal slices of the chapter, estimated point of view per scene (first/third person, viewpoint character from the Story Bible), adverb and filter-word density, repetitions within 40 words and repeated sentence openings.
- Compared with the project's style profile (M2) and the average of the other chapters of the book. Deviations over 25 % are highlighted.
- Every conspicuous passage carries a text offset and is selected in the editor on click, like the M4 check markers.
- Claude's editorial comment (structured JSON): summary, per scene tension 1-10, pacing, goal, conflict and outcome, plus up to 12 findings (tension, show vs. tell, POV slips, pacing, scene goal, dialogue, genre criteria from M9). Each finding quotes a passage, which is anchored in the text tolerant of whitespace and quotation marks.
- The last review per chapter is stored in `craft/chapter-<n>.json` in the project folder and marked as outdated when the text changes.
- Findings can be copied individually or all at once into the "rewrite with feedback" field.
- API: `GET /api/projects/{slug}/chapters/{n}/craft` (metrics plus last review), `POST .../craft/review` (Claude).
