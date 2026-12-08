# CLAUDE.md

Chhobighor (ছবিঘর, "picture house") is an offline wedding photo wall. A laptop runs a small web server. Guests' phones join the same Wi-Fi with no internet, scan a QR code on the TV, and upload full-quality photos and videos. The laptop is the hub for collecting, reviewing, displaying and managing everything.

**Current state: `VERSION = "0.11.0"`.** All five planned stages are built, plus laptop import (`/import`) and the offline/auto-open network card. Built:
- guest uploads (stage 1);
- review/approve, the event-filed library and the TV wall (stage 2);
- the Library screen with capture times, moments, favourites, event fixes and album export (stage 3);
- the guest gallery with browser-made previews and zip download (stage 4);
- first-run setup and Settings, wall frames and wall collages (stage 5);
- after the stages: USB backup, configurable data/backup folders (0.10), then wall music and per-video sound, mute, a lazy-loading Library, background folder import and the shared laptop UI kit `web/ui.js`/`ui.css` (0.11);
- roadmap 1.1–1.5 (`docs/ROADMAP.md`) and 2.0's album pages (`/album`).

There is no PRD in the repo. The user approved this staged plan on 2026-11-27, one PR per stage, and all five stages are now built. Next is a real-device rehearsal; bump to 1.0.0 after it. For reference, the plan's final stage was:
- Stage 5: collages, frames and a first-run setup wizard.

## Commands

```
python chhobighor.py                       # start; opens http://localhost:8080/ in the browser
python chhobighor.py --port 8090 --folder D:\path --no-browser --verbose --config other.json
python -m unittest discover -s tests -v    # all tests (115, about 30 s; PageScriptTest needs Node.js, else skipped)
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
- **Fully offline.** Web pages must not load anything from a CDN or Google Fonts. Vendor code is copied into `web/vendor/` (`qrcode.js`, MIT, Kazuhiko Arase; `face/`, the Find me model, MIT + Apache-2.0).
- **Phones are untrusted.** A guest may reach only:
  - the send page, `/welcome`, `/api/info`, `/api/upload`, `/api/upload/status`, `POST /api/welcome`, `/i18n.js`, `/device.js`, and the vendor and favicon files;
  - hearts: `POST /api/gallery/like` (JSON `{id, on}`), only on items `gallery_visible()` and only with a phone id;
  - "My photos": `/mine`, `/api/mine` and `/mine/<sha>/thumb`, which only ever answer with the asking phone's own items (see My photos below);
  - "Find me" (only while `face_search` is on, and only with a phone id): `POST /api/selfie` (`image/jpeg` ≤ `SELFIE_MAX`), `POST /api/selfie/forget`, `POST /api/mine/notme {id}`, and `/mine/<sha>/photo[?dl=1]` plus `/mine/<sha>/thumb` for that phone's own matches (`Store.found()`: approved photos not marked `nofind`);
  - the gallery: `/gallery`, `/api/gallery`, `/g/<sha>[/thumb]`, `/g/zip` and `/g/cover.jpg`. Every gallery route re-checks `Store.gallery_visible()` against the current mode (the cover: `Store.cover()`).

  Everything else is laptop-only. Guests never get notes, devices, user agents, paths or non-approved items.

  The optional camera FTP receiver (off by default) listens on its own port; it needs the Settings user and password, only takes uploads, and locks an address out after `FTP_LOGIN_TRIES` wrong passwords.
- **Python 3.10+** (README requirement). The dev machine has 3.12.

## Architecture (all in `chhobighor.py`)

- **Paths.** `RES_DIR` holds bundled files (`web/`). `HOME_DIR` holds user files (`config.json`, data folder). They differ only in a PyInstaller build (`sys.frozen`, `_MEIPASS`). Keep that split when adding resources.
- **Config.** `load_config()` merges `config.json` over `DEFAULT_CONFIG`. Keys: `couple`, `events`, `wifi_name`, `wifi_password`, `port`, `folder`, `max_file_mb`, `wall_photo_seconds`, `wall_video_max_seconds`, `moment_gap_minutes`, `guest_gallery` (the starting mode only), `gallery_zip_max_mb`, `wall_frame`, `wall_collage_every`, `wall_captions`, `backup_folder`, and the sound keys `music_folder`, `wall_sound`, `music_volume`, `video_volume` (0–100), `music_shuffle`, `guest_language` (`LANGUAGES`: `en`/`bn`/`hi`, sent to phones as `language` in `/api/info`), and the gallery's `event_date` (`YYYY-MM-DD` from 2000 to 2100, or `""`) and `gallery_theme` (`GALLERY_THEMES`: `ivory`/`light`/`dark`), both sent in `/api/gallery` as `date` and `theme`, open or closed, and `album_target` (an `INT_RANGES` key, 0–1000, 0 = off; sent in `/api/library/sections`), plus the camera receiver's `ftp_*` keys (see Camera FTP receiver). A relative `folder` resolves against `HOME_DIR`. `FOLDER_KEYS` (`backup_folder`, `music_folder`) are resolved and checked on save: the backup folder with `folder_problem()` (created, writable, not the data folder), the music folder with `music_folder_problem()` (any existing folder, even read-only or a drive root; created if missing).
- **Music** (laptop only). `list_music(folder)` walks the music folder for `MUSIC_EXT` files (skipping dot and `$` folders) and returns `(id, title, path)`, the id being a SHA-1 of the relative path (16 hex), so it's stable. `music_tracks(app)` caches it for 20 s (`?fresh=1` re-lists). `GET /api/music` → `{folder, tracks:[{id,title,url}]}`; `GET /music/<id>` (`MUSIC_RE`) streams via `send_media(cache=False)`. Songs are looked up by id from the cache, never by a path from the page. `/api/wall` also sends `sound`, `music_volume`, `video_volume`, `music_shuffle` and `music_folder` (a bool).
- **Per-video sound.** The sidecar key `audio` is `"music"` (stay muted, the playlist carries on) or absent (= `"own"`, the default: the wall ducks the music and plays the video's sound). `Store.update(..., audio=)` and `POST /api/items/update {audio: own|music}`; `public()` and `WALL_FIELDS` carry `audio`.
- **Folder picker.** `POST /api/pick-folder {title, start}` calls `app["pick_folder"]` = `pick_folder()`, which opens the laptop's own dialog (PowerShell WinForms `FolderBrowserDialog` with `-STA`, or `osascript` on a Mac) and returns `{folder}` (`""` if cancelled), 501 elsewhere. It blocks that request thread until the person chooses. Tests replace `app["pick_folder"]`; never call the real one in tests.
- **Setup / Settings** (`/setup`, `web/setup.html`):
  - `GET /api/config` returns the `EDITABLE` keys, `FRAMES`, `INT_RANGES`, port, folder, config path, `first_run` and `custom_frame`.
  - `POST /api/config` takes a partial update, checked by `validate_config()`. Unknown keys, port and folder are rejected. The Wi-Fi password must be empty or 8–63 characters; the Wi-Fi name ≤ 32 UTF-8 bytes; at most 12 events, with no case-insensitive duplicates; integers within `INT_RANGES`, and bools rejected.
  - `save_config()` merges the update into the existing `config.json`, keeping hand-added keys; the first save writes every `DEFAULT_CONFIG` key. It then updates the live `app["config"]` dict under `app["lock"]`, so changes apply without a restart, and updates `store.max_bytes`.
  - `start_server(..., config_path=)`: if that file doesn't exist, `app["first_run"]` is set and the laptop's `/` returns 302 to `/setup` until the first save. Without a `config_path` (the old test style), saving returns 500.
- **Custom frame.** `POST /api/frame` (an `image/png` of at most 10 MB with the PNG signature) is saved to `<data>/frame.png`; `POST /api/frame/remove` deletes it; laptop-only `GET /frame.png` serves it as `no-store`. `/api/wall` returns `frame` (it falls back to `none` when `custom` has no PNG), `frame_version` (mtime, used to bust the cache) and `collage_every`.
- **Runtime settings.** `<data>/settings.json` holds `guest_gallery` (`off` / `favourites` / `all`, see `GALLERY_MODES`), written by `Store.set_gallery()` via `POST /api/settings` (laptop, JSON), and `gallery_cover`. When present it overrides the config value, so the switch survives restarts. Tests reset the mode to `off` in `tearDown`.
- **Gallery cover.**
  - **Setting it.** The Library lightbox's **Set as gallery cover** (`#lbCover`, photos only) draws the photo on a canvas at up to 1600 px (JPEG 0.85) and posts it to `POST /api/gallery/cover` (`image/jpeg`, ≤ `COVER_MAX` 3 MB, `X-Item-Id: <sha>`). `Store.set_cover()` refuses an unknown item (404), and a video or an unapproved item (409). It writes `<data>/cover.jpg` and stores `gallery_cover` in settings.json. `POST /api/gallery/cover/remove` clears both.
  - **Who sees it.** `Store.cover()` returns the sha only while the item is approved, the gallery is open and the file exists (`open_only=False` skips the gallery check; `/api/library/sections` sends that as `cover_ok`). `/api/gallery` then sends `cover: "/g/cover.jpg?v=<sha12>"`, and guests get the file `no-store`. A photo taken off the wall hides the cover without clearing the choice.
- **`Store`.** Owns the data folder. On disk the folder is the source of truth; there is no database.
  - Every item is a media file plus a `<file>.json` sidecar. **An item's id is its SHA-256.** Its status (`review` / `approved` / `rejected`, see `STATUSES`) is **the folder it sits in**:
    - `_review/` (top level only) holds new uploads, named `YYYYMMDD-HHMMSS_<guest>_<safe original name>`.
    - `library/<event>/` holds approved items. `folder_name()` turns the guest-supplied event into a safe folder name (`Unsorted` if empty).
    - `_rejected/` holds rejected items.
  - Sidecar fields: guest, event, note, size, sha256, received_at, `taken_at`, `taken_source`, seconds, mb_per_s, device, user_agent, status, plus `favourite` and `approved_at`/`rejected_at`/`review_at` after moves, and for measured photos `sharp`, `dhash`, `colors` (see Smart review), and `owners` (SHA-256 of the sending phones' ids, see My photos).
  - **Capture time.** `best_taken_at()` picks the first available source, recorded in `taken_source`:
    1. `capture_time()`: JPEG EXIF DateTimeOriginal via `jpeg_taken_at`/`_exif_datetime`, or MP4/MOV `moov/mvhd` creation_time via `mp4_taken_at`, converted UTC → local (`file`);
    2. a timestamped file name, `name_time()` (`name`);
    3. the phone's `File.lastModified`, sent as the `X-File-Modified` upload header (`phone`);
    4. WhatsApp's day-only `IMG-YYYYMMDD-WA` name, as noon (`name-day`);
    5. `received_at` (`received`).

    Dates outside 2005..now+2 days are ignored. Sidecars from before stage 3 get `taken_at` computed in memory by `scan()`; it is persisted the next time the sidecar is written. WhatsApp zeroes the MP4 creation_time, so expect name or phone dates for forwarded media.
  - `update(ids, favourite=, event=)` edits sidecars. An event change on an approved item refiles it into `library/<event>/` through `_relocate()`, the same crash-safe path that `move()` uses. A favourite alone never moves a file.
  - `group_moments(items, gap)` groups items by event, then splits them on time gaps. It is pure, so test it directly.
  - `export(ids, name, couple)` copies items, outside the lock, into `albums/<folder_name(name)>[-N]/` as `NNN_<taken>_<guest>.<ext>` in taken order, and writes `index.html` with `write_album_index()` (everything `html.escape`d, relative links). The copying is in `_copy_into()`. `per_guest=True` groups by sender name (case and spaces ignored, labelled with the spelling used most, "No name" last) into `folder_name(guest)[-N]/` subfolders, each with its own copies and `index.html`. The album's `index.html` is then `write_guest_list()`, cards linking `quote(sub)/index.html`. `albums/` is not scanned, so exported copies never become items.
  - `Store.items` (sha → `{"meta", "path"}`) is an in-memory index built by `scan()` at startup. The folder overrides the sidecar's `status`. Everything that touches `items` or moves files holds `Store.lock`.
  - `move(ids, to)` writes the new sidecar, then `os.replace`s the media, then deletes the old sidecar, so a crash never loses an item. `reserve_path()` claims names with `O_EXCL`, so concurrent saves never overwrite each other. `replace_retry()` retries renames, because Windows briefly locks files that are being read.
  - `_review/.incoming/<uploadId>.part` holds in-progress uploads. De-duplication is by SHA-256 across every folder: `finish()` checks and claims the hash (`pending`) under the global lock.
- **Previews.** The stdlib can't decode images, so `web/thumbs.js`, loaded by `review.html` and `library.html`, does the work in the laptop browser:
  - `GET /api/thumbs/missing` returns up to 4 items, approved first. Each is leased to the caller for `THUMB_LEASE_SECONDS`, so several open pages split the work. Note that this GET has a side effect.
  - The page draws each item on a canvas (short edge 480 px, JPEG 0.8; a video frame about 1 s in).
  - It posts the result to `POST /api/thumbs/<sha>` (`Content-Type: image/jpeg`, ≤ 1.5 MB, must start with FFD8), or reports `/api/thumbs/<sha>/failed`. Failures are kept in memory and never retried (for example HEIC on Windows).
  - Previews are stored in `<data>/.thumbs/<sha>.jpg`; `Store.thumbs` is the set of shas that have one, and `public()` exposes `thumb`.
  - Laptop pages use `/thumb/<sha>`, guests `/g/<sha>/thumb`.
  - A timeout (`TIMEOUT`, 20 s: a busy or background tab) is **not** reported as failed. The lease just runs out and the item is retried. Only real decode errors are reported.
- **Guest hearts** (1.3).
  - **Storing.** `Store.likes` (sha → set of phone hashes, the same `device_owner()` as My photos) is loaded from and written to `<data>/likes.json` on every change, under the lock, with `changed()`.
  - **Liking.** `Store.like(sha, owner, on, ip)` returns `(liked, count)`, `None` (not visible, or no id; the route answers 404/400) or `"busy"` (429). The limit is `LIKES_PER_MINUTE` per phone and `LIKES_PER_MINUTE_IP` per address (`like_times`, in memory, counting only real changes), so minting new ids doesn't help.
  - **Where counts appear.** `public()` and `gallery()` carry `likes`. `/api/gallery` adds `liked` (this phone's, via `liked_by()`). `item_sig` includes `likes`, and `/api/library/sections` has `view=loved` (one group, kind `loved`, sorted by likes) and a `loved` count.
  - **Pages.** The gallery viewer has `#vLike` (optimistic, reverted on error, a hint on 429) and tiles show `.mine-heart` for the phone's own hearts. The Library shows `.hearts` badges, the ♥ Most loved view button (hidden until `loved > 0`) and the count in the lightbox.
- **My photos** (1.3).
  - **The phone's id.** `web/device.js` (loaded by `guest.html` and `mine.html`) makes a random 144-bit id once, keeps it in `localStorage` (`chg-device`), mirrors it in the cookie `chg_dev` (so `<img>` requests carry it) and sets `window.CHG_DEVICE`.
  - **Recording it.** `guest.html` sends it as `X-Guest-Token`. `Handler.device_owner()` reads that header, else the cookie (`DEVICE_RE`), and returns its SHA-256. `_add()` stores `owners: [hash]`; laptop imports get none. A duplicate from another phone is added by `Store.add_owner()` (at most `OWNERS_MAX`).
  - **Reading it.** `GET /api/mine` returns `Store.mine(owner)`: `id, kind, ext, state (waiting|wall|hidden), thumb, event, received_at`, plus `counts`. `GET /mine/<sha>/thumb` (`MINE_RE`, `no-store`) needs ownership and a preview. **There is no route to an original.** No id means an empty list.
  - **Pages.** `mine.html` (`/mine`, guest and laptop) shows pills and a grid with a state label on each tile, polling every 15 s. `guest.html` shows the `#mineCard` summary once `/api/mine` has items, and `#mineLink` after sending.
- **Smart review** (1.2). While a photo is on the canvas, `thumbs.js` `measure()` also measures it at 512 px (long edge):
  - **`sharp`:** the Laplacian variance of the 4 sharpest cells of an 8×8 grid, so a sharp face on a soft background isn't blurry.
  - **`dhash`:** a 64-bit dHash, 16 hex digits.
  - **`colors`:** a 4×4 grid of average RGB, 96 hex digits.

  **Transport and storage.** The measurements go out as `X-Sharp`/`X-DHash`/`X-Colors` with the preview. `quality_from()` checks them; garbage is ignored and the preview is still saved. `Store.set_quality()` writes them to the sidecar (setting `sig`, calling `changed()`).

  **Backfill.** Photos that got a preview earlier and lack `colors` are leased by `thumbs_wanted()` (`measure_leases`, after previews) as `{measure: true, url: /thumb/<sha>}`. `thumbs.js` measures the preview and posts `POST /api/quality/<sha>` (`{sharp, dhash, colors}` or `{failed: true}` → `measure_failed`, in memory). Videos are never measured.

  **Thresholds** (calibrated on real photos and blurred or shifted copies; the preview reads about 0.6× of the original):
  - `public()` sets `blurry` when `sharp < BLUR_LIMIT` (40). Sharp photos scored 120+, even from previews; copies blurred by 0.4% of the width scored under 40.
  - Pure `similar_groups(items)` groups photos within `SIMILAR_BITS` (10) dHash bits **and** `SIMILAR_COLORS` (12) mean colour difference, taken within `SIMILAR_SECONDS` (120). A burst measured 2–6 bits and colour ~1; different scenes with a similar layout 3–10 bits but colour 19+.
  - **Complete linkage:** a photo joins a group only if it matches every member (no chaining, because "reject the rest" must never reject a different picture). Groups are capped at `SIMILAR_MAX` (20).
  - Members are ordered sharpest first, and `best` is the first.

  **Cost and API.** It takes about 70 ms for 3,000 photos; `/api/items` caches it per `(store, version, status)` in `app["similar_cache"]` and sends `similar: [{ids, best}]`.
- **Guest gallery.** `Store.gallery()` returns only `id, kind, ext, guest, event, taken_at, size, thumb`. `/g/<sha>` streams with `cache=False` (`no-store`), so closing the gallery takes effect at once; `?dl=1` adds `Content-Disposition` via `download_name()` and `content_disposition()` (RFC 5987). `send_gallery_zip()` streams photos only (no videos), with `ZIP_STORED`, through `_StreamSink`. The sink is unseekable, so zipfile writes data descriptors; with no Content-Length the response ends when the connection closes. It returns 413 above `gallery_zip_max_mb`.
- **Media.** `GET /media/<sha>` (laptop only) streams with HTTP Range support (`send_media`). It reopens the file for each 1 MB block, so a paused video in the browser doesn't hold a Windows file lock that would block a move. Responses are cacheable as immutable, because the URL is the content hash.
- **Review/wall APIs** (laptop only):
  - `GET /api/items?status=` returns items plus `counts`.
  - `POST /api/items/move` takes `{"ids": [...], "to": status}`. It requires `Content-Type: application/json` (the CSRF guard in `read_json`) and returns `moved`/`missing`/`failed`.
  - `GET /api/wall` returns approved items, oldest approval first, plus the timing settings.
  - `GET /api/review` returns all arrivals (any status) for the check page.
  - `GET /api/library` returns approved items plus `moments`, the config `events` and the `albums` names.
  - `POST /api/items/update` takes `{ids, favourite?, event?}`.
  - `POST /api/export` takes `{ids, name, per_guest?}` (a bool) and returns `{name, count, bytes}`, plus `guests` when per guest. The absolute path is never returned.
  - `POST /api/open-folder` takes an optional `{which: review|library|albums, album?}`. `Store.folder_to_open()` resolves it to a known folder, so a path from the page is never trusted.
- **Upload protocol** (`POST /api/upload`). The raw chunk is the request body. Metadata goes in headers: `X-Upload-Id` (matches `ID_RE`), `X-Offset`, `X-File-Size`, `X-File-Name`/`X-Guest-Name`/`X-Guest-Event`/`X-Guest-Note` (URI-encoded), and `X-File-Type`. The client sends 2 MB chunks; the server caps a chunk at `CHUNK_MAX` = 8 MB.
  - A wrong offset returns `409 {"status":"resume","received":n}`, and the client continues from `n`.
  - Other responses: `partial`, `done`, `duplicate`.
  - `GET /api/upload/status?id=` returns the bytes already received.
  - A per-upload lock serialises the chunks of one file.
  - An extension outside `ALLOWED_EXT` is recovered from the MIME type via `TYPE_EXT`, because some Android galleries send names with no extension.
  - `done` and `duplicate` responses include `id` (the SHA-256).
  - **Laptop import.** `X-Import: 1` counts only when `is_laptop()` is true. It raises the size cap from `max_file_mb` to `IMPORT_MAX` (64 GB) and records `source: "import"` and `device: "Imported on the laptop"` in the sidecar. Guest uploads record `source: "guest"`.
  - **Saving.** `finish()` hashes the `.part` and hands it to `Store._add(src, digest, total, info, took)`, the one place a new item is created: check-and-claim the hash, reserve a name, `replace_retry` into place, `best_taken_at`, write the sidecar. `info["dest"] == "approved"` files it straight into `library/<event>/` with `approved_at`; otherwise `_review/`.
- **Background folder import** (`FolderImport`, `app["importer"]`, one at a time). `POST /api/import/start {folder, from, event, use_folders, dest: review|approved}` refuses a missing folder or one inside or containing the data folder; `GET /api/import/status` (`?places=1` adds `import_places()` suggestions: Pictures/Videos/Downloads/Desktop and listed drives, their `DCIM` if present); `POST /api/import/stop`. The thread walks the folder (skipping dot/`$` folders and `System Volume Information`), counts non-media as `skipped`, and calls `Store.add_file(path, info, stop)` per file:
  - it skips files whose SHA-256 is already known, without copying (`seen_files` caches `(path, size, mtime_ns)` → sha, so a re-run doesn't re-hash);
  - otherwise it copies into `_review/.incoming/import-*.part` while hashing (the original is never changed), checking `stop()` every 4 MB, and deletes the part when stopped;
  - `event_for(rel, events, fallback)` picks the deepest folder named like a configured event.
  State (`files`, `bytes`, `added`, `duplicates`, `failed`, `skipped`, `phase`, the last 20 `errors`) is read through `snapshot()`. A data-folder switch is refused while an import runs.
  - **Watch folder** (1.4). `watch: true` (a bool, else 400) keeps the thread going after the first pass. It looks again every `interval` (`WATCH_SECONDS`, 5 s; the `wake` event cuts the wait short on Stop, and `nudge()` lets tests ask for one look). Each look is `_scan()` (scandir, so on Windows the stat comes with the listing: about 90 ms for 5,000 files).
    - A file is copied only when two looks in a row saw the same `(size, mtime_ns)` (so not while still being written); until then it counts in `waiting`.
    - Files dealt with are remembered by relative path and `(size, mtime_ns)` for the run, so they aren't looked at again.
    - A `PermissionError` (still open in the camera app) is retried for `LOCKED_TRIES` looks before it counts as failed; a file deleted mid-look is just dropped.
    - A missing folder (card pulled out) sets `missing` and the watch carries on.
    - State adds `watch`, `from`, `event`, `waiting`, `missing`, `looks`, `looked_at` and `added_at`; `phase` is `watching` between looks.
    - Items record `source: "watch"` and `device: "Watch folder on the laptop"` (one-off imports: `import`).
    - **Surviving a restart.** `start()` saves `{folder, from, event, use_folders, dest}` as `watch` in `<data>/settings.json` (`Store.set_watch()`, checked on load); `stop()` clears it at once. `start_server()` calls `resume_watch(app)`, which restarts it with `resume=True` (a folder that isn't there yet is accepted) and drops the saved watch if `start()` refuses it. Tests set `importer.interval = 3600`, drive looks with `nudge()` and always stop the watch.
- **Find me** (1.5, face search). Off unless `face_search` (in `BOOLS`); `face_match` (`INT_RANGES` 35–60, default 45) is the match distance ×100. Calibrated on the face-api demo photos: a selfie cropped from a photo scored 0.32 against it, and the two closest different people across photos 0.46 and 0.49, so 0.5 would mismatch.
  - **The model** is vendored in `web/vendor/face/` (`FACE_FILES`: `face-api.js` with TF.js bundled, SSD MobileNet v1, 68 landmarks, recognition net; 13.7 MB; MIT plus Apache-2.0 licences beside it). `send_face_file()` serves only those names, laptop only, `max-age=3600`.
  - **`web/faces.js`** (Review and Library, after `thumbs.js`) polls `GET /api/faces/missing` (`{off}` when switched off; else leased work, `FACE_LEASE_SECONDS`): waiting selfies first, then photos (approved first, no videos or rejected). It loads the model only when there is work, reads each photo at 1280 px with SSD (`minConfidence` 0.6), drops faces under 40 px, and posts `POST /api/faces/<sha> {faces: [{b: [x, y, w, h] as 0–1, d}]}` (`d` = 128 float32 little-endian, base64, 684 chars; `descriptor_from()` checks it) or `{failed: true}` on a decode error (timeouts are just retried). For a selfie, the largest face goes to `POST /api/selfie/<sid> {d}` or `{failed: true}` (no face). It idles while the tab is hidden (browsers throttle TF.js there to a crawl).
  - **`FaceIndex`** (`store.faceidx`, own lock): photo faces are appended to `<data>/.faces/faces.jsonl` (one file, so startup reads it at once; 2 ms per file on Windows would be 6 s for 3,000). A selfie waits as `<data>/.selfies/<sid>.jpg` + `.json` (owner) until read, then is deleted either way; `guests.json` keeps per phone hash up to `SELFIES_PER_GUEST` descriptors and the `notme` list. `matches()` caches per phone on `(version, threshold)` over the pure `match_faces()` (`math.dist`, about 10 ms for 9,000 faces). `forget()` (one phone) and `forget_all()` (`POST /api/faces/forget-all`, both folders). Backup never copies `.faces` or `.selfies` (it copies items only).
  - **API**: `/api/mine` adds `find: {on, state: none|waiting|noface|ready, selfies, found}`; `/api/info` has `find_me`; `GET /api/faces/status` (laptop) `{on, photos, read, faces, failed, guests, waiting}`; `GET /api/selfie/<sid>.jpg` (laptop, while waiting); `POST /api/items/update {nofind}`; `/api/library/sections` has `find_me`.
  - **Pages**: `mine.html` `#find` (consent box gates the `capture=user` input; the phone shrinks the selfie to 1024 px JPEG; polls every 3 s while waiting; viewer with Save / Not me); `guest.html` `#findCard` when `find_me`; Settings card 10 (switch, slider, status from `/api/faces/status`, **Delete all face data**); the Library lightbox's `#lbFind` toggles `nofind`.
  - Tests: `FaceMatchTest` (pure) and `test_find_me_flow` with made-up vectors (`face_vec()`, `packed()`); they always switch it off and `forget_all()`.
- **Camera FTP receiver** (1.4, `FtpReceiver`, `app["ftp"]`). A stdlib `socketserver` FTP server for cameras that send each photo over Wi‑Fi. Config keys `ftp_enabled` (in `BOOLS`), `ftp_port` (`INT_RANGES`, 1025–65535; the route refuses the app's own port and 80), and `FTP_TEXT`: `ftp_user` (`FTP_USER_RE`), `ftp_password` (`FTP_PASSWORD_RE`, 6–32 printable ASCII; `POST /api/config` makes one up with `new_ftp_password()` when it is switched on without one), `ftp_from`, `ftp_event` and `ftp_dest` (`approved|review`).
  - **Lifecycle.** `apply()` starts, stops or moves it to match the config; it is called by `start_server()` and after any saved `ftp_*` key, so changes are live. A busy port is reported in `error`. `GET /api/ftp` (laptop) returns `snapshot()` (`running`, `port`, `error`, `clients`, counts `added`/`duplicates`/`skipped`/`failed`, `last_name`/`last_at`/`last_from`) plus `addresses` and `passive_ports`.
  - **Protocol** (`_FtpSession`, one thread per control connection, at most `FTP_SESSIONS_MAX`). USER/PASS (`hmac.compare_digest`; `FTP_LOGIN_TRIES` wrong passwords per address lock it out for `FTP_LOCK_SECONDS`), SYST, FEAT, OPTS UTF8, PWD, CWD/CDUP and MKD (virtual folders: nothing is created), TYPE, MODE, STRU, ALLO, REST 0 only, PASV/EPSV (on `FTP_PASV_PORTS` 2122–2141, falling back to any port; the data connection must come from the camera's address), PORT/EPRT (only back to the camera's own address), STOR, SIZE (files received this session), RNFR/RNTO, empty LIST/NLST/MLSD, DELE only for held files. AUTH/FTPS, RETR and everything else get 5xx.
  - **Receiving.** STOR writes `_review/.incoming/ftp-<random>.part` while hashing; a reset or a `FTP_DATA_SECONDS` stall means a cut-off transfer (426, part deleted, `failed`). A clean end goes through `keep()` → `Store._add()` with `source: "ftp"`, `device: "Camera over Wi-Fi (FTP)"`, the event from `event_for()` on the camera's folder path (else `ftp_event`), and replies 226 only after the item is saved. A name the app doesn't take (RAW, a temporary name) is held (at most `FTP_HELD_MAX` per session) for an RNTO to a photo name, and deleted when the session ends (`skipped`).
  - `Store._add()` takes optional `info["source"]` and `info["device"]` overrides for this.
  - **Tests** drive it with `ftplib` (passive and active mode, rename, RAW, a reset mid-transfer, lockout) on `ftp_port = 0`, and always switch it off again (`ftp_off()`).
- **Access control.** `Handler.is_laptop()` treats loopback (`127.0.0.1`, `::1`) as the laptop and everything else as a guest. The same path can serve different pages: `/` is `guest.html` for phones and `review.html` on the laptop. Route tables: `GUEST_FILES`, `LAPTOP_FILES`, `VENDOR_FILES`. Everything except the guest routes is laptop-only, including `/media/*`. The TV wall is a laptop browser window on the HDMI screen, so it counts as the laptop.
- **Configurable folders.**
  - **Data folder.** `POST /api/data-folder {folder}` → `switch_data_folder()`: `resolve_folder()` (a relative path is relative to `HOME_DIR`), then `folder_problem()`, which refuses a drive root, `SystemRoot`, `WEB_DIR`, a folder inside or containing the backup folder, or a file, and otherwise creates the folder and parents and proves it's writable. It refuses while a backup is running. It then saves the old index, builds a new `Store` (which creates the structure), swaps `app["store"]` and `app["backup"]` under `app["lock"]`, and writes `folder` to config.json (kept as `ChhobighorData` when it's the default). Photos are never moved.
  - **Code that runs per request** reads `app["store"]` and `app["backup"]` per request, so a swap takes effect at once. `app["drives"]` is a lambda over `app["store"].root`. Never cache the store at module level.
  - **Startup fallback.** If `Store(folder)` raises `OSError`, `start_server()` falls back to `fallback_folder` (default: `ChhobighorData` next to the app) and sets `app["folder_warning"]`. Settings and the console show it. Tests pass a temp `fallback_folder`; never let a test fall back onto the real data folder.
  - **Backup folder.** `backup_folder` is a config key in `EDITABLE`. `POST /api/config` resolves it and runs `folder_problem()` (which creates it) before saving. `/api/backup` returns `folder: folder_info(...)`. `/api/backup/start` with exactly that path backs up with `exact=True`, straight into the folder rather than `<drive>/Chhobighor backup/<couple>`.
  - **Recreated when missing.** `Store.ensure_dirs()` recreates `root`, `library`, `_review`, `_review/.incoming`, `_rejected` and `.thumbs`. It runs at startup and before writes: `append`, `finish`, `save_thumb`, `set_gallery`, index and backup records. `_relocate` and export already call `makedirs`.
- **USB backup** (`Backup`, `app["backup"]`).
  - **Choosing a drive.** `list_drives(data_root)` lists Windows drives (ctypes `GetLogicalDrives`/`GetDriveTypeW`, removable or fixed) and Mac/Linux mounts. It never offers the drive holding the data folder. `_drive_bus_external()` asks the volume for its bus (`IOCTL_STORAGE_QUERY_PROPERTY`; USB, SD, MMC and 1394 count as external), because Windows reports internal partitions and USB hard disks alike as fixed. Internal drives are flagged `internal` and warned about in the UI. The API only accepts a path that `app["drives"]()` listed, and tests replace `app["drives"]`.
  - **What a run does.** It mirrors the data layout under `<drive>/Chhobighor backup/<folder_name(couple)>/`. A plan pass sorts each item into: already there (same relative path and size), moved since (found through the manifest `.chhobighor-backup.json`, sha → relative path, then `os.replace` on the drive), or copy. It checks free space against the total to copy first.
  - **Copying.** Media is copied to `.part` and renamed. `_copy()` re-resolves the source once if it moved mid-run. Sidecars are rewritten only when their bytes differ. `README.txt` is added. Previews (`.thumbs`) and `albums/` are skipped.
  - **Progress and record.** `state` (a dict read through `snapshot()`) feeds the Library card, polled every 1 s while running and every 10 s otherwise. `<data>/backup.json` records the last finished run, and `pending()` counts items received since it started.
  - Routes, all laptop-only: `GET /api/backup`, `POST /api/backup/start {drive}`, `POST /api/backup/stop`. The Library has the **Back up to USB** card (`#backup`); Review shows a banner when `pending > 0` and there has been no backup for 60+ minutes.
- **Performance rules.** These were measured with 3,000 items on Windows, so keep them.
  - **Polling and ETags.**
    - `Store.version` goes up through `Store.changed()`, which callers invoke with `Store.lock` held. Call it on every change a page can see: new upload, move, update, preview saved, gallery mode, album export.
    - Settings and frame changes bump `app["config_version"]`.
    - `/api/items`, `/api/library`, `/api/wall`, `/api/review` and `/api/gallery` call `fresh_etag()` before building their lists. They answer `304` to `If-None-Match` and send `Cache-Control: no-cache` plus `ETag`.
    - Pages poll with `fetch(..., {cache: "no-cache"})` and skip parsing and rendering when the `ETag` header equals the last one. A new polled list needs the same treatment.
  - **HTTP/1.1.** `Handler.protocol_version` is `"HTTP/1.1"`, because Chromium ignores ETags on HTTP/1.0 responses. That was verified: under 1.0, browsers never sent `If-None-Match`. It also means:
    - every response needs a `Content-Length`, or `_close_after = True` (as in the gallery zip);
    - every non-GET/HEAD response gets `Connection: close` in `end_headers()`, so an unread body can't poison a kept-alive connection;
    - `Handler.timeout = 30` frees idle connections.
  - **Startup index.** Opening a sidecar costs about 2 ms on Windows (antivirus): 3,000 items took 32 s cold. `<data>/.index.json` (`INDEX_FORMAT`) stores each sidecar's `[mtime_ns, size, meta]`, and `scan()` re-reads only sidecars whose size or mtime differ (0.2 s for 3,000). Every item carries `"sig"`, so any code that writes a sidecar must set `it["sig"] = file_sig(...)`. The index is saved after a scan that read anything, every 30 s when `dirty` (the `_autosave` thread; pass `autosave=False` for throwaway Stores in tests), and on shutdown. A stale or broken index is safe: sigs are re-checked.
  - **Locking.** `move()` and `update()` take `Store.lock` per item and `time.sleep(0)` between items, because Python's lock isn't fair. Approving 500 photos used to stall every request for about 3 s; now requests wait at most around 150 ms. Never hold `Store.lock` across a whole batch of file operations.
  - **Payloads.** `/api/wall` sends only `WALL_FIELDS`. The wall's blurred backdrop uses `/thumb/<id>` when a preview exists (`backdrop()`), never the full photo.
  - **Library loads lazily.** `GET /api/library/sections?view=moments|guests[&fav=1][&event=X]` (ETag'd) returns the layout without records: `groups` (events or guests) of `sections` (moments) with `ids`, a parallel list of 8-hex per-item `sigs` (star, preview, sound, guest, event, time, note), plus `total`, `favourites`, `shown`, `event_counts`, `counts`, `events`, `albums`, `settings`. Records come from `POST /api/items/details {ids}` (≤ `DETAILS_MAX` = 300). `library.html` renders one-element placeholder tiles (`.sk-tile`, CSS pseudo-elements; four-node placeholders made 12k DOM nodes at 3,000 items) and an `IntersectionObserver` (900 px margin) loads them in chunks of 60. A poll forgets cached records whose sig changed and, with an unchanged layout, `patch()` refetches and swaps only those tiles. Selection is by id, so Select all/Select moment loads nothing. Measured at 3,000 items: 60 real tiles, 1 details request and 3.6k DOM nodes on load. `GET /api/library` (full records) is kept for compatibility.
  - **Library rendering.** `library.html` keeps one element per item (`state.tileEls`/`tileSig`, `cachedTile()`). Starring one of 2,600 photos went from a 160 ms freeze to none.
  - **The activity pill** (`ui.js`) polls `/api/import/status` and `GET /api/backup?state=1` (state only, no drive scan) every 5 s, or 1.5 s while something runs, and pauses while the tab is hidden. A watch folder between looks counts as idle: a quiet pill (`data-kind="watch"`, a green dot, amber while the folder is missing) at the 5 s rate, and a backup's pill wins over it.
  - **Network address.** `local_ipv4s()` caches for 5 s; pass `0` to force a fresh lookup (`/api/net?full=1`, `/api/autoopen`).
- **No internet / auto-open (captive portal).**
  - **Internet check.** `internet_status()` runs PowerShell `Get-NetConnectionProfile` (Windows only; `None` elsewhere). This is a local NCSI read with no traffic. The result is cached 20 s and returned by `/api/net` only with `?full=1` (the Network check page).
  - **The DNS trick.** Phones on the Windows Mobile Hotspot resolve names through ICS, which follows the laptop's `hosts` file. `CAPTIVE_HOSTS` (Android, Apple, Samsung, Xiaomi, Huawei, Firefox and GNOME check domains; deliberately not Windows' `msftconnecttest`) are pointed at the hotspot IP.
  - **The hosts block.** It sits between `HOSTS_BEGIN` and `HOSTS_END`. `hosts_with_block`, `hosts_without_block` and `hosts_block_ip` are pure functions and tested. `apply_hosts()` writes the file, keeps `hosts.chhobighor-backup` and runs `ipconfig /flushdns`.
  - **Editing needs admin.** `POST /api/autoopen {on}` (laptop) calls `app["elevate"]` = `elevate_hosts()`, which starts `Start-Process -Verb RunAs` on `chhobighor.py --hosts on --ip X` (or the frozen exe). That shows a UAC prompt on the laptop. Tests replace `app["elevate"]` with a stub; never call the real one in tests. It refuses unless `network_mode` is `laptop-hotspot`.
  - **Port 80.** `start_server(extra_port=80)` adds a best-effort second listener with the same `Handler`; `app["port80"]` is `"ok"`, `"off"` or an error message. `main()` passes `--no-port80` through to skip it.
  - **The captive flow.** A non-laptop request whose `Host` is a name rather than an IP or `localhost` (`foreign_host()`) gets `captive_reply()`:
    - a phone that hasn't been welcomed is sent a 302 to `http://<socket local IP>:<port>/welcome`;
    - once welcomed, it gets `captive_success()`: 204 for `generate_204`, Apple's "Success" HTML, Firefox's `success`.
  - A phone is "welcomed" (`app["welcomed"]`, keyed by client IP, for `WELCOME_HOURS`) when it loads `/` or `/send`, or posts `/api/welcome`. The welcome page alone doesn't count.
  - `do_HEAD` exists only for these checks.
  - `welcome.html` detects Android's system sign-in WebView (`; wv)` in the user agent), which has no file chooser (AOSP CaptivePortalLogin doesn't implement `onShowFileChooser`). It then shows Continue plus "open Chrome" instead of Send. `guest.html` shows a similar note in any Android WebView.
- **Networking.** `local_ipv4s()` collects private IPv4s (socket tricks plus `ipconfig`/`ip`/`ifconfig`) and ranks them. Windows Mobile Hotspot `192.168.137.1` ranks first, then phone-hotspot ranges, then LAN. `network_mode()` labels the result. `start_server()` binds `0.0.0.0` on the first free port from `port` to `port+5`.

## Web pages (`web/`)

Plain HTML with inline CSS and inline vanilla JS (ES5-style IIFE, `fetch` and Promises, no framework, no build). Pages are served with `Cache-Control: no-store`.

- `guest.html` is the phone flow in three steps: name, event and note → pick files (max 50, consent box) → send. It builds a stable upload id from an FNV hash of guest|name|size|lastModified, so a re-send resumes. It retries with backoff and remembers the guest name in `localStorage` (`chg-guest`).
- `review.html` (laptop `/` and `/review`) has three tabs: To review / On the wall / Rejected. It offers event chips, a guest filter, multi-select bulk actions, per-tile quick actions, a lightbox (keys A/R/U/←/→/Esc) and an Undo toast. It polls every 3 s and renders keyed tiles, so polling never resets scroll or selection. Smart review adds the **Looks blurry · N** and **Similar · N groups** chips (`state.view`) and tile flags (Blurry / Sharpest of N / N similar, part of `tileSig`). In the Similar view, `groupHead()` puts a full-width header before each group, with **Keep the sharpest, reject N** (the normal `move()`, so Undo works). `render()` places a mixed list of headers and tiles. Videos are not embedded in the grid, so browser media connections don't pile up; they play only in the lightbox, which releases the `src` on close.
- `wall.html` is the TV slideshow: crossfading slides with a blurred backdrop, a guest/event/note caption, and a corner QR. It shows newly approved items next and otherwise loops. It polls every 3 s, and a slide taken off the wall is removed at once. Items the browser can't decode (HEIC, some HEVC) are skipped. With nothing approved it shows an idle screen with both QR codes. Keys: Space, ←/→, F, Q, M.
  - **Sound.** One `<audio id="music">` plays the `/api/music` playlist (shuffled per round, never the same song twice in a row; re-listed every 60 s). `soundUpdate()` runs on every slide change, poll, mute and pause: a video whose `audio` isn't `"music"` is unmuted at `video_volume` and the music fades (`fadeTo`) and pauses; under photos, collages and `"music"` videos the music fades back to `music_volume`. A change of `audio` for the video on screen applies at the next poll. M and the top-right `#soundBtn` mute everything; the choice is kept in `localStorage` `chg-wall-muted`. When the browser refuses sound (`NotAllowedError`, no click yet), `#soundHint` asks for a click and the first click or key retries. `wall_sound: false` hides the button and keeps everything silent. Videos always start muted (so autoplay works) and are unmuted by `soundUpdate()`; a retiring slide's video is muted at once.
  - **Never crop; always responsive.** A test checks that `wall.html` has no `object-fit: cover` and no zoom past 1.0.
    - Wall sizes use `vmin`.
    - The photo window is the body CSS vars `--fx-t/r/b/l`. Classic sets them in CSS; custom sets them from `placeFrameWindow()`. The `#winProbe` element measures the window.
    - **Single photo or video:** `fitSingle()` sets `token.layout`, which fits the media inside the window (contain) and, if it would sit under `.cap` or `#corner`, moves it to the larger of "above them" or "between them".
    - **Polaroid:** `card()` sizes the card from `--ar` in CSS and shrinks `--k` while it overlaps the QR card.
    - **Collage:** `packLayout()` (in `web/layout.js`, `window.ChgLayout`, shared with `/album`; the wall keeps `window.__packLayout`) tries every ordered split into rows and into columns, keeps exact aspect ratios, and picks the largest total photo area. It is fuzz-checked in a browser (2,000 cases: no overlap, inside the box, exact aspect). Cells are absolutely positioned; the Polaroid padding is `--pad`.
    - **Custom frame:** the PNG uses `object-fit: contain` (never stretched). Its transparent window is found by scanning alpha out from the centre (`$("customFrame").onload`).
    - `token.layout()` runs when the slide is attached, on `resize`, when the QR card is toggled (Q) and when a frame loads. `--cap-room` keeps space under collages for the caption and QR card.
  - **Frames.** Body classes `frame-<name>` and `framed`:
    - `classic` is a fixed `#fxClassic` overlay (mat, border, four corner ornaments copied from the top-left SVG, couple ribbon);
    - `custom` is `#fxCustom` holding `/frame.png?v=`;
    - `polaroid` changes how slides are built: `card()` sizes a white card to the media's aspect, rotates it ±1.8°, and puts the caption inside the card instead of using `.cap`.
  - **Captions** (`wall_captions`, a bool in `BOOLS`; `/api/wall` sends `captions`). Never invent a name: with no guest name and no note, there is no caption. Polaroid cards keep an empty strip, and collage captions list only the names given. When the setting is off, the `no-captions` body class hides `.cap` and the card text. Guest-facing pages (gallery viewer, album `index.html`) also never show "A guest"; screen-reader labels may.
  - **Collages.** `pickNext()` inserts `collage()` after every `collage_every` single slides; fresh approvals still go first. A collage is 3–4 photos from the anchor's event, taken close together; when no event has 3 photos it mixes events. The slide token carries `members`, and `onWall()` drops the slide as soon as any member is taken off. `collageCaption()` shows the event chip and date only when all members share them. Collages stay on screen 1.6× the photo time and are not added to the ←/→ history.
- `library.html` (`/library`) offers Moments and Guests views, a ★ Favourites filter (its chip shows the favourites count, or "36 / 40" against `album_target`, green when exact and amber when over; `summary()` says how many to go), event chips, multi-select with a sticky action bar (star, move to event, export, take off wall), "Select moment", a lightbox (S/←/→/Esc), an export `<dialog>` and an albums strip with open-folder buttons. It loads lazily (see Performance rules), polls every 5 s (paused while the export dialog is open), and keeps the lightbox on the same item across polls. The lightbox has the per-video sound switch (`#lbAudio`); video tiles show ♪ when set to `music`. Review's lightbox has the same switch.
- `library.html` also has the **Guest gallery** card: an Off / ★ Favourites only / All approved switch, the gallery URL and its QR, and preview progress fed by the `chg-thumbs` window event from `thumbs.js`.
- `gallery.html` (`/gallery`) is the guests' phone page. Its look is `html.theme-ivory|light|dark` from `/api/gallery` (ivory is the base CSS). With a cover, `header.hero` becomes the picture (`#cover`, `object-fit: cover` is fine here: only the wall must never crop), with the names and the date (`toLocaleDateString(I18N.locale())`) at its foot. `paintHead()` runs even when the photo list is unchanged, so a new date or name shows at the next poll. It has:
  - event chips, a 3/4-column grid (previews first, then full photos), and a "Save all N photos (MB)" zip link;
  - a full-screen viewer with swipe, prev/next, **Save to phone** (`?dl=1`) and an iOS long-press tip. The phone's back button closes the viewer (via `history.pushState`).
  - It polls `/api/gallery` every 20 s.
- `guest.html` shows a Gallery button and a "See the wedding gallery" link after sending when `/api/info` says `gallery: true`.
- `import.html` (`/import`) is the laptop import screen. Files come from a multi-file picker, a `webkitdirectory` folder picker, or drag-and-drop; dropped folders are walked recursively with `webkitGetAsEntry`, and each `File` gets a `chgPath` expando.
  - Non-media and dot-files are left out and counted.
  - It uses the same resumable chunked protocol as guests, with 8 MB chunks, 2 parallel workers and an upload id derived from `import|path|size|lastModified`.
  - `eventFor()` picks the deepest folder name that matches a configured event (case-insensitive), else the chosen event.
  - With **Straight to the library**, ids reported as `done` are moved to `approved` in batches of 20. Duplicates are left where they are, so an earlier rejection is never overridden.
  - **Stop** puts in-flight files back in the queue.
  - "From" is remembered in `localStorage` (`chg-import-from`).
  - That is the **Pick or drop files** mode. The default mode, **A folder on this laptop (in the background)** (`chg-import-mode`), posts `/api/import/start` with a typed, browsed (`/api/pick-folder`) or suggested path and then only watches `/api/import/status`; the page can be closed. **Keep watching this folder** (`#watch`) sends `watch: true`; the progress card then reads "Watching for new photos" with the last look and last new file times, and Stop reads "Stop watching". `<body data-activity-skip="import">` keeps `ui.js`'s pill off this page.
- **`ui.js` / `ui.css`** (laptop-only routes, loaded by review, library, import, setup and check; never by guest pages or the wall): `UI.icon(name)` line icons drawn for the app, `[data-icon]` decoration, `UI.toast(msg, {type: ok|err|info, action, onAction})` (stack of 3, bottom centre; Review's Undo uses it), `UI.busy(button, promise)`, `UI.api(url[, body][, {quiet}])` (JSON; errors become toasts), shimmer placeholders, and the background-work pill with finish toasts. Animations respect `prefers-reduced-motion`. Load `ui.js` before a page's own script.
- `share.html` is the join screen with two QR codes: one for joining the Wi-Fi (from `wifi_name`/`wifi_password`) and one for the guest URL.
- `album.html` (`/album`, laptop only; 2.0) lays the ★ favourite photos (videos and photos the browser can't open are left out) out as album spreads with `ChgLayout.packLayout`, each page on its own (1.5 cm margin, 0.5 cm gap) so nothing crosses the fold and nothing is cropped.
  - **Plan** `{v, size, per, bg, name, spreads: [{pages: [[ids], [ids]], locked}]}`, saved (debounced) with `POST /api/album` to `<data>/album.json` (≤ `ALBUM_PLAN_MAX`) and read by `GET /api/album` (`{plan, couple, album_target}`). On load `sync()` drops ids no longer favourites and appends new ones as new spreads; **Lay out again** / a new photos-per-page (`flow()`) refills unlocked spreads in taken order around locked ones. Click two photos to swap them.
  - **Print**: swaps every `<img>` to `/media/<id>` first, then `window.print()`; `#pageSize` sets `@page{size: 2W cm H cm}` and each `.spread` gets `--pw`/`--ph`, one spread per page (checked with `Page.printToPDF`: 1700.88 × 850.08 pt for 30 × 30 cm).
  - **JPEGs**: `POST /api/album/spreads/start {name}` → `Store.spreads_start()` (folder `albums/<folder_name(name)>/spreads/`, old `spread-NNN.jpg` deleted) returns `album`; each spread is drawn at 300 dpi on a canvas from the originals and posted to `POST /api/album/spread` (`image/jpeg` ≤ `SPREAD_MAX`, `X-Album`, `X-Spread` 1–`SPREADS_MAX`; `Store.save_spread()` refuses an album that wasn't started → 404).
- `print.html` (`/print`, laptop only: it prints the Wi-Fi password) makes printable table cards: **Poster** (1 per A4), **Cards** (2 A5 per A4, cut) and **Table tent** (2 A5 per A4, the top half rotated 180° so it reads upright when folded). Each card has the Wi-Fi QR and the guest-URL QR from `/api/net`, plus three steps. Text: the `card_*` strings in `i18n.js` through `I18N.tIn(lang, key)` (a card can show two languages), in the Settings `guest_language` by default, optionally with English underneath. Sizes are real mm/pt with `@page{size:A4;margin:0}`; on screen it's the same sheet with a shadow, and `.no-print` hides the controls. The page warns when `mode` isn't `laptop-hotspot`, because a router can give the laptop a new address on the day. Choices are kept in `localStorage` (`chg-print`). Linked from `check.html` and Settings card 4. Check layout changes with real PDFs (`Page.printToPDF` over DevTools), including a 60-character couple name and a 63-character password.
- `check.html` is the network check / phone test page. It shows network mode and IPs, an arrivals table from `/api/review`, and buttons to open the hotspot settings and the folder.
- Palette tokens are defined on `:root`: `--ink #121730`, `--dusk #242C52`, `--marigold #F2A93B`, `--sindoor #C4402B`, `--shell #F7F1E6`. Headings use a Georgia serif. Touch targets are at least 44 px. Keep this look when adding pages.
- Guest-facing copy is short and plain for non-technical guests (for example the "no internet" tips in the help sheet).
- **Guest page language** (`web/i18n.js`, served at `/i18n.js` to guests and laptop via `VENDOR_FILES`; loaded by `guest.html`, `welcome.html` and `gallery.html` before their own script). English, Bengali and Hindi; laptop pages stay English.
  - Static text: `data-i18n="key"` (innerHTML), `data-i18n-ph` (placeholder), `data-i18n-aria` (aria-label). **The English is the HTML itself** (captured on first apply), so `S.en` holds only text the scripts build: `I18N.t(key, vars)`, `I18N.n(key, count)` (`key_one`/`key_other`), `I18N.html(el, key, vars)` (vars escaped). Translations may contain markup; never put a guest's text in a string, pass it as a var.
  - Precedence: the guest's own choice (`localStorage` `chg-lang`, set by the `I18N.mount()` buttons) beats the couple's `guest_language` (`I18N.setDefault(info.language)`), which beats English. Each page has a `paint()` that redraws its scripted text and runs on `I18N.onChange`.
  - Adding text to a guest page: tag it or use `I18N.t`, and add the key to **both** `bn` and `hi` with the same `{placeholders}`. `PageScriptTest` fails otherwise, and also fails if any page's inline script doesn't parse (`node --check`).

## Tests (`tests/test_server.py`)

The tests start a real server on port 18765 or higher with a temp data folder and drive it with `http.client`. To simulate a phone they monkeypatch `app.Handler.is_laptop` (via `as_guest()`), and `tearDown` restores it. Some tests assert exact page copy:
- the guest page contains `Who’s sending?` (curly apostrophe);
- `/check` contains `Phone test`;
- `/` and `/review` contain `<title>Review`, `/wall` contains `<title>TV wall`, `/library` contains `<title>Library`, `/album` contains `<title>Album pages`, and `/gallery` contains `<title>Gallery`.

Module-level builders `jpeg_with_exif()` and `mp4_with_creation()` make tiny media with known capture times. `chunk()`/`upload()` accept `event=` and `modified=`, and `post()` sends JSON.

Update those tests if that copy changes. Helpers: `upload()` returns an item's sha, and `move()` posts to `/api/items/move`. New server behaviour should come with a test in the same style.

For a visual check, run a server on a scratch `--folder`, seed it over HTTP, and screenshot it with headless Edge: `msedge --headless=new --screenshot=... --virtual-time-budget=6000 http://localhost:PORT/review`. Use the GPU (no `--disable-gpu`), or the wall's blur renders wrongly. Headless Edge has a minimum viewport width of 496 px: a 390 px screenshot is a crop, not a phone layout, so check phone pages at about 520 px. Loading `/library` in headless Edge with a long virtual-time budget really runs `thumbs.js` and makes previews.

To test page JavaScript that needs real files (the import page), drive headless Edge over the DevTools protocol from PowerShell. Start Edge with `--remote-debugging-port`, read `/json` for the page's WebSocket URL, and connect with `System.Net.WebSockets.ClientWebSocket`. Then:
- `Runtime.evaluate` with `awaitPromise` can build `File`s, assign them to an input via `DataTransfer`, and click buttons;
- `DOM.setFileInputFiles` with a **directory** path on the `webkitdirectory` input gives real `webkitRelativePath` values.

Windows PowerShell 5.1 gotcha: never edit source files with `Get-Content`/`Set-Content`. It reads UTF-8 as ANSI and writes back a BOM, which garbles "ছবিঘর" and "·" (a test caught this once). Use the editor tool, or `[IO.File]::ReadAllText`/`WriteAllText` with `UTF8Encoding($false)`.

CSS gotchas:
- `font: 600 14px/1 inherit` is invalid shorthand and the browser drops the whole declaration. Spell out the font family.
- Any `display:` rule beats the `hidden` attribute. Laptop pages and the gallery therefore carry `[hidden]{display:none!important}`; keep it in new pages.

`/setup` is the setup screen (`<title>Setup`). `FirstRunTest` starts its own server on port 18865. `Handler.app` is a class attribute, so the server started last wins: that works only because unittest runs classes alphabetically and `ServerTest.setUpClass` runs after it. `ServerTest` writes a real `config.json` into its temp folder (including a `hand_added` key, to check that it is preserved).

## Gotchas

- `config.json` holds the real Wi-Fi name and password, so it is git-ignored. `config.example.json` is the committed template. Without `config.json` the app falls back to `DEFAULT_CONFIG`. `/api/net` (laptop-only) returns the password for the QR code, and `/api/info` (guest) must never include it. A test checks this.
- `Handler.app` is a class attribute set by `start_server()`, so there is one app per process.
- Abandoned uploads leave `.part` files in `_review/.incoming/` and entries in `Store.locks` and `Store.started`. Nothing cleans them up yet.
- Files moved by hand in Explorer are picked up on the next start, because the folder decides the status. A file without its `.json` sidecar is ignored, and there is no import yet.
- Previews exist only after a Review or Library page has been open for a while. Until then, grids fall back to full-size images (laptop) or full photos (gallery), and videos show a placeholder.
- `send_file()` forces the types for `.js`, `.svg` and `.html`, because the Windows registry can map `.js` to `text/plain`, which breaks scripts under `nosniff`.
- Windows Firewall must allow inbound TCP on the port. README gives the `netsh` rule.
