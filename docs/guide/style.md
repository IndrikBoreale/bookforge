<!--
readme:
- section: style
  order: 10
  name: Library and style profile
  text: Upload your own texts and reference books (PDF, EPUB, TXT, MD). BookForge measures their style,
    builds a style guide and picks matching example passages for every chapter. Your own texts count
    three times as much as reference books.
- section: style
  order: 20
  name: Learning from feedback
  text: Your corrections to drafts are condensed into style rules that apply to all projects. You
    confirm or delete each rule.
  links: '[Spec](docs/features/learning.md)'
- section: style
  order: 30
  name: Local style model
  text: An optional model trained on your texts on your own GPU revises and rates passages in your
    style. Related genres share one model (six families such as fantasy, suspense or romance & feel-good),
    so you only train the ones you write. It can retrain automatically when enough new approved text
    exists and only replaces the active version if it performs better; older versions can be restored.
  links: 'Guide: [docs/style-model.md](docs/style-model.md)'
-->

# Your style

BookForge learns how you write and keeps getting closer to it. Your own texts and reference books form a style profile per project; your corrections become style rules; and an optional local style model, trained on your texts on your own graphics card, rates and revises paragraphs in your voice.

## What it does

- **Library**: stores your own texts and reference books by other authors (PDF, EPUB, TXT, MD) on your computer, measures their style and indexes them so matching example passages can be found for every chapter. Own texts count three times as much by default. Approved chapters are added automatically.
- **Style profile** (per project): the library texts this book should follow, their metrics (sentence length, paragraph length, dialogue share, vocabulary), preferred and forbidden words, and a style guide Claude writes from the metrics and short excerpts. Can be saved as a **style template** for new projects.
- **Learning from feedback**: on every approval BookForge compares Claude's last version with your approved text and your feedback, and proposes style rules. Active rules go into every new chapter of all projects in that language (and genre).
- **Local style model** (optional): a small language model fine-tuned on your texts. It rates how much a paragraph sounds like you and suggests a revision in your word choice. Related genres share one model, so you only train the families you write.
- **Retraining**: trains a new model version when enough new text exists, and activates it only if it is measurably better. Older versions can be restored.

## Where to find it

- Sidebar → **Library** (*Bibliothek*): upload, type, language, genre and weight per text.
- Project page → tab **Style** (*Stil*) in the area **Plan** (*Planen*): **Style sources** (*Stilquellen*), metrics, **Word choice** (*Wortwahl*), **Style guide** (*Stilrichtlinie*) and **Style template** (*Stilvorlage*).
- Sidebar → **Learning** (*Lernen*): **Proposals** (*Vorschläge*), **Active rules** (*Aktive Regeln*), **Rejected** (*Verworfen*) and recent learning runs.
- Sidebar → **Style model** (*Stilmodell*): amount of text, training data, training steps, status, **Adapter versions** (*Adapter-Versionen*) and **Retraining** (*Nachtrainieren*).
- Chapter view → **More tools** (*Weitere Werkzeuge*) in the rail right of the editor → **Style model** (*Stilmodell*), with **Rate style** (*Stil bewerten*).

## How to use it

1. Open **Library** and click **Upload files** (*Dateien hochladen*). Set the type to **Own text** (*Eigener Text*) or **Reference book** (*Referenzbuch*), the language and optionally the genre. Wait until the status shows **ready** (*bereit*).
2. In the project, open **Style**. Under **Style sources**, tick the texts this book should follow and adjust their **Weight** (*Gewicht*). Save; the metrics of the selected sources appear.
3. If a sentence-length suggestion appears, click **Apply suggestion** (*Vorschlag übernehmen*).
4. Fill in **Preferred words and phrases** and **Forbidden words and clichés**, one per line. Forbidden words are flagged by the chapter check.
5. Click **Generate style guide with Claude** (*Stilrichtlinie mit Claude erstellen*) and edit the result freely.
6. To reuse this setup, enter a **Template name** and click **Save as style template** (*Als Stilvorlage speichern*).
7. After approving a few chapters, open **Learning**. Under **Proposals**, **Activate** (*Aktivieren*) rules that matter to you, edit their wording, or **Reject** (*Verwerfen*) them. Set **Applies to** (*Gilt für*) to "all genres" for rules that apply everywhere. Add your own with **Add rule** (*Regel hinzufügen*).
8. For the local style model, follow the [style model guide](../style-model.md): check the amount of text on **Style model**, **Create neutral versions** (*Neutrale Fassungen erstellen*), **Export training data** (*Trainingsdaten exportieren*), train in WSL2 and start the model server.
9. With the model running, use **Rate style** in a chapter: the paragraphs that sound least like you are listed; **Revise** (*Überarbeiten*) shows a suggestion you can **Accept** (*Übernehmen*).
10. Under **Retraining** on the **Style model** page, set the mode to **Off**, **Propose** or **Automatic** and click **Train now** (*Jetzt trainieren*) when it is recommended.

## Example

You have published two thrillers yourself and admire the pacing of a well-known crime author. Upload your two books as **Own text** and two of the other author's books as **Reference book**. In your new project, select all four; your books count three times, so the profile stays close to your voice while borrowing some pacing. After ten chapters, **Learning** proposes "Avoid adverbs ending in '-weise'" (you deleted many of them) and "Dialogue tags: only 'sagte'". You activate both, and from chapter 11 on Claude follows them.

## Tips and limits

- A weight is saved when you leave its field, also when you leave the page. If saving fails, BookForge says so, keeps what you typed and asks before you leave.
- Library texts and reference books never leave your computer and are not part of the repository. Only short excerpts are sent to Claude as style examples.
- If you leave the **Style** tab (*Stil*) with unsaved sources, word lists or style guide, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*).
- On the pages **Learning** and **Style model** nothing you typed is lost while you stay there: you can edit several rules at once, and the retraining settings stay when you choose another language or genre or when a training run ends.
- The learned rules and the settings for automatic retraining ask the same way when you leave their pages. A new rule you typed but did not add counts as well.
- The first upload downloads an embedding model once (about 220 MB). Without internet the example search is disabled; everything else works.
- Scanned PDFs without a text layer cannot be read.
- The local style model needs an NVIDIA GPU; training runs in WSL2 on Windows. Below about 20,000 words of own text, training is hardly worth it.
- Automatic retraining runs only while BookForge is running, inside the time window, after the PC has been idle, never during an autopilot run.

Technical spec: [Learning from feedback](../features/learning.md)
Technical spec: [Fine-tuning](../features/finetune.md)
Technical spec: [Retraining](../features/retrain.md)
Setup guide: [Local style model](../style-model.md)
