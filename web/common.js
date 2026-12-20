/* Shared helpers for both pages: polling, plain calls, and signed calls. */
(function (root) {
  var C = root.FSCrypto;
  var session = null, skew = 0;
  try { session = JSON.parse(sessionStorage.getItem("fs_session") || "null"); skew = +sessionStorage.getItem("fs_skew") || 0; } catch (e) {}

  function post(path, obj, headers) {
    var h = { "Content-Type": "application/json" };
    for (var k in (headers || {})) h[k] = headers[k];
    return fetch(path, { method: "POST", headers: h, body: JSON.stringify(obj || {}) })
      .then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); });
  }

  function login(id, pin) {
    return post("/api/login", { driver_id: id, pin: pin }).then(function (r) {
      if (r.status !== 200) return null;
      session = r.body;
      skew = r.body.server_time - Date.now() / 1000;      // phone clock vs server clock
      try { sessionStorage.setItem("fs_session", JSON.stringify(session)); sessionStorage.setItem("fs_skew", String(skew)); } catch (e) {}
      return session;
    });
  }

  function randHex(n) {
    var a = new Uint8Array(n); crypto.getRandomValues(a); return C.hex(a);
  }

  /* Sign exactly the bytes we send: method, path, session, timestamp, nonce, SHA-256(body). */
  function signed(path, obj) {
    if (!session) return Promise.reject(new Error("not logged in"));
    var body = JSON.stringify(obj || {});
    var ts = String(Math.floor(Date.now() / 1000 + skew)), nonce = randHex(8);
    var canon = ["POST", path, session.sid, ts, nonce, C.hex(C.sha256(C.enc(body)))].join("\n");
    var sig = C.hex(C.hmac(C.fromHex(session.key), C.enc(canon)));
    return fetch(path, { method: "POST",
      headers: { "Content-Type": "application/json", "X-Session": session.sid, "X-Timestamp": ts, "X-Nonce": nonce, "X-Signature": sig },
      body: body }).then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); });
  }

  function poll(cb, ms) {
    function tick() {
      fetch("/api/state").then(function (r) { return r.json(); }).then(cb).catch(function () {})
        .then(function () { setTimeout(tick, ms || 300); });
    }
    tick();
  }

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  root.FS = { post: post, login: login, signed: signed, poll: poll, esc: esc,
              loggedIn: function () { return !!session; }, driver: function () { return session && session.driver; },
              logout: function () { session = null; try { sessionStorage.removeItem("fs_session"); } catch (e) {} } };
})(window);
