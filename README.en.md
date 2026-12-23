<p align="center"><img src="icon-preview.png" width="128" alt="Disk Cleaner"></p>

# Disk Cleaner

[Tiếng Việt](README.md) · **English**

A small, local macOS utility that finds and deletes temporary files and folders your apps can recreate on their own:
caches, build output, downloaded dependencies and the like. It is most useful on developer machines
(Xcode, Android, Node, Flutter, Maven…).

- Needs only the Python 3.9+ already on your Mac — **no extra libraries to install**.
- Runs entirely on your machine; nothing is sent anywhere.
- Never deletes anything by itself: you scan, review the list, pick items and confirm.

> **Warning:** deletion is **permanent** (items do not go to the Trash). Read the list before you confirm.
> The software is provided as is; you use it at your own risk.

The interface is available in Vietnamese and English. It starts in Vietnamese; pick **English** in the language
selector at the top right, and the choice is remembered.

## Install

```bash
git clone https://github.com/daniel211/disk-cleaner.git
cd disk-cleaner
bash build_app.sh
```

This creates `~/Applications/Disk Cleaner.app`, which you then open like any other app (Spotlight, Launchpad).
Because the app is built on your own machine, Gatekeeper does not block it. Run `build_app.sh` again whenever
you update the source.

To run without building an app:

```bash
python3 server.py
```

To scan and print the results in the terminal only (no interface, nothing deleted):

```bash
python3 scanner.py
```

## Usage

1. Open the app — your browser opens the interface at `127.0.0.1:8765`.
2. Click **Scan**. It is read-only and takes about 1–2 minutes.
3. Tick the items to clean, click **Delete permanently…**, then confirm with **Delete**.
4. Click **Quit** when done. If you only close the tab, the app shuts down by itself after about 10 minutes.

Other controls: **Select all safe items** selects every safe item currently shown, **Clear selection** clears the
selection, and **Show in Finder** reveals an item in Finder.

On first run macOS may ask for access to Documents, Desktop and Downloads, because the app looks for project
build folders there. Quit Xcode, Android Studio and similar apps before deleting their caches.

## What it finds

| Group | Examples |
|---|---|
| App caches | `~/Library/Caches/*`, Electron app caches under `Application Support` |
| Xcode & Simulator | DerivedData, iOS DeviceSupport, Previews, caches inside each Simulator, Archives*, Simulator devices*, unused Simulator runtimes* |
| Android & Gradle | `~/.gradle/caches`, wrapper, AVDs*, system images* |
| Package managers | npm, yarn, pnpm, Maven `~/.m2`, CocoaPods, pub, cargo, go, `~/.cache/*` |
| AI tools | caches of Claude desktop/Claude Code, Codex, Cursor, Antigravity, Gemini, Copilot; scratch folders of Claude Code sessions (*if the session is recent), the Claude VM image*, Codex runtime packages*, Ollama/LM Studio models* |
| Inside projects | `node_modules`, `build`, `dist`, `target`, `.build`, `.dart_tool`, `Pods`, `.gradle`, venv*… |
| Other | `~/Library/Logs`, Trash* |

`*` = **caution** level: it can be recreated, but the data inside is lost or the download is slow.
Everything else is **safe**.

Folders with ambiguous names (`build`, `dist`, `target`, `bin`, `obj`) are listed only when a project marker file
sits next to them (`build.gradle`, `package.json`, `pom.xml`…) **and** git does not track them as source.

For iOS Simulators there are two choices: clear only the **cache inside** one (safe — the simulator, its apps
and data stay) or delete the **whole simulator** (caution). A simulator that is running is never touched.

**Unused Simulator runtimes** (iOS, watchOS… roughly 7–9 GB each) are listed only when no simulator of that
runtime has ever been used. They are removed with `xcrun simctl runtime delete`, re-checked right before deletion;
to get one back, download it in Xcode › Settings › Components.

**Scratch folders of Claude Code sessions** (`/private/tmp/claude-<uid>/s/<session>/scratchpad`) can grow to tens of GB
because they hold trial builds. This is the only location outside the home folder the tool may clean, and only the
contents are removed. Sessions idle for over 3 days are listed as safe, newer ones as caution; a folder with a file
written in the last hour is never touched.

For AI tools, only caches and downloaded runtimes are listed. Conversation history, memory, settings and
credentials (`~/.claude/projects`, `~/.codex/sessions`…) are never listed.

To add or remove scan locations, edit `KNOWN` and `PROJECT_RULES` in `scanner.py`.

## Security model

This tool can delete files, so its local web interface is locked down as follows:

- The server listens on `127.0.0.1` only and checks the `Host` and `Origin` headers (against DNS rebinding and CSRF).
- Every `/api/*` call needs a random token generated on each run. The token is **not** in the served page;
  it exists only in `~/Library/Application Support/DiskCleaner/open.html` (mode `0600`), the file used to open
  the browser, and that file is removed when the app quits. Other accounts on the same Mac cannot read it.
- The browser sends only the **ID** of a scanned item, never a path. Before deleting, the server re-checks that the
  item is inside your home folder, is not reached through a symlink, and is not a top-level folder such as
  `~/Library/Caches`.
- No command goes through a shell; the interface does not use `innerHTML`; the CSP is `default-src 'none'`.
- Every deletion is logged to `~/Library/Application Support/DiskCleaner/cleanup.log`.

Known limitation: the software runs with your own permissions, so any other process already running under your
account has the same ability to delete files — this tool does not protect against that.

## Development

- `scanner.py` — scan rules, size measurement, deletion.
- `server.py` — local HTTP server.
- `i18n.py` — English translations for server-generated text (interface strings live in `static/app.js`).
- `static/` — the interface.
- `build_app.sh` — packages everything as a `.app`.
- `make_icon.py` — redraws `AppIcon.icns` (needs Pillow): run `python3 make_icon.py`, then rebuild the app.

## License

[MIT](LICENSE)
