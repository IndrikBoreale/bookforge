# Script review

Spec for the script analysis that extends M1. Status and decisions: [ROADMAP](../ROADMAP.md).

## Script review (extends M1, done)
- After uploading, Claude analyses the whole script automatically and the Script tab shows what was extracted: summary, named characters/places/terms (with a marker if already in the Story Bible and a button to adopt them), plot points, timeline, world rules and open gaps.
- Contradictions within the script or against the Story Bible are listed with the passages involved and two to three suggested resolutions. The author picks one, writes their own, or marks it as intentional.
- Scene plans, drafts and the outline proposal (M11) are blocked (`script.not_analyzed`, `script.changed`, `script.unresolved_contradictions`) until the current script has been analysed and no contradiction is open. Projects without a script are not affected.
- Resolutions are stored as decisions in `data/projects/<slug>/script_review.json`, survive a re-analysis and go into the system prompt, where they take precedence over the script.
