from failsafe.contracts import APPROACHES, PriorityUpdate
from failsafe.controller import JunctionController, RUNG_STEP_UP_MS
from failsafe.safe_controller import GREEN, SafeController
from failsafe.sim import Simulation

KEY = b"k" * 32


def update(seq=1, eta=10.0, appr="W", passed=(), sev=3, expiry=60000, rid="R1", cancel=False, key=KEY):
    return PriorityUpdate(rid, seq, ["J1"], {"J1": eta}, {"J1": appr}, list(passed), sev, "Cardiac",
                          expiry, cancel).sign(key)


def pkg(q=0.0, cam=0.9, radar=0.75):
    return {"readings": {a: {"cam": q if cam else None, "radar": q * 0.8 if radar else None} for a in APPROACHES},
            "conf": {"cam": cam, "radar": radar}}


def green_safe(phase="NS", t=0, age_ms=20000):
    """A safe controller already green on `phase` for age_ms."""
    sc = SafeController(now_ms=t)
    sc.state, sc.phase, sc.since_ms = GREEN, phase, t - age_ms
    sc.last_hb_ms = t
    return sc


def test_rejects_bad_signature_expired_and_old_sequence():
    c = JunctionController("J1", KEY)
    assert c.receive(update(key=b"x" * 32), 0) == (False, "bad_signature")
    assert c.receive(update(expiry=100), 5000) == (False, "expired")
    assert c.receive(update(seq=5), 0)[0]
    assert c.receive(update(seq=5), 0) == (False, "old_seq")
    assert c.receive(update(seq=4), 0) == (False, "old_seq")
    # tampered ETA after signing
    u = update(seq=9); u.eta_s["J1"] = 1.0
    assert c.receive(u, 0) == (False, "bad_signature")


def test_precleared_before_arrival_when_other_axis_is_green():
    c = JunctionController("J1", KEY)
    safe = green_safe("NS")
    assert c.receive(update(eta=60), 0)[0]
    f = c.step(0, pkg(2), safe)
    assert f.phase != "EW" or c.pr_state == "armed"      # far away: nothing yet
    assert c.pr_state == "armed"
    c.receive(update(seq=2, eta=12), 1000)
    f = c.step(1000, pkg(2), safe)
    assert c.pr_state == "preclearing" and f.phase == "EW"


def test_hold_until_passed_then_recover_to_adaptive():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW")
    c.receive(update(eta=5), 0)
    assert c.step(0, pkg(0), safe).phase == "EW" and c.pr_state == "holding"
    c.receive(update(seq=2, eta=0.2), 1000)
    assert c.step(1000, pkg(0), safe).phase == "EW"
    c.receive(update(seq=3, eta=0, passed=["J1"]), 2000)
    c.step(2000, pkg(0), safe)
    assert c.pr_state == "recovering"
    # cross street has a big queue: adaptive logic now serves it
    p = pkg(0); p["readings"]["N"] = {"cam": 20, "radar": 16}; p["readings"]["S"] = {"cam": 20, "radar": 16}
    for t in range(2500, 6000, 500):
        f = c.step(t, p, safe)
    assert f.phase == "NS"


def test_hold_cap_releases_cross_traffic():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW")
    c.receive(update(eta=5, sev=1), 0)
    c.step(0, pkg(0), safe)
    assert c.pr_state == "holding"
    # severity 1 cap is 25 s: ambulance never arrives
    c.receive(update(seq=2, eta=5, sev=1, expiry=10**9), 1000)
    c.step(26000, pkg(0), safe)
    assert c.pr_state == "capped"


def test_lost_tracking_releases_priority():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW")
    c.receive(update(eta=5, expiry=5000), 0)
    c.step(0, pkg(0), safe)
    assert c.pr_state in ("holding", "preclearing")
    c.step(6000, pkg(0), safe)
    assert c.pr is None and c.pr_state == "none"
    assert any("lost tracking" in e[1] for e in c.drain_events())


def test_cancel_releases():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW")
    c.receive(update(eta=5), 0)
    c.step(0, pkg(0), safe)
    c.receive(update(seq=2, cancel=True), 500)
    c.step(500, pkg(0), safe)
    assert c.pr_state in ("recovering", "none")


def test_override_beats_priority_and_expires():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW")
    c.receive(update(eta=5), 0)
    c.set_override("NS", 0, 10)
    assert c.step(0, pkg(0), safe).phase == "NS"
    assert c.step(11000, pkg(0), safe).phase == "EW"      # expired, priority holds EW again


def test_ladder_drops_at_once_and_climbs_one_step_after_hysteresis():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW")
    c.step(0, pkg(2), safe)
    assert c.rung == "A"
    c.step(500, pkg(2, cam=0.0), safe)
    assert c.rung == "B"
    c.step(1000, pkg(2, cam=0.0, radar=0.0), safe)
    assert c.rung == "C"
    t = 1500
    c.step(t, pkg(2), safe)                       # sensors back, but wait
    assert c.rung == "C"
    t += RUNG_STEP_UP_MS + 500
    c.step(t, pkg(2), safe); c.step(t + 500, pkg(2), safe)
    assert c.rung == "B"                          # one step only
    t += RUNG_STEP_UP_MS + 1000
    c.step(t, pkg(2), safe); c.step(t + 500, pkg(2), safe)
    assert c.rung == "A"


def test_flapping_sensor_does_not_climb():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW")
    c.step(0, pkg(2, cam=0.0, radar=0.0), safe)
    assert c.rung == "C"
    for k in range(1, 60):
        healthy = k % 4 != 0                        # drops out every 2 s
        c.step(k * 500, pkg(2, cam=0.9 if healthy else 0.0, radar=0.75 if healthy else 0.0), safe)
    assert c.rung == "C"


def test_fixed_mode_ignores_sensors_and_priority():
    c = JunctionController("J1", KEY, mode="fixed")
    safe = green_safe("EW", age_ms=31000)
    c.receive(update(eta=2), 0)
    f = c.step(0, None, safe)
    assert f.phase == "NS" and c.rung == "C"


def test_exit_blocked_deprioritises_that_axis():
    c = JunctionController("J1", KEY)
    safe = green_safe("EW", age_ms=20000)
    p = pkg(0)
    p["readings"]["E"] = {"cam": 12, "radar": 10}; p["readings"]["W"] = {"cam": 12, "radar": 10}
    p["readings"]["N"] = {"cam": 10, "radar": 8}; p["readings"]["S"] = {"cam": 10, "radar": 8}
    for t in range(0, 3000, 500):
        f = c.step(t, p, safe, blocked={})
    assert f.phase == "EW"                         # 24 vs 20 waiting: keep going
    c2 = JunctionController("J1", KEY)
    for t in range(0, 3000, 500):
        f = c2.step(t, p, safe, blocked={"E": True, "W": True})
    assert f.phase == "NS"                         # EW exit blocked: do not feed the jam


def test_queue_tail_sensor_trips_after_hold_time():
    c = JunctionController("J1", KEY)
    safe = green_safe("NS", age_ms=5000)
    p = pkg(0)
    p["readings"]["W"] = {"cam": 20, "radar": 16}
    for t in range(0, 5500, 500):
        c.step(t, p, safe)
    assert not c.tail_on["W"]
    for t in range(5500, 8000, 500):
        c.step(t, p, safe)
    assert c.tail_on["W"]


def test_whole_stack_never_shows_conflicting_greens_under_faults():
    sim = Simulation(seed=3)
    sim.start_trip("sim", 3, "Cardiac")
    plan = {60: ("camera", "blind"), 120: ("radar", "fail"), 180: ("controller", "dead"),
            240: ("controller", "ok"), 300: ("power", "battery"), 420: ("power", "grid")}
    for sec in range(600):
        if sec in plan:
            sim.set_fault(plan[sec][0], plan[sec][1], "J2")
        sim.run(1)
        for j in sim.safe.values():
            lp = j.lamps()
            assert not ((lp["E"] in "GY" or lp["W"] in "GY") and (lp["N"] in "GY" or lp["S"] in "GY"))
