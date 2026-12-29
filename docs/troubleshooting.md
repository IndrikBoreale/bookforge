# Troubleshooting: error messages and how to fix them

This guide explains the error messages BookForge shows in the interface and what to do about each one. Messages are quoted in German and English, the way they appear in the app.

Many fixes involve the **`.env` file** and a **restart**, so these two come first.

## Basics

### Open the `.env` file

The `.env` file is in the `bookforge` folder (the folder that contains `start.cmd` and `start.sh`). It holds your settings, one per line, in the form `NAME=value`.

- **Windows:** in File Explorer, right-click `.env` → **Open with** → **Notepad**. If you can't see it, enable **View → Show → File name extensions** and make sure it is called exactly `.env`, not `.env.txt`.
- **macOS:** files starting with a dot are hidden in Finder. Open the Terminal in the `bookforge` folder and run `open -e .env`, or press `Cmd+Shift+.` in Finder to show hidden files.

Rules for every line:

- No spaces around the `=`, no quotes: `ANTHROPIC_API_KEY=sk-ant-api03-...`
- Lines starting with `#` are comments and are ignored.
- Save the file (`Ctrl+S` / `Cmd+S`) when you are done.

If the `.env` file doesn't exist yet, start BookForge once; the start script creates it.

### Restart BookForge

BookForge reads `.env` only when it starts. After every change:

1. Close the black window (Windows) or press `Ctrl+C` in the Terminal (macOS).
2. Start BookForge again: double-click `start.cmd` (Windows) or run `./start.sh` (macOS).
3. Reload the page in your browser.

## Claude / Anthropic API

All writing and checking goes through the Anthropic API. You manage your account, key and credits at https://console.anthropic.com.

### Credits used up

> „Dein Anthropic-Guthaben ist aufgebraucht …“ / "Your Anthropic credit balance is used up …"

Anthropic bills by usage from prepaid credits. When the balance reaches zero, every request is refused.

1. Go to https://console.anthropic.com and sign in.
2. Open **Settings → Billing** (shown as **Plans & Billing** in some accounts).
3. Click **Buy credits**, choose an amount and pay.
4. Optional but recommended: turn on **auto-reload**, so credits are topped up automatically when they run low, and set a monthly **spend limit** under **Limits** so costs stay under control.
5. Back in BookForge, repeat the action. **No restart is needed**; the key stays the same.

It can take a minute or two until new credits are usable. If the error stays after that, check that the API key in `.env` belongs to the same organization (workspace) you bought credits for. If you are a member of several organizations in the Console, the organization switcher is at the top left.

### No API key

> „Kein Anthropic API-Key hinterlegt …“ / "No Anthropic API key configured …"

1. At https://console.anthropic.com, open **API Keys** → **Create Key**, name it `BookForge` and copy it (it starts with `sk-ant-`; you only see it once).
2. [Open `.env`](#open-the-env-file) and add the line `ANTHROPIC_API_KEY=` followed by the key.
3. [Restart BookForge](#restart-bookforge). The **System status** box under **Settings** (at the bottom of the sidebar) should now say **configured**.

### API key rejected

> „Der API-Key wurde abgelehnt …“ / "The API key was rejected …"

The key is wrong, incomplete, or was deleted in the Console.

1. Compare the key in `.env` with the Console. Common mistakes: a missing last character, a space or quotes around the key, or two `ANTHROPIC_API_KEY=` lines (only one may exist).
2. If unsure, create a new key (see [No API key](#no-api-key)), replace the old one in `.env` and [restart](#restart-bookforge).

### No permission for this request

> „Der API-Key hat keine Berechtigung …“ / "The API key has no permission …"

The key belongs to a workspace that may not use this model or feature. Create a key in the **Default** workspace of your organization, or ask the organization's admin to allow the model. Then replace the key in `.env` and restart.

### Model not found

> „Modell „…“ nicht gefunden …“ / "Model "…" not found …"

A `BOOKFORGE_MODEL_…` line in `.env` contains a model ID that doesn't exist (often a typo) or that your account can't use. Delete those lines from `.env` to use the defaults, then restart.

### Too many requests

> „Zu viele Anfragen an Claude …“ / "Too many requests to Claude …"

Your account has reached its per-minute limit. Wait a minute and try again. If it happens often: new accounts have low limits that rise automatically as you buy more credits over time (see **Settings → Limits** in the Console).

### Claude is overloaded

> „Claude ist gerade überlastet …“ / "Claude is currently overloaded …"

Anthropic's servers are busy. This is temporary and not caused by your setup. Try again in a few minutes. Current incidents are listed at https://status.anthropic.com.

### Claude reported an error (HTTP …) / no connection

> „Claude hat einen Fehler gemeldet (HTTP …)“ / "Claude reported an error (HTTP …)"
> „Keine Verbindung zur Claude API.“ / "No connection to the Claude API."

- **No connection:** check your internet connection. A VPN, company firewall or proxy can block `api.anthropic.com`.
- **HTTP 500 or higher:** a problem on Anthropic's side. Wait a few minutes; check https://status.anthropic.com.
- **HTTP 400:** the request was rejected. Try again once; if it repeats, note the action you took and report it as a bug.

### Claude refused / maximum length / empty or invalid answer

- **„Claude hat die Anfrage abgelehnt.“ / "Claude declined the request.":** the safety filters blocked the text. Rephrase the passage or instruction that triggers it (for example very explicit content) and try again.
- **„Claudes Antwort hat die maximale Länge erreicht …“ / "Claude's answer reached the maximum length …":** the answer was cut off, so BookForge did not use it; your text is unchanged. Try again. If it happens with a chapter text, lower the chapter length in the project settings.
- **"Claude returned no text." / "Claude returned an invalid answer.":** usually a one-off. Just try again.

## Context sync

### "Not set up" on the Context sync tile

> „Nicht eingerichtet. Trage BOOKFORGE_SYNC_REPO in die Datei .env ein …“ / "Not set up. Add BOOKFORGE_SYNC_REPO to the .env file …"

**This is not an error.** The context sync is optional. It shares your learned style rules, own texts and style templates between several computers. If you use BookForge on only one computer, you can ignore this tile.

If you want to use it:

1. Create a **private, empty** repository on GitHub, e.g. `bookforge-context` (no README, no .gitignore, no license), and copy its HTTPS address.
2. Make sure Git on this computer can access GitHub without a password prompt. On Windows, run once in PowerShell and sign in in the browser window that opens:

   ```powershell
   git ls-remote https://github.com/<your-name>/bookforge-context.git
   ```

   On macOS, set up an SSH key instead (see [sync.md, step 2](sync.md#2-give-git-access-to-github-on-every-device)).
3. [Open `.env`](#open-the-env-file) and add a line with your address:

   ```
   BOOKFORGE_SYNC_REPO=https://github.com/<your-name>/bookforge-context.git
   ```

4. [Restart BookForge](#restart-bookforge). The tile now shows the repository, the device name and an **Upload** button.
5. Repeat steps 2 to 4 on every other computer.

Full guide with all details: [sync.md](sync.md).

### Other sync errors

| Message | Solution |
|---|---|
| „Git ist nicht installiert …“ / "Git is not installed or not on the PATH." | Install Git (Windows: [Git for Windows](https://git-scm.com/download/win); macOS: run `git --version` once in the Terminal and install the Command Line Developer Tools), then restart BookForge. |
| „GitHub hat den Zugriff abgelehnt …“ / "GitHub denied access …" | Check the address in `.env` for typos and repeat step 2 above on this computer. The repository must belong to the GitHub account Git is signed in with. |
| „GitHub ist nicht erreichbar …“ / "GitHub is not reachable …" | Check your internet connection. BookForge works offline; sync again later. |
| „Ein anderes Gerät hat gleichzeitig hochgeladen …“ / "Another device uploaded at the same time …" | Click **Upload** again. |

## Local style model

> „Das lokale Stilmodell ist nicht erreichbar.“ / "The local style model is not reachable."

The optional local style model server isn't running, or `STYLE_MODEL_URL_*` in `.env` points to the wrong address. Start the server as described in [style-model.md](style-model.md), or ignore the message if you don't use a local style model.

## Start and connection problems

| Message | Solution |
|---|---|
| „Backend nicht erreichbar. Läuft es?“ / "Backend not reachable. Is it running?" | The black window (Windows) or Terminal (macOS) must stay open while you use BookForge. Look there for a red error message. If port 8000 is used by another program, close that program and restart BookForge. |
| "Spell check (LanguageTool): not reachable" in the settings | Start Docker Desktop, wait until it runs, then restart BookForge. Without Docker, everything else still works. |
| „EPUB konnte nicht erzeugt werden (Pandoc fehlt).“ / "EPUB could not be created (Pandoc missing)." | Restart BookForge so the start script can reinstall its components. |

Problems during installation (`uv`, `npm`, start scripts) are covered in the [setup guide](setup.md#troubleshooting).
