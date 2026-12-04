# Security

BookForge runs on your own computer. It stores your books in the local `data/` folder and sends text to the Anthropic API with your own API key.

## Reporting a vulnerability

Please report security problems privately through GitHub: open the repository's **Security** tab and click **Report a vulnerability**. Do not open a public issue for them.

Useful details: the affected version, the steps to reproduce, and what an attacker could do. You will get a reply when the report has been looked at; this is a spare-time project, so it may take a while.

## How BookForge is meant to run

- The backend (port 8000) and the interface (port 5173) listen only on `localhost`. There are no user accounts and no login: whoever can reach these ports can read and change every book.
- Do not make these ports reachable from other computers (port forwarding, `--host 0.0.0.0`, a reverse proxy, a tunnel). That setup is not supported.
- Your Anthropic API key is stored as plain text in `.env`, and your books in `data/`. Both are excluded from Git; do not share them or paste them into issues.

## Scope

In scope, for example:

- Another website or program on your computer reading or changing your data or API key through BookForge.
- Files from outside (an uploaded script, a library text, an imported backup archive) writing outside `data/`, running code, or exposing your API key.
- The context sync sending more than the documented data to the configured Git repository.

Out of scope, for example:

- Problems that need BookForge to be exposed to a network, see above.
- Text that Claude writes (content, quality, or prompt tricks inside your own manuscript).
- Vulnerabilities in dependencies without a way to exploit them in BookForge; Dependabot updates those weekly.

## Supported versions

Only the latest [release](https://github.com/IndrikBoreale/bookforge/releases) gets fixes. A fix lands on `main` first and ships with the next release.
