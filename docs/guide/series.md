<!--
readme:
- section: plan
  order: 80
  name: Series
  text: Groups books as volumes with shared genre, style and a series Bible. Later volumes get a recap
    of earlier ones and the same translation glossary. The series page shows how much of the series
    is done and what each volume has cost; a book marked as finished counts fully.
  links: '[Spec](docs/features/series.md)'
- section: plan
  order: 90
  name: Import finished books
  text: Imports an existing book (e.g. an already published volume) into a series, split into chapters
    and marked as finished. One page lists what Claude found in it, duplicates merged; one click accepts it, so the next
    volume can build on it.
  links: '[Spec](docs/features/series.md), [Review](docs/features/import-review.md)'
-->

# Series and book import

A series groups books as volumes. All volumes share the genre, style settings, naming rules and a series Bible, and when you write a later volume Claude gets a recap of the earlier ones. Books written outside BookForge can be imported as volumes, so the next one can build on them.

## What it does

- **Series**: a title, a description and an ordered list of volumes. Each volume is a normal book project.
- **Shared settings**: genre, mixed-in genres, style profile, style targets, genre settings and naming rules come from the series. A volume that changes them keeps its own values, which you can reset or apply to the whole series.
- **Series Bible**: characters, places and terms shared by all volumes. An entry is visible from its first volume on, and can be described differently for a later volume (for example a changed state). It belongs to the book it began in: if you change the order of the volumes, it goes along with that book. Tick **Always include** (*Immer mitsenden*) on a series entry so main characters and world rules go into every chapter prompt even when a long Bible is cut down to the entries a chapter names; the entry shows the badge **always in prompt** (*immer im Prompt*).
- **Series progress**: the series page shows how much of the series is done. A volume marked as finished counts fully; other volumes count by their share of approved chapters.
- **Costs of the series**: the series page shows what the series and each volume have cost so far, with plot variants and translations.
- **Recap**: a summary per volume that later volumes use as context and in their whole-book review.
- **Book import**: imports a finished book (EPUB, PDF, Markdown or text) as the next volume, split into chapters at its headings and marked as finished. Claude then writes a summary and Bible suggestions for every chapter.
- **Review import**: one page lists the characters, places, organisations, items and terms Claude found in the imported book. Claude merges duplicates ("Ivo", "Captain Ivo"), describes everything as of the end of the book and suggests new descriptions for entries of the series that changed in it. You deselect or edit what does not fit and accept the rest with one click. It then goes into the series Bible, so later volumes know it.

## Where to find it

- Sidebar → **Projects** (*Projekte*): **Your series** (*Deine Reihen*) lists your series; **New** (*Neu*) → **New series** (*Neue Reihe*) creates one.
- The series page opens from there or with **Open series** (*Reihe öffnen*) on a volume. It lists the **Volumes** (*Bände*) with cover, state and **Cost so far** (*Kosten bisher*). The menu (three dots) at the right end of a volume has **View recap** (*Rückblick ansehen*), **Move up** (*Nach oben verschieben*), **Move down** (*Nach unten verschieben*) and **Remove from series** (*Aus Reihe entfernen*). Below the volumes are the forms for the next volume and the import and, closed at first, the **Series Bible** (*Reihen-Bible*) with the number of its entries and the **Series settings** (*Einstellungen der Reihe*) with the description and **Delete series** (*Reihe löschen*).
- In a volume: the **Overview** (*Übersicht*) names the volume number and the series and links to the series page; the **Story Bible** tab shows the entries from the series; its **Settings** (*Einstellungen*) show under **Series settings** (*Einstellungen der Reihe*) which settings are the volume's own.
- In an imported volume: the tab **Review import** (*Import prüfen*) in the area **Plan** (*Planen*). The series page, the note after an import and **Waiting for you** (*Wartet auf dich*) on the **Overview** link to it.

## How to use it

1. On **Projects**, click **New** and **New series**, and enter a **Series title** (*Titel der Reihe*). Under **Start from** (*Beginnen mit*), choose **Empty series** (*Leere Reihe*) or an existing book as volume 1, then **Create series** (*Reihe anlegen*).
2. On the series page, add volumes with **Start next volume** (*Nächsten Band beginnen*) or **Add as volume** (*Als Band hinzufügen*) for an existing book of the same language and genre.
3. To import a finished book, choose the file under **Finished book**, enter the **Title of the volume** (*Titel des Bands*) and click **Import finished book** (*Fertiges Buch importieren*). Move the volume up with **Move up** in its menu if it comes earlier in the series; its entries and descriptions move with it. The import runs in the background.
4. When the import is done, open **Review import** (*Import prüfen*). Clear the checkbox of what does not fit, or use **All** (*Alle*) and **None** (*Keine*) for a whole group. **Edit** (*Bearbeiten*) changes the name, the aliases and the description in place. A merged entry says what it was **Merged from** (*Zusammengeführt aus*); **Do not merge** (*Nicht zusammenführen*) lists its entries one by one again. **Changes to series entries** (*Änderungen an Einträgen der Reihe*) shows the old and the new description. **Probably minor** (*Wahrscheinlich nebensächlich*) is the only group that is not selected: select there what you want to keep. Then click **Accept … entries** (*… Einträge übernehmen*). The suggested book info waits under **Book info** (*Buchangaben*).
5. In a volume written in BookForge, entries move to the series Bible when you approve their chapter. For others, click **Move confirmed entries of this volume to the series** in its **Story Bible**.
6. When a volume is finished, choose **View recap** in its menu on the series page, click **Generate recap** (*Rückblick erstellen*), and **Edit recap** (*Rückblick bearbeiten*) if needed. Regenerate it when chapters were approved after the recap.
7. When a volume written in BookForge is done, tick **Book is finished** (*Buch ist fertig*) in its **Export** (*Export*) tab, so it counts fully in the series progress.
8. If a volume changed shared settings, open its **Settings** and use **Use series settings** (*Einstellungen der Reihe nutzen*) to undo it or **Apply to whole series** (*Für ganze Reihe übernehmen*) to share it.

## Example

You published volume 1 of a trilogy before you used BookForge. Create a series "The Salt Crown", import the volume 1 EPUB, and let Claude summarise its 32 chapters. On **Review import** "Ivo" and "Captain Ivo" are already one entry that says how he ends up. You deselect 3 of the 40 suggested entries, correct the name of a ship and accept the rest with one click. Then you start volume 2: its first chapter already knows that Captain Ivo lost his ship in volume 1, and its whole-book review reports a contradiction with an earlier volume when Ivo suddenly sails it again. In volume 2, you describe Ivo for this volume as "now a harbour master", which applies from volume 2 on.

## Tips and limits

- Genre and book language of a volume are set by the series.
- A translation cannot be a volume of a series; translations of later volumes reuse the same glossary, so names stay the same across the English editions.
- Removing a volume makes it a standalone book that keeps the Bible entries it could see. The other volumes go on seeing the same entries with the same descriptions: what began with the removed volume now begins with the next one. Deleting a series keeps all volumes as books of their own. If a file is in use at that moment, BookForge says so in both cases and nothing changes: try again shortly.
- After importing only some volumes of a series on a new computer, the list shows the others with **This volume is not on this computer** (*Dieser Band ist nicht auf diesem Computer*) and the name of their project folder. Import their backups with **New** → **Import project** on **Projects**, or choose **Remove from series** (*Aus Reihe entfernen*) in the menu of the volume: this deletes the recap of that volume here, but none of its backups, and what the other volumes see in the series Bible stays the same. If you import it later, it joins the series again at its place, with its own descriptions and its recap. **Start next volume** and **Import finished book** also work while the last volume is missing: the new volume comes after it and takes its author details from the last volume that is on this computer. If the list says **This volume is on this computer but cannot be opened right now** (*Dieser Band ist auf diesem Computer, lässt sich aber gerade nicht öffnen*), the volume has no menu, and nothing can be removed or deleted until it can, so that the volume loses nothing: reload the page, or restart BookForge. If that does not help, the file `project.yaml` is probably missing or damaged in the folder of the volume below `data/projects`, for example because a virus scanner moved it or a cloud sync is not finished: restore it.
- If an entry of the Series Bible is missing in a volume, for example because an older version of BookForge lost its place when you removed or moved a volume: open the Series Bible on the series page, click **Edit** (*Bearbeiten*) on the entry, set **From volume** (*Ab Band*) to the number of the first volume that should see it, and save.
- After you move a volume, the volumes before it no longer see what began with it. The world rules of a book you move to the end, for example, are then missing in the others. If that happens, a note under the moved volume names the volumes and the entries they no longer see; it stays until you click **Close note** (*Hinweis schließen*), move a volume again or leave the page. If an earlier volume should see such an entry, open the Series Bible below, click **Edit** (*Bearbeiten*) on it and set **From volume** (*Ab Band*) to the number of that volume, or to 1 if it is for the whole series.
- **Delete series** (*Reihe löschen*) leaves out volumes that are not on this computer, and the question names them. If you import a backup of one of them later, the series is created again; the volumes you kept stay books of their own.
- If you leave the series page with an unsaved description, recap, title of the next volume or Series Bible entry, or the **Story Bible** tab with an unsaved description for one volume, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*). **Save and leave** also starts the volume whose title you typed; if the last volume has approved chapters but no recap yet, Claude writes that too, which costs a little.
- A closed section keeps what you typed in it and says **not saved** (*nicht gespeichert*) in its heading; an open recap form closes only with **Save** or **Cancel**.
- **Edit** (*Bearbeiten*) on another entry of the Series Bible keeps the open one if you changed something in it.
- The costs are those recorded on this computer, also for a volume that is not here. A book you remove from the series no longer counts. A translation counts even after you delete its project, unless you deleted it before BookForge recorded which book each call translated (version 1.22 and older).
- A recap counts towards the budget of its volume. If that is used up, **Generate recap** asks first; **Start next volume** then starts the volume without a recap of the last one, and you can generate it afterwards.
- A book import costs one summary and Bible suggestion per chapter, plus one look at the whole book that merges the entries (several for a book with more than 200 suggestions). An interrupted import does not continue on its own, so use **Resume** (*Fortsetzen*).
- If merging fails, the import still counts as done. **Review import** then lists the suggestions as they were found and offers **Try again** (*Noch einmal versuchen*). Each try costs money again; the page shows an estimate.
- What you deselect on **Review import** is rejected and not suggested again; the page says so before you click. BookForge backs up the project first, if automatic backups are on. Entries you confirmed yourself in the **Story Bible** are not listed, but they move to the series too.
- If the series Bible already has an entry of the same kind and name, the new description applies from the imported volume on. A later volume in which that entry began keeps the description it had. Such an entry stays visible in the imported volume, also if you move the volume later.
- A new description of a series entry never replaces one you wrote for this volume, and earlier volumes keep theirs. If you change an entry after Claude merged it, your version stands on its own.
- Some entries stay in the volume's **Story Bible**, and the page names them: those that share an alias with another entry of the series, and those for which you already wrote a description for this volume. If an entry has a wrong or shared name, rename one of the two there or on the series page, then use **Move confirmed entries of this volume to the series**.
- You can accept only once the import has ended, also if it stopped halfway. If accepting is interrupted, open the page again and click once more: it goes on where it stopped.
- Books you imported with an older version have the page too, with the suggestions that are still open. **Analyse the book completely** (*Buch vollständig analysieren*) there merges them as for a new import; it costs money, so it only starts when you click it. Not in a plot variant: analyse the original.

Technical specs: [Series](../features/series.md), [Review an imported book](../features/import-review.md)
