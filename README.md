# Chhobighor (ছবিঘর) — offline wedding photo wall

A small web server on the laptop. Guests' phones join the same Wi-Fi, scan a QR code on the TV and send photos and videos at full quality. Everything lands in `ChhobighorData\_review`. Someone from the couple's team approves items on the laptop's **Review** screen, and approved items play on the **TV wall**. Nothing reaches the TV without approval.

## First run: setup

The first time the app starts with no `config.json` next to it, **Set up your wall** opens in the browser. It has five steps:

1. the couple's names;
2. the events guests pick from;
3. the Wi-Fi name and password guests will join (must match the hotspot exactly);
4. the TV wall: frame, seconds per photo, longest video, collages;
5. limits.

**Save and continue** writes `config.json` and moves on to the network check. Change any of it later from **Settings** in the top bar. Changes apply at once, with no restart. Only the port needs you to edit `config.json` and restart.

### Folders

**Settings → Folders** sets both folders.

**Data folder** (where photos are kept, `ChhobighorData` next to the app by default):
- Type a folder, or pick a suggestion such as a USB drive, then click **Use this folder**.
- The folder and its structure (`library`, `_review`, `_rejected`, previews) are created if missing, and the switch takes effect at once.
- Photos already in the old folder stay there; copy them across first if you want them in the new one.
- The app refuses a whole drive, Windows' own folders, and a folder inside the backup folder.
- If the data folder isn't available when the app starts (its USB drive isn't plugged in, say), the app still starts, using the default folder, and Settings says so.

**Backup folder** (optional):
- Where **Back up** copies everything. It's created when you save, and again when backing up if it has gone missing.
- It's offered first in the Library's backup card, and backups go straight into it.
- Settings warns if it's on a drive inside this laptop or on the same drive as the photos.

If any of the app's folders are deleted while it's running, they're recreated the next time a photo arrives, is approved or gets a preview.

### Wall frames and collages

- **None:** just the photos.
- **Classic:** a marigold border with corner ornaments and the couple's names in a ribbon at the top.
- **Polaroid:** each photo on a slightly tilted white card, with the guest's name and note written underneath.
- **Your own:** upload a PNG (ideally 1920 × 1080) with a transparent middle, made by a designer or in Canva. It's laid over every slide.

**Nothing is cropped, on any screen:**
- Photos and videos are always shown whole, in every frame style, on any TV, projector or rotated (portrait) screen, at any resolution.
- The wall's sizes follow the screen's shorter side and rearrange themselves if the screen size changes.
- **Collages** place each photo at its own shape (in rows or columns, whichever shows them biggest) instead of cutting them into a grid.
- **Classic** has its own window inside the border.
- **Your own frame** keeps its shape on any screen (bars instead of stretching), and the wall finds its see-through window and fits photos inside it. Make the window a clear rectangle in the middle of the PNG.
- When a photo would sit under the caption or the QR card, it moves to the free space above them or between them.

**Language on guests' phones:** in Settings → **Guests' phones**, choose English, বাংলা (Bengali) or हिन्दी (Hindi). The guest pages open in that language. Each guest can switch on their own phone (in the welcome tour, or in their profile), and the phone remembers their choice. The laptop screens stay in English.

**Captions:** under each photo the wall shows the guest's name, event and message. Untick **Show captions on the TV** in Settings to show photos only. A photo sent without a name or message never gets a caption: no "A guest" placeholder. In Polaroid style its card just keeps a blank white strip.

Every few photos (`wall_collage_every`, default 6; 0 turns it off) the wall shows a **collage**: 3 or 4 photos from the same event, taken close together, with the guests' names. Photos guests gave hearts to in the gallery are chosen to start a collage more often (a photo with 5 hearts is 6 times as likely as one with none).

### Music and sound on the TV

- **Music folder:** in Settings → **Music and sound on the TV**, choose a folder of songs (**Browse…** opens the laptop's folder picker). MP3, M4A, AAC, OGG, OPUS, WAV and FLAC files in it, and in folders inside it, play in a loop while photos show; **Shuffle** or name order (`01 First dance.mp3`, `02 …`). Songs added later join within a minute. A whole USB stick works too.
- **Videos** play their own sound: the music fades out, and comes back after. To keep the music going under a particular video instead (a silent clip, or one with loud chatter), open it in the **Library** (or Review) and click **On the wall: its own sound** to switch it to **music keeps playing**. Such videos show a ♪ on their tile. A switch reaches the TV within a few seconds, even mid-video.
- **Volumes:** music and video volume sliders (default 60% and 100%).
- **Mute:** press **M** on the TV, or the sound button in the top-right corner (it appears when the mouse moves, and stays visible while muted). The TV remembers it after a reload. Untick **Play sound on the TV wall** in Settings for a wall that is always silent.
- Browsers only play sound after someone has clicked or pressed a key on the page. If the wall opened without that, it says **Click anywhere or press M to turn on the sound**; one click on the TV window is enough.

## What guests see

The first time a phone opens the page it gets a short **welcome tour**: the couple's names with a choice of English, বাংলা or हिन्दी; their name ("so the couple knows who took them", asked once); how it works (send, the couple's team checks, the big screen, no internet needed); and, if Find me is on, an offer to set it up now or later. Skip ends it at any step.

After that every guest page has the couple's names at the top with a **help** button (?) and the guest's **profile** (their initial), and four tabs at the bottom: **Send**, **My photos**, **Find me** (when it's on) and **Gallery** (when it's open). The profile holds the guest's name (sent with every photo, so they never type it again), their language, their Find me selfies (set up, update or forget), and the tour again. The name and language stay on that phone; nothing about it is online.

## The laptop screens

Every laptop screen has the same bar at the top: **Review** (with a gold count of what's waiting), **Library**, **Import**, **Network** and **Settings**, a **More** menu for Album pages, Highlight reel, the join screen and table cards, and **Open TV wall**. On a small window it folds into a menu button.

**Review** opens with an at-a-glance row: whether everything is backed up (red after an hour without a backup), whether the guest gallery is open, the Find me selfie queue, the address phones open, and the watch folder or camera receiver when they run. Each tile takes you to where it's handled. Colours mean the same everywhere: gold is waiting, green is on the big screen or done, red needs you, grey is not shown.

Longer explanations in Settings and Import are behind small **?** buttons, so the screens show what you need first.

## On the day

1. Start the app (below). The **Review** screen opens in the laptop's browser.
2. Click **Open TV wall**, drag that window to the TV and press **F** (or double-click) for full screen. Until something is approved, the wall shows the two QR codes for joining.
3. As photos arrive, approve them on the Review screen. Approve with the tick on each tile, or open a photo and press **A** to approve, **R** to reject or **→** for the next one. Select several to approve them at once. **Undo** appears for a few seconds after each action.
4. The wall shows new approvals next, then loops through everything. Taking a photo off the wall (or rejecting it) removes it from the TV within a few seconds.

**Blurry and look-alike photos.** While Review or Library is open, the laptop checks each photo, with no internet and nothing to install. Two buttons appear above the photos when there's something to show:
- **Looks blurry** shows photos that came out soft or shaky. Photos where something is sharp, say a face against a soft background, aren't flagged.
- **Similar** groups near-identical photos taken within two minutes of each other: bursts, or the same shot sent twice. Each group starts with its sharpest photo, marked **Sharpest**. **Keep the sharpest, reject the rest** rejects the others in one click, and **Undo** brings them back.

Photos only, not videos. A photo is grouped only if it matches every photo in the group, in both shape and colour, so a different picture is never swept in. Photos received before this existed are checked from their small previews, a few a second.

Wall keys: **Space** pause, **← →** previous/next, **Q** hide the corner QR, **M** sound on/off, **F** full screen.

**Table cards.** Guests don't have to find the TV to join: print cards for the tables and the entrance. Open **Print cards** (on the Network check page, or Settings → **Guests' phones**) and choose:
- **Poster:** one per A4 sheet;
- **Cards:** two per A4, cut in half;
- **Table tent:** A4 folded in half; it stands up and reads from both sides.

Each card has the Wi-Fi QR code with its name and password, the page's QR code and address, and three short steps. They're in the guest page language, with English underneath if you like. Print on A4 at 100% (Actual size) with headers and footers off.

**Print them with the laptop on the network you'll use on the day.** The address on the card is the laptop's address on that network. The laptop's own Windows hotspot always keeps `192.168.137.1`, but a router or phone hotspot may hand out a different one, so the page warns you. Re-print if you change the Wi-Fi name or password.

## Importing from the laptop

**Import** in the top bar adds photos and videos that are on (or plugged into) the laptop: a camera's memory card, a phone connected by USB, or the photographer's drive. There are two ways:

- **A folder on this laptop (in the background)**, the default and best for big imports. Type or **Browse…** to the folder, or click a suggestion (Pictures, a camera card's `DCIM`, a plugged-in drive), then **Import this folder**. The app copies the files itself, so you can close the page or keep reviewing: every laptop screen shows the progress in a corner pill, and a message when it's done. **Stop** stops at once (a half-copied file is thrown away); importing the same folder again copies only what's missing. Hidden and system folders are skipped.
- **Pick or drop files:** click **Choose photos & videos** or **Choose a folder**, or drag files and whole folders onto the page. Folders are searched all the way down. Keep the page open until it finishes. **Stop** halts after the current files; importing the same files again resumes where it stopped.

**Keep watching this folder** (under the folder box) is for photos that keep arriving during the event: a photographer's tethering software or camera Wi‑Fi app saving into a folder on the laptop, or a card reader you swap cards in. After the first pass the app looks again every 5 seconds and copies what's new. A file is copied only once it has finished saving (two looks in a row found it unchanged). Watching keeps going while the drive is unplugged and picks up again when it's back. It also carries on after the app restarts, until you press **Stop watching** on the Import screen. While it runs, every laptop screen shows a small green **Watching folder** pill.

Either way:
- Anything that isn't a photo or video (documents, RAW files, `Thumbs.db`, hidden files) is left out and counted.
- **From** is shown as the sender, for example "Photographer" or your names. **Event** is where the photos go. With **Use folder names that match an event** ticked, a photo inside a folder named after one of your events (any capitalisation, at any depth) goes to that event instead.
- **Straight to the library** (default) puts new photos on the wall and files them by event right away. **To Review first** sends them to the Review screen.
- Files are copied in and the originals are never touched. Anything already in Chhobighor is skipped, whatever its name. Laptop imports aren't held to the guests' file-size limit.

## A camera that sends photos over Wi‑Fi (FTP)

Many cameras (Canon, Nikon, Sony, Fujifilm, with built-in Wi‑Fi or a transmitter) and some photographers' phone apps can send every photo by FTP as soon as it's taken. Chhobighor can receive them, so the photographer's shots reach the TV a second or two later.

1. In **Settings**, card 9, tick **Receive photos from a camera over Wi‑Fi** and **Save settings**. A password is made up for you (or type your own: 6 to 32 characters, no spaces).
2. Choose who the photos are shown as from (for example "Photographer"), their event, and whether they go **straight to the library and TV** or **to Review first**. A photo the camera sends into a folder named after an event ("Haldi") goes to that event.
3. Join the camera to the same Wi‑Fi as the guests. In its FTP settings enter what the Settings card shows: the server address, port **2121**, **passive mode on**, the user name and password, plain FTP (no encryption), and any folder.
4. Take a photo. The card counts what has arrived.

Set the camera to send JPEGs: RAW files are received but left out. A transfer cut off by a Wi‑Fi drop is thrown away and the camera sends it again; a photo sent twice is kept once. The receiver only takes files: nothing can be listed, downloaded or deleted over it, and five wrong passwords lock that address out for 10 minutes. It is off unless you switch it on.

If the camera can't connect, allow the FTP ports in Windows Firewall (admin Command Prompt, once):

```
netsh advfirewall firewall add rule name="Chhobighor camera" dir=in action=allow protocol=TCP localport=2121-2141
```

## Find me: guests find the photos they're in

With **Find me** switched on (Settings, card 10), a guest opens the **Find me** tab, ticks the consent box and is guided through **three quick selfies: straight, a little to the left, a little to the right**. Each step shows a small drawing of the pose and four tips (face the light, just you, phone at arm's length at eye level, no sunglasses or mask). Faces turned away in the wedding photos are found far more often with the side selfies.
- **Checked on the phone first.** A selfie that is too dark, blurry or very small gets a "take it again" (or "use it anyway"). The check is a little arithmetic on a 256-pixel copy, so the page stays light.
- **Checked by the laptop.** Each angle then shows ✓ Good, or why it couldn't be used, with **Retake**: no face found; face too small (hold the phone closer); someone else is in it; or it doesn't look like your other selfies (a friend took that one). Only the straight-on selfie is required.
- **A queue, not a crowd.** Selfies go one at a time from each phone and wait in a queue on the laptop, oldest first; the phone shows how many are ahead. If the queue is full, the phone waits and tries again by itself.
- A minute later the guest sees the approved photos they're in (60 at a time, then **Show more**), and can open each one and **Save to phone**. **Not me** hides a wrong one; **Forget my face** deletes what was kept.

How it works, and what is kept:
- Faces are read by this laptop's browser, with a face model that ships with the app (in `web/vendor/face/`). **Nothing goes on the internet**, and the phones do nothing but send the selfie.
- **Keep Review or Library open on the laptop** (not minimised): that page reads the faces in photos as they arrive, and each guest's selfie. A hidden tab is slowed right down by the browser. Settings shows how far it has got.
- A selfie is **deleted as soon as it has been read**. What stays on the laptop is a code describing the guest's face (128 numbers per angle, not a picture), until they tap **Forget my face** or you press **Delete all face data** in Settings. Do that after the wedding. Backups never include any face data.
- Guests only ever see **approved photos** they're in. In the Library, **Leave out of Find me** on any photo keeps it out of everyone's results.
- **How close a match must be** is in Settings: 0.45 is suggested. Stricter finds fewer wrong people but can miss photos; looser finds more. Small faces in big group shots are left out because they match the wrong people too easily.
- It is off unless you switch it on. Photos the laptop's browser can't open (HEIC on Windows, for example) can't be searched.

## After the event: the Library

**Library** (from the top bar) shows everything approved, grouped into **moments**: photos from the same event taken within `moment_gap_minutes` (default 45) of each other. Switch to **Guests** to see who sent what, or to **People** to see who is in them (below).

It stays quick with thousands of photos: the page gets only the layout first, and loads photos a screenful at a time as you scroll (grey placeholders shimmer until they arrive). Filters (★, events, with counts) are applied by the app, and **Select all** or **Select moment** selects without loading anything.

- **Star favourites:** hover a photo and tap ★, or press **S** in the large view. **★ Favourites** filters to just those.
- **Picking for a printed album?** In Settings → **Limits and library**, set **Photos in the album** (say 40). The ★ Favourites button then counts your picks against it, for example **36 / 40**. The line under the title says how many are left, or how many too many; the count turns green when it's exact and amber when you're over. 0 turns this off.
- **Fix the event:** a guest picked the wrong one? Select the photos and use **Move to event…**. The files are refiled into that event's folder.
- **Export an album:** select photos (or **Select moment**), then **Export album…**. The originals stay put. Copies go to `ChhobighorData\albums\<name>\`, numbered in the order they were taken, with an `index.html` that opens them as a gallery in any browser. Copy that folder to a USB stick or share it as it is.
- **People: who is in each photo.** Switch on **Sort the Library by who’s in each photo** in Settings (card 10). The laptop reads the faces in photos, as for Find me, and puts the same face across photos together. **People** in the Library then shows **Who’s this?**: each face seen in two or more photos, cut from the photos, with **In 3 photos** and a name box. Name it once (“Ma”) and every photo with that face is filed under the name, including photos that come in later. A face it thinks is someone already named asks **Is this Ma?**; **Hide** puts away faces not worth naming (a waiter, a face on a poster). Each person gets a group of photos, by the most photos or **A–Z**, with **Rename** (to another person's name, and the two become one) and **Remove name**. A photo with two people is in both groups. In the large view, **In this photo** shows each face: click an unnamed one to name it, or a name to say it isn't them in this photo. With Find me on, guests who took selfies appear too, under the name they send photos with. All of it stays on the laptop; **Delete all face data** removes the names too.
- **Videos, search and sharing one person.** Videos are read too (while People is on), in a few frames through each (the same face in several frames counts once), so a person's group holds the photos *and* videos they're in. A photo with three people is in three groups. Groups only point at the files in `library\`: nothing is copied until you share. **Find a person…** shows only the people whose name has those letters in it. On a person's heading, **Select all** selects every photo and video they're in (then star, move or export as usual), and **Share…** offers **Copy to a folder** (a copy in `albums\<name>\`) and **Make a phone link**: a QR code that opens just their photos and videos on a phone on the wedding Wi-Fi, to look through and save. Only someone with the link can open it. Photos of them approved later show up; ones taken off the wall or left out of Find me don't; and **Stop sharing** ends it at once (sharing again makes a new link). A video the laptop's browser can't play (HEVC in some Edge setups) is left out, as HEIC photos are.
- **One album per guest:** tick **One folder per guest** in the export dialog. Each guest's photos go in their own folder (`albums\<name>\Riya\`, `…\Arun Dada\`), each with its own gallery page, and the album's `index.html` lists the guests. Then send each guest their folder after the wedding, for example on WhatsApp. Names are matched ignoring capitals and spaces, so "Riya" and "riya " are one guest; photos sent without a name go in **No name**.

## Back up to USB

The photos exist only on this laptop until you back them up. **Back up to USB** in the Library copies everything received (approved, waiting and rejected) to a USB stick or external drive, each with its `.json` note.

- **Where:** pick your backup folder (set in Settings → Folders) or a drive, and click **Back up now**. A backup folder is filled directly; on a drive it goes into `Chhobighor backup\<your names>\`. Either way it uses the same folders as the app (`library\<event>\`, `_review\`, `_rejected\`), with a `README.txt`, and missing folders are created.
- **Run it again any time:** only new photos are copied. A photo approved or moved to another event since is moved on the drive, not copied again, and changed notes (a new star, a new event) are updated.
- **Safe to interrupt:** files are written under a temporary name and renamed when complete, so unplugging mid-backup never leaves a half photo that looks whole. **Stop** works the same way; the next backup finishes the job. It checks free space before starting.
- **Only real external drives count:** USB, SD and FireWire drives are listed first. Drives inside the laptop are marked, because a backup there is lost with the laptop. The drive holding the app's data is never offered.
- **Reminder:** when photos have been only on this laptop for an hour or more, the Review screen says how many and links here.

Previews and exported albums are not backed up; they can be made again from the backup.

## Album pages: printed spreads from your favourites

**Album pages** (in the Library's albums strip, or `/album`) lays your ★ favourite photos out as the spreads of a printed album: two pages side by side, in the order they were taken.
- Choose the **page size** (30 × 30, 25 × 25 or 20 × 20 cm square, 30 × 20 cm landscape, A4 landscape, 20 × 30 cm portrait), **photos per page** (1 to 4) and the **background** (white, ivory or black).
- Photos are never cropped and never cross the fold in the middle. Each page has a 1.5 cm margin.
- **Click a photo, then another, to swap them**, on the same spread or between spreads. **Lock** a spread to keep it exactly as it is; **Lay out again** refills the unlocked spreads in time order. New favourites are added at the end; unstarred ones drop out. Your layout is saved on the laptop as you go.
- **Print or save as PDF** prints each spread on its own page at the real size (the browser's print dialog can save a PDF to send to a print shop). Full-size photos are used, not the previews.
- **Save spreads as JPEGs (300 dpi)** writes `albums\<album name>\spreads\spread-001.jpg`, `spread-002.jpg`, … (a 30 × 30 cm spread is 7087 × 3543 pixels). Saving again with the same name replaces them.

## Highlight reel: a slideshow video

**Highlight reel** (in the Library's albums strip, or `/reel`) makes a video of your ★ favourite photos, or of one guest, on this laptop, with no internet:
- a title card (your names and the date), each photo in turn, whole, over a blurred copy of itself with a slow zoom and crossfades, and a closing card ("Thank you for celebrating with us"; change any of the words);
- a song from the music folder in Settings, faded in and out (a short song repeats), or no music;
- **16:9 for the TV** or **9:16 for phones**, 1080p or 720p, 2 to 5 seconds per photo.

**Preview** plays it on the page. **Record and save** records it in real time, so it takes as long as the reel, and **keep the window in front** meanwhile (a hidden window stops drawing). It is saved as `albums\<name>\<name> 16x9.mp4` (or `9x16`); a browser that can't record MP4 saves WebM instead. The video may open with the title card held still for a few seconds while the laptop's video encoder starts. Photos this laptop's browser can't open (HEIC on Windows) are left out.

**A reel for each guest.** Under **Photos**, choose a person from **People** (the photos they're in) or a guest (the photos they sent); the **Reel** button on a person's or a guest's group in the Library opens it ready. **At most** keeps it short (20 photos is about a minute): ★ favourites and photos guests loved go in first, and the rest are picked evenly through the day. To make them all at once, **A reel for each guest** records one for everyone in People (or everyone who sent photos) with at least 3, 5 or 10 photos, one after another, into `albums\Guest reels\` as `Riya 9x16.mp4` and so on: the name and date under each guest's name, your song, and the shape chosen above (9:16 suits phones). The page shows how long it will take in all; keep the window in front until it's done, or **Stop**. Then send each guest theirs after the wedding.

## Sharing with guests: the gallery

The **Guest gallery** card at the top of the Library opens a gallery that guests reach on their phones at `http://<laptop>:8080/gallery`. The card shows that address and a QR code. Once it's open, the upload page also shows a **Gallery** button.

- **Off** (default): guests see "The gallery isn't open yet".
- **★ Favourites only**: guests see just the photos you starred.
- **All approved**: everything on the wall.

Guests can filter by event, open photos full size, swipe between them and **Save to phone**. They can also **Save all** photos of an event as one zip, up to `gallery_zip_max_mb` (default 500). Videos are saved one at a time. On iPhones, pressing and holding a photo, then tapping **Save to Photos**, works best. Guests never see the note they left for the couple, phone models, items waiting for review, or rejected items. Switching to Off closes it immediately.

**Hearts.**
- **In the gallery:** guests tap **♡** on a photo they love. One heart per phone per photo, and tapping again takes it back. The heart shows the count, and a phone's own hearts are marked on the photos.
- **In the Library:** photos with hearts show **♥ N**, and **♥ Most loved** lists them most-loved first. Handy for picking album photos.
- **Limits:** guests can only heart photos the gallery shows them. Tapping very fast is slowed down.

**My photos.** Every guest can see what they sent and where it stands, even with the gallery closed. After sending, the send page shows a **My photos** card ("2 on the big screen · 1 waiting"), and **My photos** lists them as **On the big screen**, **Waiting** or **Not shown**.
- **What a phone can see:** only that phone's own photos, and only small previews. It never sees anyone else's, or a full-size original.
- **How a phone is recognised:** by a random id it keeps (in the browser), so it works on the same phone and browser. A guest who switches from the Wi-Fi sign-in window to Chrome starts a new list there.
- **Forwarded photos:** if two guests send the same picture, it appears in both lists.

**Make it yours:**
- **Cover photo:** in the Library, open a photo and click **Set as gallery cover**. It fills the top of the gallery, with your names and the date over it. The Guest gallery card shows it, with **Remove cover**. If you take that photo off the wall, the cover goes with it until you choose another.
- **Date and look:** set the **Wedding date** in Settings → 1, and the **Gallery look** in Settings → 4: **Ivory** (cream page, night-blue top), **Light** (all white) or **Dark** (night blue).

Phones load small previews, not full-size photos, so many guests can browse without flooding the Wi-Fi. The laptop's browser makes these previews while the **Review** or **Library** screen is open; the gallery card shows how many are left. Until a preview is ready, the full photo is used.

The upload page's consent line now reads "Okay to show on the TV, keep in the couple's album and share with guests in the wedding gallery".

"When it was taken" comes from the photo itself (camera EXIF for JPEG, recording time for MP4/MOV). If that's missing, it comes from a dated file name such as `IMG_20251214_180509.jpg`, then the date the phone gives the file, then WhatsApp's `IMG-20251214-WA0007` day stamp, and finally the time it arrived. WhatsApp removes the camera time, so forwarded photos get the time they were saved on the phone.

Where files go:

```
ChhobighorData\_review\            waiting for review
ChhobighorData\library\<event>\    approved, filed by the event the guest picked ("Unsorted" if none)
ChhobighorData\_rejected\          rejected (still on disk; can be restored from the Rejected tab)
ChhobighorData\albums\<name>\      exported albums (copies, with an index.html gallery)
```

Each photo keeps its `.json` note beside it wherever it moves. Wall timing, frame and collages are set in **Settings**.

HEIC photos are kept but can't be shown in Chrome or Edge on Windows, so the wall skips them. Most iPhones send JPEG through the browser anyway. Some iPhone videos (HEVC) may also not play on Windows; the wall skips those too.

## Phone test (do this first)

The phone test answers one question: **can guests' phones reach this laptop and send photos fast, with no internet?** Open **Network check** from the Review screen.

Uses Python's standard library only. Nothing to pip install, and no internet is needed while it runs.

## Start it

**Windows:** install Python 3.10 or newer from python.org (tick **Add python.exe to PATH**), then double-click `start_windows.bat`.
**Mac:** install Python 3.10 or newer from python.org (the `python3` that comes with Apple's developer tools can be 3.9, too old), then double-click `start_mac.command`. If macOS blocks it, right-click it and choose Open.
**Any OS:** `python3 chhobighor.py` (options: `--port 8090`, `--folder D:\Wedding\Chhobighor`, `--no-browser`).

The Review screen opens in your browser. **Join screen** shows the two QR codes on their own; **Open TV wall** is the slideshow (which also shows the QR codes).

When Windows Firewall asks, tick **both Private and Public**. If phones still can't open the page, run this once in an admin Command Prompt:

```
netsh advfirewall firewall add rule name="Chhobighor" dir=in action=allow protocol=TCP localport=8080,80
```

## No internet, and phones open the page by themselves

Card 5 on **Network check** covers both.

**No internet.** The wall needs none, and guests shouldn't get any through it.
- **Laptop:** the card shows whether this laptop is online. It reads Windows' own network status and doesn't contact anything. If the laptop is online, **phones on its Mobile hotspot can use that internet too**, so disconnect it: forget or switch off the other Wi-Fi, unplug the cable, stop USB tethering. If Windows won't start the hotspot without a connection, start the hotspot first, then disconnect.
- **Phone hotspot:** turn mobile data off on the phone that makes the hotspot.
- **Travel router:** unplug its internet cable or SIM.

**Auto-open (Windows Mobile hotspot).** Turned on, a phone joining the hotspot shows **"Sign in to Wi-Fi"** and opens a welcome page with a **Send your photos** button. It works like the sign-in pages in hotels and airports:
1. Phones check for internet by fetching a known address (Google's, Apple's). On the laptop's hotspot those lookups go through the laptop.
2. **Turn on auto-open** points those addresses at the laptop in Windows' `hosts` file, so the app answers the checks itself on port 80. Windows asks for permission once.
3. After turning it on, switch Mobile hotspot off and on again.
4. Once a phone has opened the send page, the app tells it the Wi-Fi is fine. It stops warning "no internet" and keeps using the wedding Wi-Fi even with mobile data on.

**Turn off** removes the entries (Windows asks again); do it after the wedding. A backup of the original file is kept as `hosts.chhobighor-backup`.

What to expect, and to rehearse with real phones:
- **iPhone:** the sign-in sheet opens by itself.
- **Android:** usually a "Sign in to Wi-Fi network" notification, sometimes opened automatically. On some phones that window can't open the photo gallery. The welcome page detects this and says to tap **Continue**, then open Chrome (or scan code 2 on the TV).
- The app also answers on port 80 for this. If port 80 is busy, the card says so. Start with `--no-port80` to skip it.
- On a travel router, the same effect needs the router's DNS to point `connectivitycheck.gstatic.com` and `captive.apple.com` at the laptop.

## The test (about 30 minutes)

1. **Set the Wi-Fi details.** In **Settings** (or the first-run setup), enter the Wi-Fi name and password guests will join, exactly as the hotspot shows them. The TV's first QR code is built from these. `config.json` holds the real password, so it is kept out of git; `config.example.json` shows every key.
2. **Turn on the network.** Pick one:
   - **Windows laptop hotspot.** Settings → Network & internet → Mobile hotspot (the check page has a button for it). Use the same name and password. **Test this with Wi-Fi switched off.** Windows sometimes refuses to start Mobile hotspot when there's no connection to share. If it refuses, note it, then either connect the laptop to any network as the source (venue Wi-Fi, or a phone over USB) or use the next option.
   - **Phone hotspot or travel router, any laptop.** Turn it on, join the laptop to it, and enter its name and password in Settings.
3. **Start the app**, then open **Join screen** and put it on the TV or a second window.
4. **Five phones** (aim for 3 Android and 2 iPhone, including one old phone): scan code 1, then code 2, then send **5 photos and 1 video** each.
5. **Read the Network check page.** Each phone appears in the arrivals table with its model, browser, time taken and speed.
6. **Drop test.** Start a big video, walk out of Wi-Fi range for 10 seconds, walk back. It should continue from where it stopped. Nothing is sent twice.

**Pass:** every phone opens the page, and 5 photos arrive in under 60 seconds.

Send me this back:

| Phone | Joined via QR? | Page opened? | "No internet" prompt? | 5 photos took | Video OK? |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

Plus: which network mode you used, and whether Windows Mobile hotspot started with Wi-Fi off.

## What it does already

- Uploads go in 2 MB pieces and resume after a dropped connection. Tested by killing the server at 21% of a 40 MB file: the copy on the laptop was byte-identical.
- The same photo sent twice is saved once (checked by SHA-256), even if two phones send it at the same moment or it was already approved or rejected.
- Only photo and video types are accepted (jpg, png, heic, webp, gif, mp4, mov, m4v, 3gp, webm). Default limit is 1 GB per file (`max_file_mb`).
- File names are cleaned so nothing can be written outside the data folder. Two uploads with the same name never overwrite each other.
- Each file gets a `.json` note beside it: guest, event, message, phone, time taken, SHA-256, and when it was approved or rejected.
- Review, approve, reject and undo; approved items filed by event; a full-screen TV slideshow that picks up new approvals within a few seconds.
- Phones can only reach the send page, plus the gallery once you open it. The review screen, library, TV wall, network check and file lists answer only on the laptop itself.

## Files

```
chhobighor.py        the app
config.json          names, events, Wi-Fi, wall settings, port, folder (written by Setup; see config.example.json)
web/guest.html       the page guests see (send photos)
web/guest-ui.js      the guests' shared header, tabs, profile, welcome tour and help
web/brand.css        Chhobighor's look: colours, the laal-paar band, title fonts (shared by phones and the laptop)
web/vendor/fonts/    Rozha One and Galada title fonts (SIL Open Font License)
web/review.html      review and approve screen (laptop only)
web/library.html     library: moments, guests, favourites, album export, gallery switch (laptop only)
web/gallery.html     the guests' gallery (phones, when opened); also one person's photos at /p/<link>
web/setup.html       first-run setup and Settings (laptop only)
web/i18n.js          the guest pages' English, Bengali and Hindi text
web/mine.html        My photos (/mine): what this phone sent, and whether it's on the screen;
                     Find me (/find): the selfies and the photos the guest is in
web/device.js        this phone's own random id (for My photos)
web/import.html      import photos and videos from the laptop (laptop only)
web/welcome.html     the page phones open by themselves when they join (auto-open)
web/thumbs.js        makes small previews in the laptop's browser
web/faces.js         reads faces for Find me and People in the laptop's browser (only while one is on)
web/ui.js, ui.css    shared laptop-screen kit: icons, messages, loading spinners, the background-work pill
web/wall.html        the TV slideshow (laptop only)
web/share.html       the join screen with the two QR codes (laptop only)
web/print.html       printable table cards: poster, cards, table tent (laptop only)
web/album.html       album pages: favourites laid out as printed spreads, PDF or 300-dpi JPEGs (laptop only)
web/layout.js        the photo layout shared by the TV wall's collages and the album pages
web/reel.html        highlight reel: a slideshow video of the favourites with a song (laptop only)
web/check.html       the network check / phone test page (laptop only)
web/vendor/          QR code library (MIT, Kazuhiko Arase); face/: the face model for Find me
                     (@vladmandic/face-api 1.7.15, MIT, with TensorFlow.js 4.22.0, Apache-2.0)
tests/               python -m unittest discover -s tests
start_windows.bat    double-click launcher (Windows)
start_mac.command    double-click launcher (Mac)
build_windows.bat    optional: makes a single Chhobighor.exe with PyInstaller
build_mac.command    optional: makes a single Mac app (dist/Chhobighor) with PyInstaller
tools/               test a built app (smoke_build.py) and the laptop screens in Safari's engine
```

`build_windows.bat` needs internet once, to install PyInstaller, on the machine you build on. It makes `dist\Chhobighor.exe` (about 17 MB, with the face model and fonts inside) and copies your `config.json` next to it.

**Using the exe on the wedding laptop** (no Python needed there):
- Copy `Chhobighor.exe` and `config.json` into a folder of their own, for example `D:\Chhobighor\`. Copy them with a USB stick: a file downloaded from the internet makes Windows ask "Windows protected your PC" first (choose **More info → Run anyway**).
- Double-click `Chhobighor.exe`. A black window opens with the addresses, then the Review screen opens in the browser (each start takes about 4 seconds while the exe unpacks itself). Photos go into `ChhobighorData` in the same folder.
- Without `config.json`, it opens the setup screen and makes one.
- The first time, Windows Firewall asks about **Chhobighor.exe** (even if it asked about Python before): tick **both Private and Public**.
- To stop it, press **Ctrl+C** in the black window, or close the window.

**The Mac app.** `build_mac.command` (double-click, on a Mac, with internet once) makes `dist/Chhobighor`, one file of about 18 MB that runs without Python, with your `config.json` copied beside it. A build runs only on the kind of Mac it was made on: **Apple Silicon** (M1 and later) or **Intel** (Apple menu → About This Mac → Chip or Processor). Ready-made builds of both come from GitHub: **Actions → Mac build → Run workflow**, then download `Chhobighor-mac-apple-silicon` or `Chhobighor-mac-intel` from the run and unpack the `.tar.gz` inside (double-click it).
- Put `Chhobighor` and `config.json` in a folder of their own and double-click `Chhobighor`: Terminal opens with the addresses, then the Review screen opens in the browser. Photos go into `ChhobighorData` in the same folder.
- The first time, macOS says it "cannot be opened because the developer cannot be verified" (the app isn't signed with an Apple developer account): **right-click → Open → Open** once. If it still refuses, open Terminal in that folder and run `xattr -d com.apple.quarantine Chhobighor`.
- When macOS asks whether Chhobighor may "accept incoming network connections", choose **Allow**, or phones can't reach it.
- To stop it, press **Ctrl+C** in the Terminal window.

## Before the wedding

This is version 1.0.0. The guest pages have been tried on emulated iPhones and Android phones (the iPhone's WebKit engine and Android's Chrome engine, down to 320-pixel-wide screens, in English and Bengali). They have not been tried on real phones yet, so do a dress rehearsal on the real laptop, TV and phones:

- Run the phone test above with Android and iPhone guests.
- Approve photos and watch the wall for a while in each frame style.
- Open the gallery on a phone and save a photo.
- Export an album.
- If you'll use the `.exe`, run it once on the wedding laptop, and let it through the firewall.

What comes after 1.0 is in [docs/ROADMAP.md](docs/ROADMAP.md).
