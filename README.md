# Chhobighor (ছবিঘর) — stage 1: phone test

This stage answers one question before anything else gets built: **can guests' phones reach this laptop and send photos fast, with no internet?**

It runs a small web server on the laptop. Phones join the same Wi-Fi, scan a QR code on the TV and send photos and videos at full quality. Everything lands in `ChhobighorData\_review` and nothing is shown anywhere yet (the player, library and review screens come in later stages).

Uses Python's standard library only. Nothing to pip install, and no internet is needed while it runs.

## Start it

**Windows:** install Python 3.10 or newer from python.org (tick **Add python.exe to PATH**), then double-click `start_windows.bat`.
**Mac:** double-click `start_mac.command`. If macOS blocks it, right-click it and choose Open.
**Any OS:** `python3 chhobighor.py` (options: `--port 8090`, `--folder D:\Wedding\Chhobighor`, `--no-browser`).

The phone test page opens in your browser. **Open TV screen** shows the two QR codes for the TV.

When Windows Firewall asks, tick **both Private and Public**. If phones still can't open the page, run this once in an admin Command Prompt:

```
netsh advfirewall firewall add rule name="Chhobighor" dir=in action=allow protocol=TCP localport=8080
```

## The test (about 30 minutes)

1. **Set the Wi-Fi details.** Copy `config.example.json` to `config.json` (it is kept out of git because it holds the real password), then edit it so `wifi_name` and `wifi_password` match the network guests will join exactly. The TV's first QR code is built from these.
2. **Turn on the network.** Pick one:
   - **Windows laptop hotspot.** Settings → Network & internet → Mobile hotspot (the check page has a button for it). Use the same name and password. **Test this with Wi-Fi switched off.** Windows sometimes refuses to start Mobile hotspot when there's no connection to share. If it refuses, note it, then either connect the laptop to any network as the source (venue Wi-Fi, or a phone over USB) or use the next option.
   - **Phone hotspot or travel router, any laptop.** Turn it on, join the laptop to it, and set `config.json` to its name and password.
3. **Start the app**, then **Open TV screen** and put it on the TV or a second window.
4. **Five phones** (aim for 3 Android and 2 iPhone, including one old phone): scan code 1, then code 2, then send **5 photos and 1 video** each.
5. **Read the check page.** Each phone appears in the arrivals table with its model, browser, time taken and speed.
6. **Drop test.** Start a big video, walk out of Wi-Fi range for 10 seconds, walk back. It should continue from where it stopped. Nothing is sent twice.

**Pass:** every phone opens the page, and 5 photos arrive in under 60 seconds.

Send me this back:

| Phone | Joined via QR? | Page opened? | "No internet" prompt? | 5 photos took | Video OK? |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

Plus: which network mode you used, and whether Windows Mobile hotspot started with Wi-Fi off.

## What it does already

- Uploads go in 2 MB pieces and resume after a dropped connection. Tested by killing the server at 21% of a 40 MB file: the copy on the laptop was byte-identical.
- The same photo sent twice is saved once (checked by SHA-256).
- Only photo and video types are accepted (jpg, png, heic, webp, gif, mp4, mov, m4v, 3gp, webm). Default limit is 1 GB per file (`max_file_mb`).
- File names are cleaned so nothing can be written outside the review folder.
- Each file gets a `.json` note beside it: guest, event, message, phone, time taken, SHA-256.
- Phones can only reach the send page. The check page, TV screen and file list answer only on the laptop itself.

## Files

```
chhobighor.py        the app
config.json          names, events, Wi-Fi details, port, folder
web/guest.html       the page guests see
web/share.html       the TV screen with the two QR codes
web/check.html       the phone test page (laptop only)
web/vendor/          QR code library (MIT, Kazuhiko Arase)
tests/               python -m unittest discover -s tests
start_windows.bat    double-click launcher (Windows)
start_mac.command    double-click launcher (Mac)
build_windows.bat    optional: makes a single Chhobighor.exe with PyInstaller
```

`build_windows.bat` needs internet once, to install PyInstaller, on the machine you build on. I couldn't test it here (no Windows), so try it once before the wedding week.

## Not in this stage

The player, library, groups, review and approve screens, auto-grouping, collages, frames and the setup wizard. These come next, per the PRD, once this test passes.
