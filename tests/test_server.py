"""Tests for the stage-1 upload server. Run: python -m unittest discover -s tests -v"""

import hashlib
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from urllib.parse import quote

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import chhobighor as app  # noqa: E402

CFG = dict(app.DEFAULT_CONFIG, couple="Sneha & Subhadip", events=["Haldi", "Bibaho"],
           wifi_name="SS-WeddingWall", wifi_password="shubhobibaho", max_file_mb=20)
ANDROID_UA = "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Mobile Safari/537.36"
REAL_IS_LAPTOP = app.Handler.is_laptop
IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="chg-test-")
        cls.srv, cls.app = app.start_server(CFG, 18765, cls.tmp)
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

    def chunk(self, uid, offset, total, data, name="IMG_1.jpg", guest="Riya", ftype="", ua=ANDROID_UA):
        h = {"X-Upload-Id": uid, "X-Offset": str(offset), "X-File-Size": str(total),
             "X-File-Name": quote(name), "X-Guest-Name": quote(guest), "X-Guest-Event": quote("Haldi"),
             "X-Guest-Note": quote("Turmeric fight"), "User-Agent": ua,
             "Content-Type": "application/octet-stream", "X-File-Type": ftype}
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
                     "/api/items", "/api/items?status=approved", "/api/wall", "/media/" + sha):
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
        for page, marker in (("/review", b"<title>Review"), ("/wall", b"<title>TV wall")):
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

    def test_index_rebuilds_from_disk(self):
        sha = self.upload()
        self.move([sha], "approved")
        fresh = app.Store(self.tmp, 1024)
        self.assertEqual(fresh.items[sha]["meta"]["status"], "approved")
        self.assertEqual(fresh.counts(), self.store.counts())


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

    def test_local_ipv4s_runs(self):
        ips = app.local_ipv4s()
        self.assertIsInstance(ips, list)
        for ip in ips:
            self.assertFalse(ip.startswith("127."))


if __name__ == "__main__":
    unittest.main()
