/* Chhobighor photo layout, shared by the TV wall's collages and the album pages.
 *
 * packLayout(aspectRatios, W, H, gap) places photos with the given width/height
 * ratios inside a W x H box, in order, never cropping and never distorting: it
 * tries every way of splitting them into rows (and into columns), keeps exact
 * aspect ratios, and picks the split that gives the photos the most area. The
 * block is centred, and so is each row or column. Returns [{x, y, w, h}] in the
 * same units as W and H. Fuzz-checked in a browser (no overlap, inside the box,
 * exact aspect). The number of splits doubles with each photo: fine up to ~10.
 */
(function () {
  "use strict";
  function compositions(n) {
    if (!n) return [[]];
    var out = [];
    for (var k = 1; k <= n; k++) compositions(n - k).forEach(function (rest) { out.push([k].concat(rest)); });
    return out;
  }
  function packLayout(ars, W, H, gap) {
    var best = null;
    compositions(ars.length).forEach(function (parts) {
      [false, true].forEach(function (cols) {
        var L = cols ? H : W, M = cols ? W : H, i = 0, lines = [], sum = 0;
        parts.forEach(function (k) {
          var a = ars.slice(i, i + k), s = 0; i += k;
          a.forEach(function (r) { s += cols ? 1 / r : r; });
          var t = (L - gap * (k - 1)) / s;  // row height (or column width) when the line is full
          lines.push({ a: a, t: t }); sum += t;
        });
        var scale = Math.min(1, (M - gap * (lines.length - 1)) / sum), area = 0;
        if (scale <= 0) return;
        lines.forEach(function (ln) { var t = ln.t * scale; ln.a.forEach(function (r) { area += cols ? t * t / r : t * t * r; }); });
        if (!best || area > best.area * 1.001) best = { area: area, cols: cols, lines: lines, scale: scale };
      });
    });
    var rects = [], b = best, L = b.cols ? H : W, M = b.cols ? W : H, total = gap * (b.lines.length - 1);
    b.lines.forEach(function (ln) { total += ln.t * b.scale; });
    var pos = (M - total) / 2;  // centre the block
    b.lines.forEach(function (ln) {
      var t = ln.t * b.scale, len = gap * (ln.a.length - 1);
      ln.a.forEach(function (r) { len += b.cols ? t / r : t * r; });
      var along = (L - len) / 2;  // centre each line
      ln.a.forEach(function (r) {
        var size = b.cols ? t / r : t * r;
        rects.push(b.cols ? { x: pos, y: along, w: t, h: size } : { x: along, y: pos, w: size, h: t });
        along += size + gap;
      });
      pos += t + gap;
    });
    return rects;
  }
  window.ChgLayout = { packLayout: packLayout };
})();
