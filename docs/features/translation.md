# Translation

Spec for M6. Status and decisions: [roadmap](../roadmap/index.md).

## M6 Translation
- A translation project is derived from a finished German project.
- Glossary from the Story Bible: per entry, decide whether the name stays or is translated.
- Chapter-by-chapter translation, still approved per chapter, followed by English checks.
- Rules (`create_translation`, #482): a custom genre rule that is exactly the text of a recipe gets the text from the recipe file of the target language (`translate_rules` in `genres/service.py`; both files have the same recipe IDs and as many rules). The author's own genre rules and the naming rules are copied as they are and never sent to Claude for translating. The translation tab names them (`UntranslatedRules.tsx`) as long as they read as in the original: `untranslated_rules` and `untranslated_naming_rules` of the overview compare both projects, nothing is stored. So the note also appears in translations made before, whose rules are not changed.
