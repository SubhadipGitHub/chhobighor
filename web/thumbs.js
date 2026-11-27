/* Chhobighor preview maker. Runs in the laptop's Review and Library pages.
 *
 * The server is standard-library Python and can't decode or resize JPEG/HEVC,
 * but the laptop's browser can. This worker asks the server which items still
 * need a small preview, draws each one onto a canvas (photos: the image, with
 * EXIF rotation applied by the browser; videos: a frame about 1 s in), and
 * posts the JPEG back. Guests' phones then load ~80 KB previews instead of
 * full-size photos, which keeps the hotspot free for uploads.
 *
 * The server leases each item to one page at a time, so several open pages
 * don't repeat the work. Items the browser can't decode (HEIC on Windows) are
 * reported as failed and not retried.
 */
(function () {
  "use strict";
  var EDGE = 480;        // short edge in px; enough for phone grids at 3x density
  var QUALITY = 0.8;
  var TIMEOUT = 20000;
  var busy = false;

  function draw(source, w, h) {
    var scale = Math.min(1, EDGE / Math.min(w, h));
    var cw = Math.max(1, Math.round(w * scale)), ch = Math.max(1, Math.round(h * scale));
    var c = document.createElement("canvas");
    c.width = cw; c.height = ch;
    c.getContext("2d").drawImage(source, 0, 0, cw, ch);
    return new Promise(function (resolve, reject) {
      c.toBlob(function (b) { if (b) resolve(b); else reject(new Error("encode")); }, "image/jpeg", QUALITY);
    });
  }

  function withTimeout(p, cleanup) {
    return new Promise(function (resolve, reject) {
      var t = setTimeout(function () { cleanup(); reject(new Error("timeout")); }, TIMEOUT);
      p.then(function (v) { clearTimeout(t); cleanup(); resolve(v); }, function (e) { clearTimeout(t); cleanup(); reject(e); });
    });
  }

  function photo(url) {
    var img = new Image();
    img.decoding = "async";
    var p = new Promise(function (resolve, reject) {
      img.onload = function () { draw(img, img.naturalWidth, img.naturalHeight).then(resolve, reject); };
      img.onerror = function () { reject(new Error("decode")); };
      img.src = url;
    });
    return withTimeout(p, function () { img.onload = img.onerror = null; img.removeAttribute("src"); });
  }

  function video(url) {
    var v = document.createElement("video");
    v.muted = true; v.playsInline = true; v.preload = "auto";
    var p = new Promise(function (resolve, reject) {
      v.addEventListener("loadedmetadata", function () {
        var d = isFinite(v.duration) ? v.duration : 0;
        v.currentTime = Math.min(1, d / 2);
      });
      v.addEventListener("seeked", function () {
        if (!v.videoWidth) return reject(new Error("no frame"));
        draw(v, v.videoWidth, v.videoHeight).then(resolve, reject);
      }, { once: true });
      v.addEventListener("error", function () { reject(new Error("decode")); });
      v.src = url;
    });
    // Release the connection and the file afterwards (Windows locks open files).
    return withTimeout(p, function () { v.pause(); v.removeAttribute("src"); v.load(); });
  }

  function send(id, blob) {
    return fetch("/api/thumbs/" + id, { method: "POST", headers: { "Content-Type": "image/jpeg" }, body: blob });
  }
  function fail(id) {
    return fetch("/api/thumbs/" + id + "/failed", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  }

  function round() {
    if (busy) return;
    busy = true;
    fetch("/api/thumbs/missing", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (j) {
      var chain = Promise.resolve();
      (j.items || []).forEach(function (it) {
        chain = chain.then(function () {
          return (it.kind === "video" ? video(it.url) : photo(it.url))
            .then(function (blob) { return send(it.id, blob); }, function () { return fail(it.id); })
            .catch(function () {});
        });
      });
      return chain.then(function () {
        window.dispatchEvent(new CustomEvent("chg-thumbs", { detail: { left: Math.max(0, (j.left || 0) - (j.items || []).length) } }));
        return (j.items || []).length;
      });
    }).catch(function () { return 0; }).then(function (did) {
      busy = false;
      setTimeout(round, did ? 300 : 8000);  // keep going while there is work; idle-poll otherwise
    });
  }

  setTimeout(round, 1500);  // let the page's own requests go first
})();
