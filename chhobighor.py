#!/usr/bin/env python3
"""Chhobighor (ছবিঘর) — stage 1: the hotspot + upload test.

Runs a small web server on this laptop. Guests' phones join the same Wi-Fi
(the laptop's hotspot, a phone hotspot or a travel router), scan a QR code and
send photos and videos at full quality. Everything lands in the _review folder;
nothing is shown anywhere until approved (that part comes in later stages).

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
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

VERSION = "0.1.0-spike"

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
CHUNK_MAX = 8 * 1024 * 1024
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

# Pages a guest's phone may load. Anything else is laptop-only.
GUEST_FILES = {"/": "guest.html", "/send": "guest.html"}
LAPTOP_FILES = {"/": "check.html", "/check": "check.html", "/share": "share.html"}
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
    """The _review folder plus in-progress uploads. Files on disk are the truth."""

    def __init__(self, root, max_bytes):
        self.root = os.path.abspath(root)
        self.review = os.path.join(self.root, "_review")
        self.incoming = os.path.join(self.review, ".incoming")
        for d in (self.root, os.path.join(self.root, "library"), self.review,
                  self.incoming, os.path.join(self.root, "_rejected")):
            os.makedirs(d, exist_ok=True)
        self.max_bytes = max_bytes
        self.lock = threading.Lock()
        self.locks = {}
        self.started = {}
        self.hashes = set()
        for meta in self.list_review():
            if meta.get("sha256"):
                self.hashes.add(meta["sha256"])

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
        if digest in self.hashes:
            os.remove(part)
            return 200, {"status": "duplicate", "received": total}
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        guest = safe_name(info["guest"] or "guest", 24).replace(" ", "-")
        base = "%s_%s_%s" % (stamp, guest, safe_name(info["name"]))
        target = os.path.join(self.review, base)
        n = 1
        while os.path.exists(target):
            stem, ext = os.path.splitext(base)
            target = os.path.join(self.review, "%s-%d%s" % (stem, n, ext))
            n += 1
        shutil.move(part, target)
        meta = {
            "saved_as": os.path.basename(target),
            "original_name": info["name"],
            "guest": info["guest"],
            "event": info["event"],
            "note": info["note"],
            "size": total,
            "sha256": digest,
            "received_at": dt.datetime.now().isoformat(timespec="seconds"),
            "seconds": round(took, 2),
            "mb_per_s": round(total / 1048576 / took, 2),
            "device": device_from_ua(info["ua"]),
            "user_agent": info["ua"],
            "status": "review",
        }
        with open(target + ".json", "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False, indent=2)
        self.hashes.add(digest)
        return 200, {"status": "done", "received": total}

    def list_review(self):
        out = []
        for name in os.listdir(self.review):
            if name.endswith(".json"):
                try:
                    with open(os.path.join(self.review, name), "r", encoding="utf-8") as fh:
                        out.append(json.load(fh))
                except (OSError, ValueError):
                    pass
        out.sort(key=lambda m: m.get("received_at", ""), reverse=True)
        return out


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
                items = store.list_review()
                devices = sorted({m.get("device", "") for m in items if m.get("device")})
                return self.send_json(200, {"items": items[:200], "count": len(items),
                                            "devices": devices})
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
    ap = argparse.ArgumentParser(description="Chhobighor stage-1 upload test")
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
    print("  On this laptop:  http://localhost:%d/" % p)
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
