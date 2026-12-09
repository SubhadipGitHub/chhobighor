/* Chhobighor laptop UI kit (window.UI). Plain ES5, no build, works offline.
 *
 *   UI.icon("star")                 SVG markup for an icon; <x data-icon="star"> gets one added
 *   UI.toast(msg, {type, action, onAction, timeout})   type: "ok" (default), "err", "info"
 *   UI.busy(button, promise)        spinner + disabled until the promise settles
 *   UI.api(url[, body][, opts])     fetch JSON (POST when body given); errors become toasts
 *   UI.activity()                   started automatically: a pill while an import or backup runs,
 *                                   or a quiet one while a folder is watched
 *   UI.shell()                      started automatically: <header id="shell"> becomes the top bar
 *                                   (laal-paar band, brand, screens, More, Open TV wall), with
 *                                   <body data-page="review|library|..."> marking the current screen
 *   UI.status(fn)                   /api/status every 6 s while visible (counts, backup, Find me
 *                                   queue, address...): the Review badge, and pages that listen
 *   <p data-more="How this works">  becomes a small "?" button that opens the paragraph as a popover
 */
(function () {
  "use strict";

  // 24x24 line icons, drawn for this app.
  var P = {
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    alert: '<path d="M12 3.5L2.5 20h19z"/><path d="M12 10v4.5M12 17.5v.01"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/>',
    star: '<path d="M12 3.2l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 17l-5.4 2.9 1.1-6.1-4.5-4.2 6.1-.8z"/>',
    music: '<path d="M9 18V5.5l11-2V16"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    volume: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M15.5 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11"/>',
    mute: '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M16 9.5l5 5M21 9.5l-5 5"/>',
    upload: '<path d="M12 15V4M7 9l5-5 5 5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
    download: '<path d="M12 4v11M7 10l5 5 5-5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
    folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 16l-5-5-9 9"/>',
    video: '<rect x="3" y="6" width="12" height="12" rx="2"/><path d="M15 10l6-3.5v11L15 14"/>',
    play: '<path d="M8 5.5v13l10-6.5z"/>',
    refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6"/>',
    undo: '<path d="M9 14L4 9l5-5M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    tv: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/>',
    settings: '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.8 16a5 5 0 0 1 6.4 0M12 19.5v.01"/>',
    usb: '<path d="M8 3h8v6H8zM6 9h12v10a3 3 0 0 1-3 3H9a3 3 0 0 1-3-3z"/><path d="M10.5 5.5v1M13.5 5.5v1"/>',
    grid: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a6.5 6.5 0 0 1 3.5 5.5"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    print: '<path d="M7 9V3h10v6M7 17H5a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-2"/><path d="M7 14h10v7H7z"/>',
    qr: '<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2M18 18h2v2M14 18h2M18 14h2"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.6M12 17h.01"/>',
    more: '<circle cx="5.5" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="18.5" cy="12" r="1.2"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    heart: '<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>',
    camera: '<path d="M4 8h3l2-2.5h6L17 8h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z"/><circle cx="12" cy="13" r="3.5"/>',
    face: '<circle cx="12" cy="10" r="3.4"/><path d="M6 19.5c1.3-2.9 3.4-4.3 6-4.3s4.7 1.4 6 4.3"/><path d="M3 7.5v-3A1.5 1.5 0 0 1 4.5 3h3M16.5 3h3A1.5 1.5 0 0 1 21 4.5v3M21 16.5v3a1.5 1.5 0 0 1-1.5 1.5h-3M7.5 21h-3A1.5 1.5 0 0 1 3 19.5v-3"/>'
  };
  var FILLED = { play: 1 };

  function icon(name, cls) {
    var body = P[name];
    if (!body) return "";
    return '<svg class="ui-ico' + (FILLED[name] ? " fill" : "") + (cls ? " " + cls : "") +
      '" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + body + "</svg>";
  }

  // <button data-icon="star">Favourite</button> -> the icon is added in front, once.
  function decorate(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll("[data-icon]:not([data-iconed])"), function (el) {
      el.setAttribute("data-iconed", "");
      el.insertAdjacentHTML("afterbegin", icon(el.getAttribute("data-icon")));
    });
  }

  // ---- toasts
  var stack = null;
  function toast(msg, opts) {
    if (typeof opts === "string") opts = { type: opts };
    opts = opts || {};
    var type = opts.type || "ok";
    if (!stack) {
      stack = document.createElement("div"); stack.className = "ui-toasts";
      stack.setAttribute("role", "status"); stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    var t = document.createElement("div"); t.className = "ui-toast " + type;
    if (type === "err") t.setAttribute("role", "alert");
    t.innerHTML = icon(type === "err" ? "alert" : type === "info" ? "info" : "check");
    var m = document.createElement("span"); m.className = "msg"; m.textContent = msg; t.appendChild(m);
    var timer = null;
    function close() {
      if (!t.parentNode) return;
      clearTimeout(timer); t.classList.add("out");
      setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 200);
    }
    if (opts.action && opts.onAction) {
      var a = document.createElement("button"); a.type = "button"; a.textContent = opts.action;
      a.addEventListener("click", function () { close(); opts.onAction(); });
      t.appendChild(a);
    }
    var x = document.createElement("button"); x.type = "button"; x.className = "x";
    x.setAttribute("aria-label", "Dismiss"); x.innerHTML = icon("x");
    x.addEventListener("click", close); t.appendChild(x);
    stack.appendChild(t);
    while (stack.children.length > 3) stack.removeChild(stack.firstChild);
    var ms = opts.timeout || (opts.action ? 9000 : type === "err" ? 7000 : 4000);
    timer = setTimeout(close, ms);
    t.addEventListener("mouseenter", function () { clearTimeout(timer); });
    t.addEventListener("mouseleave", function () { timer = setTimeout(close, 2500); });
    return { close: close, el: t };
  }

  // ---- busy buttons
  function busy(btn, promise) {
    if (!btn) return promise;
    btn.classList.add("is-busy"); btn.disabled = true; btn.setAttribute("aria-busy", "true");
    var spin = document.createElement("span"); spin.className = "ui-spin"; spin.setAttribute("aria-hidden", "true");
    var ico = btn.querySelector(".ui-ico");
    if (ico) ico.style.display = "none";
    btn.insertBefore(spin, btn.firstChild);
    function done() {
      btn.classList.remove("is-busy"); btn.disabled = false; btn.removeAttribute("aria-busy");
      if (spin.parentNode) spin.parentNode.removeChild(spin);
      if (ico) ico.style.display = "";
    }
    return Promise.resolve(promise).then(function (v) { done(); return v; }, function (e) { done(); throw e; });
  }

  // ---- JSON requests
  var DOWN = "The app isn’t responding. Is it still running?";
  // api(url) GETs; api(url, body) POSTs JSON; api(url, undefined, {quiet: true}) GETs without an error toast.
  function api(url, body, opts) {
    opts = opts || {};
    var init = body === undefined ? { cache: "no-store" }
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    return fetch(url, init).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (!r.ok) { var e = new Error(j.error || "That didn’t work (" + r.status + ")."); e.status = r.status; e.body = j; throw e; }
        return j;
      });
    }, function () { throw new Error(DOWN); }).catch(function (e) {
      if (!opts.quiet) toast(e.message, { type: "err" });
      throw e;
    });
  }

  // ---- background work pill (folder import, USB backup)
  var pill = null, seen = {}, pillTimer = null;
  function fmtGB(b) { return b >= 1073741824 ? (b / 1073741824).toFixed(1) + " GB" : Math.max(1, Math.round(b / 1048576)) + " MB"; }
  function showPill(kind, text, pct, href) {
    if (!pill) {
      pill = document.createElement("a"); pill.className = "ui-activity";
      pill.innerHTML = '<span class="ui-spin" aria-hidden="true"></span><span class="t"></span><span class="bar" aria-hidden="true"><i></i></span>';
      pill.setAttribute("aria-live", "polite");
      document.body.appendChild(pill);
    }
    pill.href = href; pill.dataset.kind = kind;
    pill.querySelector(".ui-spin").classList.toggle("away", kind === "watch" && pct < 0);
    pill.querySelector(".t").textContent = text;
    pill.querySelector(".bar i").style.width = Math.max(4, Math.min(100, pct)).toFixed(0) + "%";
  }
  function hidePill() { if (pill && pill.parentNode) pill.parentNode.removeChild(pill); pill = null; }

  function activity() {
    clearTimeout(pillTimer);
    var skip = (document.body && document.body.getAttribute("data-activity-skip")) || "";
    if (document.hidden) { pillTimer = setTimeout(activity, 4000); return; }
    Promise.all([
      fetch("/api/import/status", { cache: "no-store" }).then(function (r) { return r.json(); }).catch(function () { return {}; }),
      fetch("/api/backup?state=1", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (j) { return j.state || {}; }).catch(function () { return {}; })
    ]).then(function (res) {
      var im = res[0] || {}, bk = res[1] || {}, running = false;
      var idle = im.running && im.watch && im.phase === "watching";  // watching, nothing to copy right now
      if (im.running && !idle && skip.indexOf("import") < 0) {
        running = true;
        var tot = im.files_total || 0;
        showPill("import", im.watch ? "Watch folder: copying " + im.files + " of " + tot
          : im.phase === "scanning" ? "Import: finding photos… " + tot + " so far"
          : "Importing " + im.files + " of " + tot + (im.bytes_total ? " · " + fmtGB(im.bytes) + " of " + fmtGB(im.bytes_total) : ""),
          im.bytes_total ? im.bytes * 100 / im.bytes_total : tot ? im.files * 100 / tot : 0, "/import");
      } else if (bk.running && skip.indexOf("backup") < 0) {
        running = true;
        showPill("backup", "Backing up " + (bk.files || 0) + " of " + (bk.files_total || 0) + " · keep the drive in",
          bk.bytes_total ? bk.bytes * 100 / bk.bytes_total : 0, "/library#backup");
      } else if (idle && skip.indexOf("import") < 0) {
        showPill("watch", im.missing ? "Watch folder isn’t there (drive unplugged?)"
          : "Watching folder · " + (im.added || 0) + " added" + (im.waiting ? " · " + im.waiting + " saving" : ""),
          im.missing ? -1 : 100, "/import");
      } else hidePill();
      // A finish this page watched happen gets a toast.
      if (seen.import && !im.running && skip.indexOf("import") < 0) {
        if (im.watch && im.stopped) toast("Stopped watching the folder: " + im.added + " added.", { type: "info" });
        else if (im.watch) toast("The watch folder stopped: " + ((im.errors || []).slice(-1)[0] || {}).error, { type: "err", action: "Details", onAction: function () { location.href = "/import"; } });
        else if (im.stopped) toast("Import stopped: " + im.added + " added. Start it again to carry on; nothing is copied twice.", { type: "info" });
        else if (im.failed && !im.added) toast("Import finished with problems: " + im.failed + " couldn’t be copied.", { type: "err", action: "Details", onAction: function () { location.href = "/import"; } });
        else toast("Import finished: " + im.added + " added" + (im.duplicates ? ", " + im.duplicates + " already here" : "") + (im.failed ? ", " + im.failed + " failed" : "") + ".",
          { action: im.dest === "approved" ? "Library" : "Review", onAction: function () { location.href = im.dest === "approved" ? "/library" : "/review"; } });
      }
      if (seen.backup && !bk.running && skip.indexOf("backup") < 0) {
        if (bk.error) toast(bk.error, { type: "err" }); else if (bk.done) toast("Backup finished. Safe to unplug the drive.");
      }
      seen = { import: !!im.running, backup: !!bk.running };
      pillTimer = setTimeout(activity, running ? 1500 : 5000);
    });
  }


  // ---- the top bar: the same on every laptop screen (<header id="shell">)
  var MARK = '<svg class="ui-mark" viewBox="0 0 120 120" aria-hidden="true"><path d="M22 108V52a38 38 0 0 1 76 0v56z" fill="#242C52" stroke="#C4302B" stroke-width="7" stroke-dasharray="9 7" stroke-linecap="round"/><circle cx="60" cy="70" r="16" fill="#F2A93B"/><path d="M34 88h52" stroke="#F2A93B" stroke-width="7" stroke-linecap="round"/></svg>';
  var SCREENS = [["review", "/review", "check", "Review"], ["library", "/library", "grid", "Library"],
                 ["import", "/import", "upload", "Import"], ["check", "/check", "wifi", "Network"],
                 ["setup", "/setup", "settings", "Settings"]];
  var MORE = [["album", "/album", "image", "Album pages", 0], ["reel", "/reel", "video", "Highlight reel", 0],
              ["share", "/share", "qr", "Join screen (QR codes)", 1], ["print", "/print", "print", "Print table cards", 1]];
  function link(sc, here, cls) {
    return '<a class="' + cls + '" href="' + sc[1] + '"' + (sc[4] ? ' target="_blank" rel="noopener"' : "") +
      (sc[0] === here ? ' aria-current="page"' : "") + ' title="' + sc[3] + '">' + icon(sc[2]) + "<span>" + sc[3] + "</span>" +
      (sc[0] === "review" ? '<b class="ui-badge" id="shellBadge" hidden></b>' : "") + "</a>";
  }
  function shell() {
    var h = document.getElementById("shell");
    if (!h) return;
    var here = (document.body && document.body.getAttribute("data-page")) || "";
    var inMore = MORE.some(function (m) { return m[0] === here; });
    h.className = "ui-shell";
    h.innerHTML = '<div class="laalpaar" aria-hidden="true"></div><div class="ui-bar">' +
      '<a class="ui-brand" href="/review" title="Chhobighor">' + MARK + '<span class="ui-word"><b>Chhobighor</b><small lang="bn">ছবিঘর</small></span></a>' +
      '<nav id="nav" aria-label="Laptop screens">' + SCREENS.map(function (sc) { return link(sc, here, "ui-tab"); }).join("") +
      '<div class="ui-more"><button type="button" class="ui-tab" id="shellMore" aria-haspopup="true" aria-expanded="false"' +
      (inMore ? ' aria-current="page"' : "") + ">" + icon("more") + "<span>More</span></button>" +
      '<div class="ui-menu" id="shellMenu" hidden>' + MORE.map(function (sc) { return link(sc, here, "ui-item"); }).join("") + "</div></div></nav>" +
      '<a class="ui-wall" href="/wall" target="_blank" rel="noopener">' + icon("tv") + "<span>Open TV wall</span></a>" +
      '<button type="button" class="ui-menubtn" id="shellBurger" aria-label="All screens" aria-expanded="false">' + icon("menu") + "</button></div>";
    var more = document.getElementById("shellMore"), menu = document.getElementById("shellMenu");
    function openMenu(on) { menu.hidden = !on; more.setAttribute("aria-expanded", String(on)); }
    more.addEventListener("click", function (e) { e.stopPropagation(); openMenu(menu.hidden); });
    document.addEventListener("click", function (e) { if (!menu.hidden && !menu.contains(e.target)) openMenu(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { openMenu(false); h.classList.remove("open"); } });
    var burger = document.getElementById("shellBurger");
    burger.addEventListener("click", function () {
      var on = !h.classList.contains("open");
      h.classList.toggle("open", on); burger.setAttribute("aria-expanded", String(on));
    });
    status(function (st) {
      var b = document.getElementById("shellBadge"), n = (st.counts || {}).review || 0;
      if (!b) return;
      b.hidden = !n; b.textContent = n > 99 ? "99+" : String(n);
      b.title = n + (n === 1 ? " photo or video" : " photos and videos") + " to review";
    });
  }

  // ---- /api/status for the top bar and whoever listens (one poll for the page)
  var statusFns = [], statusTimer = null, lastStatus = null;
  function status(fn) {
    statusFns.push(fn);
    if (lastStatus) { try { fn(lastStatus); } catch (e) {} }
    if (statusFns.length === 1) pollStatus();
  }
  function pollStatus() {
    clearTimeout(statusTimer);
    if (document.hidden) { statusTimer = setTimeout(pollStatus, 6000); return; }
    fetch("/api/status", { cache: "no-store" }).then(function (r) { return r.json(); }).then(function (st) {
      lastStatus = st;
      statusFns.forEach(function (fn) { try { fn(st); } catch (e) {} });
    }).catch(function () {}).then(function () { statusTimer = setTimeout(pollStatus, 6000); });
  }

  // ---- <p data-more="Label">: long help tucked behind a small button, shown as a popover
  var openPop = null;
  function closePop() { if (openPop) { openPop.btn.setAttribute("aria-expanded", "false"); openPop.box.hidden = true; openPop = null; } }
  function helpers(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll("[data-more]:not([data-mored])"), function (el, k) {
      el.setAttribute("data-mored", "");
      var id = el.id || ("more" + Math.random().toString(36).slice(2, 8));
      el.id = id;
      var btn = document.createElement("button");
      btn.type = "button"; btn.className = "ui-q"; btn.setAttribute("aria-expanded", "false"); btn.setAttribute("aria-controls", id);
      btn.innerHTML = icon("help") + "<span>" + (el.getAttribute("data-more") || "More about this") + "</span>";
      el.parentNode.insertBefore(btn, el);
      el.classList.add("ui-pop"); el.hidden = true; el.setAttribute("role", "note");
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        var was = openPop && openPop.box === el;
        closePop();
        if (was) return;
        el.hidden = false; btn.setAttribute("aria-expanded", "true"); openPop = { btn: btn, box: el };
      });
    });
  }
  document.addEventListener("click", function (e) { if (openPop && !openPop.box.contains(e.target)) closePop(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && openPop) { var b = openPop.btn; closePop(); b.focus(); } });

  window.UI = { icon: icon, decorate: decorate, toast: toast, busy: busy, api: api, activity: activity,
                status: status, helpers: helpers };
  shell();
  decorate();
  helpers();
  activity();
  document.addEventListener("visibilitychange", function () { if (!document.hidden) activity(); });
})();
