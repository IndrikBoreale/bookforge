# Setting up BookForge on Windows (step by step)

This guide is for people who have never worked with GitHub or a terminal before. It goes through every step. Plan about 30 to 45 minutes for the first setup. After that, starting BookForge is a double-click.

Using macOS? Read the [macOS guide](setup-macos.md) instead. Comfortable with Git and a terminal? The [Quick start in the README](../README.md#quick-start) is shorter.

**What you need**

- Windows 10 or 11, 64-bit
- About 5 GB of free disk space (more if you use the spell check)
- An internet connection
- A GitHub account with access to the BookForge repository (the repository is private; ask the owner to invite you)
- A payment method for the Anthropic API (BookForge uses Claude to write, and Anthropic bills by usage)

---

## Step 1: Open PowerShell

Some steps ask you to type a command into **PowerShell**, a window where you type text commands.

1. Press the **Windows key**, type `PowerShell` and press **Enter**.
2. A window with a blinking cursor opens. To run a command, copy it from this guide, paste it into the window with a **right-click** (or `Ctrl+V`) and press **Enter**.

You can keep this window open for the next steps.

## Step 2: Install uv (runs the BookForge backend)

uv installs and manages Python for BookForge. You don't need to install Python yourself.

1. Paste this command into PowerShell and press **Enter**:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Wait until it says that uv was installed.
3. **Close the PowerShell window** and open a new one (Step 1). Windows only finds newly installed programs in new windows.
4. Check that it worked:

   ```powershell
   uv --version
   ```

   You should see something like `uv 0.x.y`. If you see "not recognized", restart your computer and try again.

## Step 3: Install Node.js (runs the BookForge interface)

1. Go to https://nodejs.org.
2. Download the version labeled **LTS** (Windows Installer, `.msi`).
3. Open the downloaded file and click **Next** through the installer. Keep all default settings. You do **not** need the option "Automatically install the necessary tools".
4. Close any open PowerShell window, open a new one and check:

   ```powershell
   node --version
   ```

   You should see `v22.x.x` or higher.

## Step 4: Install Docker Desktop (optional, for spell checking)

BookForge uses a program called LanguageTool for spell and grammar checking. It runs inside Docker. **You can skip this step**: BookForge then works without the spell check, and you can add it later.

1. Go to https://www.docker.com/products/docker-desktop/ and download **Docker Desktop for Windows**.
2. Run the installer. Keep the option **Use WSL 2** checked.
3. Restart your computer when asked.
4. Open **Docker Desktop** from the Start menu once. Accept the terms of service. You can skip signing in (there is a "Skip" or "Continue without signing in" option).
5. Optional: in Docker Desktop under **Settings → General**, turn on **Start Docker Desktop when you sign in to your computer**. Otherwise, open Docker Desktop yourself before starting BookForge.

The first time BookForge starts, Docker downloads LanguageTool (about 1 GB). This happens only once.

## Step 5: Download BookForge

**Option A: download as ZIP (easiest)**

1. Sign in to https://github.com and open the BookForge repository (the link the owner sent you).
2. Click the green **Code** button, then **Download ZIP**.
3. Open your **Downloads** folder, right-click the ZIP file and choose **Extract All…**.
4. Move the extracted folder to a permanent place, for example `Documents`, and rename it to `bookforge`.

   > Don't leave BookForge in the Downloads folder, and avoid cloud-synced folders like OneDrive. Your books are stored inside this folder.

**Option B: with Git (makes updates easier)**

If you have [Git for Windows](https://git-scm.com/download/win) installed:

```powershell
cd $HOME\Documents
```

```powershell
git clone https://github.com/IndrikBoreale/bookforge.git
```

A browser window may open asking you to sign in to GitHub. Afterwards you have the folder `Documents\bookforge`.

## Step 6: Get your Anthropic API key

1. Go to https://console.anthropic.com and create an account (or sign in).
2. Add credits under **Billing** (Anthropic bills by usage; writing a whole book usually costs a few to a few dozen dollars, depending on length and how often you rewrite).
3. Open **API Keys** and click **Create Key**. Give it a name like `BookForge`.
4. Copy the key. It starts with `sk-ant-`. **You only see it once**, so keep the window open until Step 8.

> Treat this key like a password. Don't share it and don't post it anywhere.

## Step 7: Start BookForge for the first time

1. Open the `bookforge` folder in File Explorer.
2. Double-click **`start.cmd`**. If file extensions are hidden, it is shown as `start` with the type **Windows Command Script**.

   > If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**. This appears because the file was downloaded from the internet.

3. A black window opens. On the very first start, BookForge installs its components; this can take a few minutes.
4. It shows the note that `.env` was created and asks you to add your API key. Your browser opens BookForge, but writing won't work until the key is added.
5. Close the black window (or press `Ctrl+C` in it). This stops BookForge.

## Step 8: Add your API key

1. In the `bookforge` folder, there is now a file called **`.env`**.
2. Right-click it, choose **Open with** → **Notepad**.
3. The file contains one line:

   ```
   ANTHROPIC_API_KEY=
   ```

4. Paste your key directly after the `=`, without spaces or quotes:

   ```
   ANTHROPIC_API_KEY=sk-ant-api03-...
   ```

5. Save with `Ctrl+S` and close Notepad.

> If you don't see the `.env` file: in File Explorer, click **View → Show → File name extensions** and make sure the file is not called `.env.txt`. It must be exactly `.env`.

## Step 9: Start BookForge

1. If you installed Docker: start **Docker Desktop** and wait until it says it is running.
2. Double-click **`start.cmd`**.
3. Your browser opens http://localhost:5173. If not, open that address yourself.
4. On the start page, the **System status** box should show:
   - Backend: **reachable**
   - Anthropic API key: **configured**
   - Spell check (LanguageTool): **running** (or "not reachable" if you skipped Docker; that is fine)
5. To switch the interface to English, use the **Language** selector at the top.

**Keep the black window open while you use BookForge.** Closing it stops BookForge. Your work is saved automatically.

## Everyday use

- **Start:** (start Docker Desktop if needed,) double-click `start.cmd`.
- **Stop:** close the black window.
- **Tip:** right-click `start.cmd` → **Show more options** → **Send to** → **Desktop (create shortcut)** for a desktop shortcut.

## Updating BookForge

**If you downloaded the ZIP:**

1. Stop BookForge.
2. Download the new ZIP (Step 5) and extract it.
3. Copy the **`data`** folder and the **`.env`** file from your old `bookforge` folder into the new one. **Without these, your books and settings are missing.**
4. Replace the old folder with the new one.

**If you used Git:** open PowerShell and run

```powershell
cd $HOME\Documents\bookforge
```

```powershell
git pull
```

## Back up your books

Everything you create is stored in the **`data`** folder inside `bookforge`. Copy this folder to an external drive or cloud storage now and then.

## Troubleshooting

Error messages inside BookForge (credits used up, sync not set up, connection problems and more) are explained in **[troubleshooting.md](troubleshooting.md)**.

| Problem | Solution |
|---|---|
| "Error: 'uv' is not installed or not in PATH" | Repeat Step 2, then restart your computer. |
| "Error: 'npm' is not installed or not in PATH" | Repeat Step 3, then restart your computer. |
| The black window says "BookForge has stopped" right away | Scroll up in the window and read the red error message above it. The rows in this table cover the most common ones. |
| "Anthropic API key: missing" | Check Step 8. The line must start with `ANTHROPIC_API_KEY=` and the file must be called `.env`. Restart BookForge afterwards. |
| "The API key was rejected" | The key is wrong or was deleted. Create a new one (Step 6). If your credits are used up, see [Credits used up](troubleshooting.md#credits-used-up). |
| "Spell check: not reachable" | Start Docker Desktop, wait until it runs, then restart BookForge. |
| "Backend not reachable. Is it running?" | The black window must stay open. Look in it for an error message. If port 8000 is in use by another program, close that program. |
| The browser does not open | Open http://localhost:5173 yourself. |
