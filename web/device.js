/* Chhobighor: this phone's own id, for "My photos".
 *
 * A random 144-bit id is made once and kept in localStorage ("chg-device"). It is
 * mirrored in a cookie (chg_dev), so the photos on the My photos page (plain <img>
 * requests) carry it too. The laptop stores only its SHA-256 with each photo, and
 * shows a phone nothing but what that phone sent. Loaded by the send and My photos
 * pages before their own script; sets window.CHG_DEVICE.
 */
(function () {
  "use strict";
  var KEY = "chg-device", OK = /^[A-Za-z0-9_-]{22,64}$/;
  function make() {
    var b = new Uint8Array(18), s = "";
    (window.crypto || window.msCrypto).getRandomValues(b);
    for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
    return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }
  var id = "";
  try { id = localStorage.getItem(KEY) || ""; } catch (e) {}
  if (!OK.test(id)) {
    var m = /(?:^|;\s*)chg_dev=([A-Za-z0-9_-]{22,64})/.exec(document.cookie || "");
    id = m ? m[1] : make();  // storage cleared or blocked: keep the cookie's id if there is one
    try { localStorage.setItem(KEY, id); } catch (e) {}
  }
  document.cookie = "chg_dev=" + id + "; path=/; max-age=31536000; SameSite=Lax";
  window.CHG_DEVICE = id;
})();
