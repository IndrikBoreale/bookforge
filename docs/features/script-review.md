# Script review

Spec for the script analysis that extends M1. Status and decisions: [ROADMAP](../ROADMAP.md).

## Script review (extends M1, done)
- After uploading, Claude analyses the whole script automatically and the Script tab shows what was extracted: summary, named characters/places/terms (with a marker if already in the Story Bible and a button to adopt them), plot points, timeline, world rules and open gaps.
- Contradictions within the script or against the Story Bible are listed with the passages involved and two to three suggested resolutions. The author picks one, writes their own, or marks it as intentional.
- Scene plans, drafts and the outline proposal (M11) are blocked (`script.not_analyzed`, `script.changed`, `script.unresolved_contradictions`) until the current script has been analysed and no contradiction is open. Projects without a script are not affected.
- Resolutions are stored as decisions in `data/projects/<slug>/script_review.json`, survive a re-analysis and go into the system prompt, where they take precedence over the script.

## Story Bible from the script (extends script review, in review)
- The analysis also extracts concrete traits per entity (age, appearance, role, origin, location …) as key/value attributes; adopting entities from the Script tab carries them over.
- "Create from script" in the Story Bible tab (`POST /api/projects/{slug}/bible/from-script`) adds every extracted character, place, organization, item and term that is not in the Bible yet as a proposal with description, aliases and traits. It analyses the script first if there is no current analysis. Existing entries (matched by name or alias) are never changed, rejected proposals do not come back. Proposals are edited and confirmed there, also all at once.
