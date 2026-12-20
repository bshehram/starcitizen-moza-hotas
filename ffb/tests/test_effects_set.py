"""The effects of section 13.4 (R57) and the rig's stand-ins with the fire mode (R58), on Inputs and
a RigNow made by hand (fixtures.seated, fixtures.rig). "Never" cases first in each class."""
import math
import unittest
from unittest import mock

import scffb_testlib as tl
import fixtures as fx
from scffb import effects, limits

SIZE = tl.SIZE                  # the plan's one size (13.4), the tests' own copy of it

LIT = ("MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING", "MAJOR_ON")
CALM = 1.0                         # s of plain flight first: the settle window has passed


def wants(at, seconds=4.0, state=None, cfg=None):
    """effects.wanted over fx.inputs(seconds, at): [(t, Command)] and the State."""
    state = effects.State() if state is None else state
    prev, out = None, []
    for t, i in fx.inputs(seconds, at):
        out += [(t, c) for c in effects.wanted(i, prev, state, cfg)]
        prev = i
    return out, state


def whys(out, why):
    return [t for t, c in out if c.why == why]


def one(out, why):
    got = [c for _t, c in out if c.why == why]
    return got[0] if got else None


class Shapes(unittest.TestCase):
    def test_R57_fourteen_effects_every_size_70(self):
        # The fourteen of 13.4 first; 13.10's six and the ping follow (test_effects_tools.py).
        self.assertEqual(effects.EFFECTS[:14], (
            "thrust", "boost", "gunfire", "hit", "countermeasure", "missile_launch",
            "missile_warning", "gear", "vtol", "touchdown", "buffet", "quantum", "stiffness",
            "engines"))
        self.assertEqual(len(set(effects.EFFECTS)), 33)     # with 13.10's seven and 13.16's twelve
        for name in ("THRUST_PCT", "BOOST_PCT", "KICK_PCT", "GUN_PCT", "HIT_PCT", "CM_PCT",
                     "LAUNCH_PCT", "WARN_PCT", "THUNK_PCT", "BUFFET_PCT", "QUANTUM_PCT",
                     "EXIT_PCT", "ENGINES_PCT"):
            self.assertEqual(getattr(effects, name), SIZE, name)
        self.assertEqual(effects.TD_PCT, (SIZE, SIZE))
        slots = list(effects.SLOT.values()) + list(effects.STIFF_SLOTS.values()) + \
            [effects.BOOST_KICK_SLOT]
        self.assertEqual(sorted(slots), sorted(limits.SLOTS))       # 1-13, 15-24: F8's 14 unused
        self.assertNotIn(14, limits.SLOTS)

    def test_R57_the_table_row_by_row(self):
        """(slot, axis, wave, period, length or None for a bed, rank) of each, as 13.4."""
        rows = {"thrust": (9, "x", "sine", 28, None, 2), "boost": (1, "y", "sine", 50, None, 2),
                "boost critical": (1, "y", "square", 100, None, 2),
                "boost kick": (17, "y", "square", 100, 100, 0),
                "hit": (10, "x", "square", 40, 80, 0),
                "missile warning": (11, "x", "square", 60, 60, 1),
                "quantum spool": (15, "x", "sine", 40, None, 2),
                "quantum exit": (15, "x", "square", 100, 200, 0),   # R93 (V4)
                "engines on": (16, "y", "sine", 40, 400, 0),       # ten whole periods (A3)
                "engines off": (16, "y", "square", 70, 70, 0),      # R93 (V4)
                "gunfire": (12, "y", "square", 100, None, 1),
                "gunfire 2": (12, "y", "square", 60, None, 1),
                "missile launch": (13, "x", "square", 60, 120, 0)}
        gaps = {"boost kick": 500, "hit": 300, "missile warning": 400, "engines on": 1000,
                "engines off": 1000, "missile launch": 400, "quantum exit": 1000}   # F-C
        seen = {}

        def note(cmds):
            for c in cmds:
                seen.setdefault(c.why, c)
        state = effects.State()
        prev = None
        for t, i in fx.inputs(30.0, story):
            note(effects.wanted(i, prev, state))
            note(effects.rig_wanted(fx.rig(held=held(t), pressed=pressed(t)), knob(t), i, state))
            prev = i
        self.assertEqual(set(rows) - set(seen), set())
        for why, (slot, axis, wave, period, length, rank) in rows.items():
            c = seen[why]
            self.assertEqual((c.slot, c.axis, c.wave, c.period_ms, c.rank), (slot, axis, wave,
                                                                             period, rank), why)
            if why != "thrust":                     # its size follows the load (class Thrust)
                self.assertEqual(c.magnitude, SIZE, why)
            self.assertEqual(c.continuous, length is None, why)
            self.assertEqual(c.duration_ms, limits.MAX_LIFE_MS if length is None else length, why)
            self.assertEqual(c.min_gap_ms, gaps.get(why), why)


def story(t):
    """Thirty invented seconds that bring every effect of the table once (for the row test)."""
    v = {}
    if 2.0 <= t < 4.0:
        v.update(boost_engaged=True, boost_critical=t >= 3.0)
    if 4.0 <= t < 4.5:
        v.update(warn_hit="MAJOR_FLASHING", warn_misl="MAJOR_ON")
    if 5.0 <= t < 6.0:
        v.update(g_force=9.0)
    if 6.0 <= t < 7.0:
        v.update(power_engines=False)
    if 8.0 <= t < 20.0:
        v.update(jump=True, esp=False, g_safe=False)   # the drive's mark (13.19 T2): both fall
    return v


def held(t):
    return {1, 6} if 21.0 <= t < 21.5 else ({1} if 22.0 <= t < 22.5 else set())


def pressed(t):
    return (2,) if 25.0 <= t < 25.0 + fx.DT else ()


def knob(t):
    return 2 if t >= 24.0 else 1


class Thrust(unittest.TestCase):
    def test_R57_never_with_g_not_known_or_under_a_quarter_load(self):
        out, _ = wants(lambda t: {"g_force": None})
        self.assertEqual(whys(out, "thrust"), [])
        out, _ = wants(lambda t: {"g_force": 2.2, "g_limit": 9.0})        # load 0.244
        self.assertEqual(whys(out, "thrust"), [])

    def test_R57_size_follows_the_load_and_the_ship_gauge(self):
        for g, limit, load in ((9.0, 9.0, 1.0), (13.0, 9.0, 1.0), (6.0, 2.0, 0.6),
                               (6.0, None, 0.6), (6.0, 12.0, 0.5)):
            out, state = wants(lambda t: {"g_force": g, "g_limit": limit}, seconds=4.0)
            got = [c for _t, c in out if c.why == "thrust"]
            self.assertAlmostEqual(state.load, load, 3, (g, limit))
            want = SIZE * (load - 0.25) / 0.75
            self.assertAlmostEqual(got[-1].magnitude, want, 2, (g, limit))
            self.assertTrue(all(c.magnitude <= SIZE for c in got))

    def test_F_I_a_step_of_up_to_15_g_is_taken_a_larger_one_ignored(self):
        """13.4 row 13: a step of more than 15 G (was 6) between two snapshots is ignored for that
        snapshot; 15 or less goes into the filter."""
        self.assertEqual(effects.G_STEP_MAX, 15.0)
        for step, moves in ((14.9, True), (15.0, True), (15.5, False), (20.0, False)):
            state = effects.State()
            for seq in range(1, 31):                         # 2 s at 1 G: the filter settles
                effects.load(fx.seated(seq, seq * fx.DT, g_force=1.0, g_limit=30.0), state)
            before = state.g_filtered
            effects.load(fx.seated(31, 31 * fx.DT, g_force=1.0 + step, g_limit=30.0), state)
            self.assertEqual(state.g_filtered > before + 1.0, moves, step)

    def test_R57_one_filtered_g_for_thrust_and_stiffness(self):
        out, state = wants(lambda t: {"g_force": 6.0, "g_limit": 12.0})
        last = [c for _t, c in out][-3:]
        thrust = [c for c in last if c.effect == "thrust"][0]
        springs = [c for c in last if c.effect == "stiffness"]
        share = (state.load - 0.25) / 0.75
        self.assertAlmostEqual(thrust.magnitude, SIZE * share, 9)
        self.assertEqual([round(c.coefficient, 9) for c in springs], [round(100 * share, 9)] * 2)


class BoostKick(unittest.TestCase):
    def test_R57_never_from_not_known_or_in_the_settle_window(self):
        out, _ = wants(lambda t: {"boost_engaged": None if t < 2 else True})
        self.assertEqual(whys(out, "boost kick"), [])
        out, _ = wants(lambda t: {"boost_engaged": t >= 0.2})
        self.assertEqual(whys(out, "boost kick"), [])

    def test_R57_once_at_the_start_and_the_critical_wave(self):
        out, _ = wants(lambda t: {"boost_engaged": 2.0 <= t < 3.5, "boost_critical": t >= 3.0})
        self.assertEqual(len(whys(out, "boost kick")), 1)
        kick = one(out, "boost kick")
        self.assertEqual((kick.effect, effects.setting_name(kick.effect)), ("boost_kick", "boost"))
        off = wants(lambda t: {"boost_engaged": 2.0 <= t < 3.5}, cfg=tl.cfg(boost=(False, 100)))
        self.assertEqual(whys(off[0], "boost kick"), [])              # it follows boost's switch
        self.assertTrue(whys(out, "boost critical"))
        self.assertTrue(all(t >= 3.0 for t in whys(out, "boost critical")))


class Hit(unittest.TestCase):
    def test_R57_never_from_off_or_not_known_or_lit_to_lit(self):
        for first in ("OFF", None, "MINOR_ON"):
            out, _ = wants(lambda t: {"warn_hit": first if t < 2 else "MAJOR_FLASHING"})
            self.assertEqual(whys(out, "hit"), [], first)

    def test_R57_nominal_to_each_lit_word_once_a_lighting(self):
        for word in LIT:
            out, _ = wants(lambda t: {"warn_hit": word if 2 <= t < 3 or t >= 3.5 else "NOMINAL"})
            self.assertEqual(len(whys(out, "hit")), 2, word)
            self.assertTrue(2.0 <= whys(out, "hit")[0] < 2.0 + fx.DT + 1e-9)


class MissileWarning(unittest.TestCase):
    def test_R57_never_with_off_nominal_or_not_known(self):
        for word in ("OFF", "NOMINAL", None):
            out, _ = wants(lambda t: {"warn_misl": word})
            self.assertEqual(whys(out, "missile warning"), [], word)

    def test_R57_asked_every_snapshot_played_once_per_its_gap(self):
        run = fx.drive(fx.inputs(4.0, lambda t: {"warn_misl": "MAJOR_FLASHING" if t >= 1.5
                                                 else "NOMINAL"}))
        got = fx.plays(run, "missile warning")
        self.assertGreaterEqual(len(got), 5)
        gaps = [b.t - a.t for a, b in zip(got, got[1:])]
        self.assertGreaterEqual(min(gaps), 0.4 - 1e-9)
        self.assertLess(max(gaps), 0.4 + fx.DT + limits.TICK_S)


def mark(v, on):
    """`v` with ESP and G-safe false where `on`, true elsewhere (13.19 T2: a spell starts on the
    drive's own mark, ESP falling with G-safe false), unless `v` sets them."""
    return dict({"esp": not on, "g_safe": not on}, **v)


class Quantum(unittest.TestCase):
    def spell(self, length, **extra):
        """A spell of `length` s from 1.0 s, with the drive's mark (`mark`) at its start."""
        def at(t):
            v = mark({"jump": 1.0 <= t < 1.0 + length}, 1.0 <= t < 1.0 + length)
            v.update({k: f(t) for k, f in extra.items()})
            return v
        return wants(at, seconds=length + 3.0)[0]

    def test_R57_never_with_the_gear_down_or_landed(self):
        for extra in ({"gear": lambda t: "DEPLOYED"}, {"landed": lambda t: True}):
            out = self.spell(12.0, **extra)
            self.assertEqual(whys(out, "quantum spool") + whys(out, "quantum exit"), [])

    def test_R57_a_12_s_spell_3_s_of_spool_one_exit(self):
        out = self.spell(12.0)
        spool = whys(out, "quantum spool")
        self.assertGreater(spool[0], 1.0 - 1e-9)
        self.assertLess(spool[-1] - spool[0], 3.0)
        self.assertGreater(spool[-1] - spool[0], 3.0 - 2 * fx.DT)
        exits = whys(out, "quantum exit")
        self.assertEqual(len(exits), 1)
        self.assertTrue(13.0 <= exits[0] < 13.0 + fx.DT + 1e-9)

    def test_R57_a_4_s_spell_spool_and_no_exit(self):
        out = self.spell(4.0)
        self.assertTrue(whys(out, "quantum spool"))
        self.assertEqual(whys(out, "quantum exit"), [])

    def assert_one_spell(self, out, exit_at=13.0):
        """One spool, in the spell's first 3 s only (no second spool), and one exit at `exit_at`
        (None: no exit at all)."""
        spool = whys(out, "quantum spool")
        self.assertTrue(spool)
        self.assertGreater(spool[0], 1.0 - 1e-9)
        self.assertLess(spool[-1], 1.0 + effects.QUANTUM_SPOOL_S)       # F-A: never a restart
        exits = whys(out, "quantum exit")
        if exit_at is None:
            self.assertEqual(exits, [])
        else:
            self.assertEqual(len(exits), 1)
            self.assertTrue(exit_at <= exits[0] < exit_at + fx.DT + 1e-9, exits)

    def flicker(self, *names, value=None, start=6.0, length=None):
        """A 12 s spell with `names` read as `value` from `start` for `length` s (one snapshot
        when None)."""
        first = round(round(start / fx.DT) * fx.DT, 6)

        def inside(t):
            if length is None:
                return abs(t - first) < 1e-6
            return start <= t < start + length
        extra = {n: (lambda t, n=n: value if inside(t) else
                     ((1.0 <= t < 13.0) if n == "jump" else
                      {"gear": "RETRACTED", "landed": False}[n])) for n in names}
        return self.spell(12.0, **extra)

    def test_R57_jump_not_known_for_one_snapshot_does_not_end_it(self):
        self.assert_one_spell(self.flicker("jump"))

    def test_F_B_gear_or_landed_not_known_for_a_snapshot_never_ends_it(self):
        """The lead's ruling on review EV (Dec 13, about 7:45 PM): no exit thump at the flicker,
        no second spool."""
        for names in (("gear",), ("landed",), ("gear", "jump"), ("gear", "landed", "jump")):
            with self.subTest(names=names):
                self.assert_one_spell(self.flicker(*names))

    def test_F_B_gear_or_landed_known_otherwise_while_jump_is_true_keeps_it(self):
        for names, value in ((("gear",), "DEPLOYED"), (("gear",), "DEPLOYING"),
                             (("landed",), True)):
            with self.subTest(names=names, value=value):
                self.assert_one_spell(self.flicker(*names, value=value, length=1.0))

    def test_F_B_jump_not_known_for_1_9_s_keeps_it(self):
        self.assert_one_spell(self.flicker("jump", start=6.0, length=1.9))

    def test_F_B_jump_not_known_for_2_1_s_ends_it_silently_and_true_after_restarts_nothing(self):
        """Not known past QUANTUM_UNKNOWN_S (2.0) ends the spell with no thump, and the true that
        follows starts no second spool: a new spell needs `jump` known false first."""
        self.assertEqual(effects.QUANTUM_UNKNOWN_S, 2.0)
        self.assert_one_spell(self.flicker("jump", start=6.0, length=2.1), exit_at=None)

    def test_F_B_jump_false_after_a_long_gap_no_thump(self):
        out = self.spell(12.0, jump=lambda t: None if 6.0 <= t < 9.0 else 1.0 <= t < 6.0)
        self.assert_one_spell(out, exit_at=None)

    def test_F_B_a_hole_in_the_snapshots_counts_as_not_known(self):
        """One not-known snapshot, then no snapshot for 3 s: a false or a true read after the hole
        ends the spell silently; after the true, nothing restarts until a false comes first."""
        for after, exit_at in ((False, None), (True, None)):
            def at(t, after=after):
                if 6.0 <= t < 6.0 + fx.DT:
                    return {"jump": None}
                if 6.0 + fx.DT <= t < 9.0:
                    return None                                   # a hole: no snapshot
                return mark({"jump": after if 9.0 <= t < 13.0 else (1.0 <= t < 6.0)},
                            1.0 <= t < 13.0)
            with self.subTest(after=after):
                self.assert_one_spell(wants(at, seconds=15.0)[0], exit_at=exit_at)

    def test_F_B_after_a_silent_end_a_fresh_false_to_true_starts_a_new_spell(self):
        def at(t):
            if 3.0 <= t < 5.5:
                return {"jump": None}                     # 2.5 s: a silent end
            if 5.5 <= t < 6.0:
                return {"jump": True}                     # no new spell: no false came first
            if 6.0 <= t < 7.0:
                return mark({"jump": False}, False)      # ESP back on before the new spell
            on = 1.0 <= t < 3.0 or 7.0 <= t < 14.0
            return mark({"jump": on}, on)
        out = wants(at, seconds=16.0)[0]
        spool = whys(out, "quantum spool")
        self.assertEqual([t for t in spool if t < 7.0 - 1e-9 and t >= 4.0], [])
        self.assertTrue(any(7.0 - 1e-9 <= t < 7.0 + fx.DT for t in spool))
        self.assertLess(spool[-1], 7.0 + effects.QUANTUM_SPOOL_S)
        exits = whys(out, "quantum exit")
        self.assertEqual(len(exits), 1)
        self.assertTrue(14.0 <= exits[0] < 14.0 + fx.DT + 1e-9, exits)


STEP = 0.063                       # the stream's own pace (13.19 R84's tests)


def wants63(at, seconds, state=None, cfg=None, times=None):
    """effects.wanted on snapshots STEP s apart (or at `times`): at(t) gives the values that differ
    from FLYING, None for no snapshot. Returns ([(t, Command)], State, [(t, Inputs)])."""
    state = effects.State() if state is None else state
    times = [round(k * STEP, 6) for k in range(int(round(seconds / STEP)) + 1)] \
        if times is None else times
    prev, out, seen, seq = None, [], [], 0
    for t in times:
        values = at(t)
        if values is None:
            continue
        seq += 1
        i = fx.seated(seq, t, **values)
        out += [(t, c) for c in effects.wanted(i, prev, state, cfg)]
        seen.append((t, i))
        prev = i
    return out, state, seen


def quantum(out):
    return [(t, c.why) for t, c in out if c.effect == "quantum"]


def at_or_after(t, step=STEP):
    """The first snapshot time of the STEP grid at or after `t`."""
    k = math.ceil(round(t / step, 9))
    return round(k * step, 6)


class QuantumMark(unittest.TestCase):
    """13.19 T2, R84: a spell starts only on the drive's own mark: `jump` true, the gear RETRACTED,
    `landed` false, `g_safe` false, and `esp` read true at most QUANTUM_EDGE_S before. Snapshots
    63 ms apart."""

    def test_R84_the_constant(self):
        self.assertEqual(effects.QUANTUM_EDGE_S, 1.0)

    def test_R84_a_esp_and_g_safe_fall_with_the_jump_spool_3_s_one_exit(self):
        fall, end = 1.008, at_or_after(9.0)            # 16 and 143 snapshots in

        def at(t):
            on = fall - 1e-9 <= t < end - 1e-9
            return {"jump": on, "esp": not on, "g_safe": not on}
        out = wants63(at, 11.0)[0]
        spool = [t for t, why in quantum(out) if why == "quantum spool"]
        self.assertEqual(spool[0], fall)
        self.assertLess(spool[-1], fall + effects.QUANTUM_SPOOL_S)
        self.assertGreater(spool[-1], fall + effects.QUANTUM_SPOOL_S - STEP - 1e-9)
        self.assertEqual([(t, w) for t, w in quantum(out) if w == "quantum exit"],
                         [(end, "quantum exit")])

    def test_R84_b_arena_commanders_shape_never_spools(self):
        """ESP false from the first snapshot, `jump` true for 30 s, G-safe true 10 s, false 10 s
        (a boost), true 10 s, then `jump` false: no quantum command at all (Z5)."""
        def at(t):
            return {"esp": False, "jump": t < 30.0 - 1e-9,
                    "g_safe": not (10.0 - 1e-9 <= t < 20.0 - 1e-9)}
        self.assertEqual(quantum(wants63(at, 33.0)[0]), [])

    def test_R84_c_the_mark_at_most_1_s_before(self):
        """`esp` true, then no snapshot until the jump has begun (`esp` and `g_safe` false, `jump`
        true): 1.5 s later no spell; 0.9 s later a spell."""
        for gap, spell in ((1.5, False), (0.9, True)):
            last = 1.008                                 # the last snapshot with ESP on
            times = [round(k * STEP, 6) for k in range(17)]
            times += [round(last + gap + k * STEP, 6) for k in range(int(10.0 / STEP))]

            def at(t, last=last):
                if t <= last + 1e-9:
                    return {}
                return {"jump": t < last + 9.0, "esp": False, "g_safe": False}
            with self.subTest(gap=gap):
                got = quantum(wants63(at, 0, times=times)[0])
                if spell:
                    self.assertEqual(got[0], (round(last + gap, 6), "quantum spool"))
                    self.assertEqual([w for _t, w in got].count("quantum exit"), 1)
                else:
                    self.assertEqual(got, [])

    def test_R84_d_g_safe_falling_after_esp(self):
        """ESP falls with `jump` true while G-safe is still true; G-safe falls 0.4 s later: no
        spool before that snapshot, the spool from it. 1.2 s and 13 s later (Z4's false one): no
        spell at all."""
        esp_off = 1.008
        for lag, spell in ((0.4, True), (1.2, False), (13.0, False)):
            safe_off = at_or_after(esp_off + lag)

            def at(t, safe_off=safe_off):
                return {"jump": esp_off - 1e-9 <= t < 20.0, "esp": t < esp_off - 1e-9,
                        "g_safe": t < safe_off - 1e-9}
            with self.subTest(lag=lag):
                got = quantum(wants63(at, 22.0)[0])
                if spell:
                    self.assertEqual(got[0], (safe_off, "quantum spool"))
                    self.assertEqual([w for _t, w in got].count("quantum exit"), 1)
                else:
                    self.assertEqual(got, [])

    def test_R84_e_esp_and_g_safe_inside_a_spell_change_nothing(self):
        """Inside a spell G-safe and ESP go true and false again (twice): the spell goes on, no
        second spool, and `jump` false after 6 s still thumps once."""
        fall, end = 1.008, at_or_after(7.008)

        def at(t):
            on = fall - 1e-9 <= t < end - 1e-9
            back = 4.0 <= t < 4.5 or 5.5 <= t < 5.6       # both back on, then off again
            return {"jump": on, "esp": back or not on, "g_safe": back or not on}
        got = quantum(wants63(at, 9.0)[0])
        spool = [t for t, w in got if w == "quantum spool"]
        self.assertEqual(spool[0], fall)
        self.assertLess(spool[-1], fall + effects.QUANTUM_SPOOL_S)
        self.assertEqual([(t, w) for t, w in got if w == "quantum exit"], [(end, "quantum exit")])

    def test_R84_f_the_mark_is_kept_in_the_settle_window_and_with_the_effect_off(self):
        """The mark is a reading, not a play: in the settle window (the first snapshot's) and with
        `quantum` off in settings, `q_esp_t` takes each snapshot whose `esp` is true, and the fall
        that follows starts the spell (`q_start`). Off: nothing is returned. In the settle window:
        the spool is, as any bed is. The last ESP-on snapshot is also one whose gear one-shot
        fires."""
        for cfg, fall in ((None, 0.252), (tl.cfg(quantum=(False, 100)), 1.323)):
            last_on = round(fall - STEP, 6)

            def at(t, fall=fall, last_on=last_on):
                on = t >= fall - 1e-9
                return {"jump": on, "esp": not on, "g_safe": not on,
                        "gear": "RETRACTED" if t >= last_on - 1e-9 else "RETRACTING"}
            with self.subTest(off=cfg is not None):
                out, state, _s = wants63(at, fall + 1.0, cfg=cfg)
                self.assertEqual(state.q_esp_t, last_on)
                self.assertEqual(state.q_start, fall)
                if cfg is None:
                    self.assertLess(fall, state.settle_until)              # in the window
                    self.assertIn((fall, "quantum spool"), quantum(out))
                else:
                    self.assertGreater(fall, state.settle_until)           # past it
                    self.assertEqual(quantum(out), [])
                    self.assertIn(last_on, [t for t, c in out if c.effect == "gear"])


class Engines(unittest.TestCase):
    def test_R57_never_from_or_to_not_known(self):
        for seq in ((None, True), (True, None), (False, None), (None, False)):
            out, _ = wants(lambda t: {"power_engines": seq[0] if t < 2 else seq[1]})
            self.assertEqual(whys(out, "engines on") + whys(out, "engines off"), [], seq)

    def test_R57_on_and_off(self):
        out, _ = wants(lambda t: {"power_engines": not 2.0 <= t < 3.0})
        self.assertEqual(len(whys(out, "engines off")), 1)
        self.assertEqual(len(whys(out, "engines on")), 1)
        self.assertLess(whys(out, "engines off")[0], whys(out, "engines on")[0])


class FireMode(unittest.TestCase):
    """R58: the fire mode (P4) and gunfire and the missile launch."""

    def tick(self, state, knob, held=(), pressed=(), cfg=None, rig=True, **values):
        i = fx.seated(state.seq_n, state.seq_n * 0.05, **values)
        state.seq_n += 1
        r = fx.rig(held, pressed) if rig else None
        return effects.rig_wanted(r, knob, i, state, cfg)

    def fresh(self, knob=1):
        s = effects.State()
        s.seq_n = 20                       # t 1.0: no settle window (wanted is not called)
        self.tick(s, knob)
        return s

    def test_R58_each_condition_false_or_not_known_nothing(self):
        for key, bad in (("master", "NAV"), ("master", None), ("power_weapons", False),
                         ("power_weapons", None), ("weapons_ready", False),
                         ("weapons_ready", None)):
            s = self.fresh()
            self.assertEqual(self.tick(s, 1, held={1}, **{key: bad}), [], (key, bad))
        s = self.fresh()
        self.assertEqual(self.tick(s, 1, held=()), [])
        self.assertEqual(self.tick(s, 1, held={1}, rig=False), [])
        s = self.fresh(knob=2)                                       # missiles
        self.assertEqual(self.tick(s, 2, held={1}), [])
        s = effects.State()
        s.seq_n = 20
        self.assertEqual(self.tick(s, None, held={1}), [])           # knob never seen

    def test_R58_gunfire_and_stage_two(self):
        s = self.fresh()
        got = self.tick(s, 1, held={1})
        self.assertEqual([(c.why, c.period_ms) for c in got], [("gunfire", 100)])
        got = self.tick(s, 1, held={1, 6})
        self.assertEqual([(c.why, c.period_ms) for c in got], [("gunfire 2", 60)])

    def test_R58_button_4_flips_a_knob_turn_and_a_new_seat_set_it_again(self):
        s = self.fresh()
        self.assertEqual(s.fire_mode, "guns")
        self.tick(s, 1, pressed=(4,))
        self.assertEqual(s.fire_mode, "missiles")
        self.tick(s, 1, pressed=(4, 4))
        self.assertEqual(s.fire_mode, "missiles")
        self.tick(s, 2)
        self.assertEqual(s.fire_mode, "missiles")
        self.tick(s, 1)
        self.assertEqual(s.fire_mode, "guns")                       # the knob turned to 1
        self.tick(s, 1, pressed=(4,))
        self.assertEqual(s.fire_mode, "missiles")
        s.settle_count += 1                                          # a new seat (wanted's)
        self.tick(s, 1)
        self.assertEqual(s.fire_mode, "guns")
        for k in (3, 4, 5):
            self.tick(s, k, pressed=(4,))
            self.assertEqual(s.fire_mode, None, k)
            got = self.tick(s, k, held={1}, pressed=(2,))          # (13.10: tractor on 5)
            self.assertEqual([c for c in got if c.effect in ("gunfire", "missile_launch")], [], k)
        self.tick(s, None)
        self.assertEqual(s.fire_mode, None)                         # not seen changes nothing

    def test_T1082_the_ships_word_is_the_fire_mode_whatever_moved_it(self):
        """COMBAT and FLIGHT are guns, MISSILE missiles, every other word but TURRET neither; button 4
        flips nothing by itself then, and the knob's place does not matter."""
        for knob in (1, 2, 3, 4, 5, None):
            for word, want in (("COMBAT", "guns"), ("FLIGHT", "guns"), ("MISSILE", "missiles"),
                               ("SCANNING", None), ("MINING", None), ("SALVAGE", None),
                               ("QUANTUM_NAVIGATION", None), ("REFUEL", None), ("INACTIVE", None)):
                s = self.fresh()
                self.tick(s, knob, pressed=(4,), op_mode=word)
                self.assertEqual(s.fire_mode, want, (knob, word))
                got = [c.effect for c in self.tick(s, knob, held={1}, pressed=(2,), op_mode=word)]
                self.assertEqual("gunfire" in got, want == "guns", (knob, word))
                self.assertEqual("missile_launch" in got, want == "missiles", (knob, word))

    def test_T1082_when_the_word_goes_the_last_mode_stays_until_the_knob_turns(self):
        s = self.fresh()                                            # the knob on 1
        self.tick(s, 1, op_mode="MISSILE")                          # the stick's button did it
        self.tick(s, 1)
        self.assertEqual(s.fire_mode, "missiles")
        self.tick(s, 1, pressed=(4,))
        self.assertEqual(s.fire_mode, "guns")                       # as before T1082
        self.tick(s, 2, op_mode="MINING")                           # turned while the word is there
        self.tick(s, 2)
        self.assertEqual(s.fire_mode, None)
        self.tick(s, 1)
        self.assertEqual(s.fire_mode, "guns")
        self.tick(s, 1, pressed=(4,), op_mode="TURRET")             # no word for a mode: the knob's
        self.assertEqual(s.fire_mode, "missiles")

    def test_R58_the_settle_start_and_a_knob_turn_in_one_tick(self):
        s = self.fresh()
        self.tick(s, 1, pressed=(4,))
        s.settle_count += 1
        self.tick(s, 2, pressed=(4,))                    # set from the knob, then the flip
        self.assertEqual(s.fire_mode, "guns")

    def test_R58_off_in_settings_still_tracks_the_mode(self):
        off = tl.cfg(gunfire=(False, 100), missile_launch=(False, 100))
        s = self.fresh()
        self.assertEqual(self.tick(s, 1, held={1}, cfg=off), [])
        self.tick(s, 1, pressed=(4,), cfg=off)
        self.assertEqual(s.fire_mode, "missiles")
        self.assertEqual(self.tick(s, 1, pressed=(2,), cfg=off), [])
        self.assertEqual([c.why for c in self.tick(s, 1, pressed=(2,))], ["missile launch"])

    def test_F_E_missile_launch_never_in_the_settle_window(self):
        """13.4 #6: a press of button 2 in missiles mode inside the settle window (from the first
        snapshot, and from a change of ship) thumps nothing; the same press after it does."""
        change = fx.DT * math.ceil(3.0 / fx.DT - 1e-9)
        presses = (0.2, 3.2, limits.SETTLE_S + 0.3, change + limits.SETTLE_S + 0.3)
        state, prev, launches = effects.State(), None, []
        for t, i in fx.inputs(5.0, lambda t: {"entity_changed": abs(t - change) < 1e-6}):
            effects.wanted(i, prev, state)
            pressed = (2,) if any(p <= t < p + fx.DT - 1e-9 for p in presses) else ()
            got = effects.rig_wanted(fx.rig(pressed=pressed), 2, i, state, now=t)
            launches += [t for c in got if c.why == "missile launch"]
            prev = i
        self.assertEqual(state.fire_mode, "missiles")
        self.assertEqual(len(launches), 2, launches)
        self.assertTrue(all(t >= limits.SETTLE_S for t in launches))
        self.assertFalse(any(change <= t < change + limits.SETTLE_S for t in launches))

    def test_R58_missile_launch_in_missiles_mode_only(self):
        s = self.fresh(knob=2)
        got = self.tick(s, 2, pressed=(2,))
        self.assertEqual([(c.why, c.slot, c.axis, c.rank) for c in got],
                         [("missile launch", 13, "x", 0)])
        for key, bad in (("master", "NAV"), ("power_weapons", None)):
            self.assertEqual(self.tick(s, 2, pressed=(2,), **{key: bad}), [], key)
        s = self.fresh(knob=1)
        self.assertEqual(self.tick(s, 1, pressed=(2,)), [])


class StandInsThroughTheGovernor(unittest.TestCase):
    def test_13_13_the_ab6_lost_with_the_trigger_held_ends_gunfire(self):
        stream = fx.inputs(3.0, lambda t: {})
        run = fx.drive(stream, rig_at=lambda t: fx.rig(held={1}, ab6=t < 2.0))
        gun = fx.slot_sends(run, 12)
        self.assertTrue(gun)
        self.assertTrue(all(c.t < 2.0 + 1e-9 for c in gun))
        self.assertEqual(run.base.live(2.0 + limits.MAX_LIFE_MS / 1000.0), {})

    def test_13_13_a_press_alone_makes_nothing_outside_the_gate_or_switched_off(self):
        stream = fx.inputs(2.0, lambda t: {})
        for kw in (dict(flags=tl.ON._replace(front=False)), dict(cfg=tl.cfg(enabled=False))):
            run = fx.drive(stream, rig_at=lambda t: fx.rig(held={1}), **kw)
            self.assertEqual(tl.sends(run.base), [], kw)

    def test_R58_gunfire_through_the_governor_at_its_size(self):
        run = fx.drive(fx.inputs(2.0, lambda t: {}), rig_at=lambda t: fx.rig(held={1}))
        gun = fx.slot_sends(run, 12)
        self.assertTrue(gun)
        self.assertEqual({c.args[1:] for c in gun},
                         {("square", "y", SIZE, 100, limits.MAX_LIFE_MS)})


if __name__ == "__main__":
    unittest.main()
