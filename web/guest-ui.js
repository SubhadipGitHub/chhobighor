/* Chhobighor guest shell: the header, the bottom tabs, the profile, the first-visit
 * tour and the help sheet, shared by the guests' phone pages (send, My photos,
 * gallery). Load after i18n.js and device.js; style is in brand.css (body.g).
 *
 * A page calls GUI.start("send" | "mine" | "find" | "gallery" | "person", function (info) {...}): the
 * shell fetches /api/info once, sets the couple's default language, draws itself,
 * hands the page the info, and shows the tour on a phone's first visit.
 *
 * The profile is this phone's own: the name sent with every photo (localStorage
 * "chg-guest"), the language ("chg-lang", through I18N), and Find me, whose selfies
 * live on the couple's laptop (its state comes from /api/mine). A page that has
 * <template id="help"> gets a help button in the header showing it.
 * Kept light on purpose: no images, no libraries; icons are inline SVG.
 */
(function () {
  "use strict";
  var t = I18N.t, NAME_KEY = "chg-guest", TOUR_KEY = "chg-tour";
  var P = {
    send: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
    photos: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 16l-5-5-9 9"/>',
    find: '<circle cx="12" cy="10" r="3.4"/><path d="M6 19.5c1.3-2.9 3.4-4.3 6-4.3s4.7 1.4 6 4.3"/><path d="M3 7.5v-3A1.5 1.5 0 0 1 4.5 3h3M16.5 3h3A1.5 1.5 0 0 1 21 4.5v3M21 16.5v3a1.5 1.5 0 0 1-1.5 1.5h-3M7.5 21h-3A1.5 1.5 0 0 1 3 19.5v-3"/>',
    gallery: '<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 1 1 3.4 2.4c-.6.3-1 .8-1 1.5v.6M12 17h.01"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    tv: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    wifi: '<path d="M2.5 9a14 14 0 0 1 19 0M5.5 12.5a9.5 9.5 0 0 1 13 0M8.5 16a5 5 0 0 1 7 0M12 19.5h.01"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.6-4 4.5-6 8-6s6.4 2 8 6"/>'
  };
  var MARK = '<svg class="g-mark" viewBox="0 0 120 120" aria-hidden="true"><path d="M22 108V52a38 38 0 0 1 76 0v56z" fill="#121730" stroke="#C4302B" stroke-width="7" stroke-dasharray="9 7" stroke-linecap="round"/><circle cx="60" cy="70" r="16" fill="#F2A93B"/><path d="M34 88h52" stroke="#F2A93B" stroke-width="7" stroke-linecap="round"/></svg>';
  var page = "", info = {}, listeners = [], helpHooks = [], profile = null, tourBox = null;

  function $(id) { return document.getElementById(id); }
  function icon(n) { return '<svg class="gi" viewBox="0 0 24 24" aria-hidden="true">' + (P[n] || "") + "</svg>"; }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]; }); }
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k) || ""; localStorage.setItem(k, v); } catch (e) {} return ""; }
  function name() { return store(NAME_KEY); }
  function setName(v) {
    v = String(v || "").trim().slice(0, 40);
    if (v === name()) return;
    store(NAME_KEY, v);
    paintTop();
    listeners.forEach(function (fn) { try { fn(); } catch (e) {} });
  }
  function initial(n) { var a = Array.from ? Array.from(n) : n.split(""); return a.length ? a[0].toUpperCase() : ""; }

  // ---- header and tabs
  function build() {
    document.body.classList.add("g");
    var top = document.createElement("header"); top.className = "g-top";
    top.innerHTML = '<div class="laalpaar" aria-hidden="true"></div><div class="g-bar">' +
      '<a class="g-brand" href="/">' + MARK + '<span class="g-couple display" id="gCouple"></span></a>' +
      '<button class="g-ibtn" type="button" id="gHelp" hidden>' + icon("help") + "</button>" +
      '<button class="g-avatar" type="button" id="gMe"></button></div>';
    document.body.insertBefore(top, document.body.firstChild);
    var nav = document.createElement("nav"); nav.className = "g-nav"; nav.id = "gNav";
    document.body.appendChild(nav);
    $("gHelp").hidden = !$("help");
    $("gHelp").addEventListener("click", openHelp);
    $("gMe").addEventListener("click", openProfile);
  }
  function paintTop() {
    $("gCouple").textContent = info.couple || "Chhobighor";
    var n = name();
    $("gMe").innerHTML = n ? esc(initial(n)) : icon("user");
    $("gMe").setAttribute("aria-label", t("g_profile"));
    $("gHelp").setAttribute("aria-label", t("g_help"));
    paintNav();
  }
  function paintNav() {
    var tabs = [["send", "/", "send", "tab_send"], ["mine", "/mine", "photos", "tab_mine"]];
    if (info.find_me) tabs.push(["find", "/find", "find", "tab_find"]);
    if (info.gallery) tabs.push(["gallery", "/gallery", "gallery", "tab_gallery"]);
    var here = page;
    $("gNav").innerHTML = tabs.map(function (tb) {
      return '<a href="' + tb[1] + '"' + (tb[0] === here ? ' aria-current="page"' : "") + ">" + icon(tb[2]) + "<span>" + esc(t(tb[3])) + "</span></a>";
    }).join("");
    $("gNav").setAttribute("aria-label", t("g_tabs"));
    fitNav();
  }
  // A label too wide for its tab (a long translation on a 320 px phone, or a wider phone
  // font) is set a little smaller instead of wrapping onto a second line, which pushed its
  // icon out of line with the others. Below 10 px it is cut with "…" (brand.css).
  function fitNav() {
    Array.prototype.forEach.call($("gNav").querySelectorAll("a > span"), function (s) {
      s.style.fontSize = s.style.height = s.style.lineHeight = "";
      var size = parseFloat(getComputedStyle(s).fontSize) || 12.5, h = s.offsetHeight;
      while (s.scrollWidth > s.clientWidth + 1 && size > 10) { size -= 0.5; s.style.fontSize = size + "px"; }
      if (s.style.fontSize) s.style.height = s.style.lineHeight = h + "px";  // same height: the icons stay level
    });
  }
  window.addEventListener("resize", function () { if ($("gNav")) fitNav(); });

  // ---- sheets (help, profile)
  function sheet(html, onClose) {
    var wrap = document.createElement("div"); wrap.className = "g-sheet-wrap";
    wrap.setAttribute("role", "dialog"); wrap.setAttribute("aria-modal", "true");
    wrap.innerHTML = '<div class="g-sheet">' + html + "</div>";
    var before = document.activeElement;
    function close() {
      wrap.classList.remove("show");
      document.removeEventListener("keydown", key);
      setTimeout(function () { if (wrap.parentNode) wrap.parentNode.removeChild(wrap); }, 250);
      if (onClose) onClose();
      if (before && before.focus) before.focus();
    }
    function key(e) { if (e.key === "Escape") close(); }
    wrap.addEventListener("click", function (e) { if (e.target === wrap || e.target.closest("[data-close]")) close(); });
    document.addEventListener("keydown", key);
    document.body.appendChild(wrap);
    requestAnimationFrame(function () { wrap.classList.add("show"); });
    wrap.close = close;
    return wrap;
  }
  function head(title, avatar) {
    return '<div class="g-sheet-head">' + (avatar || "") + '<b>' + esc(title) + '</b><button class="g-ibtn" type="button" data-close aria-label="' +
      esc(t("g_close")) + '">' + icon("close") + "</button></div>";
  }
  function openHelp() {
    var tpl = $("help");
    if (!tpl) return;
    var w = sheet(head(t("g_help")));
    w.firstChild.appendChild(tpl.content.cloneNode(true));
    I18N.apply();
    helpHooks.forEach(function (fn) { try { fn(w.firstChild); } catch (e) {} });
    var b = w.querySelector("[data-close]"); if (b) b.focus();
  }

  // ---- the profile: name, language, Find me
  function openProfile() {
    if (profile) return;
    profile = sheet("", function () { profile = null; });
    paintProfile();
    var input = $("gName"); if (input && !input.value) input.focus(); else profile.querySelector("[data-close]").focus();
  }
  function paintProfile() {
    if (!profile) return;
    var n = name();
    profile.firstChild.innerHTML = head(t("g_profile"), '<span class="g-avatar big">' + (n ? esc(initial(n)) : icon("user")) + "</span>") +
      '<label class="g-label" for="gName">' + esc(t("p_name")) + "</label>" +
      '<input class="g-input" id="gName" maxlength="40" autocomplete="name" placeholder="' + esc(t("p_name_ph")) + '" value="' + esc(n) + '">' +
      '<p class="g-hint">' + esc(t("p_name_hint")) + "</p>" +
      '<div class="g-label">' + esc(t("p_lang")) + '</div><div class="g-langs" id="gLangs"></div>' +
      (info.find_me ? '<div class="g-label">' + esc(t("tab_find")) + '</div><div class="g-find" id="gFind"><span>…</span></div>' : "") +
      '<button class="g-btn link" type="button" id="gTour">' + esc(t("p_tour")) + "</button>" +
      '<p class="g-hint">' + esc(t("p_private")) + "</p>";
    I18N.mount($("gLangs"));
    $("gName").addEventListener("change", function () { setName(this.value); });
    $("gName").addEventListener("blur", function () { setName(this.value); });
    $("gTour").addEventListener("click", function () { profile.close(); tour(true); });
    if (info.find_me) findLine();
  }
  function findLine() {
    fetch("/api/mine", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) {
      var f = j.find || {}, box = $("gFind");
      if (!box) return;
      var st = f.state || "none", text = st === "ready" ? I18N.n("p_find_ready", f.selfies || 0)
        : st === "waiting" ? t("p_find_wait") : st === "retry" ? t("p_find_retry") : t("p_find_none");
      box.innerHTML = '<span>' + esc(text) + '</span><a class="g-btn ' + (st === "none" ? "primary" : "ghost") + '" href="/find">' +
        esc(t(st === "none" ? "p_find_setup" : "p_find_update")) + "</a>" +
        (f.selfies ? '<button class="g-btn link" type="button" id="gForget">' + esc(t("p_forget")) + "</button>" : "");
      box.querySelector("a").addEventListener("click", function () { if (profile) profile.close(); });
      var fg = $("gForget");
      if (fg) fg.addEventListener("click", function () {
        fetch("/api/selfie/forget", { method: "POST", body: "{}", headers: { "Content-Type": "application/json", "X-Guest-Token": window.CHG_DEVICE || "" } })
          .then(function () { toast(t("p_forgot")); findLine(); });
      });
    }).catch(function () {});
  }

  // ---- the first-visit tour: hello and language, name, how it works, Find me
  function tour(force) {
    // Not on a person's link (/p/...): whoever opens it came to see their photos, not to send.
    if (tourBox || (!force && (store(TOUR_KEY) || page === "person"))) return;
    var steps = ["hello", "name", "how"].concat(info.find_me ? ["find"] : []), i = 0;
    tourBox = document.createElement("div"); tourBox.className = "g-onb";
    tourBox.setAttribute("role", "dialog"); tourBox.setAttribute("aria-modal", "true");
    tourBox.innerHTML = '<div class="laalpaar" aria-hidden="true"></div><div class="g-onb-body" id="gOnb" aria-live="polite"></div><div class="g-onb-foot" id="gOnbFoot"></div>';
    document.body.appendChild(tourBox);
    function done(go) {
      store(TOUR_KEY, "1");
      var inp = $("gOnbName"); if (inp) setName(inp.value);
      document.body.removeChild(tourBox); tourBox = null;
      if (go) location.href = go;
    }
    function render() {
      var s = steps[i], body = $("gOnb"), foot = $("gOnbFoot"), last = i === steps.length - 1, h = "";
      if (s === "hello") {
        h = MARK.replace('class="g-mark"', 'class="g-mark g-hero-mark"') + '<p class="g-eyebrow">' + esc(t("onb_for")) + "</p>" +
          '<h1 class="g-names">' + esc(info.couple || "Chhobighor") + "</h1>" + '<p class="g-lead">' + esc(t("onb_hello_lead")) + "</p>" +
          '<div class="g-label">' + esc(t("onb_lang")) + '</div><div class="g-langs" id="gOnbLangs"></div>';
      } else if (s === "name") {
        h = '<h1 class="g-h1">' + esc(t("onb_name_title")) + '</h1><p class="g-lead">' + esc(t("onb_name_lead")) + "</p>" +
          '<input class="g-input" id="gOnbName" maxlength="40" autocomplete="name" placeholder="' + esc(t("p_name_ph")) + '" value="' + esc(name()) + '">';
      } else if (s === "how") {
        h = '<h1 class="g-h1">' + esc(t("onb_how_title")) + '</h1><ul class="g-how">' +
          "<li>" + icon("send") + "<span>" + esc(t("onb_how_send")) + "</span></li>" +
          '<li class="wall">' + icon("tv") + "<span>" + esc(t("onb_how_check")) + "</span></li>" +
          '<li class="wait">' + icon("photos") + "<span>" + esc(t("onb_how_mine")) + "</span></li>" +
          "<li>" + icon("wifi") + "<span>" + esc(t("onb_how_wifi")) + "</span></li></ul>";
      } else {
        h = '<svg class="gi" viewBox="0 0 24 24" style="width:72px;height:72px;color:var(--sindoor)" aria-hidden="true">' + P.find + "</svg>" +
          '<h1 class="g-h1">' + esc(t("onb_find_title")) + '</h1><p class="g-lead">' + esc(t("onb_find_lead")) + "</p>";
      }
      body.className = "g-onb-body"; body.innerHTML = h;
      void body.offsetWidth; body.className = "g-onb-body in";
      if (s === "hello") I18N.mount($("gOnbLangs"));
      var dots = '<div class="g-dots" aria-hidden="true">' + steps.map(function (x, k) { return "<i" + (k === i ? ' class="on"' : "") + "></i>"; }).join("") + "</div>";
      if (s === "find") {
        foot.innerHTML = dots + '<button class="g-btn primary" type="button" id="gOnbGo">' + esc(t("onb_find_now")) + "</button>" +
          '<button class="g-btn ghost" type="button" id="gOnbLater">' + esc(t("onb_later")) + "</button>";
        $("gOnbGo").addEventListener("click", function () { done("/find"); });
        $("gOnbLater").addEventListener("click", function () { done(); });
      } else {
        foot.innerHTML = dots + '<button class="g-btn primary" type="button" id="gOnbNext">' + esc(t(last ? "onb_start" : "onb_next")) + "</button>" +
          (i > 0 ? '<button class="g-btn link" type="button" id="gOnbBack">' + esc(t("onb_back")) + "</button>"
                 : '<button class="g-btn link" type="button" id="gOnbSkip">' + esc(t("onb_skip")) + "</button>");
        $("gOnbNext").addEventListener("click", function () {
          var inp = $("gOnbName"); if (inp) setName(inp.value);
          if (last) done(); else { i++; render(); }
        });
        if ($("gOnbBack")) $("gOnbBack").addEventListener("click", function () { var inp = $("gOnbName"); if (inp) setName(inp.value); i--; render(); });
        if ($("gOnbSkip")) $("gOnbSkip").addEventListener("click", function () { done(); });
      }
      // The name box takes the keyboard; otherwise the step itself is focused, for screen readers.
      if ($("gOnbName")) $("gOnbName").focus(); else { body.tabIndex = -1; body.focus({ preventScroll: true }); }
    }
    I18N.onChange(function () { if (tourBox) render(); });
    render();
  }

  var toastTimer = null;
  function toast(msg) {
    var el = $("gToast");
    if (!el) { el = document.createElement("div"); el.className = "g-toast"; el.id = "gToast"; el.setAttribute("role", "status"); document.body.appendChild(el); }
    el.textContent = msg; el.classList.add("show");
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { el.classList.remove("show"); }, 3200);
  }

  function start(which, cb) {
    page = which;
    build();
    paintTop();
    I18N.onChange(function () { paintTop(); paintProfile(); });
    fetch("/api/info").then(function (r) { return r.json(); }).then(function (j) {
      info = j || {};
      I18N.setDefault(info.language);  // the couple's choice, unless this guest picked one
      paintTop();
      if (cb) cb(info);
      tour(false);
    }).catch(function () { if (cb) cb(info); });
  }

  window.GUI = { start: start, icon: icon, name: name, setName: setName, openProfile: openProfile, toast: toast,
                 tour: function () { tour(true); }, onName: function (fn) { listeners.push(fn); },
                 onHelp: function (fn) { helpHooks.push(fn); } };
})();
