# Roadmap

What comes after 1.0, and where the ideas came from. Written on 2026-12-08, after a review of [Samaro's "How it works"](https://samaro.ai/how-it-works).

Each item becomes its own `feat/` PR, in order. Sizes: **S** is about a day, **M** a few days, **L** a week or more. Names marked *(new)* are proposals; everything else already exists in 0.11 (PR #13).

## Ground rules that every item must keep

- **Python standard library only.** No pip dependencies in `chhobighor.py`.
- **Fully offline.** Any third-party browser code is vendored into `web/vendor/` with its licence, and nothing is fetched at runtime.
- **Phones are untrusted.** Every new guest route is added to the guest list in CLAUDE.md, re-checks what the guest may see, and comes with a test that a guest can't see more.
- **The folder is the database.** New per-item data goes in the sidecar (setting `sig` and calling `changed()`) or in a `<data>/.something/` folder; there is no database.

## Samaro compared with Chhobighor

Samaro is a cloud service for photographers: it runs from the QR at the door to the printed album and the next booking. Chhobighor is an offline photo wall owned by the couple. We take what survives that difference.

| Samaro | Chhobighor today | Verdict |
|---|---|---|
| Event setup, sub-events, branding | `/setup`, `events`, wall frames | **Adopt the gaps:** event date, gallery cover, gallery theme (1.1) |
| QR at the venue | `share.html` (Wi-Fi and URL QRs) | **Adopt:** printable table cards (1.1) |
| "Read in your language" | English only | **Adopt:** a guest page language in Settings, English / বাংলা / हिन्दी (1.1) |
| AI culling (blur, duplicates) | Manual review | **Adapt:** sharpness score and near-duplicate hash, computed in the browser (1.2) |
| Privacy mode, WhatsApp delivery | Gallery off / favourites / all | **Adapt:** "My photos" per phone, and one exported album per guest (1.3) |
| Client favourite lists | The couple's ★ | **Adopt:** an album pick target (1.1) and guest hearts (1.3) |
| Camera2Cloud (FTP from the camera) | One-off folder import | **Adapt:** a watch folder, then a small FTP receiver (1.4) |
| Find your photos with a selfie | — | **Adopt:** face search done entirely on the laptop (1.5) |
| Album Studio | Export to a folder with `index.html` | **Adapt:** printable spreads (2.0) |
| Reels for each guest | — | **Adapt:** a highlight reel recorded in the laptop browser (2.0) |
| AI tone editing, blink detection, watermarks, own domain, paid gallery extensions, CRM, bookings, print ordering | — | **Drop:** they need the cloud or serve a photographer's business |

## 1.0: rehearsal

Merge 0.11 (#13), run the real-device rehearsal (see README, "Before the wedding"), fix what it finds, and bump `VERSION` to 1.0.0.

**Done differently:** `VERSION` became 1.0.0 on 2026-12-09, at the couple's request, once every roadmap item below was built and the guest pages passed on emulated iPhones and Android phones. The rehearsal on real devices is still to do.

## 1.1: quick wins

1. **Guest page language** (M) — **done** (`feat/guest-language`)
   - **Settings.** A preferences section in `web/setup.html` gets a "Guest page language" choice: English / বাংলা / हिन्दी. It is stored in config key `guest_language` *(new)*, which is `en`, `bn` or `hi` (default `en`), added to `EDITABLE`, checked in `validate_config()` and applied live by `save_config()`.
   - **Guest pages.** `/api/info` returns `language`. `guest.html`, `welcome.html` and `gallery.html` take their strings from `web/i18n.js` *(new)*, which is added to `GUEST_FILES`.
   - **Guest override.** Each guest page has a small language switch. The guest's choice is saved in `localStorage` as `chg-lang` and beats the Settings default.
   - **Not in scope.** Laptop screens stay in English.
   - **Tests.** English stays the default, so the copy tests (`Who’s sending?`) still pass. Add tests for the key and for `/api/info`. A native speaker checks the translations before release.
2. **Printable table cards** (S) — **done** (`feat/print-cards`). A laptop page, `/print` *(new)*, reuses `share.html` and `web/vendor/qrcode.js`:
   - A4 poster, A5 card and folded tent card, laid out with `@media print`;
   - both QR codes, the couple's names, and three short steps in the guest page language.
3. **Gallery cover, date and theme** (S–M) — **done** (`feat/gallery-cover-theme`)
   - New config keys `event_date` *(new)* and `gallery_theme` *(new)*: `ivory`, `light` or `dark`.
   - A "Set as gallery cover" action in the Library lightbox stores the cover's id in `settings.json`, as `Store.set_gallery()` does for the mode.
   - `Store.gallery()` sends the cover only while that item is approved.
4. **Album pick target** (S) — **done** (`feat/album-pick-target`). Config key `album_target` *(new)*. The Library ★ filter shows "36 / 40 picked".

## 1.2: smart review (offline culling) — **done** (`feat/smart-review`)

5. **Sharpness and near-duplicate hash** (M). `web/thumbs.js` already draws every photo onto a canvas, so it can also compute:
   - a 64-bit dHash (from a 9×8 greyscale grid);
   - the variance of the Laplacian on about 256 px of greyscale.

   **Storing them.** Both travel as headers on the existing `POST /api/thumbs/<sha>` and are stored in the sidecar as `sharp` and `dhash`. Set `it["sig"]` and call `changed()`, as every sidecar write must.

   **Backfill.** `/api/thumbs/missing` also leases items that have a preview but no `dhash`; those are computed from `/thumb/<sha>`, which is cheap.
6. **`similar_groups(items, max_dist=6, window_s=120)`** *(new)* (S): a pure function, tested directly like `group_moments()`.
7. **Review UI** (M)
   - a "Looks blurry" badge and filter;
   - "Similar (N)" stacks with **Keep sharpest, reject the rest**, which goes through `/api/items/move` so that Undo works.

## 1.3: guests get their photos — **done**

8. **"My photos" per phone** (M) — **done** (`feat/my-photos`)
   - `guest.html` makes a random 128-bit token, keeps it in `localStorage` as `chg-device`, and sends it as `X-Guest-Token`.
   - The sidecar keeps only `owner = sha256(token)`.
   - New guest routes *(new)*: `GET /api/mine` returns that phone's items with a gentle status: waiting, on the wall, or not shown. `GET /mine/<sha>` checks the owner, then streams the original.
   - Tests check that another token sees nothing.
9. **Guest hearts** (M) — **done** (`feat/guest-hearts`); collages prefer loved photos since `feat/collage-loved`
   - `POST /api/gallery/like {id}` *(new)*: one like per token per photo, rate-limited, stored in `<data>/likes.json`.
   - Library shows "♥ N from guests" and a "Most loved" sort, and collages can prefer loved photos.
10. **One album per guest** (S) — **done** (`feat/album-per-guest`). An export-dialog option reuses `Store.export()` to write `albums/<name>/<guest>/`, ready to send on WhatsApp after the event.

## 1.4: photographer feed

11. **Watch folder** (S–M) — **done** (`feat/watch-folder`)
    - `FolderImport` and `/api/import/start` get `watch: true`. After each pass the folder is rescanned every 5 s; `seen_files` keeps re-runs cheap. It runs until Stop, and resumes after a restart.
    - A file is copied once two looks find it unchanged, so one still being saved is left alone.
    - Items are recorded as `source: "watch"` (not `"photographer"`: a card reader is watched the same way), with the editable **From** name, and go to review or straight to the library.
    - It works with tethering software, camera Wi-Fi apps that save to a folder, and card readers.
12. **Built-in FTP receiver** (L, optional, off by default) — **done** (`feat/ftp-receiver`)
    - A minimal server on `socketserver`, port 2121: USER, PASS, SYST, FEAT, PWD, CWD, MKD, TYPE, PASV/EPSV, PORT/EPRT, STOR, SIZE, RNFR/RNTO, NOOP and QUIT, upload only.
    - Credentials and what to type on the camera are shown in Settings (card 9).
    - Changed from the plan: a file is added to the app as soon as its transfer ends cleanly, instead of landing in a drop folder for the watch folder. A finished FTP transfer is a clear end of file (no "still saving" guess), and there is one switch instead of two.
    - It still needs a real FTP-capable camera to validate.

## 1.5: "Find me" face search (L, needs 1.3) — **done** (`feat/find-me`, then `feat/find-me-angles`)

Follow-up (`feat/find-me-angles`): three guided selfies (straight, left, right) with a pose drawing and tips, a quick light/sharpness check on the phone, the laptop's verdict per angle (no face, too small, someone else in it, not the same person) with Retake, a selfie queue with the position shown and automatic retries, an incremental match index so a phone's request is a lookup, and ETag/304 polling for My photos.

What changed from the plan below, after checking the model on its demo photos:
- The model is 13.7 MB, not about 7 MB: SSD MobileNet v1 found more faces (22 against 18–19 for the tiny detector), so it was chosen.
- The default match distance is **0.45**, not 0.5: two different people across the demo photos were 0.46 and 0.49 apart. It is adjustable (0.35–0.60), faces under 40 px are left out, and guests get **Not me**.
- Photo faces live in one append-only `<data>/.faces/faces.jsonl`, not one file per photo, so startup stays fast.
- "Hide a wrong match" in the Library became **Leave out of Find me** per photo (the couple can't see guests' matches); guests hide wrong ones with **Not me**.
- **Delete all face data** also deletes the faces found in photos (they are read again if Find me stays on), and backups include no face data at all.

13. **Model.** Vendor `@vladmandic/face-api` (MIT; a maintained face-api.js with TF.js bundled) into `web/vendor/face/`:
    - tinyFaceDetector or ssdMobilenetv1, faceLandmark68 and faceRecognitionNet;
    - about 7 MB in all, giving 128-number face descriptors.

    Check the licence and sizes again before starting.
14. **Indexing photos on the laptop**
    - `web/faces.js` *(new)* runs in Review and Library next to `thumbs.js`. It leases work from `GET /api/faces/missing` with the same lease pattern (`THUMB_LEASE_SECONDS`) and detects faces at about 1280 px, so faces in group shots are found.
    - It posts `POST /api/faces/<sha>` with `{faces: [{box, d: [128]}]}`.
    - The server keeps that in `<data>/.faces/<sha>.json` (not the sidecar) and in memory. Photos the browser can't decode are marked failed, as previews are.
15. **Selfie flow** (the phone stays light)
    - "My photos" gets a **Find me** step: a consent checkbox, then a selfie (`<input type=file accept=image/* capture=user>`) sent to `POST /api/selfie` *(new)* with the device token.
    - The server saves it in `<data>/.selfies/`, which is never served.
    - The laptop's `faces.js` embeds it, and the server **deletes the selfie image as soon as its descriptor arrives**.
    - The phone polls `GET /api/selfie/status` *(new)*.
16. **Matching.** `match_faces(selfie, faces, threshold=0.5)` *(new)* is a pure Euclidean-distance function; about 9,000 descriptors take well under a second. Results are cached per guest and refreshed on `Store.changed()`. It is tested with made-up vectors.
17. **What guests see**
    - "You're in these" on `GET /api/mine`, with approved items only, and only while `face_search` *(new)* is on.
    - A guest can add a second selfie, and **Forget me** deletes their descriptor.
18. **Couple's controls**
    - Settings: `face_search` (default off), the match threshold, and **Delete all guests' face data**.
    - Library: hide a wrong match.
    - Backup copies photo face data, but never selfies or guest descriptors.
19. **Privacy.** The consent text and the README say that faces are matched only on this laptop, that nothing leaves it, and that guest face data is deleted after the event. CLAUDE.md's guest-route list gains the new routes.

## 2.0: keepsakes after the event

20. **Album spreads** (L) — **done** (`feat/album-spreads`). Each page is laid out on its own, so no photo crosses the fold; photos are never cropped (the wall's rule). Six page sizes, 1–4 photos per page, three backgrounds.
    - Move `packLayout()` from `wall.html` into a shared `web/layout.js`.
    - A laptop page, `/album` *(new)*, lays spreads out from the favourites, with swap and lock.
    - It prints through the browser (`@page` presets), or renders 300-dpi JPEGs into `albums/<name>/spreads/`.
21. **Highlight reel** (L) — **done** (`feat/highlight-reel`). Photos are shown whole (a slow zoom inside the frame instead of a Ken Burns crop). A reel per guest is done too (`feat/guest-reels`): of the photos a person is in (People) or a guest sent, one at a time or all in a row into `albums/Guest reels/`.
    - The laptop browser draws a Ken Burns slideshow on a canvas with the music track and records it with `MediaRecorder`: MP4 when `isTypeSupported('video/mp4')`, otherwise WebM.
    - It offers 16:9 for the TV and 9:16 for phones, and saves into `albums/`.
    - A reel for each guest can follow once 1.3 exists.
