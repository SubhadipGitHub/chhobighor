# CLAUDE.md

Chhobighor (ছবিঘর, "picture house") is an offline wedding photo wall. A laptop runs a small web server. Guests' phones join the same Wi-Fi with no internet, scan a QR code on the TV, and upload full-quality photos and videos. The laptop is the hub for collecting, reviewing, displaying and managing everything.

**Current state: stage 1 ("phone test" spike, `VERSION = "0.1.0-spike"`).** Only the upload path is built. Uploads land in `ChhobighorData/_review/` and are not shown anywhere yet. Later stages, described in a PRD that is **not in this folder**, add the player/slideshow, library, groups, review and approve screens, auto-grouping, collages, frames and a setup wizard. Ask the user for the PRD before designing those stages.

## Commands

```
python chhobighor.py                       # start; opens http://localhost:8080/ in the browser
python chhobighor.py --port 8090 --folder D:\path --no-browser --verbose --config other.json
python -m unittest discover -s tests -v    # all tests (13, about 2 s)
python -m unittest tests.test_server.ServerTest.test_resume_after_wrong_offset   # one test
build_windows.bat                          # optional PyInstaller one-file exe -> dist\Chhobighor.exe (untested)
```

`start_windows.bat` and `start_mac.command` are double-click launchers for non-technical users. There is no linter config, no package manager and no build step for the web pages. Git remote: private GitHub repo `SubhadipGitHub/chhobighor`, branch `main`. `.gitignore` excludes `ChhobighorData/`, test data, `config.json` and build output.

## Git workflow (see CONTRIBUTING.md)

- Never commit to `main`. Branch first using `feat/`, `fix/`, `perf/`, `refactor/`, `test/`, `docs/`, `chore/` or `ci/` plus a kebab-case description.
- Commits use Conventional Commits: `type(scope): summary`, with the reason in the body.
- Open PRs with `gh pr create` and fill in every section of `.github/pull_request_template.md`, including **How it was validated** with the real test output. Don't tick boxes for checks that weren't done.
- PRs are squash-merged. A human merges; Claude doesn't merge unless asked.
- CI runs `.github/workflows/tests.yml` (unit tests plus the offline/stdlib guard). PR review is **manual** for now. The GitHub workflow `.github/workflows/claude-review.yml` is disabled, and no `ANTHROPIC_API_KEY` secret is set. Don't re-enable it unless the user asks. When asked to review, use the local `pr-reviewer` agent (`.claude/agents/pr-reviewer.md`).

## Hard constraints

- **Python standard library only.** Nothing to pip install, so the app runs on a borrowed laptop with no internet. Do not add third-party dependencies to `chhobighor.py`. PyInstaller is used only by the optional build script.
- **Fully offline.** Web pages must not load anything from a CDN or Google Fonts. Vendor code is copied into `web/vendor/` (currently `qrcode.js`, MIT, Kazuhiko Arase).
- **Phones are untrusted.** A guest may reach only the send page, `/api/info`, `/api/upload`, `/api/upload/status` and the vendor and favicon files. Everything else is laptop-only.
- **Python 3.10+** (README requirement). The dev machine has 3.12.

## Architecture (all in `chhobighor.py`)

- **Paths.** `RES_DIR` holds bundled files (`web/`). `HOME_DIR` holds user files (`config.json`, data folder). They differ only in a PyInstaller build (`sys.frozen`, `_MEIPASS`). Keep that split when adding resources.
- **Config.** `load_config()` merges `config.json` over `DEFAULT_CONFIG`. Keys: `couple`, `events`, `wifi_name`, `wifi_password`, `port`, `folder`, `max_file_mb`. A relative `folder` resolves against `HOME_DIR`.
- **`Store`.** Owns the data folder. On disk the folder is the source of truth; there is no database.
  - `ChhobighorData/library/` and `_rejected/` are created but unused until later stages.
  - `_review/` holds each accepted file, named `YYYYMMDD-HHMMSS_<guest>_<safe original name>`, plus a `<file>.json` sidecar (guest, event, note, size, sha256, received_at, seconds, mb_per_s, device, user_agent, `status: "review"`).
  - `_review/.incoming/<uploadId>.part` holds in-progress uploads.
  - De-duplication is by SHA-256. The `hashes` set is rebuilt from the sidecars at startup.
- **Upload protocol** (`POST /api/upload`). The raw chunk is the request body. Metadata goes in headers: `X-Upload-Id` (matches `ID_RE`), `X-Offset`, `X-File-Size`, `X-File-Name`/`X-Guest-Name`/`X-Guest-Event`/`X-Guest-Note` (URI-encoded), and `X-File-Type`. The client sends 2 MB chunks; the server caps a chunk at `CHUNK_MAX` = 8 MB.
  - A wrong offset returns `409 {"status":"resume","received":n}`, and the client continues from `n`.
  - Other responses: `partial`, `done`, `duplicate`.
  - `GET /api/upload/status?id=` returns the bytes already received.
  - A per-upload lock serialises the chunks of one file.
  - An extension outside `ALLOWED_EXT` is recovered from the MIME type via `TYPE_EXT`, because some Android galleries send names with no extension.
- **Access control.** `Handler.is_laptop()` treats loopback (`127.0.0.1`, `::1`) as the laptop and everything else as a guest. The same path can serve different pages: `/` is `guest.html` for phones and `check.html` on the laptop. Route tables: `GUEST_FILES`, `LAPTOP_FILES`, `VENDOR_FILES`. Laptop-only APIs: `/api/net`, `/api/review`, `POST /api/open-folder`, `POST /api/open-hotspot-settings`.
- **Networking.** `local_ipv4s()` collects private IPv4s (socket tricks plus `ipconfig`/`ip`/`ifconfig`) and ranks them. Windows Mobile Hotspot `192.168.137.1` ranks first, then phone-hotspot ranges, then LAN. `network_mode()` labels the result. `start_server()` binds `0.0.0.0` on the first free port from `port` to `port+5`.

## Web pages (`web/`)

Plain HTML with inline CSS and inline vanilla JS (ES5-style IIFE, `fetch` and Promises, no framework, no build). Pages are served with `Cache-Control: no-store`.

- `guest.html` is the phone flow in three steps: name, event and note → pick files (max 50, consent box) → send. It builds a stable upload id from an FNV hash of guest|name|size|lastModified, so a re-send resumes. It retries with backoff and remembers the guest name in `localStorage` (`chg-guest`).
- `share.html` is the TV screen with two QR codes: one for joining the Wi-Fi (from `wifi_name`/`wifi_password`) and one for the guest URL.
- `check.html` is the laptop test page. It shows network mode and IPs, an arrivals table from `/api/review`, and buttons to open the hotspot settings and the folder.
- Palette tokens are defined on `:root`: `--ink #121730`, `--dusk #242C52`, `--marigold #F2A93B`, `--sindoor #C4402B`, `--shell #F7F1E6`. Headings use a Georgia serif. Touch targets are at least 44 px. Keep this look when adding pages.
- Guest-facing copy is short and plain for non-technical guests (for example the "no internet" tips in the help sheet).

## Tests (`tests/test_server.py`)

The tests start a real server on port 18765 or higher with a temp data folder and drive it with `http.client`. To simulate a phone they monkeypatch `app.Handler.is_laptop` (via `as_guest()`), and `tearDown` restores it. One test asserts that the guest page contains the exact text `Who’s sending?` (curly apostrophe), and another asserts that the check page contains `Phone test`. Update those tests if that copy changes. New server behaviour should come with a test in the same style.

## Gotchas

- `config.json` holds the real Wi-Fi name and password, so it is git-ignored. `config.example.json` is the committed template. Without `config.json` the app falls back to `DEFAULT_CONFIG`. `/api/net` (laptop-only) returns the password for the QR code, and `/api/info` (guest) must never include it. A test checks this.
- `Handler.app` is a class attribute set by `start_server()`, so there is one app per process.
- Abandoned uploads leave `.part` files in `_review/.incoming/` and entries in `Store.locks` and `Store.started`. Nothing cleans them up yet.
- The duplicate check happens in `finish()` under the per-upload lock, not a global one. The same file sent at the same moment under two different upload ids could be saved twice.
- `share.html` has the same `<title>` as `guest.html` ("Send photos · Chhobighor").
- Windows Firewall must allow inbound TCP on the port. README gives the `netsh` rule.
