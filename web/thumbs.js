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
 *
 * While a photo is on the canvas anyway, it is also measured for Review's
 * "Looks blurry" and "Similar" (measure() below): a sharpness score, a 64-bit
 * dHash and a 4x4 colour grid, sent with the preview as X-Sharp / X-DHash / X-Colors. Photos that already
 * have a preview are measured from it (the server leases them with measure: true)
 * and posted to /api/quality/<sha>.
 */
(function () {
  "use strict";
  var EDGE = 480;        // short edge in px; enough for phone grids at 3x density
  var QUALITY = 0.8;
  var TIMEOUT = 20000;
  // Leaving the page cancels image loads, and Safari reports those as errors. Never
  // report a failure then: a good photo would stay "can't be read" until a restart (and a
  // guest's selfie would be judged "no face"). Its lease runs out and it is tried again.
  var leaving = false;
  window.addEventListener("pagehide", function () { leaving = true; });
  window.addEventListener("beforeunload", function () { leaving = true; });
  window.addEventListener("pageshow", function () { leaving = false; });  // back from the browser's cache
  var busy = false;
  var WORK = 512;        // photos are measured at this long edge, whatever their source

  // Sharpness: the Laplacian's variance in each cell of an 8x8 grid, averaged over the
  // 4 sharpest cells, so a sharp face against a soft background still counts as sharp.
  // dHash: a 9x8 greyscale thumbnail, one bit per "is the right pixel brighter".
  // Colours: the average colour of each cell of a 4x4 grid (two different scenes can
  // share a dHash when their light and dark parts line up; they rarely share colours).
  function measure(source, w, h) {
    var k = Math.min(1, WORK / Math.max(w, h));
    var cw = Math.max(16, Math.round(w * k)), ch = Math.max(16, Math.round(h * k));
    var c = document.createElement("canvas"); c.width = cw; c.height = ch;
    var x = c.getContext("2d", { willReadFrequently: true });
    x.imageSmoothingQuality = "high";
    x.drawImage(source, 0, 0, cw, ch);
    var px = x.getImageData(0, 0, cw, ch).data, g = new Float32Array(cw * ch), i, j;
    for (i = 0, j = 0; i < g.length; i++, j += 4) g[i] = 0.299 * px[j] + 0.587 * px[j + 1] + 0.114 * px[j + 2];
    var N = 8, sum = new Float64Array(N * N), sq = new Float64Array(N * N), cnt = new Float64Array(N * N);
    for (var yy = 1; yy < ch - 1; yy++) {
      var row = Math.min(N - 1, (yy * N / ch) | 0) * N;
      for (var xx = 1; xx < cw - 1; xx++) {
        var p = yy * cw + xx, l = 4 * g[p] - g[p - 1] - g[p + 1] - g[p - cw] - g[p + cw];
        var cell = row + Math.min(N - 1, (xx * N / cw) | 0);
        sum[cell] += l; sq[cell] += l * l; cnt[cell]++;
      }
    }
    var vars = [];
    for (i = 0; i < N * N; i++) if (cnt[i]) { var m = sum[i] / cnt[i]; vars.push(sq[i] / cnt[i] - m * m); }
    vars.sort(function (a, b) { return b - a; });
    var top = vars.slice(0, 4), sharp = 0;
    top.forEach(function (v) { sharp += v / top.length; });
    // Shrink in halves first, so the 9x8 image averages the photo instead of sampling a few pixels.
    var src = c, sw = cw, sh = ch;
    while (sw > 36 || sh > 32) {
      var nw = Math.max(9, sw >> 1), nh = Math.max(8, sh >> 1), half = document.createElement("canvas");
      half.width = nw; half.height = nh;
      var hx = half.getContext("2d"); hx.imageSmoothingQuality = "high"; hx.drawImage(src, 0, 0, nw, nh);
      src = half; sw = nw; sh = nh;
    }
    var d = document.createElement("canvas"); d.width = 9; d.height = 8;
    var dx = d.getContext("2d", { willReadFrequently: true }); dx.imageSmoothingQuality = "high";
    dx.drawImage(src, 0, 0, 9, 8);
    var dp = dx.getImageData(0, 0, 9, 8).data, hex = "", nib = 0, bits = 0;
    function grey(o) { return 0.299 * dp[o] + 0.587 * dp[o + 1] + 0.114 * dp[o + 2]; }
    for (var r = 0; r < 8; r++) for (var col = 0; col < 8; col++) {
      var a = (r * 9 + col) * 4;
      nib = (nib << 1) | (grey(a) < grey(a + 4) ? 1 : 0);
      if (++bits === 4) { hex += nib.toString(16); nib = 0; bits = 0; }
    }
    while (sw > 8 || sh > 8) {
      var qw = Math.max(4, sw >> 1), qh = Math.max(4, sh >> 1), q = document.createElement("canvas");
      q.width = qw; q.height = qh;
      var qx = q.getContext("2d"); qx.imageSmoothingQuality = "high"; qx.drawImage(src, 0, 0, qw, qh);
      src = q; sw = qw; sh = qh;
    }
    var e = document.createElement("canvas"); e.width = 4; e.height = 4;
    var ex = e.getContext("2d", { willReadFrequently: true }); ex.imageSmoothingQuality = "high";
    ex.drawImage(src, 0, 0, 4, 4);
    var ep = ex.getImageData(0, 0, 4, 4).data, colors = "";
    for (i = 0; i < 64; i++) if (i % 4 !== 3) colors += (ep[i] < 16 ? "0" : "") + ep[i].toString(16);
    return { sharp: Math.round(sharp * 10) / 10, dhash: hex, colors: colors };
  }
  window.chgMeasure = measure;  // for checking the thresholds by hand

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

  // Resolves to { blob, q } (q: the measurements, or null when measuring failed).
  function photo(url) {
    var img = new Image();
    img.decoding = "async";
    var p = new Promise(function (resolve, reject) {
      img.onload = function () {
        var q = null;
        try { q = measure(img, img.naturalWidth, img.naturalHeight); } catch (e) {}
        draw(img, img.naturalWidth, img.naturalHeight).then(function (blob) { resolve({ blob: blob, q: q }); }, reject);
      };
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
        draw(v, v.videoWidth, v.videoHeight).then(function (blob) { resolve({ blob: blob, q: null }); }, reject);
      }, { once: true });
      v.addEventListener("error", function () { reject(new Error("decode")); });
      v.src = url;
    });
    // Release the connection and the file afterwards (Windows locks open files).
    return withTimeout(p, function () { v.pause(); v.removeAttribute("src"); v.load(); });
  }

  // A timeout isn't a broken file: a busy or background tab can be slow. Don't report it,
  // so the server's lease runs out and the item is tried again; only real decode errors stick.
  function slow(e) { return !!e && e.message === "timeout"; }

  function send(id, res) {
    var h = { "Content-Type": "image/jpeg" };
    if (res.q) { h["X-Sharp"] = String(res.q.sharp); h["X-DHash"] = res.q.dhash; h["X-Colors"] = res.q.colors; }
    return fetch("/api/thumbs/" + id, { method: "POST", headers: h, body: res.blob });
  }
  // A photo that already has a preview: measure the preview, no new picture.
  function measureOnly(it) {
    var img = new Image();
    img.decoding = "async";
    var p = new Promise(function (resolve, reject) {
      img.onload = function () { try { resolve(measure(img, img.naturalWidth, img.naturalHeight)); } catch (e) { reject(e); } };
      img.onerror = function () { reject(new Error("decode")); };
      img.src = it.url;
    });
    function post(body) {
      return fetch("/api/quality/" + it.id, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    }
    return withTimeout(p, function () { img.onload = img.onerror = null; img.removeAttribute("src"); })
      .then(post, function (e) { if (!slow(e) && !leaving) return post({ failed: true }); });
  }
  function fail(id) {
    if (leaving) return Promise.resolve();
    return fetch("/api/thumbs/" + id + "/failed", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  }

  function round() {
    if (busy) return;
    busy = true;
    fetch("/api/thumbs/missing", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (j) {
      var chain = Promise.resolve();
      (j.items || []).forEach(function (it) {
        chain = chain.then(function () {
          if (it.measure) return measureOnly(it).catch(function () {});
          return (it.kind === "video" ? video(it.url) : photo(it.url))
            .then(function (res) { return send(it.id, res); }, function (e) { if (!slow(e)) return fail(it.id); })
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
