#!/usr/bin/env python3
"""Chhobighor (ছবিঘর) — offline wedding photo wall.

Runs a small web server on this laptop. Guests' phones join the same Wi-Fi
(the laptop's hotspot, a phone hotspot or a travel router), scan a QR code and
send photos and videos at full quality. Everything lands in the _review folder.
The couple's team approves items on the laptop's review screen; approved items
move to library/<event>/ and play on the TV wall. Rejected items go to _rejected.

Python standard library only: no pip installs, works offline.
"""

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import html
import ipaddress
import json
import math
import mimetypes
import operator
import os
import posixpath
import re
import secrets
import shutil
import socket
import socketserver
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import zipfile
from urllib.parse import parse_qs, quote, unquote, urlparse

VERSION = "1.0.0"

# Where bundled files (web/) live, and where the user's files (config, data) live.
if getattr(sys, "frozen", False):  # PyInstaller one-file build
    RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    HOME_DIR = os.path.dirname(sys.executable)
else:
    RES_DIR = os.path.dirname(os.path.abspath(__file__))
    HOME_DIR = RES_DIR
WEB_DIR = os.path.join(RES_DIR, "web")

DEFAULT_CONFIG = {
    "couple": "Our wedding",
    "events": [],
    "wifi_name": "Chhobighor",
    "wifi_password": "",
    "port": 8080,
    "folder": "ChhobighorData",
    "max_file_mb": 1024,
    "wall_photo_seconds": 8,
    "wall_video_max_seconds": 60,
    "moment_gap_minutes": 45,
    "guest_gallery": "off",        # starting value; the Library screen changes it at runtime
    "gallery_zip_max_mb": 500,
    "wall_frame": "none",
    "wall_collage_every": 6,       # a collage slide after every N single slides; 0 = never
    "wall_captions": True,         # guest name and message on the TV (never shown when empty)
    "backup_folder": "",           # optional: where "Back up" copies to (e.g. a folder on a USB drive)
    "music_folder": "",            # optional: songs the TV wall plays under photos
    "wall_sound": True,            # any sound at all from the TV wall (music and video sound)
    "music_volume": 60,
    "video_volume": 100,
    "music_shuffle": True,
    "guest_language": "en",        # guests' phone pages open in this language; each guest can switch
    "event_date": "",              # optional, YYYY-MM-DD: shown on the guest gallery
    "gallery_theme": "ivory",      # the guest gallery's look: ivory, light or dark
    "album_target": 0,             # how many photos the album holds; the Library counts ★ picks against it (0 = none)
    "ftp_enabled": False,          # receive photos from a camera over Wi-Fi (FTP)
    "ftp_port": 2121,
    "ftp_user": "camera",
    "ftp_password": "",            # made up when the receiver is first switched on
    "ftp_from": "",                # shown as the sender, e.g. the photographer's name
    "ftp_event": "",               # event for photos not in a folder named after one
    "ftp_dest": "approved",        # approved (straight to the wall) or review
    "face_search": False,          # "Find me": guests find photos they're in with a selfie
    "face_match": 45,              # how close a face must be to the selfie (distance x 100; lower is stricter)
    "face_people": False,          # the Library's People view: faces in photos grouped, and named by the couple
}

INDEX_FORMAT = 1
WALL_FIELDS = ("id", "url", "kind", "ext", "guest", "event", "note", "taken_at", "thumb", "audio",
               "likes")  # guests' hearts: loved photos anchor collages more often
# Audio the browsers on a Windows/Mac laptop can all play.
MUSIC_EXT = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg",
             ".oga": "audio/ogg", ".opus": "audio/ogg", ".wav": "audio/wav", ".flac": "audio/flac",
             ".weba": "audio/webm"}
FRAMES = ("none", "classic", "polaroid", "custom")
LANGUAGES = ("en", "bn", "hi")    # English, Bengali, Hindi: web/i18n.js has the guest pages' text
GALLERY_THEMES = ("ivory", "light", "dark")
COVER_MAX = 3 * 1024 * 1024        # the gallery cover the laptop browser draws (about 1600 px)
FRAME_MAX = 10 * 1024 * 1024

# What the setup screen may change, and the allowed values. Port and folder need
# a restart, so they are shown but not editable there.
INT_RANGES = {
    "max_file_mb": (10, 4096), "wall_photo_seconds": (3, 60), "wall_video_max_seconds": (5, 600),
    "moment_gap_minutes": (5, 480), "gallery_zip_max_mb": (50, 4096), "wall_collage_every": (0, 50),
    "music_volume": (0, 100), "video_volume": (0, 100), "album_target": (0, 1000),
    "ftp_port": (1025, 65535), "face_match": (35, 60),
}
BOOLS = ("wall_captions", "wall_sound", "music_shuffle", "ftp_enabled", "face_search", "face_people")
FTP_TEXT = ("ftp_user", "ftp_password", "ftp_from", "ftp_event", "ftp_dest")
FOLDER_KEYS = ("backup_folder", "music_folder")  # checked (and created if missing) when saved
EDITABLE = ("couple", "events", "wifi_name", "wifi_password", "wall_frame", "guest_language",
            "event_date", "gallery_theme") + FOLDER_KEYS + BOOLS + tuple(INT_RANGES) + FTP_TEXT


def validate_config(body):
    """Check a partial settings update from the setup screen. Returns (clean, errors)."""
    clean, errors = {}, []
    if not isinstance(body, dict) or not body:
        return {}, ["Send the settings as a JSON object."]
    for key in body:
        if key not in EDITABLE:
            errors.append("%s can't be changed here." % key)
    if "couple" in body:
        v = body["couple"].strip() if isinstance(body["couple"], str) else ""
        if not 1 <= len(v) <= 60:
            errors.append("Names: 1 to 60 characters.")
        clean["couple"] = v
    if "events" in body:
        evs, seen = body["events"], set()
        if not isinstance(evs, list) or len(evs) > 12:
            errors.append("Events: a list of up to 12.")
            evs = []
        out = []
        for e in evs:
            e = e.strip() if isinstance(e, str) else ""
            if not 1 <= len(e) <= 40:
                errors.append("Each event needs 1 to 40 characters.")
            elif e.lower() in seen:
                errors.append("Event \"%s\" is listed twice." % e)
            else:
                seen.add(e.lower())
                out.append(e)
        clean["events"] = out
    if "wifi_name" in body:
        v = body["wifi_name"] if isinstance(body["wifi_name"], str) else ""
        if not 1 <= len(v.encode("utf-8")) <= 32:
            errors.append("Wi-Fi name: 1 to 32 characters (bytes), exactly as the hotspot shows it.")
        clean["wifi_name"] = v
    if "wifi_password" in body:
        v = body["wifi_password"] if isinstance(body["wifi_password"], str) else None
        if v is None or (v and not 8 <= len(v) <= 63):
            errors.append("Wi-Fi password: 8 to 63 characters, or empty for an open network.")
        clean["wifi_password"] = v or ""
    if "wall_frame" in body:
        if body["wall_frame"] not in FRAMES:
            errors.append("Frame must be one of: %s." % ", ".join(FRAMES))
        clean["wall_frame"] = body["wall_frame"]
    if "event_date" in body:
        v = body["event_date"]
        ok = v == ""
        if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}$", v):
            try:
                ok = 2000 <= dt.date.fromisoformat(v).year <= 2100
            except ValueError:
                ok = False
        if not ok:
            errors.append("Wedding date: a date like 2026-12-14, or empty.")
        clean["event_date"] = v
    if "gallery_theme" in body:
        if body["gallery_theme"] not in GALLERY_THEMES:
            errors.append("Gallery look must be one of: %s." % ", ".join(GALLERY_THEMES))
        clean["gallery_theme"] = body["gallery_theme"]
    if "guest_language" in body:
        if body["guest_language"] not in LANGUAGES:
            errors.append("Guest page language must be one of: %s." % ", ".join(LANGUAGES))
        clean["guest_language"] = body["guest_language"]
    if "ftp_user" in body:
        v = body["ftp_user"]
        if not isinstance(v, str) or not FTP_USER_RE.match(v):
            errors.append("Camera user name: 1 to 32 letters, digits, dots, dashes or underscores.")
        clean["ftp_user"] = v
    if "ftp_password" in body:
        v = body["ftp_password"]
        if not isinstance(v, str) or (v and not FTP_PASSWORD_RE.match(v)):
            errors.append("Camera password: 6 to 32 letters, digits or symbols, no spaces (or empty to make one up).")
        clean["ftp_password"] = v
    for key, label in (("ftp_from", "Camera photos' sender"), ("ftp_event", "Camera photos' event")):
        if key in body:
            v = body[key].strip() if isinstance(body[key], str) else None
            if v is None or len(v) > 40:
                errors.append("%s: up to 40 characters." % label)
            clean[key] = v or ""
    if "ftp_dest" in body:
        if body["ftp_dest"] not in ("approved", "review"):
            errors.append("Camera photos go to approved or review.")
        clean["ftp_dest"] = body["ftp_dest"]
    for key in FOLDER_KEYS:  # checked further (created, writable) when saved
        if key in body:
            v = body[key]
            if not isinstance(v, str) or len(v) > 240 or "\0" in v:
                errors.append("%s: a folder path, or empty." % key.replace("_", " ").capitalize())
            clean[key] = v.strip() if isinstance(v, str) else ""
    for key in BOOLS:
        if key in body:
            if not isinstance(body[key], bool):
                errors.append("%s: true or false." % key.replace("_", " "))
            clean[key] = body[key]
    for key, (lo, hi) in INT_RANGES.items():
        if key in body:
            v = body[key]
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                errors.append("%s: a whole number from %d to %d." % (key.replace("_", " "), lo, hi))
            clean[key] = v
    return clean, errors

GALLERY_MODES = ("off", "favourites", "all")
THUMB_MAX = 1536 * 1024
THUMB_LEASE_SECONDS = 90
# Smart review. thumbs.js measures each photo at 512 px (long edge): "sharp" is the
# Laplacian variance of its sharpest cells, "dhash" a 64-bit difference hash.
# Calibrated on real photos: sharp ones scored 120+ (even soft art, even measured from
# the preview), versions blurred by 0.4% of their width or more scored under 40.
BLUR_LIMIT = 40.0
SIMILAR_BITS = 10          # dHash bits that may differ: a 2-5% camera shift moves 1-16, other photos ~28
SIMILAR_COLORS = 12        # mean colour difference (0-255) over the 4x4 grid: a burst ~1, other scenes 19+
SIMILAR_SECONDS = 120      # ...and only between photos taken this close together
SIMILAR_MAX = 20           # a longer burst starts a new group (keeps grouping fast, and choices sane)
DHASH_RE = re.compile(r"^[0-9a-f]{16}$")
COLORS_RE = re.compile(r"^[0-9a-f]{96}$")   # 4x4 cells x RGB, 2 hex digits each

ALLOWED_EXT = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".webp", ".gif",
    ".mp4", ".mov", ".m4v", ".3gp", ".webm",
}
TYPE_EXT = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/heic": ".heic", "image/heif": ".heif",
    "image/webp": ".webp", "image/gif": ".gif", "video/mp4": ".mp4", "video/quicktime": ".mov",
    "video/x-m4v": ".m4v", "video/3gpp": ".3gp", "video/webm": ".webm",
}
EXT_TYPE = {ext: mime for mime, ext in TYPE_EXT.items()}
EXT_TYPE[".jpeg"] = "image/jpeg"
EXT_TYPE.update(MUSIC_EXT)
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".3gp", ".webm"}
CHUNK_MAX = 8 * 1024 * 1024
IMPORT_MAX = 64 * 1024 * 1024 * 1024  # laptop imports: big camera videos are fine
MEDIA_BLOCK = 1024 * 1024
JSON_MAX = 1024 * 1024
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
MEDIA_RE = re.compile(r"^/media/([0-9a-f]{64})$")
THUMB_RE = re.compile(r"^/thumb/([0-9a-f]{64})$")
QUALITY_RE = re.compile(r"^/api/quality/([0-9a-f]{64})$")
THUMB_POST_RE = re.compile(r"^/api/thumbs/([0-9a-f]{64})(/failed)?$")
MINE_RE = re.compile(r"^/mine/([0-9a-f]{64})/thumb$")
FIND_RE = re.compile(r"^/mine/([0-9a-f]{64})/photo$")   # a photo "Find me" matched: only that guest's matches
FACES_RE = re.compile(r"^/api/faces/([0-9a-f]{64})$")
SELFIE_RE = re.compile(r"^/api/selfie/([0-9a-f]{32})(\.jpg)?$")
FACE_VENDOR_RE = re.compile(r"^/vendor/face/([a-z0-9_.-]+)$")
# The face model, vendored from @vladmandic/face-api 1.7.15 (MIT): web/vendor/face/
FACE_FILES = ("face-api.js", "ssd_mobilenetv1_model-weights_manifest.json", "ssd_mobilenetv1_model.bin",
              "face_landmark_68_model-weights_manifest.json", "face_landmark_68_model.bin",
              "face_recognition_model-weights_manifest.json", "face_recognition_model.bin")
FACE_LEASE_SECONDS = 180    # a laptop page reading a photo's faces (the first also loads the model)
FACES_PER_PHOTO = 60
SELFIE_ANGLES = ("front", "left", "right")  # one selfie each: a face turned away still matches
SELFIE_MAX = 3 * 1024 * 1024
ALBUM_PLAN_MAX = 512 * 1024        # the album page's layout (album.json)
SPREAD_MAX = 80 * 1024 * 1024      # one spread as a 300-dpi JPEG
SPREADS_MAX = 500
REEL_MAX = 4 * 1024 * 1024 * 1024  # a highlight reel the laptop browser recorded
REEL_TYPES = {"video/mp4": ".mp4", "video/webm": ".webm"}
REEL_SHAPES = ("16x9", "9x16")
SPREAD_FILE_RE = re.compile(r"^spread-\d{3}\.jpg$")
SELFIES_WAITING_MAX = 60    # the laptop's queue; a phone told "busy" tries again by itself
SELFIE_MIN_FACE = 0.12      # the face must be at least this share of the selfie's width ...
SELFIE_CROWD = 0.45         # ... and no other face this big (share of its area): "just you, please"
SELFIE_SAME_MAX = 0.62      # an angle this far from the guest's other selfies is someone else
MATCH_KEEP = 0.60           # distances kept in the match index (the loosest face_match allowed)
# People in the Library: as a photo's faces are read, each joins the group of faces it is
# nearest to (or starts one), and the couple names groups. Groups are saved with the faces,
# so nothing is ever compared again in bulk (grouping 9,000 faces at once took 15 s).
PEOPLE_SAME = 0.42          # one person across photos (a selfie read 0.32 from its photo; the closest two people 0.46)
PEOPLE_GUESS = 0.50         # an unnamed group this close to a named one is offered as "Is this Riya?"
PEOPLE_MIN_FACE = 0.04      # narrower faces (a share of the photo's width) aren't grouped: the crowd behind
PEOPLE_MIN_PHOTOS = 2       # an unnamed group is offered once it is in this many photos
PEOPLE_SUGGEST = 24         # unnamed groups sent to the Library at a time
PEOPLE_NAME_MAX = 40
PEOPLE_MAX = 500
FACE_ID_RE = re.compile(r"^[0-9a-f]{64}\.\d{1,6}$")   # a face, and the group it started: "<photo sha>.<n>"
PERSON_ID_RE = re.compile(r"^([0-9a-f]{12}|f[0-9a-f]{64})$")  # named by the couple, or "f" + a Find me phone
# Videos are read for faces too, in a few frames (web/faces.js); a video face's box has a
# fifth number, the second of the video it was seen at, so the Library can cut it out.
VIDEO_FACE_SECONDS_MAX = 24 * 3600
# A person's phone link: the couple shares one person's photos and videos with a secret
# link (/p/<token>), shown as a QR in the Library. Revoked with "Stop sharing".
SHARE_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")
SHARE_PAGE_RE = re.compile(r"^/p/([0-9a-f]{32})$")
SHARE_API_RE = re.compile(r"^/api/p/([0-9a-f]{32})$")
SHARE_ITEM_RE = re.compile(r"^/p/([0-9a-f]{32})/(zip|[0-9a-f]{64})(/thumb)?$")
# "My photos": each phone keeps a random id (web/device.js: localStorage, mirrored in
# this cookie so <img> requests carry it). Sidecars keep only its SHA-256 ("owners").
DEVICE_COOKIE = "chg_dev"
DEVICE_RE = re.compile(r"^[A-Za-z0-9_-]{22,64}$")
OWNERS_MAX = 8             # phones that sent the same photo (a forwarded picture)
# Guest hearts in the gallery: one per phone per photo, in <data>/likes.json.
LIKES_PER_MINUTE = 40      # per phone id ...
LIKES_PER_MINUTE_IP = 120  # ... and per address, so a phone can't mint ids to stuff the count
GALLERY_RE = re.compile(r"^/g/([0-9a-f]{64})(/thumb)?$")
MUSIC_RE = re.compile(r"^/music/([0-9a-f]{16})$")
RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
DETAILS_MAX = 300   # items per /api/items/details request
WIN_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}

# An item's status is the folder it sits in. "approved" items live in library/<event>/.
STATUSES = ("review", "approved", "rejected")

# Pages a guest's phone may load. Anything else is laptop-only.
GUEST_FILES = {"/": "guest.html", "/send": "guest.html", "/gallery": "gallery.html", "/welcome": "welcome.html",
               "/mine": "mine.html", "/find": "mine.html"}
LAPTOP_FILES = {"/": "review.html", "/review": "review.html", "/check": "check.html",
                "/share": "share.html", "/wall": "wall.html", "/library": "library.html",
                "/gallery": "gallery.html", "/thumbs.js": "thumbs.js", "/faces.js": "faces.js",
                "/album": "album.html", "/layout.js": "layout.js", "/reel": "reel.html", "/setup": "setup.html",
                "/import": "import.html", "/welcome": "welcome.html", "/print": "print.html", "/mine": "mine.html", "/find": "mine.html", "/ui.js": "ui.js", "/ui.css": "ui.css"}
VENDOR_FILES = {"/vendor/qrcode.js": "vendor/qrcode.js", "/i18n.js": "i18n.js", "/device.js": "device.js", "/favicon.svg": "favicon.svg", "/favicon.ico": "favicon.svg",
                "/brand.css": "brand.css", "/guest-ui.js": "guest-ui.js"}
# The brand's title fonts (web/vendor/fonts, OFL), for phones and the laptop. Cached: they never change.
FONT_FILES = ("rozha-latin.woff2", "rozha-devanagari.woff2", "galada-bengali.woff2")


# ---------------------------------------------------------------- helpers

def load_config(path):
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            cfg.update(json.load(fh))
    return cfg


def safe_name(name, limit=80):
    """Keep a readable file name but strip anything that could escape the folder."""
    name = os.path.basename(name.replace("\\", "/"))
    name = re.sub(r"[^\w.\- ]+", "_", name, flags=re.UNICODE).strip(" ._")
    if not name:
        name = "file"
    stem, ext = os.path.splitext(name)
    return stem[: max(1, limit - len(ext))] + ext.lower()


def device_from_ua(ua):
    ua = ua or ""
    if "iPhone" in ua:
        dev = "iPhone"
    elif "iPad" in ua:
        dev = "iPad"
    elif "Android" in ua:
        m = re.search(r"Android [\d.]+; ([^;)]+)", ua)
        dev = "Android" + (" · " + m.group(1).strip() if m and m.group(1).strip() not in ("K", "wv") else "")
    elif "Macintosh" in ua:
        dev = "Mac"
    elif "Windows" in ua:
        dev = "Windows"
    else:
        dev = "Other"
    if "SamsungBrowser" in ua:
        br = "Samsung Internet"
    elif "CriOS" in ua or ("Chrome" in ua and "Edg" not in ua):
        br = "Chrome"
    elif "Edg" in ua:
        br = "Edge"
    elif "FxiOS" in ua or "Firefox" in ua:
        br = "Firefox"
    elif "Safari" in ua:
        br = "Safari"
    else:
        br = "Browser"
    return dev + " · " + br


def folder_name(text, fallback="Unsorted"):
    """A safe single folder name for an event (guest-supplied text)."""
    name = re.sub(r"[^\w\- ]+", "_", text or "", flags=re.UNICODE).strip(" ._-")[:40].strip()
    if not name:
        return fallback
    if name.upper() in WIN_RESERVED:
        name = "_" + name
    return name


def reserve_path(folder, base):
    """Claim a free file name in `folder` by creating it empty (O_EXCL), so two
    threads can never pick the same name. The caller then os.replace()s over it."""
    stem, ext = os.path.splitext(base)
    n = 0
    while True:
        name = base if n == 0 else "%s-%d%s" % (stem, n, ext)
        path = os.path.join(folder, name)
        if not os.path.exists(path + ".json"):
            try:
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                return path
            except FileExistsError:
                pass
        n += 1


def replace_retry(src, dst, tries=6):
    """os.replace, retried briefly: on Windows a file being read is locked for a moment."""
    for i in range(tries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.1)


def write_json(path, data, compact=False):
    """Write a sidecar atomically so a crash never leaves half a .json file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        if compact:
            json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    replace_retry(tmp, path)


def file_sig(path):
    """[mtime_ns, size] of a file, as the startup index records it (None if it's gone)."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size]


def content_disposition(name):
    """attachment; with an ASCII fallback and the full UTF-8 name (RFC 6266/5987)."""
    ascii_name = re.sub(r'[^A-Za-z0-9._ -]+', "_", name).strip() or "download"
    return "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (ascii_name, quote(name, safe=""))


def download_name(meta, ext, couple=""):
    """A friendly file name for a guest download, e.g. Sneha-Subhadip_Haldi_20251214-180509_Riya.jpg."""
    when = (meta.get("taken_at") or "").replace("-", "").replace(":", "").replace("T", "-")
    parts = [safe_name(couple, 30).replace(" ", "-") if couple else "", folder_name(meta.get("event"), ""),
             when, safe_name(meta.get("guest") or "", 24).replace(" ", "-")]
    return "_".join(p for p in parts if p) + ext


def valid_ids(ids):
    return isinstance(ids, list) and len(ids) <= 10000 and all(isinstance(i, str) and SHA_RE.match(i) for i in ids)


def now_iso():
    return dt.datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- offline Wi-Fi and auto-open

_INTERNET_CACHE = {"at": 0.0, "value": None}


def internet_status(max_age=20):
    """Does this laptop itself have internet? Asks Windows' own network status
    (the same check behind the taskbar icon) without sending anything online.
    Returns {"online": True/False/None, "via": [adapter names]}; None = unknown (not Windows)."""
    now = time.time()
    if now - _INTERNET_CACHE["at"] < max_age and _INTERNET_CACHE["value"] is not None:
        return _INTERNET_CACHE["value"]
    result = {"online": None, "via": []}
    if os.name == "nt":
        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
               "Get-NetConnectionProfile | ForEach-Object { $_.InterfaceAlias + '|' + $_.Name + '|' + "
               "$_.IPv4Connectivity + '|' + $_.IPv6Connectivity }"]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=8,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            via = []
            for line in out.splitlines():
                parts = line.strip().split("|")
                if len(parts) == 4 and "Internet" in (parts[2], parts[3]):
                    via.append(parts[1] or parts[0])
            result = {"online": bool(via), "via": via}
        except (OSError, subprocess.SubprocessError):
            pass
    _INTERNET_CACHE.update(at=now, value=result)
    return result


# The addresses phones fetch to test "is there internet?". On the laptop's Windows
# hotspot, phones' DNS goes through the laptop and follows its hosts file, so
# pointing these at the laptop makes each phone ask our web server (port 80).
# Answering with a redirect makes the phone pop up its "Sign in to Wi-Fi" page.
# Windows' own checks (msftconnecttest) are left alone so the laptop isn't affected.
CAPTIVE_HOSTS = (
    "connectivitycheck.gstatic.com", "connectivitycheck.android.com", "clients1.google.com",
    "clients3.google.com", "captive.apple.com", "www.appleiphonecell.com", "www.itools.info",
    "www.ibook.info", "www.airport.us", "www.thinkdifferent.us", "connectivitycheck.platform.hicloud.com",
    "connect.rom.miui.com", "connectivitycheck.samsung.com", "detectportal.firefox.com", "nmcheck.gnome.org",
)
HOSTS_BEGIN = "# chhobighor-begin: phones open the wedding page when they join the hotspot"
HOSTS_END = "# chhobighor-end"
APPLE_SUCCESS = b"<HTML><HEAD><TITLE>Success</TITLE></HEAD><BODY>Success</BODY></HTML>"
WELCOME_HOURS = 12


def hosts_path():
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "drivers", "etc", "hosts")


def hosts_without_block(text):
    """The hosts file with our block (if any) removed; everything else untouched."""
    out, skipping = [], False
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped == HOSTS_BEGIN:
            skipping = True
            continue
        if skipping and stripped == HOSTS_END:
            skipping = False
            continue
        if not skipping:
            out.append(line)
    return "".join(out)


def hosts_with_block(text, ip):
    ipaddress.IPv4Address(ip)  # refuse anything that isn't a plain IPv4 address
    base = hosts_without_block(text)
    nl = "\r\n" if "\r\n" in text or not text else "\n"
    if base and not base.endswith(("\n", "\r")):
        base += nl
    block = [HOSTS_BEGIN] + ["%s %s" % (ip, h) for h in CAPTIVE_HOSTS] + [HOSTS_END]
    return base + nl.join(block) + nl


def hosts_block_ip(text):
    """The IP our block points phones at, or None if the block isn't there."""
    inside = False
    for line in text.splitlines():
        s = line.strip()
        if s == HOSTS_BEGIN:
            inside = True
        elif s == HOSTS_END:
            inside = False
        elif inside and s and not s.startswith("#"):
            return s.split()[0]
    return None


def read_hosts():
    try:
        with open(hosts_path(), "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def apply_hosts(on, ip=None, path=None):
    """Add or remove our block. Needs administrator rights on Windows; run via
    `chhobighor.py --hosts on --ip X` from an elevated process."""
    path = path or hosts_path()
    try:
        with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
            text = fh.read()
    except FileNotFoundError:
        text = ""
    new = hosts_with_block(text, ip) if on else hosts_without_block(text)
    if new != text:
        backup = path + ".chhobighor-backup"
        if text and not os.path.exists(backup):
            with open(backup, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(new)
    if os.name == "nt":
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return new


def elevate_hosts(on, ip):
    """Ask Windows (UAC prompt on the laptop) to run our hosts editor as administrator."""
    if os.name != "nt":
        raise OSError("Auto-open is set up through the Windows hotspot only.")
    args = ["--hosts", "on" if on else "off"] + (["--ip", ip] if on else [])
    if getattr(sys, "frozen", False):
        exe, arglist = sys.executable, " ".join(args)
    else:
        exe, arglist = sys.executable, '"%s" %s' % (os.path.abspath(__file__), " ".join(args))
    ps = "Start-Process -Verb RunAs -WindowStyle Hidden -FilePath '%s' -ArgumentList '%s'" % (
        exe.replace("'", "''"), arglist.replace("'", "''"))
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def captive_success(host, path):
    """What each phone OS expects from its check when the network is fine."""
    if "generate_204" in path or "gen_204" in path:
        return 204, b"", "text/plain"
    if host == "detectportal.firefox.com":
        return 200, b"success\n", "text/plain"
    if host in ("captive.apple.com", "www.appleiphonecell.com", "www.itools.info", "www.ibook.info",
                "www.airport.us", "www.thinkdifferent.us") or path.endswith(("hotspot-detect.html", "success.html")):
        return 200, APPLE_SUCCESS, "text/html"
    return 204, b"", "text/plain"


# ---------------------------------------------------------------- USB backup

def list_drives(data_root):
    """Drives a backup could go to: everything but the drive holding the data folder.
    USB sticks/cards first. A drive inside this laptop is listed but flagged, since a
    backup on the same machine doesn't survive the laptop being lost or broken."""
    out = []
    data_root = os.path.abspath(data_root)
    if os.name == "nt":
        import ctypes
        import string
        k = ctypes.windll.kernel32
        mask = k.GetLogicalDrives()
        data_drive = os.path.splitdrive(data_root)[0].upper()
        system = os.environ.get("SystemDrive", "C:").upper()
        for i, letter in enumerate(string.ascii_uppercase):
            if not (mask >> i) & 1 or letter + ":" == data_drive:
                continue
            root = letter + ":\\"
            kind = k.GetDriveTypeW(root)
            if kind not in (2, 3):  # DRIVE_REMOVABLE, DRIVE_FIXED (external disks often report fixed)
                continue
            try:
                usage = shutil.disk_usage(root)  # fails for an empty card reader
            except OSError:
                continue
            buf = ctypes.create_unicode_buffer(261)
            k.GetVolumeInformationW(root, buf, 261, None, None, None, None, 0)
            # Windows calls both internal partitions and USB hard disks "fixed"; the bus tells them apart.
            external = kind == 2 or _drive_bus_external(letter)
            out.append({"path": root, "label": buf.value, "kind": "usb" if external else "drive",
                        "internal": letter + ":" == system or external is False,
                        "free": usage.free, "total": usage.total})
    else:
        try:
            data_dev = os.stat(data_root).st_dev
        except OSError:
            data_dev = None
        user = os.environ.get("USER", "")
        for base in ("/Volumes", "/media/" + user, "/run/media/" + user):
            try:
                names = sorted(os.listdir(base))
            except OSError:
                continue
            for name in names:
                path = os.path.join(base, name)
                try:
                    if not os.path.ismount(path) or os.stat(path).st_dev == data_dev:
                        continue
                    usage = shutil.disk_usage(path)
                except OSError:
                    continue
                out.append({"path": path, "label": name, "kind": "drive", "internal": False,
                            "free": usage.free, "total": usage.total})
    out.sort(key=lambda d: (d["internal"], d["kind"] != "usb", d["path"]))
    return out


def list_music(folder):
    """Songs in the music folder and its sub-folders, in name order:
    [(id, title, path)]. The id is stable for a file's place in the folder."""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    for dirpath, dirnames, files in os.walk(folder):
        dirnames[:] = sorted((d for d in dirnames if not d.startswith((".", "$"))), key=str.lower)
        for name in sorted(files, key=str.lower):
            if name.startswith(".") or os.path.splitext(name)[1].lower() not in MUSIC_EXT:
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, folder).replace("\\", "/")
            title = re.sub(r"[_]+", " ", os.path.splitext(name)[0]).strip() or name
            out.append((hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16], title, path))
    return out


def music_tracks(app, max_age=20.0):
    """The music folder's songs, re-listed at most every `max_age` seconds."""
    folder = app["config"].get("music_folder") or ""
    cache = app.setdefault("music_cache", {"folder": None, "at": 0.0, "tracks": [], "by_id": {}})
    if cache["folder"] != folder or time.time() - cache["at"] > max_age:
        tracks = list_music(folder)
        cache.update(folder=folder, at=time.time(), tracks=tracks, by_id={t[0]: t[2] for t in tracks})
    return cache


def resolve_folder(path):
    """A folder setting as an absolute path; a relative one is next to the app."""
    path = os.path.expandvars(os.path.expanduser((path or "").strip().strip('"')))
    return os.path.abspath(path if os.path.isabs(path) else os.path.join(HOME_DIR, path))


def is_inside(child, parent):
    c = os.path.normcase(os.path.abspath(child)).rstrip("\\/")
    p = os.path.normcase(os.path.abspath(parent)).rstrip("\\/")
    return c == p or c.startswith(p + os.sep)


def folder_problem(path, avoid=()):
    """Why `path` can't be used for photos or backups (None if fine). Creates the
    folder and its parents if missing, and proves it can be written to."""
    if not path or len(path) > 240 or "\0" in path:
        return "Enter a folder, for example D:\\Wedding photos."
    if os.path.dirname(path.rstrip("\\/")) == path.rstrip("\\/") or os.path.splitdrive(path)[1] in ("", "\\", "/"):
        return "Choose a folder, not the whole drive (for example %s)." % os.path.join(path, "Chhobighor")
    system = os.environ.get("SystemRoot")
    if (system and is_inside(path, system)) or is_inside(path, WEB_DIR):
        return "That folder belongs to Windows or the app. Choose another."
    for label, other in avoid:
        if other and (is_inside(path, other) or is_inside(other, path)):
            return "It can't be inside the %s, or contain it." % label
    if os.path.exists(path) and not os.path.isdir(path):
        return "That is a file, not a folder."
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".chhobighor-write-test")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
    except OSError as err:
        return "Can't create or write to that folder (%s). Is the drive plugged in?" % (err.strerror or err)
    return None


def pick_folder(title="Choose a folder", start=""):
    """Show the laptop's own folder picker and return the chosen path, or "" if the
    person cancelled. The server runs on the laptop, so the window opens there.
    Windows (PowerShell + WinForms) and Mac (osascript) only; raises OSError elsewhere."""
    if os.name == "nt":
        script = (
            "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
            "Add-Type -AssemblyName System.Windows.Forms;"
            "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
            "$d.Description=$env:CHG_TITLE;$d.ShowNewFolderButton=$true;"
            "if($env:CHG_START -and (Test-Path -LiteralPath $env:CHG_START)){$d.SelectedPath=$env:CHG_START};"
            "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false};"
            "if($d.ShowDialog($o) -eq 'OK'){[Console]::Out.Write($d.SelectedPath)}")
        env = dict(os.environ, CHG_TITLE=title, CHG_START=start or "")
        out = subprocess.run(["powershell", "-NoProfile", "-STA", "-NonInteractive", "-Command", script],
                             capture_output=True, env=env, timeout=600,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return out.stdout.decode("utf-8", "replace").strip()
    if sys.platform == "darwin":
        out = subprocess.run(["osascript", "-e", 'POSIX path of (choose folder with prompt "%s")'
                              % title.replace('"', "'")], capture_output=True, timeout=600)
        return out.stdout.decode("utf-8", "replace").strip()
    raise OSError("No folder picker on this system: type the folder's path instead.")


def import_places(drives):
    """Folders photos usually come from, for the import screen's suggestions."""
    home, out = os.path.expanduser("~"), []
    for name in ("Pictures", "Videos", "Downloads", "Desktop", "OneDrive\\Pictures" if os.name == "nt" else "Movies"):
        p = os.path.join(home, name)
        if os.path.isdir(p):
            out.append({"path": p, "label": name.split("\\")[-1]})
    for d in drives:
        root = d["path"]
        dcim = os.path.join(root, "DCIM")
        out.append({"path": dcim if os.path.isdir(dcim) else root,
                    "label": ("Camera card " if os.path.isdir(dcim) else "Drive ") + (d.get("label") or root)})
    return out


def music_folder_problem(path):
    """Songs are only read, so any existing folder will do (even a whole USB stick or a
    read-only drive). A missing one is created, ready for songs to be copied in."""
    if not path or len(path) > 240 or "\0" in path:
        return "Enter a folder, for example D:\\Wedding songs."
    if os.path.isdir(path):
        return None
    if os.path.exists(path):
        return "That is a file, not a folder."
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as err:
        return "Can't find or create that folder (%s). Is the drive plugged in?" % (err.strerror or err)
    return None


def folder_info(path):
    """Free space and whether a folder is on a drive inside this laptop (for the UI)."""
    probe = path
    while probe and not os.path.exists(probe) and os.path.dirname(probe) != probe:
        probe = os.path.dirname(probe)
    try:
        free = shutil.disk_usage(probe).free
    except OSError:
        free = None
    internal, kind = False, "drive"
    if os.name == "nt" and os.path.splitdrive(path)[0][1:] == ":":
        letter = os.path.splitdrive(path)[0][0].upper()
        external = _drive_bus_external(letter)
        kind = "usb" if external else "drive"
        internal = external is False or letter + ":" == os.environ.get("SystemDrive", "C:").upper()
    return {"path": path, "exists": os.path.isdir(path), "free": free, "kind": kind, "internal": internal}


def _drive_bus_external(letter):
    """True if the drive is on USB / SD / FireWire, False if it is on an internal bus
    (SATA, NVMe, ...), None if Windows wouldn't say. Asks the volume for its
    STORAGE_DEVICE_DESCRIPTOR (IOCTL_STORAGE_QUERY_PROPERTY); no admin rights needed."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    k.CreateFileW.restype = wintypes.HANDLE
    handle = k.CreateFileW("\\\\.\\%s:" % letter, 0, 3, None, 3, 0, None)  # share read|write, OPEN_EXISTING
    if not handle or handle == wintypes.HANDLE(-1).value:
        return None
    try:
        query = struct.pack("<III", 0, 0, 0)  # StorageDeviceProperty, PropertyStandardQuery
        out, got = ctypes.create_string_buffer(512), wintypes.DWORD()
        if not k.DeviceIoControl(wintypes.HANDLE(handle), 0x2D1400, query, len(query), out, 512,
                                 ctypes.byref(got), None) or got.value < 32:
            return None
        bus = struct.unpack_from("<I", out.raw, 28)[0]  # STORAGE_DEVICE_DESCRIPTOR.BusType
        return bus in (4, 7, 12, 13)  # 1394, USB, SD, MMC
    finally:
        k.CloseHandle(wintypes.HANDLE(handle))


BACKUP_README = """Chhobighor backup
=================

Every photo and video guests sent, with a .json note beside each one
(who sent it, which event, their message, when it was taken).

  library\\<event>\\   approved
  _review\\           not yet reviewed when this backup was made
  _rejected\\         rejected (kept, just in case)

To restore: copy these folders into the ChhobighorData folder next to the
app and start it. To just look at the photos: open the folders.
"""


class Backup:
    """Copies the data folder's items to another drive, incrementally.

    The backup mirrors the app's layout. A manifest (sha -> relative path) lets a
    later run move a photo that was approved or refiled since, instead of copying it
    again. Files are written as .part and renamed, so pulling the drive out never
    leaves half a photo that looks complete.
    """

    MANIFEST = ".chhobighor-backup.json"

    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.stop_flag = False
        self.state = {"running": False}
        self.info_path = os.path.join(store.root, "backup.json")
        try:
            with open(self.info_path, "r", encoding="utf-8") as fh:
                self.last = json.load(fh)
        except (OSError, ValueError):
            self.last = None

    def pending(self):
        """Items received since the last backup started (all of them if never)."""
        since = (self.last or {}).get("started_at", "")
        with self.store.lock:
            return sum(1 for it in self.store.items.values() if it["meta"].get("received_at", "") >= since)

    def start(self, drive, couple, exact=False):
        """Back up to `drive`/Chhobighor backup/<couple>/, or, with `exact`, straight
        into `drive` (the backup folder chosen in Settings)."""
        with self.lock:
            if self.state.get("running"):
                return False
            self.stop_flag = False
            self.state = {"running": True, "drive": drive, "files": 0, "files_total": 0, "bytes": 0,
                          "bytes_total": 0, "copied": 0, "moved": 0, "now": "", "error": "", "done": False}
        threading.Thread(target=self.run, args=(drive, couple, exact), daemon=True).start()
        return True

    def stop(self):
        self.stop_flag = True

    def snapshot(self):
        with self.lock:
            return dict(self.state)

    def run(self, drive, couple, exact=False):
        st = self.state
        started = now_iso()
        try:
            dest = drive if exact else os.path.join(drive, "Chhobighor backup", folder_name(couple, "Wedding"))
            os.makedirs(dest, exist_ok=True)  # the whole structure below is created as needed
            manifest = self._load_manifest(dest)
            with self.store.lock:
                items = [(sha, it["path"]) for sha, it in self.store.items.items()]
            plan, need = [], 0
            for sha, path in items:  # what is already there, what moved, what to copy
                rel = os.path.relpath(path, self.store.root)
                try:
                    size = os.path.getsize(path)
                except OSError:
                    continue
                target, prev = os.path.join(dest, rel), manifest.get(sha)
                if _same_size(target, size):
                    plan.append((sha, rel, "have", size))
                elif prev and prev != rel and _same_size(os.path.join(dest, prev), size):
                    plan.append((sha, rel, "move", size))
                else:
                    plan.append((sha, rel, "copy", size))
                    need += size
            free = shutil.disk_usage(dest).free
            if need > free:
                raise OSError("Not enough space: needs %s, the drive has %s free." % (_gb(need), _gb(free)))
            with self.lock:
                st.update(files_total=len(plan), bytes_total=need)
            for i, (sha, rel, action, size) in enumerate(plan, 1):
                if self.stop_flag:
                    st["error"] = "Stopped. Back up again to finish; nothing is copied twice."
                    break
                target = os.path.join(dest, rel)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                if action == "move":
                    replace_retry(os.path.join(dest, manifest[sha]), target)
                    try:
                        os.remove(os.path.join(dest, manifest[sha]) + ".json")
                    except OSError:
                        pass
                    st["moved"] += 1
                elif action == "copy":
                    st["now"] = rel
                    copied = self._copy(sha)
                    if not copied:
                        continue  # gone from the laptop meanwhile
                    rel, target = copied
                    st["copied"] += 1
                    st["bytes"] += size
                self._write_sidecar(sha, target)
                manifest[sha] = rel
                st["files"] = i
                if i % 50 == 0:
                    self._save_manifest(dest, manifest)
            self._save_manifest(dest, manifest)
            with open(os.path.join(dest, "README.txt"), "w", encoding="utf-8") as fh:
                fh.write(BACKUP_README)
            if not st["error"]:
                usage = shutil.disk_usage(dest)
                self.last = {"started_at": started, "finished_at": now_iso(), "drive": drive, "folder": dest,
                             "items": len(plan), "free_after": usage.free}
                os.makedirs(os.path.dirname(self.info_path), exist_ok=True)
                write_json(self.info_path, self.last)
                st["done"] = True
        except OSError as err:
            msg = str(err) if "Not enough space" in str(err) else (
                "The drive is full." if getattr(err, "errno", None) == 28 else
                "Couldn't write to the drive (was it unplugged?): %s" % (err.strerror or err))
            st["error"] = msg
        finally:
            with self.lock:
                st["running"] = False
                st["now"] = ""

    def _copy(self, sha):
        """Copy one item to the backup. It may be approved or refiled while the backup
        runs, so the source is looked up fresh and retried once if it moved mid-copy.
        Returns (relative path, backup path), or None if it no longer exists."""
        for _ in range(2):
            path = self.store.path_of(sha)
            if not path:
                return None
            rel = os.path.relpath(path, self.store.root)
            target = os.path.join(self._dest_root, rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            try:
                shutil.copy2(path, target + ".part")
            except FileNotFoundError:
                if not os.path.exists(path):
                    continue  # the source moved: look it up again
                raise
            replace_retry(target + ".part", target)
            return rel, target
        return None

    def _write_sidecar(self, sha, target):
        with self.store.lock:
            it = self.store.items.get(sha)
            meta = dict(it["meta"]) if it else None
        if meta is None:
            return
        data = json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8")
        side = target + ".json"
        try:
            with open(side, "rb") as fh:
                if fh.read() == data:
                    return  # unchanged (no new star, same event): don't rewrite
        except OSError:
            pass
        with open(side + ".part", "wb") as fh:
            fh.write(data)
        replace_retry(side + ".part", side)

    def _load_manifest(self, dest):
        self._dest_root = dest
        try:
            with open(os.path.join(dest, self.MANIFEST), "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_manifest(self, dest, manifest):
        write_json(os.path.join(dest, self.MANIFEST), manifest, compact=True)


class _Stopped(Exception):
    """Raised inside a copy when the person pressed Stop."""


def event_for(rel_path, events, fallback):
    """The deepest folder in `rel_path` whose name is a configured event (any case),
    spelled as in Settings; otherwise `fallback`. "Haldi/Ma's phone/IMG_1.jpg" -> "Haldi"."""
    lower = {e.lower(): e for e in events if isinstance(e, str)}
    for part in reversed(re.split(r"[\\/]", rel_path)[:-1]):
        if part.strip().lower() in lower:
            return lower[part.strip().lower()]
    return fallback


def descriptor_from(text):
    """A face descriptor as faces.js sends it (128 float32, little-endian, base64),
    as a tuple of numbers; None if it isn't one."""
    if not isinstance(text, str) or len(text) != 684:
        return None
    try:
        raw = base64.b64decode(text, validate=True)
    except ValueError:
        return None
    if len(raw) != 512:
        return None
    d = struct.unpack("<128f", raw)
    return d if all(math.isfinite(x) and -10 < x < 10 for x in d) else None


def descriptor_text(d):
    """The other way round: a descriptor as the text faces.js sends."""
    return base64.b64encode(struct.pack("<128f", *d)).decode("ascii")


def face_box(b, video=False):
    """A face's box as faces.js sends it, [x, y, w, h] as shares (0-1) of the picture, or
    None. A face seen in a video has a fifth number: the second of the video it was at."""
    if not isinstance(b, list) or len(b) not in ((4, 5) if video else (4,)) or not all(
            isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in b):
        return None
    if not all(0 <= x <= 1 for x in b[:4]) or (len(b) == 5 and not 0 <= b[4] <= VIDEO_FACE_SECONDS_MAX):
        return None
    return [round(x, 4) for x in b[:4]] + ([round(b[4], 2)] if len(b) == 5 else [])


def person_name(text):
    """A name the couple typed for a person, tidied, or None if it can't be one."""
    if not isinstance(text, str):
        return None
    text = " ".join(text.split())
    if not 1 <= len(text) <= PEOPLE_NAME_MAX or any(ord(c) < 32 for c in text):
        return None
    return text


def match_faces(selfies, faces, threshold):
    """[(distance, sha)] for photos with a face closer than `threshold` (Euclidean) to any
    of a guest's selfie descriptors, closest first. `faces` is {sha: [descriptor, ...]}.
    math.dist is C: about 10 ms for 9,000 faces."""
    out = []
    for sha, ds in faces.items():
        best = min((math.dist(sd, d) for sd in selfies for d in ds), default=None)
        if best is not None and best < threshold:
            out.append((round(best, 4), sha))
    out.sort()
    return out


def selfie_verdict(faces, ratio, second, distances):
    """Why a selfie the laptop read can't be used, or "ok". `faces`: faces found;
    `ratio`: the biggest face's width / the selfie's width; `second`: the next face's
    area / the biggest's; `distances`: from this face to the guest's other angles."""
    if not faces:
        return "noface"
    if ratio < SELFIE_MIN_FACE:
        return "small"
    if faces > 1 and second >= SELFIE_CROWD:
        return "many"
    if distances and min(distances) > SELFIE_SAME_MAX:
        return "mismatch"
    return "ok"


class FaceIndex:
    """Faces found in photos, and guests' selfie descriptors, for "Find me".

    The laptop browser reads faces (web/faces.js); nothing here looks at pixels.
    - Photo faces: one line per photo in <data>/.faces/faces.jsonl, appended as photos
      are read ({"id", "f": [{"b": box, "d": descriptor}]}), so startup reads one file.
    - A guest gives up to three selfies (SELFIE_ANGLES). Each waits as
      <data>/.selfies/<sid>.jpg (with .json naming the phone and angle) in a queue the
      laptop reads oldest first, and is deleted as soon as it has been read. What stays
      is <data>/.selfies/guests.json: per phone hash, a descriptor per usable angle, the
      verdict for angles that weren't usable, and the photos it said "not me" to.
    - The match index (`self.match`: phone -> {sha: distance}, up to MATCH_KEEP) is kept
      up to date as photos and selfies are read, so a guest's request is a lookup.
    - People (the Library): each face read joins the nearest group of faces within
      PEOPLE_SAME, or starts one (its id is the face's, "<sha>.<n>"); the group is
      saved on the face's line ("g"). The couple names groups: .faces/people.json holds
      {"people": {id: {"name", "g": [groups], "no": [photos it isn't them in]}},
      "hidden": [groups], "shares": {person id: token}}: a person's phone link (/p/<token>).
    - Videos are read in a few frames: a video face's box has a fifth number, the second
      it was seen at.
    Neither folder is ever served to phones or backed up. forget_all() deletes both."""

    def __init__(self, root):
        self.dir = os.path.join(root, ".faces")
        self.log = os.path.join(self.dir, "faces.jsonl")
        self.selfie_dir = os.path.join(root, ".selfies")
        self.guests_path = os.path.join(self.selfie_dir, "guests.json")
        self.people_path = os.path.join(self.dir, "people.json")
        self.lock = threading.Lock()
        self.faces = {}       # sha -> [descriptor] (photos with at least one face)
        self.fmeta = {}       # sha -> [(box, group)] beside self.faces[sha]; group "" = not grouped
        self.groups = {}      # group -> {sha: face index}: one person's face across photos
        self.gdesc = {}       # group -> the descriptor faces are compared with (the face that started it)
        self.people = {}      # person id -> {"name", "g": [groups], "no": [shas]}
        self.hidden = set()   # groups the couple hid (a waiter, a face on a poster)
        self.shares = {}      # person id -> the token of their phone link
        self.boxes = {}       # sha -> number of faces found
        self.read = set()     # photos whose faces are known (also those with none)
        self.failed = set()   # the laptop browser couldn't decode these
        self.leases = {}      # sha or sid -> lease expiry
        self.guests = {}      # phone hash -> {"d": {angle: base64}, "r": {angle: verdict}, "notme": [sha]}
        self.guest_d = {}     # phone hash -> [descriptor] (its usable angles)
        self.waiting = {}     # sid -> {"owner", "angle", "at"}: selfies not read yet
        self.match = {}       # phone hash -> {sha: distance <= MATCH_KEEP}
        self.version = 0      # bumped on every change a guest could see
        self._load()

    def _load(self):
        regroup = {}  # photos whose faces were read before grouping (kept in order)
        try:
            with open(self.log, "r", encoding="utf-8") as fh:
                for line in fh:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue  # a line cut short by a crash
                    sha = rec.get("id") if isinstance(rec, dict) else None
                    if not isinstance(sha, str) or not SHA_RE.match(sha) or not isinstance(rec.get("f"), list):
                        continue
                    entries, old = [], False
                    for f in rec["f"]:
                        d = descriptor_from(f.get("d")) if isinstance(f, dict) else None
                        if not d:
                            continue
                        b = face_box(f.get("b"), video=True) or [0, 0, 0, 0]
                        g = f.get("g")
                        if not isinstance(g, str) or (g and not FACE_ID_RE.match(g)):
                            g, old = "", True  # read before faces were grouped
                        if g and g not in self.gdesc:
                            self.gdesc[g] = d  # a group's first face in the file is the one that started it
                        entries.append((b, d, g))
                    self._put(sha, entries)
                    if old:
                        regroup[sha] = True
                    else:
                        regroup.pop(sha, None)
        except OSError:
            pass
        if regroup:  # once, after an update: group those faces now and save the groups
            for sha in regroup:
                if sha in self.fmeta:
                    self._put(sha, [(b, d, self._group_face(sha, i, d, b))
                                    for i, (d, (b, _g)) in enumerate(zip(self.faces[sha], self.fmeta[sha]))])
            try:
                self._rewrite()
            except OSError:
                pass
        try:
            with open(self.people_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            for pid, p in (saved.get("people") or {}).items():
                name = person_name(p.get("name")) if isinstance(p, dict) else None
                if re.match(r"^[0-9a-f]{12}$", pid) and name:
                    self.people[pid] = {
                        "name": name,
                        "g": [g for g in p.get("g", []) if isinstance(g, str) and FACE_ID_RE.match(g)],
                        "no": [x for x in p.get("no", []) if isinstance(x, str) and SHA_RE.match(x)]}
            self.hidden = {g for g in saved.get("hidden", []) if isinstance(g, str) and FACE_ID_RE.match(g)}
            shares = saved.get("shares")
            self.shares = {pid: tok for pid, tok in (shares.items() if isinstance(shares, dict) else ())
                           if isinstance(pid, str) and PERSON_ID_RE.match(pid)
                           and isinstance(tok, str) and SHARE_TOKEN_RE.match(tok)}
        except (OSError, ValueError, AttributeError, TypeError):
            pass
        try:
            with open(self.guests_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            for owner, g in (saved.items() if isinstance(saved, dict) else ()):
                if not SHA_RE.match(owner) or not isinstance(g, dict):
                    continue
                d = g.get("d")
                if isinstance(d, list):  # before angles: a list of up to two
                    d = dict(zip(SELFIE_ANGLES, d))
                d = {a: x for a, x in (d.items() if isinstance(d, dict) else ()) if a in SELFIE_ANGLES and descriptor_from(x)}
                r = g.get("r") if isinstance(g.get("r"), dict) else {}
                r = {a: v for a, v in r.items() if a in SELFIE_ANGLES and isinstance(v, str) and a not in d}
                notme = [x for x in g.get("notme", []) if isinstance(x, str) and SHA_RE.match(x)]
                if d or r:
                    self.guests[owner] = {"d": d, "r": r, "notme": notme}
                    self._set_descriptors(owner)
        except (OSError, ValueError):
            pass
        try:  # selfies that came in before a restart and weren't read yet
            for name in os.listdir(self.selfie_dir):
                sid = name[:-4]
                if name.endswith(".jpg") and re.match(r"^[0-9a-f]{32}$", sid):
                    try:
                        with open(os.path.join(self.selfie_dir, sid + ".json"), "r", encoding="utf-8") as fh:
                            meta = json.load(fh)
                    except (OSError, ValueError):
                        meta = {}
                    owner = meta.get("owner", "") if isinstance(meta, dict) else ""
                    angle = meta.get("angle", "front") if isinstance(meta, dict) else ""
                    if isinstance(owner, str) and SHA_RE.match(owner) and angle in SELFIE_ANGLES:
                        self.waiting[sid] = {"owner": owner, "angle": angle,
                                             "at": os.path.getmtime(os.path.join(self.selfie_dir, name))}
                    else:
                        self._drop_selfie(sid)
        except OSError:
            pass

    def _put(self, sha, entries):
        """Keep a photo's faces: [(box, descriptor, group)], replacing any read before."""
        for _b, g in self.fmeta.get(sha, ()):
            members = self.groups.get(g)
            if members is not None:
                members.pop(sha, None)
                if not members:
                    del self.groups[g]
        self.read.add(sha)
        self.boxes[sha] = len(entries)
        if entries:
            self.faces[sha] = [d for _b, d, _g in entries]
            self.fmeta[sha] = [(b, g) for b, _d, g in entries]
        else:
            self.faces.pop(sha, None)
            self.fmeta.pop(sha, None)
        for i, (_b, _d, g) in enumerate(entries):
            if g:
                self.groups.setdefault(g, {}).setdefault(sha, i)

    def _group_face(self, sha, i, d, box):
        """The group for face `i` of photo `sha`: the nearest within PEOPLE_SAME, or a new
        one it starts. Small faces aren't grouped (""). About 2 microseconds a group."""
        if box[2] < PEOPLE_MIN_FACE:
            return ""
        best, gid = PEOPLE_SAME, ""
        for g, gd in self.gdesc.items():
            x = math.dist(d, gd)
            if x < best:
                best, gid = x, g
        if not gid:
            gid, k = "%s.%d" % (sha, i), 0
            while gid in self.gdesc:  # the photo was read again: a new id for a new group
                k += 1
                gid = "%s.%d" % (sha, i + 100 * k)
            self.gdesc[gid] = d
        return gid

    def _rewrite(self):
        """faces.jsonl again, one line per photo (after grouping faces read before groups)."""
        os.makedirs(self.dir, exist_ok=True)
        tmp = self.log + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for sha in self.boxes:
                f = [{"b": b, "d": descriptor_text(d), "g": g}
                     for d, (b, g) in zip(self.faces.get(sha, ()), self.fmeta.get(sha, ()))]
                fh.write(json.dumps({"id": sha, "f": f}, separators=(",", ":")) + "\n")
        replace_retry(tmp, self.log)

    def _set_descriptors(self, owner):
        """Rebuild this guest's descriptors and their whole match index (on a selfie change)."""
        d = self.guests.get(owner, {}).get("d", {})
        ds = [descriptor_from(x) for x in d.values()]
        if not ds:
            self.guest_d.pop(owner, None)
            self.match.pop(owner, None)
            return
        self.guest_d[owner] = ds
        self.match[owner] = {sha: dist for dist, sha in match_faces(ds, self.faces, MATCH_KEEP)}

    def _save_guests(self):
        os.makedirs(self.selfie_dir, exist_ok=True)
        write_json(self.guests_path, self.guests, compact=True)

    def _drop_selfie(self, sid):
        for ext in (".jpg", ".json"):
            try:
                os.remove(os.path.join(self.selfie_dir, sid + ext))
            except OSError:
                pass

    # -- photos
    def record(self, sha, faces):
        """Store the faces found in a photo: [(box, descriptor text)], and match them
        against every guest's selfies now (a few faces x a few selfies each: cheap)."""
        with self.lock:
            entries = []
            for i, (b, text) in enumerate(faces):
                d = descriptor_from(text)
                entries.append((b, d, self._group_face(sha, i, d, b)))
            line = json.dumps({"id": sha, "f": [{"b": b, "d": text, "g": g} for (b, text), (_b, _d, g)
                                                in zip(faces, entries)]}, separators=(",", ":"))
            os.makedirs(self.dir, exist_ok=True)
            with open(self.log, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
            self._put(sha, entries)
            ds = [d for _b, d, _g in entries]
            for owner, sds in self.guest_d.items():
                hit = match_faces(sds, {sha: ds}, MATCH_KEEP) if ds else []
                if hit:
                    self.match[owner][sha] = hit[0][0]
                else:
                    self.match[owner].pop(sha, None)
            self.leases.pop(sha, None)
            self.version += 1

    def fail(self, sha):
        with self.lock:
            self.failed.add(sha)
            self.leases.pop(sha, None)

    def wanted(self, photos, limit):
        """Work for a laptop page: waiting selfies first, oldest first (a guest is
        looking at their phone), then photos from `photos` (shas, in order) not read yet."""
        now, out = time.time(), []
        with self.lock:
            for sid, w in sorted(self.waiting.items(), key=lambda kv: kv[1]["at"]):
                if len(out) >= limit:
                    break
                if self.leases.get(sid, 0) < now:
                    self.leases[sid] = now + FACE_LEASE_SECONDS
                    out.append({"selfie": sid, "url": "/api/selfie/%s.jpg" % sid})
            todo = [sha for sha in photos if sha not in self.read and sha not in self.failed]
            for sha in todo:
                if len(out) >= limit:
                    break
                if self.leases.get(sha, 0) < now:
                    self.leases[sha] = now + FACE_LEASE_SECONDS
                    out.append({"id": sha, "url": "/media/" + sha})
            return out, len(todo)

    def stats(self):
        with self.lock:
            return {"read": len(self.read), "faces": sum(self.boxes.values()), "failed": len(self.failed),
                    "guests": len(self.guest_d), "waiting": len(self.waiting), "people": len(self.people)}

    # -- selfies
    def add_selfie(self, owner, angle, data):
        """Queue a guest's selfie for the laptop. Returns the selfie id, or None if the
        queue is full (the phone tries again a little later)."""
        with self.lock:
            for sid in [k for k, w in self.waiting.items() if w["owner"] == owner and w["angle"] == angle]:
                self.waiting.pop(sid)  # a newer one of the same angle replaces it
                self._drop_selfie(sid)
            if len(self.waiting) >= SELFIES_WAITING_MAX:
                return None
            sid = secrets.token_hex(16)
            os.makedirs(self.selfie_dir, exist_ok=True)
            with open(os.path.join(self.selfie_dir, sid + ".jpg"), "wb") as fh:
                fh.write(data)
            write_json(os.path.join(self.selfie_dir, sid + ".json"), {"owner": owner, "angle": angle})
            self.waiting[sid] = {"owner": owner, "angle": angle, "at": time.time()}
            g = self.guests.get(owner)
            if g:
                g["r"].pop(angle, None)
            self.version += 1
            return sid

    def selfie_path(self, sid):
        with self.lock:
            return os.path.join(self.selfie_dir, sid + ".jpg") if sid in self.waiting else None

    def selfie_read(self, sid, descriptor, faces=1, ratio=1.0, second=0.0):
        """The laptop read a selfie: keep its descriptor for that angle if it's usable
        (selfie_verdict), or the reason it isn't; the photo is deleted either way.
        Returns the verdict, or None if that selfie wasn't waiting."""
        with self.lock:
            w = self.waiting.pop(sid, None)
            self.leases.pop(sid, None)
            self._drop_selfie(sid)
            if not w:
                return None
            owner, angle = w["owner"], w["angle"]
            g = self.guests.setdefault(owner, {"d": {}, "r": {}, "notme": []})
            d = descriptor_from(descriptor) if descriptor else None
            others = [descriptor_from(x) for a, x in g["d"].items() if a != angle]
            verdict = selfie_verdict(faces if d else 0, ratio, second, [math.dist(d, o) for o in others] if d else [])
            if verdict == "ok":
                g["d"][angle] = descriptor
                g["r"].pop(angle, None)
                self._set_descriptors(owner)
            else:
                g["r"][angle] = verdict  # an earlier good selfie of this angle is kept
            self.version += 1
            self._save_guests()
            return verdict

    def guest(self, owner):
        """This phone's Find me state: {"state": none|waiting|retry|ready, "angles":
        {angle: ok|waiting|<verdict>|""}, "selfies": usable angles, "ahead": selfies
        queued before this phone's}."""
        with self.lock:
            g = self.guests.get(owner, {"d": {}, "r": {}})
            mine = [w for w in self.waiting.values() if w["owner"] == owner]
            angles = {a: g["r"].get(a) or ("ok" if a in g["d"] else "") for a in SELFIE_ANGLES}
            for w in mine:
                angles[w["angle"]] = "waiting"
            first = min((w["at"] for w in mine), default=None)
            ahead = sum(1 for w in self.waiting.values() if first is not None and w["at"] < first)
            if mine:
                state = "waiting"
            elif g["d"]:
                state = "ready"
            else:
                state = "retry" if g["r"] else "none"
            return {"state": state, "angles": angles, "selfies": len(g["d"]), "ahead": ahead}

    def not_me(self, owner, sha):
        with self.lock:
            g = self.guests.get(owner)
            if not g:
                return False
            if sha not in g["notme"]:
                g["notme"].append(sha)
                self.version += 1
                self._save_guests()
            return True

    def forget(self, owner):
        """Everything kept about this phone's face."""
        with self.lock:
            for sid in [k for k, w in self.waiting.items() if w["owner"] == owner]:
                self.waiting.pop(sid)
                self._drop_selfie(sid)
            self.match.pop(owner, None)
            self.guest_d.pop(owner, None)
            if self.guests.pop(owner, None) is not None:
                self._save_guests()
            if self.shares.pop("f" + owner, None) is not None:
                self._save_people()  # a phone link to them as a person ends too, for good
            self.version += 1

    def forget_all(self):
        """Delete every face: guests' and those found in photos (they are read again if
        Find me stays on)."""
        with self.lock:
            for d in (self.selfie_dir, self.dir):
                shutil.rmtree(d, ignore_errors=True)
            self.faces, self.boxes, self.read, self.failed, self.leases = {}, {}, set(), set(), {}
            self.guests, self.guest_d, self.waiting, self.match = {}, {}, {}, {}
            self.fmeta, self.groups, self.gdesc, self.people, self.hidden = {}, {}, {}, {}, set()
            self.shares = {}
            self.version += 1

    def matches(self, owner, threshold):
        """[(distance, sha)] of photos with this guest's face, best first, minus their "not me"s.
        A lookup in the match index: no faces are compared here."""
        with self.lock:
            hits = self.match.get(owner)
            if not hits:
                return []
            notme = set(self.guests.get(owner, {}).get("notme", []))
            return sorted((d, sha) for sha, d in hits.items() if d < threshold and sha not in notme)

    def is_match(self, owner, sha, threshold):
        with self.lock:
            d = self.match.get(owner, {}).get(sha)
            return d is not None and d < threshold and sha not in self.guests.get(owner, {}).get("notme", [])

    # -- people (the Library's People view)
    def _save_people(self):
        os.makedirs(self.dir, exist_ok=True)
        write_json(self.people_path, {"people": self.people, "hidden": sorted(self.hidden), "shares": self.shares},
                   compact=True)
        self.version += 1

    def _person_called(self, name):
        key = name.casefold()
        return next((pid for pid, p in self.people.items() if p["name"].casefold() == key), None)

    def _face_of(self, g, among=None):
        """(sha, box) of one of a group's faces: the one that started it if it's in `among`."""
        members = self.groups.get(g) or {}
        first = g.split(".")[0]
        pick = [first] if first in members else []
        pick += [s for s in members if among is None or s in among]
        if not pick:
            return None
        return pick[0], self.fmeta[pick[0]][members[pick[0]]][0]

    def people_named(self):
        """The people the couple named: [{id, name, shas, face}]."""
        with self.lock:
            out = []
            for pid, p in self.people.items():
                shas = set()
                for g in p["g"]:
                    shas.update(self.groups.get(g, ()))
                shas.difference_update(p["no"])
                face = next((f for f in (self._face_of(g, shas) for g in p["g"]) if f), None)
                out.append({"id": pid, "name": p["name"], "shas": shas, "face": face})
            return out

    def unnamed(self, limit, among):
        """Groups of faces nobody has named or hidden, in the most photos of `among` first:
        ([{id, count, faces: [(sha, box)], guess: {id, name} or None}], how many there are)."""
        with self.lock:
            taken = set(self.hidden)
            for p in self.people.values():
                taken.update(p["g"])
            counts = []
            for g, members in self.groups.items():
                if g not in taken:
                    n = sum(1 for sha in members if sha in among)
                    if n >= PEOPLE_MIN_PHOTOS:
                        counts.append((-n, g))
            counts.sort()
            named = [(g, pid) for pid, p in self.people.items() for g in p["g"] if g in self.gdesc]
            out = []
            for n, g in counts[:limit]:
                members = self.groups[g]
                faces = [(sha, self.fmeta[sha][i][0]) for sha, i in members.items() if sha in among][:3]
                best, guess = PEOPLE_GUESS, None
                for ng, pid in named:
                    x = math.dist(self.gdesc[g], self.gdesc[ng])
                    if x < best:
                        best, guess = x, pid
                out.append({"id": g, "count": -n, "faces": faces,
                            "guess": {"id": guess, "name": self.people[guess]["name"]} if guess else None})
            return out, len(counts)

    def name_group(self, g, name, photo=None):
        """Name a group of faces; a person already called that (any case) gets it too.
        Returns the person's id, None for an unknown group, or False when there are
        PEOPLE_MAX people already."""
        with self.lock:
            if g not in self.groups:
                return None
            pid = self._person_called(name)
            if pid is None and len(self.people) >= PEOPLE_MAX:
                return False
            for other in self.people.values():
                if g in other["g"]:
                    other["g"].remove(g)
            self.hidden.discard(g)
            if pid is None:
                pid = secrets.token_hex(6)
                self.people[pid] = {"name": name, "g": [], "no": []}
            p = self.people[pid]
            p["g"].append(g)
            if photo in p["no"]:
                p["no"].remove(photo)  # named in that very photo: it is them after all
            for k in [k for k, q in self.people.items() if not q["g"]]:
                del self.people[k]  # someone whose only group went to another name
            self._save_people()
            return pid

    def rename(self, pid, name):
        """Rename a person; to the name of another, the two become one. Returns the id kept."""
        with self.lock:
            p = self.people.get(pid)
            if not p:
                return None
            other = self._person_called(name)
            if other and other != pid:
                into = self.people[other]
                into["g"] += [g for g in p["g"] if g not in into["g"]]
                into["no"] = sorted(set(into["no"]) | set(p["no"]))
                del self.people[pid]
                if pid in self.shares:  # the link moves to the one kept, unless they have their own
                    self.shares.setdefault(other, self.shares.pop(pid))
                pid = other
            else:
                p["name"] = name
            self._save_people()
            return pid

    def remove_person(self, pid):
        """Forget a name: its faces go back to "Who's this?"."""
        with self.lock:
            if self.people.pop(pid, None) is None:
                return None
            self.shares.pop(pid, None)  # their phone link stops working
            self._save_people()
            return pid

    def hide(self, g):
        with self.lock:
            if g not in self.groups:
                return None
            for p in self.people.values():
                if g in p["g"]:
                    p["g"].remove(g)
            for k in [k for k, q in self.people.items() if not q["g"]]:
                del self.people[k]
            self.hidden.add(g)
            self._save_people()
            return g

    def unhide_all(self):
        with self.lock:
            n = len(self.hidden)
            self.hidden = set()
            self._save_people()
            return n

    def not_in(self, pid, sha):
        """The couple says this person isn't in this photo."""
        with self.lock:
            p = self.people.get(pid)
            if not p:
                return None
            if sha not in p["no"]:
                p["no"].append(sha)
                self._save_people()
            return pid

    # -- a person's phone link
    def share(self, pid):
        """The token of this person's phone link, made the first time."""
        with self.lock:
            if pid not in self.shares:
                self.shares[pid] = secrets.token_hex(16)
                self._save_people()
            return self.shares[pid]

    def unshare(self, pid):
        """Stop sharing: the old link stops working (sharing again makes a new one)."""
        with self.lock:
            if self.shares.pop(pid, None) is not None:
                self._save_people()

    def share_token(self, pid):
        with self.lock:
            return self.shares.get(pid, "")

    def shared_person(self, token):
        """The person id a link's token is for, or None."""
        if not isinstance(token, str) or not SHARE_TOKEN_RE.match(token):
            return None
        with self.lock:
            return next((pid for pid, tok in self.shares.items() if hmac.compare_digest(tok, token)), None)

    def photo_faces(self, sha):
        """The grouped faces in one photo, with the person each is: [{i, b, group, person}]."""
        with self.lock:
            named = {g: pid for pid, p in self.people.items() for g in p["g"]}
            out = []
            for i, (b, g) in enumerate(self.fmeta.get(sha, ())):
                if not g or g in self.hidden:
                    continue
                pid = named.get(g)
                if pid and sha in self.people[pid]["no"]:
                    pid = None
                out.append({"i": i, "b": b, "group": g,
                            "person": {"id": pid, "name": self.people[pid]["name"], "source": "named"} if pid else None})
            return out

    def _guest_face(self, owner, sha):
        """Which face in the photo is this Find me guest's (the nearest to their selfies)."""
        ds, mine = self.faces.get(sha, ()), self.guest_d.get(owner, ())
        if not ds or not mine:
            return None
        return min(range(len(ds)), key=lambda k: min(math.dist(ds[k], x) for x in mine))

    def find_people(self, threshold):
        """Guests who set up Find me, as people: [(owner, {sha}, (sha, box) of their closest match)].
        Read from the match index: nothing is compared here but one photo's faces each."""
        with self.lock:
            out = []
            for owner, hits in self.match.items():
                notme = set(self.guests.get(owner, {}).get("notme", ()))
                shas = {s for s, d in hits.items() if d < threshold and s not in notme}
                if shas:
                    best = min(shas, key=lambda s: (hits[s], s))
                    i = self._guest_face(owner, best)
                    out.append((owner, shas, (best, self.fmeta[best][i][0]) if i is not None else None))
            return out

    def guests_in(self, sha, threshold):
        """[(owner, face index)] for Find me guests matched in this photo."""
        with self.lock:
            out = []
            for owner, hits in self.match.items():
                d = hits.get(sha)
                if d is not None and d < threshold and sha not in self.guests.get(owner, {}).get("notme", ()):
                    i = self._guest_face(owner, sha)
                    if i is not None:
                        out.append((owner, i))
            return out


class FolderImport:
    """Imports a folder on the laptop (a camera card, a phone backup, a USB stick) in
    the background, so the page can be closed. Files are copied, never moved; ones
    already in the app (same SHA-256) are skipped, so running it again only adds
    what is new. One import at a time.

    With `watch`, it keeps going after the first pass: every WATCH_SECONDS it looks
    again and copies what is new (a photographer's tethering software or camera
    Wi-Fi app saving into a folder, or a card reader with cards swapped in). A
    file is copied only once two looks in a row found the same size and time, so
    one still being written is left alone. It runs until Stop, through an
    unplugged drive, and is resumed after a restart (`resume_watch`)."""

    ERRORS_KEPT = 20
    WATCH_SECONDS = 5
    LOCKED_TRIES = 3   # a file another program keeps open is retried this many looks, then failed

    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.stop_flag = False
        self.wake = threading.Event()
        self.interval = self.WATCH_SECONDS
        self.state = {"running": False}

    def running(self):
        with self.lock:
            return bool(self.state.get("running"))

    def snapshot(self):
        with self.lock:
            out = dict(self.state)
            out["errors"] = list(self.state.get("errors", []))
            return out

    def stop(self):
        with self.lock:
            watching = self.state.get("running") and self.state.get("watch")
        self.stop_flag = True
        self.wake.set()
        if watching:  # forgotten now, so a restart doesn't bring it back
            self.app["store"].set_watch(None)

    def nudge(self):
        """Look at a watched folder now instead of at the next interval."""
        self.wake.set()

    def start(self, folder, guest, event, use_folders, dest, watch=False, resume=False):
        """Start importing `folder`. Returns an error message, or None when started.
        `resume` (a watch restarted with the app) accepts a folder that isn't there yet."""
        store = self.app["store"]
        if not resume and not os.path.isdir(folder):
            return "That folder doesn't exist (is the drive plugged in?)."
        if is_inside(folder, store.root) or is_inside(store.root, folder):
            return "That folder is the app's data folder (or contains it). Choose the folder the photos are in."
        with self.lock:
            if self.state.get("running"):
                return "An import is already running."
            self.stop_flag = False
            self.wake.clear()
            self.state = {"running": True, "phase": "scanning", "folder": folder, "dest": dest,
                          "watch": bool(watch), "from": guest, "event": event,
                          "started_at": now_iso(), "finished_at": "", "files_total": 0, "bytes_total": 0,
                          "files": 0, "bytes": 0, "added": 0, "duplicates": 0, "failed": 0, "skipped": 0,
                          "now": "", "errors": [], "stopped": False, "done": False,
                          "waiting": 0, "missing": False, "looks": 0, "looked_at": "", "added_at": ""}
        if watch:
            store.set_watch({"folder": folder, "from": guest, "event": event,
                             "use_folders": bool(use_folders), "dest": dest})
        threading.Thread(target=self.run, args=(store, folder, guest, event, use_folders, dest, bool(watch)),
                         daemon=True).start()
        return None

    def _error(self, rel, msg):
        with self.lock:
            self.state["failed"] += 1
            errs = self.state["errors"]
            errs.append({"file": rel, "error": msg})
            del errs[:-self.ERRORS_KEPT]

    def _scan(self, folder, count_as_you_go):
        """Media files under `folder` as [(path, rel, size, mtime_ns)], plus how many
        other files were left out. Hidden and system folders are not looked in."""
        files, skipped, todo = [], 0, [folder]
        cut = len(os.path.join(folder, ""))  # paths below start with this: the rest is the relative path
        while todo:
            here = todo.pop()
            try:
                with os.scandir(here) as it:
                    entries = sorted(it, key=lambda e: e.name)
            except OSError:
                continue
            subdirs = []
            for e in entries:
                if self.stop_flag:
                    raise _Stopped()
                try:
                    if e.is_dir():
                        # ".thumbnails", "$RECYCLE.BIN", "System Volume Information"
                        if not e.name.startswith((".", "$")) and e.name != "System Volume Information":
                            subdirs.append(e.path)
                        continue
                    if e.name.startswith(".") or os.path.splitext(e.name)[1].lower() not in ALLOWED_EXT:
                        skipped += 1
                        continue
                    st = e.stat()  # on Windows this comes with the listing: no extra disk read
                except OSError:
                    continue
                files.append((e.path, e.path[cut:], st.st_size, st.st_mtime_ns))
            todo.extend(reversed(subdirs))  # depth first, in name order, like os.walk
            if count_as_you_go:
                with self.lock:
                    self.state.update(files_total=len(files), bytes_total=sum(f[2] for f in files), skipped=skipped)
        return files, skipped

    def run(self, store, folder, guest, event, use_folders, dest, watch=False):
        st = self.state
        done = {}       # rel -> (size, mtime_ns) already dealt with (copied, already here or failed)
        last_look = {}  # rel -> (size, mtime_ns) at the previous look, for files not dealt with yet
        locked = {}     # rel -> looks on which another program held it open
        events = self.app["config"].get("events") or []
        try:
            while True:
                if watch and not os.path.isdir(folder):
                    with self.lock:
                        st.update(missing=True, phase="watching", waiting=0, looks=st["looks"] + 1, looked_at=now_iso())
                else:
                    first = not st["looks"]
                    files, skipped = self._scan(folder, count_as_you_go=first and not watch)
                    ready, waiting = [], 0
                    seen_now = {}
                    for path, rel, size, mtime in files:
                        key = (size, mtime)
                        if done.get(rel) == key:
                            continue
                        seen_now[rel] = key
                        # Watching: copy a file only once it has stopped changing.
                        if watch and (last_look.get(rel) != key or not size):
                            waiting += 1
                            continue
                        ready.append((path, rel, size, mtime))
                    last_look = seen_now
                    with self.lock:
                        if watch or not first:
                            st["files_total"] += len(ready)
                            st["bytes_total"] += sum(f[2] for f in ready)
                        else:
                            st.update(files_total=len(ready), bytes_total=sum(f[2] for f in ready))
                        st.update(skipped=skipped, waiting=waiting, missing=False,
                                  phase="copying" if ready or not watch else "watching")
                    for path, rel, size, mtime in ready:
                        if self.stop_flag:
                            raise _Stopped()
                        with self.lock:
                            st["now"] = rel
                        info = {"name": os.path.basename(path), "guest": guest,
                                "event": event_for(rel, events, event) if use_folders else event,
                                "note": "", "ua": "", "import": True, "dest": dest, "watch": watch}
                        try:
                            res = store.add_file(path, info, stop=lambda: self.stop_flag)
                        except OSError as err:
                            if getattr(err, "errno", None) == 28:
                                raise
                            if watch and isinstance(err, PermissionError) and locked.get(rel, 0) + 1 < self.LOCKED_TRIES:
                                locked[rel] = locked.get(rel, 0) + 1   # still open in the camera app: next look
                                with self.lock:
                                    st["files_total"] -= 1
                                    st["bytes_total"] -= size
                                    st["waiting"] += 1
                                last_look.pop(rel, None)
                                continue
                            if watch and isinstance(err, FileNotFoundError):  # renamed or deleted meanwhile
                                with self.lock:
                                    st["files_total"] -= 1
                                    st["bytes_total"] -= size
                                continue
                            self._error(rel, err.strerror or str(err))
                            res = False
                        if res is None:
                            raise _Stopped()
                        done[rel] = (size, mtime)
                        locked.pop(rel, None)
                        with self.lock:
                            st["files"] += 1
                            st["bytes"] += size
                            if res:
                                st["added" if res["status"] == "done" else "duplicates"] += 1
                                if res["status"] == "done":
                                    st["added_at"] = now_iso()
                    with self.lock:
                        st.update(now="", looks=st["looks"] + 1, looked_at=now_iso(),
                                  phase="watching" if watch else st["phase"])
                if not watch:
                    break
                self.wake.wait(self.interval)
                self.wake.clear()
                if self.stop_flag:
                    raise _Stopped()
            with self.lock:
                st["done"] = True
        except _Stopped:
            with self.lock:
                st["stopped"] = True
        except OSError as err:
            self._error("", "The laptop's drive is full." if getattr(err, "errno", None) == 28
                        else "Stopped: %s" % (err.strerror or err))
        finally:
            with self.lock:
                st.update(running=False, now="", phase="finished", finished_at=now_iso(), waiting=0)


# ---------------------------------------------------------------- camera FTP receiver

FTP_PASV_PORTS = range(2122, 2142)  # passive data ports: open them with the control port in a firewall
FTP_LOGIN_TRIES = 5                 # wrong passwords from one address before it is locked out ...
FTP_LOCK_SECONDS = 600              # ... for this long
FTP_SESSIONS_MAX = 8
FTP_IDLE_SECONDS = 900              # a camera may keep its connection open between photos
FTP_DATA_SECONDS = 60               # a data connection silent this long is a dropped transfer
FTP_HELD_MAX = 2                    # files with a name the app doesn't take, kept for a rename
FTP_USER_RE = re.compile(r"^[A-Za-z0-9._-]{1,32}$")
FTP_PASSWORD_RE = re.compile(r"^[\x21-\x7e]{6,32}$")


def new_ftp_password():
    """Easy to type on a camera's on-screen keyboard: no look-alike letters."""
    return "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(8))


class _HttpServer(ThreadingHTTPServer):
    """The web server. Phones drop connections all the time (Wi-Fi lost, screen
    locked, tab closed); Python prints a full traceback for each, which in the
    laptop's console window looks like the app crashing. Those are left out: any
    other error is still printed.

    On Windows, SO_REUSEADDR (HTTPServer's default) lets a second program bind a port
    that is already listening, so a second copy of the app (the exe double-clicked twice)
    would share the port instead of start_server() moving to the next one, and phones
    would reach either copy. It is kept elsewhere: there it only lets a restart reuse
    the port at once."""
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        # HTTPServer.server_bind() looks up this computer's full name (socket.getfqdn)
        # only to fill server_name, which the app never uses. On a Mac that resolves its
        # own .local name, which took 35 s on GitHub's macOS machines: skip it.
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name, self.server_port = host, port

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class _FtpServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows it would let another program share the port


class FtpReceiver:
    """A small FTP server for cameras that send each photo over Wi-Fi as it is taken
    (and photographers' apps that do the same). Only uploads: nothing can be
    listed, read or deleted. A file is added to the app (straight into the
    library, or to Review) as soon as its transfer ends cleanly; a cut-off
    transfer is thrown away, and the camera sends it again. Files with a name the
    app doesn't take (RAW, a temporary name) are kept until the session ends, in
    case the camera renames them. Off unless Settings turns it on."""

    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.server = None
        self.want = None        # the port asked for (0 in tests: any free port)
        self.port = None        # the port actually listened on
        self.error = ""
        self.sessions = set()
        self.fails = {}         # address -> times of wrong passwords
        self.stats = {"added": 0, "duplicates": 0, "skipped": 0, "failed": 0,
                      "last_at": "", "last_name": "", "last_from": ""}

    def apply(self):
        """Start, stop or move the receiver to match the config."""
        cfg = self.app["config"]
        want = int(cfg.get("ftp_port", 2121)) if cfg.get("ftp_enabled") and cfg.get("ftp_password") else None
        with self.lock:
            if want is not None and self.server and self.want == want:
                return
        self.stop()
        if want is None:
            with self.lock:
                self.error = ""
            return
        try:
            srv = _FtpServer(("0.0.0.0", want), _FtpSession)
        except OSError as err:
            with self.lock:
                self.want, self.error = want, "Port %d is busy or not allowed (%s)." % (want, err.strerror or err)
            return
        srv.receiver = self
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with self.lock:
            self.server, self.want, self.port, self.error = srv, want, srv.server_address[1], ""

    def stop(self):
        with self.lock:
            srv, self.server, self.port = self.server, None, None
            sessions = list(self.sessions)
        if srv:
            srv.shutdown()
            srv.server_close()
        for sess in sessions:
            sess.hang_up()

    def snapshot(self):
        with self.lock:
            out = dict(self.stats, running=bool(self.server), port=self.port, error=self.error,
                       clients=sorted({s.client_address[0] for s in self.sessions}))
        return out

    def join(self, sess):
        with self.lock:
            if len(self.sessions) >= FTP_SESSIONS_MAX:
                return False
            self.sessions.add(sess)
            return True

    def leave(self, sess):
        with self.lock:
            self.sessions.discard(sess)

    def locked_out(self, ip):
        now = time.time()
        with self.lock:
            times = [t for t in self.fails.get(ip, []) if now - t < FTP_LOCK_SECONDS]
            if times:
                self.fails[ip] = times
            else:
                self.fails.pop(ip, None)
            return len(times) >= FTP_LOGIN_TRIES

    def wrong_password(self, ip):
        with self.lock:
            self.fails.setdefault(ip, []).append(time.time())

    def count(self, what, name="", ip=""):
        with self.lock:
            self.stats[what] += 1
            if what in ("added", "duplicates"):
                self.stats.update(last_at=now_iso(), last_name=name, last_from=ip)


class _FtpSession(socketserver.StreamRequestHandler):
    """One camera's control connection. The commands cameras use to send files are
    answered; anything that would read, list or delete is not offered."""

    def setup(self):
        super().setup()
        self.rc = self.server.receiver
        self.ip = self.client_address[0]
        self.user, self.authed, self.cwd = None, False, "/"
        self.pasv, self.active = None, None
        self.held = {}      # virtual path -> (part, sha256, size, seconds), oldest first
        self.sizes = {}     # virtual path -> size received, for SIZE
        self.rename_from = None

    def hang_up(self):
        try:
            self.request.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def reply(self, code, text):
        self.wfile.write(("%d %s\r\n" % (code, text)).encode("utf-8"))

    def handle(self):
        if self.rc.locked_out(self.ip):
            return self.reply(421, "Too many wrong passwords. Try again in a few minutes.")
        if not self.rc.join(self):
            return self.reply(421, "Too many connections.")
        try:
            self.request.settimeout(FTP_IDLE_SECONDS)
            self.reply(220, "Chhobighor ready for photos.")
            while True:
                line = self.rfile.readline(4097)
                if not line:
                    break
                if len(line) > 4096:
                    self.reply(500, "Line too long.")
                    break
                text = line.decode("utf-8", "replace").strip("\r\n\x00")
                cmd, _, arg = text.partition(" ")
                if not self.command(cmd.upper(), arg.strip()):
                    break
        except OSError:
            pass  # the camera went away (or the receiver was switched off)
        finally:
            self.close_data()
            for part, _sha, _size, _took in self.held.values():
                self.drop(part)
                self.rc.count("skipped")
            self.held.clear()
            self.rc.leave(self)

    def path(self, arg):
        """A path on the camera's side, made absolute against the current folder."""
        p = posixpath.normpath(posixpath.join(self.cwd, arg.replace("\\", "/")))
        return "/" + p.lstrip("/") if p != "/" else "/"

    @staticmethod
    def drop(part):
        try:
            os.remove(part)
        except OSError:
            pass

    def command(self, cmd, arg):
        if cmd == "QUIT":
            self.reply(221, "Goodbye.")
            return False
        if cmd == "USER":
            self.user, self.authed = arg, False
            self.reply(331, "Password, please.")
        elif cmd == "PASS":
            cfg = self.rc.app["config"]
            if self.user is None:
                self.reply(503, "Send USER first.")
            elif hmac.compare_digest(self.user.encode("utf-8"), str(cfg.get("ftp_user", "")).encode("utf-8")) \
                    & hmac.compare_digest(arg.encode("utf-8"), str(cfg.get("ftp_password", "")).encode("utf-8")) \
                    and cfg.get("ftp_password"):
                self.authed = True
                self.reply(230, "Logged in. Send your photos.")
            else:
                self.rc.wrong_password(self.ip)
                if self.rc.locked_out(self.ip):
                    self.reply(421, "Too many wrong passwords. Try again in a few minutes.")
                    return False
                self.reply(530, "Wrong user name or password.")
        elif cmd == "NOOP":
            self.reply(200, "OK.")
        elif cmd == "SYST":
            self.reply(215, "UNIX Type: L8")
        elif cmd == "FEAT":
            self.wfile.write(b"211-Features:\r\n UTF8\r\n SIZE\r\n PASV\r\n EPSV\r\n211 End\r\n")
        elif cmd == "OPTS":
            self.reply(200 if arg.upper().startswith("UTF8") else 501, "OK." if arg.upper().startswith("UTF8") else "Option not offered.")
        elif cmd in ("AUTH", "PBSZ", "PROT", "CCC"):
            self.reply(502, "Encryption (FTPS) isn't offered: use plain FTP.")
        elif cmd in ("CLNT", "HELP", "STAT"):
            self.reply(211 if cmd == "STAT" else 214 if cmd == "HELP" else 200, "Chhobighor receives photos.")
        elif not self.authed:
            self.reply(530, "Log in first.")
        else:
            self.logged_in(cmd, arg)
        return True

    def logged_in(self, cmd, arg):
        if cmd in ("PWD", "XPWD"):
            self.reply(257, '"%s" is the current folder.' % self.cwd.replace('"', '""'))
        elif cmd in ("CWD", "XCWD"):
            self.cwd = self.path(arg or "/")
            self.reply(250, "OK.")
        elif cmd in ("CDUP", "XCUP"):
            self.cwd = self.path("..")
            self.reply(250, "OK.")
        elif cmd in ("MKD", "XMKD"):  # folders are only names here (an event, say); nothing is made
            self.reply(257, '"%s" created.' % self.path(arg).replace('"', '""'))
        elif cmd == "TYPE":
            ok = arg.upper()[:1] in ("A", "I", "L")
            self.reply(200 if ok else 504, "Type set." if ok else "Type not offered.")
        elif cmd in ("MODE", "STRU"):
            ok = arg.upper() in ("S", "F")
            self.reply(200 if ok else 504, "OK." if ok else "Not offered.")
        elif cmd == "ALLO":
            self.reply(202, "No need.")
        elif cmd == "REST":
            if arg == "0":
                self.reply(350, "Starting from the beginning.")
            else:
                self.reply(504, "Resuming isn't offered: send the whole file again.")
        elif cmd == "PASV":
            try:
                host, port = self.listen()
            except OSError:
                return self.reply(425, "Couldn't open a data port.")
            self.reply(227, "Entering Passive Mode (%s,%d,%d)." % (host.replace(".", ","), port >> 8, port & 255))
        elif cmd == "EPSV":
            if arg.upper() == "ALL":
                return self.reply(200, "OK.")
            try:
                _host, port = self.listen()
            except OSError:
                return self.reply(425, "Couldn't open a data port.")
            self.reply(229, "Entering Extended Passive Mode (|||%d|)." % port)
        elif cmd in ("PORT", "EPRT"):
            self.close_data()
            try:
                if cmd == "PORT":
                    n = [int(x) for x in arg.split(",")]
                    host, port = ".".join(str(x) for x in n[:4]), n[4] * 256 + n[5]
                else:
                    _, _proto, host, port, _ = arg.split(arg[0])
                    port = int(port)
            except (ValueError, IndexError):
                return self.reply(501, "Can't read that address.")
            if host != self.ip or not 0 < port < 65536:  # only back to the camera itself
                return self.reply(504, "Data connections go back to the camera only.")
            self.active = (host, port)
            self.reply(200, "OK.")
        elif cmd == "STOR":
            self.stor(self.path(arg))
        elif cmd in ("LIST", "NLST", "MLSD"):
            conn = self.data_or_reply()
            if conn:
                conn.close()  # nothing to list: the app only receives
                self.reply(226, "Nothing to list.")
        elif cmd == "SIZE":
            p = self.path(arg)
            if p in self.sizes:
                self.reply(213, str(self.sizes[p]))
            else:
                self.reply(550, "No such file.")
        elif cmd == "RNFR":
            p = self.path(arg)
            self.rename_from = p if p in self.held or p in self.sizes else None
            self.reply(350 if self.rename_from else 550, "Ready for the new name." if self.rename_from else "No such file.")
        elif cmd == "RNTO":
            old, self.rename_from = self.rename_from, None
            new = self.path(arg)
            if old is None:
                return self.reply(503, "Send RNFR first.")
            if old in self.held:
                part, sha, size, took = self.held.pop(old)
                self.sizes[new] = self.sizes.pop(old, size)
                return self.keep(part, new, sha, size, took, done=250)
            self.sizes[new] = self.sizes.pop(old)
            self.reply(250, "Renamed.")
        elif cmd == "DELE":
            p = self.path(arg)
            if p in self.held:
                self.drop(self.held.pop(p)[0])
                self.sizes.pop(p, None)
                self.reply(250, "Deleted.")
            else:
                self.reply(550, "Nothing here can be deleted.")
        elif cmd == "ABOR":
            self.close_data()
            self.reply(226, "Nothing to abort.")
        else:
            self.reply(502, "Not offered: this receiver only takes photos and videos.")

    # -- data connections
    def listen(self):
        self.close_data()
        host = self.request.getsockname()[0]
        for port in list(FTP_PASV_PORTS) + [0]:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            if os.name != "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                sock.listen(1)
            except OSError:
                sock.close()
                continue
            self.pasv = sock
            return host, sock.getsockname()[1]
        raise OSError("no data port")

    def close_data(self):
        if self.pasv:
            self.pasv.close()
        self.pasv, self.active = None, None

    def data_or_reply(self):
        """The data connection the camera asked for (PASV or PORT), or None after replying."""
        try:
            if self.pasv:
                self.pasv.settimeout(FTP_DATA_SECONDS)
                conn, addr = self.pasv.accept()
                if addr[0] != self.ip:
                    conn.close()
                    raise OSError("data connection from another address")
            elif self.active:
                conn = socket.create_connection(self.active, timeout=FTP_DATA_SECONDS)
            else:
                self.reply(425, "Use PASV or PORT first.")
                return None
        except OSError:
            self.close_data()
            self.reply(425, "Couldn't open the data connection.")
            return None
        self.close_data()
        conn.settimeout(FTP_DATA_SECONDS)
        self.reply(150, "Ready.")
        return conn

    def stor(self, path):
        name = posixpath.basename(path)
        if not name:
            return self.reply(501, "Give the file a name.")
        conn = self.data_or_reply()
        if not conn:
            return
        store = self.rc.app["store"]
        part = os.path.join(store.incoming, "ftp-%s.part" % secrets.token_hex(8))
        started, h, total = time.time(), hashlib.sha256(), 0
        try:
            store.ensure_dirs()
            fh = open(part, "wb")
        except OSError:
            conn.close()
            self.rc.count("failed")
            return self.reply(451, "The laptop couldn't save the file.")
        problem = None
        with conn, fh:
            while True:
                try:
                    block = conn.recv(MEDIA_BLOCK)
                except OSError:  # reset or timed out: a cut-off transfer
                    problem = (426, "The transfer was cut off. Send the file again.")
                    break
                if not block:
                    break
                total += len(block)
                if total > IMPORT_MAX:
                    problem = (552, "That file is too big.")
                    break
                try:
                    fh.write(block)
                except OSError as err:
                    problem = (452, "The laptop's drive is full." if err.errno == 28 else "The laptop couldn't save the file.")
                    break
                h.update(block)
        if problem:
            self.drop(part)
            self.rc.count("failed")
            return self.reply(*problem)
        self.sizes[path] = total
        self.keep(part, path, h.hexdigest(), total, time.time() - started)

    def keep(self, part, path, sha, size, took, done=226):
        """Add a received file to the app, or hold it if its name isn't a photo or video yet."""
        name = posixpath.basename(path)
        if name.startswith(".") or os.path.splitext(name)[1].lower() not in ALLOWED_EXT:
            if path in self.held:
                self.drop(self.held.pop(path)[0])
            self.held[path] = (part, sha, size, took)
            while len(self.held) > FTP_HELD_MAX:  # RAW files the camera never renames
                self.drop(self.held.pop(next(iter(self.held)))[0])
                self.rc.count("skipped")
            return self.reply(done, "Received.")
        cfg = self.rc.app["config"]
        info = {"name": name, "guest": cfg.get("ftp_from", ""), "note": "", "ua": "",
                "event": event_for(path.lstrip("/"), cfg.get("events") or [], cfg.get("ftp_event", "")),
                "import": True, "dest": cfg.get("ftp_dest", "approved"),
                "source": "ftp", "device": "Camera over Wi-Fi (FTP)"}
        try:
            res = self.rc.app["store"]._add(part, sha, size, info, took)
        except OSError as err:
            self.drop(part)
            self.rc.count("failed")
            return self.reply(452 if err.errno == 28 else 451,
                              "The laptop's drive is full." if err.errno == 28 else "The laptop couldn't save the file.")
        self.rc.count("added" if res["status"] == "done" else "duplicates", name, self.ip)
        self.reply(done, "Saved." if res["status"] == "done" else "Already here.")


def resume_watch(app):
    """Start the watch folder again if one was running when the app last closed."""
    w = app["store"].settings.get("watch")
    if not w:
        return None
    err = app["importer"].start(w["folder"], w["from"], w["event"], w["use_folders"], w["dest"],
                                watch=True, resume=True)
    if err:
        app["store"].set_watch(None)
    return err


def _same_size(path, size):
    try:
        return os.path.getsize(path) == size
    except OSError:
        return False


def _gb(n):
    return "%.1f GB" % (n / 1073741824) if n >= 107374182 else "%d MB" % max(1, n // 1048576)


# ---------------------------------------------------------------- capture time

def _exif_datetime(tiff):
    """DateTimeOriginal (or DateTime) from a TIFF/EXIF block, as a naive datetime."""
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return None
    end = "<" if tiff[:2] == b"II" else ">"

    def u16(off):
        return struct.unpack_from(end + "H", tiff, off)[0]

    def u32(off):
        return struct.unpack_from(end + "I", tiff, off)[0]

    def entries(ifd):
        if ifd <= 0 or ifd + 2 > len(tiff):
            return {}
        out = {}
        for i in range(min(u16(ifd), 512)):
            e = ifd + 2 + i * 12
            if e + 12 > len(tiff):
                break
            out[u16(e)] = (u16(e + 2), u32(e + 4), e + 8)
        return out

    def ascii_at(entry):
        typ, count, valoff = entry
        if typ != 2 or count < 19:
            return None
        off = valoff if count <= 4 else u32(valoff)
        raw = tiff[off:off + 19]
        try:
            return dt.datetime.strptime(raw.decode("ascii"), "%Y:%m:%d %H:%M:%S")
        except (UnicodeDecodeError, ValueError):
            return None

    try:
        ifd0 = entries(u32(4))
        if 0x8769 in ifd0:  # pointer to the Exif sub-IFD
            sub = entries(u32(ifd0[0x8769][2]))
            for tag in (0x9003, 0x9004):  # DateTimeOriginal, DateTimeDigitized
                if tag in sub:
                    found = ascii_at(sub[tag])
                    if found:
                        return found
        if 0x0132 in ifd0:  # DateTime
            return ascii_at(ifd0[0x0132])
    except struct.error:
        return None
    return None


def jpeg_taken_at(fh):
    """Walk JPEG markers to the APP1 Exif segment."""
    if fh.read(2) != b"\xff\xd8":
        return None
    for _ in range(64):
        head = fh.read(4)
        if len(head) < 4 or head[0] != 0xFF:
            return None
        marker, length = head[1], struct.unpack(">H", head[2:])[0]
        if marker in (0xDA, 0xD9):  # start of scan / end: no more metadata
            return None
        body = fh.read(max(0, length - 2))
        if marker == 0xE1 and body.startswith(b"Exif\x00\x00"):
            return _exif_datetime(body[6:])
    return None


MP4_EPOCH = dt.datetime(1904, 1, 1, tzinfo=dt.timezone.utc)


def mp4_taken_at(fh, size):
    """creation_time from moov/mvhd (seconds since 1904, UTC), as local time."""
    def boxes(start, stop):
        pos = start
        while pos + 8 <= stop:
            fh.seek(pos)
            head = fh.read(8)
            if len(head) < 8:
                return
            n, kind = struct.unpack(">I4s", head)
            hdr = 8
            if n == 1:
                n = struct.unpack(">Q", fh.read(8))[0]
                hdr = 16
            elif n == 0:
                n = stop - pos
            if n < hdr:
                return
            yield kind, pos + hdr, pos + n
            pos += n

    for kind, body, stop in boxes(0, size):
        if kind != b"moov":
            continue
        for sub, sbody, _ in boxes(body, stop):
            if sub != b"mvhd":
                continue
            fh.seek(sbody)
            version = fh.read(4)[:1]
            raw = fh.read(8 if version == b"\x01" else 4)
            secs = int.from_bytes(raw, "big") if raw else 0
            if secs <= 0:
                return None
            try:
                return (MP4_EPOCH + dt.timedelta(seconds=secs)).astimezone().replace(tzinfo=None)
            except (OverflowError, ValueError):
                return None
    return None


def capture_time(path):
    """When a photo or video was taken, from the file itself, or None."""
    ext = os.path.splitext(path)[1].lower()
    try:
        with open(path, "rb") as fh:
            if ext in (".jpg", ".jpeg"):
                found = jpeg_taken_at(fh)
            elif ext in (".mp4", ".mov", ".m4v", ".3gp"):
                found = mp4_taken_at(fh, os.path.getsize(path))
            else:
                found = None
    except (OSError, struct.error, ValueError):
        return None
    # Ignore nonsense clocks (unset cameras report 1970 or 2000-01-01).
    if found and dt.datetime(2005, 1, 1) <= found <= dt.datetime.now() + dt.timedelta(days=2):
        return found.isoformat(timespec="seconds")
    return None


NAME_STAMP_RE = re.compile(r"(?<!\d)(20\d\d)(\d\d)(\d\d)[_\-T ]?(\d\d)(\d\d)(\d\d)(?!\d{4,})")
NAME_DAY_RE = re.compile(r"(?:IMG|VID|PTT)-(20\d\d)(\d\d)(\d\d)-WA\d+", re.I)


def name_time(name):
    """Capture time from common phone file names.

    Returns (iso, precise): IMG_20251214_180509.jpg, PXL_20251214_180509123.jpg and
    20251214_180509.mp4 give the full time; WhatsApp's IMG-20251214-WA0007.jpg gives
    only the day (returned as noon, precise=False).
    """
    plausible = lambda d: dt.datetime(2005, 1, 1) <= d <= dt.datetime.now() + dt.timedelta(days=2)
    m = NAME_STAMP_RE.search(name or "")
    if m:
        try:
            when = dt.datetime(*map(int, m.groups()))
            if plausible(when):
                return when.isoformat(timespec="seconds"), True
        except ValueError:
            pass
    m = NAME_DAY_RE.search(name or "")
    if m:
        try:
            when = dt.datetime(*map(int, m.groups()), 12, 0, 0)
            if plausible(when):
                return when.isoformat(timespec="seconds"), False
        except ValueError:
            pass
    return None, False


def modified_to_iso(ms):
    """A phone's File.lastModified (ms since epoch) as local ISO time, if plausible."""
    try:
        when = dt.datetime.fromtimestamp(int(ms) / 1000.0)
    except (TypeError, ValueError, OverflowError, OSError):
        return None
    if dt.datetime(2005, 1, 1) <= when <= dt.datetime.now() + dt.timedelta(days=2):
        return when.isoformat(timespec="seconds")
    return None


def best_taken_at(path, original_name, modified_ms, received=None):
    """Best guess at when something was taken, and where the guess came from:
    the file's own metadata, a timestamped file name, the phone's file date,
    a WhatsApp day stamp, or finally the time it arrived."""
    found = capture_time(path)
    if found:
        return found, "file"
    named, precise = name_time(original_name)
    if named and precise:
        return named, "name"
    phone = modified_to_iso(modified_ms)
    if phone:
        return phone, "phone"
    if named:
        return named, "name-day"
    return received or now_iso(), "received"


def group_moments(items, gap_minutes):
    """Split items into moments: same event, and no gap longer than `gap_minutes`.

    `items` are public dicts with "event" and "taken_at". Returns a list of
    {"event", "start", "end", "ids"} ordered by start time.
    """
    gap = dt.timedelta(minutes=max(1, gap_minutes))
    by_event = {}
    for it in items:
        by_event.setdefault(it.get("event") or "", []).append(it)
    moments = []
    for event, group in by_event.items():
        group.sort(key=lambda i: (i["taken_at"], i["id"]))
        cur, last = None, None
        for it in group:
            when = dt.datetime.fromisoformat(it["taken_at"])
            if cur is None or when - last > gap:
                cur = {"event": event, "start": it["taken_at"], "end": it["taken_at"], "ids": []}
                moments.append(cur)
            cur["ids"].append(it["id"])
            cur["end"] = it["taken_at"]
            last = when
    moments.sort(key=lambda m: (m["start"], m["event"]))
    return moments


def similar_groups(items, max_bits=SIMILAR_BITS, max_colors=SIMILAR_COLORS, window_s=SIMILAR_SECONDS):
    """Group near-identical photos (bursts, the same shot twice) taken close together.

    `items` are public dicts with "id", "dhash", "colors", "taken_at" and optionally
    "sharp". Two photos are similar when their dHashes differ in at most `max_bits`
    bits, their colour grids by at most `max_colors` on average, and they were taken
    within `window_s` seconds. A photo joins a group only if it is similar to every
    photo in it, so A~B and B~C never drag an unlike C in with A: "keep the sharpest,
    reject the rest" must never reject a different picture.
    Returns [{"ids": [...], "best": id}] for groups of 2 or more, sharpest first,
    ordered by when each group starts. Pure, so it is tested directly.
    """
    rows = []
    for it in items:
        h, c = it.get("dhash") or "", it.get("colors") or ""
        if not DHASH_RE.match(h) or not COLORS_RE.match(c):
            continue
        try:
            when = dt.datetime.fromisoformat(it["taken_at"]).timestamp()
        except (KeyError, TypeError, ValueError):
            continue
        rows.append((when, it["id"], int(h, 16), bytes.fromhex(c), it.get("sharp")))
    rows.sort(key=lambda r: (r[0], r[1]))

    limit, sub = max_colors * 48, operator.sub
    groups = []
    for r in rows:
        home, when, h, c = None, r[0], r[2], r[3]
        for g in reversed(groups):  # the most recent group that it fits entirely
            if when - g[0][0] > window_s:
                break               # this group (and every older one) started too long ago
            if len(g) >= SIMILAR_MAX:
                continue
            for m in g:             # cheapest test first
                if (h ^ m[2]).bit_count() > max_bits or sum(map(abs, map(sub, c, m[3]))) > limit:
                    break
            else:
                home = g
                break
        if home is None:
            groups.append([r])
        else:
            home.append(r)
    out = []
    for members in groups:
        if len(members) < 2:
            continue
        members.sort(key=lambda r: (-(r[4] if isinstance(r[4], (int, float)) else -1), r[0], r[1]))
        out.append((min(m[0] for m in members), {"ids": [m[1] for m in members], "best": members[0][1]}))
    out.sort(key=lambda g: (g[0], g[1]["best"]))
    return [g for _, g in out]


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


_IPS_CACHE = {"at": 0.0, "value": None}


def local_ipv4s(max_age=5.0):
    """Every IPv4 address this laptop has, best guess for guests first. Runs
    `ipconfig` (~70 ms), so results are reused for a few seconds; pass 0 to force."""
    now = time.time()
    if _IPS_CACHE["value"] is not None and now - _IPS_CACHE["at"] < max_age:
        return list(_IPS_CACHE["value"])
    ips = _local_ipv4s()
    _IPS_CACHE.update(at=now, value=ips)
    return list(ips)


def _local_ipv4s():
    found = set()
    # Looking up this computer's own name helps on Windows (a fallback if ipconfig's
    # wording differs). Not elsewhere: a Mac's name ends in .local, and resolving it
    # can stall for many seconds (multicast DNS); ifconfig and ip list every address.
    if os.name == "nt":
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                found.add(info[4][0])
        except OSError:
            pass
    # A UDP "connect" sends nothing; it only asks the OS which address it would use.
    for target in ("192.168.137.255", "10.255.255.255", "192.168.255.255", "172.31.255.255"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((target, 9))
            found.add(s.getsockname()[0])
            s.close()
        except OSError:
            pass
    cmds = [["ipconfig"]] if os.name == "nt" else [["ip", "-4", "-o", "addr"], ["ifconfig"]]
    for cmd in cmds:
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=4,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            if cmd[0] == "ipconfig":
                lines = [ln for ln in out.splitlines() if "IPv4" in ln]
                found.update(re.findall(r"(\d{1,3}(?:\.\d{1,3}){3})", "\n".join(lines)))
            else:
                found.update(re.findall(r"inet (?:addr:)?(\d{1,3}(?:\.\d{1,3}){3})", out))
        except (OSError, subprocess.SubprocessError):
            pass
    good = []
    for ip in found:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.is_loopback or a.is_link_local or a.is_multicast or a.is_unspecified:
            continue
        if not a.is_private:
            continue
        if ip.endswith(".255") or ip.endswith(".0"):
            continue  # broadcast / network / masks picked up from ipconfig output
        if ip.startswith("255.") or ip.startswith("0."):
            continue
        good.append(ip)

    def rank(ip):
        if ip == "192.168.137.1":
            return (0, ip)  # Windows Mobile Hotspot
        if ip.startswith("172.20.10."):
            return (1, ip)  # iPhone Personal Hotspot
        if ip.startswith("192.168.43.") or ip.startswith("10.42."):
            return (1, ip)  # Android hotspot
        if ip.startswith("192.168."):
            return (2, ip)
        if ip.startswith("10."):
            return (3, ip)
        return (4, ip)

    return sorted(set(good), key=rank)


def network_mode(ips):
    if not ips:
        return "none"
    first = ips[0]
    if first == "192.168.137.1":
        return "laptop-hotspot"
    if first.startswith("172.20.10.") or first.startswith("192.168.43.") or first.startswith("10.42."):
        return "phone-hotspot"
    return "shared-network"


ALBUM_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root{{color-scheme:light dark}}
body{{margin:0;background:#121730;color:#F7F1E6;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
header{{padding:28px 20px 8px;max-width:1300px;margin:0 auto}}
h1{{margin:0;font:600 34px/1.15 Georgia,serif}} .k{{color:#F2A93B;font-family:Georgia,serif;font-size:18px}}
.sub{{color:#B9BCD6;margin:6px 0 0}}
main{{max-width:1300px;margin:0 auto;padding:16px 20px 48px;display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}}
figure{{margin:0;background:#1B2242;border-radius:14px;overflow:hidden}}
figure a{{display:block;aspect-ratio:1/1;background:#242C52}}
img,video{{width:100%;height:100%;object-fit:cover;display:block}}
figcaption{{padding:8px 10px 10px;font-size:13px;color:#B9BCD6}} figcaption b{{color:#F7F1E6}}
</style></head><body>
<header><div class="k">{couple}</div><h1>{album}</h1><p class="sub">{sub}</p></header>
<main>
{figures}
</main></body></html>
"""


def n_items(n):
    return "1 photo or video" if n == 1 else "%d photos and videos" % n


def write_album_index(folder, album, couple, entries):
    """A self-contained gallery page using relative links, so the album folder can
    be copied to a USB stick or another computer and still open in any browser."""
    figs = []
    for fname, meta in entries:
        href = html.escape(fname, quote=True)
        is_video = os.path.splitext(fname)[1].lower() in VIDEO_EXT
        media = ('<video src="%s" preload="metadata" muted playsinline></video>' % href if is_video
                 else '<img src="%s" loading="lazy" alt="">' % href)
        when = (meta.get("taken_at") or "").replace("T", " ")[:16]
        bits = [html.escape(x) for x in (meta.get("event"), when) if x]
        if meta.get("guest"):  # no made-up "A guest" when nobody gave a name
            bits.insert(0, "<b>%s</b>" % html.escape(meta["guest"]))
        if meta.get("note"):
            bits.append("“%s”" % html.escape(meta["note"]))
        figs.append('<figure><a href="%s">%s</a><figcaption>%s</figcaption></figure>'
                    % (href, media, " · ".join(bits)))
    page = ALBUM_PAGE.format(title=html.escape(album), album=html.escape(album), couple=html.escape(couple or ""),
                             sub="%s · open any one to see it full size" % n_items(len(entries)),
                             figures="\n".join(figs))
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(page)


def write_guest_list(folder, album, couple, guests):
    """The front page of a one-album-per-guest export: a card per guest, linking to
    their folder's own index.html. `guests` is [(subfolder, name, entries)]."""
    figs = []
    for sub, name, entries in guests:
        base = quote(sub) + "/"
        cover = next((f for f, _ in entries if os.path.splitext(f)[1].lower() not in VIDEO_EXT), None)
        if cover:
            media = '<img src="%s" loading="lazy" alt="">' % html.escape(base + quote(cover), quote=True)
        elif entries:
            media = '<video src="%s" preload="metadata" muted playsinline></video>' % html.escape(base + quote(entries[0][0]), quote=True)
        else:
            media = ""
        figs.append('<figure><a href="%s">%s</a><figcaption><b>%s</b> · %s</figcaption></figure>'
                    % (html.escape(base + "index.html", quote=True), media, html.escape(name), n_items(len(entries))))
    page = ALBUM_PAGE.format(title=html.escape(album), album=html.escape(album), couple=html.escape(couple or ""),
                             sub="%s · open a name to see the photos they sent" % ("1 guest" if len(guests) == 1 else "%d guests" % len(guests)),
                             figures="\n".join(figs))
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(page)


# ---------------------------------------------------------------- app state

class Store:
    """The data folder: _review, library/<event>, _rejected and in-progress uploads.

    Files on disk are the truth. Every item is a media file plus a `<file>.json`
    sidecar; its id is the SHA-256 of the file, and its status is the folder it
    is in. `items` is an in-memory index rebuilt from disk at startup.
    """

    def __init__(self, root, max_bytes, defaults=None, autosave=True):
        self.root = os.path.abspath(root)
        self.review = os.path.join(self.root, "_review")
        self.incoming = os.path.join(self.review, ".incoming")
        self.library = os.path.join(self.root, "library")
        self.rejected = os.path.join(self.root, "_rejected")
        self.thumbs_dir = os.path.join(self.root, ".thumbs")
        self.ensure_dirs()
        self.thumbs = {n[:-4] for n in os.listdir(self.thumbs_dir) if n.endswith(".jpg") and SHA_RE.match(n[:-4])}
        self.thumb_leases = {}         # sha -> lease expiry (a laptop page is making its preview)
        self.thumb_failed = set()      # the laptop browser couldn't decode these (e.g. HEIC)
        self.measure_leases = {}       # sha -> lease expiry (a page is measuring its preview)
        self.measure_failed = set()
        self.faceidx = FaceIndex(self.root)
        self.share_cache = {}          # person id -> (versions, person): who a phone link shows
        self.settings_path = os.path.join(self.root, "settings.json")
        self.cover_path = os.path.join(self.root, "cover.jpg")  # the gallery cover, drawn by the laptop browser
        self.likes_path = os.path.join(self.root, "likes.json")
        self.likes = {}                # sha -> set of phone hashes that gave it a heart
        self.like_times = {}           # phone hash or "ip:" + address -> recent like times (rate limit)
        try:
            with open(self.likes_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            if isinstance(saved, dict):
                self.likes = {k: {o for o in v if isinstance(o, str) and SHA_RE.match(o)}
                              for k, v in saved.items() if SHA_RE.match(k) and isinstance(v, list)}
        except (OSError, ValueError):
            pass
        self.settings = {"guest_gallery": (defaults or {}).get("guest_gallery", "off"), "gallery_cover": ""}
        if self.settings["guest_gallery"] not in GALLERY_MODES:
            self.settings["guest_gallery"] = "off"
        try:
            with open(self.settings_path, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            if isinstance(saved, dict) and saved.get("guest_gallery") in GALLERY_MODES:
                self.settings["guest_gallery"] = saved["guest_gallery"]
            if isinstance(saved, dict) and SHA_RE.match(str(saved.get("gallery_cover", ""))):
                self.settings["gallery_cover"] = saved["gallery_cover"]
            w = saved.get("watch") if isinstance(saved, dict) else None
            if isinstance(w, dict) and isinstance(w.get("folder"), str) and w["folder"] \
                    and isinstance(w.get("from"), str) and isinstance(w.get("event"), str) \
                    and isinstance(w.get("use_folders"), bool) and w.get("dest") in ("review", "approved"):
                self.settings["watch"] = {k: w[k] for k in ("folder", "from", "event", "use_folders", "dest")}
        except (OSError, ValueError):
            pass
        self.max_bytes = max_bytes
        self.lock = threading.Lock()   # guards items, pending and file moves
        self.locks = {}
        self.started = {}
        self.items = {}                # sha256 -> {"meta": dict, "path": media path, "sig": sidecar [mtime_ns, size]}
        self.pending = set()           # sha256 of uploads being saved right now
        self.seen_files = {}           # (path, size, mtime_ns) -> sha256: folder imports skip re-hashing
        # Bumped on every change pages can see; the list APIs use it as their ETag, so
        # a page polling every few seconds gets "304 Not Modified" until something changes.
        self.version = int(time.time() * 1000)
        self.index_path = os.path.join(self.root, ".index.json")
        self.index_lock = threading.Lock()
        self.dirty = False
        self.scan()
        if autosave:
            threading.Thread(target=self._autosave, daemon=True).start()

    def ensure_dirs(self):
        """Create the folder structure if any of it is missing: at startup, and again
        before writing, in case someone deleted a folder while the app was running."""
        for d in (self.root, self.library, self.review, self.incoming, self.rejected, self.thumbs_dir):
            os.makedirs(d, exist_ok=True)

    def changed(self):
        """Call with self.lock held whenever something pages can see has changed."""
        self.version += 1
        self.dirty = True

    # -- index
    def _load_index(self):
        try:
            with open(self.index_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return {}
        entries = data.get("entries") if isinstance(data, dict) and data.get("v") == INDEX_FORMAT else None
        return entries if isinstance(entries, dict) else {}

    def scan(self):
        """Build the index from the folders. Opening each sidecar costs ~2 ms on Windows
        (antivirus), so sidecars whose size and modified time match the saved index
        (.index.json) are taken from it; only new or changed ones are read."""
        cached, items, read = self._load_index(), {}, [0]

        def walk(folder, status, recursive):
            try:
                entries = list(os.scandir(folder))
            except OSError:
                return
            files = {e.name for e in entries if e.is_file(follow_symlinks=False)}
            subdirs = []
            for e in entries:
                if e.name not in files:
                    if recursive and not e.name.startswith(".") and e.is_dir(follow_symlinks=False):
                        subdirs.append(e.path)
                    continue
                if not e.name.endswith(".json") or e.name[:-5] not in files:
                    continue
                try:
                    st = e.stat()
                except OSError:
                    continue
                sig = [st.st_mtime_ns, st.st_size]
                hit = cached.get(os.path.relpath(e.path, self.root))
                if isinstance(hit, list) and len(hit) == 3 and hit[:2] == sig and isinstance(hit[2], dict):
                    meta = dict(hit[2])
                else:
                    try:
                        with open(e.path, "r", encoding="utf-8") as fh:
                            meta = json.load(fh)
                    except (OSError, ValueError):
                        continue
                    read[0] += 1
                sha = meta.get("sha256") if isinstance(meta, dict) else None
                if not isinstance(sha, str) or not SHA_RE.match(sha) or sha in items:
                    continue
                media = os.path.join(folder, e.name[:-5])
                meta["status"] = status  # the folder wins over what the sidecar says
                if not meta.get("taken_at"):  # sidecars from before stage 3
                    meta["taken_at"], meta["taken_source"] = best_taken_at(
                        media, meta.get("original_name"), None, meta.get("received_at"))
                items[sha] = {"meta": meta, "path": media, "sig": sig}
            for d in subdirs:
                walk(d, status, recursive)

        walk(self.review, "review", False)
        walk(self.library, "approved", True)
        walk(self.rejected, "rejected", True)
        with self.lock:
            self.items = items
            self.changed()
            self.dirty = bool(read[0]) or len(items) != len(cached)
        if self.dirty:
            self.save_index()

    def save_index(self):
        """Write .index.json (all sidecars with their size and modified time)."""
        with self.index_lock:
            with self.lock:
                entries = {os.path.relpath(it["path"] + ".json", self.root): it["sig"] + [it["meta"]]
                           for it in self.items.values() if it.get("sig")}
                self.dirty = False
            try:
                os.makedirs(self.root, exist_ok=True)
                write_json(self.index_path, {"v": INDEX_FORMAT, "entries": entries}, compact=True)
            except OSError:
                self.dirty = True

    def _autosave(self):
        while True:
            time.sleep(30)
            if self.dirty:
                self.save_index()

    def path_of(self, sha):
        with self.lock:
            it = self.items.get(sha)
            return it["path"] if it else None

    def counts(self):
        out = dict.fromkeys(STATUSES, 0)
        with self.lock:
            for it in self.items.values():
                out[it["meta"]["status"]] += 1
        return out

    def public(self, sha, it):
        m = it["meta"]
        ext = os.path.splitext(it["path"])[1].lower()
        return {
            "id": sha, "status": m["status"], "url": "/media/" + sha, "ext": ext,
            "kind": "video" if ext in VIDEO_EXT else "photo",
            "name": m.get("original_name") or os.path.basename(it["path"]),
            "guest": m.get("guest", ""), "event": m.get("event", ""), "note": m.get("note", ""),
            "device": m.get("device", ""), "size": m.get("size", 0),
            "received_at": m.get("received_at", ""), "approved_at": m.get("approved_at", ""),
            "taken_at": m.get("taken_at") or m.get("received_at", ""),
            "favourite": bool(m.get("favourite")),
            "thumb": sha in self.thumbs,
            "likes": len(self.likes.get(sha, ())),   # hearts from guests in the gallery
            # smart review (photos, once the laptop browser has measured them)
            "sharp": m.get("sharp"), "dhash": m.get("dhash", ""), "colors": m.get("colors", ""),
            "blurry": isinstance(m.get("sharp"), (int, float)) and m["sharp"] < BLUR_LIMIT,
            # videos only: "own" plays the video's sound on the wall, "music" keeps the playlist going
            "audio": "music" if m.get("audio") == "music" else "own",
            "nofind": bool(m.get("nofind")),            # left out of guests' "Find me"
        }

    def list(self, status):
        """Items with this status, newest first (by approval time for approved items)."""
        key = "approved_at" if status == "approved" else "received_at"
        with self.lock:
            out = [self.public(sha, it) for sha, it in self.items.items() if it["meta"]["status"] == status]
        out.sort(key=lambda p: (p[key], p["received_at"]), reverse=True)
        return out

    def details(self, ids):
        """Full public records for these ids (any status), in the order asked."""
        with self.lock:
            return [self.public(sha, self.items[sha]) for sha in ids if sha in self.items]

    def library_sections(self, view="moments", fav=False, event=None, gap_minutes=45, people=None, sort="count"):
        """The Library's layout without the item records: groups (events, or guests)
        of sections (moments) holding ids, so the page builds placeholders and loads
        records only for what scrolls into view (POST /api/items/details).

        Each section has `sigs`, one short signature per id that changes when anything
        shown for that item changes (star, preview, sound, name, event, time), so a
        page re-fetches only those records; `sig` covers the whole section."""
        with self.lock:
            rows = [self.public(sha, it) for sha, it in self.items.items() if it["meta"]["status"] == "approved"]
        event_counts, favourites, loved = {}, 0, 0
        for p in rows:
            event_counts[p["event"]] = event_counts.get(p["event"], 0) + 1
            favourites += p["favourite"]
            loved += p["likes"] > 0
        shown = [p for p in rows if (not fav or p["favourite"]) and (event is None or p["event"] == event)]
        by_id = {p["id"]: p for p in shown}

        def item_sig(p):
            return hashlib.sha1(("%d|%d|%s|%s|%s|%s|%s|%d|%d" % (
                p["favourite"], p["thumb"], p["audio"], p["guest"], p["event"], p["taken_at"], p["note"], p["likes"],
                p["nofind"]
            )).encode("utf-8")).hexdigest()[:8]

        def section(key, ids, start="", end=""):
            sigs = [item_sig(by_id[i]) for i in ids]
            whole = hashlib.sha1(("".join(ids) + "".join(sigs)).encode("ascii")).hexdigest()[:12]
            return {"key": key, "start": start, "end": end, "count": len(ids), "ids": ids, "sigs": sigs, "sig": whole}

        groups = []
        if view == "people":  # who is in each photo; a photo with two people is in both
            taken = [p["id"] for p in sorted(shown, key=lambda p: (p["taken_at"], p["id"]))]
            seen = set()
            for person in people or ():
                ids = [i for i in taken if i in person["shas"]]
                if ids:
                    seen.update(ids)
                    groups.append({"title": person["name"], "kind": "person", "key": person["id"],
                                   "source": person["source"], "face": self.face_json(person["face"]),
                                   "share": person.get("share", ""),
                                   "count": len(ids), "sections": [section("p|" + person["id"], ids)]})
            if sort == "name":
                groups.sort(key=lambda g: (g["title"].casefold(), -g["count"]))
            else:
                groups.sort(key=lambda g: (-g["count"], g["title"].casefold()))
            shown = [by_id[i] for i in taken if i in seen]
        elif view == "loved":  # guests' hearts, most first
            ids = [p["id"] for p in sorted((p for p in shown if p["likes"]),
                                           key=lambda p: (-p["likes"], p["taken_at"], p["id"]))]
            if ids:
                groups.append({"title": "Most loved by guests", "kind": "loved", "count": len(ids),
                               "sections": [section("loved", ids)]})
            shown = [by_id[i] for i in ids]
        elif view == "guests":
            by_guest = {}
            for p in sorted(shown, key=lambda p: (p["taken_at"], p["id"])):
                by_guest.setdefault(p["guest"], []).append(p["id"])
            for g in sorted(by_guest, key=lambda g: (-len(by_guest[g]), g.lower())):
                ids = by_guest[g]
                groups.append({"title": g, "kind": "guest", "count": len(ids),
                               "sections": [section("g|" + g, ids)]})
        else:
            index = {}
            for m in group_moments(shown, gap_minutes):
                if m["event"] not in index:
                    index[m["event"]] = len(groups)
                    groups.append({"title": m["event"], "kind": "event", "count": 0, "sections": []})
                grp = groups[index[m["event"]]]
                grp["sections"].append(section("m|%s|%s" % (m["event"], m["start"]), m["ids"], m["start"], m["end"]))
                grp["count"] += len(m["ids"])
        return {"total": len(rows), "favourites": favourites, "shown": len(shown), "loved": loved,
                "event_counts": event_counts, "groups": groups}

    def arrivals(self):
        """Every sidecar ever received (any status), newest first. Used by the phone test page."""
        with self.lock:
            out = [dict(it["meta"]) for it in self.items.values()]
        out.sort(key=lambda m: m.get("received_at", ""), reverse=True)
        return out

    # -- custom wall frame
    @property
    def frame_path(self):
        return os.path.join(self.root, "frame.png")

    def frame_version(self):
        try:
            return int(os.path.getmtime(self.frame_path))
        except OSError:
            return 0

    # -- settings
    def set_watch(self, watch):
        """Remember the watched folder (a dict), or forget it (None), so a restart resumes it."""
        with self.lock:
            if watch:
                self.settings["watch"] = watch
            else:
                self.settings.pop("watch", None)
            self.ensure_dirs()
            write_json(self.settings_path, self.settings)

    def set_gallery(self, mode):
        with self.lock:
            self.settings["guest_gallery"] = mode
            self.ensure_dirs()
            write_json(self.settings_path, self.settings)
            self.changed()

    def set_cover(self, sha, data):
        """Make an approved photo the gallery cover. `data` is the JPEG the laptop
        browser drew from it. Returns an error message, or None."""
        with self.lock:
            it = self.items.get(sha)
            if not it:
                return "Unknown item."
            if it["meta"]["status"] != "approved":
                return "Only a photo on the wall can be the cover."
            if os.path.splitext(it["path"])[1].lower() in VIDEO_EXT:
                return "Choose a photo for the cover, not a video."
        self.ensure_dirs()
        tmp = self.cover_path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        replace_retry(tmp, self.cover_path)
        with self.lock:
            self.settings["gallery_cover"] = sha
            write_json(self.settings_path, self.settings)
            self.changed()
        return None

    def clear_cover(self):
        with self.lock:
            self.settings["gallery_cover"] = ""
            self.ensure_dirs()
            write_json(self.settings_path, self.settings)
            self.changed()
        try:
            os.remove(self.cover_path)
        except OSError:
            pass

    def cover(self, open_only=True):
        """The cover's id while guests may see it: the gallery is open and the photo
        is still approved (a photo taken off the wall takes the cover with it).
        open_only=False skips the gallery check (the Library shows the cover either way)."""
        with self.lock:
            sha = self.settings.get("gallery_cover", "")
            it = self.items.get(sha) if sha else None
            if not it or it["meta"]["status"] != "approved" or (open_only and self.settings["guest_gallery"] == "off"):
                return ""
        return sha if os.path.exists(self.cover_path) else ""

    # -- previews: made by a laptop browser (stdlib can't decode JPEG), stored as .thumbs/<sha>.jpg
    def thumb_path(self, sha):
        return os.path.join(self.thumbs_dir, sha + ".jpg")

    def thumbs_wanted(self, limit=4):
        """Items still needing a preview, approved first, each leased to one page for a while."""
        now = time.time()
        with self.lock:
            todo = [(it["meta"]["status"] != "approved", it["meta"].get("received_at", ""), sha)
                    for sha, it in self.items.items()
                    if sha not in self.thumbs and sha not in self.thumb_failed
                    and self.thumb_leases.get(sha, 0) < now and it["meta"]["status"] != "rejected"]
            todo.sort()
            out = []
            for _, _, sha in todo[:limit]:
                self.thumb_leases[sha] = now + THUMB_LEASE_SECONDS
                it = self.items[sha]
                out.append({"id": sha, "url": "/media/" + sha,
                            "kind": "video" if os.path.splitext(it["path"])[1].lower() in VIDEO_EXT else "photo"})
            left = sum(1 for sha, it in self.items.items() if sha not in self.thumbs
                       and sha not in self.thumb_failed and it["meta"]["status"] != "rejected")
            # Photos that got their preview before smart review existed: measure the preview.
            if len(out) < limit:
                more = [(it["meta"]["status"] != "review", it["meta"].get("received_at", ""), sha)
                        for sha, it in self.items.items()
                        if sha in self.thumbs and "colors" not in it["meta"] and sha not in self.measure_failed
                        and self.measure_leases.get(sha, 0) < now and it["meta"]["status"] != "rejected"
                        and os.path.splitext(it["path"])[1].lower() not in VIDEO_EXT]
                more.sort()
                for _, _, sha in more[:limit - len(out)]:
                    self.measure_leases[sha] = now + THUMB_LEASE_SECONDS
                    out.append({"id": sha, "url": "/thumb/" + sha, "kind": "photo", "measure": True})
        return out, left

    def face_items(self, videos):
        """How many items faces are read in: photos, and videos only while People is on
        (Find me never shows videos, so reading them for it alone would be wasted)."""
        with self.lock:
            return sum(1 for it in self.items.values() if it["meta"]["status"] != "rejected"
                       and (videos or os.path.splitext(it["path"])[1].lower() not in VIDEO_EXT))

    def faces_wanted(self, limit=2, videos=True):
        """Selfies, photos and (with `videos`: People is on) videos for a laptop page to read
        faces in: approved first, and within that photos before videos (a video takes a few
        frames). The sorted list is kept until the items change (faces.js asks often)."""
        with self.lock:
            cached = getattr(self, "_face_photos", None)
            if not cached or cached[0] != (self.version, videos):
                order = sorted((it["meta"]["status"] != "approved",
                                os.path.splitext(it["path"])[1].lower() in VIDEO_EXT,
                                it["meta"].get("received_at", ""), sha)
                               for sha, it in self.items.items() if it["meta"]["status"] != "rejected"
                               and (videos or os.path.splitext(it["path"])[1].lower() not in VIDEO_EXT))
                cached = self._face_photos = ((self.version, videos), [p[-1] for p in order])
        out, left = self.faceidx.wanted(cached[1], limit)
        with self.lock:
            for w in out:
                it = self.items.get(w.get("id"))
                if it:
                    w["kind"] = "video" if os.path.splitext(it["path"])[1].lower() in VIDEO_EXT else "photo"
        return out, left

    def guest_names(self):
        """Phone hash -> the name it sends photos with most (for Find me guests in People)."""
        with self.lock:
            seen = {}
            for it in self.items.values():
                name = " ".join((it["meta"].get("guest") or "").split())
                if name:
                    for o in it["meta"].get("owners") or ():
                        c = seen.setdefault(o, {})
                        c[name] = c.get(name, 0) + 1
        return {o: max(c, key=lambda n: (c[n], n)) for o, c in seen.items()}

    def people(self, find_on, threshold):
        """Everyone the Library can sort photos by: the people the couple named and, with
        Find me on, guests who set it up, by the name they send photos with. One name (any
        case) is one person. [{id, name, shas, face, source: named|findme}]."""
        out, by_name = [], {}
        for p in self.faceidx.people_named():
            p["source"] = "named"
            out.append(p)
            by_name[p["name"].casefold()] = p
        if find_on:
            names = self.guest_names()
            for owner, shas, face in self.faceidx.find_people(threshold):
                name = names.get(owner)
                if not name:
                    continue  # never sent a photo with a name: nothing to call them
                p = by_name.get(name.casefold())
                if p:
                    p["shas"] = p["shas"] | shas
                    p["face"] = p["face"] or face
                else:
                    p = {"id": "f" + owner, "name": name, "shas": shas, "face": face, "source": "findme"}
                    out.append(p)
                    by_name[name.casefold()] = p
        for p in out:
            p["share"] = self.faceidx.share_token(p["id"])
        return out

    def face_json(self, face):
        if not face:
            return None
        sha, box = face
        return {"id": sha, "b": box, "thumb": sha in self.thumbs}

    def people_page(self, find_on, threshold):
        """GET /api/people: the people (photo counts are approved photos) and the groups of
        faces still to name."""
        with self.lock:
            approved = {sha for sha, it in self.items.items() if it["meta"]["status"] == "approved"}
        people = [{"id": p["id"], "name": p["name"], "count": len(p["shas"] & approved),
                   "face": self.face_json(p["face"]), "source": p["source"], "share": p["share"]}
                  for p in self.people(find_on, threshold)]
        people.sort(key=lambda p: (-p["count"], p["name"].casefold()))
        unnamed, total = self.faceidx.unnamed(PEOPLE_SUGGEST, approved)
        for u in unnamed:
            u["faces"] = [self.face_json(f) for f in u["faces"]]
        st = self.faceidx.stats()
        with self.faceidx.lock:
            hidden = len(self.faceidx.hidden)
        return {"people": people, "unnamed": unnamed, "unnamed_total": total, "hidden": hidden,
                "read": st["read"], "faces": st["faces"]}

    def photo_people(self, sha, find_on, threshold):
        """GET /api/people/photo: the faces in one photo and who they are."""
        faces = self.faceidx.photo_faces(sha)
        if find_on:
            names = self.guest_names()
            by_i = {f["i"]: f for f in faces}
            for owner, i in self.faceidx.guests_in(sha, threshold):
                f, name = by_i.get(i), names.get(owner)
                if f and name and not f["person"]:
                    f["person"] = {"id": "f" + owner, "name": name, "source": "findme"}
        for f in faces:
            f["thumb"] = sha in self.thumbs
        return faces

    def findable(self, it):
        """May "Find me" show this item? Approved photos the couple hasn't left out."""
        return it["meta"]["status"] == "approved" and not it["meta"].get("nofind") \
            and os.path.splitext(it["path"])[1].lower() not in VIDEO_EXT

    def found(self, owner, threshold):
        """The photos "Find me" found this phone's guest in, best match first."""
        if not owner:
            return []
        hits = self.faceidx.matches(owner, threshold)
        with self.lock:
            out = []
            for _dist, sha in hits:
                it = self.items.get(sha)
                if it and self.findable(it):
                    m = it["meta"]
                    out.append({"id": sha, "kind": "photo", "ext": os.path.splitext(it["path"])[1].lower(),
                                "thumb": sha in self.thumbs, "event": m.get("event", ""),
                                "taken_at": m.get("taken_at", "")})
        return out

    def found_item(self, owner, sha, threshold):
        """(path, meta) if this photo is one of this guest's matches, else None (a lookup)."""
        if not owner or not self.faceidx.is_match(owner, sha, threshold):
            return None
        with self.lock:
            it = self.items.get(sha)
            return (it["path"], dict(it["meta"])) if it and self.findable(it) else None

    def set_quality(self, sha, sharp, dhash, colors):
        """Store a photo's measurements (see BLUR_LIMIT) in its sidecar. False if unknown."""
        with self.lock:
            self.measure_leases.pop(sha, None)
            it = self.items.get(sha)
            if not it or os.path.splitext(it["path"])[1].lower() in VIDEO_EXT:
                return False
            new = dict(it["meta"], sharp=round(float(sharp), 1), dhash=dhash, colors=colors)
            try:
                write_json(it["path"] + ".json", new)
            except OSError:
                return False
            it["meta"], it["sig"] = new, file_sig(it["path"] + ".json")
            self.changed()
            return True

    def measure_failed_for(self, sha):
        with self.lock:
            if sha in self.items:
                self.measure_failed.add(sha)
            self.measure_leases.pop(sha, None)

    def save_thumb(self, sha, data):
        with self.lock:
            if sha not in self.items:
                return False
        self.ensure_dirs()
        tmp = self.thumb_path(sha) + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        replace_retry(tmp, self.thumb_path(sha))
        with self.lock:
            self.thumbs.add(sha)
            self.thumb_leases.pop(sha, None)
            self.changed()
        return True

    def thumb_failed_for(self, sha):
        with self.lock:
            if sha in self.items:
                self.thumb_failed.add(sha)
            self.thumb_leases.pop(sha, None)

    # -- "My photos": what one phone sent (owner = SHA-256 of its device id)
    def add_owner(self, sha, owner):
        """Another phone sent a photo we already have: it is theirs to see too."""
        with self.lock:
            it = self.items.get(sha)
            if not it or owner in it["meta"].get("owners", []):
                return
            owners = (it["meta"].get("owners", []) + [owner])[-OWNERS_MAX:]
            new = dict(it["meta"], owners=owners)
            try:
                write_json(it["path"] + ".json", new)
            except OSError:
                return
            it["meta"], it["sig"] = new, file_sig(it["path"] + ".json")
            self.changed()

    def mine(self, owner):
        """This phone's items, newest first, with a gentle state: waiting (for review),
        wall (approved) or hidden (rejected). Nothing private beyond what they sent."""
        states = {"review": "waiting", "approved": "wall", "rejected": "hidden"}
        with self.lock:
            out = []
            for sha, it in self.items.items():
                m = it["meta"]
                if not owner or owner not in m.get("owners", []):
                    continue
                ext = os.path.splitext(it["path"])[1].lower()
                out.append({"id": sha, "kind": "video" if ext in VIDEO_EXT else "photo", "ext": ext,
                            "state": states.get(m["status"], "waiting"), "thumb": sha in self.thumbs,
                            "event": m.get("event", ""), "received_at": m.get("received_at", "")})
        out.sort(key=lambda p: (p["received_at"], p["id"]), reverse=True)
        return out

    def mine_thumb(self, owner, sha):
        """The preview path if this phone sent this item and it has one, else None."""
        with self.lock:
            it = self.items.get(sha)
            if owner and it and owner in it["meta"].get("owners", []) and sha in self.thumbs:
                return self.thumb_path(sha)
        return None

    # -- guest gallery
    def gallery_visible(self, it):
        mode = self.settings["guest_gallery"]
        m = it["meta"]
        return mode != "off" and m["status"] == "approved" and (mode == "all" or bool(m.get("favourite")))

    def gallery(self):
        """What guests may see: approved (or favourite) items, oldest first, without
        the private bits (notes to the couple, phone model, file paths)."""
        with self.lock:
            rows = [(sha, it) for sha, it in self.items.items() if self.gallery_visible(it)]
            out = []
            for sha, it in rows:
                p = self.public(sha, it)
                out.append({k: p[k] for k in ("id", "kind", "ext", "guest", "event", "taken_at", "size", "thumb", "likes")})
        out.sort(key=lambda p: (p["taken_at"], p["id"]))
        return out

    def like(self, sha, owner, on, ip=""):
        """A guest's heart on a photo they can see in the gallery. Returns
        (liked, count), "busy" when over the rate limit, or None if not allowed."""
        now = time.time()
        with self.lock:
            it = self.items.get(sha)
            if not owner or not it or not self.gallery_visible(it):
                return None
            for key, cap in ((owner, LIKES_PER_MINUTE), ("ip:" + ip, LIKES_PER_MINUTE_IP)):
                recent = [t for t in self.like_times.get(key, []) if now - t < 60]
                if len(recent) >= cap:
                    return "busy"
                self.like_times[key] = recent
            hearts = self.likes.setdefault(sha, set())
            if on != (owner in hearts):
                for key in (owner, "ip:" + ip):
                    self.like_times[key].append(now)
                (hearts.add if on else hearts.discard)(owner)
                if not hearts:
                    del self.likes[sha]
                self.ensure_dirs()
                write_json(self.likes_path, {k: sorted(v) for k, v in self.likes.items()})
                self.changed()
            return on, len(self.likes.get(sha, ()))

    def liked_by(self, owner):
        """Ids this phone gave a heart to, among what the gallery shows now."""
        if not owner:
            return []
        with self.lock:
            return [sha for sha, hearts in self.likes.items()
                    if owner in hearts and sha in self.items and self.gallery_visible(self.items[sha])]

    def gallery_item(self, sha):
        """(path, meta) if guests may load this item right now, else None."""
        with self.lock:
            it = self.items.get(sha)
            if it and self.gallery_visible(it):
                return it["path"], dict(it["meta"])
        return None

    # -- a person's phone link (/p/<token>): one person's approved photos and videos
    def shared(self, token, find_on, threshold):
        """The person a phone link is for ({id, name, shas, ...}), or None: an unknown or
        revoked token, a name since removed, a Find me guest while Find me is off.

        A phone asks this for every tile, so the answer is kept until the items, the faces
        or names, or the Find me settings change: a phone's request never compares faces."""
        pid = self.faceidx.shared_person(token)
        if not pid:
            return None
        key = (self.version, self.faceidx.version, find_on, threshold)
        cache = self.share_cache
        hit = cache.get(pid)
        if hit and hit[0] == key:
            return hit[1]
        person = next((p for p in self.people(find_on, threshold) if p["id"] == pid), None)
        if len(cache) > 64:
            cache.clear()
        cache[pid] = (key, person)
        return person

    def link_shows(self, it):
        """May a person's phone link show this item? Approved, and not left out of Find me:
        a Find me guest's photos come from the same face matches, and "Leave out of Find me"
        is how the couple keeps a photo off guests' phones."""
        return it["meta"]["status"] == "approved" and not it["meta"].get("nofind")

    def shared_items(self, shas):
        """What the link shows: the items it may show (link_shows), as the gallery shows them
        (no notes to the couple, phone details or paths), in the order they were taken."""
        with self.lock:
            out = []
            for sha in shas:
                it = self.items.get(sha)
                if it and self.link_shows(it):
                    p = self.public(sha, it)
                    out.append({k: p[k] for k in ("id", "kind", "ext", "guest", "event", "taken_at", "size", "thumb")})
        out.sort(key=lambda p: (p["taken_at"], p["id"]))
        return out

    def shared_item(self, shas, sha):
        """(path, meta) of one item a link may load right now, else None."""
        with self.lock:
            it = self.items.get(sha) if sha in shas else None
            if it and self.link_shows(it):
                return it["path"], dict(it["meta"])
        return None

    def albums(self):
        """Exported album folder names, newest first."""
        root = os.path.join(self.root, "albums")
        try:
            names = [n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n))]
        except OSError:
            return []
        names.sort(key=lambda n: os.path.getmtime(os.path.join(root, n)), reverse=True)
        return names

    # -- album pages (/album): the layout, and spreads saved as 300-dpi JPEGs
    def album_plan(self):
        try:
            with open(os.path.join(self.root, "album.json"), "r", encoding="utf-8") as fh:
                plan = json.load(fh)
            return plan if isinstance(plan, dict) else None
        except (OSError, ValueError):
            return None

    def save_album_plan(self, plan):
        self.ensure_dirs()
        write_json(os.path.join(self.root, "album.json"), plan, compact=True)

    def spreads_start(self, name):
        """Make albums/<name>/spreads/ ready for a fresh set: earlier spread-NNN.jpg go.
        Returns the album's folder name."""
        sub = folder_name(name, "Album")
        folder = os.path.join(self.root, "albums", sub, "spreads")
        os.makedirs(folder, exist_ok=True)
        for n in os.listdir(folder):
            if SPREAD_FILE_RE.match(n):
                os.remove(os.path.join(folder, n))
        return sub

    def save_spread(self, sub, n, data):
        """Write spread number n of album `sub` (a name spreads_start gave). False if no such album."""
        folder = os.path.join(self.root, "albums", sub, "spreads")
        if sub != folder_name(sub, "Album") or not os.path.isdir(folder):
            return False
        path = os.path.join(folder, "spread-%03d.jpg" % n)
        tmp = path + ".part"
        with open(tmp, "wb") as fh:
            fh.write(data)
        replace_retry(tmp, path)
        return True

    def save_reel(self, name, shape, ext, rfile, length, album=""):
        """Write a recorded reel to albums/<name>/<name> <shape><ext> (or, with `album`,
        albums/<album>/<name> <shape><ext>: one folder of reels, one per guest), streaming
        it from `rfile`; an earlier reel with the same name and shape is replaced.
        Returns (album folder, file name), or None if the upload was cut short."""
        base = folder_name(name, "Highlights")
        sub = folder_name(album, "Highlights") if album else base
        folder = os.path.join(self.root, "albums", sub)
        os.makedirs(folder, exist_ok=True)
        file = "%s %s%s" % (base, shape, ext)
        path = os.path.join(folder, file)
        tmp = path + ".part"
        left = length
        try:
            with open(tmp, "wb") as fh:
                while left > 0:
                    block = rfile.read(min(MEDIA_BLOCK, left))
                    if not block:
                        break
                    fh.write(block)
                    left -= len(block)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        if left:
            os.remove(tmp)
            return None
        replace_retry(tmp, path)
        return sub, file

    def folder_to_open(self, req):
        """Resolve {"which": review|library|albums, "album": name} to a folder that
        exists inside the data folder, or None. Never trusts a path from the page."""
        which = req.get("which") or "review"
        if which == "review":
            return self.review
        if which == "library":
            return self.library
        if which == "albums":
            albums = os.path.join(self.root, "albums")
            os.makedirs(albums, exist_ok=True)
            album = req.get("album")
            if album is None:
                return albums
            if isinstance(album, str) and album in self.albums():
                return os.path.join(albums, album)
        return None

    def dest_folder(self, meta, status):
        if status == "review":
            return self.review
        if status == "rejected":
            return self.rejected
        return os.path.join(self.library, folder_name(meta.get("event")))

    def move(self, ids, to):
        """Move items to `to` ("review", "approved", "rejected").

        Returns (moved, missing, failed) lists of ids. Order on disk is chosen so
        a crash at any point leaves a complete media+sidecar pair somewhere:
        write the new sidecar, move the media, then delete the old sidecar.
        """
        moved, missing, failed = [], [], []
        for sha in ids:
            # Lock per item, not for the whole batch: approving 500 photos is ~500 small
            # file moves (seconds on Windows), and uploads and pages must not wait for all of them.
            with self.lock:
                it = self.items.get(sha)
                if not it:
                    missing.append(sha)
                    continue
                if it["meta"]["status"] == to:
                    moved.append(sha)
                    continue
                new = dict(it["meta"], status=to)
                new[to + "_at"] = now_iso()
                if self._relocate(it, self.dest_folder(new, to), new):
                    moved.append(sha)
                else:
                    failed.append(sha)
            time.sleep(0)  # Python's lock isn't fair: let a waiting request in before re-taking it
        return moved, missing, failed

    def _relocate(self, it, folder, new):
        """Move an item (media + sidecar) into `folder` with sidecar `new`. Caller holds
        the lock. Returns False, leaving the item where it was, if the OS refuses."""
        target = new_sidecar = None
        try:
            os.makedirs(folder, exist_ok=True)
            target = reserve_path(folder, os.path.basename(it["path"]))
            new["saved_as"] = os.path.basename(target)
            new_sidecar = target + ".json"
            write_json(new_sidecar, new)
            replace_retry(it["path"], target)
        except OSError:
            for leftover in (new_sidecar, target):
                if leftover:
                    try:
                        os.remove(leftover)
                    except OSError:
                        pass
            return False
        try:
            os.remove(it["path"] + ".json")
        except OSError:
            pass
        it["meta"], it["path"], it["sig"] = new, target, file_sig(new_sidecar)
        self.changed()
        return True

    def update(self, ids, favourite=None, event=None, audio=None, nofind=None):
        """Mark favourites, change the event and/or choose a video's sound on the wall
        ("own" or "music"). An approved item whose event changes is refiled into
        library/<new event>/. Returns (changed, missing, failed)."""
        changed, missing, failed = [], [], []
        for sha in ids:
            with self.lock:  # per item, like move()
                it = self.items.get(sha)
                if not it:
                    missing.append(sha)
                    continue
                new = dict(it["meta"])
                if favourite is not None:
                    new["favourite"] = bool(favourite)
                if event is not None:
                    new["event"] = event
                if audio == "music":
                    new["audio"] = "music"
                elif audio == "own":
                    new.pop("audio", None)
                if nofind is True:
                    new["nofind"] = True
                elif nofind is False:
                    new.pop("nofind", None)
                folder = self.dest_folder(new, new["status"])
                if event is not None and os.path.normcase(os.path.dirname(it["path"])) != os.path.normcase(folder):
                    ok = self._relocate(it, folder, new)
                else:
                    try:
                        write_json(it["path"] + ".json", new)
                        it["meta"], it["sig"] = new, file_sig(it["path"] + ".json")
                        self.changed()
                        ok = True
                    except OSError:
                        ok = False
                (changed if ok else failed).append(sha)
            time.sleep(0)  # see move()
        return changed, missing, failed

    def export(self, ids, name, couple="", per_guest=False):
        """Copy items into albums/<name>/ in the order they were taken, with an
        index.html gallery that opens on any computer. Returns a summary or None.

        per_guest=True makes one folder per guest who sent them (names compared
        ignoring case and spaces; "No name" for the rest), each with its own
        numbered copies and index.html, and a front page listing the guests: ready
        to send each guest their own photos after the wedding."""
        with self.lock:
            chosen = [(sha, dict(self.items[sha]["meta"])) for sha in dict.fromkeys(ids) if sha in self.items]
        if not chosen:
            return None
        chosen.sort(key=lambda c: (c[1].get("taken_at") or c[1].get("received_at", ""), c[0]))
        albums = os.path.join(self.root, "albums")
        os.makedirs(albums, exist_ok=True)
        base, n = folder_name(name, "Album"), 1
        while True:
            folder = os.path.join(albums, base if n == 1 else "%s-%d" % (base, n))
            try:
                os.mkdir(folder)
                break
            except FileExistsError:
                n += 1
        if not per_guest:
            entries, total = self._copy_into(folder, chosen)
            write_album_index(folder, os.path.basename(folder), couple, entries)
            with self.lock:
                self.changed()  # the Library lists albums
            return {"name": os.path.basename(folder), "folder": folder, "count": len(entries), "bytes": total}
        groups, spellings = {}, {}
        for sha, meta in chosen:
            label = " ".join((meta.get("guest") or "").split()) or "No name"
            groups.setdefault(label.casefold(), []).append((sha, meta))
            seen = spellings.setdefault(label.casefold(), {})
            seen[label] = seen.get(label, 0) + 1
        guests, total, used = [], 0, set()
        for key in sorted(groups, key=lambda k: (k == "no name", k)):
            items = groups[key]
            # The spelling they used most ("Riya" over "riya" when it's a tie).
            label = max(spellings[key].items(), key=lambda kv: (kv[1], kv[0] != kv[0].lower()))[0]
            sub, n = folder_name(label, "No name"), 1
            while (sub if n == 1 else "%s-%d" % (sub, n)).casefold() in used:
                n += 1
            sub = sub if n == 1 else "%s-%d" % (sub, n)
            used.add(sub.casefold())
            path = os.path.join(folder, sub)
            os.mkdir(path)
            entries, size = self._copy_into(path, items)
            write_album_index(path, "%s · %s" % (label, os.path.basename(folder)), couple, entries)
            guests.append((sub, label, entries))
            total += size
        write_guest_list(folder, os.path.basename(folder), couple, guests)
        with self.lock:
            self.changed()
        return {"name": os.path.basename(folder), "folder": folder, "bytes": total,
                "count": sum(len(g[2]) for g in guests), "guests": len(guests)}

    def _copy_into(self, folder, chosen):
        """Copy (sha, meta) pairs into `folder` as NNN_<taken>_<guest>.<ext>, in the
        order given. Returns (entries, bytes)."""
        width = max(3, len(str(len(chosen))))
        entries, total = [], 0
        for i, (sha, meta) in enumerate(chosen, 1):
            when = (meta.get("taken_at") or "").replace("-", "").replace(":", "").replace("T", "-")
            guest = safe_name(meta.get("guest") or "guest", 24).replace(" ", "-")
            for attempt in range(2):  # the file may be moved by a review action mid-export
                src = self.path_of(sha)
                if not src:
                    break
                fname = "%0*d_%s_%s%s" % (width, i, when or "undated", guest, os.path.splitext(src)[1].lower())
                try:
                    shutil.copy2(src, os.path.join(folder, fname))
                except FileNotFoundError:
                    continue
                total += os.path.getsize(os.path.join(folder, fname))
                entries.append((fname, meta))
                break
        return entries, total

    def upload_lock(self, uid):
        with self.lock:
            return self.locks.setdefault(uid, threading.Lock())

    def part_path(self, uid):
        return os.path.join(self.incoming, uid + ".part")

    def received(self, uid):
        p = self.part_path(uid)
        return os.path.getsize(p) if os.path.exists(p) else 0

    def append(self, uid, offset, total, data, info):
        """Append one chunk. Returns (http_status, json_body)."""
        with self.upload_lock(uid):
            have = self.received(uid)
            if offset != have:
                return 409, {"status": "resume", "received": have}
            if have + len(data) > total:
                return 400, {"error": "More bytes than the file size."}
            self.started.setdefault(uid, time.time())
            self.ensure_dirs()
            with open(self.part_path(uid), "ab") as fh:
                fh.write(data)
            have += len(data)
            if have < total:
                return 200, {"status": "partial", "received": have}
            return self.finish(uid, total, info)

    def finish(self, uid, total, info):
        part = self.part_path(uid)
        digest = sha256_of(part)
        took = max(0.001, time.time() - self.started.pop(uid, time.time()))
        return 200, dict(self._add(part, digest, total, info, took), received=total)

    def known(self, digest):
        with self.lock:
            return digest in self.items or digest in self.pending

    def _add(self, src, digest, total, info, took):
        """Save `src` (a finished upload, or a copy made by a folder import) as a new
        item. `src` is consumed: moved into place, or deleted if it is a duplicate.
        info["dest"] == "approved" files it straight into library/<event>/."""
        # Check-and-claim under the global lock, so the same photo sent twice at
        # once (two upload ids) is still saved only once. Covers every folder.
        with self.lock:
            duplicate = digest in self.items or digest in self.pending
            if not duplicate:
                self.pending.add(digest)
        if duplicate:
            try:
                os.remove(src)
            except OSError:
                pass
            if info.get("owner"):
                self.add_owner(digest, info["owner"])
            return {"status": "duplicate", "id": digest}
        try:
            took = max(0.001, took)
            status = "approved" if info.get("dest") == "approved" else "review"
            received = now_iso()
            meta = {
                "original_name": info["name"],
                "guest": info["guest"],
                "event": info["event"],
                "note": info["note"],
                "size": total,
                "sha256": digest,
                "received_at": received,
                "seconds": round(took, 2),
                "mb_per_s": round(total / 1048576 / took, 2),
                "device": info.get("device") or (("Watch folder on the laptop" if info.get("watch") else "Imported on the laptop")
                                                 if info.get("import") else device_from_ua(info["ua"])),
                "user_agent": info["ua"],
                "source": info.get("source") or (("watch" if info.get("watch") else "import") if info.get("import") else "guest"),
                "status": status,
            }
            if status == "approved":
                meta["approved_at"] = received
            if info.get("owner"):
                meta["owners"] = [info["owner"]]
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            guest = safe_name(info["guest"] or "guest", 24).replace(" ", "-")
            base = "%s_%s_%s" % (stamp, guest, safe_name(info["name"]))
            self.ensure_dirs()
            folder = self.dest_folder(meta, status)
            os.makedirs(folder, exist_ok=True)
            target = reserve_path(folder, base)
            replace_retry(src, target)
            meta["saved_as"] = os.path.basename(target)
            meta["taken_at"], meta["taken_source"] = best_taken_at(target, info["name"], info.get("modified"))
            write_json(target + ".json", meta)
            sig = file_sig(target + ".json")
            with self.lock:
                self.items[digest] = {"meta": meta, "path": target, "sig": sig}
                self.changed()
        finally:
            with self.lock:
                self.pending.discard(digest)
        return {"status": "done", "id": digest}

    def add_file(self, path, info, stop=None):
        """Copy one file from elsewhere on the laptop into the app (background import).
        The original is never changed. A file already in the app (same SHA-256) is
        not copied. Returns {"status": "done"|"duplicate", "id"}, or None if `stop()`
        turned true mid-copy."""
        st = os.stat(path)
        key = (os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns)
        digest = self.seen_files.get(key) or sha256_of(path)
        if self.known(digest):
            self.seen_files[key] = digest
            return {"status": "duplicate", "id": digest}
        self.ensure_dirs()
        part = os.path.join(self.incoming, "import-%s-%d.part" % (digest[:16], threading.get_ident()))
        started, h = time.time(), hashlib.sha256()
        try:
            with open(path, "rb") as src, open(part, "wb") as dst:
                while True:
                    if stop and stop():
                        raise _Stopped()
                    block = src.read(4 * MEDIA_BLOCK)
                    if not block:
                        break
                    h.update(block)
                    dst.write(block)
        except BaseException:
            try:
                os.remove(part)
            except OSError:
                pass
            if sys.exc_info()[0] is _Stopped:
                return None
            raise
        digest = h.hexdigest()  # what was actually copied, in case the file changed meanwhile
        self.seen_files[key] = digest
        info = dict(info, modified=int(st.st_mtime * 1000))
        return self._add(part, digest, os.path.getsize(part), info, time.time() - started)


# ---------------------------------------------------------------- web server

class _StreamSink:
    """Write-only, unseekable wrapper so zipfile streams with data descriptors."""

    def __init__(self, out):
        self.out = out

    def write(self, data):
        self.out.write(data)
        return len(data)

    def flush(self):
        pass

def quality_from(sharp, dhash, colors):
    """(sharp, dhash, colors) from what thumbs.js sent, or None if it isn't a measurement."""
    try:
        v = float(sharp)
    except (TypeError, ValueError):
        return None
    if not (0 <= v < 1e9) or not all(isinstance(x, str) for x in (dhash, colors)) \
            or not DHASH_RE.match(dhash) or not COLORS_RE.match(colors):
        return None
    return v, dhash, colors


class Handler(BaseHTTPRequestHandler):
    server_version = "Chhobighor/" + VERSION
    app = None  # set in main()

    # HTTP/1.1: browsers only revalidate with ETags on 1.1 responses (Chromium ignores
    # them on 1.0), and keep-alive saves phones a connection setup per gallery preview.
    # Every response must therefore carry a Content-Length or close the connection.
    protocol_version = "HTTP/1.1"
    timeout = 30            # idle keep-alive connections give their thread back after 30 s
    _close_after = False

    def end_headers(self):
        # POSTs always close: error paths don't always read the whole body, and leftover
        # bytes would be parsed as the next request on a kept-alive connection.
        if self.command not in ("GET", "HEAD") or self._close_after:
            self.send_header("Connection", "close")  # also sets self.close_connection
        super().end_headers()

    def log_message(self, fmt, *args):  # keep the console readable
        if self.app.get("verbose"):
            sys.stderr.write("%s %s\n" % (self.client_address[0], fmt % args))

    # -- plumbing
    def is_laptop(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def send_json(self, status, body, etag=None):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if etag:  # cacheable but always revalidated: see fresh_etag()
            self.send_header("Cache-Control", "no-cache")
            self.send_header("ETag", etag)
        else:
            self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def fresh_etag(self, extra=None):
        """For the list APIs pages poll every few seconds. Returns (etag, unchanged).
        The tag is the data version plus the settings version (and `extra`, such as the
        face index's), so a poll made with `fetch(..., {cache: "no-cache"})` gets a
        body-less 304 until something changes. When unchanged, the 304 has already been sent."""
        tag = '"%d-%d%s"' % (self.app["store"].version, self.app.get("config_version", 0),
                             "" if extra is None else "-%d" % extra)
        if self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            return tag, True
        return tag, False

    def send_file(self, rel):
        path = os.path.join(WEB_DIR, rel)
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            return self.send_json(404, {"error": "Not found"})
        # Fixed types for our own files: Windows' registry can map .js to text/plain,
        # which browsers refuse to run under nosniff.
        ctype = {".svg": "image/svg+xml", ".js": "text/javascript", ".html": "text/html", ".css": "text/css"}.get(
            os.path.splitext(path)[1].lower()) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_font(self, name):
        try:
            with open(os.path.join(WEB_DIR, "vendor", "fonts", name), "rb") as fh:
                data = fh.read()
        except OSError:
            return self.send_json(404, {"error": "Not found"})
        self.send_response(200)
        self.send_header("Content-Type", "font/woff2")
        self.send_header("Cache-Control", "max-age=604800")  # a week: phones fetch each once
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def face_threshold(self):
        return int(self.app["config"].get("face_match", DEFAULT_CONFIG["face_match"])) / 100

    def send_face_file(self, name):
        """The vendored face model (laptop only). Cached for an hour: 13 MB, read again only by a new page."""
        if name not in FACE_FILES:
            return self.send_json(404, {"error": "Not found"})
        try:
            with open(os.path.join(WEB_DIR, "vendor", "face", name), "rb") as fh:
                data = fh.read()
        except OSError:
            return self.send_json(404, {"error": "Not found"})
        ext = os.path.splitext(name)[1]
        self.send_response(200)
        self.send_header("Content-Type", {".js": "text/javascript; charset=utf-8", ".json": "application/json"}.get(
            ext, "application/octet-stream"))
        self.send_header("Cache-Control", "max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_reel(self):
        """A highlight reel the laptop browser recorded (MP4 or WebM), saved into albums/."""
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        name, shape = self.header_text("X-Reel-Name").strip(), self.headers.get("X-Reel-Shape", "")
        album = self.header_text("X-Reel-Album").strip()  # optional: a folder for many reels ("Guest reels")
        if ctype not in REEL_TYPES or not 0 < length <= REEL_MAX or shape not in REEL_SHAPES or not 1 <= len(name) <= 60 \
                or len(album) > 60:
            self._close_after = True  # the body isn't read
            return self.send_json(400, {"error": "Send the reel as MP4 or WebM with X-Reel-Name and X-Reel-Shape "
                                                 "(16x9 or 9x16), and X-Reel-Album if it goes in a shared folder."})
        try:
            saved = self.app["store"].save_reel(name, shape, REEL_TYPES[ctype], self.rfile, length, album)
        except OSError as err:
            self._close_after = True
            return self.send_json(507 if err.errno == 28 else 500, {"error": "Couldn't save the reel: %s" % (err.strerror or err)})
        if not saved:
            return self.send_json(400, {"error": "The upload was cut short."})
        return self.send_json(200, {"album": saved[0], "file": saved[1]})

    def handle_spread(self):
        """One album spread the laptop browser drew at 300 dpi (X-Album from spreads/start, X-Spread n)."""
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        sub, n = self.header_text("X-Album"), self.headers.get("X-Spread", "")
        if ctype != "image/jpeg" or not 0 < length <= SPREAD_MAX or not n.isdigit() or not 1 <= int(n) <= SPREADS_MAX:
            return self.send_json(400, {"error": "Send each spread as a JPEG (up to 80 MB) with X-Album and X-Spread."})
        data = self.rfile.read(length)
        if len(data) != length or not data.startswith(b"\xff\xd8"):
            return self.send_json(400, {"error": "Not a JPEG."})
        try:
            ok = self.app["store"].save_spread(sub, int(n), data)
        except OSError as err:
            return self.send_json(507 if err.errno == 28 else 500, {"error": "Couldn't save the spread: %s" % (err.strerror or err)})
        if not ok:
            return self.send_json(404, {"error": "Start the album first."})
        return self.send_json(200, {"ok": True})

    def handle_selfie(self):
        """A guest's selfie for "Find me": kept only until the laptop has read it."""
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if not self.app["config"].get("face_search"):
            if 0 < length <= SELFIE_MAX:
                self.rfile.read(length)
            return self.send_json(404, {"error": "Find me is off."})
        owner = self.device_owner()
        if ctype != "image/jpeg" or length <= 0 or length > SELFIE_MAX or not owner:
            if 0 < length <= SELFIE_MAX:
                self.rfile.read(length)
            return self.send_json(400, {"error": "Send the selfie as a JPEG up to 3 MB, from the wedding page."})
        data = self.rfile.read(length)
        if len(data) != length or not data.startswith(b"\xff\xd8"):
            return self.send_json(400, {"error": "Not a JPEG."})
        angle = self.headers.get("X-Selfie-Angle", "front")
        if angle not in SELFIE_ANGLES:
            return self.send_json(400, {"error": "X-Selfie-Angle is front, left or right."})
        if not self.app["store"].faceidx.add_selfie(owner, angle, data):
            self.send_response(429)
            body = json.dumps({"error": "Busy: trying again shortly."}).encode()
            self.send_header("Content-Type", "application/json")
            self.send_header("Retry-After", "10")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return self.send_json(200, self.app["store"].faceidx.guest(owner))

    def send_media(self, path, download_name=None, cache=True):
        """Stream a photo or video with HTTP Range support (video seeking needs it).

        The file is reopened for each block, so while the socket is blocked on a
        slow or paused browser the file is closed and Windows can still move it.
        """
        try:
            size = os.path.getsize(path)
        except OSError:
            return self.send_json(404, {"error": "Not found"})
        start, end, status = 0, size - 1, 200
        m = RANGE_RE.match(self.headers.get("Range", "").strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            end = min(end, size - 1)
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % size)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", EXT_TYPE.get(os.path.splitext(path)[1].lower(), "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        # The URL is the file's SHA-256, so its bytes never change. Guest copies are not
        # cached, so switching the gallery off takes effect on phones straight away.
        self.send_header("Cache-Control", "private, max-age=31536000, immutable" if cache else "no-store")
        if download_name:
            self.send_header("Content-Disposition", content_disposition(download_name))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        pos, remaining = start, end - start + 1
        try:
            while remaining > 0:
                with open(path, "rb") as fh:
                    fh.seek(pos)
                    block = fh.read(min(MEDIA_BLOCK, remaining))
                if not block:
                    break
                self.wfile.write(block)
                pos += len(block)
                remaining -= len(block)
        except OSError:  # browser went away, or the file was moved mid-stream
            self.close_connection = True

    def read_json(self):
        """JSON request body, or None. Requiring application/json means a web page
        can't post here cross-site without a CORS preflight, which we never answer."""
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length < 0 or length > JSON_MAX:
            return None
        raw = self.rfile.read(length) if length else b""
        if ctype != "application/json":
            return None
        try:
            return json.loads(raw.decode("utf-8") or "null")
        except (UnicodeDecodeError, ValueError):
            return None

    def handle_people(self):
        """POST /api/people: the couple names faces in the Library.
        {action: name, group, name[, photo]} | {action: rename, id, name} | {action: remove, id}
        | {action: hide, group} | {action: unhide} | {action: notin, id, photo}
        | {action: share, id} (-> token of their phone link) | {action: unshare, id}."""
        body = self.read_json()
        body = body if isinstance(body, dict) else {}
        fx, action = self.app["store"].faceidx, body.get("action")
        group, pid, photo = body.get("group"), body.get("id"), body.get("photo")
        group = group if isinstance(group, str) and FACE_ID_RE.match(group) else None
        pid = pid if isinstance(pid, str) and PERSON_ID_RE.match(pid) else None
        photo = photo if isinstance(photo, str) and SHA_RE.match(photo) else None
        name = person_name(body.get("name"))
        if action in ("name", "rename") and not name:
            return self.send_json(400, {"error": "Give a name (up to %d characters)." % PEOPLE_NAME_MAX})
        if action == "name" and group:
            done = fx.name_group(group, name, photo)
            if done is False:
                return self.send_json(409, {"error": "That's %d people already." % PEOPLE_MAX})
        elif action == "rename" and pid:
            done = fx.rename(pid, name)
        elif action == "remove" and pid:
            done = fx.remove_person(pid)
        elif action == "hide" and group:
            done = fx.hide(group)
        elif action == "unhide":
            done = fx.unhide_all()
        elif action == "notin" and pid and photo:
            # a Find me guest isn't in it either: the same as their own "Not me"
            done = fx.not_in(pid, photo) if len(pid) == 12 else (pid if fx.not_me(pid[1:], photo) else None)
        elif action == "share" and pid:
            cfg = self.app["config"]
            if not any(p["id"] == pid for p in self.app["store"].people(bool(cfg.get("face_search")),
                                                                       self.face_threshold())):
                return self.send_json(404, {"error": "No such person."})
            return self.send_json(200, {"ok": True, "id": pid, "token": fx.share(pid)})
        elif action == "unshare" and pid:
            fx.unshare(pid)  # also for someone no longer listed: their link must stop
            done = pid
        else:
            return self.send_json(400, {"error": "Send action: name, rename, remove, hide, unhide, notin, share "
                                                 "or unshare, with the group, id, name or photo it needs."})
        if done is None:
            return self.send_json(404, {"error": "No such person or group of faces."})
        return self.send_json(200, {"ok": True, "id": done if isinstance(done, str) else None})

    def handle_cover(self):
        """The Library posts the gallery cover: a JPEG it drew from an approved photo
        (X-Item-Id says which), so phones never download the full-size original for it."""
        store = self.app["store"]
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        sha = self.headers.get("X-Item-Id", "")
        if ctype != "image/jpeg" or length <= 0 or length > COVER_MAX or not SHA_RE.match(sha):
            if 0 < length <= COVER_MAX:
                self.rfile.read(length)
            return self.send_json(400, {"error": "Send the cover as a JPEG up to 3 MB, with X-Item-Id."})
        data = self.rfile.read(length)
        if len(data) != length or not data.startswith(b"\xff\xd8"):
            return self.send_json(400, {"error": "Not a JPEG."})
        problem = store.set_cover(sha, data)
        if problem:
            return self.send_json(404 if problem == "Unknown item." else 409, {"error": problem})
        return self.send_json(200, {"settings": dict(store.settings)})

    def handle_thumb(self, sha, failed):
        """A laptop page posts a JPEG preview it drew on a canvas, or reports it couldn't."""
        store = self.app["store"]
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if failed:
            if 0 < length <= JSON_MAX:
                self.rfile.read(length)
            store.thumb_failed_for(sha)
            return self.send_json(200, {"ok": True})
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if ctype != "image/jpeg" or length <= 0 or length > THUMB_MAX:
            if 0 < length <= THUMB_MAX:
                self.rfile.read(length)
            return self.send_json(400, {"error": "Send a JPEG preview up to 1.5 MB."})
        data = self.rfile.read(length)
        if len(data) != length or not data.startswith(b"\xff\xd8"):
            return self.send_json(400, {"error": "Not a JPEG."})
        if not store.save_thumb(sha, data):
            return self.send_json(404, {"error": "Unknown item."})
        q = quality_from(self.headers.get("X-Sharp"), self.headers.get("X-DHash"), self.headers.get("X-Colors"))
        if q:
            store.set_quality(sha, *q)
        return self.send_json(200, {"ok": True})

    def handle_frame_upload(self):
        """The couple's own frame: a PNG with a transparent middle, laid over the wall."""
        ctype = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if ctype != "image/png" or length <= 0 or length > FRAME_MAX:
            if 0 < length <= FRAME_MAX:
                self.rfile.read(length)
            return self.send_json(400, {"error": "Send a PNG up to 10 MB."})
        data = self.rfile.read(length)
        if len(data) != length or not data.startswith(b"\x89PNG\r\n\x1a\n"):
            return self.send_json(400, {"error": "That isn't a PNG file."})
        path = self.app["store"].frame_path
        with open(path + ".tmp", "wb") as fh:
            fh.write(data)
        replace_retry(path + ".tmp", path)
        self.app["config_version"] = self.app.get("config_version", 0) + 1
        return self.send_json(200, {"ok": True})

    def send_gallery_zip(self, event):
        """Stream the gallery's photos (one event, or all) as a zip, built on the fly.

        Photos only: videos are too big to bundle for phones over hotspot Wi-Fi.
        Stored, not deflated (JPEGs don't shrink). No Content-Length, so the
        response says "Connection: close" and ends when the connection closes.
        """
        store, cfg = self.app["store"], self.app["config"]
        if store.settings["guest_gallery"] == "off":
            return self.send_json(404, {"error": "The gallery is closed."})
        items = [i for i in store.gallery() if i["kind"] == "photo" and (event is None or (i["event"] or "") == event)]
        if not items:
            return self.send_json(404, {"error": "No photos here."})
        limit = int(cfg["gallery_zip_max_mb"]) * 1048576
        if sum(i["size"] for i in items) > limit:
            return self.send_json(413, {"error": "Too big to download at once. Save photos one by one."})
        title = "%s - %s.zip" % (cfg["couple"] or "Wedding", event or "All photos") if event != "" else \
                "%s - Unsorted.zip" % (cfg["couple"] or "Wedding")
        return self.send_zip(items, title, store.gallery_item)

    def send_zip(self, items, title, item_of):
        """Stream these items ({id, size}) as a zip named `title`; item_of(sha) re-checks
        each one may still be loaded ((path, meta) or None) as it is added."""
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", content_disposition(title))
        self.send_header("Cache-Control", "no-store")
        self._close_after = True  # no Content-Length: the zip ends when the connection closes
        self.end_headers()
        used = set()
        try:
            with zipfile.ZipFile(_StreamSink(self.wfile), "w", zipfile.ZIP_STORED, allowZip64=True) as zf:
                for i in items:
                    found = item_of(i["id"])
                    if not found:
                        continue
                    path, meta = found
                    stem = download_name(meta, "", "") or i["id"][:12]
                    ext, arc, n = os.path.splitext(path)[1].lower(), None, 1
                    while arc is None or arc in used:
                        arc = stem + ("" if n == 1 else "-%d" % n) + ext
                        n += 1
                    used.add(arc)
                    try:
                        zf.write(path, arc)
                    except FileNotFoundError:  # moved by a review action mid-zip
                        continue
        except OSError:  # the phone gave up
            pass

    def header_text(self, name, default=""):
        raw = self.headers.get(name)
        return unquote(raw)[:300] if raw else default

    # -- auto-open (captive portal)
    def foreign_host(self):
        """The phone asked for some other site's name (only the hotspot's hosts-file
        entries can lead a name here, so it is a "do I have internet?" check)."""
        host = (self.headers.get("Host") or "").strip().lower()
        if host.startswith("["):
            return ""
        host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        if not host or host == "localhost":
            return ""
        try:
            ipaddress.ip_address(host)
            return ""
        except ValueError:
            return host

    def welcomed(self):
        ts = self.app["welcomed"].get(self.client_address[0])
        return bool(ts) and time.time() - ts < WELCOME_HOURS * 3600

    def mark_welcomed(self):
        with self.app["lock"]:
            seen = self.app["welcomed"]
            if len(seen) > 5000:
                seen.clear()
            seen[self.client_address[0]] = time.time()

    def captive_reply(self, host, head=False):
        """Before a phone has seen our page: redirect its check to the welcome page,
        which makes it pop up "Sign in to Wi-Fi". Afterwards: answer like the real
        server, so the phone treats the Wi-Fi as working and stays on it."""
        path = urlparse(self.path).path
        if self.welcomed():
            status, body, ctype = captive_success(host, path)
            location = None
        else:
            location = "http://%s:%d/welcome" % (self.connection.getsockname()[0], self.app["port"])
            status, ctype = 302, "text/html"
            body = ('<html><body><a href="%s">Open the wedding page</a></body></html>' % location).encode()
        self.send_response(status)
        if location:
            self.send_header("Location", location)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body and not head:
            self.wfile.write(body)

    def do_HEAD(self):
        host = self.foreign_host()
        if host and not self.is_laptop():
            return self.captive_reply(host, head=True)
        self.send_response(405)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def autoopen_status(self, ips):
        on_windows = os.name == "nt"
        hosts_ip = hosts_block_ip(read_hosts()) if on_windows else None
        now = time.time()
        return {
            "windows": on_windows, "hosts_ip": hosts_ip,
            "matches": bool(hosts_ip and ips and hosts_ip == ips[0]),
            "port80": self.app.get("port80") == "ok", "port80_error": self.app.get("port80") if self.app.get("port80") != "ok" else "",
            "welcomed": sum(1 for t in self.app["welcomed"].values() if now - t < WELCOME_HOURS * 3600),
        }

    # -- routes
    def do_GET(self):
        url = urlparse(self.path)
        path = url.path.rstrip("/") or "/"
        laptop = self.is_laptop()
        cfg = self.app["config"]
        store = self.app["store"]

        foreign = self.foreign_host()
        if foreign and not laptop:
            return self.captive_reply(foreign)

        if path == "/api/info":
            return self.send_json(200, {"couple": cfg["couple"], "events": cfg["events"],
                                        "wifi_name": cfg["wifi_name"],
                                        "max_file_mb": cfg["max_file_mb"],
                                        "language": cfg.get("guest_language", "en"),
                                        "gallery": store.settings["guest_gallery"] != "off",
                                        "find_me": bool(cfg.get("face_search"))})
        # -- guest gallery (phones and laptop alike; only what the gallery setting allows)
        if path == "/api/gallery":
            tag, unchanged = self.fresh_etag()
            if unchanged:
                return
            mode = store.settings["guest_gallery"]
            look = {"couple": cfg["couple"], "date": cfg.get("event_date", ""),
                    "theme": cfg.get("gallery_theme", "ivory")}
            if mode == "off":
                return self.send_json(200, dict(look, enabled=False), etag=tag)
            cover = store.cover()
            return self.send_json(200, dict(look, enabled=True, mode=mode, events=cfg["events"],
                                            items=store.gallery(), zip_max_mb=cfg["gallery_zip_max_mb"],
                                            liked=store.liked_by(self.device_owner()),
                                            cover=("/g/cover.jpg?v=" + cover[:12]) if cover else ""), etag=tag)
        # -- "My photos": only ever the asking phone's own items
        if path == "/api/mine":
            owner = self.device_owner()
            # Phones poll this: answer "not modified" unless something they could see changed.
            tag = '"m%x-%x-%x-%d-%s"' % (store.version, store.faceidx.version, self.app.get("config_version", 0),
                                         bool(cfg.get("face_search")), (owner or "-")[:12])
            if self.headers.get("If-None-Match") == tag:
                self.send_response(304)
                self.send_header("ETag", tag)
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            items = store.mine(owner)
            counts = {k: sum(1 for i in items if i["state"] == k) for k in ("waiting", "wall", "hidden")}
            find = {"on": bool(cfg.get("face_search"))}
            if find["on"] and owner:
                find.update(store.faceidx.guest(owner), found=store.found(owner, self.face_threshold()))
            return self.send_json(200, {"items": items, "counts": counts, "couple": cfg["couple"],
                                        "known": bool(owner), "find": find}, etag=tag)
        m = MINE_RE.match(path)
        if m:
            owner, sha = self.device_owner(), m.group(1)
            found = store.mine_thumb(owner, sha)
            if not found and cfg.get("face_search") and sha in store.thumbs \
                    and store.found_item(owner, sha, self.face_threshold()):
                found = store.thumb_path(sha)
            if not found:
                return self.send_json(404, {"error": "Not found"})
            return self.send_media(found, cache=False)
        m = FIND_RE.match(path)
        if m:  # a photo "Find me" found this guest in: only theirs, only while it's on
            found = store.found_item(self.device_owner(), m.group(1), self.face_threshold()) \
                if cfg.get("face_search") else None
            if not found:
                return self.send_json(404, {"error": "Not found"})
            media, meta = found
            want_file = parse_qs(url.query).get("dl") == ["1"]
            name = download_name(meta, os.path.splitext(media)[1].lower(), cfg["couple"]) if want_file else None
            return self.send_media(media, download_name=name, cache=False)
        if path == "/g/cover.jpg":
            if not store.cover():
                return self.send_json(404, {"error": "No cover"})
            return self.send_media(store.cover_path, cache=False)
        if path == "/g/zip":
            return self.send_gallery_zip((parse_qs(url.query, keep_blank_values=True).get("event") or [None])[0])
        m = GALLERY_RE.match(path)
        if m:
            sha = m.group(1)
            found = store.gallery_item(sha)
            if not found:
                return self.send_json(404, {"error": "Not found"})
            media, meta = found
            if m.group(2):
                if sha not in store.thumbs:
                    return self.send_json(404, {"error": "No preview yet"})
                return self.send_media(store.thumb_path(sha), cache=False)
            want_file = parse_qs(url.query).get("dl") == ["1"]
            name = download_name(meta, os.path.splitext(media)[1].lower(), cfg["couple"]) if want_file else None
            return self.send_media(media, download_name=name, cache=False)
        # -- a person's phone link: only that person's approved items, only while it is shared
        m = SHARE_PAGE_RE.match(path)
        if m:
            return self.send_file("gallery.html")  # the gallery page, in its "one person" mode
        m = SHARE_API_RE.match(path) or SHARE_ITEM_RE.match(path)
        if m:
            person = store.shared(m.group(1), bool(cfg.get("face_search")), self.face_threshold()) \
                if cfg.get("face_people") else None
            if not person:
                return self.send_json(404, {"error": "This link doesn't work any more."})
            if path.startswith("/api/"):
                tag, unchanged = self.fresh_etag(store.faceidx.version)
                if unchanged:
                    return
                return self.send_json(200, {"enabled": True, "person": person["name"], "couple": cfg["couple"],
                                            "date": cfg.get("event_date", ""), "theme": cfg.get("gallery_theme", "ivory"),
                                            "items": store.shared_items(person["shas"]),
                                            "zip_max_mb": cfg["gallery_zip_max_mb"]}, etag=tag)
            if m.group(2) == "zip":  # photos only, as in the gallery: videos are saved one by one
                event = (parse_qs(url.query, keep_blank_values=True).get("event") or [None])[0]
                items = [i for i in store.shared_items(person["shas"])
                         if i["kind"] == "photo" and (event is None or (i["event"] or "") == event)]
                if not items or m.group(3):
                    return self.send_json(404, {"error": "No photos here."})
                if sum(i["size"] for i in items) > int(cfg["gallery_zip_max_mb"]) * 1048576:
                    return self.send_json(413, {"error": "Too big to download at once. Save photos one by one."})
                return self.send_zip(items, "%s - %s.zip" % (cfg["couple"] or "Wedding", person["name"]),
                                     lambda sha: store.shared_item(person["shas"], sha))
            sha = m.group(2)
            found = store.shared_item(person["shas"], sha)
            if not found:
                return self.send_json(404, {"error": "Not found"})
            media, meta = found
            if m.group(3):
                if sha not in store.thumbs:
                    return self.send_json(404, {"error": "No preview yet"})
                return self.send_media(store.thumb_path(sha), cache=False)
            want_file = parse_qs(url.query).get("dl") == ["1"]
            name = download_name(meta, os.path.splitext(media)[1].lower(), cfg["couple"]) if want_file else None
            return self.send_media(media, download_name=name, cache=False)
        if path == "/api/upload/status":
            uid = (parse_qs(url.query).get("id") or [""])[0]
            if not ID_RE.match(uid):
                return self.send_json(400, {"error": "Bad upload id."})
            return self.send_json(200, {"received": store.received(uid)})
        if path in VENDOR_FILES:
            return self.send_file(VENDOR_FILES[path])
        if path.startswith("/vendor/fonts/") and path[len("/vendor/fonts/"):] in FONT_FILES:
            return self.send_font(path[len("/vendor/fonts/"):])

        if laptop:
            if path == "/" and self.app.get("first_run"):
                self.send_response(302)
                self.send_header("Location", "/setup")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path == "/api/config":
                return self.send_json(200, {
                    "config": {k: cfg[k] for k in EDITABLE}, "frames": FRAMES,
                    "port": self.app["port"], "folder": store.root,
                    "config_path": self.app.get("config_path"), "first_run": bool(self.app.get("first_run")),
                    "custom_frame": os.path.exists(store.frame_path), "ranges": INT_RANGES,
                    "folder_warning": self.app.get("folder_warning"), "items": len(store.items),
                    "default_folder": resolve_folder(DEFAULT_CONFIG["folder"]),
                    "drives": self.app["drives"](),  # for "use a USB drive" suggestions
                })
            if path == "/frame.png":
                if not os.path.exists(store.frame_path):
                    return self.send_json(404, {"error": "No custom frame"})
                return self.send_media(store.frame_path, cache=False)
            if path == "/api/net":
                # The Network check ("?full=1", and its Check again button) always looks fresh.
                ips = local_ipv4s(0 if parse_qs(url.query).get("full") == ["1"] else 5.0)
                port = self.app["port"]
                return self.send_json(200, {
                    "ips": ips, "mode": network_mode(ips), "port": port,
                    "guest_url": ("http://%s:%d/" % (ips[0], port)) if ips else None,
                    "wifi_name": cfg["wifi_name"], "wifi_password": cfg["wifi_password"],
                    "couple": cfg["couple"], "folder": store.root, "os": sys.platform,
                    "version": VERSION,
                    # The internet check starts PowerShell, so only the Network check page asks for it.
                    "internet": internet_status() if parse_qs(url.query).get("full") == ["1"] else None,
                    "auto_open": self.autoopen_status(ips),
                })
            if path == "/api/library/sections":
                q = parse_qs(url.query, keep_blank_values=True)
                view = (q.get("view") or ["moments"])[0]
                if view not in ("moments", "guests", "loved", "people"):
                    return self.send_json(400, {"error": "view must be moments, guests, loved or people."})
                people_on, find_on = bool(cfg.get("face_people")), bool(cfg.get("face_search"))
                tag, unchanged = self.fresh_etag(store.faceidx.version if view == "people" else None)
                if unchanged:
                    return
                people = store.people(find_on, self.face_threshold()) if view == "people" and people_on else []
                find = " ".join((q.get("q") or [""])[0].split()).casefold()[:PEOPLE_NAME_MAX]
                if find:  # search by name: anyone whose name has these letters in it
                    people = [p for p in people if find in p["name"].casefold()]
                body = store.library_sections(view, q.get("fav") == ["1"], (q.get("event") or [None])[0],
                                              int(cfg["moment_gap_minutes"]), people,
                                              "name" if q.get("sort") == ["name"] else "count")
                body.update(counts=store.counts(), events=cfg["events"], albums=store.albums(),
                            settings=dict(store.settings), cover_ok=bool(store.cover(open_only=False)),
                            album_target=int(cfg.get("album_target", 0)), find_me=find_on, people_on=people_on)
                return self.send_json(200, body, etag=tag)
            if path == "/api/music":
                cache = music_tracks(self.app, 0 if parse_qs(url.query).get("fresh") == ["1"] else 20.0)
                return self.send_json(200, {"folder": cfg.get("music_folder") or "",
                                            "tracks": [{"id": t[0], "title": t[1], "url": "/music/" + t[0]}
                                                       for t in cache["tracks"]]})
            m = MUSIC_RE.match(path)
            if m:
                song = music_tracks(self.app)["by_id"].get(m.group(1))
                if not song:
                    return self.send_json(404, {"error": "Not found"})
                return self.send_media(song, cache=False)
            if path == "/api/album":
                return self.send_json(200, {"plan": store.album_plan(), "couple": cfg["couple"],
                                            "album_target": int(cfg.get("album_target", 0))})
            if path == "/api/people":
                if not cfg.get("face_people"):
                    return self.send_json(200, {"on": False})
                tag, unchanged = self.fresh_etag(store.faceidx.version)
                if unchanged:
                    return
                body = store.people_page(bool(cfg.get("face_search")), self.face_threshold())
                body["on"] = True
                return self.send_json(200, body, etag=tag)
            if path == "/api/people/photo":
                sha = (parse_qs(url.query).get("id") or [""])[0]
                if not SHA_RE.match(sha) or sha not in store.items:
                    return self.send_json(404, {"error": "Unknown photo."})
                if not cfg.get("face_people"):
                    return self.send_json(200, {"on": False, "faces": []})
                return self.send_json(200, {"on": True, "faces": store.photo_people(
                    sha, bool(cfg.get("face_search")), self.face_threshold())})
            if path == "/api/faces/missing":
                if not (cfg.get("face_search") or cfg.get("face_people")):
                    return self.send_json(200, {"off": True, "items": [], "left": 0})
                items, left = store.faces_wanted(videos=bool(cfg.get("face_people")))
                return self.send_json(200, {"off": False, "items": items, "left": left})
            if path == "/api/faces/status":
                photos = store.face_items(bool(cfg.get("face_people")))
                return self.send_json(200, dict(store.faceidx.stats(), on=bool(cfg.get("face_search")),
                                                people_on=bool(cfg.get("face_people")), photos=photos))
            m = SELFIE_RE.match(path)
            if m and m.group(2):
                found = store.faceidx.selfie_path(m.group(1))
                if not found or not os.path.exists(found):
                    return self.send_json(404, {"error": "Not found"})
                return self.send_media(found, cache=False)
            m = FACE_VENDOR_RE.match(path)
            if m:
                return self.send_face_file(m.group(1))
            if path == "/api/ftp":
                body = self.app["ftp"].snapshot()
                body["addresses"] = local_ipv4s()
                body["passive_ports"] = [FTP_PASV_PORTS[0], FTP_PASV_PORTS[-1]]
                return self.send_json(200, body)
            if path == "/api/import/status":
                body = self.app["importer"].snapshot()
                if parse_qs(url.query).get("places") == ["1"]:
                    body["places"] = import_places(self.app["drives"]())
                return self.send_json(200, body)
            if path in ("/api/review", "/api/items", "/api/library", "/api/wall"):
                if path == "/api/items" and (parse_qs(url.query).get("status") or ["review"])[0] not in STATUSES:
                    return self.send_json(400, {"error": "Unknown status."})
                tag, unchanged = self.fresh_etag()
                if unchanged:
                    return
            if path == "/api/review":
                items = store.arrivals()
                devices = sorted({m.get("device", "") for m in items if m.get("device")})
                return self.send_json(200, {"items": items[:200], "count": len(items),
                                            "devices": devices, "counts": store.counts()}, etag=tag)
            if path == "/api/items":
                status = (parse_qs(url.query).get("status") or ["review"])[0]
                items = store.list(status)
                key = (id(store), store.version, status)  # several pages poll this: group once per change
                cached = self.app.get("similar_cache")
                if not cached or cached[0] != key:
                    cached = self.app["similar_cache"] = (key, similar_groups(items))
                return self.send_json(200, {"items": items, "counts": store.counts(),
                                            "events": cfg["events"], "similar": cached[1]}, etag=tag)
            if path == "/api/library":
                items = store.list("approved")
                return self.send_json(200, {
                    "items": items, "counts": store.counts(), "events": cfg["events"],
                    "moments": group_moments(items, int(cfg["moment_gap_minutes"])),
                    "albums": store.albums(), "settings": dict(store.settings),
                }, etag=tag)
            if path == "/api/wall":
                items = [{k: p[k] for k in WALL_FIELDS} for p in reversed(store.list("approved"))]
                # (oldest approval first; the wall shows new ones next)
                frame = cfg["wall_frame"]
                if frame == "custom" and not os.path.exists(store.frame_path):
                    frame = "none"
                return self.send_json(200, {
                    "items": items, "couple": cfg["couple"],
                    "photo_seconds": cfg["wall_photo_seconds"],
                    "video_max_seconds": cfg["wall_video_max_seconds"],
                    "frame": frame, "frame_version": store.frame_version(),
                    "collage_every": cfg["wall_collage_every"],
                    "captions": cfg["wall_captions"] is not False,
                    "sound": cfg.get("wall_sound") is not False,
                    "music_volume": cfg.get("music_volume", 60), "video_volume": cfg.get("video_volume", 100),
                    "music_shuffle": cfg.get("music_shuffle") is not False,
                    "music_folder": bool(cfg.get("music_folder")),
                }, etag=tag)
            m = MEDIA_RE.match(path)
            if m:
                media = store.path_of(m.group(1))
                if not media:
                    return self.send_json(404, {"error": "Not found"})
                return self.send_media(media)
            m = THUMB_RE.match(path)
            if m:
                if m.group(1) not in store.thumbs:
                    return self.send_json(404, {"error": "No preview yet"})
                return self.send_media(store.thumb_path(m.group(1)))
            if path == "/api/status":
                # The laptop's top bar and Review overview, every few seconds: counts only, no lists.
                bk, imp, ips = self.app["backup"], self.app["importer"].snapshot(), local_ipv4s()
                last = (bk.last or {}).get("finished_at", "")
                return self.send_json(200, {
                    "counts": store.counts(), "gallery": store.settings["guest_gallery"],
                    "backup": {"pending": bk.pending(), "last": last, "running": bool(bk.snapshot().get("running"))},
                    "find_me": bool(cfg.get("face_search")), "selfies_waiting": store.faceidx.stats()["waiting"],
                    "watching": bool(imp.get("running") and imp.get("watch")), "camera": self.app["ftp"].snapshot()["running"],
                    "address": "%s:%d" % (ips[0], self.app["port"]) if ips else "", "version": VERSION})
            if path == "/api/backup":
                bk, chosen = self.app["backup"], cfg.get("backup_folder")
                if parse_qs(url.query).get("state") == ["1"]:  # the activity pill: no drive scan
                    return self.send_json(200, {"state": bk.snapshot()})
                return self.send_json(200, {"drives": self.app["drives"](), "state": bk.snapshot(),
                                            "folder": folder_info(chosen) if chosen else None,
                                            "last": bk.last, "pending": bk.pending(), "items": len(store.items)})
            if path == "/api/thumbs/missing":
                todo, left = store.thumbs_wanted()
                return self.send_json(200, {"items": todo, "left": left})
            if path in LAPTOP_FILES:
                return self.send_file(LAPTOP_FILES[path])
            if path == "/send":
                return self.send_file("guest.html")
        else:
            if path in GUEST_FILES:
                if path in ("/", "/send"):
                    self.mark_welcomed()  # this phone has found the page: stop redirecting its checks
                return self.send_file(GUEST_FILES[path])
        return self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        url = urlparse(self.path)
        path = url.path.rstrip("/")
        if path == "/api/upload":
            return self.handle_upload()
        if path == "/api/gallery/like":  # a guest's heart (phones and laptop; needs a phone id)
            body = self.read_json()
            body = body if isinstance(body, dict) else {}
            sha, on = body.get("id"), body.get("on", True)
            if not isinstance(sha, str) or not SHA_RE.match(sha) or not isinstance(on, bool):
                return self.send_json(400, {"error": "Send id and on (true or false)."})
            owner = self.device_owner()
            if not owner:
                return self.send_json(400, {"error": "Open the gallery from the wedding page first."})
            res = self.app["store"].like(sha, owner, on, self.client_address[0])
            if res == "busy":
                return self.send_json(429, {"error": "Slow down a little."})
            if res is None:
                return self.send_json(404, {"error": "Not in the gallery."})
            return self.send_json(200, {"id": sha, "liked": res[0], "likes": res[1]})
        # -- "Find me": a guest's selfie, forgetting it, and "not me"
        if path == "/api/selfie":
            return self.handle_selfie()
        if path in ("/api/selfie/forget", "/api/mine/notme"):
            body = self.read_json()
            body = body if isinstance(body, dict) else {}
            owner, store = self.device_owner(), self.app["store"]
            if not owner:
                return self.send_json(400, {"error": "Open this from the wedding page."})
            if path == "/api/selfie/forget":
                store.faceidx.forget(owner)
                return self.send_json(200, store.faceidx.guest(owner))
            sha = body.get("id")
            if not self.app["config"].get("face_search") or not isinstance(sha, str) or not SHA_RE.match(sha) \
                    or not store.found_item(owner, sha, self.face_threshold()):
                return self.send_json(404, {"error": "Not one of your photos."})
            store.faceidx.not_me(owner, sha)
            return self.send_json(200, {"ok": True})
        m = SELFIE_RE.match(path)
        if m and not m.group(2) and self.is_laptop():  # the laptop read a selfie
            body = self.read_json()
            body = body if isinstance(body, dict) else {}
            d = descriptor_from(body.get("d"))
            faces, ratio, second = body.get("faces", 1), body.get("ratio", 1), body.get("second", 0)
            if (d is None and not body.get("failed")) or not all(
                    isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1000
                    for x in (faces, ratio, second)):
                return self.send_json(400, {"error": "Send d (a face descriptor) with faces, ratio and second, or failed."})
            verdict = self.app["store"].faceidx.selfie_read(m.group(1), body.get("d") if d else None,
                                                            int(faces), float(ratio), float(second))
            if verdict is None:
                return self.send_json(404, {"error": "No such selfie."})
            return self.send_json(200, {"ok": True, "verdict": verdict})
        m = FACES_RE.match(path)
        if m and self.is_laptop():  # the faces the laptop found in a photo
            body = self.read_json()
            body = body if isinstance(body, dict) else {}
            store, sha = self.app["store"], m.group(1)
            if sha not in store.items:
                return self.send_json(404, {"error": "Unknown photo."})
            if body.get("failed") is True:
                store.faceidx.fail(sha)
                return self.send_json(200, {"ok": True})
            faces = body.get("faces")
            video = os.path.splitext(store.items[sha]["path"])[1].lower() in VIDEO_EXT
            clean = []
            if isinstance(faces, list) and len(faces) <= FACES_PER_PHOTO:
                for f in faces:
                    b = face_box(f.get("b"), video) if isinstance(f, dict) else None
                    if b is None or descriptor_from(f.get("d")) is None:
                        break
                    clean.append((b, f["d"]))
                else:
                    store.faceidx.record(sha, clean)
                    return self.send_json(200, {"ok": True, "faces": len(clean)})
            return self.send_json(400, {"error": "Send faces: [{b: [x, y, w, h] from 0 to 1 (and, in a video, "
                                                 "the second it was seen at), d}] (at most %d), or failed."
                                                  % FACES_PER_PHOTO})
        if path == "/api/album" and self.is_laptop():
            body = self.read_json()
            if not isinstance(body, dict) or not isinstance(body.get("spreads"), list)                     or len(json.dumps(body)) > ALBUM_PLAN_MAX:
                return self.send_json(400, {"error": "Send the album layout as a JSON object with spreads."})
            self.app["store"].save_album_plan(body)
            return self.send_json(200, {"ok": True})
        if path == "/api/album/spreads/start" and self.is_laptop():
            body = self.read_json()
            name = body.get("name") if isinstance(body, dict) else None
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 60:
                return self.send_json(400, {"error": "Give the album a name (up to 60 characters)."})
            try:
                return self.send_json(200, {"album": self.app["store"].spreads_start(name.strip())})
            except OSError as err:
                return self.send_json(500, {"error": "Couldn't make the album folder: %s" % (err.strerror or err)})
        if path == "/api/album/spread" and self.is_laptop():
            return self.handle_spread()
        if path == "/api/reel" and self.is_laptop():
            return self.handle_reel()
        if path == "/api/people" and self.is_laptop():
            return self.handle_people()
        if path == "/api/faces/forget-all" and self.is_laptop():
            self.read_json()
            self.app["store"].faceidx.forget_all()
            return self.send_json(200, {"ok": True})
        if path == "/api/welcome":  # a phone's sign-in window: "I've seen the page"
            self.read_json()
            self.mark_welcomed()
            return self.send_json(200, {"ok": True})
        if path == "/api/backup/start" and self.is_laptop():
            body = self.read_json()
            drive = body.get("drive") if isinstance(body, dict) else None
            chosen = self.app["config"].get("backup_folder")
            exact = bool(chosen) and drive == chosen  # the backup folder from Settings: back up straight into it
            if not exact and drive not in [d["path"] for d in self.app["drives"]()]:  # or a drive we listed
                return self.send_json(400, {"error": "Choose one of the listed drives."})
            if exact:
                problem = folder_problem(chosen, [("data folder", self.app["store"].root)])  # also re-creates it
                if problem:
                    return self.send_json(400, {"error": "Backup folder: " + problem})
            if not self.app["backup"].start(drive, self.app["config"]["couple"], exact=exact):
                return self.send_json(409, {"error": "A backup is already running."})
            return self.send_json(200, {"ok": True})
        if path == "/api/backup/stop" and self.is_laptop():
            self.read_json()
            self.app["backup"].stop()
            return self.send_json(200, {"ok": True})
        if path == "/api/autoopen" and self.is_laptop():
            body = self.read_json()
            on = body.get("on") if isinstance(body, dict) else None
            if not isinstance(on, bool):
                return self.send_json(400, {"error": "Send {\"on\": true} or {\"on\": false}."})
            if os.name != "nt":
                return self.send_json(400, {"error": "Auto-open is set up through the Windows hotspot only. "
                                                     "On a travel router, point these names at the laptop in its DNS settings."})
            ips = local_ipv4s(0)
            if on and network_mode(ips) != "laptop-hotspot":
                # Only phones on this laptop's own hotspot look names up through the laptop.
                return self.send_json(400, {"error": "Turn on this laptop’s Mobile hotspot first: auto-open works through it."})
            try:
                self.app["elevate"](on, ips[0] if on else None)
            except OSError as err:
                return self.send_json(500, {"error": str(err)})
            return self.send_json(200, {"ok": True, "ip": ips[0] if on else None})
        if path == "/api/items/move" and self.is_laptop():
            body = self.read_json()
            if not isinstance(body, dict):
                return self.send_json(400, {"error": "Send a JSON object."})
            ids, to = body.get("ids"), body.get("to")
            if to not in STATUSES or not valid_ids(ids):
                return self.send_json(400, {"error": "Need ids (list of SHA-256) and to (review/approved/rejected)."})
            moved, missing, failed = self.app["store"].move(ids, to)
            return self.send_json(200, {"moved": moved, "missing": missing, "failed": failed,
                                        "counts": self.app["store"].counts()})
        if path == "/api/config" and self.is_laptop():
            clean, errors = validate_config(self.read_json())
            # Folders are created now (with any missing parents) and checked writable, so a typo
            # shows up here, not at the end of the wedding when someone clicks Back up.
            if not errors and clean.get("backup_folder"):
                clean["backup_folder"] = resolve_folder(clean["backup_folder"])
                problem = folder_problem(clean["backup_folder"], [("data folder", self.app["store"].root)])
                if problem:
                    errors = ["Backup folder: " + problem]
            if not errors and clean.get("music_folder"):
                clean["music_folder"] = resolve_folder(clean["music_folder"])
                problem = music_folder_problem(clean["music_folder"])
                if problem:
                    errors = ["Music folder: " + problem]
            if not errors and clean.get("ftp_port") in (self.app["port"], self.app["config"].get("port"), 80):
                errors = ["Camera port: choose another number; %d is in use by the app." % clean["ftp_port"]]
            if errors:
                return self.send_json(400, {"error": " ".join(errors), "errors": errors})
            if clean.get("ftp_enabled", self.app["config"].get("ftp_enabled"))                     and not clean.get("ftp_password", self.app["config"].get("ftp_password")):
                clean["ftp_password"] = new_ftp_password()  # switched on without one: make one up
            try:
                saved = save_config(self.app, clean)
            except OSError as err:
                return self.send_json(500, {"error": "Couldn't save config.json: %s" % err})
            if any(k.startswith("ftp_") for k in clean):
                self.app["ftp"].apply()
            return self.send_json(200, {"config": saved, "first_run": False})
        if path == "/api/data-folder" and self.is_laptop():
            body = self.read_json()
            wanted = body.get("folder") if isinstance(body, dict) else None
            if not isinstance(wanted, str) or not wanted.strip():
                return self.send_json(400, {"error": "Enter a folder, for example D:\\Wedding photos."})
            try:
                return self.send_json(200, switch_data_folder(self.app, wanted))
            except ValueError as err:
                return self.send_json(400, {"error": str(err)})
            except OSError as err:
                return self.send_json(500, {"error": "Couldn't switch folders: %s" % (err.strerror or err)})
        if path == "/api/frame" and self.is_laptop():
            return self.handle_frame_upload()
        if path == "/api/frame/remove" and self.is_laptop():
            self.read_json()
            try:
                os.remove(self.app["store"].frame_path)
            except FileNotFoundError:
                pass
            self.app["config_version"] = self.app.get("config_version", 0) + 1
            return self.send_json(200, {"ok": True})
        if path == "/api/gallery/cover" and self.is_laptop():
            return self.handle_cover()
        if path == "/api/gallery/cover/remove" and self.is_laptop():
            self.read_json()
            self.app["store"].clear_cover()
            return self.send_json(200, {"settings": dict(self.app["store"].settings)})
        if path == "/api/settings" and self.is_laptop():
            body = self.read_json()
            mode = body.get("guest_gallery") if isinstance(body, dict) else None
            if mode not in GALLERY_MODES:
                return self.send_json(400, {"error": "guest_gallery must be off, favourites or all."})
            self.app["store"].set_gallery(mode)
            return self.send_json(200, {"settings": dict(self.app["store"].settings)})
        m = QUALITY_RE.match(path)
        if m and self.is_laptop():
            body = self.read_json()
            body = body if isinstance(body, dict) else {}
            store = self.app["store"]
            if body.get("failed"):
                store.measure_failed_for(m.group(1))
                return self.send_json(200, {"ok": True})
            q = quality_from(body.get("sharp"), body.get("dhash"), body.get("colors"))
            if not q or isinstance(body.get("sharp"), bool):
                return self.send_json(400, {"error": "Send sharp (a number), dhash (16 hex digits) and colors (96)."})
            if not store.set_quality(m.group(1), *q):
                return self.send_json(404, {"error": "Unknown photo."})
            return self.send_json(200, {"ok": True})
        m = THUMB_POST_RE.match(path)
        if m and self.is_laptop():
            return self.handle_thumb(m.group(1), bool(m.group(2)))
        if path == "/api/items/update" and self.is_laptop():
            body = self.read_json()
            ids = body.get("ids") if isinstance(body, dict) else None
            if not valid_ids(ids):
                return self.send_json(400, {"error": "Need ids (list of SHA-256)."})
            fav, event, audio = body.get("favourite"), body.get("event"), body.get("audio")
            nofind = body.get("nofind")
            if (fav is not None and not isinstance(fav, bool)) or \
               (event is not None and (not isinstance(event, str) or len(event) > 40)) or \
               (audio is not None and audio not in ("own", "music")) or \
               (nofind is not None and not isinstance(nofind, bool)) or \
               (fav is None and event is None and audio is None and nofind is None):
                return self.send_json(400, {"error": "Send favourite (true/false), event (text), audio (own/music) "
                                                     "and/or nofind (true/false)."})
            changed, missing, failed = self.app["store"].update(ids, fav, event.strip() if event is not None else None,
                                                                audio, nofind)
            return self.send_json(200, {"changed": changed, "missing": missing, "failed": failed})
        if path == "/api/items/details" and self.is_laptop():
            body = self.read_json()
            ids = body.get("ids") if isinstance(body, dict) else None
            if not valid_ids(ids) or len(ids) > DETAILS_MAX:
                return self.send_json(400, {"error": "Need ids (at most %d SHA-256s)." % DETAILS_MAX})
            return self.send_json(200, {"items": self.app["store"].details(ids)})
        if path == "/api/import/start" and self.is_laptop():
            body = self.read_json()
            if not isinstance(body, dict) or not isinstance(body.get("folder"), str) or not body["folder"].strip():
                return self.send_json(400, {"error": "Choose the folder to import."})
            guest, event = body.get("from", ""), body.get("event", "")
            dest, watch = body.get("dest", "review"), body.get("watch", False)
            if not isinstance(guest, str) or len(guest) > 60 or not isinstance(event, str) or len(event) > 40 \
               or dest not in ("review", "approved") or not isinstance(watch, bool):
                return self.send_json(400, {"error": "from and event are short text; dest is review or approved; "
                                                     "watch is true or false."})
            err = self.app["importer"].start(resolve_folder(body["folder"]), guest.strip(), event.strip(),
                                             body.get("use_folders") is not False, dest, watch=watch)
            if err:
                return self.send_json(409 if "already running" in err else 400, {"error": err})
            return self.send_json(200, self.app["importer"].snapshot())
        if path == "/api/pick-folder" and self.is_laptop():
            body = self.read_json()
            body = body if isinstance(body, dict) else {}
            title, start = body.get("title"), body.get("start")
            title = title[:80] if isinstance(title, str) and title else "Choose a folder"
            start = start[:240] if isinstance(start, str) else ""
            try:
                return self.send_json(200, {"folder": self.app["pick_folder"](title, start) or ""})
            except (OSError, subprocess.SubprocessError) as err:
                return self.send_json(501, {"error": str(err)})
        if path == "/api/import/stop" and self.is_laptop():
            self.read_json()
            self.app["importer"].stop()
            return self.send_json(200, {"ok": True})
        if path == "/api/export" and self.is_laptop():
            body = self.read_json()
            ids = body.get("ids") if isinstance(body, dict) else None
            name = body.get("name") if isinstance(body, dict) else None
            per_guest = body.get("per_guest", False) if isinstance(body, dict) else False
            if not valid_ids(ids) or not ids or not isinstance(name, str) or len(name) > 60 \
                    or not isinstance(per_guest, bool):
                return self.send_json(400, {"error": "Need ids and an album name (per_guest: true or false)."})
            try:
                res = self.app["store"].export(ids, name, self.app["config"]["couple"], per_guest=per_guest)
            except OSError as err:
                return self.send_json(500, {"error": "Export failed: %s" % err})
            if not res:
                return self.send_json(400, {"error": "None of those items exist."})
            res.pop("folder")  # don't hand absolute paths to the page
            return self.send_json(200, res)
        if path == "/api/open-hotspot-settings" and self.is_laptop():
            if os.name == "nt":
                os.startfile("ms-settings:network-mobilehotspot")  # noqa: windows only
                return self.send_json(200, {"ok": True})
            return self.send_json(200, {"ok": False, "reason": "Windows only"})
        if path == "/api/open-folder" and self.is_laptop():
            body = self.read_json() if self.headers.get("Content-Length", "0") != "0" else None
            folder = self.app["store"].folder_to_open(body if isinstance(body, dict) else {})
            if not folder:
                return self.send_json(404, {"ok": False, "reason": "No such folder."})
            try:
                if os.name == "nt":
                    os.startfile(folder)  # noqa: windows only
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", folder])
                else:
                    subprocess.Popen(["xdg-open", folder])
                return self.send_json(200, {"ok": True})
            except OSError as err:
                return self.send_json(200, {"ok": False, "reason": str(err)})
        return self.send_json(404, {"error": "Not found"})

    def device_owner(self):
        """SHA-256 of this phone's device id (X-Guest-Token, else the chg_dev cookie), or ""."""
        token = self.headers.get("X-Guest-Token", "")
        if not DEVICE_RE.match(token):
            token = ""
            for part in self.headers.get("Cookie", "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == DEVICE_COOKIE and DEVICE_RE.match(v):
                    token = v
                    break
        return hashlib.sha256(token.encode()).hexdigest() if token else ""

    def handle_upload(self):
        store = self.app["store"]
        uid = self.headers.get("X-Upload-Id", "")
        try:
            offset = int(self.headers.get("X-Offset", "-1"))
            total = int(self.headers.get("X-File-Size", "-1"))
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            return self.send_json(400, {"error": "Bad numbers."})
        name = self.header_text("X-File-Name") or "photo"
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED_EXT:
            # Some Android galleries hand over names with no extension; trust the type instead.
            guessed = TYPE_EXT.get(self.headers.get("X-File-Type", "").split(";")[0].strip().lower())
            if guessed:
                name, ext = name + guessed, guessed
        # The laptop's Import screen may send bigger files (camera videos); a phone can't
        # claim this, because the header only counts from the laptop itself.
        imported = self.headers.get("X-Import") == "1" and self.is_laptop()
        limit = IMPORT_MAX if imported else store.max_bytes
        problem = None
        if not ID_RE.match(uid):
            problem = "Bad upload id."
        elif ext not in ALLOWED_EXT:
            problem = "Only photos and videos can be sent."
        elif total <= 0 or total > limit:
            problem = "File is empty or larger than %d MB." % (limit // 1048576)
        elif offset < 0 or length < 0 or length > CHUNK_MAX:
            problem = "Bad chunk."
        if problem:
            if length > 0:
                self.rfile.read(min(length, CHUNK_MAX))
            return self.send_json(400, {"error": problem})
        data = self.rfile.read(length) if length else b""
        if len(data) != length:
            return self.send_json(400, {"error": "Connection dropped mid-chunk."})
        info = {
            "name": name, "guest": self.header_text("X-Guest-Name")[:60],
            "event": self.header_text("X-Guest-Event")[:40],
            "note": self.header_text("X-Guest-Note")[:120],
            "ua": self.headers.get("User-Agent", "")[:300],
            "modified": self.headers.get("X-File-Modified", "")[:16],
            "import": imported,
            "owner": "" if imported else self.device_owner(),
        }
        status, body = store.append(uid, offset, total, data, info)
        return self.send_json(status, body)


# ---------------------------------------------------------------- startup

def save_config(app, clean):
    """Apply a validated update to the running config and write config.json.

    Keys already in the file that the setup screen doesn't manage (port, folder,
    anything hand-added) are kept. Returns the editable settings.
    """
    cfg, path = app["config"], app.get("config_path")
    if not path:
        raise OSError("this server was started without a config file path")
    on_disk = {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            on_disk = json.load(fh)
    except (OSError, ValueError):
        pass
    if not isinstance(on_disk, dict):
        on_disk = {}
    if not on_disk:  # first save: write a complete file, so it is easy to read and edit
        on_disk = {k: cfg[k] for k in DEFAULT_CONFIG}
    on_disk.update(clean)
    write_json(path, on_disk)
    with app["lock"]:
        cfg.update(clean)
        app["config_version"] = app.get("config_version", 0) + 1  # pages re-fetch (ETag changes)
        app["first_run"] = False
        if "max_file_mb" in clean:
            app["store"].max_bytes = clean["max_file_mb"] * 1048576
    return {k: cfg[k] for k in EDITABLE}


def switch_data_folder(app, wanted):
    """Point the app at another data folder, live. The folder and its structure are
    created if missing; photos already in the old folder stay where they are.
    Raises ValueError with a message for the person, OSError if the disk refuses."""
    path = resolve_folder(wanted)
    old = app["store"]
    if is_inside(path, old.root) and is_inside(old.root, path):
        return {"folder": old.root, "changed": False, "items": len(old.items)}
    if app["backup"].snapshot().get("running"):
        raise ValueError("A backup is running. Wait for it to finish, then switch.")
    if app["importer"].running():
        raise ValueError("An import is running. Wait for it to finish (or stop it), then switch.")
    backup_folder = app["config"].get("backup_folder")
    problem = folder_problem(path, [("backup folder", resolve_folder(backup_folder) if backup_folder else None)])
    if problem:
        raise ValueError(problem)
    old.save_index()
    new = Store(path, old.max_bytes, app["config"])
    with app["lock"]:
        app["store"], app["backup"] = new, Backup(new)
        app["folder_warning"] = None
    # Keep it short and portable when it's the usual folder next to the app.
    default = resolve_folder(DEFAULT_CONFIG["folder"])
    save_config(app, {"folder": DEFAULT_CONFIG["folder"] if is_inside(path, default) and is_inside(default, path) else path})
    return {"folder": new.root, "changed": True, "items": len(new.items)}


def start_server(cfg, port, folder, verbose=False, config_path=None, extra_port=None, fallback_folder=None):
    """Bind the first free port from `port` upward. Returns (server, app).

    With a `config_path` that doesn't exist yet, the laptop's "/" opens the
    setup screen first (first run). `extra_port` (80 in normal use) also serves
    the app there, best effort: phones' "do I have internet?" checks use port 80.
    Its outcome is in app["port80"]: "ok", an error message, or "off".

    If the data folder can't be used (its USB drive isn't plugged in, say), the app
    still starts, on `fallback_folder` (the usual folder next to the app), and
    app["folder_warning"] says so; Settings shows it.
    """
    warning = None
    try:
        store = Store(folder, int(cfg["max_file_mb"]) * 1048576, cfg)
    except OSError as err:
        fallback = fallback_folder or resolve_folder(DEFAULT_CONFIG["folder"])
        warning = "Couldn't use the data folder %s (%s). Using %s until it's available again." % (
            folder, err.strerror or err, fallback)
        store = Store(fallback, int(cfg["max_file_mb"]) * 1048576, cfg)
    app = {"config": cfg, "store": store, "verbose": verbose, "lock": threading.Lock(),
           "config_path": config_path, "welcomed": {}, "elevate": elevate_hosts, "port80": "off",
           "config_version": 0, "backup": Backup(store), "folder_warning": warning,
           "first_run": bool(config_path) and not os.path.exists(config_path)}
    app["drives"] = lambda: list_drives(app["store"].root)  # follows a switch of data folder
    app["importer"] = FolderImport(app)
    app["pick_folder"] = pick_folder  # tests replace this: it opens a window on the laptop
    app["ftp"] = FtpReceiver(app)
    Handler.app = app
    resume_watch(app)
    app["ftp"].apply()
    last_err = None
    for p in range(port, port + 6):
        try:
            srv = _HttpServer(("0.0.0.0", p), Handler)
            app["port"] = p
            break
        except OSError as err:
            last_err = err
    else:
        raise SystemExit("No free port from %d to %d (%s)" % (port, port + 5, last_err))
    if extra_port and extra_port != app["port"]:
        try:
            side = _HttpServer(("0.0.0.0", extra_port), Handler)
            threading.Thread(target=side.serve_forever, daemon=True).start()
            app["port80"], app["extra_server"] = "ok", side
        except OSError as err:
            app["port80"] = "Port %d is busy or not allowed (%s)." % (extra_port, err.strerror or err)
    return srv, app


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chhobighor offline wedding photo wall")
    ap.add_argument("--config", default=os.path.join(HOME_DIR, "config.json"))
    ap.add_argument("--port", type=int)
    ap.add_argument("--folder")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--no-port80", action="store_true", help="don't also listen on port 80 (auto-open needs it)")
    ap.add_argument("--hosts", choices=("on", "off"), help=argparse.SUPPRESS)  # run elevated by the Network check
    ap.add_argument("--ip", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.hosts:  # administrator helper: edit the hosts file and exit
        try:
            apply_hosts(args.hosts == "on", args.ip)
        except (OSError, ValueError) as err:
            print("Couldn't change the hosts file: %s" % err)
            return 1
        return 0

    cfg = load_config(args.config)
    port = args.port or int(cfg["port"])
    folder = args.folder or cfg["folder"]
    if not os.path.isabs(folder):
        folder = os.path.join(HOME_DIR, folder)

    srv, app = start_server(cfg, port, folder, args.verbose, config_path=os.path.abspath(args.config),
                            extra_port=None if args.no_port80 else 80)
    if app["first_run"]:
        print("\n  First run: the setup screen opens in your browser.")
    if app["folder_warning"]:
        print("\n  Warning: " + app["folder_warning"])
    ips = local_ipv4s()
    p = app["port"]
    print("")
    print("  chhobighor %s" % VERSION)
    print("  Photos land in:  %s" % app["store"].review)
    print("  Review screen:   http://localhost:%d/" % p)
    print("  TV wall:         http://localhost:%d/wall" % p)
    watching = app["importer"].snapshot()
    if watching.get("running") and watching.get("watch"):
        print("  Watching:        %s (from last time; stop it on the Import screen)" % watching["folder"])
    ftp = app["ftp"].snapshot()
    if ftp["running"]:
        print("  Camera FTP:      port %d, user %s (details in Settings)" % (ftp["port"], cfg["ftp_user"]))
    elif ftp["error"]:
        print("  Camera FTP:      not running. " + ftp["error"])
    if app["port80"] != "ok" and not args.no_port80:
        print("  Auto-open:       off (%s)" % app["port80"])
    left_on = hosts_block_ip(read_hosts()) if os.name == "nt" else None
    if left_on and left_on not in ips:
        print("  Reminder:        auto-open is still set up on this laptop (for %s)." % left_on)
        print("                   After the wedding, turn it off in Network check.")
    if ips:
        for ip in ips:
            print("  Guests open:     http://%s:%d/" % (ip, p))
    else:
        print("  No Wi-Fi network found yet. Turn on the hotspot, then refresh the check page.")
    print("  Press Ctrl+C to stop.\n")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open("http://localhost:%d/" % p)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n  Stopped.")
    finally:
        srv.server_close()
        app["store"].save_index()  # next start reads this instead of every sidecar


if __name__ == "__main__":
    sys.exit(main())
