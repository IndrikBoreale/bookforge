# Book info suggestions

Fills in as much as possible after an import or script upload, so the author only checks and accepts. Related: [series](series.md) (book import), [export](export.md) (where the book info is used), [marketing](marketing.md).

## What is suggested
- Book info (`project.book`): author, subtitle, copyright year, imprint, acknowledgements, about the author. Also the project description.
- Sources, in this order:
  1. Matter sections found by heading in the imported book or script (`Impressum`/`Copyright`/`Imprint`, `Danksagung`/`Acknowledgements`, `Über den Autor`/`Über die Autorin`/`About the Author`). They are taken verbatim.
  2. The author from the EPUB or PDF metadata (book import).
  3. One Claude call (`prefill.yaml`, effort low) for what is still missing. It reads the title page, the start and end of the story and, for an import, the chapter summaries. All fields except the description must be copied from the text, or left out.
- Values that are empty or equal to the project's current value are dropped, for example the author a series volume took over from the previous volume.
- Translation projects get no suggestions.

## When
- Book import: at the end of the background processing, after the chapter summaries. Empty marketing texts (blurb, tagline, keywords, categories, excerpt; not the author bio) are drafted in the same step.
- Script upload: a background task after every upload reads all script files. Marketing texts need chapters and are not drafted here.
- A failed Claude call is only logged; matter found by heading is still suggested.

## Approval
- Suggestions are stored in `data/projects/<slug>/prefill.json`; the project is not changed until the author accepts.
- The page "Book info" shows a card with every suggestion and the current value: accept one, accept all, or dismiss.
- API: `GET /api/projects/{slug}/prefill`, `POST /api/projects/{slug}/prefill/accept` (`{"fields": [...]}`), `DELETE /api/projects/{slug}/prefill`.

## Import split
- A matter heading ends the chapter before it; its text is no longer imported as a chapter or as part of the last chapter, so it is not exported twice.
- Without chapter headings matter headings are ignored, because they cannot be told from the story.
