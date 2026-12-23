"""Test a built Chhobighor (the Windows .exe or the Mac binary) the way it will be used:
copied alone into an empty folder, started from somewhere else, set up, used by the
laptop and by a phone, then stopped.

    python tools/smoke_build.py dist/Chhobighor --dir /tmp/app --version 1.0.0

Standard library only. Exits 1 if any check fails, 2 if something already answers on
the port (an app left running would be tested instead of this build). Always stops the
app and everything it started, even after a failure. Leaves the folder (with its
config.json and data) in --dir, so a browser test can start the app there again.
"""
import argparse
import http.client
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import uuid

failures = []


def check(label, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + label + ("  (" + str(detail) + ")" if detail != "" else ""), flush=True)
    if not ok:
        failures.append(label)


def request(host, port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection(host, port, timeout=30)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, data


def answers(port):
    """Is something listening on this port of the laptop?"""
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        return True
    except OSError:
        return False


def stop_tree(proc):
    """Stop the app and everything it started. A one-file build is a launcher that starts
    the app itself as a child process: stopping only the launcher (Popen.terminate() on
    Windows) left the app running, still listening on the port, for the next run to find."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # its own session: the launcher and the app
        except OSError:
            pass  # already gone
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exe")
    ap.add_argument("--dir", help="empty folder to copy the app into (default: a new temporary one)")
    ap.add_argument("--version", help="the version the app should report")
    ap.add_argument("--port", type=int, default=8197)
    args = ap.parse_args()
    if answers(args.port):
        print("FAIL  something already answers on port %d: an app left running? Stop it first "
              "(on Windows, look for Chhobighor.exe in Task Manager)." % args.port, flush=True)
        sys.exit(2)

    home = args.dir or tempfile.mkdtemp(prefix="chhobighor-build-")
    shutil.rmtree(home, ignore_errors=True)
    os.makedirs(home)
    exe = os.path.join(home, os.path.basename(args.exe))
    shutil.copy2(args.exe, exe)
    os.chmod(exe, 0o755)
    elsewhere = tempfile.mkdtemp(prefix="chhobighor-cwd-")  # started from another folder
    log_path = os.path.join(elsewhere, "console.txt")
    log = open(log_path, "w")
    kw = {"start_new_session": True} if os.name != "nt" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    t0 = time.time()
    proc = subprocess.Popen([exe, "--port", str(args.port), "--no-browser", "--no-port80"], cwd=elsewhere,
                            stdout=log, stderr=subprocess.STDOUT, **kw)
    try:
        run(args, proc, home, log, log_path, t0)
    finally:
        stop_tree(proc)  # whatever happened: never leave it running
        if not log.closed:
            log.close()
    time.sleep(0.5)
    check("stopped: nothing left on port %d" % args.port, not answers(args.port))
    print("%d checks failed" % len(failures) if failures else "all checks passed", flush=True)
    sys.exit(1 if failures else 0)


def run(args, proc, home, log, log_path, t0):
    port = args.port
    status = None
    while time.time() - t0 < 90:  # a one-file build unpacks itself first
        if proc.poll() is not None:
            break
        try:
            status = json.loads(request("127.0.0.1", port, "GET", "/api/status")[2])
            break
        except (OSError, ValueError):
            time.sleep(0.5)
    check("starts and answers", status is not None, "%.1f s" % (time.time() - t0))
    if status is None:
        log.close()
        print(open(log_path).read())
        return
    if args.version:
        check("reports version " + args.version, status["version"] == args.version, status["version"])

    # First run: setup, with the data folder and config.json beside the app
    st, h, _ = request("127.0.0.1", port, "GET", "/")
    check("first run: / goes to the setup screen", st == 302 and h.get("location", "").endswith("/setup"), st)
    data = os.path.join(home, "ChhobighorData")
    check("data folder made beside the app", all(os.path.isdir(os.path.join(data, d)) for d in ("_review", "library", "_rejected")))
    cfg = {"couple": "Mitu & Rahul", "events": ["Gaye Holud", "Biye"], "wifi_name": "MituRahulWedding",
           "wifi_password": "shubho-bibaho"}
    st, _, body = request("127.0.0.1", port, "POST", "/api/config", json.dumps(cfg).encode(), {"Content-Type": "application/json"})
    check("setup saves", st == 200, st)
    check("config.json written beside the app", os.path.exists(os.path.join(home, "config.json")))
    st, _, body = request("127.0.0.1", port, "GET", "/")
    check("after setup, / is the Review screen", st == 200 and b"<title>Review" in body, st)

    # Every laptop screen, and the files bundled inside the build
    for path, title in (("/review", "Review"), ("/library", "Library"), ("/import", "Import"), ("/setup", "Setup"),
                        ("/check", "Phone test"), ("/album", "Album pages"), ("/reel", "Highlight reel"),
                        ("/wall", "TV wall"), ("/print", "Print"), ("/share", "Join")):
        st, _, body = request("127.0.0.1", port, "GET", path)
        check("laptop page " + path, st == 200 and ("<title>" + title).encode() in body, st)
    for path, least in (("/vendor/face/face-api.js", 1000000), ("/vendor/face/face_recognition_model.bin", 6000000),
                        ("/vendor/qrcode.js", 10000), ("/ui.js", 10000), ("/brand.css", 2000)):
        st, _, body = request("127.0.0.1", port, "GET", path)
        check("bundled file " + path, st == 200 and len(body) >= least, "%d bytes" % len(body))
    fonts = [f for f in os.listdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "vendor", "fonts"))
             if f.endswith(".woff2")] if os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")) else []
    if fonts:
        st, _, body = request("127.0.0.1", port, "GET", "/vendor/fonts/" + fonts[0])
        check("bundled font", st == 200 and len(body) > 10000, fonts[0])
    for path in ("/api/net", "/api/backup", "/api/import/status?places=1", "/api/faces/status", "/api/music"):
        st, _, body = request("127.0.0.1", port, "GET", path)
        try:
            json.loads(body)
            ok = st == 200
        except ValueError:
            ok = False
        check("laptop API " + path, ok, st)
    net = json.loads(request("127.0.0.1", port, "GET", "/api/net")[2])
    print("      network:", net["mode"], net["ips"], "on", net["os"], flush=True)

    # A phone: the laptop's own network address is not loopback, so it counts as a guest
    ip = next((a for a in net["ips"] if not a.startswith("127.")), None)
    if ip is None:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            s.close()
        except OSError:
            ip = None
    if ip and not ip.startswith("127."):
        st, _, body = request(ip, port, "GET", "/")
        check("phone: send page", st == 200 and "Who’s sending?".encode() in body, ip)
        for path in ("/find", "/mine", "/gallery", "/welcome", "/i18n.js", "/guest-ui.js"):
            st, _, _ = request(ip, port, "GET", path)
            check("phone: " + path, st == 200, st)
        st, _, body = request(ip, port, "GET", "/api/info")
        check("phone: /api/info has no Wi-Fi password", st == 200 and b"shubho-bibaho" not in body)
        for path in ("/review", "/library", "/api/config", "/api/net", "/ui.js"):
            st, _, _ = request(ip, port, "GET", path)
            check("phone refused " + path, st == 404, st)
        photo = b"\xff\xd8\xff\xe0" + os.urandom(5000) + b"\xff\xd9"
        st, _, body = request(ip, port, "POST", "/api/upload", photo, {
            "X-Upload-Id": "smoke" + uuid.uuid4().hex[:16], "X-Offset": "0", "X-File-Size": str(len(photo)),
            "X-File-Name": "IMG_0001.jpg", "X-Guest-Name": "Mashi", "X-Guest-Event": "Biye",
            "Content-Type": "application/octet-stream"})
        done = st == 200 and json.loads(body).get("status") == "done"
        check("phone: a photo upload completes", done, body[:80])
        items = json.loads(request("127.0.0.1", port, "GET", "/api/items?status=review")[2])["items"]
        check("the photo is waiting in Review", any(it.get("guest") == "Mashi" for it in items), len(items))
        check("...as a file in _review beside the app", any(n.endswith("IMG_0001.jpg") for n in os.listdir(os.path.join(data, "_review"))))
    else:
        print("      (no network address: phone checks skipped)", flush=True)

    # Stop it as the window says (Ctrl+C), and check it stopped cleanly
    if os.name != "nt":
        proc.send_signal(signal.SIGINT)
        try:
            code = proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            code = "still running"
        check("Ctrl+C stops it cleanly", code == 0, code)
        check("its index is saved on the way out", os.path.exists(os.path.join(data, ".index.json")))
    else:  # Ctrl+C can't be sent to a console from here: see CLAUDE.md for the console test
        stop_tree(proc)
    log.close()
    console = open(log_path, encoding="utf-8", errors="replace").read()
    if os.name != "nt":
        for line in ("chhobighor " + (args.version or ""), "Review screen:", "Guests open:" if ip else "", "Press Ctrl+C to stop.", "Stopped."):
            check("console shows " + repr(line.strip()), line.strip() in console)
        check("no tracebacks in the console", "Traceback" not in console)
    print("\n--- console ---\n" + console.strip() + "\n---------------", flush=True)


if __name__ == "__main__":
    main()
