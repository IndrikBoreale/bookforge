# Setting up BookForge (step by step, Windows and macOS)

This guide is for people who have never worked with GitHub or a terminal before. It goes through every step. Plan about 30 to 45 minutes for the first setup. After that, starting BookForge is a double-click (Windows) or one command (macOS).

Most steps are the same on both systems. Where they differ, the step has a **Windows** and a **macOS** part: follow only the one for your computer. Comfortable with Git and a terminal? The [Quick start in the README](../README.md#quick-start) is shorter.

**What you need**

- **Windows:** Windows 10 or 11, 64-bit
- **macOS:** a Mac with macOS 13 (Ventura) or newer, Apple Silicon (M1 or later) or Intel
- About 5 GB of free disk space (more if you use the spell check)
- An internet connection
- A payment method for the Anthropic API (BookForge uses Claude to write, and Anthropic bills by usage)

> Not sure which chip your Mac has? Click the **Apple menu** → **About This Mac**. It shows "Chip: Apple M…" (Apple Silicon) or "Processor: Intel…".

---

## Step 1: Open a terminal window

Some steps ask you to type a command into a window where you type text commands. On Windows it is called **PowerShell**, on macOS **Terminal**.

**Windows**

1. Press the **Windows key**, type `PowerShell` and press **Enter**.
2. A window with a blinking cursor opens. To run a command, copy it from this guide, paste it into the window with a **right-click** (or `Ctrl+V`) and press **Enter**.

**macOS**

1. Press `Cmd+Space`, type `Terminal` and press **Return**.
2. A window with a blinking cursor opens. To run a command, copy it from this guide, paste it with `Cmd+V` and press **Return**.

When a command asks for your **password**, type your Mac login password and press Return. The Terminal shows nothing while you type; that is normal.

You can keep this window open for the next steps.

## Step 2: Install uv (runs the BookForge backend)

uv installs and manages Python for BookForge. You don't need to install Python yourself.

1. Paste the command for your system into the window and press **Enter** (Windows) or **Return** (macOS):

   **Windows (PowerShell)**

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

   **macOS (Terminal)**

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Wait until it says that uv was installed.
3. **Close the window and open a new one** (Step 1). On Windows, close the PowerShell window; on macOS, quit the Terminal with `Cmd+Q`. New programs are only found in new windows.
4. Check that it worked:

   ```
   uv --version
   ```

   You should see something like `uv 0.x.y`. On Windows, if you see "not recognized", restart your computer and try again.

## Step 3: Install Node.js (runs the BookForge interface)

1. Go to https://nodejs.org.
2. Download the version labeled **LTS**: on Windows the **Windows Installer** (`.msi`), on macOS the **macOS Installer** (`.pkg`).
3. Open the downloaded file and click through the installer (**Next** on Windows, **Continue** on macOS). Keep all default settings. On Windows, you do **not** need the option "Automatically install the necessary tools".
4. Close the terminal window, open a new one and check:

   ```
   node --version
   ```

   You should see `v22.x.x` or higher.

## Step 4: Install Docker Desktop (optional, for spell checking)

BookForge uses a program called LanguageTool for spell and grammar checking. It runs inside Docker. **You can skip this step**: BookForge then works without the spell check, and you can add it later.

**Windows**

1. Go to https://www.docker.com/products/docker-desktop/ and download **Docker Desktop for Windows**.
2. Run the installer. Keep the option **Use WSL 2** checked.
3. Restart your computer when asked.
4. Open **Docker Desktop** from the Start menu once. Accept the terms of service. You can skip signing in (there is a "Skip" or "Continue without signing in" option).

**macOS**

1. Go to https://www.docker.com/products/docker-desktop/ and download **Docker Desktop for Mac**. Choose **Apple Silicon** or **Intel** to match your Mac.
2. Open the downloaded `.dmg` file and drag **Docker** into the **Applications** folder.
3. Open **Docker** from the Applications folder. Confirm the security prompt, accept the terms of service and enter your password when asked. You can skip signing in.

**Both:** optional: in Docker Desktop under **Settings → General**, turn on **Start Docker Desktop when you sign in to your computer**. Otherwise, open Docker Desktop yourself before starting BookForge.

The first time BookForge starts, Docker downloads LanguageTool (about 1 GB). This happens only once.

## Step 5: Download BookForge

**Option A: download as ZIP (easiest)**

1. Open https://github.com/IndrikBoreale/bookforge/releases/latest. You don't need a GitHub account.
2. Under **Assets**, click **Source code (zip)**.
3. Open your **Downloads** folder and extract the ZIP file:
   - **Windows:** right-click the ZIP file and choose **Extract All…**.
   - **macOS:** double-click the ZIP file. macOS extracts it.
4. Rename the extracted folder to `bookforge` and move it to a permanent place, for example your **Documents** folder.

   > Don't leave BookForge in the Downloads folder. Your books are stored inside this folder. On Windows, also avoid cloud-synced folders like OneDrive.

**Option B: with Git (makes updates easier)**

**Windows:** if you have [Git for Windows](https://git-scm.com/download/win) installed, run in PowerShell:

```powershell
cd $HOME\Documents
```

```powershell
git clone -b stable https://github.com/IndrikBoreale/bookforge.git
```

Afterwards you have the folder `Documents\bookforge`.

**macOS:** run in the Terminal:

```bash
cd ~/Documents
```

```bash
git clone -b stable https://github.com/IndrikBoreale/bookforge.git
```

If Git is not installed yet, macOS offers to install the **Command Line Developer Tools**. Click **Install**, wait until it finishes and run the `git clone` command again.

## Step 6: Get your Anthropic API key

1. Go to https://console.anthropic.com and create an account (or sign in).
2. Add credits under **Billing** (Anthropic bills by usage; writing a whole book usually costs a few to a few dozen dollars, depending on length and how often you rewrite).
3. Open **API Keys** and click **Create Key**. Give it a name like `BookForge`.
4. Copy the key. It starts with `sk-ant-`. **You only see it once**, so keep the window open until Step 8.

> Treat this key like a password. Don't share it and don't post it anywhere.

## Step 7: Start BookForge for the first time

**Windows**

1. Open the `bookforge` folder in File Explorer.
2. Double-click **`start.cmd`**. If file extensions are hidden, it is shown as `start` with the type **Windows Command Script**.

   > If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**. This appears because the file was downloaded from the internet.

3. A black window opens. On the very first start, BookForge installs its components; this can take a few minutes. On every start it also prepares the interface's connection to the backend, which takes a few seconds.
4. It shows the note that `.env` was created and asks you to add your API key. Your browser opens BookForge, but writing won't work until the key is added.
5. Close the black window (or press `Ctrl+C` in it). This stops BookForge.

**macOS**

1. In the Terminal, go to the BookForge folder:

   ```bash
   cd ~/Documents/bookforge
   ```

2. Start BookForge:

   ```bash
   bash start.sh
   ```

3. On the very first start, BookForge installs its components; this can take a few minutes. On every start it also prepares the interface's connection to the backend, which takes a few seconds.
4. It shows the note that `.env` was created and asks you to add your API key. Your browser opens BookForge, but writing won't work until the key is added.
5. Press `Ctrl+C` in the Terminal (Control, not Command). This stops BookForge.

## Step 8: Add your API key

In the `bookforge` folder, there is now a file called **`.env`**. Open it:

- **Windows:** right-click it, choose **Open with** → **Notepad**.

  > If you don't see the `.env` file: in File Explorer, click **View → Show → File name extensions** and make sure the file is not called `.env.txt`. It must be exactly `.env`.

- **macOS:** files starting with a dot are hidden in Finder, so open it from the Terminal (still in the `bookforge` folder). TextEdit opens:

  ```bash
  open -e .env
  ```

  > Want to see hidden files in Finder? Press `Cmd+Shift+.` (period) in a Finder window.

The file contains one line:

```
ANTHROPIC_API_KEY=
```

Paste your key directly after the `=`, without spaces or quotes:

```
ANTHROPIC_API_KEY=sk-ant-api03-...
```

Save (`Ctrl+S` on Windows, `Cmd+S` on macOS) and close the editor.

## Step 9: Start BookForge

1. If you installed Docker: start **Docker Desktop** and wait until it says it is running.
2. Start BookForge:
   - **Windows:** double-click **`start.cmd`**.
   - **macOS:** in the Terminal, run these two commands:

     ```bash
     cd ~/Documents/bookforge
     ```

     ```bash
     bash start.sh
     ```

   The first start, and the first one after an update, can take several minutes: BookForge downloads the spell check (several hundred MB) and its packages. The window shows the progress; leave it open.
3. Your browser opens http://localhost:5173. If not, open that address yourself.
4. Click **Settings** (*Einstellungen*) at the bottom of the sidebar. The **System status** (*Systemstatus*) box should show:
   - Backend: **reachable**
   - Anthropic API key: **configured**
   - Spell check (LanguageTool): **running** (or "not reachable" if you skipped Docker; that is fine)
5. To switch the interface to English, use the **Language** (*Sprache*) selector at the top of the same page.

**Keep the window open while you use BookForge** (the black window on Windows, the Terminal on macOS). Closing it, or pressing `Ctrl+C` in it, stops BookForge. Your work is saved automatically.

## Everyday use

**Windows**

- **Start:** (start Docker Desktop if needed,) double-click `start.cmd`.
- **Stop:** close the black window.
- **Tip:** right-click `start.cmd` → **Show more options** → **Send to** → **Desktop (create shortcut)** for a desktop shortcut.

**macOS**

- **Start:** (open Docker if needed,) open the Terminal and run `cd ~/Documents/bookforge` and then `bash start.sh`.
- **Stop:** press `Ctrl+C` in the Terminal, or close the window.

## Updating BookForge

**If you downloaded the ZIP:**

1. Stop BookForge.
2. Download the new ZIP (Step 5) and extract it.
3. Copy the **`data`** folder and the **`.env`** file from your old `bookforge` folder into the new one. **Without these, your books and settings are missing.** On macOS, `.env` is hidden: press `Cmd+Shift+.` in Finder to see it.
4. Replace the old folder with the new one.

**If you used Git:** open the terminal window and run the two commands for your system.

Windows (PowerShell):

```powershell
cd $HOME\Documents\bookforge
```

```powershell
git pull
```

macOS (Terminal):

```bash
cd ~/Documents/bookforge
```

```bash
git pull
```

`git pull` gets the latest release (branch `stable`). Changes that are finished but not yet released only arrive with the next release.

**Installed with Git some time ago?** Older copies follow `main`, the unreleased development state. Check in the `bookforge` folder:

```bash
git branch --show-current
```

If it prints `main`, switch to releases once, then use `git pull` as above:

```bash
git switch stable
```

## Checking changes before a push (contributors only)

If you change code, run the checks before you push. The frontend's API types (`frontend/src/api.gen.ts`) are not stored in Git: they are generated from the backend on every start, build and check. After changing backend models or routes while BookForge runs, run `npm run gen:api` in the `frontend` folder. They run only what your branch changes (compared with `main`; for backend code only the affected test files plus a few smoke tests), print only failures and a short summary, and fail if something is wrong. They are a quick filter: the complete test suites run on GitHub in every pull request. Add `--all` to run every check on your computer. If checks run in several worktrees at once, their test runs and builds take turns: a waiting one says so and goes on by itself. Both commands start the same `scripts/check.py` through `uv`, so they behave identically. Run the command for your system in the `bookforge` folder.

Windows (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\check.ps1
```

macOS (Terminal):

```bash
bash scripts/check.sh
```

Of the offline end-to-end tests, the checks run only the spec files your branch changes; `--no-e2e` skips these too. To run single specs while you work on them, add `--e2e` and their names, e.g. `--e2e 09-navigation`. They need Chromium once: `npx playwright install chromium` in the `frontend` folder.

On GitHub, every pull request shows one summary check, **CI**, which passes only if every CI job that ran passed. It is the check required before a merge.

### Live Claude tests (optional)

A small second suite in `frontend/e2e-live/` uses your real API key, so it shows whether Claude's actual answers are good enough: characters found in a script, a drafted chapter of the right length, a located fix, KDP texts and an English translation. It never runs in CI or in the checks above, and it is skipped unless you turn it on. Run it after `npx playwright install chromium` (once), with your API key in `.env`:

Windows (PowerShell, in the `frontend` folder):

```powershell
$env:BOOKFORGE_LIVE_CLAUDE = '1'; npm run e2e:live
```

macOS (Terminal, in the `frontend` folder):

```bash
BOOKFORGE_LIVE_CLAUDE=1 npm run e2e:live
```

- **Cost:** about 1.5 to 2.5 USD for a full run. `BOOKFORGE_LIVE_BUDGET_USD` (default 3) is set as the budget of every test project and caps the run: once it is spent, BookForge refuses further Claude calls and the remaining tests are skipped. A single call may go slightly past the cap.
- **Time:** 20 to 40 minutes; the translation waits for the Batch API (usually minutes, at most an hour), and so do the fix proposals if the review has five findings or more.
- **One spec only:** add its name, e.g. `npm run e2e:live -- 03-book`.
- **Your books are safe:** the suite works in a fresh temporary folder and on ports 8200 and 5190, so it never touches `data` and a running BookForge can stay open.
- **Checking the start without cost:** `npm run check:live-servers` in the `frontend` folder starts the suite's two servers with the offline fake and without an API key, waits until both answer and stops them. It runs none of the live tests and never calls Claude, also if `BOOKFORGE_LIVE_CLAUDE` is set.
- The tests check structure (names, word counts, scene breaks, language), not wording. A failure on a quality assertion means Claude's answer missed it; run that spec again before reporting it.

## Back up your books

Everything you create is stored in the **`data`** folder inside `bookforge`. Copy this folder to an external drive or cloud storage now and then. On macOS, Time Machine backs it up automatically if it is in your Documents folder.

## Optional: retrain the style model from BookForge (Windows only)

The local style model (see [style-model.md](style-model.md)) can be retrained with the **Train now** button on the style model page. BookForge then starts `finetune/retrain.py` in WSL2, pauses both style model servers while it trains, compares the new adapter with the active one and activates it only if it is measurably better.

**Windows:** this needs the WSL2 setup from the style model guide (Ubuntu with `uv` and the NVIDIA driver, `finetune/setup_wsl.sh`) and style model servers from this version or newer. Two optional lines in `.env` adjust it:

```
FINETUNE_WSL_DISTRO=Ubuntu
FINETUNE_MIN_FREE_VRAM_GB=10
```

`FINETUNE_WSL_DISTRO` names the WSL distribution (empty = your default distribution). `FINETUNE_MIN_FREE_VRAM_GB` is the free GPU memory BookForge waits for before it starts a run (default 10 GB). Keep BookForge running until the run has finished; the run continues in WSL if you close it, and BookForge picks up the result on its next start.

**macOS:** not supported. Retraining needs WSL2 and an NVIDIA GPU; the card on the style model page says so.

## Troubleshooting

Error messages inside BookForge (credits used up, sync not set up, connection problems and more) are explained in **[troubleshooting.md](troubleshooting.md)**.

| Problem | Solution |
|---|---|
| Windows: "Error: 'uv' is not installed or not in PATH" | Repeat Step 2, then restart your computer. |
| Windows: "Error: 'npm' is not installed or not in PATH" | Repeat Step 3, then restart your computer. |
| macOS: `uv: command not found` | Quit and reopen the Terminal. If it persists, repeat Step 2. |
| macOS: `npm: command not found` | Repeat Step 3, then quit and reopen the Terminal. |
| Windows: the black window says "BookForge has stopped" right away | Scroll up in the window and read the red error message above it. The rows in this table cover the most common ones. |
| The window stays empty or seems to do nothing after the start | BookForge is probably still downloading the spell check or its packages; versions up to 1.16.5 did not show this. Leave the window open for some minutes. To start without the spell check, close Docker Desktop and start BookForge again. |
| `git pull` stops with "Your local changes to the following files would be overwritten by merge: frontend/package-lock.json" | Start scripts up to version 1.16.5 could change this file. Run `git checkout -- frontend/package-lock.json` in the `bookforge` folder, then `git pull` again. Your books and settings are not affected. |
| macOS: `No such file or directory` after `cd` | The folder is somewhere else or has a different name. Type `cd ` (with a space), drag the `bookforge` folder from Finder into the Terminal window and press Return. |
| macOS: `permission denied: ./start.sh` | Use `bash start.sh` instead of `./start.sh`. |
| "Anthropic API key: missing" | Check Step 8. The line must start with `ANTHROPIC_API_KEY=` and the file must be called `.env` (on Windows, not `.env.txt`). Restart BookForge afterwards. |
| "The API key was rejected" | The key is wrong or was deleted. Create a new one (Step 6). If your credits are used up, see [Credits used up](troubleshooting.md#credits-used-up). |
| "Spell check: not reachable" | Start Docker Desktop, wait until it runs, then restart BookForge. |
| "Backend not reachable. Is it running?" | The black window (Windows) or Terminal window (macOS) must stay open. Look in it for an error message. If port 8000 is in use by another program, close that program. |
| The browser does not open | Open http://localhost:5173 yourself. |
