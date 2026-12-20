"""The safe controller tests ARE the spec for the STM32 firmware."""
import random

from failsafe.contracts import Frame, decode_frame, encode_frame
from failsafe.safe_controller import ALLRED, FLASH, GREEN, YELLOW, SafeController


def boot(sc, t0=0, phase="EW"):
    """Send 3 heartbeats, 500 ms apart, then let all-red pass; returns time."""
    t = t0
    for i in range(3):
        sc.handle_frame(t, Frame(sc.last_seq + 1, phase, 8000, 45000))
        sc.tick(t)
        t += 500
    return t


def run(sc, t, ms, phase, step=500, seq_start=None):
    end = t + ms
    while t < end:
        sc.handle_frame(t, Frame(sc.last_seq + 1, phase, 8000, 45000))
        sc.tick(t)
        t += step
    return t


def test_powers_up_flashing_then_resumes_via_all_red():
    sc = SafeController()
    assert sc.state == FLASH
    assert set(sc.lamps().values()) == {"F"}
    t = boot(sc)
    assert sc.state == ALLRED
    assert set(sc.lamps().values()) == {"R"}
    t = run(sc, t, 2500, "EW")
    assert sc.state == GREEN and sc.lamps()["E"] == "G" and sc.lamps()["N"] == "R"


def test_never_two_conflicting_greens_fuzz():
    rnd = random.Random(7)
    sc = SafeController()
    t = 0
    for _ in range(60000):
        r = rnd.random()
        if r < 0.85:        # mostly valid frames, random phase
            sc.handle_frame(t, Frame(sc.last_seq + 1, rnd.choice(["EW", "NS"]), rnd.choice([0, 8000, 20000]),
                                     rnd.choice([0, 10000, 45000, 200000])))
        elif r < 0.9:       # garbage
            sc.handle_bytes(t, bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 20))))
        sc.tick(t)
        lp = sc.lamps()
        ew = lp["E"] in "GY" or lp["W"] in "GY"
        ns = lp["N"] in "GY" or lp["S"] in "GY"
        assert not (ew and ns), (t, lp)
        assert lp["E"] == lp["W"] and lp["N"] == lp["S"]
        t += rnd.choice([100, 250, 500, 1000])


def test_green_to_green_always_has_yellow_and_all_red():
    sc = SafeController()
    t = boot(sc)
    seen = []
    for i in range(400):
        phase = "NS" if (i // 40) % 2 else "EW"
        sc.handle_frame(t, Frame(sc.last_seq + 1, phase, 8000, 45000))
        sc.tick(t)
        seen.append(sc.state)
        t += 500
    # compress repeats and check allowed transitions only
    seq = [s for i, s in enumerate(seen) if i == 0 or s != seen[i - 1]]
    allowed = {(ALLRED, GREEN), (GREEN, YELLOW), (YELLOW, ALLRED)}
    for a, b in zip(seq, seq[1:]):
        assert (a, b) in allowed, (a, b)


def test_min_green_is_never_shortened():
    sc = SafeController()
    t = boot(sc)
    t = run(sc, t, 2500, "EW")          # now green EW
    start = None
    t_green = t
    while sc.state != GREEN:
        sc.tick(t); t += 500
    t_green = sc.since_ms
    # controller screams for NS immediately
    while sc.state == GREEN:
        sc.handle_frame(t, Frame(sc.last_seq + 1, "NS", 0, 45000))
        sc.tick(t)
        t += 100
    assert sc.since_ms - t_green >= 8000


def test_hard_max_green_forces_change_even_if_controller_insists():
    sc = SafeController(hard_max_green_ms=30000)
    t = boot(sc)
    t = run(sc, t, 2500, "EW")
    t0 = t
    saw_ns = False
    while t - t0 < 60000:
        sc.handle_frame(t, Frame(sc.last_seq + 1, "EW", 8000, 500000))
        sc.tick(t)
        if sc.state == GREEN and sc.phase == "NS":
            saw_ns = True
            break
        t += 500
    assert saw_ns and (t - t0) <= 40000


def test_heartbeat_loss_flashes_within_timeout_and_recovers_safely():
    sc = SafeController()
    t = boot(sc)
    t = run(sc, t, 20000, "EW")
    assert sc.state in (GREEN, YELLOW, ALLRED)
    last = t
    # processor crashes: no frames
    flashed_at = None
    for _ in range(20):
        sc.tick(t)
        if sc.state == FLASH:
            flashed_at = t
            break
        t += 250
    assert flashed_at is not None and flashed_at - last <= 2500
    assert set(sc.lamps().values()) == {"F"}
    # processor returns: 3 good frames then all-red, never straight to green
    states = []
    for i in range(14):
        sc.handle_frame(t, Frame(sc.last_seq + 1, "NS", 8000, 45000))
        sc.tick(t)
        states.append(sc.state)
        t += 500
    first_non_flash = next(s for s in states if s != FLASH)
    assert first_non_flash == ALLRED
    assert GREEN in states


def test_bad_frames_do_not_count_as_heartbeats():
    sc = SafeController()
    t = boot(sc)
    t = run(sc, t, 5000, "EW")
    assert sc.state != FLASH
    # now only garbage / old sequence numbers arrive
    for _ in range(12):
        sc.handle_bytes(t, b"$F,1,EW,8000,45000*00\n")        # bad checksum
        sc.handle_frame(t, Frame(0, "EW", 8000, 45000))          # old sequence
        sc.tick(t)
        t += 250
    assert sc.state == FLASH
    assert any("bad_frame" in f or "old_seq" in f for f in sc.faults)


def test_frame_codec_roundtrip_and_corruption():
    f = Frame(42, "NS", 8000, 45000)
    data = encode_frame(f)
    assert data.startswith(b"$F,42,NS,8000,45000*") and data.endswith(b"\n")
    assert decode_frame(data) == f
    for bad in (data[:-4] + b"\n", data.replace(b"NS", b"XX"), b"", b"$F,1*00\n", b"F,1,EW,1,1*00", data.replace(b"42", b"-4")):
        assert decode_frame(bad) is None
    # flip each byte once: never accepted as a different valid frame
    for i in range(len(data) - 1):
        b = bytearray(data); b[i] ^= 0x01
        g = decode_frame(bytes(b))
        assert g is None or g == f


def test_report_line():
    sc = SafeController()
    assert sc.report().startswith("L,-1,FLASH,EW,FFFF")
