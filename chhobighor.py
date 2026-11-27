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
import datetime as dt
import hashlib
import ipaddress
import json
import mimetypes
import os
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

VERSION = "0.2.0"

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
}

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
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".3gp", ".webm"}
CHUNK_MAX = 8 * 1024 * 1024
MEDIA_BLOCK = 1024 * 1024
JSON_MAX = 1024 * 1024
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
MEDIA_RE = re.compile(r"^/media/([0-9a-f]{64})$")
RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
WIN_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}

# An item's status is the folder it sits in. "approved" items live in library/<event>/.
STATUSES = ("review", "approved", "rejected")

# Pages a guest's phone may load. Anything else is laptop-only.
GUEST_FILES = {"/": "guest.html", "/send": "guest.html"}
LAPTOP_FILES = {"/": "review.html", "/review": "review.html", "/check": "check.html",
                "/share": "share.html", "/wall": "wall.html"}
VENDOR_FILES = {"/vendor/qrcode.js": "vendor/qrcode.js", "/favicon.svg": "favicon.svg", "/favicon.ico": "favicon.svg"}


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


def write_json(path, data):
    """Write a sidecar atomically so a crash never leaves half a .json file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    replace_retry(tmp, path)


def now_iso():
    return dt.datetime.now().isoformat(timespec="seconds")


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def local_ipv4s():
    """Every IPv4 address this laptop has, best guess for guests first."""
    found = set()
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


# ---------------------------------------------------------------- app state

class Store:
    """The data folder: _review, library/<event>, _rejected and in-progress uploads.

    Files on disk are the truth. Every item is a media file plus a `<file>.json`
    sidecar; its id is the SHA-256 of the file, and its status is the folder it
    is in. `items` is an in-memory index rebuilt from disk at startup.
    """

    def __init__(self, root, max_bytes):
        self.root = os.path.abspath(root)
        self.review = os.path.join(self.root, "_review")
        self.incoming = os.path.join(self.review, ".incoming")
        self.library = os.path.join(self.root, "library")
        self.rejected = os.path.join(self.root, "_rejected")
        for d in (self.root, self.library, self.review, self.incoming, self.rejected):
            os.makedirs(d, exist_ok=True)
        self.max_bytes = max_bytes
        self.lock = threading.Lock()   # guards items, pending and file moves
        self.locks = {}
        self.started = {}
        self.items = {}                # sha256 -> {"meta": dict, "path": absolute media path}
        self.pending = set()           # sha256 of uploads being saved right now
        self.scan()

    # -- index
    def scan(self):
        items = {}
        for status, top, recursive in (("review", self.review, False),
                                       ("approved", self.library, True),
                                       ("rejected", self.rejected, True)):
            for dirpath, dirnames, filenames in os.walk(top):
                dirnames[:] = [d for d in dirnames if recursive and not d.startswith(".")]
                for name in filenames:
                    if not name.endswith(".json"):
                        continue
                    media = os.path.join(dirpath, name[:-5])
                    if not os.path.isfile(media):
                        continue
                    try:
                        with open(os.path.join(dirpath, name), "r", encoding="utf-8") as fh:
                            meta = json.load(fh)
                    except (OSError, ValueError):
                        continue
                    sha = meta.get("sha256") if isinstance(meta, dict) else None
                    if not isinstance(sha, str) or not SHA_RE.match(sha) or sha in items:
                        continue
                    meta["status"] = status  # the folder wins over what the sidecar says
                    items[sha] = {"meta": meta, "path": media}
        with self.lock:
            self.items = items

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

    @staticmethod
    def public(sha, it):
        m = it["meta"]
        ext = os.path.splitext(it["path"])[1].lower()
        return {
            "id": sha, "status": m["status"], "url": "/media/" + sha, "ext": ext,
            "kind": "video" if ext in VIDEO_EXT else "photo",
            "name": m.get("original_name") or os.path.basename(it["path"]),
            "guest": m.get("guest", ""), "event": m.get("event", ""), "note": m.get("note", ""),
            "device": m.get("device", ""), "size": m.get("size", 0),
            "received_at": m.get("received_at", ""), "approved_at": m.get("approved_at", ""),
        }

    def list(self, status):
        """Items with this status, newest first (by approval time for approved items)."""
        key = "approved_at" if status == "approved" else "received_at"
        with self.lock:
            out = [self.public(sha, it) for sha, it in self.items.items() if it["meta"]["status"] == status]
        out.sort(key=lambda p: (p[key], p["received_at"]), reverse=True)
        return out

    def arrivals(self):
        """Every sidecar ever received (any status), newest first. Used by the phone test page."""
        with self.lock:
            out = [dict(it["meta"]) for it in self.items.values()]
        out.sort(key=lambda m: m.get("received_at", ""), reverse=True)
        return out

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
        with self.lock:
            for sha in ids:
                it = self.items.get(sha)
                if not it:
                    missing.append(sha)
                    continue
                meta = it["meta"]
                if meta["status"] == to:
                    moved.append(sha)
                    continue
                folder = self.dest_folder(meta, to)
                target = new_sidecar = None
                try:
                    os.makedirs(folder, exist_ok=True)
                    target = reserve_path(folder, os.path.basename(it["path"]))
                    new = dict(meta, status=to, saved_as=os.path.basename(target))
                    new[to + "_at"] = now_iso()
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
                    failed.append(sha)
                    continue
                try:
                    os.remove(it["path"] + ".json")
                except OSError:
                    pass
                it["meta"], it["path"] = new, target
                moved.append(sha)
        return moved, missing, failed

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
        # Check-and-claim under the global lock, so the same photo sent twice at
        # once (two upload ids) is still saved only once. Covers every folder.
        with self.lock:
            duplicate = digest in self.items or digest in self.pending
            if not duplicate:
                self.pending.add(digest)
        if duplicate:
            os.remove(part)
            return 200, {"status": "duplicate", "received": total}
        try:
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            guest = safe_name(info["guest"] or "guest", 24).replace(" ", "-")
            base = "%s_%s_%s" % (stamp, guest, safe_name(info["name"]))
            target = reserve_path(self.review, base)
            replace_retry(part, target)
            meta = {
                "saved_as": os.path.basename(target),
                "original_name": info["name"],
                "guest": info["guest"],
                "event": info["event"],
                "note": info["note"],
                "size": total,
                "sha256": digest,
                "received_at": now_iso(),
                "seconds": round(took, 2),
                "mb_per_s": round(total / 1048576 / took, 2),
                "device": device_from_ua(info["ua"]),
                "user_agent": info["ua"],
                "status": "review",
            }
            write_json(target + ".json", meta)
            with self.lock:
                self.items[digest] = {"meta": meta, "path": target}
        finally:
            with self.lock:
                self.pending.discard(digest)
        return 200, {"status": "done", "received": total}


# ---------------------------------------------------------------- web server

class Handler(BaseHTTPRequestHandler):
    server_version = "Chhobighor/" + VERSION
    app = None  # set in main()

    def log_message(self, fmt, *args):  # keep the console readable
        if self.app.get("verbose"):
            sys.stderr.write("%s %s\n" % (self.client_address[0], fmt % args))

    # -- plumbing
    def is_laptop(self):
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def send_json(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, rel):
        path = os.path.join(WEB_DIR, rel)
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            return self.send_json(404, {"error": "Not found"})
        ctype = ("image/svg+xml" if path.endswith(".svg") else mimetypes.guess_type(path)[0]) or "application/octet-stream"
        if ctype.startswith("text/") or ctype.endswith("javascript"):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_media(self, path):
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
        # The URL is the file's SHA-256, so its bytes never change.
        self.send_header("Cache-Control", "private, max-age=31536000, immutable")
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

    def header_text(self, name, default=""):
        raw = self.headers.get(name)
        return unquote(raw)[:300] if raw else default

    # -- routes
    def do_GET(self):
        url = urlparse(self.path)
        path = url.path.rstrip("/") or "/"
        laptop = self.is_laptop()
        cfg = self.app["config"]
        store = self.app["store"]

        if path == "/api/info":
            return self.send_json(200, {"couple": cfg["couple"], "events": cfg["events"],
                                        "wifi_name": cfg["wifi_name"],
                                        "max_file_mb": cfg["max_file_mb"]})
        if path == "/api/upload/status":
            uid = (parse_qs(url.query).get("id") or [""])[0]
            if not ID_RE.match(uid):
                return self.send_json(400, {"error": "Bad upload id."})
            return self.send_json(200, {"received": store.received(uid)})
        if path in VENDOR_FILES:
            return self.send_file(VENDOR_FILES[path])

        if laptop:
            if path == "/api/net":
                ips = local_ipv4s()
                port = self.app["port"]
                return self.send_json(200, {
                    "ips": ips, "mode": network_mode(ips), "port": port,
                    "guest_url": ("http://%s:%d/" % (ips[0], port)) if ips else None,
                    "wifi_name": cfg["wifi_name"], "wifi_password": cfg["wifi_password"],
                    "couple": cfg["couple"], "folder": store.root, "os": sys.platform,
                    "version": VERSION,
                })
            if path == "/api/review":
                items = store.arrivals()
                devices = sorted({m.get("device", "") for m in items if m.get("device")})
                return self.send_json(200, {"items": items[:200], "count": len(items),
                                            "devices": devices, "counts": store.counts()})
            if path == "/api/items":
                status = (parse_qs(url.query).get("status") or ["review"])[0]
                if status not in STATUSES:
                    return self.send_json(400, {"error": "Unknown status."})
                return self.send_json(200, {"items": store.list(status), "counts": store.counts(),
                                            "events": cfg["events"]})
            if path == "/api/wall":
                items = store.list("approved")
                items.reverse()  # oldest approval first; the wall shows new ones next
                return self.send_json(200, {
                    "items": items, "couple": cfg["couple"],
                    "photo_seconds": cfg["wall_photo_seconds"],
                    "video_max_seconds": cfg["wall_video_max_seconds"],
                })
            m = MEDIA_RE.match(path)
            if m:
                media = store.path_of(m.group(1))
                if not media:
                    return self.send_json(404, {"error": "Not found"})
                return self.send_media(media)
            if path in LAPTOP_FILES:
                return self.send_file(LAPTOP_FILES[path])
            if path == "/send":
                return self.send_file("guest.html")
        else:
            if path in GUEST_FILES:
                return self.send_file(GUEST_FILES[path])
        return self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        url = urlparse(self.path)
        path = url.path.rstrip("/")
        if path == "/api/upload":
            return self.handle_upload()
        if path == "/api/items/move" and self.is_laptop():
            body = self.read_json()
            if not isinstance(body, dict):
                return self.send_json(400, {"error": "Send a JSON object."})
            ids, to = body.get("ids"), body.get("to")
            if (to not in STATUSES or not isinstance(ids, list) or len(ids) > 10000
                    or not all(isinstance(i, str) and SHA_RE.match(i) for i in ids)):
                return self.send_json(400, {"error": "Need ids (list of SHA-256) and to (review/approved/rejected)."})
            moved, missing, failed = self.app["store"].move(ids, to)
            return self.send_json(200, {"moved": moved, "missing": missing, "failed": failed,
                                        "counts": self.app["store"].counts()})
        if path == "/api/open-hotspot-settings" and self.is_laptop():
            if os.name == "nt":
                os.startfile("ms-settings:network-mobilehotspot")  # noqa: windows only
                return self.send_json(200, {"ok": True})
            return self.send_json(200, {"ok": False, "reason": "Windows only"})
        if path == "/api/open-folder" and self.is_laptop():
            folder = self.app["store"].review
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
        problem = None
        if not ID_RE.match(uid):
            problem = "Bad upload id."
        elif ext not in ALLOWED_EXT:
            problem = "Only photos and videos can be sent."
        elif total <= 0 or total > store.max_bytes:
            problem = "File is empty or larger than %d MB." % (store.max_bytes // 1048576)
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
        }
        status, body = store.append(uid, offset, total, data, info)
        return self.send_json(status, body)


# ---------------------------------------------------------------- startup

def start_server(cfg, port, folder, verbose=False):
    """Bind the first free port from `port` upward. Returns (server, app)."""
    store = Store(folder, int(cfg["max_file_mb"]) * 1048576)
    app = {"config": cfg, "store": store, "verbose": verbose}
    Handler.app = app
    last_err = None
    for p in range(port, port + 6):
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", p), Handler)
            srv.daemon_threads = True
            app["port"] = p
            return srv, app
        except OSError as err:
            last_err = err
    raise SystemExit("No free port from %d to %d (%s)" % (port, port + 5, last_err))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Chhobighor offline wedding photo wall")
    ap.add_argument("--config", default=os.path.join(HOME_DIR, "config.json"))
    ap.add_argument("--port", type=int)
    ap.add_argument("--folder")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    port = args.port or int(cfg["port"])
    folder = args.folder or cfg["folder"]
    if not os.path.isabs(folder):
        folder = os.path.join(HOME_DIR, folder)

    srv, app = start_server(cfg, port, folder, args.verbose)
    ips = local_ipv4s()
    p = app["port"]
    print("")
    print("  chhobighor %s" % VERSION)
    print("  Photos land in:  %s" % app["store"].review)
    print("  Review screen:   http://localhost:%d/" % p)
    print("  TV wall:         http://localhost:%d/wall" % p)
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


if __name__ == "__main__":
    main()
