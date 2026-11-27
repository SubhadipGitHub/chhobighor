# CLAUDE.md

Chhobighor (ছবিঘর, "picture house") is an offline wedding photo wall. A laptop runs a small web server. Guests' phones join the same Wi-Fi with no internet, scan a QR code on the TV, and upload full-quality photos and videos. The laptop is the hub for collecting, reviewing, displaying and managing everything.

**Current state: stage 2 (`VERSION = "0.2.0"`).** Built: guest uploads (stage 1), plus the review/approve screen, the event-filed library and the TV wall (stage 2). There is no PRD in the repo. The user approved this staged plan (2026-11-27), one PR per stage:
- Stage 3: library browser by event, guest and time; auto-grouping; favourites; album export.
- Stage 4: share back to guests (browse and download approved photos by QR).
- Stage 5: collages, frames and a first-run setup wizard.

## Commands

```
python chhobighor.py                       # start; opens http://localhost:8080/ in the browser
python chhobighor.py --port 8090 --folder D:\path --no-browser --verbose --config other.json
python -m unittest discover -s tests -v    # all tests (22, about 3 s)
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
- **Config.** `load_config()` merges `config.json` over `DEFAULT_CONFIG`. Keys: `couple`, `events`, `wifi_name`, `wifi_password`, `port`, `folder`, `max_file_mb`, `wall_photo_seconds`, `wall_video_max_seconds`. A relative `folder` resolves against `HOME_DIR`.
- **`Store`.** Owns the data folder. On disk the folder is the source of truth; there is no database.
  - Every item is a media file plus a `<file>.json` sidecar. **An item's id is its SHA-256.** Its status (`review` / `approved` / `rejected`, see `STATUSES`) is **the folder it sits in**:
    - `_review/` (top level only) holds new uploads, named `YYYYMMDD-HHMMSS_<guest>_<safe original name>`.
    - `library/<event>/` holds approved items. `folder_name()` turns the guest-supplied event into a safe folder name (`Unsorted` if empty).
    - `_rejected/` holds rejected items.
  - Sidecar fields: guest, event, note, size, sha256, received_at, seconds, mb_per_s, device, user_agent, status, plus `approved_at`/`rejected_at`/`review_at` after moves.
  - `Store.items` (sha → `{"meta", "path"}`) is an in-memory index built by `scan()` at startup. The folder overrides the sidecar's `status`. Everything that touches `items` or moves files holds `Store.lock`.
  - `move(ids, to)` writes the new sidecar, then `os.replace`s the media, then deletes the old sidecar, so a crash never loses an item. `reserve_path()` claims names with `O_EXCL`, so concurrent saves never overwrite each other. `replace_retry()` retries renames, because Windows briefly locks files that are being read.
  - `_review/.incoming/<uploadId>.part` holds in-progress uploads. De-duplication is by SHA-256 across every folder: `finish()` checks and claims the hash (`pending`) under the global lock.
- **Media.** `GET /media/<sha>` (laptop only) streams with HTTP Range support (`send_media`). It reopens the file for each 1 MB block, so a paused video in the browser doesn't hold a Windows file lock that would block a move. Responses are cacheable as immutable, because the URL is the content hash.
- **Review/wall APIs** (laptop only):
  - `GET /api/items?status=` returns items plus `counts`.
  - `POST /api/items/move` takes `{"ids": [...], "to": status}`. It requires `Content-Type: application/json` (the CSRF guard in `read_json`) and returns `moved`/`missing`/`failed`.
  - `GET /api/wall` returns approved items, oldest approval first, plus the timing settings.
  - `GET /api/review` returns all arrivals (any status) for the check page.
- **Upload protocol** (`POST /api/upload`). The raw chunk is the request body. Metadata goes in headers: `X-Upload-Id` (matches `ID_RE`), `X-Offset`, `X-File-Size`, `X-File-Name`/`X-Guest-Name`/`X-Guest-Event`/`X-Guest-Note` (URI-encoded), and `X-File-Type`. The client sends 2 MB chunks; the server caps a chunk at `CHUNK_MAX` = 8 MB.
  - A wrong offset returns `409 {"status":"resume","received":n}`, and the client continues from `n`.
  - Other responses: `partial`, `done`, `duplicate`.
  - `GET /api/upload/status?id=` returns the bytes already received.
  - A per-upload lock serialises the chunks of one file.
  - An extension outside `ALLOWED_EXT` is recovered from the MIME type via `TYPE_EXT`, because some Android galleries send names with no extension.
- **Access control.** `Handler.is_laptop()` treats loopback (`127.0.0.1`, `::1`) as the laptop and everything else as a guest. The same path can serve different pages: `/` is `guest.html` for phones and `review.html` on the laptop. Route tables: `GUEST_FILES`, `LAPTOP_FILES`, `VENDOR_FILES`. Everything except the guest routes is laptop-only, including `/media/*`. The TV wall is a laptop browser window on the HDMI screen, so it counts as the laptop.
- **Networking.** `local_ipv4s()` collects private IPv4s (socket tricks plus `ipconfig`/`ip`/`ifconfig`) and ranks them. Windows Mobile Hotspot `192.168.137.1` ranks first, then phone-hotspot ranges, then LAN. `network_mode()` labels the result. `start_server()` binds `0.0.0.0` on the first free port from `port` to `port+5`.

## Web pages (`web/`)

Plain HTML with inline CSS and inline vanilla JS (ES5-style IIFE, `fetch` and Promises, no framework, no build). Pages are served with `Cache-Control: no-store`.

- `guest.html` is the phone flow in three steps: name, event and note → pick files (max 50, consent box) → send. It builds a stable upload id from an FNV hash of guest|name|size|lastModified, so a re-send resumes. It retries with backoff and remembers the guest name in `localStorage` (`chg-guest`).
- `review.html` (laptop `/` and `/review`) has three tabs: To review / On the wall / Rejected. It offers event chips, a guest filter, multi-select bulk actions, per-tile quick actions, a lightbox (keys A/R/U/←/→/Esc) and an Undo toast. It polls every 3 s and renders keyed tiles, so polling never resets scroll or selection. Videos are not embedded in the grid, so browser media connections don't pile up; they play only in the lightbox, which releases the `src` on close.
- `wall.html` is the TV slideshow: crossfading slides with a blurred backdrop, a guest/event/note caption, and a corner QR. It shows newly approved items next and otherwise loops. It polls every 3 s, and a slide taken off the wall is removed at once. Items the browser can't decode (HEIC, some HEVC) are skipped. With nothing approved it shows an idle screen with both QR codes. Keys: Space, ←/→, F, Q.
- `share.html` is the join screen with two QR codes: one for joining the Wi-Fi (from `wifi_name`/`wifi_password`) and one for the guest URL.
- `check.html` is the network check / phone test page. It shows network mode and IPs, an arrivals table from `/api/review`, and buttons to open the hotspot settings and the folder.
- Palette tokens are defined on `:root`: `--ink #121730`, `--dusk #242C52`, `--marigold #F2A93B`, `--sindoor #C4402B`, `--shell #F7F1E6`. Headings use a Georgia serif. Touch targets are at least 44 px. Keep this look when adding pages.
- Guest-facing copy is short and plain for non-technical guests (for example the "no internet" tips in the help sheet).

## Tests (`tests/test_server.py`)

The tests start a real server on port 18765 or higher with a temp data folder and drive it with `http.client`. To simulate a phone they monkeypatch `app.Handler.is_laptop` (via `as_guest()`), and `tearDown` restores it. Some tests assert exact page copy:
- the guest page contains `Who’s sending?` (curly apostrophe);
- `/check` contains `Phone test`;
- `/` and `/review` contain `<title>Review`, and `/wall` contains `<title>TV wall`.

Update those tests if that copy changes. Helpers: `upload()` returns an item's sha, and `move()` posts to `/api/items/move`. New server behaviour should come with a test in the same style.

For a visual check, run a server on a scratch `--folder`, seed it over HTTP, and screenshot it with headless Edge: `msedge --headless=new --screenshot=... --virtual-time-budget=6000 http://localhost:PORT/review`. Use the GPU (no `--disable-gpu`), or the wall's blur renders wrongly.

## Gotchas

- `config.json` holds the real Wi-Fi name and password, so it is git-ignored. `config.example.json` is the committed template. Without `config.json` the app falls back to `DEFAULT_CONFIG`. `/api/net` (laptop-only) returns the password for the QR code, and `/api/info` (guest) must never include it. A test checks this.
- `Handler.app` is a class attribute set by `start_server()`, so there is one app per process.
- Abandoned uploads leave `.part` files in `_review/.incoming/` and entries in `Store.locks` and `Store.started`. Nothing cleans them up yet.
- Files moved by hand in Explorer are picked up on the next start, because the folder decides the status. A file without its `.json` sidecar is ignored, and there is no import yet.
- The review grid loads full-size images lazily; there are no server-side thumbnails, because the stdlib can't decode JPEG. Watch performance with thousands of photos.
- Windows Firewall must allow inbound TCP on the port. README gives the `netsh` rule.
