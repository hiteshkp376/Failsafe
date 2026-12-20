import json
import os
import shutil
import subprocess

import pytest

from failsafe.security import Security, make_headers, sign


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def setup():
    clk = Clock()
    sec = Security(clk)
    s = sec.login("AMB-101", "4821")
    return clk, sec, s


def test_login_rejects_bad_pin_and_unknown_driver():
    sec = Security(Clock())
    assert sec.login("AMB-101", "0000") is None
    assert sec.login("NOPE", "4821") is None


def test_valid_request_accepted_replay_rejected():
    clk, sec, s = setup()
    body = b'{"severity":3}'
    h = make_headers(s, "POST", "/api/request", body, clock=clk)
    assert sec.verify("POST", "/api/request", h, body)[:2] == (True, "ok")
    assert sec.verify("POST", "/api/request", h, body)[:2] == (False, "replayed_nonce")


def test_tampered_body_path_or_method_rejected():
    clk, sec, s = setup()
    body = b'{"severity":1}'
    h = make_headers(s, "POST", "/api/request", body, clock=clk)
    assert sec.verify("POST", "/api/request", h, b'{"severity":3}')[1] == "bad_signature"
    h2 = make_headers(s, "POST", "/api/request", body, clock=clk)
    assert sec.verify("POST", "/api/cancel", h2, body)[1] == "bad_signature"
    h3 = make_headers(s, "POST", "/api/request", body, clock=clk)
    assert sec.verify("PUT", "/api/request", h3, body)[1] == "bad_signature"


def test_stale_future_and_missing_headers():
    clk, sec, s = setup()
    body = b"{}"
    old = make_headers(s, "POST", "/api/ping", body, ts=clk.t - 31, clock=clk)
    assert sec.verify("POST", "/api/ping", old, body)[1] == "stale_timestamp"
    fut = make_headers(s, "POST", "/api/ping", body, ts=clk.t + 31, clock=clk)
    assert sec.verify("POST", "/api/ping", fut, body)[1] == "stale_timestamp"
    ok = make_headers(s, "POST", "/api/ping", body, ts=clk.t - 25, clock=clk)
    assert sec.verify("POST", "/api/ping", ok, body)[0]
    assert sec.verify("POST", "/api/ping", {}, body)[1] == "missing_headers"


def test_unknown_and_expired_sessions_and_wrong_key():
    clk, sec, s = setup()
    body = b"{}"
    h = make_headers(s, "POST", "/api/ping", body, clock=clk)
    h2 = dict(h); h2["x-session"] = "deadbeef"
    assert sec.verify("POST", "/api/ping", h2, body)[1] == "unknown_session"
    other = dict(s); other["key"] = "11" * 32
    h3 = make_headers(other, "POST", "/api/ping", body, clock=clk)
    assert sec.verify("POST", "/api/ping", h3, body)[1] == "bad_signature"
    clk.t += 4000
    h4 = make_headers(s, "POST", "/api/ping", body, clock=clk)
    assert sec.verify("POST", "/api/ping", h4, body)[1] == "session_expired"


def test_forged_nonce_cannot_burn_a_real_nonce():
    clk, sec, s = setup()
    body = b"{}"
    forged = {"x-session": s["sid"], "x-timestamp": str(int(clk.t)), "x-nonce": "abc123", "x-signature": "0" * 64}
    assert sec.verify("POST", "/api/ping", forged, body)[1] == "bad_signature"
    real = make_headers(s, "POST", "/api/ping", body, nonce="abc123", clock=clk)
    assert sec.verify("POST", "/api/ping", real, body)[0]


def test_audit_log_records_rejections():
    clk, sec, s = setup()
    sec.verify("POST", "/api/ping", {}, b"")
    assert any(e["result"] == "REJECTED" and e["reason"] == "missing_headers" for e in sec.audit_log)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_browser_js_signs_exactly_like_python():
    """The driver page signs in JavaScript; the server checks in Python."""
    root = os.path.join(os.path.dirname(__file__), "..", "web")
    key = "ab" * 32
    body = '{"etype":"Cardiac","severity":3,"source":"sim"}'
    js = f"""
    const C = require({json.dumps(os.path.join(root, 'sha256.js'))});
    const canon = ["POST","/api/request","sid1","1800000000","nonce9", C.hex(C.sha256(C.enc({json.dumps(body)})))].join("\\n");
    console.log(C.hex(C.hmac(C.fromHex({json.dumps(key)}), C.enc(canon))));
    """
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout.strip()
    assert out == sign(bytes.fromhex(key), "POST", "/api/request", "sid1", "1800000000", "nonce9", body.encode())
