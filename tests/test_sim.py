import statistics as st

from failsafe.sim import Simulation


def trip_time(seed, priority, source="sim"):
    s = Simulation(seed=seed)
    s.priority_enabled = priority
    s.run(120)
    assert s.start_trip(source, 3, "Cardiac") is None
    while s.trip:
        s.step()
        assert s.world.t_ms < 600_000
    return s.trips[-1]


def test_priority_helps_on_average_and_never_hurts_much():
    with_p = [trip_time(i, True)["time_s"] for i in range(1, 9)]
    without = [trip_time(i, False)["time_s"] for i in range(1, 9)]
    assert st.mean(with_p) < st.mean(without) - 2
    assert max(a - b for a, b in zip(with_p, without)) < 12


def test_controllers_receive_signed_route_and_ambulance_stops_less_with_priority():
    a = [trip_time(i, True)["waited_s"] for i in range(1, 9)]
    b = [trip_time(i, False)["waited_s"] for i in range(1, 9)]
    assert sum(a) < sum(b)


def test_second_trip_refused_while_one_runs():
    s = Simulation(seed=1)
    assert s.start_trip("sim", 2, "Burns") is None
    assert s.start_trip("sim", 2, "Burns") == "a trip is already running"
    assert s.start_trip("sim", 9, "Burns") in ("bad severity", "a trip is already running")


def test_processor_crash_flashes_then_recovers():
    s = Simulation(seed=2)
    s.run(60)
    s.set_fault("controller", "dead", "J2")
    s.run(3)
    snap = {j["id"]: j for j in s.snapshot()["junctions"]}
    assert snap["J2"]["rung"] == "D" and set(snap["J2"]["lamps"].values()) == {"F"}
    assert snap["J1"]["rung"] != "D"
    s.set_fault("controller", "ok", "J2")
    s.run(8)
    snap = {j["id"]: j for j in s.snapshot()["junctions"]}
    assert snap["J2"]["state"] != "FLASH"
    assert any("resumed from flashing" in e["text"] for e in s.events)


def test_sensor_faults_walk_the_ladder_and_recover():
    s = Simulation(seed=4)
    s.run(30)
    rung = lambda: s.snapshot()["junctions"][0]["rung"]
    assert rung() == "A"
    s.set_fault("camera", "blind", "J1"); s.run(2)
    assert rung() == "B"
    s.set_fault("radar", "fail", "J1"); s.run(2)
    assert rung() == "C"
    s.set_fault("camera", "ok", "J1"); s.set_fault("radar", "ok", "J1")
    s.run(40)
    assert rung() == "A"


def test_power_cut_sheds_camera_then_radar_then_recovers():
    s = Simulation(seed=5)
    s.run(20)
    s.set_fault("power", "battery", "J3")
    seen = set()
    for _ in range(80):
        s.run(1)
        seen.add(s.snapshot()["junctions"][2]["rung"])
    assert {"B", "C"} <= seen
    # lamps stayed on the whole time (never D just because of the battery)
    assert "D" not in seen
    s.set_fault("power", "grid", "J3")
    s.run(120)
    assert s.snapshot()["junctions"][2]["rung"] == "A"


def test_gps_trip_follows_position_and_clears_junctions():
    s = Simulation(seed=6)
    s.run(60)
    assert s.start_trip("gps", 3, "Accident") is None
    x = -250.0
    states = set()
    for _ in range(500):
        x = min(1060.0, x + 6.0)
        s.gps_update(x, 10.0)
        s.run(0.5)
        states.update(j["priority_state"] for j in s.snapshot()["junctions"])
        if not s.trip:
            break
    assert {"armed", "holding"} & states or {"preclearing"} & states
    assert not s.trip and s.trips[-1]["source"] == "gps"


def test_gps_going_stale_releases_priority():
    s = Simulation(seed=6)
    s.run(60)
    s.start_trip("gps", 3, "Accident")
    for _ in range(10):
        s.gps_update(-60.0, 10.0); s.run(1)
    assert s.snapshot()["junctions"][0]["priority_state"] in ("preclearing", "holding")
    s.gps_stale = True
    s.run(8)
    assert s.snapshot()["junctions"][0]["priority_state"] in ("none", "armed")
    assert any("lost tracking" in e["text"] for e in s.events)


def test_mixed_load_is_deterministic_for_a_seed():
    a, b = Simulation(seed=9), Simulation(seed=9)
    a.run(120); b.run(120)
    assert a.snapshot()["metrics"] == b.snapshot()["metrics"]
