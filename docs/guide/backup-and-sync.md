<!--
readme:
- section: around
  order: 40
  name: Backup and restore
  text: Exports a project as a single file and backs it up automatically after every chapter approval.
    Archives can be restored or moved to another computer.
  links: '[Spec](docs/features/backup.md)'
- section: around
  order: 50
  name: Context sync
  text: Shares learned rules, your own texts and style templates between your computers through a
    private Git repository.
  links: 'Guide: [docs/sync.md](docs/sync.md)'
-->

# Backup and sync

Your books live in the `data/` folder on your computer. BookForge backs up each project automatically after every chapter approval, exports a project as a single file, and imports it on another computer. The optional context sync shares your learned rules, own texts and style templates between your computers through a private Git repository.

## What it does

- **Automatic backup**: after every chapter approval the project is saved as an archive (`.bookforge.zip`) in a backup folder. The newest automatic and the newest manual backups of each project are kept.
- **Note about a failed backup**: if an automatic backup fails, every page of the project says so, with the reason, until a backup works again.
- **Manual backup and export**: back up now, or export the project as a single file.
- **Restore**: replaces the project with a backup (the current state is backed up first), or restores it as a copy.
- **Delete**: removes a single backup you no longer need from the backup folder, after a confirmation.
- **Import**: brings a project archive from another computer or from the backup folder into BookForge, as a new project or replacing an existing one. Series volumes bring their series along.
- **Context sync**: learned rules, your own texts (including approved chapters) and style templates are kept in sync across your computers through your private GitHub repository. Reference books and projects stay on each device.

## Where to find it

- Project page → **Settings** (*Einstellungen*) at the right end of the areas → card **Backup** (*Sicherung*): **Export project**, **Back up now**, the list of **Backups** (*Sicherungen*) and the closed section **Automatic backups** (*Automatische Sicherung*), which opens by itself if a backup failed or the folder cannot be read.
- Any page of a project, above the open tab: **The automatic backup from … failed** (*Die automatische Sicherung vom … ist fehlgeschlagen*), only while there is something to tell.
- Sidebar → **Projects** (*Projekte*) → **New** (*Neu*) → **Import project** (*Projekt importieren*).
- Sidebar, at the bottom → **Settings** (*Einstellungen*) → **Context sync** (*Kontext-Sync*).

## How to use it

1. Open a project, click **Settings** and scroll to **Backup**. Open **Automatic backups**, a section that starts closed and says in its heading whether it is on, keep **Back up after every chapter approval** on, and set a **Backup folder** (full path), ideally a cloud-synced folder (OneDrive, Dropbox, iCloud Drive). Choose how many backups to keep per project; the number applies separately to automatic and to manual backups. These settings apply to all projects.
2. Click **Back up now** (*Jetzt sichern*) before a big change, or **Export project** (*Projekt exportieren*) to get a single file.
3. To go back, pick a backup in the list and click **Restore** (*Wiederherstellen*) or **Restore as copy** (*Als Kopie wiederherstellen*). Each entry shows the title the book had at that time. If an entry is marked **another book** (*anderes Buch*), **Restore** first asks whether the open book, named with its title, may be replaced with the other one.
4. To remove a backup you no longer need, click **Delete** (*Löschen*) next to it. BookForge asks first and names the date and the reason of the backup. Deleting is final: the file is gone from the backup folder, and in a cloud-synced folder on your other computers too. All other backups stay.
5. On another computer, open **Projects**, click **New** and **Import project**, choose the file under **Choose project archive** (*Projektarchiv auswählen*), check the shown content and click **Import** (*Importieren*). If the project exists, choose **Import as …** or **Replace existing project** (*Bestehendes Projekt ersetzen*). If the existing project is another book than the one in the archive, BookForge names both titles and asks before it replaces anything.
6. For the context sync, create a private GitHub repository and set `BOOKFORGE_SYNC_REPO` in `.env` as described in the [sync guide](../sync.md). After a restart, the **Context sync** card shows the status; use **Pull now** (*Jetzt holen*) and **Upload** (*Hochladen*).

## Example

You write on a desktop PC at home and a laptop on the train. With the context sync, your 25 learned style rules and your own texts are the same on both. To continue the book itself on the laptop, you click **Export project** on the PC, copy the file, and import it on the laptop with **Replace existing project**. When you return, you do the same in the other direction.

## Tips and limits

- You can leave the page while **Export project** runs: the file is still offered as a download, and an error is shown when you come back.
- Projects are not part of the context sync; move them with export and import.
- A backup folder on the same disk does not protect against a broken disk; use a cloud-synced or external folder, and back up the whole `data/` folder regularly.
- A volume joins the series that is already on the computer, and the series Bible there stays as it is. If the volume has timeline states, relationships or appendix texts for a series entry that is missing there, the entry is added to the volume's own Story Bible and listed after the import. If BookForge is closed or crashes while a volume is imported that is not on the computer, look at **Projects** after the next start: either the book is there as a volume of its series, or it is not there at all. Then import it again.
- A volume imported under another name becomes a book of its own, outside the series. The series entries it could see are copied into its Story Bible, so its timeline, relationships and appendices stay complete.
- A translation needs its original project on the same device; import both, in any order. Its glossary keeps each name at the right entry of the series Bible, also if you remove the original from its series and import a backup of it later.
- Adopting a plot variant backs up both the variant and the original first, shown as **before adopting** (*vor dem Übernehmen*) in the list of backups. These backups never push out older ones.
- Backups made before restoring, adopting or discarding (**before restore**, *vor Wiederherstellung*; **before adopting**; **before discarding**, *vor dem Verwerfen*) are never deleted automatically and do not count towards the number of backups to keep. They may be the only way back to the version that was replaced or deleted, so BookForge warns you more clearly before you delete one.
- If the backup folder cannot be reached, for example because its drive is unplugged or the folder was moved, the **Backup** card says so and names the folder instead of showing an empty list. Your backups are still where they were: connect the drive and reload the page, or enter the new place as **Backup folder** (*Sicherungsordner*). Until then BookForge makes no new backups, also not after a chapter approval, and it restores nothing, because there would be no safety backup. If you deleted the folder yourself, click **Save** (*Speichern*) under **Automatic backups**: BookForge then creates it again.
- If the automatic backup after an approval fails, a note with the reason appears above the open tab a moment later, and stays on every page of the project. Your approval counts all the same. Solve what the note names, click **Go to the “Backup” card** (*Zur Karte „Sicherung“*) and then **Back up now** (*Jetzt sichern*). The note goes away with the next backup of this project that works, by hand or automatic. It is not shown while **Back up after every chapter approval** is switched off.
- If a backup cannot be made, BookForge names the reason: a file of the project that another program has open, a full drive, or a backup folder it cannot write to. Nothing in the project changes, and a restore replaces nothing without its safety backup.
- If a backup cannot be deleted, another program has it open, often the sync program of a cloud folder, or the file is write-protected. It stays in the list; try again a little later or remove the protection.
- The backup folder is shown in the **Backup** card under **Backups are saved in** (*Sicherungen liegen in*), with one subfolder per project. Without a folder of your own it is `data/backups/`. A damaged backup file does not appear in the list; delete it there.
- The list can contain backups of **another book**, for example after you replaced a project with the archive of a different book. BookForge recognizes them by the day and time the project was created, so a new title does not turn your book into another one. They do not count towards the number of backups to keep, and new backups never delete them. To get such a book back next to the open one, use **Restore as copy**.
- A new project never takes over the backups of a former one: if the backup folder still has a subfolder with its name, the new project gets a number in its address, for example `my-book-2`. The title stays as you typed it.
- Discarding a plot variant backs it up first. The backup stays in its own folder below the backup folder; bring the variant back with **New** and **Import project** on the **Projects** page. No project lists the backups of a discarded variant, so they cannot be deleted in the app: delete the files in that folder.
- A plot variant needs its original project on the same device too; see [Plot variants](variants.md).
- Style sources missing on the new device are removed from the style profile and listed after the import.
- If a file of the project is in use while you import or restore (a request that is still running, a virus scanner, a cloud sync), BookForge waits a moment. If that is not enough, it says so and nothing is replaced: try again shortly.
- Windows allows only 259 characters for the full path of a file. If a file of an archive would be longer on this computer, the import names it and changes nothing: give the file a shorter name in the original project and back it up again, or move the BookForge folder to a shorter path.
- An archive from a newer BookForge version cannot be imported; update BookForge first.

Technical spec: [Backup](../features/backup.md)
Technical spec: [Context sync](../features/sync.md)
Setup guide: [Context sync and moving projects](../sync.md)
