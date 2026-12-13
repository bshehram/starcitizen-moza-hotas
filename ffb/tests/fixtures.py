"""Invented telemetry streams for the ffb tests (plan A9): every value here is made up, and no
file from dashboard/data/ is read or copied. Each function yields (time, snapshot) every 67 ms, in
the reader's snapshot shape: {"source", "stale", "readings", "withheld", "other", "schema"}.

The invented personal values (a balance, a seat, an entity id, a preset name) are there so a test
can show the model drops them.
"""
DT = 0.067
CLASS_A, CLASS_B = "TEST_Skiff", "TEST_Barge"
ENTITY_A, ENTITY_B = "TEST_Skiff_100000001", "TEST_Barge_100000002"
BALANCE = 4242424
SEAT = "TEST_seat_pilot_100000003"
PRESET = "TEST preset alpha"
REST = 1.6                     # the invented rest height of CLASS_A
ABSENT = object()              # a value that removes its key


def snapshot(vehicle=True, seated=True, pilot=True, other=None, withheld=None, **values):
    """One snapshot: a seated pilot in a CLASS_A spaceship at rest on its gear, every count full,
    unless `values` say otherwise (a value of ABSENT drops the reading)."""
    readings = {"balance_auec": BALANCE, "locomotion": "SEATED" if seated else "ON_FOOT",
                "crew_role": "PILOT" if pilot else "CREW", "seat": SEAT, "in_vehicle": vehicle}
    held = {}
    if vehicle:
        readings.update({"vehicle_class": CLASS_A, "vehicle_entity": ENTITY_A,
                         "vehicle_type": "SPACESHIP", "landed": False, "gear": "DEPLOYED",
                         "speed_mps": 0.0, "vertical_speed_mps": 0.0, "radar_altitude_m": 10.0,
                         "g_force": 1.0, "g_limit": 9.0, "boost_engaged": False, "decoys": 24,
                         "noise": 12, "weapon_preset": PRESET})
        held = {"vtol": "DEPLOYED"}
    for key, value in values.items():
        if value is ABSENT:
            readings.pop(key, None)
        else:
            readings[key] = value
    held.update(withheld or {})
    return {"source": "telemetry", "stale": False, "readings": readings, "withheld": held,
            "other": other or {}, "schema": "fixture"}


def density(value):
    """The `other` part that carries an atmospheric density."""
    return {"vehicle": {"state": {"flight": {"instruments": {"atmospheric_density": value}}}}}


def stream(seconds, at):
    """(t, at(t)) every DT for `seconds`; `at` returns a snapshot, or None for none (a hole)."""
    for i in range(int(seconds / DT) + 1):
        t = round(i * DT, 6)
        snap = at(t)
        if snap is not None:
            yield t, snap


def sit_down_gear_deployed():
    """Seated with no vehicle part for 1 s; then the part appears. Its first snapshot reads
    defaults (the counts 0, as F4 saw, and the gear RETRACTED, invented in the same spirit); from
    the next one on the gear is DEPLOYED and the counts full. No one-shot may fire."""
    first = round(int(1.0 / DT + 1) * DT, 6)

    def at(t):
        if t < 1.0:
            return snapshot(vehicle=False)
        if t <= first:
            return snapshot(gear="RETRACTED", decoys=0, noise=0, landed=True)
        return snapshot(landed=True)
    return stream(3.0, at)


def gear_cycle():
    """RETRACTED, DEPLOYING at 1 s, DEPLOYED at 3 s, RETRACTING at 4 s, RETRACTED at 6 s."""
    def at(t):
        word = "RETRACTED" if t < 1 else "DEPLOYING" if t < 3 else "DEPLOYED" if t < 4 \
            else "RETRACTING" if t < 6 else "RETRACTED"
        return snapshot(gear=word)
    return stream(7.0, at)


def gear_flip():
    """The gear reading flips between DEPLOYING and RETRACTING at every snapshot from 1 s."""
    def at(t):
        return snapshot(gear="RETRACTED" if t < 1 else
                        ("DEPLOYING" if int(round(t / DT)) % 2 else "RETRACTING"))
    return stream(4.0, at)


def vtol_cycle(always_deployed=False):
    """VTOL DEPLOYED, RETRACTING at 1 s, RETRACTED at 2 s, DEPLOYING at 3 s, DEPLOYED at 4 s;
    with `always_deployed`, a ship without VTOL: DEPLOYED throughout."""
    def at(t):
        word = "DEPLOYED" if always_deployed or t < 1 else "RETRACTING" if t < 2 \
            else "RETRACTED" if t < 3 else "DEPLOYING" if t < 4 else "DEPLOYED"
        return snapshot(withheld={"vtol": word})
    return stream(5.0, at)


def boost(seconds=3.0):
    """Boost engaged from 1 s for `seconds`."""
    return stream(seconds + 2.0, lambda t: snapshot(boost_engaged=1.0 <= t < 1.0 + seconds))


def _flight(plan):
    """A vertical flight of CLASS_A from a list of (until t, radar altitude function of t,
    vertical speed, landed)."""
    def at(t):
        for until, alt, vs, landed in plan:
            if t < until:
                return snapshot(radar_altitude_m=round(alt(t), 6), vertical_speed_mps=vs(t),
                                landed=landed)
        return None
    return stream(plan[-1][0] - 1e-9, at)


def _descend(top, start, floor, rate=2.0):
    """Altitude and vertical speed of a descent from `top` at `start`, stopping at `floor`."""
    def alt(t):
        return max(floor, top - rate * (t - start))

    def vs(t):
        return -rate if top - rate * (t - start) > floor else 0.0
    return alt, vs


def two_landings(sink=2.0):
    """Two landings of CLASS_A at `sink` m/s onto its rest height REST, `landed` true 2.5 s after
    each contact: the first teaches the rest height (after 1 s landed), the second bumps."""
    c1 = 1.0 + (10.0 - REST) / sink
    c2 = 15.2 + (10.0 - REST) / sink
    d1, d2 = _descend(10.0, 1.0, REST, sink), _descend(10.0, 15.2, REST, sink)
    return _flight([
        (1.0, lambda t: 10.0, lambda t: 0.0, False),
        (c1 + 2.5, d1[0], d1[1], False),
        (10.0, lambda t: REST, lambda t: 0.0, True),
        (14.2, lambda t: min(10.0, REST + 2.0 * (t - 10.0)), lambda t: 2.0, False),
        (15.2, lambda t: 10.0, lambda t: 0.0, False),
        (c2 + 2.5, d2[0], d2[1], False),
        (c2 + 5.0, lambda t: REST, lambda t: 0.0, True)])


def contact_times(sink=2.0):
    return 1.0 + (10.0 - REST) / sink, 15.2 + (10.0 - REST) / sink


def hover(height=5.0):
    """A still hover `height` m above REST for 5 s (the test supplies the learned rest height)."""
    return _flight([(5.0, lambda t: REST + height, lambda t: 0.0, False)])


def descent_stops_above(gap=2.0):
    """From 10 m down at 2 m/s to `gap` m above REST, then still for 3 s."""
    alt, vs = _descend(10.0, 0.5, REST + gap, 2.0)
    return _flight([(0.5 + (10.0 - REST - gap) / 2.0 + 3.0, alt, vs, False)])


def landed_alone():
    """Armed at 10 m, down at 2 m/s onto ground whose radar altitude reads 0.8 m above REST, then
    `landed` true 2.5 s after contact: the radar never comes within TD_TOL of the rest height."""
    floor = REST + 0.8
    alt, vs = _descend(10.0, 0.5, floor, 2.0)
    contact = 0.5 + (10.0 - floor) / 2.0
    return _flight([(contact + 2.5, alt, vs, False),
                    (contact + 5.0, lambda t: floor, lambda t: 0.0, True)])


def flicker(seconds=3.0):
    """CLASS_A (the test supplies its learned rest height) sinking at 1 m/s with the gear DEPLOYED,
    while the radar altitude alternates, snapshot by snapshot, between 3 m above REST (arming) and
    REST (arriving): a reading that flickers between a pad and the ground beside it (G2)."""
    def at(t):
        up = int(round(t / DT)) % 2 == 0
        return snapshot(radar_altitude_m=REST + 3.0 if up else REST, vertical_speed_mps=-1.0)
    return stream(seconds, at)


def descent_past_window():
    """Armed at 10 m; from 1 s a fast descent (0.5 m a snapshot) whose snapshots pass from 0.25 m
    above REST (over the window) to 0.25 m under it (more than TD_TOL under), then still there:
    no snapshot is ever within TD_TOL of REST (G5). `landed` turns true 2.5 s later."""
    steps = 16

    def at(t):
        i = int(round(t / DT))
        k = i - int(round(1.0 / DT))
        if k < 0:
            return snapshot(radar_altitude_m=10.0)
        if k <= steps:
            return snapshot(radar_altitude_m=round(REST + 0.25 + 0.5 * (steps - k), 6),
                            vertical_speed_mps=-0.5 / DT)
        return snapshot(radar_altitude_m=REST - 0.25, landed=(k - steps) * DT >= 2.5)
    return stream(5.0, at)


def counts_left_out(after, before=5):
    """Decoys at `before`, then one snapshot at 1 s with both counts left out while the weapons
    message is there (`weapon_preset` kept), then decoys at `after` (G8)."""
    hole_t = round(int(1.0 / DT + 1) * DT, 6)

    def at(t):
        if t == hole_t:
            return snapshot(decoys=ABSENT, noise=ABSENT)
        return snapshot(decoys=before if t < hole_t else after)
    return stream(3.0, at)


def counts(changes, seconds=3.0, base=(24, 12)):
    """Decoys and noise at `base`, changed at given times: [(t, decoys, noise)], each held
    until the next."""
    def at(t):
        d, n = base
        for when, dd, nn in changes:
            if t >= when:
                d, n = dd, nn
        return snapshot(decoys=d if d is not None else ABSENT,
                        noise=n if n is not None else ABSENT,
                        weapon_preset=ABSENT if d is None and n is None else PRESET)
    return stream(seconds, at)


def countermeasure_one():
    return counts([(1.0, 23, 12)])


def countermeasure_burst():
    """Four decoys, one a snapshot, from 1 s."""
    return counts([(1.0 + i * DT - 0.001, 23 - i, 12) for i in range(4)])


def countermeasure_rearm():
    """A rearm: both counts go up by 4 (inside the 1 to 8 a launch could drop them by)."""
    return counts([(1.0, 24, 12)], base=(20, 8))


def first_snapshot_zero_counts():
    """The vehicle part appears at 1 s reading both counts 0, right one snapshot later; one real
    decoy launch at 2.5 s."""
    first = round(int(1.0 / DT + 1) * DT, 6)

    def at(t):
        if t < 1.0:
            return snapshot(vehicle=False)
        if t <= first:
            return snapshot(decoys=0, noise=0)
        return snapshot(decoys=23 if t >= 2.5 else 24)
    return stream(4.0, at)


def climb_thick_air():
    """At 200 m/s through air whose density falls from 1.2 to 0 over 10 s (units invented)."""
    return stream(11.0, lambda t: snapshot(speed_mps=200.0,
                                           other=density(max(0.0, 1.2 * (1 - t / 10.0)))))


def turn(g_from=1.0, g_to=9.0):
    """g_from for 1 s, a step to g_to for 4 s, back to g_from for 4 s."""
    return stream(9.0, lambda t: snapshot(g_force=g_to if 1.0 <= t < 5.0 else g_from))


def spike(g=40.0):
    """1 G with one snapshot of `g` at 1 s."""
    at_spike = round(int(1.0 / DT + 1) * DT, 6)
    return stream(3.0, lambda t: snapshot(g_force=g if t == at_spike else 1.0))


def hole(start=1.0, length=2.0):
    """Boost engaged throughout; no snapshot from `start` for `length` s."""
    return stream(start + length + 1.0,
                  lambda t: None if start <= t < start + length else snapshot(boost_engaged=True))


def change_of_ship():
    """CLASS_A for 2 s (gear DEPLOYED, VTOL DEPLOYED, 24 decoys, 12 noise); then CLASS_B in one
    snapshot (gear RETRACTED, VTOL RETRACTED, 16 decoys, 8 noise); at 4 s its gear DEPLOYING."""
    def at(t):
        if t < 2.0:
            return snapshot()
        return snapshot(vehicle_class=CLASS_B, vehicle_entity=ENTITY_B,
                        gear="DEPLOYING" if t >= 4.0 else "RETRACTED", decoys=16, noise=8,
                        withheld={"vtol": "RETRACTED"})
    return stream(5.0, at)


def leave_seat_mid_boost():
    """Boost from 1 s; at 2 s the vehicle part goes (still SEATED), ON_FOOT from 4 s."""
    def at(t):
        if t < 2.0:
            return snapshot(boost_engaged=t >= 1.0)
        return snapshot(vehicle=False, seated=t < 4.0)
    return stream(5.0, at)
