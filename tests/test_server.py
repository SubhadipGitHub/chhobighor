"""Tests for the stage-1 upload server. Run: python -m unittest discover -s tests -v"""

import datetime as dt
import ftplib
import base64
import hashlib
import io
import http.client
import json
import math
import os
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from urllib.parse import quote

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import chhobighor as app  # noqa: E402

CFG = dict(app.DEFAULT_CONFIG, couple="Sneha & Subhadip", events=["Haldi", "Bibaho"],
           wifi_name="SS-WeddingWall", wifi_password="shubhobibaho", max_file_mb=20)
ANDROID_UA = "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36"
REAL_IS_LAPTOP = app.Handler.is_laptop
IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"


def face_vec(seed, noise=0.0, base=None):
    """A made-up 128-number face descriptor. Same seed, small noise: the same person."""
    rnd = __import__("random").Random(seed)
    v = list(base) if base else [rnd.uniform(-0.12, 0.12) for _ in range(128)]
    n = __import__("random").Random(seed * 7919 + 1)
    return tuple(x + n.uniform(-noise, noise) for x in v)


def packed(vec):
    return base64.b64encode(struct.pack("<128f", *vec)).decode()


def jpeg_with_exif(when, big_endian=False, tag=0x9003, filler=2048):
    """A minimal JPEG whose APP1 Exif says it was taken at `when` (YYYY:MM:DD HH:MM:SS)."""
    e = ">" if big_endian else "<"
    head = (b"MM" if big_endian else b"II") + struct.pack(e + "HI", 42, 8)
    if tag == 0x0132:  # DateTime directly in IFD0
        ifd0 = struct.pack(e + "H", 1) + struct.pack(e + "HHII", 0x0132, 2, 20, 26) + struct.pack(e + "I", 0)
        tiff = head + ifd0 + when.encode() + b"\x00"
    else:              # IFD0 -> Exif sub-IFD -> DateTimeOriginal
        ifd0 = struct.pack(e + "H", 1) + struct.pack(e + "HHII", 0x8769, 4, 1, 26) + struct.pack(e + "I", 0)
        sub = struct.pack(e + "H", 1) + struct.pack(e + "HHII", tag, 2, 20, 44) + struct.pack(e + "I", 0)
        tiff = head + ifd0 + sub + when.encode() + b"\x00"
    app1 = b"Exif\x00\x00" + tiff
    app0 = b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    return (b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", len(app0) + 2) + app0
            + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1
            + b"\xff\xda" + os.urandom(filler) + b"\xff\xd9")


def mp4_with_creation(utc, version=0):
    """ftyp + a big mdat + moov/mvhd with creation_time = `utc` (moov at the end, like phones)."""
    secs = int((utc - dt.datetime(1904, 1, 1, tzinfo=dt.timezone.utc)).total_seconds())
    body = (b"\x01\x00\x00\x00" + struct.pack(">QQIQ", secs, secs, 1000, 5000) if version
            else b"\x00\x00\x00\x00" + struct.pack(">IIII", secs, secs, 1000, 5000))
    mvhd = struct.pack(">I4s", 8 + len(body), b"mvhd") + body
    moov = struct.pack(">I4s", 8 + len(mvhd), b"moov") + mvhd
    ftyp = struct.pack(">I4s4sI", 16, b"ftyp", b"isom", 0)
    mdat = struct.pack(">I4s", 8 + 5000, b"mdat") + os.urandom(5000)
    return ftyp + mdat + moov


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="chg-test-")
        cls.cfg_path = os.path.join(cls.tmp, "config.json")
        with open(cls.cfg_path, "w", encoding="utf-8") as fh:
            json.dump(dict(CFG, port=8080, folder="ChhobighorData", hand_added="keep me"), fh)
        cls.srv, cls.app = app.start_server(dict(CFG), 18765, cls.tmp, config_path=cls.cfg_path)
        cls.port = cls.app["port"]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()
        cls.store = cls.app["store"]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def tearDown(self):
        app.Handler.is_laptop = REAL_IS_LAPTOP
        self.store.settings["guest_gallery"] = "off"

    # -- helpers
    def as_guest(self):
        app.Handler.is_laptop = lambda self: False

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        data = r.read()
        c.close()
        ctype = r.getheader("Content-Type", "")
        return r.status, (json.loads(data) if "json" in ctype else data)

    def chunk(self, uid, offset, total, data, name="IMG_1.jpg", guest="Riya", ftype="", ua=ANDROID_UA,
              event="Haldi", modified="", imported=False, token=""):
        h = {"X-Upload-Id": uid, "X-Offset": str(offset), "X-File-Size": str(total),
             "X-File-Name": quote(name), "X-Guest-Name": quote(guest), "X-Guest-Event": quote(event),
             "X-Guest-Note": quote("Turmeric fight"), "User-Agent": ua,
             "Content-Type": "application/octet-stream", "X-File-Type": ftype, "X-File-Modified": modified}
        if imported:
            h["X-Import"] = "1"
        if token:
            h["X-Guest-Token"] = token
        return self.req("POST", "/api/upload", body=data, headers=h)

    def send_all(self, uid, blob, step=2 * 1024 * 1024, **kw):
        off, last = 0, None
        while off < len(blob):
            st, last = self.chunk(uid, off, len(blob), blob[off:off + step], **kw)
            self.assertEqual(st, 200, last)
            off = last["received"]
        return last

    def sidecars(self):
        return self.store.arrivals()

    def upload(self, blob=None, name="IMG_9.jpg", guest="Riya", **kw):
        """Send one file; return its id (SHA-256)."""
        blob = blob if blob is not None else os.urandom(4096)
        uid = "u" + hashlib.sha256(blob).hexdigest()[:20]
        self.assertEqual(self.send_all(uid, blob, name=name, guest=guest, **kw)["status"], "done")
        return hashlib.sha256(blob).hexdigest()

    def move(self, ids, to, ctype="application/json"):
        body = json.dumps({"ids": ids, "to": to}).encode()
        return self.req("POST", "/api/items/move", body=body, headers={"Content-Type": ctype})

    def raw(self, method, path, body=None, headers=None):
        """(status, headers dict, body bytes) without any JSON decoding."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, data

    def gallery_mode(self, mode):
        st, body = self.post("/api/settings", {"guest_gallery": mode})
        self.assertEqual(st, 200, body)

    def post(self, path, payload):
        return self.req("POST", path, body=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})

    # -- tests
    def test_chunked_upload_lands_in_review_with_metadata(self):
        blob = os.urandom(5 * 1024 * 1024 + 123)
        res = self.send_all("upload-aaaa1111", blob, name="IMG_0001.JPG")
        self.assertEqual(res["status"], "done")
        meta = [m for m in self.sidecars() if m["original_name"] == "IMG_0001.JPG"][0]
        path = os.path.join(self.store.review, meta["saved_as"])
        with open(path, "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), hashlib.sha256(blob).hexdigest())
        self.assertEqual(meta["guest"], "Riya")
        self.assertEqual(meta["event"], "Haldi")
        self.assertEqual(meta["status"], "review")
        self.assertTrue(meta["device"].startswith("Android"))
        self.assertTrue(meta["saved_as"].endswith(".jpg"))
        self.assertFalse(os.path.exists(self.store.part_path("upload-aaaa1111")))

    def test_resume_after_wrong_offset(self):
        blob = os.urandom(3 * 1024 * 1024)
        uid = "upload-resume01"
        st, body = self.chunk(uid, 0, len(blob), blob[:1048576], name="resume.jpg")
        self.assertEqual((st, body["status"]), (200, "partial"))
        st, body = self.chunk(uid, 2097152, len(blob), blob[2097152:], name="resume.jpg")
        self.assertEqual(st, 409)
        self.assertEqual(body["received"], 1048576)
        st, body = self.req("GET", "/api/upload/status?id=" + uid)
        self.assertEqual(body["received"], 1048576)
        off = body["received"]
        while off < len(blob):
            st, body = self.chunk(uid, off, len(blob), blob[off:off + 1048576], name="resume.jpg")
            off = body["received"]
        self.assertEqual(body["status"], "done")

    def test_duplicate_is_not_saved_twice(self):
        blob = os.urandom(300000)
        self.assertEqual(self.send_all("dup-first-01", blob, name="dup.jpg")["status"], "done")
        before = len(self.sidecars())
        self.assertEqual(self.send_all("dup-second-02", blob, name="dup-again.jpg")["status"], "duplicate")
        self.assertEqual(len(self.sidecars()), before)

    def test_rejects_non_media_and_oversize(self):
        st, body = self.chunk("bad-ext-0001", 0, 10, b"0123456789", name="virus.exe")
        self.assertEqual(st, 400)
        st, body = self.chunk("too-big-0001", 0, 21 * 1048576, b"x" * 10, name="big.mp4")
        self.assertEqual(st, 400)
        st, body = self.chunk("bad id!", 0, 10, b"0123456789", name="a.jpg")
        self.assertEqual(st, 400)

    def test_path_traversal_name_stays_inside_review(self):
        res = self.send_all("trav-0000001", os.urandom(2048), name="../../../evil.jpg")
        self.assertEqual(res["status"], "done")
        meta = [m for m in self.sidecars() if m["original_name"] == "../../../evil.jpg"][0]
        self.assertNotIn("..", meta["saved_as"].replace("...", ""))
        self.assertTrue(os.path.exists(os.path.join(self.store.review, meta["saved_as"])))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "..", "evil.jpg")))

    def test_extensionless_android_file_uses_type(self):
        res = self.send_all("noext-000001", os.urandom(4096), name="1000012345", ftype="image/jpeg")
        self.assertEqual(res["status"], "done")
        meta = [m for m in self.sidecars() if m["original_name"] == "1000012345.jpg"][0]
        self.assertTrue(meta["saved_as"].endswith(".jpg"))

    def test_parallel_uploads_from_two_phones(self):
        blobs = [os.urandom(2500000), os.urandom(2600000)]
        results = [None, None]

        def go(i):
            results[i] = self.send_all("parallel-%04d" % i, blobs[i], step=524288,
                                       name="p%d.mov" % i, ua=IPHONE_UA if i else ANDROID_UA)
        threads = [threading.Thread(target=go, args=(i,)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual([r["status"] for r in results], ["done", "done"])

    def test_guest_cannot_see_laptop_pages(self):
        sha = self.upload()
        self.as_guest()
        for path in ("/api/review", "/api/net", "/share", "/check", "/review", "/wall",
                     "/api/items", "/api/items?status=approved", "/api/wall", "/media/" + sha,
                     "/api/thumbs/missing", "/thumb/" + sha, "/thumbs.js"):
            st, _ = self.req("GET", path)
            self.assertEqual(st, 404, path)
        st, body = self.req("POST", "/api/open-folder")
        self.assertEqual(st, 404)
        st, body = self.move([sha], "approved")
        self.assertEqual(st, 404)
        self.assertEqual(self.store.list("review")[0]["status"], "review")
        st, body = self.req("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn(b"Who\xe2\x80\x99s sending?", body)
        st, info = self.req("GET", "/api/info")
        self.assertEqual(info["couple"], "Sneha & Subhadip")
        self.assertNotIn("wifi_password", info)

    def test_laptop_gets_check_page_and_review_list(self):
        st, body = self.req("GET", "/")
        self.assertIn(b"<title>Review", body)
        st, body = self.req("GET", "/check")
        self.assertIn(b"Phone test", body)
        st, net = self.req("GET", "/api/net")
        self.assertEqual(st, 200)
        self.assertEqual(net["wifi_password"], "shubhobibaho")
        self.assertIn(net["mode"], ("laptop-hotspot", "phone-hotspot", "shared-network", "none"))
        st, rv = self.req("GET", "/api/review")
        self.assertEqual(st, 200)
        self.assertIn("items", rv)
        st, js = self.req("GET", "/vendor/qrcode.js")
        self.assertEqual(st, 200)
        for page, marker in (("/review", b"<title>Review"), ("/wall", b"<title>TV wall"),
                             ("/library", b"<title>Library")):
            st, body = self.req("GET", page)
            self.assertEqual(st, 200, page)
            self.assertIn(marker, body)

    # -- stage 2: review, library, wall, media
    def test_approve_moves_to_event_folder_and_shows_on_wall(self):
        blob = os.urandom(70000)
        sha = self.upload(blob, name="wall.jpg")
        st, body = self.move([sha], "approved")
        self.assertEqual(st, 200)
        self.assertEqual(body["moved"], [sha])
        path = self.store.path_of(sha)
        self.assertEqual(os.path.dirname(path), os.path.join(self.store.library, "Haldi"))
        with open(path + ".json", encoding="utf-8") as fh:
            meta = json.load(fh)
        self.assertEqual(meta["status"], "approved")
        self.assertTrue(meta["approved_at"])
        self.assertFalse(any(n.startswith(os.path.basename(path)) for n in os.listdir(self.store.review)))
        st, wall = self.req("GET", "/api/wall")
        self.assertIn(sha, [i["id"] for i in wall["items"]])
        item = [i for i in wall["items"] if i["id"] == sha][0]
        self.assertEqual((item["kind"], item["guest"], item["event"]), ("photo", "Riya", "Haldi"))
        self.assertEqual(wall["photo_seconds"], 8)
        st, data = self.req("GET", item["url"])
        self.assertEqual((st, data), (200, blob))

    def test_reject_then_restore_round_trip(self):
        sha = self.upload()
        self.assertEqual(self.move([sha], "rejected")[1]["moved"], [sha])
        self.assertTrue(self.store.path_of(sha).startswith(self.store.rejected))
        st, wall = self.req("GET", "/api/wall")
        self.assertNotIn(sha, [i["id"] for i in wall["items"]])
        st, rej = self.req("GET", "/api/items?status=rejected")
        self.assertIn(sha, [i["id"] for i in rej["items"]])
        self.assertEqual(self.move([sha], "review")[1]["moved"], [sha])
        self.assertEqual(os.path.dirname(self.store.path_of(sha)), self.store.review)
        st, rv = self.req("GET", "/api/items?status=review")
        self.assertIn(sha, [i["id"] for i in rv["items"]])
        self.assertEqual(sum(rv["counts"].values()), len(self.store.items))

    def test_move_validates_input(self):
        sha = self.upload()
        st, body = self.move([sha], "approved", ctype="text/plain")  # cross-site form posts
        self.assertEqual(st, 400)
        st, body = self.move([sha], "deleted")
        self.assertEqual(st, 400)
        st, body = self.move(["../../etc"], "approved")
        self.assertEqual(st, 400)
        st, body = self.move(["0" * 64], "approved")
        self.assertEqual((st, body["missing"]), (200, ["0" * 64]))
        st, body = self.req("GET", "/api/items?status=nope")
        self.assertEqual(st, 400)

    def test_resend_of_approved_photo_is_duplicate(self):
        blob = os.urandom(50000)
        sha = self.upload(blob)
        self.move([sha], "approved")
        res = self.send_all("resend-approved-01", blob, name="again.jpg")
        self.assertEqual(res["status"], "duplicate")
        self.assertEqual(self.store.counts()["review"], len(self.store.list("review")))

    def test_same_photo_twice_at_once_saved_once(self):
        blob = os.urandom(3 * 1024 * 1024)
        results = [None, None]

        def go(i):
            results[i] = self.send_all("twin-upload-%02d" % i, blob, step=262144, name="twin.jpg")
        threads = [threading.Thread(target=go, args=(i,)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(r["status"] for r in results), ["done", "duplicate"])

    def test_same_name_same_second_does_not_overwrite(self):
        blobs = [os.urandom(5000), os.urandom(5001)]
        ids = [self.upload(b, name="image.jpg", guest="") for b in blobs]
        paths = [self.store.path_of(i) for i in ids]
        self.assertNotEqual(paths[0], paths[1])
        for p, b in zip(paths, blobs):
            with open(p, "rb") as fh:
                self.assertEqual(fh.read(), b)

    def test_event_folder_is_sanitised(self):
        sha = self.upload()
        self.store.items[sha]["meta"]["event"] = "../../outside"
        self.move([sha], "approved")
        path = self.store.path_of(sha)
        self.assertTrue(os.path.abspath(path).startswith(self.store.library + os.sep))
        self.assertEqual(app.folder_name(""), "Unsorted")
        self.assertEqual(app.folder_name("con"), "_con")
        self.assertEqual(app.folder_name("Bou Bhaat"), "Bou Bhaat")

    def test_media_range_requests(self):
        blob = bytes(range(256)) * 40  # 10240 bytes
        sha = self.upload(blob, name="clip.mp4")
        url = "/media/" + sha
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", url, headers={"Range": "bytes=100-199"})
        r = c.getresponse()
        self.assertEqual(r.status, 206)
        self.assertEqual(r.getheader("Content-Range"), "bytes 100-199/10240")
        self.assertEqual(r.getheader("Content-Type"), "video/mp4")
        self.assertEqual(r.read(), blob[100:200])
        c.close()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", url, headers={"Range": "bytes=-16"})
        r = c.getresponse()
        self.assertEqual((r.status, r.read()), (206, blob[-16:]))
        c.close()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", url, headers={"Range": "bytes=99999-"})
        r = c.getresponse()
        r.read()
        self.assertEqual(r.status, 416)
        c.close()
        st, _ = self.req("GET", "/media/" + "f" * 64)
        self.assertEqual(st, 404)

    # -- stage 3: capture time, library, favourites, albums
    def test_upload_records_taken_at_from_exif(self):
        sha = self.upload(jpeg_with_exif("2025:12:14 18:05:09"), name="exif.jpg")
        meta = self.store.items[sha]["meta"]
        self.assertEqual((meta["taken_at"], meta["taken_source"]), ("2025-12-14T18:05:09", "file"))
        with open(self.store.path_of(sha) + ".json", encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["taken_at"], "2025-12-14T18:05:09")

    def test_upload_falls_back_to_phone_date_then_arrival(self):
        ms = int(dt.datetime(2025, 12, 15, 9, 30, 0).timestamp() * 1000)
        sha = self.upload(os.urandom(3000), name="noexif.png", modified=str(ms))
        meta = self.store.items[sha]["meta"]
        self.assertEqual((meta["taken_at"], meta["taken_source"]), ("2025-12-15T09:30:00", "phone"))
        sha = self.upload(os.urandom(3000), name="nodate.png", modified="12")  # 1970: ignored
        self.assertEqual(self.store.items[sha]["meta"]["taken_source"], "received")
        sha = self.upload(os.urandom(3000), name="IMG_20251216_201500.png", modified=str(ms))
        self.assertEqual(self.store.items[sha]["meta"]["taken_at"], "2025-12-16T20:15:00")  # name beats phone date
        sha = self.upload(os.urandom(3000), name="IMG-20251216-WA0001.png", modified=str(ms))
        self.assertEqual(self.store.items[sha]["meta"]["taken_source"], "phone")  # day-only name loses to phone date

    def test_favourite_and_event_change(self):
        sha = self.upload()
        self.move([sha], "approved")
        st, body = self.post("/api/items/update", {"ids": [sha], "favourite": True})
        self.assertEqual((st, body["changed"]), (200, [sha]))
        self.assertEqual(os.path.basename(os.path.dirname(self.store.path_of(sha))), "Haldi")
        st, body = self.post("/api/items/update", {"ids": [sha], "event": " Sangeet "})
        self.assertEqual(body["changed"], [sha])
        path = self.store.path_of(sha)
        self.assertEqual(os.path.dirname(path), os.path.join(self.store.library, "Sangeet"))
        with open(path + ".json", encoding="utf-8") as fh:
            meta = json.load(fh)
        self.assertEqual((meta["event"], meta["favourite"]), ("Sangeet", True))
        self.assertFalse(os.path.exists(os.path.join(self.store.library, "Haldi", os.path.basename(path) + ".json")))
        fresh = app.Store(self.tmp, 1024)
        self.assertTrue(fresh.public(sha, fresh.items[sha])["favourite"])
        for bad in ({"ids": [sha]}, {"ids": [sha], "favourite": "yes"}, {"ids": [sha], "event": "x" * 41},
                    {"ids": ["nope"], "favourite": True}):
            st, _ = self.post("/api/items/update", bad)
            self.assertEqual(st, 400, bad)

    def test_library_groups_moments(self):
        shas = [self.upload(jpeg_with_exif(w), name="m%d.jpg" % i, event="Bou Bhaat")
                for i, w in enumerate(["2025:12:16 19:00:00", "2025:12:16 19:20:00", "2025:12:16 22:00:00"])]
        self.move(shas, "approved")
        st, lib = self.req("GET", "/api/library")
        self.assertEqual(st, 200)
        mine = [m for m in lib["moments"] if m["event"] == "Bou Bhaat"]
        self.assertEqual([m["ids"] for m in mine], [shas[:2], shas[2:]])
        self.assertEqual((mine[0]["start"], mine[0]["end"]), ("2025-12-16T19:00:00", "2025-12-16T19:20:00"))
        item = [i for i in lib["items"] if i["id"] == shas[0]][0]
        self.assertEqual((item["taken_at"], item["favourite"]), ("2025-12-16T19:00:00", False))

    def test_export_album_in_taken_order_with_safe_index(self):
        times = ["2025:12:14 20:00:00", "2025:12:14 18:00:00", "2025:12:14 19:00:00"]
        shas = [self.upload(jpeg_with_exif(t), name="e%d.jpg" % i, guest='<script>alert(1)</script>')
                for i, t in enumerate(times)]
        st, res = self.post("/api/export", {"ids": shas, "name": "Haldi / best?"})
        self.assertEqual(st, 200, res)
        self.assertEqual(res["count"], 3)
        self.assertNotIn("folder", res)
        folder = os.path.join(self.tmp, "albums", res["name"])
        self.assertTrue(os.path.isdir(folder))
        files = sorted(f for f in os.listdir(folder) if f != "index.html")
        self.assertEqual([f.split("_")[1] for f in files], ["20251214-180000", "20251214-190000", "20251214-200000"])
        with open(os.path.join(folder, files[0]), "rb") as fh:
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), shas[1])
        with open(os.path.join(folder, "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn('src="%s"' % files[0], page)
        st, again = self.post("/api/export", {"ids": shas[:1], "name": "Haldi / best?"})
        self.assertEqual(again["name"], res["name"] + "-2")
        self.assertIn(res["name"], self.store.albums())
        st, _ = self.post("/api/export", {"ids": ["0" * 64], "name": "x"})
        self.assertEqual(st, 400)

    def test_export_one_album_per_guest(self):
        def up(when, guest, i):
            return self.upload(jpeg_with_exif(when), name="pg%d.jpg" % i, guest=guest)
        riya = [up("2025:12:14 19:00:00", "Riya", 1), up("2025:12:14 18:00:00", "  riya ", 2)]  # same person
        bang = up("2025:12:14 18:30:00", "Riya!", 3)          # a different name, the same folder name
        arun = up("2025:12:14 20:00:00", "<b>Arun</b>", 4)
        anon = up("2025:12:14 21:00:00", "", 5)
        ids = riya + [bang, arun, anon]
        self.assertEqual(self.post("/api/export", {"ids": ids, "name": "x", "per_guest": "yes"})[0], 400)
        st, res = self.post("/api/export", {"ids": ids, "name": "Thank you", "per_guest": True})
        self.assertEqual(st, 200, res)
        self.assertEqual((res["count"], res["guests"]), (5, 4))
        self.assertNotIn("folder", res)
        folder = os.path.join(self.tmp, "albums", res["name"])
        subs = sorted(d for d in os.listdir(folder) if os.path.isdir(os.path.join(folder, d)))
        self.assertEqual(subs, ["No name", "Riya", "Riya-2", "b_Arun_b"])
        riya_dir = os.path.join(folder, "Riya")
        files = sorted(f for f in os.listdir(riya_dir) if f != "index.html")
        self.assertEqual(len(files), 2)
        with open(os.path.join(riya_dir, files[0]), "rb") as fh:  # taken order within the guest's folder
            self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), riya[1])
        self.assertTrue(os.path.exists(os.path.join(riya_dir, "index.html")))
        with open(os.path.join(folder, "No name", "index.html"), encoding="utf-8") as fh:
            self.assertNotIn("A guest", fh.read())
        with open(os.path.join(folder, "index.html"), encoding="utf-8") as fh:
            front = fh.read()
        self.assertIn('href="Riya/index.html"', front)
        self.assertIn('href="No%20name/index.html"', front)
        self.assertIn("&lt;b&gt;Arun&lt;/b&gt;", front)
        self.assertNotIn("<b>Arun</b>", front)
        self.assertIn("4 guests", front)
        self.assertIn(res["name"], self.store.albums())

    def test_folder_to_open_only_known_folders(self):
        s = self.store
        self.assertEqual(s.folder_to_open({}), s.review)
        self.assertEqual(s.folder_to_open({"which": "library"}), s.library)
        self.assertIsNone(s.folder_to_open({"which": "albums", "album": "../_review"}))
        self.assertIsNone(s.folder_to_open({"which": "C:\\Windows"}))

    def test_guest_cannot_use_library(self):
        sha = self.upload()
        self.as_guest()
        for path in ("/library", "/api/library"):
            self.assertEqual(self.req("GET", path)[0], 404, path)
        self.assertEqual(self.post("/api/items/update", {"ids": [sha], "favourite": True})[0], 404)
        self.assertEqual(self.post("/api/export", {"ids": [sha], "name": "x"})[0], 404)
        self.assertFalse(self.store.items[sha]["meta"].get("favourite"))

    # -- stage 4: guest gallery, previews
    def test_gallery_is_off_by_default(self):
        sha = self.upload()
        self.move([sha], "approved")
        self.as_guest()
        st, body = self.req("GET", "/api/gallery")
        self.assertEqual((st, body["enabled"]), (200, False))
        self.assertNotIn("items", body)
        for path in ("/g/" + sha, "/g/%s/thumb" % sha, "/g/zip"):
            self.assertEqual(self.req("GET", path)[0], 404, path)
        self.assertFalse(self.req("GET", "/api/info")[1]["gallery"])
        st, page = self.req("GET", "/gallery")
        self.assertEqual(st, 200)
        self.assertIn(b"<title>Gallery", page)

    def test_gallery_settings_validate_and_persist(self):
        self.assertEqual(self.post("/api/settings", {"guest_gallery": "everyone"})[0], 400)
        self.assertEqual(self.req("POST", "/api/settings", body=b'{"guest_gallery":"all"}',
                                  headers={"Content-Type": "text/plain"})[0], 400)
        self.gallery_mode("all")
        with open(os.path.join(self.tmp, "settings.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["guest_gallery"], "all")
        self.assertEqual(app.Store(self.tmp, 1024).settings["guest_gallery"], "all")
        st, lib = self.req("GET", "/api/library")
        self.assertEqual(lib["settings"]["guest_gallery"], "all")
        self.as_guest()
        self.assertEqual(self.post("/api/settings", {"guest_gallery": "off"})[0], 404)
        self.assertTrue(self.req("GET", "/api/info")[1]["gallery"])
        app.Handler.is_laptop = REAL_IS_LAPTOP
        self.gallery_mode("off")

    def test_gallery_shows_only_approved_and_hides_private_fields(self):
        blob = os.urandom(6000)
        shown = self.upload(blob, name="IMG_20251214_180509.jpg")
        waiting, binned = self.upload(), self.upload()
        self.move([shown], "approved")
        self.move([binned], "rejected")
        self.gallery_mode("all")
        self.as_guest()
        st, g = self.req("GET", "/api/gallery")
        ids = [i["id"] for i in g["items"]]
        self.assertIn(shown, ids)
        self.assertNotIn(waiting, ids)
        self.assertNotIn(binned, ids)
        item = [i for i in g["items"] if i["id"] == shown][0]
        for private in ("note", "device", "url", "status", "name", "received_at"):
            self.assertNotIn(private, item)
        st, hdrs, data = self.raw("GET", "/g/" + shown)
        self.assertEqual((st, data), (200, blob))
        self.assertEqual(hdrs["cache-control"], "no-store")
        st, hdrs, data = self.raw("GET", "/g/%s?dl=1" % shown)
        self.assertTrue(hdrs["content-disposition"].startswith("attachment;"))
        self.assertIn("Haldi_20251214-180509_Riya.jpg", hdrs["content-disposition"])
        for sha in (waiting, binned):
            self.assertEqual(self.req("GET", "/g/" + sha)[0], 404)

    def test_gallery_favourites_mode(self):
        fav, plain = self.upload(), self.upload()
        self.move([fav, plain], "approved")
        self.post("/api/items/update", {"ids": [fav], "favourite": True})
        self.gallery_mode("favourites")
        self.as_guest()
        ids = [i["id"] for i in self.req("GET", "/api/gallery")[1]["items"]]
        self.assertIn(fav, ids)
        self.assertNotIn(plain, ids)
        self.assertEqual(self.req("GET", "/g/" + plain)[0], 404)
        self.assertEqual(self.req("GET", "/g/" + fav)[0], 200)

    def test_previews_upload_serve_and_fail(self):
        sha = self.upload()
        self.move([sha], "approved")
        first = self.req("GET", "/api/thumbs/missing")[1]
        second = self.req("GET", "/api/thumbs/missing")[1]
        self.assertFalse({i["id"] for i in first["items"]} & {i["id"] for i in second["items"]})  # leased
        jpeg = b"\xff\xd8" + os.urandom(3000) + b"\xff\xd9"
        bad = [("image/png", jpeg), ("image/jpeg", b"GIF89a" + os.urandom(100)), ("application/json", b"{}")]
        for ctype, body in bad:
            st, _ = self.req("POST", "/api/thumbs/" + sha, body=body, headers={"Content-Type": ctype})
            self.assertEqual(st, 400, ctype)
        st, _ = self.req("POST", "/api/thumbs/" + "e" * 64, body=jpeg, headers={"Content-Type": "image/jpeg"})
        self.assertEqual(st, 404)
        st, _ = self.req("POST", "/api/thumbs/" + sha, body=jpeg, headers={"Content-Type": "image/jpeg"})
        self.assertEqual(st, 200)
        self.assertTrue(self.store.public(sha, self.store.items[sha])["thumb"])
        self.assertEqual(self.raw("GET", "/thumb/" + sha)[2], jpeg)
        self.assertIn(sha, app.Store(self.tmp, 1024).thumbs)  # survives a restart
        self.gallery_mode("all")
        self.as_guest()
        self.assertEqual(self.raw("GET", "/g/%s/thumb" % sha)[2], jpeg)
        self.assertEqual(self.req("POST", "/api/thumbs/" + sha, body=jpeg, headers={"Content-Type": "image/jpeg"})[0], 404)
        app.Handler.is_laptop = REAL_IS_LAPTOP
        heic = self.upload(name="IMG_1.heic")
        self.assertEqual(self.post("/api/thumbs/%s/failed" % heic, {})[0], 200)
        todo, _ = self.store.thumbs_wanted(limit=100000)
        self.assertNotIn(heic, [i["id"] for i in todo])
        self.assertNotIn(sha, [i["id"] for i in todo if not i.get("measure")])  # (it may still be measured)

    # -- "My photos" (1.3)
    def test_my_photos_shows_only_this_phones_items(self):
        a, b, c = "A" * 24, "b-" + "B" * 22, "C" * 30
        mine = lambda tok=None, cookie=None: self.req("GET", "/api/mine", headers=(
            {"X-Guest-Token": tok} if tok else {"Cookie": "other=1; chg_dev=%s" % cookie} if cookie else {}))[1]
        self.as_guest()
        pa = self.upload(name="from-a.jpg", token=a)
        pb = self.upload(name="from-b.jpg", token=b)
        self.upload(name="no-token.jpg")
        self.upload(name="bad-token.jpg", token="short")
        got = mine(a)
        self.assertEqual([i["id"] for i in got["items"]], [pa])
        self.assertEqual((got["items"][0]["state"], got["counts"]), ("waiting", {"waiting": 1, "wall": 0, "hidden": 0}))
        self.assertEqual([i["id"] for i in mine(cookie=a)["items"]], [pa])  # the cookie works the same way
        self.assertEqual([i["id"] for i in mine(b)["items"]], [pb])
        self.assertEqual(mine(c)["items"], [])
        self.assertEqual((mine()["items"], mine()["known"]), ([], False))
        self.assertFalse({"note", "guest", "device", "user_agent", "url"} & set(got["items"][0]))  # nothing extra
        with open(self.store.items[pa]["path"] + ".json", encoding="utf-8") as fh:
            side = fh.read()
        self.assertNotIn(a, side)  # only the hash is kept
        self.assertEqual(json.loads(side)["owners"], [hashlib.sha256(a.encode()).hexdigest()])

        app.Handler.is_laptop = REAL_IS_LAPTOP
        self.move([pa], "approved")
        self.as_guest()
        self.assertEqual(mine(a)["items"][0]["state"], "wall")
        app.Handler.is_laptop = REAL_IS_LAPTOP
        self.move([pa], "rejected")
        self.as_guest()
        self.assertEqual((mine(a)["items"][0]["state"], mine(a)["counts"]["hidden"]), ("hidden", 1))

    def test_my_photos_forwarded_photo_and_previews(self):
        a, b, c = "F" * 24, "G" * 24, "H" * 24
        blob = os.urandom(5000)
        self.as_guest()
        sha = self.upload(blob, name="forwarded.jpg", token=a)
        res = self.send_all("fwd-second-1", blob, name="forwarded-again.jpg", token=b)
        self.assertEqual(res["status"], "duplicate")
        for tok in (a, b):  # sent by both phones: both see it
            st, body = self.req("GET", "/api/mine", headers={"X-Guest-Token": tok})
            self.assertEqual([i["id"] for i in body["items"]], [sha], tok)
        self.assertEqual(len(self.store.items[sha]["meta"]["owners"]), 2)
        self.send_all("fwd-third-1", blob, name="again.jpg", token=b)  # the same phone again: no change
        self.assertEqual(len(self.store.items[sha]["meta"]["owners"]), 2)

        thumb = lambda tok: self.raw("GET", "/mine/%s/thumb" % sha, headers={"Cookie": "chg_dev=" + tok} if tok else {})
        self.assertEqual(thumb(a)[0], 404)  # no preview yet
        app.Handler.is_laptop = REAL_IS_LAPTOP
        jpeg = b"\xff\xd8" + os.urandom(2000) + b"\xff\xd9"
        self.req("POST", "/api/thumbs/" + sha, body=jpeg, headers={"Content-Type": "image/jpeg"})
        self.as_guest()
        for tok in (a, b):
            st, hdrs, data = thumb(tok)
            self.assertEqual((st, data, hdrs["cache-control"]), (200, jpeg, "no-store"), tok)
        self.assertEqual(thumb(c)[0], 404)     # someone else's phone
        self.assertEqual(thumb(None)[0], 404)  # no id at all
        self.assertEqual(self.req("GET", "/mine/%s" % sha)[0], 404)  # never the original

    def test_my_photos_pages_and_laptop_imports(self):
        self.as_guest()
        st, body = self.req("GET", "/mine")
        self.assertEqual(st, 200)
        self.assertIn(b"<title>My photos", body)
        self.assertIn(b'<script src="/device.js"></script>', body)
        self.assertIn(b'<script src="/device.js"></script>', self.req("GET", "/")[1])
        st, hdrs, js = self.raw("GET", "/device.js")
        self.assertEqual((st, hdrs["content-type"]), (200, "text/javascript; charset=utf-8"))
        app.Handler.is_laptop = REAL_IS_LAPTOP
        self.assertIn(b"<title>My photos", self.req("GET", "/mine")[1])  # the laptop can open it too
        sha = self.upload(name="imported.jpg", imported=True, token="I" * 24)  # the laptop's own import
        self.assertNotIn("owners", self.store.items[sha]["meta"])

    def test_guest_hearts(self):
        p1, p2 = self.upload(name="loved.jpg"), self.upload(name="plain.jpg")
        waiting = self.upload(name="waiting.jpg")
        self.move([p1, p2], "approved")
        a, b = "Heart-A" + "a" * 20, "Heart-B" + "b" * 20
        like = lambda sha, tok=None, on=True: self.req("POST", "/api/gallery/like", body=json.dumps({"id": sha, "on": on}).encode(),
                                                     headers=dict({"Content-Type": "application/json"}, **({"X-Guest-Token": tok} if tok else {})))
        try:
            self.as_guest()
            self.assertEqual(like(p1, a)[0], 404)  # the gallery is closed
            self.store.settings["guest_gallery"] = "all"
            self.assertEqual(like(p1)[0], 400)      # no phone id
            self.assertEqual(like(waiting, a)[0], 404)  # not in the gallery
            self.assertEqual(self.req("POST", "/api/gallery/like", body=b'{"id": "x"}', headers={"Content-Type": "application/json"})[0], 400)
            self.assertEqual(self.req("POST", "/api/gallery/like", body=json.dumps({"id": p1}).encode(),
                                      headers={"Content-Type": "text/plain", "X-Guest-Token": a})[0], 400)  # JSON only
            self.assertEqual(like(p1, a)[1], {"id": p1, "liked": True, "likes": 1})
            self.assertEqual(like(p1, a)[1]["likes"], 1)  # one heart per phone
            self.assertEqual(like(p1, b)[1]["likes"], 2)
            self.assertEqual(like(p1, a, on=False)[1], {"id": p1, "liked": False, "likes": 1})
            g = self.req("GET", "/api/gallery", headers={"X-Guest-Token": b})[1]
            self.assertEqual(g["liked"], [p1])
            self.assertEqual({i["id"]: i["likes"] for i in g["items"]}[p1], 1)
            self.assertEqual(self.req("GET", "/api/gallery", headers={"X-Guest-Token": a})[1]["liked"], [])
            with open(os.path.join(self.tmp, "likes.json"), encoding="utf-8") as fh:
                saved = fh.read()
            self.assertNotIn(b, saved)  # only hashes
            self.assertEqual(json.loads(saved)[p1], [hashlib.sha256(b.encode()).hexdigest()])
            self.assertEqual(app.Store(self.tmp, 1024, autosave=False).likes[p1], {hashlib.sha256(b.encode()).hexdigest()})

            self.store.settings["guest_gallery"] = "favourites"
            self.assertEqual(like(p2, a)[0], 404)  # not shown in favourites-only mode
            app.Handler.is_laptop = REAL_IS_LAPTOP
            st, body = self.req("GET", "/api/library/sections?view=loved")
            self.assertEqual((st, body["loved"]), (200, 1))
            self.assertEqual([g["kind"] for g in body["groups"]], ["loved"])
            self.assertEqual(body["groups"][0]["sections"][0]["ids"], [p1])
            self.assertEqual(self.req("GET", "/api/library/sections?view=nope")[0], 400)
            self.assertEqual(self.post("/api/items/details", {"ids": [p1]})[1]["items"][0]["likes"], 1)
            wall = {i["id"]: i["likes"] for i in self.req("GET", "/api/wall")[1]["items"]}
            self.assertEqual(wall[p1], 1)  # the wall's collages favour loved photos
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.store.likes.clear()
            self.store.like_times.clear()

    def test_guest_hearts_rate_limit(self):
        p = self.upload(name="spam-me.jpg")
        self.move([p], "approved")
        self.store.settings["guest_gallery"] = "all"
        old = app.LIKES_PER_MINUTE
        app.LIKES_PER_MINUTE = 3
        try:
            self.as_guest()
            codes = [self.req("POST", "/api/gallery/like", body=json.dumps({"id": p, "on": i % 2 == 0}).encode(),
                              headers={"Content-Type": "application/json", "X-Guest-Token": "R" * 24})[0] for i in range(5)]
            self.assertEqual(codes, [200, 200, 200, 429, 429])
        finally:
            app.LIKES_PER_MINUTE = old
            self.store.likes.clear()
            self.store.like_times.clear()

    # -- smart review (1.2)
    def test_preview_carries_measurements(self):
        jpeg = b"\xff\xd8" + os.urandom(3000) + b"\xff\xd9"
        soft = self.upload(name="soft.jpg")
        crisp = self.upload(name="crisp.jpg")
        hdrs = {"Content-Type": "image/jpeg", "X-Sharp": "12.5", "X-DHash": "f0f0f0f0f0f0f0f0", "X-Colors": "80" * 48}
        self.assertEqual(self.req("POST", "/api/thumbs/" + soft, body=jpeg, headers=hdrs)[0], 200)
        hdrs.update({"X-Sharp": "880", "X-DHash": "f0f0f0f0f0f0f0f1", "X-Colors": "82" * 48})  # the same shot
        self.assertEqual(self.req("POST", "/api/thumbs/" + crisp, body=jpeg, headers=hdrs)[0], 200)
        meta = self.store.items[soft]["meta"]
        self.assertEqual((meta["sharp"], meta["dhash"], meta["colors"]), (12.5, "f0f0f0f0f0f0f0f0", "80" * 48))
        with open(self.store.items[soft]["path"] + ".json", encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["dhash"], "f0f0f0f0f0f0f0f0")  # in the sidecar, so it survives
        body = self.req("GET", "/api/items?status=review")[1]
        by = {i["id"]: i for i in body["items"]}
        self.assertTrue(by[soft]["blurry"])
        self.assertFalse(by[crisp]["blurry"])
        self.assertIn({"ids": [crisp, soft], "best": crisp}, body["similar"])  # sharpest first
        # Garbage measurements are ignored; the preview is still saved.
        other = self.upload(name="other.jpg")
        bad = {"Content-Type": "image/jpeg", "X-Sharp": "lots", "X-DHash": "xyz", "X-Colors": "80"}
        self.assertEqual(self.req("POST", "/api/thumbs/" + other, body=jpeg, headers=bad)[0], 200)
        self.assertTrue(self.store.public(other, self.store.items[other])["thumb"])
        self.assertNotIn("dhash", self.store.items[other]["meta"])

    def test_old_previews_are_measured_later(self):
        jpeg = b"\xff\xd8" + os.urandom(3000) + b"\xff\xd9"
        old = self.upload(name="before-1.2.jpg")
        clip = self.upload(mp4_with_creation(dt.datetime(2026, 2, 3, tzinfo=dt.timezone.utc)), name="old-clip.mp4")
        for sha in (old, clip):
            self.assertEqual(self.req("POST", "/api/thumbs/" + sha, body=jpeg, headers={"Content-Type": "image/jpeg"})[0], 200)
        self.store.measure_leases.clear()
        todo = {i["id"]: i for i in self.store.thumbs_wanted(limit=100000)[0]}
        self.assertEqual(todo[old], {"id": old, "url": "/thumb/" + old, "kind": "photo", "measure": True})
        self.assertNotIn(clip, todo)  # videos aren't measured
        self.assertNotIn(old, {i["id"] for i in self.store.thumbs_wanted(limit=100000)[0]})  # leased
        good = {"sharp": 300, "dhash": "0123456789abcdef", "colors": "ab" * 48}
        for body in (dict(good, sharp="x"), dict(good, dhash="f" * 15), dict(good, sharp=True),
                     dict(good, colors="ab" * 47), {"sharp": 5, "dhash": "f" * 16}, {}):
            self.assertEqual(self.post("/api/quality/" + old, body)[0], 400, body)
        self.assertEqual(self.post("/api/quality/" + "e" * 64, good)[0], 404)
        self.assertEqual(self.post("/api/quality/" + clip, good)[0], 404)
        self.assertEqual(self.post("/api/quality/" + old, good)[0], 200)
        self.assertEqual(self.store.items[old]["meta"]["dhash"], "0123456789abcdef")
        failing = self.upload(name="cannot-open.jpg")
        self.req("POST", "/api/thumbs/" + failing, body=jpeg, headers={"Content-Type": "image/jpeg"})
        self.assertEqual(self.post("/api/quality/" + failing, {"failed": True})[0], 200)
        self.store.measure_leases.clear()
        todo = {i["id"] for i in self.store.thumbs_wanted(limit=100000)[0]}
        self.assertNotIn(old, todo)      # measured
        self.assertNotIn(failing, todo)  # not retried
        self.as_guest()
        self.assertEqual(self.post("/api/quality/" + old, good)[0], 404)

    def test_gallery_zip_has_only_that_events_photos(self):
        photos = [os.urandom(4000), os.urandom(4100)]
        ids = [self.upload(b, name="IMG_2025121%d_120000.jpg" % i, event="Zip Night") for i, b in enumerate(photos)]
        ids.append(self.upload(os.urandom(5000), name="clip.mp4", event="Zip Night"))
        self.move(ids, "approved")
        self.gallery_mode("all")
        self.as_guest()
        st, hdrs, data = self.raw("GET", "/g/zip?event=Zip%20Night")
        self.assertEqual(st, 200)
        self.assertEqual(hdrs["content-type"], "application/zip")
        self.assertIn("Zip Night.zip", app.unquote(hdrs["content-disposition"]))
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = zf.namelist()
            self.assertEqual(len(names), 2)  # the video is left out
            self.assertEqual(sorted(zf.read(n) for n in names), sorted(photos))
            self.assertTrue(all(n.endswith(".jpg") and "Zip-Night" not in n and "Zip Night" in n for n in names))
        self.assertEqual(self.req("GET", "/g/zip?event=Nobody")[0], 404)
        self.app["config"]["gallery_zip_max_mb"] = 0
        try:
            self.assertEqual(self.req("GET", "/g/zip?event=Zip%20Night")[0], 413)
        finally:
            self.app["config"]["gallery_zip_max_mb"] = 500

    def test_scripts_are_served_as_javascript(self):
        for path in ("/vendor/qrcode.js", "/thumbs.js"):
            st, hdrs, _ = self.raw("GET", path)
            self.assertEqual((st, hdrs["content-type"]), (200, "text/javascript; charset=utf-8"), path)

    # -- stage 5: setup, frames, wall settings
    def test_config_get_and_validation(self):
        st, body = self.req("GET", "/api/config")
        self.assertEqual(st, 200)
        self.assertFalse(body["first_run"])
        self.assertEqual(body["config"]["wifi_password"], "shubhobibaho")  # laptop only
        self.assertEqual(body["port"], self.port)
        bad = [{"wifi_password": "short"}, {"wifi_password": "x" * 64}, {"couple": "  "},
               {"events": ["A"] * 2}, {"events": ["E%d" % i for i in range(13)]}, {"events": "Haldi"},
               {"wifi_name": "x" * 33}, {"wall_photo_seconds": 2}, {"wall_photo_seconds": "8"},
               {"wall_collage_every": True}, {"wall_frame": "gold"}, {"port": 9000}, {"folder": "C:\\"}, {},
               {"wall_captions": "no"}, {"wall_captions": 0}]
        for payload in bad:
            st, body = self.post("/api/config", payload)
            self.assertEqual(st, 400, payload)
            self.assertTrue(body["errors"], payload)
        st, _ = self.req("POST", "/api/config", body=b'{"couple":"X"}', headers={"Content-Type": "text/plain"})
        self.assertEqual(st, 400)
        with open(self.cfg_path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["couple"], "Sneha & Subhadip")  # nothing was written

    def test_config_save_applies_live_and_keeps_other_keys(self):
        before = dict(self.app["config"])
        try:
            update = {"couple": "  Sneha & Subhadip  ", "events": ["Haldi", " Sangeet ", "Bibaho"],
                      "wifi_name": "SS-Wall", "wifi_password": "", "wall_frame": "polaroid",
                      "wall_collage_every": 4, "max_file_mb": 50}
            st, body = self.post("/api/config", update)
            self.assertEqual(st, 200, body)
            self.assertEqual(body["config"]["events"], ["Haldi", "Sangeet", "Bibaho"])
            self.assertEqual(body["config"]["couple"], "Sneha & Subhadip")
            with open(self.cfg_path, encoding="utf-8") as fh:
                disk = json.load(fh)
            self.assertEqual((disk["wifi_name"], disk["wifi_password"], disk["wall_frame"]), ("SS-Wall", "", "polaroid"))
            self.assertEqual((disk["port"], disk["folder"], disk["hand_added"]), (8080, "ChhobighorData", "keep me"))
            self.assertEqual(self.req("GET", "/api/info")[1]["wifi_name"], "SS-Wall")
            st, wall = self.req("GET", "/api/wall")
            self.assertEqual((wall["frame"], wall["collage_every"]), ("polaroid", 4))
            self.assertEqual(self.store.max_bytes, 50 * 1048576)
            self.as_guest()
            self.assertEqual(self.post("/api/config", {"couple": "Hacked"})[0], 404)
            for path in ("/setup", "/api/config", "/frame.png"):
                self.assertEqual(self.req("GET", path)[0], 404, path)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.app["config"].clear()
            self.app["config"].update(before)
            self.store.max_bytes = before["max_file_mb"] * 1048576

    def test_custom_frame_upload_and_fallback(self):
        png = b"\x89PNG\r\n\x1a\n" + os.urandom(2000)
        try:
            self.app["config"]["wall_frame"] = "custom"
            self.assertEqual(self.req("GET", "/api/wall")[1]["frame"], "none")  # no PNG yet
            for ctype, body in (("image/jpeg", png), ("image/png", b"GIF89a" + os.urandom(50))):
                self.assertEqual(self.req("POST", "/api/frame", body=body, headers={"Content-Type": ctype})[0], 400)
            st, _ = self.req("POST", "/api/frame", body=png, headers={"Content-Type": "image/png"})
            self.assertEqual(st, 200)
            st, hdrs, data = self.raw("GET", "/frame.png")
            self.assertEqual((st, data, hdrs["content-type"]), (200, png, "image/png"))
            wall = self.req("GET", "/api/wall")[1]
            self.assertEqual(wall["frame"], "custom")
            self.assertGreater(wall["frame_version"], 0)
            self.assertTrue(self.req("GET", "/api/config")[1]["custom_frame"])
            self.assertEqual(self.post("/api/frame/remove", {})[0], 200)
            self.assertEqual(self.req("GET", "/frame.png")[0], 404)
            self.assertEqual(self.req("GET", "/api/wall")[1]["frame"], "none")
        finally:
            self.app["config"]["wall_frame"] = "none"

    def test_captions_switch_reaches_the_wall(self):
        self.assertTrue(self.req("GET", "/api/wall")[1]["captions"])  # on by default
        try:
            st, body = self.post("/api/config", {"wall_captions": False})
            self.assertEqual((st, body["config"]["wall_captions"]), (200, False))
            self.assertFalse(self.req("GET", "/api/wall")[1]["captions"])
            with open(self.cfg_path, encoding="utf-8") as fh:
                self.assertIs(json.load(fh)["wall_captions"], False)
        finally:
            self.app["config"]["wall_captions"] = True

    def test_guest_language_setting_reaches_phones(self):
        self.assertEqual(self.req("GET", "/api/info")[1]["language"], "en")  # English by default
        try:
            for bad in ("fr", "", "BN", None, 1):
                st, body = self.post("/api/config", {"guest_language": bad})
                self.assertEqual(st, 400, bad)
                self.assertTrue(body["errors"], bad)
            st, body = self.post("/api/config", {"guest_language": "bn"})
            self.assertEqual((st, body["config"]["guest_language"]), (200, "bn"))
            with open(self.cfg_path, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["guest_language"], "bn")
            self.as_guest()
            self.assertEqual(self.req("GET", "/api/info")[1]["language"], "bn")  # live, no restart
            self.assertEqual(self.post("/api/config", {"guest_language": "hi"})[0], 404)  # guests can't change it
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.app["config"]["guest_language"] = "en"

    def test_guest_pages_load_the_language_script(self):
        self.as_guest()
        st, hdrs, js = self.raw("GET", "/i18n.js")
        self.assertEqual((st, hdrs["content-type"]), (200, "text/javascript; charset=utf-8"))
        self.assertIn("বাংলা".encode("utf-8"), js)
        self.assertIn("हिन्दी".encode("utf-8"), js)
        for page in ("/", "/gallery", "/welcome", "/mine", "/find"):  # /find: Find me, its own tab
            st, body = self.req("GET", page)
            self.assertEqual(st, 200, page)
            self.assertIn(b'<script src="/i18n.js"></script>', body, page)
            self.assertIn(b'<link rel="stylesheet" href="/brand.css">', body, page)
            # the shell (header, tabs, profile with the language, first-visit tour); the
            # welcome page, which phones open by themselves on joining, keeps its own buttons
            self.assertIn(b'id="langs"' if page == "/welcome" else b'<script src="/guest-ui.js"></script>', body, page)
        for path, ctype in (("/brand.css", "text/css; charset=utf-8"), ("/guest-ui.js", "text/javascript; charset=utf-8")):
            st, hdrs, _ = self.raw("GET", path)
            self.assertEqual((st, hdrs["content-type"]), (200, ctype), path)
        for font in app.FONT_FILES:
            st, hdrs, data = self.raw("GET", "/vendor/fonts/" + font)
            self.assertEqual((st, hdrs["content-type"], data[:4]), (200, "font/woff2", b"wOF2"), font)
            self.assertIn("max-age", hdrs["cache-control"])
        self.assertEqual(self.raw("GET", "/vendor/fonts/OFL-galada.txt")[0], 404)
        self.assertIn(b"Who\xe2\x80\x99s sending?", self.req("GET", "/")[1])  # English stays in the HTML

    def test_gallery_date_and_look(self):
        for bad in ({"event_date": "2026-13-01"}, {"event_date": "14/12/2026"}, {"event_date": "1999-12-14"},
                    {"event_date": 20261214}, {"event_date": None}, {"gallery_theme": "neon"}, {"gallery_theme": ""}):
            self.assertEqual(self.post("/api/config", bad)[0], 400, bad)
        st, g = self.req("GET", "/api/gallery")
        self.assertEqual((g["date"], g["theme"]), ("", "ivory"))  # defaults
        try:
            st, body = self.post("/api/config", {"event_date": "2026-12-14", "gallery_theme": "dark"})
            self.assertEqual(st, 200, body)
            self.as_guest()
            for mode in ("off", "all"):
                self.store.settings["guest_gallery"] = mode
                st, g = self.req("GET", "/api/gallery")
                self.assertEqual((g["date"], g["theme"]), ("2026-12-14", "dark"), mode)
            self.assertEqual(self.post("/api/config", {"event_date": ""})[0], 404)  # guests can't change it
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.app["config"].update(event_date="", gallery_theme="ivory")

    def test_album_pick_target(self):
        st, body = self.req("GET", "/api/library/sections")
        self.assertEqual(body["album_target"], 0)  # no target by default
        for bad in (-1, 1001, "40", True, None, 4.5):
            self.assertEqual(self.post("/api/config", {"album_target": bad})[0], 400, bad)
        try:
            st, body = self.post("/api/config", {"album_target": 40})
            self.assertEqual((st, body["config"]["album_target"]), (200, 40))
            with open(self.cfg_path, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["album_target"], 40)
            st, body = self.req("GET", "/api/library/sections")
            self.assertEqual(body["album_target"], 40)
            self.assertIn("favourites", body)  # what the Library counts against it
        finally:
            self.app["config"]["album_target"] = 0

    def test_gallery_cover(self):
        photo = self.upload(b"\xff\xd8" + os.urandom(6000), name="cover-me.jpg")
        video = self.upload(mp4_with_creation(dt.datetime(2026, 1, 2, tzinfo=dt.timezone.utc)), name="clip.mp4")
        waiting = self.upload(b"\xff\xd8" + os.urandom(5000), name="not-yet.jpg")
        self.move([photo, video], "approved")
        jpeg = b"\xff\xd8" + os.urandom(3000) + b"\xff\xd9"

        def set_cover(sha, body=jpeg, ctype="image/jpeg"):
            return self.req("POST", "/api/gallery/cover", body=body,
                            headers={"Content-Type": ctype, "X-Item-Id": sha})
        try:
            self.assertEqual(set_cover(photo, ctype="image/png")[0], 400)
            self.assertEqual(set_cover(photo, body=b"GIF89a" + os.urandom(100))[0], 400)
            self.assertEqual(set_cover("nope")[0], 400)
            self.assertEqual(set_cover("0" * 64)[0], 404)
            self.assertEqual(set_cover(video)[0], 409)    # a photo, not a video
            self.assertEqual(set_cover(waiting)[0], 409)  # only approved photos
            st, body = set_cover(photo)
            self.assertEqual((st, body["settings"]["gallery_cover"]), (200, photo))
            with open(os.path.join(self.tmp, "settings.json"), encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["gallery_cover"], photo)  # survives a restart
            self.assertTrue(self.req("GET", "/api/library/sections")[1]["cover_ok"])

            self.as_guest()
            self.assertEqual(set_cover(photo)[0], 404)  # guests can't set it
            self.assertNotIn("cover", self.req("GET", "/api/gallery")[1])  # gallery closed: no cover
            self.assertEqual(self.req("GET", "/g/cover.jpg")[0], 404)
            self.store.settings["guest_gallery"] = "all"
            g = self.req("GET", "/api/gallery")[1]
            self.assertTrue(g["cover"].startswith("/g/cover.jpg?v="), g["cover"])
            st, hdrs, data = self.raw("GET", "/g/cover.jpg")
            self.assertEqual((st, data, hdrs["cache-control"]), (200, jpeg, "no-store"))

            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.move([photo], "review")  # taken off the wall: the cover goes with it
            self.assertFalse(self.req("GET", "/api/library/sections")[1]["cover_ok"])
            self.as_guest()
            self.assertEqual(self.req("GET", "/api/gallery")[1]["cover"], "")
            self.assertEqual(self.req("GET", "/g/cover.jpg")[0], 404)
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.move([photo], "approved")
            self.assertEqual(self.req("GET", "/g/cover.jpg")[0], 200)  # back on the wall, back as cover

            st, body = self.post("/api/gallery/cover/remove", {})
            self.assertEqual((st, body["settings"]["gallery_cover"]), (200, ""))
            self.assertEqual(self.req("GET", "/g/cover.jpg")[0], 404)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "cover.jpg")))
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.store.clear_cover()

    def test_print_cards_page_is_laptop_only(self):
        st, body = self.req("GET", "/print")
        self.assertEqual(st, 200)
        self.assertIn(b"<title>Print cards", body)
        for src in (b"/i18n.js", b"/vendor/qrcode.js", b"/ui.js"):
            self.assertIn(b'<script src="' + src + b'"></script>', body)
        self.assertIn(b"@page{size:A4", body)
        self.as_guest()
        self.assertEqual(self.req("GET", "/print")[0], 404)  # it carries the Wi-Fi password

    def test_album_never_invents_a_guest_name(self):
        sha = self.upload(os.urandom(3000), name="nameless.jpg", guest="")
        st, res = self.post("/api/export", {"ids": [sha], "name": "Nameless"})
        with open(os.path.join(self.tmp, "albums", res["name"], "index.html"), encoding="utf-8") as fh:
            page = fh.read()
        self.assertNotIn("A guest", page)
        self.assertNotIn("<b></b>", page)
        self.assertIn("Haldi", page)

    def test_validate_config_unit(self):
        clean, errors = app.validate_config({"events": [], "wifi_password": "12345678", "wall_collage_every": 0})
        self.assertEqual((clean, errors), ({"events": [], "wifi_password": "12345678", "wall_collage_every": 0}, []))
        self.assertTrue(app.validate_config({"events": ["Haldi", "haldi"]})[1])  # case-insensitive duplicate
        self.assertTrue(app.validate_config({"wifi_name": "é" * 17})[1])  # 34 bytes in UTF-8
        self.assertTrue(app.validate_config(["not", "a", "dict"])[1])

    # -- laptop import
    def test_upload_reports_item_id(self):
        blob = os.urandom(7000)
        res = self.send_all("idreport-0001", blob, name="id.jpg")
        self.assertEqual((res["status"], res["id"]), ("done", hashlib.sha256(blob).hexdigest()))
        res = self.send_all("idreport-0002", blob, name="id-again.jpg")
        self.assertEqual((res["status"], res["id"]), ("duplicate", hashlib.sha256(blob).hexdigest()))

    def test_laptop_import_is_marked_and_may_exceed_guest_limit(self):
        limit = self.store.max_bytes
        self.store.max_bytes = 1048576  # guests: 1 MB for this test
        try:
            blob = os.urandom(2 * 1048576 + 5)
            st, body = self.chunk("guestbig-0001", 0, len(blob), blob[:1024], name="big.mp4")
            self.assertEqual(st, 400)  # a guest is held to the limit
            res = self.send_all("import-big-01", blob, name="DSC_0001.mp4", guest="Photographer",
                                event="Bibaho", imported=True)
            self.assertEqual(res["status"], "done")
            meta = self.store.items[res["id"]]["meta"]
            self.assertEqual((meta["source"], meta["device"], meta["guest"], meta["event"]),
                             ("import", "Imported on the laptop", "Photographer", "Bibaho"))
            self.assertEqual(meta["status"], "review")
            st, body = self.move([res["id"]], "approved")  # what the Import screen does next
            self.assertEqual(body["moved"], [res["id"]])
            self.assertEqual(os.path.basename(os.path.dirname(self.store.path_of(res["id"]))), "Bibaho")
        finally:
            self.store.max_bytes = limit

    def test_phone_cannot_claim_to_be_an_import(self):
        limit = self.store.max_bytes
        self.store.max_bytes = 1048576
        try:
            self.as_guest()
            blob = os.urandom(2 * 1048576)
            st, body = self.chunk("fakeimport-01", 0, len(blob), blob[:1024], name="big.mp4", imported=True)
            self.assertEqual(st, 400)
            res = self.send_all("fakeimport-02", os.urandom(3000), name="small.jpg", imported=True)
            meta = self.store.items[res["id"]]["meta"]
            self.assertEqual(meta["source"], "guest")
            self.assertTrue(meta["device"].startswith("Android"))
            self.assertEqual(self.req("GET", "/import")[0], 404)
        finally:
            self.store.max_bytes = limit

    def test_import_page_served_on_laptop(self):
        st, body = self.req("GET", "/import")
        self.assertEqual(st, 200)
        self.assertIn(b"<title>Import", body)

    # -- offline Wi-Fi and auto-open (captive portal)
    def test_phone_check_redirects_until_the_page_is_seen(self):
        self.app["welcomed"].clear()
        self.as_guest()
        st, hdrs, body = self.raw("GET", "/generate_204", headers={"Host": "connectivitycheck.gstatic.com"})
        self.assertEqual(st, 302)
        self.assertEqual(hdrs["location"], "http://127.0.0.1:%d/welcome" % self.port)
        self.assertIn("no-store", hdrs["cache-control"])
        st, hdrs, body = self.raw("GET", "/hotspot-detect.html", headers={"Host": "captive.apple.com"})
        self.assertEqual(st, 302)
        st, page = self.req("GET", "/welcome")
        self.assertEqual(st, 200)
        self.assertIn(b"<title>Welcome", page)
        st, hdrs, body = self.raw("GET", "/generate_204", headers={"Host": "connectivitycheck.gstatic.com"})
        self.assertEqual(st, 302)  # the welcome page alone doesn't count
        self.req("GET", "/")  # the guest opened the send page
        st, hdrs, body = self.raw("GET", "/generate_204", headers={"Host": "connectivitycheck.gstatic.com"})
        self.assertEqual((st, body), (204, b""))
        st, hdrs, body = self.raw("GET", "/hotspot-detect.html", headers={"Host": "captive.apple.com"})
        self.assertEqual((st, body), (200, app.APPLE_SUCCESS))
        st, hdrs, body = self.raw("HEAD", "/generate_204", headers={"Host": "clients3.google.com:80"})
        self.assertEqual(st, 204)

    def test_welcome_api_and_laptop_never_captive(self):
        self.app["welcomed"].clear()
        self.as_guest()
        st, body = self.post("/api/welcome", {})
        self.assertEqual((st, body["ok"]), (200, True))
        st, _, _ = self.raw("GET", "/success.txt", headers={"Host": "detectportal.firefox.com"})
        self.assertEqual(st, 200)
        app.Handler.is_laptop = REAL_IS_LAPTOP
        st, _, page = self.raw("GET", "/", headers={"Host": "captive.apple.com"})
        self.assertEqual(st, 200)
        self.assertIn(b"<title>Review", page)  # the laptop's own pages are never redirected

    def test_net_reports_auto_open_status(self):
        st, net = self.req("GET", "/api/net")
        self.assertIsNone(net["internet"])  # only computed for the Network check (?full=1)
        ao = net["auto_open"]
        self.assertEqual(ao["windows"], os.name == "nt")
        self.assertFalse(ao["port80"])  # the test server has no second listener
        self.assertIn("welcomed", ao)

    def test_autoopen_asks_windows_and_validates(self):
        calls = []
        real = self.app["elevate"]
        self.app["elevate"] = lambda on, ip: calls.append((on, ip))
        try:
            self.assertEqual(self.post("/api/autoopen", {"on": "yes"})[0], 400)
            st, body = self.post("/api/autoopen", {"on": True})
            if os.name != "nt":
                self.assertEqual(st, 400)
                self.assertEqual(calls, [])
            elif st == 200:
                self.assertEqual(calls, [(True, body["ip"])])
                self.assertEqual(self.post("/api/autoopen", {"on": False})[0], 200)
                self.assertEqual(calls[-1], (False, None))
            self.as_guest()
            self.assertEqual(self.post("/api/autoopen", {"on": True})[0], 404)
        finally:
            self.app["elevate"] = real

    # -- performance: ETags, startup index, wall payload
    def test_list_apis_answer_304_until_something_changes(self):
        for path in ("/api/items?status=review", "/api/library", "/api/wall", "/api/review"):
            st, hdrs, body = self.raw("GET", path)
            self.assertEqual(st, 200, path)
            self.assertEqual(hdrs["cache-control"], "no-cache")
            tag = hdrs["etag"]
            st, hdrs2, body2 = self.raw("GET", path, headers={"If-None-Match": tag})
            self.assertEqual((st, body2, hdrs2["etag"]), (304, b"", tag), path)
        st, hdrs, _ = self.raw("GET", "/api/library")
        sha = self.upload()  # any change: new ETag, full answer again
        st, hdrs2, body = self.raw("GET", "/api/library", headers={"If-None-Match": hdrs["etag"]})
        self.assertEqual(st, 200)
        self.assertNotEqual(hdrs2["etag"], hdrs["etag"])
        st, hdrs3, _ = self.raw("GET", "/api/wall")
        self.move([sha], "approved")
        self.assertEqual(self.raw("GET", "/api/wall", headers={"If-None-Match": hdrs3["etag"]})[0], 200)
        st, hdrs4, _ = self.raw("GET", "/api/wall")
        try:
            self.post("/api/config", {"wall_photo_seconds": 9})  # settings changes count too
            self.assertEqual(self.raw("GET", "/api/wall", headers={"If-None-Match": hdrs4["etag"]})[0], 200)
        finally:
            self.app["config"]["wall_photo_seconds"] = 8
        self.as_guest()
        st, hdrs5, _ = self.raw("GET", "/api/gallery")
        self.assertEqual(self.raw("GET", "/api/gallery", headers={"If-None-Match": hdrs5["etag"]})[0], 304)

    def test_keep_alive_for_gets_and_close_after_posts(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            for path in ("/api/info", "/api/library", "/vendor/qrcode.js"):  # three requests, one connection
                c.request("GET", path)
                r = c.getresponse()
                r.read()
                self.assertEqual(r.status, 200, path)
                self.assertNotEqual((r.getheader("Connection") or "").lower(), "close", path)
            c.request("POST", "/api/welcome", body=b"{}", headers={"Content-Type": "application/json"})
            r = c.getresponse()
            r.read()
            self.assertEqual(r.getheader("Connection"), "close")
        finally:
            c.close()

    def test_wall_list_has_only_what_the_wall_uses(self):
        sha = self.upload()
        self.move([sha], "approved")
        item = [i for i in self.req("GET", "/api/wall")[1]["items"] if i["id"] == sha][0]
        self.assertEqual(set(item), set(app.WALL_FIELDS))
        self.assertNotIn("device", item)

    def test_startup_index_is_used_and_trusts_changed_sidecars(self):
        sha = self.upload()
        self.store.save_index()
        with open(self.store.index_path, encoding="utf-8") as fh:
            index = json.load(fh)
        rel = os.path.relpath(self.store.path_of(sha) + ".json", self.tmp)
        self.assertEqual(index["entries"][rel][2]["sha256"], sha)
        # Same size and time in the index -> the cached copy is used without opening the sidecar.
        index["entries"][rel][2] = dict(index["entries"][rel][2], guest="FROM-INDEX")
        with self.store.index_lock:  # keep the live server's 30 s autosave from rewriting it meanwhile
            with open(self.store.index_path, "w", encoding="utf-8") as fh:
                json.dump(index, fh)
            cached = app.Store(self.tmp, 1024, autosave=False)
        self.assertEqual(cached.items[sha]["meta"]["guest"], "FROM-INDEX")
        # Edit the sidecar on disk -> its size/time no longer match -> it is read again.
        path = self.store.path_of(sha) + ".json"
        with open(path, encoding="utf-8") as fh:
            meta = json.load(fh)
        meta["guest"] = "Edited by hand"
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh)
        fresh = app.Store(self.tmp, 1024, autosave=False)
        self.assertEqual(fresh.items[sha]["meta"]["guest"], "Edited by hand")
        self.assertEqual(len(fresh.items), len(self.store.items))
        # A broken index is ignored, not fatal.
        with open(self.store.index_path, "w", encoding="utf-8") as fh:
            fh.write("{not json")
        self.assertEqual(len(app.Store(self.tmp, 1024, autosave=False).items), len(self.store.items))

    # -- USB backup
    def wait_backup(self, bk, timeout=30):
        end = time.time() + timeout
        while bk.snapshot().get("running") and time.time() < end:
            time.sleep(0.05)
        return bk.snapshot()

    def test_backup_copies_then_only_changes(self):
        drive = tempfile.mkdtemp(prefix="chg-usb-")
        try:
            blob_a, blob_b = os.urandom(9000), os.urandom(9100)
            a, b = self.upload(blob_a, name="a.jpg"), self.upload(blob_b, name="b.jpg")
            self.move([a], "approved")
            bk = app.Backup(self.store)
            self.assertTrue(bk.start(drive, "Sneha & Subhadip"))
            st = self.wait_backup(bk)
            self.assertTrue(st["done"], st)
            self.assertEqual(st["copied"], len(self.store.items))
            dest = os.path.join(drive, "Chhobighor backup", app.folder_name("Sneha & Subhadip"))
            rel_a = os.path.relpath(self.store.path_of(a), self.tmp)
            rel_b = os.path.relpath(self.store.path_of(b), self.tmp)
            self.assertTrue(rel_a.startswith("library"))
            with open(os.path.join(dest, rel_a), "rb") as fh:
                self.assertEqual(fh.read(), blob_a)
            with open(os.path.join(dest, rel_b + ".json"), encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["sha256"], b)
            for name in ("README.txt", app.Backup.MANIFEST):
                self.assertTrue(os.path.exists(os.path.join(dest, name)), name)
            self.assertFalse([f for _, _, fs in os.walk(dest) for f in fs if f.endswith(".part")])
            self.assertEqual(bk.last["folder"], dest)

            self.assertTrue(bk.start(drive, "Sneha & Subhadip"))  # nothing new: nothing copied
            st = self.wait_backup(bk)
            self.assertEqual((st["done"], st["copied"], st["moved"]), (True, 0, 0))

            self.move([b], "approved")  # approved since: moved on the drive, not copied again
            self.post("/api/items/update", {"ids": [a], "favourite": True})
            bk.start(drive, "Sneha & Subhadip")
            st = self.wait_backup(bk)
            self.assertEqual((st["copied"], st["moved"]), (0, 1))
            new_b = os.path.relpath(self.store.path_of(b), self.tmp)
            self.assertTrue(os.path.exists(os.path.join(dest, new_b)))
            self.assertFalse(os.path.exists(os.path.join(dest, rel_b)))
            self.assertFalse(os.path.exists(os.path.join(dest, rel_b + ".json")))
            with open(os.path.join(dest, rel_a + ".json"), encoding="utf-8") as fh:
                self.assertTrue(json.load(fh)["favourite"])  # the changed note was rewritten
        finally:
            shutil.rmtree(drive, ignore_errors=True)

    def test_backup_refuses_when_the_drive_is_too_small(self):
        drive = tempfile.mkdtemp(prefix="chg-usb-")
        real = app.shutil.disk_usage
        app.shutil.disk_usage = lambda p: real(p)._replace(free=10)
        try:
            self.upload()
            bk = app.Backup(self.store)
            before = bk.last  # other tests may already have backed up this data folder
            bk.start(drive, "X")
            st = self.wait_backup(bk)
            self.assertFalse(st["done"])
            self.assertIn("Not enough space", st["error"])
            self.assertEqual(bk.last, before)  # a refused backup doesn't count as the last backup
            self.assertEqual(os.listdir(os.path.join(drive, "Chhobighor backup", "X")), [])
        finally:
            app.shutil.disk_usage = real
            shutil.rmtree(drive, ignore_errors=True)

    def test_backup_api_only_listed_drives(self):
        drive = tempfile.mkdtemp(prefix="chg-usb-")
        real_drives, real_backup = self.app["drives"], self.app["backup"]
        self.app["drives"] = lambda: [{"path": drive, "label": "TEST", "kind": "usb", "internal": False,
                                       "free": 10 ** 10, "total": 10 ** 10}]
        self.app["backup"] = app.Backup(self.store)
        try:
            st, body = self.req("GET", "/api/backup")
            self.assertEqual(body["drives"][0]["path"], drive)
            self.assertIn("pending", body)
            self.assertEqual(self.post("/api/backup/start", {"drive": "C:\\Windows"})[0], 400)
            self.assertEqual(self.post("/api/backup/start", {"drive": drive})[0], 200)
            st = self.wait_backup(self.app["backup"])
            self.assertTrue(st["done"], st)
            self.assertEqual(self.req("GET", "/api/backup")[1]["last"]["drive"], drive)
            self.as_guest()
            self.assertEqual(self.req("GET", "/api/backup")[0], 404)
            self.assertEqual(self.post("/api/backup/start", {"drive": drive})[0], 404)
        finally:
            self.app["drives"], self.app["backup"] = real_drives, real_backup
            shutil.rmtree(drive, ignore_errors=True)

    # -- configurable folders
    def test_data_folder_switch_creates_structure_and_refuses_bad_choices(self):
        base = tempfile.mkdtemp(prefix="chg-df-")
        new = os.path.join(base, "nested", "Wedding photos")  # missing, two levels deep
        orig_store, orig_backup = self.app["store"], self.app["backup"]
        try:
            st, body = self.post("/api/data-folder", {"folder": new})
            self.assertEqual(st, 200, body)
            self.assertEqual((body["changed"], body["items"]), (True, 0))
            for sub in ("library", "_review", os.path.join("_review", ".incoming"), "_rejected", ".thumbs"):
                self.assertTrue(os.path.isdir(os.path.join(new, sub)), sub)
            with open(self.cfg_path, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["folder"], os.path.abspath(new))
            self.assertEqual(self.req("GET", "/api/items?status=review")[1]["items"], [])
            sha = self.upload(os.urandom(4000))  # uploads now land in the new folder
            self.assertTrue(self.app["store"].path_of(sha).startswith(os.path.abspath(new)))
            self.assertEqual(self.post("/api/data-folder", {"folder": new})[1]["changed"], False)

            a_file = os.path.join(base, "note.txt")
            with open(a_file, "w") as fh:
                fh.write("x")
            bad = [os.path.splitdrive(base)[0] + os.sep if os.name == "nt" else "/", a_file, ""]
            if os.environ.get("SystemRoot"):
                bad.append(os.path.join(os.environ["SystemRoot"], "Photos"))
            for folder in bad:
                st, body = self.post("/api/data-folder", {"folder": folder})
                self.assertEqual(st, 400, folder)
            self.app["config"]["backup_folder"] = os.path.join(base, "bk")
            self.assertEqual(self.post("/api/data-folder", {"folder": os.path.join(base, "bk", "inside")})[0], 400)
            self.app["config"]["backup_folder"] = ""
            self.app["backup"].state["running"] = True
            self.assertIn("backup is running", self.post("/api/data-folder", {"folder": base + "2"})[1]["error"])
            self.app["backup"].state["running"] = False
            self.as_guest()
            self.assertEqual(self.post("/api/data-folder", {"folder": base}).__getitem__(0), 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.app["store"], self.app["backup"] = orig_store, orig_backup
            self.app["config"]["folder"] = "ChhobighorData"
            self.app["config"]["backup_folder"] = ""
            with open(self.cfg_path, encoding="utf-8") as fh:
                disk = json.load(fh)
            disk["folder"] = "ChhobighorData"
            with open(self.cfg_path, "w", encoding="utf-8") as fh:
                json.dump(disk, fh)
            shutil.rmtree(base, ignore_errors=True)

    def test_backup_folder_setting_is_created_and_used_directly(self):
        base = tempfile.mkdtemp(prefix="chg-bf-")
        chosen = os.path.join(base, "USB", "Our backup")  # missing: created when saved
        real_backup = self.app["backup"]
        self.app["backup"] = app.Backup(self.store)
        try:
            st, body = self.post("/api/config", {"backup_folder": chosen})
            self.assertEqual(st, 200, body)
            self.assertEqual(body["config"]["backup_folder"], os.path.abspath(chosen))
            self.assertTrue(os.path.isdir(chosen))
            st, body = self.post("/api/config", {"backup_folder": os.path.join(self.tmp, "inside-data")})
            self.assertEqual(st, 400)
            self.assertIn("data folder", body["error"])
            info = self.req("GET", "/api/backup")[1]["folder"]
            self.assertEqual((info["path"], info["exists"]), (os.path.abspath(chosen), True))
            shutil.rmtree(chosen)  # deleted after saving: backing up creates it again
            sha = self.upload(os.urandom(3000))
            self.assertEqual(self.post("/api/backup/start", {"drive": os.path.abspath(chosen)})[0], 200)
            st = self.wait_backup(self.app["backup"])
            self.assertTrue(st["done"], st)
            rel = os.path.relpath(self.store.path_of(sha), self.tmp)
            self.assertTrue(os.path.exists(os.path.join(chosen, rel)))  # straight in: no "Chhobighor backup" level
            self.assertTrue(os.path.exists(os.path.join(chosen, "README.txt")))
            self.assertEqual(self.post("/api/config", {"backup_folder": ""})[1]["config"]["backup_folder"], "")
        finally:
            self.app["backup"] = real_backup
            self.app["config"]["backup_folder"] = ""
            shutil.rmtree(base, ignore_errors=True)

    def test_index_rebuilds_from_disk(self):
        sha = self.upload()
        self.move([sha], "approved")
        fresh = app.Store(self.tmp, 1024)
        self.assertEqual(fresh.items[sha]["meta"]["status"], "approved")
        self.assertEqual(fresh.counts(), self.store.counts())

    # -- music and sound on the wall
    def test_music_folder_lists_and_streams_songs(self):
        base = tempfile.mkdtemp(prefix="chg-music-")
        songs = os.path.join(base, "Wedding songs")  # missing: created when saved
        try:
            st, body = self.post("/api/config", {"music_folder": songs, "music_volume": 40, "wall_sound": True})
            self.assertEqual(st, 200, body)
            self.assertEqual(body["config"]["music_folder"], os.path.abspath(songs))
            self.assertTrue(os.path.isdir(songs))
            self.assertEqual(self.req("GET", "/api/music?fresh=1")[1]["tracks"], [])
            os.makedirs(os.path.join(songs, "Sangeet"))
            for rel, data in (("02_Second_song.mp3", b"ID3" + b"b" * 5000), ("01 First dance.m4a", b"a" * 3000),
                              (os.path.join("Sangeet", "Dance.ogg"), b"OggS" + b"c" * 100),
                              ("cover.jpg", b"x"), ("notes.txt", b"x"), (".hidden.mp3", b"x")):
                with open(os.path.join(songs, rel), "wb") as fh:
                    fh.write(data)
            tracks = self.req("GET", "/api/music?fresh=1")[1]["tracks"]
            self.assertEqual([t["title"] for t in tracks], ["01 First dance", "02 Second song", "Dance"])
            st, h, data = self.raw("GET", tracks[1]["url"], headers={"Range": "bytes=0-2"})
            self.assertEqual((st, data, h["content-type"]), (206, b"ID3", "audio/mpeg"))
            self.assertEqual(h["cache-control"], "no-store")
            self.assertEqual(self.raw("GET", "/music/0123456789abcdef")[0], 404)
            wall = self.req("GET", "/api/wall")[1]
            self.assertEqual((wall["sound"], wall["music_volume"], wall["music_folder"]), (True, 40, True))
            # a file is not a folder; a range or a bool where a number goes is refused
            st, body = self.post("/api/config", {"music_folder": os.path.join(songs, "notes.txt")})
            self.assertEqual(st, 400)
            self.assertIn("Music folder", body["error"])
            self.assertEqual(self.post("/api/config", {"music_volume": 101})[0], 400)
            self.assertEqual(self.post("/api/config", {"video_volume": True})[0], 400)
            self.assertEqual(self.post("/api/config", {"wall_sound": "yes"})[0], 400)
            self.as_guest()
            self.assertEqual(self.req("GET", "/api/music")[0], 404)
            self.assertEqual(self.raw("GET", tracks[0]["url"])[0], 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.post("/api/config", {"music_folder": "", "music_volume": 60})
            shutil.rmtree(base, ignore_errors=True)

    def test_video_sound_choice_reaches_the_wall(self):
        sha = self.upload(mp4_with_creation(dt.datetime(2026, 11, 1, 10, 0, tzinfo=dt.timezone.utc)), name="dance.mp4")
        self.move([sha], "approved")
        wall = {i["id"]: i for i in self.req("GET", "/api/wall")[1]["items"]}
        self.assertEqual(wall[sha]["audio"], "own")  # the video's own sound by default
        st, body = self.post("/api/items/update", {"ids": [sha], "audio": "music"})
        self.assertEqual((st, body["changed"]), (200, [sha]))
        self.assertEqual({i["id"]: i for i in self.req("GET", "/api/wall")[1]["items"]}[sha]["audio"], "music")
        with open(self.store.path_of(sha) + ".json", encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["audio"], "music")
        self.post("/api/items/update", {"ids": [sha], "audio": "own"})
        with open(self.store.path_of(sha) + ".json", encoding="utf-8") as fh:
            self.assertNotIn("audio", json.load(fh))
        self.assertEqual(self.post("/api/items/update", {"ids": [sha], "audio": "loud"})[0], 400)
        self.as_guest()
        self.assertEqual(self.post("/api/items/update", {"ids": [sha], "audio": "music"})[0], 404)

    # -- the Library loads its layout, then records on demand
    def test_library_sections_and_details(self):
        haldi = [self.upload(jpeg_with_exif("2026:11:20 10:%02d:00" % m), name="h%d.jpg" % m, guest="Riya", event="Haldi")
                 for m in (1, 5)]
        late = self.upload(jpeg_with_exif("2026:11:20 18:00:00"), name="late.jpg", guest="Amit", event="Haldi")
        bibaho = self.upload(jpeg_with_exif("2026:11:21 20:00:00"), name="b.jpg", guest="Riya", event="Bibaho")
        mine = haldi + [late, bibaho]
        self.move(mine, "approved")

        def sections(q=""):
            st, body = self.req("GET", "/api/library/sections?view=moments" + q)
            self.assertEqual(st, 200, body)
            return body

        body = sections()
        self.assertEqual(body["total"], self.store.counts()["approved"])
        for key in ("event_counts", "albums", "settings", "events", "counts", "favourites", "shown"):
            self.assertIn(key, body)
        ev = {g["title"]: g for g in body["groups"]}
        found = [s["ids"] for s in ev["Haldi"]["sections"] if set(s["ids"]) & set(mine)]
        self.assertIn(haldi, found)        # 10:01 and 10:05: one moment
        self.assertIn([late], found)       # 18:00: a new moment after the gap
        for g in body["groups"]:
            for s in g["sections"]:
                self.assertEqual(len(s["ids"]), len(s["sigs"]))
                self.assertNotIn("items", s)  # ids only: records come from /api/items/details

        only = sections("&event=Bibaho")
        self.assertEqual([g["title"] for g in only["groups"]], ["Bibaho"])
        self.assertIn(bibaho, [i for s in only["groups"][0]["sections"] for i in s["ids"]])

        sig_before = {i: s for g in body["groups"] for sec in g["sections"] for i, s in zip(sec["ids"], sec["sigs"])}
        self.post("/api/items/update", {"ids": [late], "favourite": True})
        after = sections()
        sig_after = {i: s for g in after["groups"] for sec in g["sections"] for i, s in zip(sec["ids"], sec["sigs"])}
        self.assertNotEqual(sig_before[late], sig_after[late])     # the starred one changes
        self.assertEqual(sig_before[haldi[0]], sig_after[haldi[0]])  # the others don't
        favs = sections("&fav=1")
        self.assertEqual({i for g in favs["groups"] for s in g["sections"] for i in s["ids"]} & set(mine), {late})

        guests = self.req("GET", "/api/library/sections?view=guests")[1]
        riya = [g for g in guests["groups"] if g["title"] == "Riya"][0]
        self.assertTrue(set(haldi + [bibaho]) <= set(riya["sections"][0]["ids"]))
        self.assertEqual(self.req("GET", "/api/library/sections?view=grid")[0], 400)

        st, h, _ = self.raw("GET", "/api/library/sections?view=moments")
        self.assertEqual(self.raw("GET", "/api/library/sections?view=moments", headers={"If-None-Match": h["etag"]})[0], 304)

        st, body = self.post("/api/items/details", {"ids": [bibaho, late, "0" * 64]})
        self.assertEqual(st, 200)
        self.assertEqual([i["id"] for i in body["items"]], [bibaho, late])
        self.assertEqual(body["items"][1]["favourite"], True)
        self.assertEqual(self.post("/api/items/details", {"ids": [late] * 301})[0], 400)
        self.assertEqual(self.post("/api/items/details", {"ids": "nope"})[0], 400)
        self.as_guest()
        self.assertEqual(self.req("GET", "/api/library/sections")[0], 404)
        self.assertEqual(self.post("/api/items/details", {"ids": [late]})[0], 404)

    # -- background folder import
    def wait_import(self, timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            st = self.req("GET", "/api/import/status")[1]
            if not st.get("running"):
                return st
            time.sleep(0.05)
        self.fail("import didn't finish")

    def test_folder_import_runs_in_background_and_skips_what_is_there(self):
        src = tempfile.mkdtemp(prefix="chg-card-")
        try:
            files = {os.path.join("DCIM", "haldi", "IMG_1.jpg"): jpeg_with_exif("2026:11:20 09:00:00"),
                     os.path.join("DCIM", "Misc", "IMG_2.JPG"): jpeg_with_exif("2026:11:20 09:30:00"),
                     os.path.join("DCIM", "Misc", "clip.mp4"): mp4_with_creation(dt.datetime(2026, 11, 20, 4, 0, tzinfo=dt.timezone.utc)),
                     os.path.join("DCIM", "notes.txt"): b"not a photo",
                     os.path.join("DCIM", ".hidden.jpg"): os.urandom(100),
                     os.path.join(".trash", "old.jpg"): os.urandom(100)}
            for rel, data in files.items():
                os.makedirs(os.path.dirname(os.path.join(src, rel)), exist_ok=True)
                with open(os.path.join(src, rel), "wb") as fh:
                    fh.write(data)
            before = {rel: hashlib.sha256(d).hexdigest() for rel, d in files.items()}
            st, body = self.post("/api/import/start", {"folder": src, "from": "Photographer", "event": "Bibaho",
                                                       "use_folders": True, "dest": "approved"})
            self.assertEqual(st, 200, body)
            done = self.wait_import()
            self.assertEqual((done["added"], done["duplicates"], done["failed"]), (3, 0, 0), done)
            self.assertEqual(done["skipped"], 2)  # notes.txt and .hidden.jpg (.trash isn't even looked in)
            self.assertTrue(done["done"])
            sha1 = before[os.path.join("DCIM", "haldi", "IMG_1.jpg")]
            meta = self.store.items[sha1]["meta"]
            self.assertEqual((meta["status"], meta["event"], meta["guest"], meta["source"]), ("approved", "Haldi", "Photographer", "import"))
            self.assertEqual(meta["taken_at"], "2026-11-20T09:00:00")
            self.assertTrue(self.store.path_of(sha1).startswith(os.path.join(self.store.library, "Haldi")))
            self.assertEqual(self.store.items[before[os.path.join("DCIM", "Misc", "IMG_2.JPG")]]["meta"]["event"], "Bibaho")
            for rel, digest in before.items():  # originals untouched
                with open(os.path.join(src, rel), "rb") as fh:
                    self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), digest)
            self.assertEqual(os.listdir(self.store.incoming), [n for n in os.listdir(self.store.incoming) if not n.startswith("import-")])

            # Again: nothing new is copied
            self.assertEqual(self.post("/api/import/start", {"folder": src, "dest": "review"})[0], 200)
            again = self.wait_import()
            self.assertEqual((again["added"], again["duplicates"]), (0, 3), again)

            # Refusals: missing folder, the data folder, a folder inside it, bad dest, phones
            self.assertEqual(self.post("/api/import/start", {"folder": os.path.join(src, "nope")})[0], 400)
            self.assertEqual(self.post("/api/import/start", {"folder": self.tmp})[0], 400)
            self.assertEqual(self.post("/api/import/start", {"folder": self.store.library})[0], 400)
            self.assertEqual(self.post("/api/import/start", {"folder": src, "dest": "wall"})[0], 400)
            self.assertEqual(self.post("/api/import/start", {})[0], 400)
            # no switching data folders mid-import
            self.app["importer"].state["running"] = True
            try:
                self.assertEqual(self.post("/api/import/start", {"folder": src})[0], 409)
                st, body = self.post("/api/data-folder", {"folder": src + "-other"})
                self.assertIn("import is running", body["error"])
            finally:
                self.app["importer"].state["running"] = False
            self.as_guest()
            self.assertEqual(self.post("/api/import/start", {"folder": src})[0], 404)
            self.assertEqual(self.req("GET", "/api/import/status")[0], 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            shutil.rmtree(src, ignore_errors=True)
            shutil.rmtree(src + "-other", ignore_errors=True)

    def test_folder_import_stop_mid_copy_leaves_nothing_half_done(self):
        src = tempfile.mkdtemp(prefix="chg-stop-")
        imp = self.app["importer"]
        real_add = self.store.add_file

        def press_stop_then_copy(path, info, stop=None):  # Stop pressed while the first file copies
            self.post("/api/import/stop", {})
            return real_add(path, info, stop)
        try:
            for i in range(5):
                with open(os.path.join(src, "IMG_%03d.jpg" % i), "wb") as fh:
                    fh.write(os.urandom(2000))
            self.store.add_file = press_stop_then_copy
            self.assertEqual(self.post("/api/import/start", {"folder": src})[0], 200)
            st = self.wait_import()
            self.assertEqual((st["stopped"], st["done"], st["added"], st["files"]), (True, False, 0, 0), st)
            self.assertFalse([n for n in os.listdir(self.store.incoming) if n.startswith("import-")])
            self.assertFalse(imp.running())
            self.assertIsInstance(self.req("GET", "/api/import/status?places=1")[1]["places"], list)
        finally:
            self.store.add_file = real_add
            shutil.rmtree(src, ignore_errors=True)

    # -- watch folder
    def wait_watch(self, pred, timeout=10):
        imp = self.app["importer"]
        end = time.time() + timeout
        while time.time() < end:
            s = imp.snapshot()
            if pred(s):
                return s
            time.sleep(0.02)
        self.fail("watch never got there: %r" % imp.snapshot())

    def look(self):
        """Make the watch look at its folder once, and wait for that look to end."""
        n = self.app["importer"].snapshot()["looks"]
        self.app["importer"].nudge()
        return self.wait_watch(lambda s: s["looks"] > n and s["phase"] == "watching")

    def stop_watch(self):
        imp = self.app["importer"]
        if imp.running():
            self.post("/api/import/stop", {})
            self.wait_watch(lambda s: not s["running"])
        imp.interval = imp.WATCH_SECONDS

    def test_watch_folder_copies_new_files_once_they_stop_changing(self):
        src = tempfile.mkdtemp(prefix="chg-tether-")
        imp = self.app["importer"]
        imp.interval = 3600  # the test says when to look
        try:
            old = jpeg_with_exif("2026:11:21 18:00:00")
            with open(os.path.join(src, "DSC_0001.JPG"), "wb") as fh:
                fh.write(old)
            self.assertEqual(self.post("/api/import/start", {"folder": src, "watch": "yes"})[0], 400)
            st, body = self.post("/api/import/start", {"folder": src, "from": "Studio Aalo", "event": "Bibaho",
                                                       "dest": "approved", "watch": True})
            self.assertEqual(st, 200, body)
            self.assertTrue(body["watch"])
            self.assertEqual(self.store.settings["watch"]["folder"], src)  # kept for a restart
            with open(self.store.settings_path, encoding="utf-8") as fh:
                self.assertEqual(json.load(fh)["watch"]["from"], "Studio Aalo")
            # The first look only notes the file; the next one, finding it unchanged, copies it.
            s = self.wait_watch(lambda s: s["looks"] >= 1 and s["phase"] == "watching")
            self.assertEqual((s["added"], s["waiting"], s["running"]), (0, 1, True), s)
            s = self.look()
            self.assertEqual((s["added"], s["waiting"], s["files"]), (1, 0, 1), s)
            meta = self.store.items[hashlib.sha256(old).hexdigest()]["meta"]
            self.assertEqual((meta["source"], meta["device"], meta["guest"], meta["event"], meta["status"]),
                             ("watch", "Watch folder on the laptop", "Studio Aalo", "Bibaho", "approved"))

            # A file still being written waits until two looks find it the same.
            new = jpeg_with_exif("2026:11:21 18:05:00") + os.urandom(5000)
            path = os.path.join(src, "DSC_0002.JPG")
            with open(path, "wb") as fh:
                fh.write(new[:3000])
            self.assertEqual((self.look()["waiting"], imp.snapshot()["added"]), (1, 1))
            with open(path, "ab") as fh:
                fh.write(new[3000:])
            self.assertEqual((self.look()["waiting"], imp.snapshot()["added"]), (1, 1))  # it changed
            s = self.look()
            self.assertEqual((s["added"], s["waiting"]), (2, 0), s)
            self.assertIn(hashlib.sha256(new).hexdigest(), self.store.items)  # the whole file
            self.assertEqual(self.look()["files"], 2)  # nothing is looked at twice

            # Already in the app: counted, not copied
            shutil.copy(path, os.path.join(src, "copy.jpg"))
            self.look()
            s = self.look()
            self.assertEqual((s["added"], s["duplicates"]), (2, 1), s)

            # The card is pulled out, then put back with a new photo on it.
            os.rename(src, src + "-away")
            s = self.look()
            self.assertTrue(s["missing"] and s["running"], s)
            os.rename(src + "-away", src)
            third = jpeg_with_exif("2026:11:21 18:09:00") + b"3"
            with open(os.path.join(src, "DSC_0003.JPG"), "wb") as fh:
                fh.write(third)
            self.look()
            s = self.look()
            self.assertEqual((s["added"], s["missing"], s["failed"]), (3, False, 0), s)

            # Stop: it is forgotten, so a restart doesn't bring it back.
            self.stop_watch()
            s = imp.snapshot()
            self.assertEqual((s["running"], s["stopped"]), (False, True))
            self.assertNotIn("watch", self.store.settings)
            with open(self.store.settings_path, encoding="utf-8") as fh:
                self.assertNotIn("watch", json.load(fh))
        finally:
            self.stop_watch()
            shutil.rmtree(src, ignore_errors=True)
            shutil.rmtree(src + "-away", ignore_errors=True)

    def test_watch_folder_resumes_after_a_restart(self):
        imp = self.app["importer"]
        imp.interval = 3600
        gone = os.path.join(tempfile.gettempdir(), "chg-not-plugged-in-%d" % os.getpid())
        other = tempfile.mkdtemp(prefix="chg-settings-")
        try:
            # Saved settings are read back, and junk is ignored.
            with open(os.path.join(other, "settings.json"), "w", encoding="utf-8") as fh:
                json.dump({"watch": {"folder": gone, "from": "Studio", "event": "", "use_folders": True,
                                     "dest": "review"}}, fh)
            self.assertEqual(app.Store(other, 1024, autosave=False).settings["watch"]["from"], "Studio")
            with open(os.path.join(other, "settings.json"), "w", encoding="utf-8") as fh:
                json.dump({"watch": {"folder": gone, "dest": "wall"}}, fh)
            self.assertNotIn("watch", app.Store(other, 1024, autosave=False).settings)

            # A watch on a drive that isn't plugged in yet still resumes, and waits for it.
            self.store.set_watch({"folder": gone, "from": "Studio", "event": "", "use_folders": True, "dest": "review"})
            self.assertIsNone(app.resume_watch(self.app))
            s = self.wait_watch(lambda s: s["looks"] >= 1)
            self.assertEqual((s["running"], s["watch"], s["missing"], s["from"]), (True, True, True, "Studio"), s)
            self.stop_watch()
            self.assertNotIn("watch", self.store.settings)
            self.assertIsNone(app.resume_watch(self.app))  # nothing to resume
            self.assertFalse(imp.running())

            # One that can't run any more (now inside the data folder) is dropped.
            self.store.set_watch({"folder": self.store.library, "from": "", "event": "", "use_folders": True,
                                  "dest": "review"})
            self.assertIn("data folder", app.resume_watch(self.app))
            self.assertNotIn("watch", self.store.settings)
        finally:
            self.stop_watch()
            self.store.set_watch(None)
            shutil.rmtree(other, ignore_errors=True)

    # -- camera FTP receiver
    def ftp_on(self, **extra):
        self.app["config"].update(dict(ftp_enabled=True, ftp_port=0, ftp_user="camera", ftp_password="pa55word",
                                       ftp_from="Studio Aalo", ftp_event="Bibaho", ftp_dest="approved"), **extra)
        self.app["ftp"].apply()
        self.assertTrue(self.app["ftp"].snapshot()["running"])
        return self.app["ftp"].port

    def ftp_off(self):
        self.app["config"].update(ftp_enabled=False, ftp_port=2121, ftp_password="", ftp_from="", ftp_event="",
                                  ftp_dest="approved")
        self.app["ftp"].apply()
        self.app["ftp"].fails.clear()

    def camera(self, port, pasv=True):
        f = ftplib.FTP()
        f.connect("127.0.0.1", port, timeout=10)
        f.login("camera", "pa55word")
        f.set_pasv(pasv)
        return f

    def ftp_quiet(self):
        end = time.time() + 10
        while self.app["ftp"].snapshot()["clients"] and time.time() < end:
            time.sleep(0.02)

    def test_camera_ftp_sends_photos_into_the_app(self):
        rc = self.app["ftp"]
        try:
            port = self.ftp_on()
            before = dict(rc.stats)
            f = self.camera(port)
            self.assertEqual(f.pwd(), "/")
            f.mkd("DCIM")
            f.cwd("/DCIM/Haldi")  # a folder named after an event files photos there
            one = jpeg_with_exif("2026:11:22 19:00:00") + b"ftp-1"
            self.assertTrue(f.storbinary("STOR IMG_0001.JPG", io.BytesIO(one)).startswith("226"))
            meta = self.store.items[hashlib.sha256(one).hexdigest()]["meta"]
            self.assertEqual((meta["source"], meta["device"], meta["guest"], meta["event"], meta["status"]),
                             ("ftp", "Camera over Wi-Fi (FTP)", "Studio Aalo", "Haldi", "approved"))
            self.assertEqual(meta["taken_at"], "2026-11-22T19:00:00")
            self.assertEqual(f.size("IMG_0001.JPG"), len(one))
            self.assertIn("Already here", f.storbinary("STOR again.jpg", io.BytesIO(one)))

            f.cwd("..")
            self.assertEqual(f.pwd(), "/DCIM")
            two = jpeg_with_exif("2026:11:22 19:01:00") + b"ftp-2"
            f.storbinary("STOR IMG_0002.JPG", io.BytesIO(two))
            self.assertEqual(self.store.items[hashlib.sha256(two).hexdigest()]["meta"]["event"], "Bibaho")  # the default

            # Sent under a temporary name, then renamed: added at the rename.
            three = jpeg_with_exif("2026:11:22 19:02:00") + b"ftp-3"
            f.storbinary("STOR .upload.tmp", io.BytesIO(three))
            self.assertNotIn(hashlib.sha256(three).hexdigest(), self.store.items)
            self.assertTrue(f.rename(".upload.tmp", "DSC_0003.JPG").startswith("250"))
            self.assertIn(hashlib.sha256(three).hexdigest(), self.store.items)

            f.storbinary("STOR DSC_0004.CR3", io.BytesIO(os.urandom(3000)))  # RAW: received, never added
            f.set_pasv(False)  # active mode: the receiver connects back to the camera
            four = jpeg_with_exif("2026:11:22 19:03:00") + b"ftp-4"
            f.storbinary("STOR DSC_0005.JPG", io.BytesIO(four))
            self.assertIn(hashlib.sha256(four).hexdigest(), self.store.items)
            f.set_pasv(True)

            # Upload only: nothing to list, read or delete.
            self.assertEqual(f.nlst(), [])
            with self.assertRaises(ftplib.error_perm):
                f.retrbinary("RETR IMG_0001.JPG", lambda b: None)
            with self.assertRaises(ftplib.error_perm):
                f.delete("/DCIM/Haldi/IMG_0001.JPG")
            with self.assertRaises(ftplib.error_perm):
                f.sendcmd("PORT 10,0,0,9,7,208")  # never connects anywhere but the camera
            f.quit()
            self.ftp_quiet()
            st = rc.snapshot()
            self.assertEqual((st["added"] - before["added"], st["duplicates"] - before["duplicates"],
                              st["skipped"] - before["skipped"], st["failed"] - before["failed"]), (4, 1, 1, 0), st)
            self.assertEqual(st["last_name"], "DSC_0005.JPG")
            self.assertFalse([n for n in os.listdir(self.store.incoming) if n.startswith("ftp-")])  # the RAW is gone too

            # Nothing before logging in
            g = ftplib.FTP()
            g.connect("127.0.0.1", port, timeout=10)
            with self.assertRaises(ftplib.error_perm):
                g.sendcmd("STOR x.jpg")
            g.close()
        finally:
            self.ftp_off()

    def test_camera_ftp_drops_cut_off_files_and_locks_out_guessers(self):
        rc = self.app["ftp"]
        try:
            port = self.ftp_on(ftp_dest="review")
            failed = rc.stats["failed"]
            items = len(self.store.items)
            f = self.camera(port)
            conn = f.transfercmd("STOR cut.jpg")
            conn.sendall(b"\xff\xd8" + os.urandom(5000))
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            conn.close()  # reset, as when the camera's Wi-Fi drops mid-photo
            with self.assertRaises(ftplib.error_temp):
                f.voidresp()
            self.assertEqual((rc.stats["failed"] - failed, len(self.store.items)), (1, items))
            self.assertFalse([n for n in os.listdir(self.store.incoming) if n.startswith("ftp-")])
            ok = jpeg_with_exif("2026:11:22 20:00:00") + b"after"
            f.storbinary("STOR cut.jpg", io.BytesIO(ok))  # sent again: fine
            self.assertEqual(self.store.items[hashlib.sha256(ok).hexdigest()]["meta"]["status"], "review")
            f.quit()

            for i in range(app.FTP_LOGIN_TRIES):
                g = ftplib.FTP()
                g.connect("127.0.0.1", port, timeout=10)
                with self.assertRaises(ftplib.error_temp if i == app.FTP_LOGIN_TRIES - 1 else ftplib.error_perm):
                    g.login("camera", "guess%d" % i)
                g.close()
            g = ftplib.FTP()
            with self.assertRaises(ftplib.error_temp):  # locked out, even with the right password
                g.connect("127.0.0.1", port, timeout=10)
            g.close()
            rc.fails.clear()
            self.camera(port).quit()
        finally:
            self.ftp_off()
        with self.assertRaises(OSError):  # switched off: nothing listens
            socket.create_connection(("127.0.0.1", port), timeout=2).close()

    def test_camera_ftp_settings(self):
        try:
            st, body = self.post("/api/config", {"ftp_enabled": True, "ftp_port": 18921, "ftp_from": " Studio Aalo "})
            self.assertEqual(st, 200, body)
            cfg = body["config"]
            self.assertRegex(cfg["ftp_password"], r"^[a-z0-9]{8}$")  # made up on switching on
            self.assertEqual((cfg["ftp_user"], cfg["ftp_from"], cfg["ftp_dest"]), ("camera", "Studio Aalo", "approved"))
            st, info = self.req("GET", "/api/ftp")
            self.assertEqual((info["running"], info["port"], info["passive_ports"]), (True, 18921, [2122, 2141]), info)
            self.assertIsInstance(info["addresses"], list)
            f = ftplib.FTP()
            f.connect("127.0.0.1", 18921, timeout=10)
            f.login("camera", cfg["ftp_password"])
            f.quit()
            for bad in ({"ftp_port": self.port}, {"ftp_port": 80}, {"ftp_port": 99}, {"ftp_password": "short"},
                        {"ftp_password": "has space"}, {"ftp_user": "bad user"}, {"ftp_dest": "wall"},
                        {"ftp_enabled": "yes"}, {"ftp_from": "x" * 41}):
                self.assertEqual(self.post("/api/config", bad)[0], 400, bad)
            self.assertEqual(self.post("/api/config", {"ftp_enabled": False})[0], 200)
            self.assertFalse(self.req("GET", "/api/ftp")[1]["running"])
            self.as_guest()
            self.assertEqual(self.req("GET", "/api/ftp")[0], 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.ftp_off()

    # -- "Find me"
    def test_find_me_flow(self):
        cfg, store = self.app["config"], self.store
        tok, other, third = "findme-phone-a-0123456789", "findme-phone-b-0123456789", "findme-phone-c-0123456789"
        as_phone = {"X-Guest-Token": tok}
        anna = face_vec(11)

        def guest_get(path, token=tok, headers=None):
            return self.req("GET", path, headers=dict({"X-Guest-Token": token}, **(headers or {})))

        def guest_post(path, payload, token=tok):
            return self.req("POST", path, body=json.dumps(payload).encode(),
                            headers={"Content-Type": "application/json", "X-Guest-Token": token})

        def selfie(token=tok, angle="front", data=None, raw=False):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request("POST", "/api/selfie", body=data or (b"\xff\xd8" + os.urandom(3000)),
                      headers={"Content-Type": "image/jpeg", "X-Guest-Token": token, "X-Selfie-Angle": angle})
            r = c.getresponse()
            body = json.loads(r.read() or b"{}")
            c.close()
            return (r.status, body, r.getheader("Retry-After")) if raw else (r.status, body)

        handed = []  # selfies the laptop page was given (leased), answered in that order

        def laptop_reads(vec=None, **extra):  # the laptop page reads the oldest waiting selfie
            if not handed:
                work = self.req("GET", "/api/faces/missing")[1]["items"]
                handed.extend(w for w in work if "selfie" in w)
            self.assertTrue(handed)
            sel = [handed.pop(0)]
            self.assertEqual(self.req("GET", sel[0]["url"])[0], 200)
            body = dict({"d": packed(vec), "faces": 1, "ratio": 0.4, "second": 0}, **extra) if vec else {"failed": True}
            st, res = self.post("/api/selfie/" + sel[0]["selfie"], body)
            self.assertEqual(st, 200, res)
            self.assertFalse(os.path.exists(os.path.join(store.root, ".selfies", sel[0]["selfie"] + ".jpg")))
            return res["verdict"]

        def find(token=tok):
            return guest_get("/api/mine", token)[1]["find"]

        def found(token=tok):
            return [f["id"] for f in find(token).get("found", [])]

        def mine_tag(tag=None):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            c.request("GET", "/api/mine", headers=dict({"X-Guest-Token": tok}, **({"If-None-Match": tag} if tag else {})))
            r = c.getresponse()
            r.read()
            c.close()
            return r.status, r.getheader("ETag")

        box = [0.1, 0.2, 0.1, 0.15]
        try:
            # Off: nothing to do, nothing for guests
            self.assertTrue(self.req("GET", "/api/faces/missing")[1]["off"])
            self.as_guest()
            self.assertEqual(selfie()[0], 404)
            self.assertFalse(guest_get("/api/info")[1]["find_me"])
            app.Handler.is_laptop = REAL_IS_LAPTOP
            cfg.update(face_search=True, face_match=45)

            p1, p2, p3 = (self.upload(jpeg_with_exif("2026:11:22 18:0%d:00" % i) + os.urandom(64), name="f%d.jpg" % i)
                          for i in (1, 2, 3))
            self.move([p1, p2], "approved")
            work = self.req("GET", "/api/faces/missing")[1]
            self.assertFalse(work["off"])
            self.assertTrue(all(w["url"] == "/media/" + w["id"] for w in work["items"]))
            shown = {w["id"] for w in work["items"]}
            again = {w["id"] for w in self.req("GET", "/api/faces/missing")[1]["items"]}
            self.assertFalse(shown & again)  # leased to the first page
            self.assertEqual(self.post("/api/faces/" + p1, {"faces": [{"b": box, "d": packed(face_vec(11, 0.004, anna))}]})[0], 200)
            self.assertEqual(self.post("/api/faces/" + p2, {"faces": [{"b": box, "d": packed(face_vec(99))}]})[0], 200)
            self.assertEqual(self.post("/api/faces/" + p3, {"faces": [{"b": box, "d": packed(face_vec(11, 0.006, anna))},
                                                                      {"b": box, "d": packed(face_vec(5))}]})[0], 200)
            for bad in ({"faces": [{"b": [0, 0, 2, 1], "d": packed(anna)}]}, {"faces": [{"b": box, "d": "AAAA"}]},
                        {"faces": "x"}, {}, {"faces": [{"b": box, "d": packed(anna)}] * 61}):
                self.assertEqual(self.post("/api/faces/" + p1, bad)[0], 400, bad)
            self.assertEqual(self.post("/api/faces/" + "0" * 64, {"faces": []})[0], 404)
            st = self.req("GET", "/api/faces/status")[1]
            self.assertEqual((st["read"] >= 3, st["faces"] >= 4, st["on"]), (True, True, True), st)

            # Three guided selfies; the laptop reads the queue oldest first, and says how each went.
            self.as_guest()
            self.assertTrue(guest_get("/api/info")[1]["find_me"])
            self.assertEqual(find(), {"on": True, "state": "none", "angles": {"front": "", "left": "", "right": ""},
                                      "selfies": 0, "ahead": 0, "found": []})
            self.assertEqual(self.req("POST", "/api/selfie", body=b"\xff\xd8xx", headers={"Content-Type": "image/jpeg"})[0], 400)
            self.assertEqual(selfie(data=b"GIF89a....")[0], 400)
            self.assertEqual(selfie(angle="up")[0], 400)
            self.assertEqual(selfie()[1]["state"], "waiting")
            self.assertEqual(selfie(token=other)[0], 200)  # another guest, queued behind
            selfie(angle="left")
            selfie(angle="right")
            mine = find()
            self.assertEqual((mine["state"], mine["angles"], mine["ahead"]),
                             ("waiting", {"front": "waiting", "left": "waiting", "right": "waiting"}, 0))
            self.assertEqual(find(other)["ahead"], 1)  # one selfie before theirs
            self.assertEqual(self.req("GET", "/api/faces/missing")[0], 404)
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.assertEqual(laptop_reads(anna), "ok")                       # tok, straight
            self.assertEqual(laptop_reads(face_vec(77)), "ok")               # the other guest
            self.assertEqual(laptop_reads(face_vec(11, 0.01, anna)), "ok")   # tok, left: the same person
            self.assertEqual(laptop_reads(face_vec(55)), "mismatch")         # tok, right: someone else
            self.as_guest()
            mine = find()
            self.assertEqual((mine["state"], mine["selfies"], mine["angles"]),
                             ("ready", 2, {"front": "ok", "left": "ok", "right": "mismatch"}))
            self.assertEqual(found(), [p1])  # p2 is someone else; p3 isn't approved yet
            self.assertEqual(found(other), [])

            # Retakes of one angle, and what the laptop says about each
            for extra, verdict in (({"faces": 2, "second": 0.8}, "many"), ({"ratio": 0.05}, "small"), (None, "noface")):
                self.as_guest()
                selfie(angle="right")
                self.assertEqual(find()["angles"]["right"], "waiting")
                app.Handler.is_laptop = REAL_IS_LAPTOP
                self.assertEqual(laptop_reads(anna, **extra) if extra else laptop_reads(None), verdict)
            self.as_guest()
            self.assertEqual((find()["state"], find()["angles"]["right"]), ("ready", "noface"))
            selfie(angle="right")
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.assertEqual(laptop_reads(face_vec(11, 0.012, anna), faces=2, second=0.2), "ok")  # a small face far behind
            self.as_guest()
            self.assertEqual(find()["selfies"], 3)

            st, body = self.req("GET", "/mine/%s/photo?dl=1" % p1, headers=as_phone)
            self.assertEqual(st, 200)
            self.assertEqual(hashlib.sha256(body).hexdigest(), p1)
            for path, token in (("/mine/%s/photo" % p2, tok), ("/mine/%s/photo" % p1, other), ("/mine/%s/photo" % p3, tok)):
                self.assertEqual(guest_get(path, token)[0], 404, path)

            # The match index follows new photos and approvals (a phone's request only looks it up).
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.move([p3], "approved")
            self.assertEqual(sorted(found()), sorted([p1, p3]))
            p4 = self.upload(jpeg_with_exif("2026:11:22 19:00:00") + os.urandom(64), name="f4.jpg")
            self.move([p4], "approved")
            self.post("/api/faces/" + p4, {"faces": [{"b": box, "d": packed(face_vec(11, 0.005, anna))}]})
            self.assertIn(p4, found())
            self.assertIn(p4, [sha for _d, sha in app.match_faces(store.faceidx.guest_d[hashlib.sha256(tok.encode()).hexdigest()],
                                                                    store.faceidx.faces, 0.45)])
            self.assertEqual(self.post("/api/items/update", {"ids": [p3], "nofind": True})[0], 200)
            self.assertNotIn(p3, found())  # the couple left it out
            self.assertEqual(self.post("/api/items/update", {"ids": [p3], "nofind": "yes"})[0], 400)
            self.post("/api/items/update", {"ids": [p3], "nofind": False})

            # Polls answer "not modified" until something a phone could see changes.
            st, tag = mine_tag()
            self.assertEqual(st, 200)
            self.assertEqual(mine_tag(tag)[0], 304)
            self.post("/api/faces/" + p2, {"faces": []})
            self.assertEqual(mine_tag(tag)[0], 200)

            # "Not me"
            self.as_guest()
            self.assertEqual(guest_post("/api/mine/notme", {"id": p2})[0], 404)
            self.assertEqual(guest_post("/api/mine/notme", {"id": p3})[0], 200)
            self.assertNotIn(p3, found())

            # A full queue: "busy", with when to try again (the phone retries by itself)
            real_max = app.SELFIES_WAITING_MAX
            app.SELFIES_WAITING_MAX = 0
            try:
                st, body, retry = selfie(token=third, raw=True)
                self.assertEqual((st, retry), (429, "10"))
            finally:
                app.SELFIES_WAITING_MAX = real_max
            # A guest whose only selfie can't be used is asked to try again
            selfie(token=third)
            app.Handler.is_laptop = REAL_IS_LAPTOP
            laptop_reads(None)
            self.as_guest()
            self.assertEqual((find(third)["state"], find(third)["angles"]["front"]), ("retry", "noface"))
            self.assertEqual(guest_post("/api/selfie/forget", {}, token=third)[1]["state"], "none")

            # Kept across a restart
            app.Handler.is_laptop = REAL_IS_LAPTOP
            fresh = app.FaceIndex(store.root)
            owner = hashlib.sha256(tok.encode()).hexdigest()
            self.assertEqual(sorted(fresh.guests[owner]["d"]), ["front", "left", "right"])
            self.assertEqual(fresh.matches(owner, 0.45), store.faceidx.matches(owner, 0.45))

            # Forgetting
            self.as_guest()
            self.assertEqual(guest_post("/api/selfie/forget", {})[1]["state"], "none")
            self.assertEqual(found(), [])
            app.Handler.is_laptop = REAL_IS_LAPTOP

            # The model files: laptop only
            st, js = self.req("GET", "/vendor/face/face-api.js")
            self.assertEqual(st, 200)
            self.assertEqual(self.req("GET", "/vendor/face/LICENSE")[0], 404)
            self.as_guest()
            self.assertEqual(self.req("GET", "/vendor/face/face-api.js")[0], 404)
            self.assertEqual(self.req("POST", "/api/faces/" + p1, body=b"{}", headers={"Content-Type": "application/json"})[0], 404)
            self.assertEqual(self.req("POST", "/api/faces/forget-all", body=b"{}", headers={"Content-Type": "application/json"})[0], 404)
            app.Handler.is_laptop = REAL_IS_LAPTOP

            # Switched off: guests get nothing; Delete all face data
            cfg["face_search"] = False
            self.as_guest()
            self.assertEqual(guest_get("/mine/%s/photo" % p1)[0], 404)
            self.assertEqual(find(), {"on": False})
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.assertEqual(self.post("/api/faces/forget-all", {})[0], 200)
            self.assertFalse(os.path.exists(os.path.join(store.root, ".faces")))
            self.assertFalse(os.path.exists(os.path.join(store.root, ".selfies")))
            st = self.req("GET", "/api/faces/status")[1]
            self.assertEqual((st["read"], st["faces"], st["guests"]), (0, 0, 0))
            self.assertEqual(self.post("/api/config", {"face_match": 70})[0], 400)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            cfg.update(face_search=False, face_match=45)
            store.faceidx.forget_all()

    # -- People in the Library
    def test_people_in_the_library(self):
        cfg, store = self.app["config"], self.store
        fx = store.faceidx
        ma, baba, riya = face_vec(21), face_vec(22), face_vec(23)
        big, small = [0.3, 0.2, 0.2, 0.25], [0.1, 0.1, 0.02, 0.03]
        tok = "people-phone-riya-0123456789"

        def faces(sha, *found):
            self.assertEqual(self.post("/api/faces/" + sha, {"faces": [{"b": b, "d": packed(v)} for b, v in found]})[0], 200)

        def people():
            return self.req("GET", "/api/people")[1]

        def act(**body):
            return self.post("/api/people", body)

        def titles(query=""):
            return [(g["title"], g["count"]) for g in self.req("GET", "/api/library/sections?view=people" + query)[1]["groups"]]

        def photo(sha):
            return sorted((f["person"] or {}).get("name", "?") for f in self.req("GET", "/api/people/photo?id=" + sha)[1]["faces"])

        try:
            self.assertEqual(people(), {"on": False})
            self.assertEqual(self.req("GET", "/api/people/photo?id=" + "0" * 64)[0], 404)
            cfg["face_people"] = True  # faces are read while either face setting is on
            self.assertFalse(self.req("GET", "/api/faces/missing")[1]["off"])
            p1, p2, p3, p4 = [self.upload(os.urandom(3000), name="P%d.jpg" % i, guest="Mitu") for i in range(4)]
            self.move([p1, p2, p3, p4], "approved")
            faces(p1, (big, face_vec(31, 0.004, ma)), (big, face_vec(32, 0.004, baba)))
            faces(p2, (big, face_vec(33, 0.004, ma)))
            faces(p3, (big, face_vec(34, 0.004, baba)), (small, face_vec(99)))  # the crowd behind isn't grouped
            faces(p4, (big, face_vec(35, 0.004, ma)))

            # Unnamed groups, in the most photos first; a group's id is the face that started it
            body = people()
            self.assertEqual(body["people"], [])
            self.assertEqual([(u["id"], u["count"]) for u in body["unnamed"]], [(p1 + ".0", 3), (p1 + ".1", 2)])
            self.assertEqual(body["unnamed"][0]["faces"][0], {"id": p1, "b": big, "thumb": False})
            g_ma, g_baba = p1 + ".0", p1 + ".1"

            # Naming a group tags every photo with that face, and each one read later
            st, r = act(action="name", group=g_ma, name="  Ma  ")
            self.assertEqual(st, 200)
            ma_id = r["id"]
            body = people()
            self.assertEqual([(p["name"], p["count"], p["source"]) for p in body["people"]], [("Ma", 3, "named")])
            self.assertEqual([u["id"] for u in body["unnamed"]], [g_baba])
            p5 = self.upload(os.urandom(3000), name="P5.jpg", guest="Mitu")
            self.move([p5], "approved")
            faces(p5, (big, face_vec(36, 0.004, ma)))
            self.assertEqual(people()["people"][0]["count"], 4)
            self.assertEqual(act(action="name", group=g_baba, name="Baba")[0], 200)

            # The People view: most photos first, or A-Z; a photo with both is in both
            self.assertEqual(titles(), [("Ma", 4), ("Baba", 2)])
            self.assertEqual(titles("&sort=name"), [("Baba", 2), ("Ma", 4)])
            groups = self.req("GET", "/api/library/sections?view=people")[1]["groups"]
            self.assertIn(p1, groups[0]["sections"][0]["ids"])
            self.assertIn(p1, groups[1]["sections"][0]["ids"])
            self.assertEqual(titles("&fav=1"), [])
            self.assertEqual((photo(p1), photo(p3)), (["Baba", "Ma"], ["Baba"]))

            # Polls get a 304 until faces or names change
            tag = self.raw("GET", "/api/people")[1]["etag"]
            self.assertEqual(self.req("GET", "/api/people", headers={"If-None-Match": tag})[0], 304)
            act(action="rename", id=ma_id, name="Maa")
            self.assertEqual(self.req("GET", "/api/people", headers={"If-None-Match": tag})[0], 200)

            # Not in this photo; naming the face in that photo puts it back
            self.assertEqual(act(action="notin", id=ma_id, photo=p2)[0], 200)
            self.assertEqual((titles()[0], photo(p2)), (("Maa", 3), ["?"]))
            self.assertEqual(act(action="name", group=g_ma, name="maa", photo=p2)[1]["id"], ma_id)  # any case: the same person
            self.assertEqual(titles()[0], ("Maa", 4))

            # Renaming to another person's name makes them one
            baba_id = next(p["id"] for p in people()["people"] if p["name"] == "Baba")
            self.assertEqual(act(action="rename", id=baba_id, name="MAA")[1]["id"], ma_id)
            self.assertEqual(titles(), [("Maa", 5)])
            self.assertEqual(act(action="remove", id=baba_id)[0], 404)

            # Kept across a restart
            fresh = app.FaceIndex(store.root)
            self.assertEqual((fresh.groups, fresh.people), (fx.groups, fx.people))

            # Hiding a group (a waiter); showing hidden ones again; forgetting a name
            self.assertEqual(act(action="hide", group=g_baba)[0], 200)
            self.assertEqual((titles(), people()["hidden"], photo(p3)), ([("Maa", 4)], 1, []))
            self.assertEqual(act(action="unhide")[0], 200)
            self.assertEqual([u["id"] for u in people()["unnamed"]], [g_baba])
            self.assertEqual(act(action="remove", id=ma_id)[0], 200)
            self.assertEqual((titles(), len(people()["unnamed"])), ([], 2))

            # Find me guests are people too, by the name they send photos with
            cfg["face_search"] = True
            p6 = self.upload(os.urandom(3000), name="P6.jpg", guest="Riya", token=tok)
            self.move([p6], "approved")
            owner = hashlib.sha256(tok.encode()).hexdigest()
            with fx.lock:
                fx.guests[owner] = {"d": {"front": packed(riya)}, "r": {}, "notme": []}
                fx._set_descriptors(owner)
            faces(p6, (big, face_vec(37, 0.004, riya)), (small, face_vec(98)))
            self.assertIn(("Riya", 1, "findme"), [(p["name"], p["count"], p["source"]) for p in people()["people"]])
            self.assertEqual(photo(p6), ["Riya"])
            # ... and naming someone the same joins them up
            act(action="name", group=g_ma, name="riya")
            self.assertEqual([(p["name"], p["count"]) for p in people()["people"]], [("riya", 5)])
            cfg["face_search"] = False
            self.assertEqual([(p["name"], p["count"]) for p in people()["people"]], [("riya", 4)])
            cfg["face_search"] = True
            act(action="remove", id=people()["people"][0]["id"])
            self.assertEqual(act(action="notin", id="f" + owner, photo=p6)[0], 200)  # the guest's own "Not me"
            self.assertEqual(people()["people"], [])

            # Bad requests, and phones can't reach any of it
            for bad in ({"action": "name", "group": g_ma}, {"action": "name", "group": g_ma, "name": "x" * 41},
                        {"action": "name", "group": "nope", "name": "A"}, {"action": "rename", "id": "zz", "name": "A"},
                        {"action": "jump"}, {"action": "notin", "id": ma_id}):
                self.assertEqual(act(**bad)[0], 400, bad)
            self.assertEqual(act(action="name", group="0" * 64 + ".0", name="A")[0], 404)
            self.assertEqual(self.req("GET", "/api/library/sections?view=nope")[0], 400)
            self.as_guest()
            self.assertEqual(self.req("GET", "/api/people")[0], 404)
            self.assertEqual(self.req("GET", "/api/people/photo?id=" + p1)[0], 404)
            self.assertEqual(act(action="unhide")[0], 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            cfg.update(face_people=False, face_search=False)
            store.faceidx.forget_all()

    def test_people_in_videos_search_and_phone_links(self):
        cfg, store = self.app["config"], self.store
        ma, baba = face_vec(41), face_vec(42)
        big = [0.3, 0.2, 0.2, 0.25]

        def faces(sha, *found):
            return self.post("/api/faces/" + sha, {"faces": [{"b": b, "d": packed(v)} for b, v in found]})

        def titles(query=""):
            return [(g["title"], g["count"]) for g in self.req("GET", "/api/library/sections?view=people" + query)[1]["groups"]]

        def act(**body):
            return self.post("/api/people", body)

        try:
            cfg["face_people"] = True
            p1, p2, p3 = [self.upload(jpeg_with_exif("2026:12:14 1%d:00:00" % i), name="S%d.jpg" % i, guest="Mitu")
                          for i in range(3)]
            video = mp4_with_creation(dt.datetime(2026, 12, 13, 12, 0, tzinfo=dt.timezone.utc))  # the day before
            v1 = self.upload(video, name="V1.mp4", guest="Mitu")
            self.move([p1, p2, p3, v1], "approved")

            # Videos are read for faces too, after the photos
            wanted, _left = store.faces_wanted(limit=10000)
            kinds = {w["id"]: w["kind"] for w in wanted if "id" in w}
            self.assertEqual((kinds[p1], kinds[v1]), ("photo", "video"))
            order = [w["id"] for w in wanted if "id" in w]
            self.assertLess(order.index(p1), order.index(v1))
            with store.faceidx.lock:
                store.faceidx.leases.clear()

            # A face in a video has the second it was seen at; a photo's box has no fifth number
            self.assertEqual(faces(p1, (big, face_vec(51, 0.004, ma)), (big, face_vec(52, 0.004, baba)))[0], 200)
            self.assertEqual(faces(p2, (big, face_vec(53, 0.004, ma)))[0], 200)
            self.assertEqual(faces(p3, (big, face_vec(54, 0.004, baba)))[0], 200)
            self.assertEqual(faces(p1, (big + [3.5], face_vec(51, 0.004, ma)))[0], 400)
            self.assertEqual(faces(v1, (big + [99999], face_vec(55, 0.004, ma)))[0], 400)
            self.assertEqual(faces(v1, (big + [3.5], face_vec(55, 0.004, ma)))[0], 200)
            vface = self.req("GET", "/api/people/photo?id=" + v1)[1]["faces"]
            self.assertEqual([f["b"] for f in vface], [big + [3.5]])
            self.assertEqual(app.FaceIndex(store.root).fmeta[v1][0][0], big + [3.5])  # kept across a restart

            # One photo, two people: it is in both groups; the video is with the photos
            ma_id = act(action="name", group=p1 + ".0", name="Ma")[1]["id"]
            act(action="name", group=p1 + ".1", name="Baba")
            self.assertEqual(titles(), [("Ma", 3), ("Baba", 2)])
            ma_group = self.req("GET", "/api/library/sections?view=people")[1]["groups"][0]
            self.assertEqual(set(ma_group["sections"][0]["ids"]), {p1, p2, v1})
            self.assertEqual(ma_group["share"], "")

            # Search by name: any part, any case
            self.assertEqual(titles("&q=MA"), [("Ma", 3)])
            self.assertEqual(titles("&q=%20ab%20"), [("Baba", 2)])
            self.assertEqual(titles("&q=zz"), [])

            # A phone link for one person
            st, r = act(action="share", id=ma_id)
            self.assertEqual(st, 200, r)
            token = r["token"]
            self.assertRegex(token, r"^[0-9a-f]{32}$")
            self.assertEqual(act(action="share", id=ma_id)[1]["token"], token)  # the same link again
            self.assertEqual(act(action="share", id="0" * 12)[0], 404)
            self.assertEqual(self.req("GET", "/api/library/sections?view=people")[1]["groups"][0]["share"], token)
            self.assertEqual([p["share"] for p in self.req("GET", "/api/people")[1]["people"] if p["name"] == "Ma"], [token])

            self.as_guest()
            st, page = self.req("GET", "/p/" + token)
            self.assertEqual(st, 200)
            self.assertIn(b"<title>Gallery", page)
            st, body = self.req("GET", "/api/p/" + token)
            self.assertEqual((st, body["person"], body["couple"]), (200, "Ma", CFG["couple"]))
            self.assertEqual([i["id"] for i in body["items"]], [v1, p1, p2])  # in the order they were taken
            self.assertEqual({i["kind"] for i in body["items"]}, {"photo", "video"})
            for i in body["items"]:
                self.assertEqual(set(i), {"id", "kind", "ext", "guest", "event", "taken_at", "size", "thumb"})
            st, h, data = self.raw("GET", "/p/%s/%s?dl=1" % (token, p1))
            self.assertEqual((st, hashlib.sha256(data).hexdigest()), (200, p1))
            self.assertIn("attachment", h["content-disposition"])
            self.assertEqual(h["cache-control"], "no-store")
            self.assertEqual(self.raw("GET", "/p/%s/%s" % (token, v1))[0], 200)
            self.assertEqual(self.req("GET", "/p/%s/%s" % (token, p3))[0], 404)  # Baba's, not Ma's
            self.assertEqual(self.req("GET", "/p/%s/%s/thumb" % (token, p1))[0], 404)  # no preview yet
            st, _h, data = self.raw("GET", "/p/%s/zip" % token)
            self.assertEqual(st, 200)
            self.assertEqual(len(zipfile.ZipFile(io.BytesIO(data)).namelist()), 2)  # photos only
            self.assertEqual(self.raw("GET", "/p/%s/zip?event=Nope" % token)[0], 404)

            # A photo taken off the wall leaves the link; phones can't share or stop sharing
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.move([p2], "review")
            self.as_guest()
            self.assertEqual([i["id"] for i in self.req("GET", "/api/p/" + token)[1]["items"]], [v1, p1])
            self.assertEqual(self.req("GET", "/p/%s/%s" % (token, p2))[0], 404)
            self.assertEqual(act(action="unshare", id=ma_id)[0], 404)
            self.assertEqual(self.req("GET", "/api/p/" + "0" * 32)[0], 404)
            self.assertEqual(self.req("GET", "/api/p/" + token[:31])[0], 404)

            # People switched off, or the link stopped: it doesn't work any more
            cfg["face_people"] = False
            self.assertEqual(self.req("GET", "/api/p/" + token)[0], 404)
            cfg["face_people"] = True
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.assertEqual(act(action="unshare", id=ma_id)[0], 200)
            self.assertEqual(self.req("GET", "/api/p/" + token)[0], 404)
            self.assertEqual(self.req("GET", "/p/%s/%s" % (token, p1))[0], 404)
            again = act(action="share", id=ma_id)[1]["token"]
            self.assertNotEqual(again, token)
            self.assertEqual(app.FaceIndex(store.root).shares, {ma_id: again})  # kept across a restart

            # Renamed into another person: the link follows; removing the name ends it
            baba_id = next(p["id"] for p in self.req("GET", "/api/people")[1]["people"] if p["name"] == "Baba")
            self.assertEqual(act(action="rename", id=ma_id, name="baba")[1]["id"], baba_id)
            self.assertEqual(self.req("GET", "/api/p/" + again)[1]["person"], "Baba")
            act(action="remove", id=baba_id)
            self.assertEqual(self.req("GET", "/api/p/" + again)[0], 404)
            self.assertEqual(store.faceidx.shares, {})

            # Videos are read only while People is on: Find me never shows them
            store.faceidx.read.discard(v1)
            ids = [w.get("id") for w in store.faces_wanted(limit=10000, videos=False)[0]]
            self.assertNotIn(v1, ids)
            self.assertIn(v1, [w.get("id") for w in store.faces_wanted(limit=10000)[0]])
            with store.faceidx.lock:
                store.faceidx.read.add(v1)
                store.faceidx.leases.clear()

            # A Find me guest as a person: their link never shows what Find me leaves out
            tok = "share-phone-mitu-0123456789"
            owner = hashlib.sha256(tok.encode()).hexdigest()
            cfg["face_search"] = True
            p4 = self.upload(jpeg_with_exif("2026:12:14 18:00:00"), name="S4.jpg", guest="Mitu", token=tok)
            self.move([p4], "approved")
            with store.faceidx.lock:
                store.faceidx.guests[owner] = {"d": {"front": packed(ma)}, "r": {}, "notme": []}
                store.faceidx._set_descriptors(owner)
            self.assertIn(v1, store.faceidx.match[owner])  # the video matches ...
            self.as_guest()
            found = self.req("GET", "/api/mine", headers={"X-Guest-Token": tok})[1]["find"]["found"]
            self.assertEqual([f["id"] for f in found], [p1])  # ... but Find me shows photos only
            self.assertEqual(act(action="share", id="f" + owner)[0], 404)  # phones can't share
            app.Handler.is_laptop = REAL_IS_LAPTOP
            st, r = act(action="share", id="f" + owner)
            self.assertEqual(st, 200, r)
            link = r["token"]
            self.assertEqual([i["id"] for i in self.req("GET", "/api/p/" + link)[1]["items"]], [v1, p1])
            self.assertEqual(self.post("/api/items/update", {"ids": [p1], "nofind": True})[0], 200)
            self.as_guest()
            self.assertEqual([i["id"] for i in self.req("GET", "/api/p/" + link)[1]["items"]], [v1])
            self.assertEqual(self.req("GET", "/p/%s/%s?dl=1" % (link, p1))[0], 404)
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.post("/api/items/update", {"ids": [p1], "nofind": False})
            self.assertEqual(len(self.req("GET", "/api/p/" + link)[1]["items"]), 2)

            # The guest forgets their face: their link ends for good, even if they come back
            store.faceidx.forget(owner)
            self.assertNotIn("f" + owner, store.faceidx.shares)
            self.assertNotIn("f" + owner, app.FaceIndex(store.root).shares)
            with store.faceidx.lock:
                store.faceidx.guests[owner] = {"d": {"front": packed(ma)}, "r": {}, "notme": []}
                store.faceidx._set_descriptors(owner)
            self.assertEqual(self.req("GET", "/api/p/" + link)[0], 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            cfg.update(face_people=False, face_search=False)
            store.faceidx.forget_all()

    # -- album pages
    def test_album_pages_save_the_layout_and_the_spreads(self):
        jpeg = bytes([0xFF, 0xD8, 0xFF, 0xE0]) + os.urandom(2000)

        def spread(album, n, data=jpeg, ctype="image/jpeg"):
            return self.req("POST", "/api/album/spread", body=data,
                            headers={"Content-Type": ctype, "X-Album": quote(album), "X-Spread": str(n)})
        try:
            st, page = self.req("GET", "/album")
            self.assertEqual(st, 200)
            self.assertIn(b"<title>Album pages", page)
            self.assertEqual(self.req("GET", "/layout.js")[0], 200)
            self.assertIn(b"/layout.js", self.req("GET", "/wall")[1])  # the wall shares the layout
            self.assertIsNone(self.req("GET", "/api/album")[1]["plan"])
            plan = {"v": 1, "size": "sq30", "per": 2, "bg": "white", "name": "Ours",
                    "spreads": [{"pages": [["a" * 64], ["b" * 64]], "locked": True}]}
            self.assertEqual(self.post("/api/album", plan)[0], 200)
            self.assertEqual(self.req("GET", "/api/album")[1]["plan"], plan)
            self.assertEqual(self.post("/api/album", {"spreads": "x"})[0], 400)
            self.assertEqual(self.post("/api/album", {"spreads": [], "junk": "x" * 600000})[0], 400)

            st, body = self.post("/api/album/spreads/start", {"name": "Riya & Arun album"})
            self.assertEqual(st, 200, body)
            album = body["album"]
            self.assertEqual(album, "Riya _ Arun album")
            self.assertEqual(spread(album, 1)[0], 200)
            self.assertEqual(spread(album, 2)[0], 200)
            folder = os.path.join(self.store.root, "albums", album, "spreads")
            self.assertEqual(sorted(os.listdir(folder)), ["spread-001.jpg", "spread-002.jpg"])
            with open(os.path.join(folder, "spread-001.jpg"), "rb") as fh:
                self.assertEqual(fh.read(), jpeg)
            self.assertIn(album, self.store.albums())
            self.assertEqual(self.store.folder_to_open({"which": "albums", "album": album}), os.path.join(self.store.root, "albums", album))
            # A fresh set replaces the old one
            self.post("/api/album/spreads/start", {"name": "Riya & Arun album"})
            self.assertEqual(os.listdir(folder), [])
            for bad in ((album, 0), (album, 501), (album, "x")):
                self.assertEqual(spread(*bad)[0], 400, bad)
            self.assertEqual(spread(album, 1, data=b"not a jpeg")[0], 400)
            self.assertEqual(spread(album, 1, ctype="image/png")[0], 400)
            self.assertEqual(spread("No such album", 1)[0], 404)
            self.assertEqual(spread("../../escape", 1)[0], 404)
            self.assertEqual(self.post("/api/album/spreads/start", {"name": ""})[0], 400)
            self.as_guest()
            for path in ("/album", "/api/album", "/layout.js"):
                self.assertEqual(self.req("GET", path)[0], 404, path)
            self.assertEqual(spread(album, 1)[0], 404)
            self.assertEqual(self.post("/api/album/spreads/start", {"name": "x"})[0], 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            shutil.rmtree(os.path.join(self.store.root, "albums", "Riya _ Arun album"), ignore_errors=True)
            try:
                os.remove(os.path.join(self.store.root, "album.json"))
            except OSError:
                pass

    def test_highlight_reel_is_saved_into_albums(self):
        video = os.urandom(300000)

        def send(data=video, ctype="video/mp4", name="Riya & Arun highlights", shape="16x9", album=None):
            headers = {"Content-Type": ctype, "X-Reel-Name": quote(name), "X-Reel-Shape": shape}
            if album is not None:
                headers["X-Reel-Album"] = quote(album)
            return self.req("POST", "/api/reel", body=data, headers=headers)
        try:
            st, page = self.req("GET", "/reel")
            self.assertEqual(st, 200)
            self.assertIn(b"<title>Highlight reel", page)
            st, body = send()
            self.assertEqual(st, 200, body)
            self.assertEqual(body, {"album": "Riya _ Arun highlights", "file": "Riya _ Arun highlights 16x9.mp4"})
            path = os.path.join(self.store.root, "albums", body["album"], body["file"])
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), video)
            self.assertEqual(send(data=b"again", ctype="video/webm;codecs=vp9,opus", shape="9x16")[1]["file"],
                             "Riya _ Arun highlights 9x16.webm")
            self.assertEqual(send(data=b"newer")[0], 200)  # the same name and shape: replaced
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), b"newer")
            self.assertIn(body["album"], self.store.albums())
            # A reel for each guest: one folder, a file per guest
            self.assertEqual(send(data=b"riya", name="Riya", shape="9x16", album="Guest reels")[1],
                             {"album": "Guest reels", "file": "Riya 9x16.mp4"})
            self.assertEqual(send(data=b"mashi", name="Mashi/Ma", shape="9x16", album="Guest reels")[1]["file"], "Mashi_Ma 9x16.mp4")
            self.assertEqual(sorted(os.listdir(os.path.join(self.store.root, "albums", "Guest reels"))),
                             ["Mashi_Ma 9x16.mp4", "Riya 9x16.mp4"])
            self.assertEqual(send(album="")[1]["album"], "Riya _ Arun highlights")  # empty: its own folder, as before
            for bad in ({"ctype": "video/avi"}, {"shape": "4x3"}, {"name": ""}, {"name": "x" * 61}, {"data": b""},
                        {"album": "x" * 61}):
                # a small body: the server answers 400 without reading it and closes, and on
                # a Mac a big one still being sent then gets "connection reset" instead
                self.assertEqual(send(**dict({"data": b"tiny"}, **bad))[0], 400, bad)
            self.as_guest()
            self.assertEqual(self.req("GET", "/reel")[0], 404)
            self.assertEqual(send(data=b"tiny")[0], 404)  # tiny, as above: refused unread
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            shutil.rmtree(os.path.join(self.store.root, "albums", "Riya _ Arun highlights"), ignore_errors=True)
            shutil.rmtree(os.path.join(self.store.root, "albums", "Guest reels"), ignore_errors=True)

    def test_finding_the_network_address_is_quick(self):
        # Every page that shows the guests' address asks for it. On macOS, resolving the
        # computer's own .local name stalled for many seconds; it must never be slow.
        t = time.time()
        ips = app.local_ipv4s(0)
        self.assertLess(time.time() - t, 3.0, ips)
        self.assertIsInstance(ips, list)

    def test_starting_the_server_never_looks_up_this_computers_name(self):
        # HTTPServer would call socket.getfqdn() here, which took 35 s on a Mac.
        from unittest import mock
        with mock.patch("socket.getfqdn", side_effect=AssertionError("looked up the computer's name")):
            srv = app._HttpServer(("0.0.0.0", 0), app.Handler)
        try:
            self.assertEqual(srv.server_name, "0.0.0.0")
            self.assertGreater(srv.server_port, 0)
        finally:
            srv.server_close()

    def test_a_dropped_phone_connection_prints_no_traceback(self):
        import contextlib
        srv = app._HttpServer(("127.0.0.1", 0), app.Handler)
        out = io.StringIO()
        try:
            with contextlib.redirect_stderr(out):
                for err in (ConnectionResetError(10054, "phone left the Wi-Fi"), ConnectionAbortedError(10053, "aborted"),
                            BrokenPipeError(32, "broken pipe"), TimeoutError("idle")):
                    try:
                        raise err
                    except OSError:
                        srv.handle_error(None, ("192.168.137.20", 50000))
                self.assertEqual(out.getvalue(), "")
                try:
                    raise ValueError("a real bug")
                except ValueError:
                    srv.handle_error(None, ("192.168.137.20", 50000))
            self.assertIn("a real bug", out.getvalue())  # anything else is still shown
            self.assertIsInstance(self.srv, app._HttpServer)  # the app's own server is this one
        finally:
            srv.server_close()

    def test_status_for_the_top_bar(self):
        sha = self.upload(name="status.jpg")
        st, body = self.req("GET", "/api/status")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(body["counts"]["review"], 1)
        self.assertEqual(sorted(body), ["address", "backup", "camera", "counts", "find_me", "gallery",
                                        "selfies_waiting", "version", "watching"])
        self.assertEqual(sorted(body["backup"]), ["last", "pending", "running"])
        self.assertGreaterEqual(body["backup"]["pending"], 1)
        self.assertEqual((body["gallery"], body["find_me"], body["camera"], body["version"]), ("off", False, False, app.VERSION))
        for page in ("/review", "/library", "/import", "/setup", "/check", "/album", "/reel"):
            html = self.req("GET", page)[1]
            self.assertIn(b'<header id="shell"></header>', html, page)  # the shared top bar (ui.js)
            self.assertIn(b'data-page="', html, page)
        self.move([sha], "rejected")
        self.as_guest()
        self.assertEqual(self.req("GET", "/api/status")[0], 404)

    def test_pick_folder_uses_the_laptops_picker(self):
        real = self.app["pick_folder"]
        try:
            self.app["pick_folder"] = lambda title, start: "D:\\Songs" if "songs" in title else ""
            self.assertEqual(self.post("/api/pick-folder", {"title": "Choose songs"})[1], {"folder": "D:\\Songs"})
            self.assertEqual(self.post("/api/pick-folder", {"title": "x"})[1], {"folder": ""})  # cancelled

            def broken(title, start):
                raise OSError("No folder picker on this system")
            self.app["pick_folder"] = broken
            self.assertEqual(self.post("/api/pick-folder", {})[0], 501)
            self.as_guest()
            self.assertEqual(self.post("/api/pick-folder", {})[0], 404)
        finally:
            app.Handler.is_laptop = REAL_IS_LAPTOP
            self.app["pick_folder"] = real

    def test_ui_kit_is_laptop_only_and_used_by_laptop_pages(self):
        st, h, data = self.raw("GET", "/ui.js")
        self.assertEqual((st, h["content-type"]), (200, "text/javascript; charset=utf-8"))
        st, h, data = self.raw("GET", "/ui.css")
        self.assertEqual((st, h["content-type"]), (200, "text/css; charset=utf-8"))
        for page in ("/review", "/library", "/import", "/setup", "/check"):
            body = self.raw("GET", page)[2]
            self.assertIn(b'src="/ui.js"', body, page)
            self.assertIn(b'href="/ui.css"', body, page)
        self.as_guest()
        self.assertEqual(self.raw("GET", "/ui.js")[0], 404)


class ExtraPortTest(unittest.TestCase):
    """The second listener (port 80 in real use) serves the same app, best effort."""

    def test_a_second_copy_never_shares_the_port(self):
        # On Windows, SO_REUSEADDR let a second copy bind a port the first was listening on,
        # so phones reached either copy. The second copy must move to the next port instead,
        # and its extra listener must report a port in use as busy.
        tmp = tempfile.mkdtemp(prefix="chg-twice-")
        srv, a = app.start_server(dict(app.DEFAULT_CONFIG), 18940, os.path.join(tmp, "d"))
        try:
            srv2, b = app.start_server(dict(app.DEFAULT_CONFIG), 18940, os.path.join(tmp, "e"), extra_port=18940)
            try:
                self.assertEqual(a["port"], 18940)
                self.assertEqual(b["port"], 18941)
                self.assertTrue(b["port80"].startswith("Port 18940 is busy"), b["port80"])
            finally:
                srv2.server_close()
        finally:
            srv.server_close()
            shutil.rmtree(tmp, ignore_errors=True)

    def test_extra_port_serves_and_busy_port_is_reported(self):
        tmp = tempfile.mkdtemp(prefix="chg-extra-")
        blocker = socket.socket()
        blocker.bind(("0.0.0.0", 18993))
        blocker.listen(1)
        srv, a = app.start_server(dict(app.DEFAULT_CONFIG), 18960, os.path.join(tmp, "d"), extra_port=18991)
        srv2, b = app.start_server(dict(app.DEFAULT_CONFIG), 18970, os.path.join(tmp, "e"), extra_port=18993)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            self.assertEqual(a["port80"], "ok")
            self.assertTrue(b["port80"].startswith("Port 18993 is busy"))
            app.Handler.app = a  # the second start_server() call replaced it
            c = http.client.HTTPConnection("127.0.0.1", 18991, timeout=10)
            c.request("GET", "/api/info")
            r = c.getresponse()
            self.assertEqual(r.status, 200)
            r.read()
            c.close()
        finally:
            srv.shutdown()
            a["extra_server"].shutdown()
            for s in (srv, srv2, a["extra_server"]):
                s.server_close()
            blocker.close()
            shutil.rmtree(tmp, ignore_errors=True)


class FoldersTest(unittest.TestCase):
    """Folder structure is created when missing; startup survives a missing data drive."""

    def test_deleted_folders_are_recreated_on_next_write(self):
        tmp = tempfile.mkdtemp(prefix="chg-mk-")
        try:
            store = app.Store(tmp, 1 << 20, autosave=False)
            for sub in ("_review", "library", "_rejected", ".thumbs"):
                shutil.rmtree(os.path.join(tmp, sub))  # someone tidied up in Explorer mid-event
            blob = os.urandom(5000)
            info = {"name": "a.jpg", "guest": "Riya", "event": "Haldi", "note": "", "ua": "", "modified": ""}
            st, body = store.append("recreate-0001", 0, len(blob), blob, info)
            self.assertEqual((st, body["status"]), (200, "done"))
            moved, _, failed = store.move([body["id"]], "approved")
            self.assertEqual((moved, failed), ([body["id"]], []))
            self.assertTrue(store.save_thumb(body["id"], b"\xff\xd8thumb"))
            store.set_gallery("all")
            for sub in ("_review", os.path.join("_review", ".incoming"), "library", "_rejected", ".thumbs"):
                self.assertTrue(os.path.isdir(os.path.join(tmp, sub)), sub)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_unavailable_data_folder_falls_back_with_a_warning(self):
        tmp = tempfile.mkdtemp(prefix="chg-fb-")
        blocker = os.path.join(tmp, "not-a-folder")
        with open(blocker, "w") as fh:
            fh.write("x")  # a file where the data folder's parent should be: makedirs fails
        srv, a = app.start_server(dict(app.DEFAULT_CONFIG), 18880, os.path.join(blocker, "Data"),
                                  fallback_folder=os.path.join(tmp, "fallback"))
        try:
            self.assertEqual(a["store"].root, os.path.join(tmp, "fallback"))
            self.assertIn("Couldn't use the data folder", a["folder_warning"])
            self.assertTrue(os.path.isdir(os.path.join(tmp, "fallback", "_review")))
        finally:
            srv.server_close()
            shutil.rmtree(tmp, ignore_errors=True)

    def test_folder_helpers(self):
        self.assertTrue(app.is_inside(os.path.join("a", "b", "c"), os.path.join("a", "b")))
        self.assertFalse(app.is_inside(os.path.join("a", "bc"), os.path.join("a", "b")))
        self.assertEqual(app.resolve_folder("Backups"), os.path.join(app.HOME_DIR, "Backups"))
        self.assertTrue(os.path.isabs(app.resolve_folder(' "~/x" ')))
        tmp = tempfile.mkdtemp(prefix="chg-fp-")
        try:
            deep = os.path.join(tmp, "one", "two")
            self.assertIsNone(app.folder_problem(deep))
            self.assertTrue(os.path.isdir(deep))
            self.assertFalse(os.listdir(deep))  # the write test leaves nothing behind
            self.assertIn("not the whole drive", app.folder_problem(os.path.splitdrive(tmp)[0] + os.sep if os.name == "nt" else "/"))
            self.assertIn("inside the data folder", app.folder_problem(os.path.join(tmp, "one"), [("data folder", deep)]))
            self.assertIn("app", app.folder_problem(os.path.join(app.WEB_DIR, "x")))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class FirstRunTest(unittest.TestCase):
    """No config.json yet: the laptop's "/" opens setup until the first save."""

    def test_first_run_redirects_to_setup_until_saved(self):
        tmp = tempfile.mkdtemp(prefix="chg-first-")
        cfg_path = os.path.join(tmp, "config.json")
        srv, a = app.start_server(dict(app.DEFAULT_CONFIG), 18865, os.path.join(tmp, "data"), config_path=cfg_path)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            def get(path):
                c = http.client.HTTPConnection("127.0.0.1", a["port"], timeout=10)
                c.request("GET", path)
                r = c.getresponse()
                body = r.read()
                c.close()
                return r.status, r.getheader("Location"), body
            st, loc, _ = get("/")
            self.assertEqual((st, loc), (302, "/setup"))
            st, _, body = get("/setup")
            self.assertIn(b"<title>Setup", body)
            self.assertTrue(json.loads(get("/api/config")[2])["first_run"])
            c = http.client.HTTPConnection("127.0.0.1", a["port"], timeout=10)
            c.request("POST", "/api/config", body=json.dumps({"couple": "Mitali & Rohan", "events": ["Haldi"]}),
                      headers={"Content-Type": "application/json"})
            r = c.getresponse()
            self.assertEqual(r.status, 200, r.read())
            c.close()
            with open(cfg_path, encoding="utf-8") as fh:
                disk = json.load(fh)
            self.assertEqual(disk["couple"], "Mitali & Rohan")
            self.assertEqual(disk["port"], 8080)  # the first save writes a complete, editable file
            self.assertIn("wall_frame", disk)
            st, _, body = get("/")
            self.assertEqual(st, 200)
            self.assertIn(b"<title>Review", body)
        finally:
            srv.shutdown()
            srv.server_close()
            shutil.rmtree(tmp, ignore_errors=True)


class FaceMatchTest(unittest.TestCase):
    def test_match_faces_finds_the_same_face_closest_first(self):
        anna, ben = face_vec(1), face_vec(2)
        faces = {"a" * 64: [face_vec(1, 0.004, anna)], "b" * 64: [ben],
                 "c" * 64: [ben, face_vec(1, 0.008, anna)], "d" * 64: []}
        hits = app.match_faces([anna], faces, 0.45)
        self.assertEqual([sha[0] for _d, sha in hits], ["a", "c"])
        self.assertLess(hits[0][0], hits[1][0])
        self.assertGreater(math.dist(anna, ben), 0.45)  # different people really are apart
        self.assertEqual(app.match_faces([ben], faces, 0.01), [(0.0, "b" * 64), (0.0, "c" * 64)])  # both have Ben
        self.assertEqual(app.match_faces([], faces, 0.5), [])

    def test_faces_read_before_groups_are_grouped_once(self):
        root = tempfile.mkdtemp()
        try:
            ma, baba = face_vec(41), face_vec(42)
            os.makedirs(os.path.join(root, ".faces"))
            log = os.path.join(root, ".faces", "faces.jsonl")
            big = [0.3, 0.2, 0.2, 0.25]
            with open(log, "w", encoding="utf-8") as fh:  # the 1.5 format: no "g"
                for i, vs in enumerate(([ma], [face_vec(43, 0.004, ma), baba], [], [face_vec(44, 0.004, baba)])):
                    fh.write(json.dumps({"id": "%064x" % (i + 1), "f": [{"b": big, "d": packed(v)} for v in vs]}) + "\n")
            fx = app.FaceIndex(root)
            a, b, d = "%064x" % 1, "%064x" % 2, "%064x" % 4
            self.assertEqual(fx.groups, {a + ".0": {a: 0, b: 0}, b + ".1": {b: 1, d: 0}})
            self.assertEqual(len(fx.read), 4)
            with open(log, encoding="utf-8") as fh:
                lines = [json.loads(x) for x in fh]
            self.assertEqual([[f["g"] for f in x["f"]] for x in lines], [[a + ".0"], [a + ".0", b + ".1"], [], [b + ".1"]])
            again = app.FaceIndex(root)  # read back as saved: nothing regrouped
            self.assertEqual((again.groups, again.faces), (fx.groups, fx.faces))
            self.assertEqual(app.person_name("  Ma \t Baba "), "Ma Baba")
            self.assertIsNone(app.person_name("x\x01"))
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def test_descriptors_are_checked(self):
        v = face_vec(3)
        back = app.descriptor_from(packed(v))
        self.assertEqual(len(back), 128)
        self.assertAlmostEqual(back[5], v[5], places=5)
        for bad in (None, "", "A" * 684, packed(v)[:-4], base64.b64encode(struct.pack("<128f", *([float("nan")] * 128))).decode(),
                    base64.b64encode(b"x" * 510).decode()):
            self.assertIsNone(app.descriptor_from(bad), bad)

    def test_selfie_verdicts(self):
        v = app.selfie_verdict
        self.assertEqual(v(1, 0.4, 0, []), "ok")
        self.assertEqual(v(0, 0, 0, []), "noface")
        self.assertEqual(v(1, 0.05, 0, []), "small")
        self.assertEqual(v(3, 0.4, 0.7, []), "many")
        self.assertEqual(v(3, 0.4, 0.1, []), "ok")          # someone small far behind
        self.assertEqual(v(1, 0.4, 0, [0.9, 0.3]), "ok")    # close to one of the other angles
        self.assertEqual(v(1, 0.4, 0, [0.9, 0.8]), "mismatch")

    def test_match_index_stays_the_same_as_matching_from_scratch(self):
        root = tempfile.mkdtemp(prefix="chg-faces-")
        try:
            fi = app.FaceIndex(root)
            anna = face_vec(21)
            fi.record("a" * 64, [([0, 0, 0.1, 0.1], packed(face_vec(21, 0.005, anna)))])   # before the selfie
            sid = fi.add_selfie("e" * 64, "front", bytes([0xFF, 0xD8, 0x00]))
            self.assertEqual(fi.guest("e" * 64)["state"], "waiting")
            self.assertEqual(fi.selfie_read(sid, packed(anna), 1, 0.4, 0), "ok")
            fi.record("b" * 64, [([0, 0, 0.1, 0.1], packed(face_vec(21, 0.006, anna)))])   # after it
            fi.record("c" * 64, [([0, 0, 0.1, 0.1], packed(face_vec(22)))])
            self.assertEqual([sha[0] for _d, sha in fi.matches("e" * 64, 0.45)], ["a", "b"])
            fi.record("b" * 64, [])  # read again: nobody there after all
            self.assertEqual([sha[0] for _d, sha in fi.matches("e" * 64, 0.45)], ["a"])
            scratch = app.match_faces(fi.guest_d["e" * 64], fi.faces, app.MATCH_KEEP)
            self.assertEqual(fi.matches("e" * 64, app.MATCH_KEEP), scratch)
            self.assertTrue(fi.is_match("e" * 64, "a" * 64, 0.45))
            self.assertFalse(fi.is_match("e" * 64, "c" * 64, 0.45))
            # guests.json from before angles (a list) still loads
            with open(fi.guests_path, "w", encoding="utf-8") as fh:
                json.dump({"e" * 64: {"d": [packed(anna)], "notme": []}}, fh)
            again = app.FaceIndex(root)
            self.assertEqual(list(again.guests["e" * 64]["d"]), ["front"])
            self.assertEqual([sha[0] for _d, sha in again.matches("e" * 64, 0.45)], ["a"])
        finally:
            shutil.rmtree(root, ignore_errors=True)


class SimilarGroupsTest(unittest.TestCase):
    """similar_groups(): near-identical photos taken close together."""

    @staticmethod
    def item(i, h, at, sharp=None, color=0x80):
        return {"id": "id%d" % i, "dhash": "%016x" % h, "colors": "%02x" % color * 48,
                "taken_at": "2026-12-14T18:%s" % at, "sharp": sharp}

    def test_bursts_group_sharpest_first(self):
        base = 0x0123456789ABCDEF
        items = [self.item(1, base, "00:00", 50), self.item(2, base ^ 0b11111, "00:20", 900),  # 5 bits apart
                 self.item(3, base ^ (0b11111 << 20), "01:30", 300, color=0x86),  # 10 bits from #2, 5 from #1
                 self.item(4, base, "09:00", 999)]                     # same picture, 9 minutes later: not
        self.assertEqual(app.similar_groups(items), [{"ids": ["id2", "id3", "id1"], "best": "id2"}])

    def test_different_photos_and_missing_data(self):
        base = 0xFFFF0000FFFF0000
        items = [self.item(1, base, "00:00"), self.item(2, base ^ 0xFFF, "00:05"),  # 12 bits: different
                 {"id": "nohash", "dhash": "", "colors": "80" * 48, "taken_at": "2026-12-14T18:00:01"},
                 {"id": "nocolors", "dhash": "%016x" % base, "taken_at": "2026-12-14T18:00:02"},
                 {"id": "badtime", "dhash": "%016x" % base, "colors": "80" * 48, "taken_at": "?"},
                 self.item(3, 0, "00:10")]
        self.assertEqual(app.similar_groups(items), [])
        self.assertEqual(app.similar_groups(items, max_bits=12), [{"ids": ["id1", "id2"], "best": "id1"}])

    def test_same_layout_different_colours_is_not_similar(self):
        # Two scenes whose light and dark parts line up share a dHash, but not their colours.
        items = [self.item(1, 0x0F0F0F0F0F0F0F0F, "00:00", 900, color=0x30),
                 self.item(2, 0x0F0F0F0F0F0F0F0F, "00:05", 100, color=0x50)]  # 32 apart on average
        self.assertEqual(app.similar_groups(items), [])

    def test_long_bursts_split_into_groups_of_twenty(self):
        items = [self.item(i, 0x1234, "00:%02d" % i, float(i)) for i in range(25)]
        sizes = [len(g["ids"]) for g in app.similar_groups(items)]
        self.assertEqual(sizes, [app.SIMILAR_MAX, 5])

    def test_no_chaining(self):
        # A~B and B~C, but A and C differ: "reject the rest" must never take C with A.
        a = 0
        items = [self.item(1, a, "00:00", 500), self.item(2, a ^ 0x3F, "00:10", 400),        # 6 bits
                 self.item(3, a ^ 0x3F ^ (0x3F << 30), "00:20", 300)]                         # 6 from #2, 12 from #1
        self.assertEqual(app.similar_groups(items), [{"ids": ["id1", "id2"], "best": "id1"}])

    def test_unmeasured_sharpness_ranks_last_and_groups_are_in_time_order(self):
        a, b = 0xAAAAAAAAAAAAAAAA, 0x5555555555555555
        items = [self.item(1, b, "05:00", None), self.item(2, b, "05:10", 3.0),
                 self.item(3, a, "01:00", 10.0), self.item(4, a, "01:05", 20.0)]
        self.assertEqual(app.similar_groups(items),
                         [{"ids": ["id4", "id3"], "best": "id4"}, {"ids": ["id2", "id1"], "best": "id2"}])


class HelperTest(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(app.safe_name("..\\..\\x.JPG"), "x.jpg")
        self.assertEqual(app.safe_name("my photo (1).HEIC"), "my photo _1_.heic")
        self.assertEqual(app.safe_name(""), "file")

    def test_device_from_ua(self):
        self.assertEqual(app.device_from_ua(IPHONE_UA), "iPhone · Safari")
        self.assertEqual(app.device_from_ua(ANDROID_UA), "Android · Pixel 7 · Chrome")

    def test_network_mode(self):
        self.assertEqual(app.network_mode(["192.168.137.1", "10.0.0.5"]), "laptop-hotspot")
        self.assertEqual(app.network_mode(["172.20.10.3"]), "phone-hotspot")
        self.assertEqual(app.network_mode(["192.168.1.20"]), "shared-network")
        self.assertEqual(app.network_mode([]), "none")

    def test_capture_time_jpeg_and_mp4(self):
        tmp = tempfile.mkdtemp(prefix="chg-ct-")
        try:
            def write(name, data):
                p = os.path.join(tmp, name)
                with open(p, "wb") as fh:
                    fh.write(data)
                return p
            self.assertEqual(app.capture_time(write("le.jpg", jpeg_with_exif("2025:12:14 18:05:09"))), "2025-12-14T18:05:09")
            self.assertEqual(app.capture_time(write("be.jpg", jpeg_with_exif("2025:12:14 18:05:10", big_endian=True))), "2025-12-14T18:05:10")
            self.assertEqual(app.capture_time(write("dt.jpeg", jpeg_with_exif("2025:12:14 18:05:11", tag=0x0132))), "2025-12-14T18:05:11")
            utc = dt.datetime(2025, 12, 14, 12, 0, 0, tzinfo=dt.timezone.utc)
            local = utc.astimezone().replace(tzinfo=None).isoformat(timespec="seconds")
            self.assertEqual(app.capture_time(write("v0.mp4", mp4_with_creation(utc))), local)
            self.assertEqual(app.capture_time(write("v1.mov", mp4_with_creation(utc, version=1))), local)
            # Nonsense or missing dates are ignored rather than trusted.
            self.assertIsNone(app.capture_time(write("old.jpg", jpeg_with_exif("1970:01:01 00:00:00"))))
            self.assertIsNone(app.capture_time(write("junk.jpg", os.urandom(5000))))
            self.assertIsNone(app.capture_time(write("junk.mp4", os.urandom(5000))))
            self.assertIsNone(app.capture_time(write("trunc.jpg", jpeg_with_exif("2025:12:14 18:05:09")[:40])))
            self.assertIsNone(app.capture_time(os.path.join(tmp, "missing.jpg")))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_hosts_block_add_replace_remove(self):
        original = "# Copyright Microsoft\r\n127.0.0.1 localhost\r\n10.0.0.5 nas.home\r\n"
        added = app.hosts_with_block(original, "192.168.137.1")
        self.assertTrue(added.startswith(original))
        self.assertIn("\r\n192.168.137.1 connectivitycheck.gstatic.com\r\n", added)
        self.assertIn("192.168.137.1 captive.apple.com", added)
        self.assertNotIn("msftconnecttest", added)  # the laptop's own Windows check is left alone
        self.assertEqual(app.hosts_block_ip(added), "192.168.137.1")
        again = app.hosts_with_block(added, "192.168.137.2")  # re-running replaces, never duplicates
        self.assertEqual(again.count(app.HOSTS_BEGIN), 1)
        self.assertEqual(app.hosts_block_ip(again), "192.168.137.2")
        self.assertEqual(app.hosts_without_block(again), original)
        self.assertIsNone(app.hosts_block_ip(original))
        self.assertEqual(app.hosts_with_block("127.0.0.1 localhost", "192.168.137.1").count("\n"),
                         len(app.CAPTIVE_HOSTS) + 3)
        with self.assertRaises(ValueError):
            app.hosts_with_block(original, "192.168.137.1 evil.example")

    def test_apply_hosts_on_a_copy(self):
        tmp = tempfile.mkdtemp(prefix="chg-hosts-")
        try:
            path = os.path.join(tmp, "hosts")
            with open(path, "w", encoding="utf-8", newline="") as fh:
                fh.write("127.0.0.1 localhost\r\n")
            app.apply_hosts(True, "192.168.137.1", path)
            with open(path, encoding="utf-8", newline="") as fh:
                self.assertEqual(app.hosts_block_ip(fh.read()), "192.168.137.1")
            with open(path + ".chhobighor-backup", encoding="utf-8", newline="") as fh:
                self.assertEqual(fh.read(), "127.0.0.1 localhost\r\n")
            app.apply_hosts(False, path=path)
            with open(path, encoding="utf-8", newline="") as fh:
                self.assertEqual(fh.read(), "127.0.0.1 localhost\r\n")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_captive_success_answers(self):
        self.assertEqual(app.captive_success("connectivitycheck.gstatic.com", "/generate_204")[0], 204)
        self.assertEqual(app.captive_success("captive.apple.com", "/hotspot-detect.html")[1], app.APPLE_SUCCESS)
        self.assertEqual(app.captive_success("detectportal.firefox.com", "/success.txt")[1], b"success\n")
        self.assertEqual(app.captive_success("connect.rom.miui.com", "/generate_204")[0], 204)

    def test_internet_status_shape(self):
        st = app.internet_status(max_age=0)
        self.assertIn(st["online"], (True, False, None))
        self.assertIsInstance(st["via"], list)

    def test_name_time(self):
        self.assertEqual(app.name_time("IMG_20251214_180509.jpg"), ("2025-12-14T18:05:09", True))
        self.assertEqual(app.name_time("PXL_20251214_180509123.MP.jpg"), ("2025-12-14T18:05:09", True))
        self.assertEqual(app.name_time("20251214_180509.mp4"), ("2025-12-14T18:05:09", True))
        self.assertEqual(app.name_time("VID-20251214-WA0007.mp4"), ("2025-12-14T12:00:00", False))
        self.assertEqual(app.name_time("image.jpg"), (None, False))
        self.assertEqual(app.name_time("IMG_20251399_999999.jpg"), (None, False))  # not a real date
        self.assertEqual(app.name_time("1000012345"), (None, False))

    def test_event_for_uses_the_deepest_matching_folder(self):
        events = ["Haldi", "Bibaho"]
        self.assertEqual(app.event_for(os.path.join("Bibaho", "haldi", "a.jpg"), events, "X"), "Haldi")
        self.assertEqual(app.event_for("BIBAHO/Ma's phone/a.jpg", events, "X"), "Bibaho")
        self.assertEqual(app.event_for("Haldi.jpg", events, "X"), "X")  # the file name itself doesn't count
        self.assertEqual(app.event_for("Other/a.jpg", events, ""), "")

    def test_list_music_skips_other_files(self):
        base = tempfile.mkdtemp(prefix="chg-lm-")
        try:
            for rel in ("b.MP3", "a_song.flac", os.path.join("$RECYCLE.BIN", "x.mp3"), "c.txt"):
                os.makedirs(os.path.dirname(os.path.join(base, rel)) or base, exist_ok=True)
                open(os.path.join(base, rel), "wb").close()
            got = app.list_music(base)
            self.assertEqual([t[1] for t in got], ["a song", "b"])
            self.assertEqual(got, app.list_music(base))  # ids are stable
            self.assertEqual(app.list_music(os.path.join(base, "missing")), [])
            self.assertEqual(app.list_music(""), [])
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_group_moments(self):
        items = [{"id": "a", "event": "Haldi", "taken_at": "2025-12-14T10:00:00"},
                 {"id": "b", "event": "Haldi", "taken_at": "2025-12-14T10:40:00"},
                 {"id": "c", "event": "Haldi", "taken_at": "2025-12-14T12:00:00"},
                 {"id": "d", "event": "", "taken_at": "2025-12-14T09:00:00"}]
        got = app.group_moments(items, 45)
        self.assertEqual([(m["event"], m["ids"]) for m in got], [("", ["d"]), ("Haldi", ["a", "b"]), ("Haldi", ["c"])])

    def test_wall_never_crops(self):
        """The TV shows every photo whole: no "cover" fitting anywhere on the wall page
        (collages are laid out at each photo's own shape instead)."""
        with open(os.path.join(app.WEB_DIR, "wall.html"), encoding="utf-8") as fh:
            page = fh.read().replace(" ", "")
        self.assertNotIn("object-fit:cover", page)
        self.assertIn("object-fit:contain", page)
        self.assertNotIn("scale(1.0", page)  # the slow zoom must never go past full size

    def test_list_drives_never_offers_the_data_drive(self):
        tmp = tempfile.mkdtemp(prefix="chg-drv-")
        try:
            drives = app.list_drives(tmp)
            data_drive = os.path.splitdrive(os.path.abspath(tmp))[0].upper()
            for d in drives:
                self.assertEqual(set(d), {"path", "label", "kind", "internal", "free", "total"})
                if data_drive:
                    self.assertNotEqual(os.path.splitdrive(d["path"])[0].upper(), data_drive)
            self.assertEqual(drives, sorted(drives, key=lambda d: (d["internal"], d["kind"] != "usb", d["path"])))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_local_ipv4s_is_cached_briefly(self):
        calls = []
        real = app._local_ipv4s
        app._local_ipv4s = lambda: calls.append(1) or ["192.168.137.1"]
        try:
            app._IPS_CACHE.update(at=0.0, value=None)
            self.assertEqual(app.local_ipv4s(), ["192.168.137.1"])
            app.local_ipv4s()
            self.assertEqual(len(calls), 1)  # second call within 5 s reuses the answer
            app.local_ipv4s(0)
            self.assertEqual(len(calls), 2)  # max_age=0 forces a fresh look
        finally:
            app._local_ipv4s = real
            app._IPS_CACHE.update(at=0.0, value=None)

    def test_local_ipv4s_runs(self):
        ips = app.local_ipv4s()
        self.assertIsInstance(ips, list)
        for ip in ips:
            self.assertFalse(ip.startswith("127."))


NODE = shutil.which("node")

# Loads web/i18n.js with a tiny fake DOM, runs a few checks and prints its strings as JSON.
I18N_HARNESS = r"""
const fs = require("fs");
const store = {};
global.localStorage = { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } };
const el = () => ({ setAttribute() {}, appendChild() {}, addEventListener() {}, dataset: {}, children: [] });
global.document = { createElement: el, head: { appendChild() {} }, documentElement: {}, querySelectorAll: () => [] };
global.window = {};
eval(fs.readFileSync(process.argv[2], "utf8"));
const I = window.I18N, out = { checks: {} };
out.checks.start = I.lang();                                   // English until told otherwise
I.setDefault("bn"); out.checks.couple_default = I.lang();      // the couple's choice
I.setDefault("xx"); out.checks.unknown_default = I.lang();     // unknown: back to English
I.setDefault("bn"); I.set("hi"); I.setDefault("en");
out.checks.guest_wins = I.lang();                              // a guest's own choice beats the default
out.checks.stored = store["chg-lang"];
const p = { innerHTML: "" };
I.html(p, "thanks_named", { name: "<img src=x>" });
out.checks.escaped = p.innerHTML;
out.checks.count_one = I.n("sent_count", 1);
out.checks.count_many = I.n("sent_count", 3);
out.strings = I._strings;
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(NODE, "needs Node.js to check the page scripts")
class PageScriptTest(unittest.TestCase):
    """The pages' JavaScript parses, and every language has every string."""

    PAGES = ("guest.html", "welcome.html", "gallery.html", "print.html", "mine.html")

    @staticmethod
    def page(name):
        with open(os.path.join(app.WEB_DIR, name), encoding="utf-8") as fh:
            return fh.read()

    def test_every_page_script_parses(self):
        # A stray "//" once commented out half a line of gallery.html and the whole page stopped working.
        import re
        import subprocess
        tmp = tempfile.mkdtemp(prefix="chg-js-")
        try:
            files = []
            for name in sorted(os.listdir(app.WEB_DIR)):
                path = os.path.join(app.WEB_DIR, name)
                if name.endswith(".js"):
                    files.append(path)
                elif name.endswith(".html"):
                    code = "\n".join(re.findall(r"<script>(.*?)</script>", self.page(name), re.S))
                    path = os.path.join(tmp, name + ".js")
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(code)
                    files.append(path)
            for path in files:
                res = subprocess.run([NODE, "--check", path], capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(res.returncode, 0, "%s:\n%s" % (os.path.basename(path), res.stderr))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def run_harness(self):
        import subprocess
        tmp = tempfile.mkdtemp(prefix="chg-i18n-")
        try:
            script = os.path.join(tmp, "harness.js")
            with open(script, "w", encoding="utf-8") as fh:
                fh.write(I18N_HARNESS)
            res = subprocess.run([NODE, script, os.path.join(app.WEB_DIR, "i18n.js")],
                                 capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_language_choice_and_escaping(self):
        c = self.run_harness()["checks"]
        self.assertEqual((c["start"], c["couple_default"], c["unknown_default"]), ("en", "bn", "en"))
        self.assertEqual((c["guest_wins"], c["stored"]), ("hi", "hi"))
        self.assertIn("&lt;img src=x&gt;", c["escaped"])
        self.assertNotIn("<img", c["escaped"])
        self.assertEqual(c["count_one"], "1 फ़ाइल लैपटॉप तक पहुँच गई।")
        self.assertIn("3 फ़ाइलें", c["count_many"])

    def test_every_language_has_every_string(self):
        import re
        S = self.run_harness()["strings"]
        self.assertEqual(sorted(S), ["bn", "en", "hi"])
        # Static text in the pages (its English is the HTML itself) ...
        static = set()
        for name in self.PAGES:
            static |= set(re.findall(r'data-i18n(?:-ph|-aria)?="(\w+)"', self.page(name)))
        self.assertTrue(static)
        # ... and text the scripts build (English in i18n.js).
        needed = static | set(S["en"])
        for lang in ("bn", "hi"):
            self.assertEqual(sorted(needed - set(S[lang])), [], "missing in " + lang)
            self.assertEqual(sorted(set(S[lang]) - needed), [], "unused in " + lang)
            for key in S["en"]:  # same {placeholders}, or a value would go missing
                self.assertEqual(sorted(re.findall(r"\{\w+\}", S[lang][key])),
                                 sorted(re.findall(r"\{\w+\}", S["en"][key])), "%s.%s" % (lang, key))
        # Every key a page (or the guest shell) asks for exists.
        for name in self.PAGES + ("guest-ui.js",):
            page = self.page(name)
            used = re.findall(r'(?:\bt|I18N\.t)\(\s*"(\w+)"', page) + re.findall(r'I18N\.html\([^,]+,\s*"(\w+)"', page)
            used += re.findall(r'I18N\.tIn\([^,]+,\s*"(\w+)"', page)  # the printed cards
            self.assertTrue(used, name)
            for key in used:
                self.assertIn(key, S["en"], "%s uses %s" % (name, key))
            for key in re.findall(r'I18N\.n\("(\w+)"', page):
                self.assertIn(key + "_one", S["en"], name)
                self.assertIn(key + "_other", S["en"], name)


if __name__ == "__main__":
    unittest.main()
