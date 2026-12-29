<!--
readme:
- section: publish
  order: 10
  name: Export
  text: DOCX ready for Kindle Create (chapter headings, page breaks, front matter, correct quotation
    marks), plus EPUB and Markdown. A preflight warns about empty chapters, missing titles and open
    errors.
  links: '[Spec](docs/features/export.md)'
- section: publish
  order: 12
  name: Book cover
  text: Upload your cover as JPEG or PNG. It is shown wherever the book appears, is part of the
    project backup and becomes the first page of the EPUB; a book without one gets a placeholder
    with its title in a colour of its own.
  links: '[Spec](docs/features/export.md#cover-m33)'
- section: publish
  order: 15
  name: Paperback PDF for KDP Print
  text: Typesets the book locally as a print-ready PDF for the paperback in a KDP trim size, with
    mirrored margins that follow KDP's page-count rules, page numbers, running heads and
    hyphenation, and shows the page count and spine width for the cover.
  links: '[Spec](docs/features/export.md#paperback-pdf-for-kdp-print-feature-1)'
- section: publish
  order: 17
  name: Audiobook preparation
  text: Records how the names in your book are spoken, on request suggested by Claude, and exports the
    approved chapters as a recording script, as SSML for speech synthesis or as text for a narrator.
  links: '[Spec](docs/features/audiobook.md)'
- section: publish
  order: 20
  name: Appendices
  text: Adds a list of characters, a list of places, a glossary and, in a series, "Previously" to
    the exported book, built from the Story Bible. Claude can rewrite the entries spoiler-free on
    request.
  links: '[Spec](docs/features/appendix.md)'
- section: publish
  order: 25
  name: Content notes and age recommendation
  text: On request, Claude rates every chapter for violence, sexual content, language and six more
    categories; BookForge suggests a minimum reader age, warns when a children's or YA book is
    above its target group and can add a content notes page to the export.
  links: '[Spec](docs/features/content-notes.md)'
- section: publish
  order: 30
  name: KDP listing texts
  text: Drafts the book description, tagline, keywords, categories, author bio and a reading excerpt
    following Amazon's rules; every field is editable.
  links: '[Spec](docs/features/marketing.md)'
- section: publish
  order: 40
  name: Cover briefing and A+ content
  text: On request, Claude drafts a briefing for your cover designer or an image AI (mood, motifs,
    colours, lettering, genre conventions, an image prompt) and image-and-text modules for Amazon
    A+ content; both are editable.
  links: '[Spec](docs/features/marketing.md#cover-briefing-and-a-content-extends-m15)'
-->

# Publishing

When the chapters are approved, BookForge exports the book as a Word file ready for Kindle Create, as EPUB or as Markdown, and drafts the texts you need for the Amazon KDP listing.

## What it does

- **Book details**: author name, copyright year, subtitle, imprint (copyright page), acknowledgements and about the author, used for the front and back matter.
- **Cover**: your cover picture, shown on the dashboard, in the overview of the book, in the sidebar and on the series page, always whole and never cropped. It is part of the project backup and becomes the cover image and first page of the EPUB. Without one, BookForge shows a placeholder with the title in a colour that belongs to this book.
- **Export**: all approved chapters with title page, copyright page, acknowledgements and about the author. The Word file uses chapter titles as Heading 1, a page break before every chapter, clean styles, no headers or footers, and the right quotation marks for the book language.
- **Paperback PDF for KDP Print** (*Taschenbuch-PDF für KDP Print*): typesets the approved chapters locally (no Claude call) as a print-ready PDF in a KDP trim size, with mirrored margins that grow with the page count as KDP requires, page numbers, running heads, chapters on right-hand pages and hyphenation. It shows the page count, the spine width for the cover and warnings (fewer than 24 pages, too many pages, no spine text under 80 pages).
- **Audiobook** (*Hörbuch*): a pronunciation list for the names in your book and a recording script of the approved chapters, one file per chapter: SSML with pauses, emphasis and pronunciations for speech synthesis, or plain text for a narrator. It also estimates the length of the audiobook. BookForge does not record audio.
- **Appendices**: optional **Characters** (*Personenverzeichnis*), **Places** (*Orte*) and **Glossary** (*Glossar*) after the last chapter, and in volume 2 or later of a series **Previously** (*Was bisher geschah*) before the first chapter. Entries are the confirmed Story Bible entries named in an approved chapter, with their Bible description or your own line; on request Claude rewrites them spoiler-free.
- **Content notes and age recommendation** (*Inhaltshinweise und Altersempfehlung*): on request, Claude rates each chapter in nine categories (violence, sexual content, language, alcohol and drugs, suicide and self-harm, abuse, death and grief, horror, discrimination) from none to strong. BookForge shows a table per chapter, a recommended minimum age and, for children's and YA books, a warning when the book is above the target group, and can add a **Content notes** (*Inhaltshinweise*) page before chapter 1.
- **Cover briefing and A+ content** (*Cover-Briefing*, *A+-Inhalte*): in **KDP texts**, Claude drafts on request a cover briefing (mood, motifs, colours, lettering, layout, genre conventions, things to avoid and an English image prompt without lettering) and up to five image-and-text modules for Amazon A+ content, with length and contact-data checks.
- **Preflight**: before exporting, lists what is still missing for the export, marked **To do** (*Noch offen*) (no approved chapter, empty chapter, no title, no author) and notes (missing imprint or cover, chapters without title, unapproved chapters left out, open Bible proposals, open plot threads and setups, findings of the last full review, length requirements not met).
- **Finished flag**: marks the book as done. The overview of a finished book shows **Finished** (*Fertig*) with a link to the export instead of a next step, and the book counts fully in its series. Chapters, Bible and summaries stay as they are.
- **KDP listing texts**: book description (blurb) as KDP-ready HTML, tagline, keywords for KDP's keyword boxes, category suggestions, author bio and a reading excerpt, generated from the Story Bible, chapter summaries, style guide and genre. Each field shows KDP's limits and flags rule violations. **Age and content for KDP** (*Alter und Inhalt für KDP*) shows the recommended age and the categories rated moderate or strong, with a hint when KDP's question about sexually explicit content may need a yes.

## Where to find it

- Project page → tab **Book info** (*Buchangaben*) in the area **Publish** (*Veröffentlichen*): **Book details** (*Buchangaben*) on top, **Cover** (*Cover*) below them, **Content notes and age recommendation** (*Inhaltshinweise und Altersempfehlung*) and **Appendices** (*Anhänge*). `Ctrl+K` → **Change cover** (*Cover ändern*) jumps to the cover. The **Overview** (*Übersicht*) of the book has **Change cover** as well.
- Project page → tab **Export** (*Export*) in the area **Publish** (*Veröffentlichen*): **Book is finished** (*Buch ist fertig*), **Export for Kindle Create** (*Export für Kindle Create*), **Paperback PDF for KDP Print** (*Taschenbuch-PDF für KDP Print*), **Audiobook** (*Hörbuch*) and, for a German book, **English edition** (*Englische Ausgabe*). `Ctrl+K` → **Export book** (*Buch exportieren*) jumps to the export card.
- Project page → tab **KDP texts** (*KDP-Texte*) in the area **Publish** (*Veröffentlichen*).

## How to use it

1. Open **Book info** and fill in **Book details**: **Author name** (*Autorenname*), **Copyright year**, **Subtitle**, **Imprint / copyright page** (*Impressum*; required for KDP in Germany), **Acknowledgements** (*Danksagung*) and **About the author** (*Über den Autor*). Save.
2. Under **Cover**, choose your picture with **Upload cover** (*Cover hochladen*): JPEG or PNG, up to 20 MB. **Upload another cover** (*Anderes Cover hochladen*) replaces it, **View full size** (*In voller Größe ansehen*) opens it, and **Remove cover** (*Cover entfernen*) asks before it removes it.
3. Run the whole-book review and fix what matters; see [Checks and review](checks-and-review.md).
4. Optionally open **Content notes and age recommendation** and click **Rate N chapters** (*N Kapitel bewerten*); the ratings arrive as a batch, usually within minutes. The recommended age also appears in **KDP texts**, for KDP's age range and adult content settings. Tick **Add a "Content notes" page before chapter 1** (*Seite „Inhaltshinweise“ vor Kapitel 1 in den Export aufnehmen*) if you want readers warned; edit its text if needed.
5. Optionally open **Appendices** (*Anhänge*) and tick the appendices you want. Untick entries that should not appear, write your own line where the Bible description gives too much away, or click **Write spoiler-free with Claude** (*Spoilerfrei mit Claude formulieren*) and edit the result. **Use Bible text** (*Bible-Text verwenden*) goes back to the description.
6. Under **Export for Kindle Create**, read the preflight. Do what is marked **To do** (*Noch offen*), the export waits for it; a **Note** (*Hinweis*) you may accept.
7. Click **Word file for Kindle Create** (*Word-Datei für Kindle Create*), **EPUB** or **Markdown**.
8. For a paperback, choose **Trim size** (*Format*), **Font size** (*Schriftgröße*) and **Paper** (*Papier*) under **Paperback PDF for KDP Print** and click **Create paperback PDF** (*Taschenbuch-PDF erstellen*). Upload the PDF in KDP as the paperback manuscript and enter the page count and paper in KDP's cover calculator.
9. Tick **Book is finished** (*Buch ist fertig*) in the **Export** tab once the book is published or complete.
10. In Kindle Create choose "New project from file", open the Word file and confirm the suggested chapters. Then mark the title page and copyright page as such.
11. Open **KDP texts** and click **Generate all texts** (*Alle Texte erstellen*), or **Generate** (*Erstellen*) per field.
12. Edit each field freely. To improve one, write feedback (e.g. "more mysterious, less plot") and click **Regenerate** (*Neu erstellen*). Fix every warning shown below a field.
13. Use **Copy** (*Kopieren*) to paste each text into KDP. Paste the blurb into the "Source" view of the KDP description editor. Optionally include the blurb in the book export (**front matter** or **back matter**), and use the author bio as **About the author**.
14. Below the listing texts, open **Cover briefing** and **A+ content** (both start closed) and click **Generate** (*Erstellen*). Edit and **Save** (*Speichern*) them, then **Copy** the briefing for your designer or paste the image prompt into an image AI, and set up the A+ modules in KDP under Marketing.
15. For an audiobook, open **Audiobook** in **Export**. Click **Suggest pronunciations** (*Aussprache vorschlagen*, at most one Claude call) or **Add word** (*Wort hinzufügen*), one word per entry. Fill in **Sounds like** (*Klingt wie*), the **IPA** (*Lautschrift*) or both, and **Save**. Then choose **Export for speech synthesis (SSML)** (*Für Sprachsynthese exportieren*) or **Export for a narrator (text)** (*Für Sprecher exportieren*).

## Example

Your crime novel is finished. The preflight warns "The imprint is missing" and "2 setups have not been paid off yet". You add your publisher address as imprint, decide the two setups are deliberate sequel hooks, and export the Word file. In **KDP texts**, the generated keywords include "Krimi Hamburg" which is already in your subtitle; the warning "already in the title" tells you to replace it with "Hafen Krimi Serie".

## Tips and limits

- BookForge looks at the content of a cover file, not at its name, and refuses anything but JPEG and PNG, damaged pictures and more than 10,000 pixels on a side. A picture less than 1,000 pixels high is accepted with a note that it is small for a shop; KDP recommends 2,560 × 1,600 pixels (height × width).
- The cover is not in the Word file, the Markdown file or the paperback PDF: KDP takes it separately. KDP's help pages disagree on whether a PNG is accepted for the eBook cover, so upload a JPEG there.
- If a photo carries extra data, such as the place where it was taken, or is stored lying on its side, the EPUB gets a clean, upright copy. The picture in BookForge stays as you uploaded it.
- Replacing or removing a cover deletes the old picture in BookForge; only an earlier project backup still has it.
- A plot variant starts with a copy of the cover; adopting the variant keeps the original's. A translation has its own cover, because the title on it differs.
- A pronunciation applies to the word wherever it stands, also in the German genitive ("Skarviks"). Listen to a short sample first: not every speech service supports IPA for every voice; without IPA, SSML uses **Sounds like** instead.
- Many speech services limit the length of one request, so a long chapter may have to be split there. Check the rules of your audiobook distributor for announcements and for synthetic voices.
- Only approved chapters are exported; others are left out with a note.
- You can leave the page while an export runs: the file is still offered as a download, and when you come back you see that it runs or why it failed. Reloading the page or closing the tab ends that. Two exports within the same minute get different file names (the second one ends in `-2`).
- Content notes run only when you click the button; a chapter changed afterwards shows **outdated** (*veraltet*) and is rated again on the next run. The notes per chapter are for you and never go into the book: the content notes page lists only categories. BookForge leaves out notes that name a character, place or group from your Story Bible. The age is a recommendation based on German youth protection steps, not an official rating; KDP decides itself.
- Appendices are off until you tick them. A Bible description is written for Claude and may give away twists; check each line before you publish. Names that occur only in unapproved chapters are not listed.
- EPUB needs Pandoc, and the paperback PDF needs Typst; both are installed with the backend.
- The paperback PDF uses the font Libertinus Serif and KDP's minimum gutter plus a safety margin; open it before uploading, and check KDP's previewer, which is the final word on margins and page count. The KDP rules behind the layout, with sources: [KDP paperback rules](../kdp-print.md). The cover (with spine) is not created by BookForge.
- Rate the chapters before you generate the blurb and the tagline: Claude then matches their tone to the content. BookForge does not enter the age or the adult content setting in KDP for you.
- If you leave the tab **KDP texts** (*KDP-Texte*) with unsaved changes to the texts, the cover briefing or the A+ content, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*). Your feedback for a new version is not saved and does not count.
- **Book info** (*Buchangaben*) asks the same way about unsaved book details, **Export** about unsaved pronunciations and the narrator. A pronunciation needs its word before it can be saved; a row left empty is dropped. The texts of the appendices and of the content notes page are saved when you leave the field; BookForge asks only if that fails, and keeps what you typed.
- KDP texts need chapter summaries, which are written on approval; approve chapters first.
- The image prompt describes only the picture; image AIs render lettering badly, so add title and author in a layout program. Check KDP's cover guidelines and the A+ module limits in KDP; BookForge's A+ limits are its own guideline.
- KDP's rules change; the limits follow the KDP help pages summarised in [KDP listing rules](../kdp-marketing.md). Check them in KDP before publishing.
- An English edition is exported from its own translation project; see [Translation](translation.md).

Technical spec: [Whole-book check and export](../features/export.md)
Technical spec: [KDP listing texts](../features/marketing.md)
Technical spec: [Appendices](../features/appendix.md)
Technical spec: [Audiobook preparation](../features/audiobook.md)
Technical spec: [Content notes and age recommendation](../features/content-notes.md)
