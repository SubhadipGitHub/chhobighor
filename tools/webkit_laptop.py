"""The laptop screens in WebKit (Safari's engine): for a couple whose laptop is a Mac.

Needs Playwright (a test tool, not part of the app):
    pip install playwright && python -m playwright install webkit
Run it against a running Chhobighor:
    python tools/webkit_laptop.py http://127.0.0.1:8197 out/

It draws three photos on a canvas in the browser and imports them, so the page's own
work runs for real: previews (thumbs.js) and, with Find me switched on, the face model
(faces.js, TensorFlow.js). Then it opens every laptop screen and fails on any script
error. Screenshots go to the output folder.
"""
import json
import os
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

BASE, OUT = sys.argv[1].rstrip("/"), sys.argv[2]
os.makedirs(OUT, exist_ok=True)
failures = []


def check(label, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + label + ("  (" + str(detail) + ")" if detail != "" else ""), flush=True)
    if not ok:
        failures.append(label)


def api(path, body=None):
    req = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"} if body is not None else {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


MAKE_PHOTOS = """async () => {
  const ids = [];
  for (let k = 0; k < 3; k++) {
    const c = document.createElement('canvas'); c.width = 1600; c.height = 1067;
    const g = c.getContext('2d'), grad = g.createLinearGradient(0, 0, 1600, 1067);
    grad.addColorStop(0, ['#c0392b', '#f2a93b', '#2e7d4f'][k]); grad.addColorStop(1, '#121730');
    g.fillStyle = grad; g.fillRect(0, 0, 1600, 1067);
    for (let i = 0; i < 40; i++) { g.fillStyle = 'hsl(' + (i * 37 % 360) + ',70%,60%)'; g.beginPath();
      g.arc((i * 97) % 1600, (i * 53) % 1067, 20 + i % 50, 0, 7); g.fill(); }
    g.fillStyle = '#fff'; g.font = 'bold 120px Georgia'; g.fillText('Photo ' + (k + 1), 520, 560);
    const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9));
    const r = await fetch('/api/upload', { method: 'POST', body: blob, headers: {
      'X-Upload-Id': 'webkit' + k + Date.now(), 'X-Offset': '0', 'X-File-Size': String(blob.size),
      'X-File-Name': 'webkit-' + k + '.jpg', 'X-Guest-Name': 'Studio', 'X-Guest-Event': 'Biye', 'X-Import': '1',
      'Content-Type': 'application/octet-stream' } });
    const j = await r.json(); ids.push(j.id);
  }
  await fetch('/api/items/move', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                   body: JSON.stringify({ ids: ids, to: 'approved' }) });
  return ids;
}"""

with sync_playwright() as p:
    browser = p.webkit.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append((page.url.replace(BASE, "") or "/", str(e)[:200])))
    print("WebKit", browser.version, flush=True)

    page.goto(BASE + "/review")
    ids = page.evaluate(MAKE_PHOTOS)
    check("three photos drawn in the browser and imported", len(ids) == 3 and all(ids), ids)
    api("/api/config", {"face_search": True})

    # The Library makes previews and reads faces while it is open
    page.goto(BASE + "/library")
    # (only read-only APIs here: /api/thumbs/missing would lease the page's work to this script)
    t0, st, items = time.time(), {}, []
    while time.time() - t0 < 240:  # previews first ...
        page.wait_for_timeout(4000)
        items = api("/api/items?status=approved")["items"]
        if all(it.get("thumb") and it.get("colors") for it in items):
            break
    t1 = time.time()
    while time.time() - t1 < 300:  # ... then faces (the model is 13 MB of TensorFlow.js)
        st = api("/api/faces/status")
        if st["read"] + st["failed"] >= st["photos"]:
            break
        page.wait_for_timeout(4000)
    check("previews made by the page", sum(1 for it in items if it.get("thumb")) == len(items),
          "%d of %d, %.0f s" % (sum(1 for it in items if it.get("thumb")), len(items), time.time() - t0))
    check("faces read by the face model", st.get("read", 0) + st.get("failed", 0) >= st.get("photos", 1),
          "read %s, failed %s of %s photos, %.0f s" % (st.get("read"), st.get("failed"), st.get("photos"), time.time() - t1))
    measured = [it for it in items if it.get("sharp") is not None]
    check("photos measured for smart review", len(measured) == len(items), "%d of %d" % (len(measured), len(items)))
    page.screenshot(path=os.path.join(OUT, "library.png"))

    for path, title in (("/", "Review"), ("/library", "Library"), ("/import", "Import"), ("/setup", "Setup"),
                        ("/check", "Phone test"), ("/album", "Album pages"), ("/reel", "Highlight reel"),
                        ("/print", "Print"), ("/share", "Join")):
        page.goto(BASE + path)
        page.wait_for_timeout(2500)
        check("screen " + path, page.title().startswith(title), page.title())
        page.screenshot(path=os.path.join(OUT, "screen%s.png" % (path.replace("/", "-") or "-review")))
    page.goto(BASE + "/wall")
    page.wait_for_timeout(8000)
    shown = page.evaluate("[...document.querySelectorAll('img')].filter(i => i.complete && i.naturalWidth > 0 && i.getBoundingClientRect().width > 300).length")
    check("TV wall shows a photo", shown > 0, shown)
    page.screenshot(path=os.path.join(OUT, "wall.png"))
    check("no script errors on any screen", not errors, errors[:3])
    browser.close()

print("%d checks failed" % len(failures) if failures else "all checks passed", flush=True)
sys.exit(1 if failures else 0)
