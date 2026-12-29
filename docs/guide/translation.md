<!--
readme:
- section: publish
  order: 20
  name: Translation German to English
  text: Creates an English project from a finished German book, with a glossary deciding which names
    stay. Chapters are translated, checked and approved one by one.
  links: '[Spec](docs/features/translation.md)'
-->

# Translation

BookForge turns a finished German book into an English edition. The translation is its own linked project: a glossary decides how names, places and terms read in English, Claude translates the approved chapters, and you check and approve every chapter like in the original.

## What it does

- **English edition**: creates a linked project for the US English translation. Style settings, dictionary, imprint and your rules are copied. Rules a genre recipe added arrive in English; your own stay as you wrote them.
- **Glossary**: one entry per Story Bible name, place and term with its English form. Personal names usually stay, meaningful places and terms are translated. Confirmed entries become the English Story Bible.
- **Batch translation**: translates all approved chapters and the book details in one go through Claude's Batch API, at about half the price; usually within an hour, at most 24 hours. BookForge can be closed meanwhile.
- **Review per chapter**: show the original side by side, retranslate with feedback or from scratch, and approve. The check also reports German names left in the text and glossary terms translated differently.

## Where to find it

- In the German project → tab **Export** (*Export*) in the area **Publish** (*Veröffentlichen*) → section **English edition** (*Englische Ausgabe*) with **Create English translation** (*Englische Übersetzung anlegen*) and later **Open English translation** (*Zur englischen Übersetzung*).
- In the translation project → tab **Translation** (*Übersetzung*) in the area **Write** (*Schreiben*): **Glossary** (*Glossar*), **Translate** (*Übersetzen*) and **Review and approve** (*Prüfen und freigeben*). Script, outline, timeline and style tabs are hidden in translations.
- In the translation project → tab **Chapters** (*Kapitel*): each chapter with **Show original** (*Original anzeigen*) and **Retranslate** (*Neu übersetzen*).

## How to use it

1. Approve the chapters of the German book.
2. In the German project, open **Export** and click **Create English translation**. The new project opens.
3. If the tab **Translation** says **These rules of yours are still in the language of the original** (*Diese Regeln von dir stehen hier noch in der Sprache des Originals*), open the settings from there and translate the naming rules and custom genre rules it names. The note goes away with the last one.
4. In **Translation**, click **Create glossary with Claude** (*Glossar mit Claude erstellen*). Check each entry: keep the name or enter its English form, then confirm. **Confirm all** (*Alle bestätigen*) confirms the rest.
5. Click **Start translation** (*Übersetzung starten*) and confirm the estimate. The status is checked every 30 seconds; **Refresh status** (*Status aktualisieren*) checks now.
6. When it is finished, click **Go to chapters** (*Zu den Kapiteln*). Open each chapter, compare with **Show original**, correct by hand or use **Retranslate with this feedback** (*Mit dieser Rückmeldung neu übersetzen*), run the check and approve it.
7. Fill in or check the English book details under **Book info** of the translation and export the English edition under **Export**; see [Publishing](publish.md).
8. If you approve more German chapters later, use **Add new entries** (*Neue Einträge ergänzen*) in the glossary and **Translate again (unapproved chapters)**, or **Translate now** (*Jetzt übersetzen*) in a single chapter.

## Example

Your German fantasy novel has a city called "Nebelfurt" and a character "Wendelin Graumantel". In the glossary, you keep "Wendelin" but translate the surname to "Greycloak", and "Nebelfurt" becomes "Mistford". After the batch translation, chapter 3 still contains "Nebelfurt" in one sentence; the check flags it, you fix it and approve the chapter.

## Tips and limits

- Only German projects can be translated, and only once; a translation cannot be translated again.
- All glossary entries must be confirmed before the translation starts.
- Chapters you have approved in the translation are left out of a batch translation and cost nothing. To have one translated again, reopen it first.
- While the batch translation runs, its chapters cannot be translated one by one: you would pay twice.
- **Translation failed** (*Übersetzung fehlgeschlagen*) means that Claude does not find the results: it keeps them for 29 days, and only for API keys of the workspace that started the translation. This can happen after you restore an older backup or change the key. Put the old key back if you changed it, then click **Translate again (unapproved chapters)** (*Erneut übersetzen (nicht freigegebene Kapitel)*). BookForge first asks Claude for the earlier translation: if it is still there, it goes on at no new cost, and the page says so. It matches the original and the glossary as they were then; chapter titles you have changed since stay. Otherwise the chapters are translated anew, which costs money again. A missing connection or a rejected key does not end a translation: BookForge keeps asking.
- BookForge does not translate your own rules, and the note about them does not stop you: Claude understands German rules too. A rule counts as translated once it no longer reads exactly as in the original; one that is the same in both languages, for example a list of names, therefore stays listed, which does no harm. A translation created with an older version of BookForge keeps its recipe rules in German; the note names them as well.
- In a translation, chapters come from the original: there is no drafting, outline, script or autopilot, and located auto-fixes are not available.
- An English name is saved when you leave its field, also when you leave the page. If saving fails, BookForge says so, keeps what you typed and asks before you leave; an emptied field goes back to the saved name.
- If the book details could not be translated, enter them yourself under **Book info** of the translation.

Technical spec: [Translation](../features/translation.md)
