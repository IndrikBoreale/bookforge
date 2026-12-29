# Context sync between devices

BookForge can share your writing context with every device that runs BookForge, through a **private GitHub repository of your own**. On a new device you can start a project in your style right away. What BookForge learns on one device arrives on the others.

Cost: none. GitHub Free allows any number of private repositories, and the synced data is only a few MB (no Git LFS needed).

This feature is optional. BookForge works fine on a single device without it.

## What is synced

| Shared | Stays on the device |
|---|---|
| Learned style rules (suggested, active, rejected) | Reference books (copyright); templates only store their fingerprint |
| Your own texts and approved chapters as style examples (text only, not PDF/EPUB) | Projects with script, Story Bible and chapters (move them with a project backup, see below) |
| Style templates (sources, word lists, style guide, sentence lengths, naming rules) | Fine-tuning weights, training data, embedding model |

Each device rebuilds the search indexes (embeddings) itself after pulling.

## Setup (once)

### 1. Create the sync repository

1. Sign in to https://github.com and click **+** (top right) → **New repository**.
2. Name: `bookforge-context` (or anything you like).
3. Select **Private**.
4. Leave everything else empty: **no** README, **no** .gitignore, **no** license.
5. Click **Create repository** and copy the HTTPS address shown, e.g. `https://github.com/<your-name>/bookforge-context.git`.

### 2. Give Git access to GitHub on every device

Git must be able to access GitHub **without asking for a password in the terminal**, because BookForge runs Git in the background.

**Windows (recommended: HTTPS)**

1. Install [Git for Windows](https://git-scm.com/download/win) with the default settings. It includes the Git Credential Manager.
2. Open PowerShell and run once (with your address):

   ```powershell
   git ls-remote https://github.com/<your-name>/bookforge-context.git
   ```

3. A browser window opens. Sign in to GitHub and allow access. From now on, Git remembers the login.
4. Use the **HTTPS address** in step 3.

**macOS (recommended: SSH)**

1. Create an SSH key (press Return at every question):

   ```bash
   ssh-keygen -t ed25519
   ```

2. Copy the public key:

   ```bash
   pbcopy < ~/.ssh/id_ed25519.pub
   ```

3. On GitHub, go to **Settings → SSH and GPG keys → New SSH key**, paste it and save.
4. Run once and confirm with `yes`, so the host is known:

   ```bash
   ssh -T git@github.com
   ```

5. Use the **SSH address** in step 3: `git@github.com:<your-name>/bookforge-context.git`.

SSH works the same way on Windows and Linux if you prefer it there.

### 3. Configure BookForge

Add to the `.env` file in the BookForge folder and restart BookForge:

```
BOOKFORGE_SYNC_REPO=https://github.com/<your-name>/bookforge-context.git
# optional
BOOKFORGE_SYNC_BRANCH=main
BOOKFORGE_DEVICE_NAME=Laptop
```

The settings of BookForge (at the bottom of the sidebar) then show the **Context sync** tile. Repeat steps 2 and 3 on every device.

## Working with several devices

- **On start**, BookForge automatically pulls the current state. Without internet it still starts normally.
- **Upload** sends your changes to the repository. It always pulls first, so nothing gets lost. The tile shows how many local changes have not been uploaded yet.
- **Simultaneous changes:** per rule, text or template, the newer change wins. Deletions are synced too.
- **Style templates:** in a project's **Style** tab, choose **Save as style template**. When creating a new project, select the template. If a reference book of the template is missing on this device, BookForge tells you. If you upload the same book to the library here, the template recognizes it automatically.
- An own text that you switch to "reference" is removed on the other devices.

## Troubleshooting

More error messages and step-by-step fixes: [troubleshooting.md](troubleshooting.md#context-sync).

| Problem | Solution |
|---|---|
| "GitHub denied access" | Check the address in `.env` and repeat step 2 on this device. |
| The tile says "Not set up" | `BOOKFORGE_SYNC_REPO` is missing in `.env`, or BookForge was not restarted. |
| `git` not found | Install Git (Windows: Git for Windows; macOS: run `git --version` once and install the Command Line Developer Tools). |

## Technical details

- The local clone lives in `data/sync/repo/`. The database is where data is merged. Git is only used for transport, so there are never merge conflicts to resolve.
- Repository layout: `rules/<id>.json`, `texts/<id>/meta.json` + `text.md`, `templates/<id>.json`, `manifest.json`.
- BookForge does not store any token. Authentication uses the device's Git login.
- Code: `backend/app/sync/`, API under `/api/sync` and `/api/style-templates`.

## Moving projects to another device

Projects are not part of the sync. To continue a book on another device, open the project's **Settings** tab, choose **Export project**, and import the `.bookforge.zip` file on the start page of the other device (**New** → **Import project**). Automatic backups are written after every chapter approval; if you point the backup folder to a cloud-synced folder (OneDrive, Dropbox, iCloud Drive), the backups are also available on your other devices.

For a book in a series, the backup also contains the series (shared settings, series Bible, volume recaps). Import each volume under its original name: the first one recreates the series on the new device and the others join it in their place.
