# Setting up BookForge on macOS (step by step)

This guide is for people who have never worked with GitHub or the Terminal before. It goes through every step. Plan about 30 to 45 minutes for the first setup. After that, starting BookForge takes one command.

Using Windows? Read the [Windows guide](setup-windows.md) instead. Comfortable with Git and a terminal? The [Quick start in the README](../README.md#quick-start) is shorter.

**What you need**

- A Mac with macOS 13 (Ventura) or newer, Apple Silicon (M1 or later) or Intel
- About 5 GB of free disk space (more if you use the spell check)
- An internet connection
- A GitHub account with access to the BookForge repository (the repository is private; ask the owner to invite you)
- A payment method for the Anthropic API (BookForge uses Claude to write, and Anthropic bills by usage)

> Not sure which chip your Mac has? Click the **Apple menu** → **About This Mac**. It shows "Chip: Apple M…" (Apple Silicon) or "Processor: Intel…".

---

## Step 1: Open the Terminal

Some steps ask you to type a command into the **Terminal**, a window where you type text commands.

1. Press `Cmd+Space`, type `Terminal` and press **Return**.
2. A window with a blinking cursor opens. To run a command, copy it from this guide, paste it with `Cmd+V` and press **Return**.

When a command asks for your **password**, type your Mac login password and press Return. The Terminal shows nothing while you type; that is normal.

## Step 2: Install uv (runs the BookForge backend)

uv installs and manages Python for BookForge. You don't need to install Python yourself.

1. Paste this command into the Terminal and press **Return**:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Wait until it says that uv was installed.
3. **Quit the Terminal** (`Cmd+Q`) and open it again (Step 1). The Terminal only finds newly installed programs in new windows.
4. Check that it worked:

   ```bash
   uv --version
   ```

   You should see something like `uv 0.x.y`.

## Step 3: Install Node.js (runs the BookForge interface)

1. Go to https://nodejs.org.
2. Download the version labeled **LTS** (macOS Installer, `.pkg`).
3. Open the downloaded file and click **Continue** through the installer. Keep all default settings.
4. Quit and reopen the Terminal and check:

   ```bash
   node --version
   ```

   You should see `v22.x.x` or higher.

## Step 4: Install Docker Desktop (optional, for spell checking)

BookForge uses a program called LanguageTool for spell and grammar checking. It runs inside Docker. **You can skip this step**: BookForge then works without the spell check, and you can add it later.

1. Go to https://www.docker.com/products/docker-desktop/ and download **Docker Desktop for Mac**. Choose **Apple Silicon** or **Intel** to match your Mac.
2. Open the downloaded `.dmg` file and drag **Docker** into the **Applications** folder.
3. Open **Docker** from the Applications folder. Confirm the security prompt, accept the terms of service and enter your password when asked. You can skip signing in.
4. Optional: in Docker Desktop under **Settings → General**, turn on **Start Docker Desktop when you sign in to your computer**. Otherwise, open Docker yourself before starting BookForge.

The first time BookForge starts, Docker downloads LanguageTool (about 1 GB). This happens only once.

## Step 5: Download BookForge

**Option A: download as ZIP (easiest)**

1. Sign in to https://github.com and open the BookForge repository (the link the owner sent you).
2. Click the green **Code** button, then **Download ZIP**.
3. Open your **Downloads** folder and double-click the ZIP file. macOS extracts it.
4. Rename the extracted folder to `bookforge` and move it to your **Documents** folder.

   > Don't leave BookForge in the Downloads folder. Your books are stored inside this folder.

**Option B: with Git (makes updates easier)**

```bash
cd ~/Documents
```

```bash
git clone https://github.com/IndrikBoreale/bookforge.git
```

If Git is not installed yet, macOS offers to install the **Command Line Developer Tools**. Click **Install**, wait until it finishes and run the `git clone` command again. Git asks for your GitHub username and a password: use a [personal access token](https://github.com/settings/tokens) as the password, not your GitHub password. If that sounds complicated, use Option A.

## Step 6: Get your Anthropic API key

1. Go to https://console.anthropic.com and create an account (or sign in).
2. Add credits under **Billing** (Anthropic bills by usage; writing a whole book usually costs a few to a few dozen dollars, depending on length and how often you rewrite).
3. Open **API Keys** and click **Create Key**. Give it a name like `BookForge`.
4. Copy the key. It starts with `sk-ant-`. **You only see it once**, so keep the window open until Step 8.

> Treat this key like a password. Don't share it and don't post it anywhere.

## Step 7: Start BookForge for the first time

1. In the Terminal, go to the BookForge folder:

   ```bash
   cd ~/Documents/bookforge
   ```

2. Start BookForge:

   ```bash
   bash start.sh
   ```

3. On the very first start, BookForge installs its components; this can take a few minutes.
4. It shows the note that `.env` was created and asks you to add your API key. Your browser opens BookForge, but writing won't work until the key is added.
5. Press `Ctrl+C` in the Terminal (Control, not Command). This stops BookForge.

## Step 8: Add your API key

The file `.env` is now in the `bookforge` folder. Files starting with a dot are hidden in Finder, so open it from the Terminal:

1. Run:

   ```bash
   open -e .env
   ```

   TextEdit opens with one line:

   ```
   ANTHROPIC_API_KEY=
   ```

2. Paste your key directly after the `=`, without spaces or quotes:

   ```
   ANTHROPIC_API_KEY=sk-ant-api03-...
   ```

3. Save with `Cmd+S` and quit TextEdit.

> Want to see hidden files in Finder? Press `Cmd+Shift+.` (period) in a Finder window.

## Step 9: Start BookForge

1. If you installed Docker: open **Docker** and wait until it says it is running.
2. In the Terminal:

   ```bash
   cd ~/Documents/bookforge
   ```

   ```bash
   bash start.sh
   ```

3. Your browser opens http://localhost:5173. If not, open that address yourself.
4. On the start page, the **System status** box should show:
   - Backend: **reachable**
   - Anthropic API key: **configured**
   - Spell check (LanguageTool): **running** (or "not reachable" if you skipped Docker; that is fine)
5. To switch the interface to English, use the **Language** selector at the top.

**Keep the Terminal window open while you use BookForge.** Closing it or pressing `Ctrl+C` stops BookForge. Your work is saved automatically.

## Everyday use

- **Start:** (open Docker if needed,) open the Terminal and run `cd ~/Documents/bookforge` and then `bash start.sh`.
- **Stop:** press `Ctrl+C` in the Terminal, or close the window.

## Updating BookForge

**If you downloaded the ZIP:**

1. Stop BookForge.
2. Download the new ZIP (Step 5) and extract it.
3. Copy the **`data`** folder and the hidden **`.env`** file from your old `bookforge` folder into the new one (press `Cmd+Shift+.` in Finder to see `.env`). **Without these, your books and settings are missing.**
4. Replace the old folder with the new one.

**If you used Git:**

```bash
cd ~/Documents/bookforge
```

```bash
git pull
```

## Back up your books

Everything you create is stored in the **`data`** folder inside `bookforge`. Copy this folder to an external drive or cloud storage now and then. Time Machine backs it up automatically if it is in your Documents folder.

## Troubleshooting

Error messages inside BookForge (credits used up, sync not set up, connection problems and more) are explained in **[troubleshooting.md](troubleshooting.md)**.

| Problem | Solution |
|---|---|
| `uv: command not found` | Quit and reopen the Terminal. If it persists, repeat Step 2. |
| `npm: command not found` | Repeat Step 3, then quit and reopen the Terminal. |
| `No such file or directory` after `cd` | The folder is somewhere else or has a different name. Type `cd ` (with a space), drag the `bookforge` folder from Finder into the Terminal window and press Return. |
| `permission denied: ./start.sh` | Use `bash start.sh` instead of `./start.sh`. |
| "Anthropic API key: missing" | Check Step 8. The line must start with `ANTHROPIC_API_KEY=`. Restart BookForge afterwards. |
| "The API key was rejected" | The key is wrong or was deleted. Create a new one (Step 6). If your credits are used up, see [Credits used up](troubleshooting.md#credits-used-up). |
| "Spell check: not reachable" | Open Docker, wait until it runs, then restart BookForge. |
| "Backend not reachable. Is it running?" | The Terminal window must stay open. Look in it for an error message. If port 8000 is in use by another program, close that program. |
| The browser does not open | Open http://localhost:5173 yourself. |
