<!--
readme:
- section: check
  order: 130
  name: Editor round trip
  text: Send the Word export to your editor, upload the file they return with tracked changes and
    comments, and accept each change per chapter; comments become findings in the chapter text.
    Runs locally, without Claude.
  links: '[Spec](docs/features/editor-import.md)'
-->

# Editor round trip

Work with a human editor in Word: they edit the exported book with "Track changes" and comments, and BookForge puts their work back into your chapters, change by change.

## What it does

- Reads the Word file your editor returns, locally and without Claude, and finds every tracked insertion and deletion and every comment.
- Places the changes on the chapters paragraph by paragraph. Paragraphs the editor did not touch stay exactly as they were, including your bold and italic text.
- Lists the changes per chapter, each with a tick: you accept the ones you want, the rest is rejected. Accepted changes become a new version of the chapter, so you can compare or go back.
- Turns every comment into a finding of its chapter, marked in the chapter text like the other findings.
- Learns from accepted changes like from your own edits.

## Where to find it

- Project page → tab **Whole book** (*Ganzes Buch*) in the area **Check** (*Prüfen*) → card **Editor round trip (Word with tracked changes)** (*Lektorat (Word mit Änderungsverfolgung)*), at the bottom.
- The comments appear in the chapter view under the chapter's findings, with the badge **editor** (*Lektorat*).

## How to use it

1. In **Export** (*Export*) in the area **Publish** (*Veröffentlichen*), create the **Word file for Kindle Create** (*Word-Datei für Kindle Create*) and send it to your editor. Ask them to switch on **Track changes** in Word (Review → Track Changes) and to keep the chapter headings.
2. Don't change chapters while the editor works on them; a changed chapter can no longer be matched.
3. When the file comes back, open **Editor round trip**, choose the file under **Returned Word file (.docx)** (*Zurückgeschickte Word-Datei (.docx)*).
4. Click **Review N changes** (*N Änderungen prüfen*) at a chapter. Each change shows the old text crossed out and the new text; untick the ones you don't want.
5. Click **Accept N changes** (*N Änderungen annehmen*), or **Reject all** (*Alle ablehnen*). Approved chapters have to be checked and approved again afterwards.
6. Open the chapter to work through the editor's comments in its findings; fix them by hand or with **Propose fix**, or dismiss them.

## Example

Your editor changes "Leuchtturm" to "Turm" in chapter 1, adds the sentence "Das Licht flackerte." at its end, deletes a paragraph in chapter 2 and comments "Welcher Nebel? Bitte genauer." on its first paragraph. After the upload, chapter 1 shows two changes and chapter 2 one change plus one comment. You accept only the new sentence in chapter 1 and reject the deletion in chapter 2; the comment waits in chapter 2's findings.

## Tips and limits

- Only Word files from BookForge's own export work: the chapters are found by their "Kapitel N" headings and matched paragraph by paragraph.
- A chapter you changed after the export shows **changed since export** (*seit dem Export geändert*); export again or take its changes over by hand. Its comments are still imported.
- Formatting-only changes (fonts, spacing) and changes in the front and back matter are ignored.
- Several changes in one paragraph become one change of that paragraph.
- A new upload replaces the previous import; changes you already accepted stay in the chapters.

Technical spec: [Editor round trip](../features/editor-import.md)
