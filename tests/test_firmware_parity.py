"""Differential test: the C core (firmware/safe_controller/safe_core.c) must behave exactly
like the Python reference (failsafe/safe_controller.py) on the same random inputs.

Skipped when gcc/g++ are missing. The sketch test only checks the .ino against a MOCK of
the Arduino API; it does not prove anything about real pins and timers.
"""
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from failsafe.contracts import Frame, encode_frame
from failsafe.safe_controller import SafeController

NL = b"\n"  # kept outside f-strings: Python before 3.12 forbids backslashes inside them

FW = Path(__file__).resolve().parent.parent / "firmware"
pytestmark = pytest.mark.skipif(shutil.which("gcc") is None, reason="gcc not installed")


@pytest.fixture(scope="module")
def cli(tmp_path_factory):
    out = tmp_path_factory.mktemp("fw") / "sc_cli"
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-std=c99", "-O2",
                    str(FW / "host_test" / "sc_cli.c"), str(FW / "safe_controller" / "safe_core.c"),
                    "-o", str(out)], check=True)
    return out


def make_events(seed, steps):
    rnd = random.Random(seed)
    ev, t, seq = [], 0, 0
    for _ in range(steps):
        r = rnd.random()
        if r < 0.55:                                   # good frame
            f = Frame(seq, rnd.choice(["EW", "NS"]), rnd.choice([0, 5000, 8000, 12000, 20000, 90000]),
                      rnd.choice([0, 10000, 30000, 45000, 200000]))
            seq += 1
            ev.append(("B", t, encode_frame(f).rstrip(b"\n")))
        elif r < 0.62:                                 # stale / replayed sequence number
            ev.append(("B", t, encode_frame(Frame(max(seq - rnd.randint(1, 5), 0), rnd.choice(["EW", "NS"]), 8000, 45000)).rstrip(b"\n")))
        elif r < 0.70:                                 # valid frame with ONE corrupted byte (bits 1..8 only)
            d = bytearray(encode_frame(Frame(seq, rnd.choice(["EW", "NS"]), 8000, 45000)).rstrip(b"\n"))
            d[rnd.randrange(len(d))] ^= rnd.choice([1, 2, 4, 8])
            if b"\n" in d:
                d = bytearray(d.replace(b"\n", b"x"))
            ev.append(("B", t, bytes(d)))
        elif r < 0.75:                                 # truncated frame
            d = encode_frame(Frame(seq, "EW", 8000, 45000)).rstrip(b"\n")
            ev.append(("B", t, d[: rnd.randint(0, len(d))]))
        elif r < 0.80:                                 # garbage
            g = bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 24))).replace(b"\n", b"x")
            ev.append(("B", t, g))
        elif r < 0.82:                                 # long silence (processor crash)
            t += rnd.choice([2200, 3000, 6000])
        ev.append(("T", t, b""))
        t += rnd.choice([50, 100, 250, 500, 500, 1000])
    return ev


def run_python(events):
    sc = SafeController()
    out = []
    for kind, t, data in events:
        if kind == "B":
            sc.handle_bytes(t, data)
        else:
            sc.tick(t)
        lp = sc.lamps()
        out.append(f"{sc.state} {sc.phase} {sc.last_seq} {''.join(lp[a] for a in 'NESW')} {sc.flash_count}")
    return out


def run_c(cli, events):
    lines = []
    for kind, t, data in events:
        lines.append(f"B {t} {(data + NL).hex()}" if kind == "B" else f"T {t}")
    res = subprocess.run([str(cli)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
    return res.stdout.strip().split("\n")


@pytest.mark.parametrize("seed", [1, 2, 3, 4, 5, 6])
def test_c_core_matches_python_reference(cli, seed):
    ev = make_events(seed, 6000)
    py, c = run_python(ev), run_c(cli, ev)
    assert len(py) == len(c) == len(ev)
    for i, (a, b) in enumerate(zip(py, c)):
        assert a == b, f"step {i} {ev[i]}: python={a!r} c={b!r}"
    # the run must actually have exercised the interesting paths
    states = {x.split()[0] for x in py}
    assert states == {"FLASH", "GREEN", "YELLOW", "ALLRED"}
    assert int(py[-1].split()[-1]) >= 1


def test_c_core_never_shows_two_greens(cli):
    ev = make_events(99, 20000)
    for line in run_c(cli, ev):
        lamps = line.split()[3]
        n, e, s, w = lamps
        assert not ((e in "GY" or w in "GY") and (n in "GY" or s in "GY")), line


def test_millis_wraparound_is_safe(cli):
    """Start the clock 3 s before the 32-bit millisecond counter wraps; behaviour must not change."""
    base = 2 ** 32 - 3000
    lines = []
    seq = 0
    for k in range(120):
        t = (base + k * 500) % 2 ** 32
        f = encode_frame(Frame(seq, "EW", 8000, 45000)).rstrip(b"\n") + b"\n"
        seq += 1
        lines += [f"B {t} {f.hex()}", f"T {t}"]
    out = subprocess.run([str(cli)], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True).stdout.split("\n")
    states = [x.split()[0] for x in out if x]
    assert "GREEN" in states and states[-1] == "GREEN"
    assert int(out[-2].split()[-1]) == 0          # never fell back to flash because of the wrap


def test_sketch_compiles_against_mock_and_passes_smoke_test(tmp_path):
    if shutil.which("g++") is None:
        pytest.skip("g++ not installed")
    core_o, exe = tmp_path / "core.o", tmp_path / "smoke"
    subprocess.run(["gcc", "-Wall", "-Wextra", "-std=c99", "-O2", "-c", str(FW / "safe_controller" / "safe_core.c"), "-o", str(core_o)], check=True)
    subprocess.run(["g++", "-Wall", "-std=c++11", "-O2", f"-I{FW / 'safe_controller'}",
                    str(FW / "host_test" / "sketch_smoke.cpp"), str(core_o), "-o", str(exe)], check=True)
    r = subprocess.run([str(exe)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "smoke test OK" in r.stdout
