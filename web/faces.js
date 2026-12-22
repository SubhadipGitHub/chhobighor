/* Chhobighor face reader for "Find me" and the Library's People view. Runs in the
 * laptop's Review and Library pages, next to thumbs.js, while either is switched on
 * in Settings (the server answers {off: true} otherwise).
 *
 * The server can't see faces; the laptop's browser can, with the vendored model
 * in /vendor/face/ (face-api.js and TensorFlow.js, loaded only when there is work).
 * The server hands out work through /api/faces/missing, leased to one page at a time:
 *  - a guest's selfie (queued oldest first: someone is waiting on their phone): the
 *    largest face's 128-number descriptor, with how big it is and whether anyone else is
 *    as close, goes to POST /api/selfie/<id>; the server judges it and deletes the selfie;
 *  - a photo: every face's box and descriptor go to POST /api/faces/<sha>;
 *  - a video: VIDEO_FRAMES frames (the one its preview shows, about 1 s in, and others
 *    spread through it). A face seen in several frames is kept once, where it is largest;
 *    its box gets a fifth number, the second it was seen at, so the Library can cut it out.
 * Photos are read at up to 1280 px, so faces in group shots are found. Faces smaller
 * than MIN_FACE px are left out: their descriptors match the wrong people too easily.
 *
 * Nothing leaves the laptop: the page talks only to the app on this laptop. A page in
 * a hidden tab is throttled hard by the browser, so this waits while the page is hidden.
 */
(function () {
  "use strict";
  // Leaving the page cancels image loads, and Safari reports those as errors. Never
  // report a failure then: a good photo would stay "can't be read" until a restart (and a
  // guest's selfie would be judged "no face"). Its lease runs out and it is tried again.
  var leaving = false;
  window.addEventListener("pagehide", function () { leaving = true; });
  window.addEventListener("beforeunload", function () { leaving = true; });
  window.addEventListener("pageshow", function () { leaving = false; });  // back from the browser's cache
  var EDGE = 1280;        // long edge photos are read at
  var MIN_FACE = 40;      // px at that size
  var MIN_SCORE = 0.6;    // detector confidence
  var TIMEOUT = 60000;    // per item; the first one also warms the model up
  var VIDEO_FRAMES = 6;   // frames read through a video
  var SAME = 0.42;        // one face in two frames of a video (the server's PEOPLE_SAME)
  var MAX_FACES = 60;     // the server's FACES_PER_PHOTO
  var model = null, busy = false, timer = null;
  function later(ms) { clearTimeout(timer); timer = setTimeout(round, ms); }

  function ready() {
    if (!model) {
      model = new Promise(function (resolve, reject) {
        if (window.faceapi) return resolve();
        var s = document.createElement("script");
        s.src = "/vendor/face/face-api.js";
        s.onload = function () { resolve(); };
        s.onerror = function () { reject(new Error("model")); };
        document.head.appendChild(s);
      }).then(function () {
        var f = window.faceapi, base = "/vendor/face";
        return Promise.all([f.nets.ssdMobilenetv1.loadFromUri(base), f.nets.faceLandmark68Net.loadFromUri(base),
                            f.nets.faceRecognitionNet.loadFromUri(base)])
          .then(function () { return f.tf.ready(); }).then(function () { return f; });
      });
      model.catch(function () { model = null; });  // try again on the next round
    }
    return model;
  }

  function withTimeout(p, cleanup) {
    return new Promise(function (resolve, reject) {
      var t = setTimeout(function () { cleanup(); reject(new Error("timeout")); }, TIMEOUT);
      p.then(function (v) { clearTimeout(t); cleanup(); resolve(v); }, function (e) { clearTimeout(t); cleanup(); reject(e); });
    });
  }

  // The photo on a canvas at up to EDGE px (EXIF rotation applied by the browser).
  function picture(url) {
    var img = new Image();
    var p = new Promise(function (resolve, reject) {
      img.onload = function () {
        var w = img.naturalWidth, h = img.naturalHeight, k = Math.min(1, EDGE / Math.max(w, h));
        var c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        resolve(c);
      };
      img.onerror = function () { reject(new Error("decode")); };
    });
    img.src = url;
    return withTimeout(p, function () { img.onload = img.onerror = null; img.removeAttribute("src"); });
  }

  // Frames of a video on canvases at up to EDGE px: [{c, t}], t the second each was at.
  function frames(url) {
    var v = document.createElement("video");
    v.muted = true; v.playsInline = true; v.preload = "auto";
    var p = new Promise(function (resolve, reject) {
      var out = [], times = null;
      function plan() {
        var d = isFinite(v.duration) ? v.duration : 0;
        times = [Math.max(0.01, Math.min(1, d / 2))];  // where thumbs.js takes the preview
        for (var k = 1; k < VIDEO_FRAMES; k++) {
          var at = d * k / VIDEO_FRAMES;
          if (at - times[times.length - 1] > 0.5) times.push(at);
        }
        v.currentTime = times.shift();
      }
      v.onerror = function () { reject(new Error("decode")); };
      v.onloadedmetadata = function () {
        if (isFinite(v.duration)) plan();
        else v.currentTime = 1e9;  // a WebM with no length in its header: seeking to the end finds it
      };
      v.onseeked = function () {
        if (!times) return plan();
        var w = v.videoWidth, h = v.videoHeight;
        if (!w || !h) return reject(new Error("decode"));  // sound only: e.g. HEVC this browser can't play
        var k = Math.min(1, EDGE / Math.max(w, h)), c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
        c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
        out.push({ c: c, t: Math.round(v.currentTime * 100) / 100 });
        if (times.length) v.currentTime = times.shift(); else resolve(out);
      };
    });
    v.src = url;
    return withTimeout(p, function () {
      v.onloadedmetadata = v.onseeked = v.onerror = null; v.removeAttribute("src"); v.load();
    });
  }

  function dist(a, b) { var s = 0; for (var i = 0; i < a.length; i++) { var x = a[i] - b[i]; s += x * x; } return Math.sqrt(s); }

  function faces(f, canvas) {
    return f.detectAllFaces(canvas, new f.SsdMobilenetv1Options({ minConfidence: MIN_SCORE, maxResults: 60 }))
      .withFaceLandmarks().withFaceDescriptors().then(function (found) {
        return found.filter(function (x) { return Math.min(x.detection.box.width, x.detection.box.height) >= MIN_FACE; });
      });
  }

  // 128 float32 as base64 (little-endian, as every laptop is): what the server stores.
  function packed(desc) {
    var u8 = new Uint8Array(desc.buffer, desc.byteOffset, 512), s = "";
    for (var i = 0; i < u8.length; i++) s += String.fromCharCode(u8[i]);
    return btoa(s);
  }
  function unit(v) { return Math.round(Math.min(1, Math.max(0, v)) * 10000) / 10000; }

  function post(url, body) {
    return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  }

  function readPhoto(f, it) {
    return picture(it.url).then(function (c) {
      return faces(f, c).then(function (found) {
        return post("/api/faces/" + it.id, { faces: found.map(function (x) {
          var b = x.detection.box;
          return { b: [unit(b.x / c.width), unit(b.y / c.height), unit(b.width / c.width), unit(b.height / c.height)],
                   d: packed(x.descriptor) };
        }) });
      });
    }, function (e) {
      if (e.message === "decode" && !leaving) return post("/api/faces/" + it.id, { failed: true });  // e.g. HEIC on Windows
      // a timeout: the lease runs out and the photo is tried again later
    });
  }

  function readVideo(f, it) {
    return frames(it.url).then(function (list) {
      var kept = [], chain = Promise.resolve();  // one per face: the largest sighting
      list.forEach(function (fr) {
        chain = chain.then(function () {
          return faces(f, fr.c).then(function (found) {
            found.forEach(function (x) {
              var e = { x: x, t: fr.t, w: fr.c.width, h: fr.c.height }, same = -1;
              for (var i = 0; i < kept.length && same < 0; i++) if (dist(kept[i].x.descriptor, x.descriptor) < SAME) same = i;
              if (same < 0) kept.push(e);
              else if (x.detection.box.area > kept[same].x.detection.box.area) kept[same] = e;
            });
          });
        });
      });
      return chain.then(function () {
        kept.sort(function (a, b) { return b.x.detection.box.area - a.x.detection.box.area; });
        return post("/api/faces/" + it.id, { faces: kept.slice(0, MAX_FACES).map(function (e) {
          var b = e.x.detection.box;
          return { b: [unit(b.x / e.w), unit(b.y / e.h), unit(b.width / e.w), unit(b.height / e.h), e.t],
                   d: packed(e.x.descriptor) };
        }) });
      });
    }, function (e) {
      if (e.message === "decode" && !leaving) return post("/api/faces/" + it.id, { failed: true });
    });
  }

  function readSelfie(f, it) {
    return picture(it.url).then(function (c) {
      return faces(f, c).then(function (found) {
        if (!found.length) return post("/api/selfie/" + it.selfie, { failed: true });
        found.sort(function (a, b) { return b.detection.box.area - a.detection.box.area; });  // the guest, not a friend behind
        // The server judges it (selfie_verdict): face big enough, nobody else as close.
        return post("/api/selfie/" + it.selfie, { d: packed(found[0].descriptor), faces: found.length,
          ratio: found[0].detection.box.width / c.width,
          second: found.length > 1 ? found[1].detection.box.area / found[0].detection.box.area : 0 });
      });
    }, function (e) {
      if (e.message === "decode" && !leaving) return post("/api/selfie/" + it.selfie, { failed: true });
    });
  }

  function round() {
    if (busy) return;
    if (document.hidden) return later(5000);
    busy = true;
    var left = 0;
    fetch("/api/faces/missing", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (j) {
      var items = j.items || [];
      left = Math.max(0, (j.left || 0) - items.length);
      if (j.off) return -1;
      if (!items.length) return 0;
      return ready().then(function (f) {
        var chain = Promise.resolve();
        items.forEach(function (it) {
          chain = chain.then(function () {
            return it.selfie ? readSelfie(f, it) : it.kind === "video" ? readVideo(f, it) : readPhoto(f, it);
          }).catch(function () {});
        });
        return chain.then(function () { return items.length; });
      });
    }).catch(function () { return 0; }).then(function (did) {
      busy = false;
      window.dispatchEvent(new CustomEvent("chg-faces", { detail: { left: left, off: did < 0 } }));
      // keep going while there is work; otherwise look again soon (a selfie may come in)
      later(did > 0 ? 100 : did < 0 ? 30000 : 5000);
    });
  }

  document.addEventListener("visibilitychange", function () { if (!document.hidden && !busy) later(500); });
  later(4000);  // after the page's own requests and thumbs.js
})();
