"""Invented telemetry streams for the ffb tests (plan A9): every value here is made up, and no
file from dashboard/data/ is read or copied. Each function yields (time, snapshot) every 67 ms, in
the reader's snapshot shape: {"source", "stale", "readings", "withheld", "other", "schema"}.

The invented personal values (a balance, a seat, an entity id, a preset name) are there so a test
can show the model drops them.

Section 13 (the fourteen effects): `seated` makes Inputs by hand with every field of 13.6, `rig`
a RigNow, and `drive` runs a list of (t, Inputs) and the rig through the real effects and governor
onto a FakeBase, so an effect's test does not depend on the model reading a snapshot.
"""
import scffb_testlib as tl
from scffb import base, effects, governor, limits
from scffb.model import Inputs
from scffb.sources import RigNow

DT = 0.067
CLASS_A, CLASS_B = "TEST_Skiff", "TEST_Barge"
ENTITY_A, ENTITY_B = "TEST_Skiff_100000001", "TEST_Barge_100000002"
BALANCE = 4242424
SEAT = "TEST_seat_pilot_100000003"
PRESET = "TEST preset alpha"
REST = 1.6                     # CLASS_A's radar altitude while landed ...
TOUCH = 0.2                    # ... and in the air as its gear touches: the reading goes on down past
                               # REST before the contact, as the real one does (T1082)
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
    """Two landings of CLASS_A at `sink` m/s. As in the traces of Dec 17 to 19, 2026 (T1082): the
    radar altitude passes REST in the air and reads TOUCH at the contact, `landed` turns true there
    with the ship still sinking for 0.1 s, and reads REST from then on."""
    c1, c2 = contact_times(sink)
    d1, d2 = _descend(10.0, 1.0, TOUCH, sink), _descend(10.0, 15.2, TOUCH, sink)
    return _flight([
        (1.0, lambda t: 10.0, lambda t: 0.0, False),
        (c1, d1[0], d1[1], False),
        (10.0, lambda t: REST, lambda t: -sink if t < c1 + 0.1 else 0.0, True),
        (14.2, lambda t: min(10.0, REST + 2.0 * (t - 10.0)), lambda t: 2.0, False),
        (15.2, lambda t: 10.0, lambda t: 0.0, False),
        (c2, d2[0], d2[1], False),
        (c2 + 2.5, lambda t: REST, lambda t: -sink if t < c2 + 0.1 else 0.0, True)])


def contact_times(sink=2.0):
    return 1.0 + (10.0 - TOUCH) / sink, 15.2 + (10.0 - TOUCH) / sink


def hover(height=5.0):
    """A still hover `height` m above REST for 5 s."""
    return _flight([(5.0, lambda t: REST + height, lambda t: 0.0, False)])


def descent_stops_above(gap=2.0):
    """From 10 m down at 2 m/s to `gap` m above REST, then still for 3 s."""
    alt, vs = _descend(10.0, 0.5, REST + gap, 2.0)
    return _flight([(0.5 + (10.0 - REST - gap) / 2.0 + 3.0, alt, vs, False)])


def landed_alone():
    """Still on the ground with `landed` false for 2.5 s, then true: no sink, so no landing."""
    return _flight([(2.5, lambda t: REST, lambda t: 0.0, False),
                    (5.0, lambda t: REST, lambda t: 0.0, True)])


def flicker(seconds=3.0):
    """CLASS_A sinking at 1 m/s with the gear DEPLOYED while `landed` alternates, snapshot by
    snapshot: a ship settling on uneven ground (G2)."""
    def at(t):
        return snapshot(radar_altitude_m=REST, vertical_speed_mps=-1.0,
                        landed=int(round(t / DT)) % 2 == 1)
    return stream(seconds, at)


def low_pass():
    """Down at 2 m/s through REST to 0.4 m, then up again, never landed: the radar altitude crosses
    the landed height twice in the air (the old rule bumped here, T1082)."""
    low = 0.5 + (10.0 - 0.4) / 2.0
    return _flight([(0.5, lambda t: 10.0, lambda t: 0.0, False),
                    (low, lambda t: 10.0 - 2.0 * (t - 0.5), lambda t: -2.0, False),
                    (low + 4.0, lambda t: 0.4 + 2.0 * (t - low), lambda t: 2.0, False)])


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


CLIMB_SPEED = 250.0            # q = 1.2 x 250^2 = 75,000 at the start: over Q_MAX


def climb_thick_air():
    """At CLIMB_SPEED m/s through air whose density falls from 1.2 to 0 over 10 s (units
    invented)."""
    return stream(11.0, lambda t: snapshot(speed_mps=CLIMB_SPEED,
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


# --- section 13: Inputs and the rig by hand ----------------------------------------------------
FLYING = dict(locomotion="SEATED", crew_role="PILOT", in_vehicle=True, vehicle_type="SPACESHIP",
              vehicle_class=CLASS_A, entity_changed=False, landed=False, gear="RETRACTED",
              vtol="RETRACTED", boost_engaged=False, speed_mps=100.0, vertical_speed_mps=0.0,
              radar_altitude_m=500.0, g_force=1.0, decoys=24, noise=12, atmospheric_density=0.0,
              g_limit=9.0, boost_critical=False, warn_hit="NOMINAL", warn_misl="NOMINAL",
              power_engines=True, power_weapons=True, weapons_ready=True, master="SCM",
              jump=False,
              # section 13.16.6: flying by hand, ESP and G-safe on, every light NOMINAL, everything
              # powered, lights and night vision off, boost full, the hydrogen at 0.91
              esp=True, g_safe=True, warn_prox="NOMINAL", warn_shld="NOMINAL",
              power_powerplants=True, power_shields=True, power_sensors=True, lights_on=False,
              lamp=False, boost_reserves=1.0, fuel_hydrogen=0.91)


def seated(seq, t, **values):
    """Inputs of a seated pilot flying a CLASS_A spaceship in SCM, gear up, weapons powered and
    ready, every light NOMINAL, ESP and G-safe on, unless `values` say otherwise."""
    return Inputs(seq=seq, t=t, **dict(FLYING, **values))


def rig(held=(), pressed=(), mtq_held=(), ab6=True, mtq_pressed=(), mtq=True, flaps=0.0,
        ab6_changes=None, mtq_changes=None, ab6_ages=None, mtq_ages=None):
    """A RigNow: the AB6's buttons held and pressed (None for both when `ab6` is false), the MTQ's
    (None for both, and for its levers, when `mtq` is false), the FLAPS lever (0 to 1, None) and
    each device's ordered changes ((button, 1 pressed or 0 released), ...), None by default (the
    masks alone, as in a replay), with their ages in s (None: not timed)."""
    return RigNow(frozenset(held) if ab6 else None, tuple(pressed) if ab6 else None,
                  frozenset(mtq_held) if mtq else None, tuple(mtq_pressed) if mtq else None,
                  (0.5, 0.5) if ab6 else None, flaps if mtq else None, 0.0 if mtq else None,
                  ab6_changes if ab6 else None, mtq_changes if mtq else None,
                  ab6_ages if ab6 else None, mtq_ages if mtq else None)


def presses(events, at=None):
    """A rig over time from a list of presses, for `drive`'s `rig_at` (section 13.10): `events` is
    [(device, button, down, up)] with times in s ("ab6" or "mtq"); a button is held from `down`
    until before `up`, and its press is handed to the first read at or after `down` (one read a
    tick, TICK_S), so a press and release inside one read is pressed and not held. `at(now)` gives
    other keywords of `rig` (flaps, ab6=False, ...)."""
    def rig_at(now):
        held = {"ab6": set(), "mtq": set()}
        down = {"ab6": [], "mtq": []}
        for device, button, t_down, t_up in events:
            if t_down <= now + 1e-9 < t_up:
                held[device].add(button)
            if now - limits.TICK_S < t_down <= now + 1e-9:
                down[device].append(button)
        extra = at(now) if at is not None else {}
        return rig(held=held["ab6"], pressed=down["ab6"], mtq_held=held["mtq"],
                   mtq_pressed=down["mtq"], **extra)
    return rig_at


def inputs(seconds, at, start=0.0):
    """[(t, Inputs)] every DT for `seconds`: at(t) gives the values that differ from FLYING (a
    dict), or None for no snapshot (a hole)."""
    out, seq = [], 0
    for i in range(int(seconds / DT) + 1):
        t = round(start + i * DT, 6)
        values = at(t)
        if values is not None:
            seq += 1
            out.append((t, seated(seq, t, **values)))
    return out


def drive(stream, rig_at=None, knob_at=None, cfg=None, state=None, tail=0.5, cap=None,
          flags=None):
    """Tick every TICK_S from the first Inputs to the last plus `tail`, handing the newest Inputs
    (age now - its time), the rig `rig_at(now)` and the knob `knob_at(now)` (default: detent 17,
    guns) to a Governor with the real effects. Returns tl.Run(clock, base, governor, None,
    results) with results [(now, Result, Inputs)]."""
    clock = tl.Clock(stream[0][0] if stream else 0.0)
    fake = base.FakeBase(clock)
    fake.open()
    gov = governor.Governor(fake, clock, state=state, cap=cap)
    start, end = clock(), (stream[-1][0] if stream else 0.0) + tail
    results, i, newest, k = [], 0, None, 0
    flags = tl.ON if flags is None else flags
    while True:
        now = round(start + k * limits.TICK_S, 9)
        if now > end + 1e-9:
            break
        clock.set(now)
        while i < len(stream) and stream[i][0] <= now + 1e-9:
            newest = stream[i]
            i += 1
        f = flags._replace(knob=knob_at(now) if knob_at is not None else 17,
                           rig=rig_at(now) if rig_at is not None else None)
        got = gov.tick(newest[1] if newest else None, now - newest[0] if newest else None, f,
                       cfg)
        results.append((now, got, newest[1] if newest else None))
        k += 1
    return tl.Run(clock, fake, gov, None, results)


def plays(run, why):
    """The Sent records of one `why` word, in order (each a Sent of the governor's log)."""
    return [s for _t, r, _i in run.results for s in r.sent if s.why == why]


def slot_sends(run, slot, method="periodic"):
    return [c for c in run.base.calls if c.method == method and c.outcome == "ok"
            and c.args[0] == slot]


EFFECT_OF_SLOT = dict(tl.SLOT_EFFECT)
EFFECT_OF_SLOT[effects.BOOST_KICK_SLOT] = "boost_kick"
