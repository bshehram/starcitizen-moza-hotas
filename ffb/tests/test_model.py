"""model.py: a reader snapshot -> Inputs (plan F1, F3, R28's change flag, nothing personal)."""
import math
import unittest

import scffb_testlib as tl
import fixtures as fx
from scffb.model import Inputs, Model


class ModelTest(unittest.TestCase):
    def read(self, snap, t=1.0, m=None):
        return (m or Model()).read(snap, t)

    def test_fields_of_a_full_snapshot(self):
        i = self.read(fx.snapshot(boost_engaged=True, other=fx.density(0.8)), t=2.5)
        self.assertEqual((i.seq, i.t), (1, 2.5))
        self.assertEqual((i.locomotion, i.crew_role, i.in_vehicle, i.vehicle_type),
                         ("SEATED", "PILOT", True, "SPACESHIP"))
        self.assertEqual((i.vehicle_class, i.gear, i.vtol, i.landed, i.boost_engaged),
                         (fx.CLASS_A, "DEPLOYED", "DEPLOYED", False, True))
        self.assertEqual((i.decoys, i.noise, i.g_force, i.atmospheric_density), (24, 12, 1.0, 0.8))
        self.assertFalse(i.entity_changed)

    def test_nothing_personal_is_kept(self):
        i = self.read(fx.snapshot())
        text = repr(i) + repr(tuple(i))
        for value in (fx.BALANCE, fx.SEAT, fx.ENTITY_A, fx.PRESET, "100000001"):
            self.assertNotIn(str(value), text)
        self.assertEqual(set(i._fields), set(tl.model.FIELDS))

    def test_no_vehicle_part_means_every_vehicle_field_none(self):
        snap = fx.snapshot(vehicle=False)
        snap["readings"].update(gear="DEPLOYED", g_force=3.0, boost_engaged=True, decoys=4,
                                speed_mps=10.0, weapon_preset="x", g_limit=9.0,
                                boost_critical=True, warn_hit="MAJOR_ON", warn_misl="MAJOR_ON",
                                power_engines=True, power_weapons=True, warn_qdrv="OFF",
                                speed_limiter=True, esp=False)
        snap["other"] = dict(fx.density(1.0), weapons={"weapons": [{"ready_to_fire": True}]})
        i = self.read(snap)
        self.assertIs(i.in_vehicle, False)
        for name in tl.model.FIELDS:
            if name not in ("seq", "t", "locomotion", "crew_role", "in_vehicle", "ffb_frame"):
                self.assertIsNone(getattr(i, name), name)

    def test_density_absent_inside_a_present_message_is_zero(self):
        self.assertEqual(self.read(fx.snapshot()).atmospheric_density, 0.0)
        self.assertIsNone(self.read(fx.snapshot(speed_mps=fx.ABSENT)).atmospheric_density)
        for bad in (-1.0, float("nan"), 3.4e38, "1.2", True):
            self.assertIsNone(self.read(fx.snapshot(other=fx.density(bad))).atmospheric_density)

    def test_R25_G8_a_count_left_out_is_not_known_with_or_without_weapon_preset(self):
        i = self.read(fx.snapshot(decoys=fx.ABSENT))
        self.assertEqual((i.decoys, i.noise), (None, 12))
        i = self.read(fx.snapshot(decoys=fx.ABSENT, noise=fx.ABSENT))
        self.assertEqual((i.decoys, i.noise), (None, None))
        i = self.read(fx.snapshot(decoys=fx.ABSENT, noise=fx.ABSENT, weapon_preset=fx.ABSENT))
        self.assertEqual((i.decoys, i.noise), (None, None))
        i = self.read(fx.snapshot(decoys=0, noise=0, weapon_preset=fx.ABSENT))
        self.assertEqual((i.decoys, i.noise), (0, 0))              # present as 0 is 0
        for bad in (None, 2.0, "3", [1]):
            self.assertIsNone(self.read(fx.snapshot(decoys=bad)).decoys, bad)
        self.assertIsNone(self.read(fx.snapshot(decoys=-1)).decoys)
        self.assertIsNone(self.read(fx.snapshot(decoys=True)).decoys)

    def test_bad_values_are_none(self):
        i = self.read(fx.snapshot(gear="deployed", landed=1, g_force=float("inf"),
                                  vehicle_class="TEST Skiff", radar_altitude_m="3",
                                  locomotion="X" * 40, vehicle_type=None))
        self.assertEqual((i.gear, i.landed, i.g_force, i.vehicle_class, i.radar_altitude_m,
                          i.locomotion, i.vehicle_type), (None,) * 7)
        self.assertIsNone(self.read(fx.snapshot(vehicle_class="A" * 65)).vehicle_class)
        self.assertEqual(self.read(fx.snapshot(vehicle_class="A" * 64)).vehicle_class, "A" * 64)
        self.assertIsNone(self.read({"readings": "junk"}).in_vehicle)
        self.assertIsNone(Model().read(None, 1.0))

    def test_R28_entity_change_is_a_flag(self):
        m = Model()
        self.assertFalse(m.read(fx.snapshot(), 0.0).entity_changed)
        self.assertFalse(m.read(fx.snapshot(), 0.1).entity_changed)
        self.assertTrue(m.read(fx.snapshot(vehicle_entity=fx.ENTITY_B), 0.2).entity_changed)
        self.assertFalse(m.read(fx.snapshot(vehicle_entity=fx.ENTITY_B), 0.3).entity_changed)
        self.assertFalse(m.read(fx.snapshot(vehicle_entity=fx.ABSENT), 0.4).entity_changed)
        self.assertTrue(m.read(fx.snapshot(), 0.5).entity_changed)

    def test_same_snapshot_same_inputs(self):
        m, snap = Model(), fx.snapshot()
        a, b = m.read(snap, 1.0), m.read(snap, 1.05)
        self.assertIs(a, b)
        self.assertEqual(m.read(fx.snapshot(), 1.1).seq, 2)

    def test_force_feedback_frames_are_counted_once_each(self):
        m = Model()
        snap = fx.snapshot(other={"force_feedback": {"x": 1}})
        self.assertTrue(m.read(snap, 0.0).ffb_frame)
        m.read(snap, 0.05)
        m.read(fx.snapshot(), 0.1)
        self.assertEqual(m.ffb_frames, 1)

    def test_time_must_be_a_number(self):
        with self.assertRaises(TypeError):
            Model().read(fx.snapshot(), float("nan"))
        self.assertTrue(math.isfinite(Model().read(fx.snapshot(), 3).t))

    def test_inputs_is_immutable(self):
        with self.assertRaises(AttributeError):
            Inputs().gear = "X"


# --- plan section 13.6: the nine new fields (R55) ------------------------------------------------

NEW = ("g_limit", "boost_critical", "warn_hit", "warn_misl", "power_engines", "power_weapons",
       "weapons_ready", "master", "jump")
SCM = dict(warn_qdrv="OFF", power_engines=True, power_shield_generators=True,
           power_shield_emitters=True, speed_limiter=False, esp=True)
JUMP = dict(warn_qdrv="NOMINAL", power_engines=True, power_shield_generators=False,
            power_shield_emitters=False, speed_limiter=True, esp=True)


def _ready(*flags):
    return {"weapons": {"weapons": [{"ready_to_fire": f} for f in flags]}}


class NewFields(unittest.TestCase):
    def read(self, **values):
        return Model().read(fx.snapshot(**values), 1.0)

    def test_R55_the_nine_fields_are_inputs_fields(self):
        at = tl.model.FIELDS.index(NEW[0])
        self.assertEqual(tl.model.FIELDS[at:at + len(NEW)], NEW)      # 13.16's eleven follow them
        self.assertEqual(len(set(tl.model.FIELDS)), len(tl.model.FIELDS))
        self.assertEqual(tuple(getattr(Inputs(seq=1, t=0.0), n) for n in NEW), (None,) * len(NEW))

    def test_R55_each_field_present(self):
        i = Model().read(fx.snapshot(other=_ready(False, True), g_limit=13.6, boost_critical=True,
                                     warn_hit="MAJOR_FLASHING", warn_misl="NOMINAL",
                                     power_weapons=True, **SCM), 1.0)
        self.assertEqual((i.g_limit, i.boost_critical, i.warn_hit, i.warn_misl, i.power_engines,
                          i.power_weapons, i.weapons_ready, i.master, i.jump),
                         (13.6, True, "MAJOR_FLASHING", "NOMINAL", True, True, True, "SCM", False))
        self.assertEqual(self.read(g_limit=0).g_limit, 0.0)               # it does read 0 (H4)
        self.assertIs(self.read(boost_critical=False, power_engines=False).power_engines, False)

    def test_R55_each_field_absent_is_none(self):
        i = self.read(g_limit=fx.ABSENT)
        for name in NEW:
            if name == "jump":
                continue          # the rule's pair missing reads False, as the dashboard's (H9)
            self.assertIsNone(getattr(i, name), name)
        self.assertIs(i.jump, False)

    def test_R55_each_field_of_a_wrong_type_is_none(self):
        bad = {"g_limit": ("9", True, -1.0, float("nan"), float("inf"), 3.4e38, None),
               "boost_critical": (1, "true", None, 0),
               "warn_hit": ("major_on", 3, None, "X" * 40, ""),
               "warn_misl": ("Lit", 1.0, None),
               "power_engines": (1, "on", None),
               "power_weapons": (0, "off", None)}
        for name, values in bad.items():
            for value in values:
                self.assertIsNone(getattr(self.read(**{name: value}), name), (name, value))

    def test_R55_weapons_ready(self):
        cases = ((_ready(True), True), (_ready(False, True), True), (_ready(False, False), False),
                 (_ready(), False), (_ready(1, "true", None), False),
                 ({"weapons": {"weapons": ["x", 3, [True]]}}, False),
                 ({"weapons": {"weapons": {"ready_to_fire": True}}}, None),
                 ({"weapons": {"other": []}}, None), ({"weapons": []}, None), ({}, None))
        for other, want in cases:
            self.assertIs(Model().read(fx.snapshot(other=other), 1.0).weapons_ready, want, other)

    def test_R55_master_and_jump_through_the_model(self):
        self.assertEqual((self.read(**SCM).master, self.read(**SCM).jump), ("SCM", False))
        i = self.read(**JUMP)
        self.assertEqual((i.master, i.jump), ("NAV", False))               # esp on: no jump
        i = self.read(**dict(JUMP, esp=False))
        self.assertEqual((i.master, i.jump), ("NAV", True))
        self.assertIsNone(self.read(**dict(JUMP, esp=False, warn_qdrv=fx.ABSENT)).jump)
        self.assertEqual(self.read(**dict(JUMP, master_mode="SCM")).master, "SCM")
        # plan T1009 stage B2 (T1029; None until then): STEALTH is 5.0's own word
        self.assertEqual(self.read(**dict(JUMP, master_mode="STEALTH")).master, "STEALTH")


# --- plan section 13.16.6: the eleven fields of the wider set (RW1) --------------------------------

WIDER = ("esp", "g_safe", "warn_prox", "warn_shld", "power_powerplants", "power_shields",
         "power_sensors", "lights_on", "lamp", "boost_reserves", "fuel_hydrogen")
# Each field and the dashboard reader's name it is read from (13.16.6's table).
SOURCE = {"esp": "esp", "g_safe": "g_safe", "warn_prox": "warn_prox", "warn_shld": "warn_shld",
          "power_powerplants": "power_powerplants", "power_shields": "power_shield_generators",
          "power_sensors": "power_sensors", "lights_on": "lights_on",
          "lamp": "light_amplification", "boost_reserves": "boost_reserves_frac",
          "fuel_hydrogen": "fuel_hydrogen_frac"}
# 13.16.6's invented example, as the reader's readings.
PRESENT = {"esp": True, "g_safe": True, "warn_prox": "MINOR_ON", "warn_shld": "NOMINAL",
           "power_powerplants": True, "power_shield_generators": True, "power_sensors": True,
           "lights_on": False, "light_amplification": False, "boost_reserves_frac": 0.62,
           "fuel_hydrogen_frac": 0.91}
BOOLS = ("esp", "g_safe", "power_powerplants", "power_shields", "power_sensors", "lights_on",
         "lamp")
WORDS = ("warn_prox", "warn_shld")
FRACS = ("boost_reserves", "fuel_hydrogen")


class OperatorMode(unittest.TestCase):
    """T1082: `op_mode`, the seat's operator mode in the ship's own word."""

    def test_T1082_the_ten_words_and_none_for_anything_else(self):
        self.assertEqual(len(set(tl.model.OPERATOR_MODES)), 10)
        for word in tl.model.OPERATOR_MODES:
            self.assertEqual(Model().read(fx.snapshot(operator_mode=word), 1.0).op_mode, word)
        for bad in (fx.ABSENT, None, "UNSPECIFIED", "OPERATOR_MODE_UNSPECIFIED", "mining", "FARMING", "",
                    4, True, ["MINING"]):
            self.assertIsNone(Model().read(fx.snapshot(operator_mode=bad), 1.0).op_mode, bad)

    def test_T1082_none_on_foot_whatever_came(self):
        self.assertIsNone(Model().read(fx.snapshot(vehicle=False, operator_mode="MINING"), 1.0).op_mode)

    def test_T1082_the_words_are_the_dashboards_and_every_one_has_a_mode_but_turret(self):
        from scdash import operatormode
        from scffb import effects, flight
        self.assertEqual(set(operatormode.STREAM_WORDS), set(tl.model.OPERATOR_MODES))
        self.assertEqual(set(tl.model.OPERATOR_MODES) - set(effects.SHIP_MODE), {"TURRET"})
        self.assertEqual(flight.SHIP_MODE, effects.SHIP_MODE)


class ShieldLevel(unittest.TestCase):
    """Dec 22, 2026: `shield_level`, which the mining laser's belief reads (effects.py, rule 8)."""

    def test_a_fraction_or_none(self):
        for value, want in ((1.0, 1.0), (0.969, 0.969), (0, 0.0), (1.001, 1.0), (1.2, None), (-0.1, None),
                            (True, None), ("1", None), (None, None), (float("nan"), None),
                            (fx.ABSENT, None)):
            self.assertEqual(Model().read(fx.snapshot(shield_level=value), 1.0).shield_level, want, value)
        self.assertIsNone(Model().read(fx.snapshot(vehicle=False, shield_level=1.0), 1.0).shield_level)


class WiderFields(unittest.TestCase):
    def read(self, **values):
        return Model().read(fx.snapshot(**values), 1.0)

    def test_RW1_the_eleven_are_the_last_inputs_fields_in_order(self):
        self.assertEqual(tl.model.FIELDS[-len(WIDER):], WIDER)
        self.assertEqual(tl.model.FIELDS[-len(WIDER) - len(NEW):-len(WIDER)], NEW)
        self.assertEqual(set(SOURCE), set(WIDER))
        self.assertEqual(set(BOOLS + WORDS + FRACS), set(WIDER))
        self.assertEqual(tuple(getattr(Inputs(seq=1, t=0.0), n) for n in WIDER),
                         (None,) * len(WIDER))

    def test_RW1_each_field_present(self):
        i = self.read(**PRESENT)
        self.assertEqual(tuple(getattr(i, n) for n in WIDER),
                         (True, True, "MINOR_ON", "NOMINAL", True, True, True, False, False,
                          0.62, 0.91))
        for name in BOOLS:                                   # each from its own reading, both ways
            for value in (True, False):
                got = getattr(self.read(**{SOURCE[name]: value}), name)
                self.assertIs(got, value, (name, value))
        for name in WORDS:
            for word in ("OFF", "NOMINAL", "MINOR_FLASHING", "MINOR_ON", "MAJOR_FLASHING",
                         "MAJOR_ON"):
                self.assertEqual(getattr(self.read(**{SOURCE[name]: word}), name), word)
        for name in FRACS:
            for value, want in ((0, 0.0), (1, 1.0), (0.0, 0.0), (1.0, 1.0), (0.5, 0.5),
                                (0.995, 0.995)):
                got = getattr(self.read(**{SOURCE[name]: value}), name)
                self.assertEqual(got, want, (name, value))
                self.assertIs(type(got), float, (name, value))

    def test_RW1_each_field_read_from_its_own_reading_only(self):
        # A reading under the field's own name (where it differs from the source's) is not read,
        # and each source moves only its own field.
        for name in WIDER:
            if SOURCE[name] != name:
                value = 0.5 if name in FRACS else ("MAJOR_ON" if name in WORDS else True)
                self.assertIsNone(getattr(self.read(**{name: value}), name), name)
        base = self.read(**PRESENT)
        for name in WIDER:
            flip = dict(PRESENT)
            flip[SOURCE[name]] = fx.ABSENT
            got = self.read(**flip)
            for other in WIDER:
                want = None if other == name else getattr(base, other)
                self.assertEqual(getattr(got, other), want, (name, other))

    def test_RW1_each_field_absent_is_none(self):
        i = self.read(**{SOURCE[n]: fx.ABSENT for n in WIDER})
        for name in WIDER:
            self.assertIsNone(getattr(i, name), name)
        i = self.read()                                       # the plain fixture holds none of them
        for name in WIDER:
            self.assertIsNone(getattr(i, name), name)

    def test_RW1_each_field_of_a_wrong_type_is_none(self):
        bad_bool = (1, 0, "true", "on", None, 1.0, [True], {"active": True})
        bad_word = ("minor_on", "Lit", 3, 1.0, None, True, "X" * 40, "", "MINOR ON")
        bad_frac = ("0.5", True, False, None, float("nan"), float("inf"), -float("inf"), 3.4e38,
                    -0.0011, -0.01, 1.0011, 1.01, 1.4, 7, -1, [0.5])   # past FRAC_SLACK (EdgeNumbers)
        for name, values in ([(n, bad_bool) for n in BOOLS] + [(n, bad_word) for n in WORDS] +
                             [(n, bad_frac) for n in FRACS]):
            for value in values:
                self.assertIsNone(getattr(self.read(**{SOURCE[name]: value}), name),
                                  (name, value))

    def test_RW1_no_vehicle_part_means_the_eleven_none(self):
        snap = fx.snapshot(vehicle=False)
        snap["readings"].update(PRESENT)
        i = Model().read(snap, 1.0)
        for name in WIDER:
            self.assertIsNone(getattr(i, name), name)
        snap["readings"]["in_vehicle"] = 1                   # not a bool: no vehicle part either
        i = Model().read(snap, 1.0)
        for name in WIDER:
            self.assertIsNone(getattr(i, name), name)

    def test_RW1_esp_and_the_power_plant_agree_with_the_rules(self):
        # The rules read the same readings (one read): ESP off in a jump, the plant on for NAV.
        i = self.read(**dict(JUMP, esp=False, power_engines=False, power_powerplants=True))
        self.assertEqual((i.esp, i.power_powerplants, i.master), (False, True, "NAV"))
        i = self.read(**dict(JUMP, esp=False))
        self.assertEqual((i.esp, i.jump), (False, True))
        i = self.read(**dict(JUMP, esp=True))
        self.assertEqual((i.esp, i.jump), (True, False))
        i = self.read(**dict(JUMP, esp="off"))               # not a bool: the field None, no jump
        self.assertEqual((i.esp, i.jump), (None, False))

    def test_RW1_nothing_but_the_fields_is_kept(self):
        i = self.read(**PRESENT)
        self.assertEqual(set(i._fields), set(tl.model.FIELDS))
        text = repr(i)
        for value in (fx.BALANCE, fx.SEAT, fx.ENTITY_A, fx.PRESET):
            self.assertNotIn(str(value), text)


class DashboardRules(unittest.TestCase):
    """master_of and jump_of equal the dashboard's `_master` and `_jump` on every combination of
    their inputs (R55): each reading absent, of its own type, None, and of another type."""

    @classmethod
    def setUpClass(cls):
        import sys
        dash = str(tl.FFB.parent / "dashboard")
        if dash not in sys.path:
            sys.path.append(dash)
        from scdash import readouts
        cls.readouts = readouts

    def test_R55_the_dashboards_words_are_the_models(self):
        self.assertEqual(tuple(self.readouts.QDRV_LIT), tl.model.QDRV_LIT)
        self.assertEqual(dict(self.readouts.MASTER_MODES), tl.model.MASTER_MODES)

    def test_R55_master_and_jump_on_the_whole_grid(self):
        import itertools
        absent = object()
        flags = ("power_shield_generators", "power_shield_emitters", "power_engines",
                 "power_powerplants", "speed_limiter", "esp")
        domains = [("master_mode", (absent, "NAVIGATION", "SCM", "STEALTH", None)),
                   ("warn_qdrv", (absent, "OFF", "NOMINAL", "MINOR_FLASHING", "MINOR_ON",
                                  "MAJOR_FLASHING", "MAJOR_ON", "UNSPECIFIED", None, 3))]
        domains += [(f, (absent, True, False, None, 1)) for f in flags]
        names = [d[0] for d in domains]
        n = differ = 0
        seen = {"master": set(), "jump": set()}
        for combo in itertools.product(*(d[1] for d in domains)):
            r = {k: v for k, v in zip(names, combo) if v is not absent}
            m, j = tl.model.master_of(r), tl.model.jump_of(r)
            if m != self.readouts._master(r) or j is not self.readouts._jump(r):
                differ += 1
                if differ < 4:
                    print("differs:", r, m, j)
            seen["master"].add(m)
            seen["jump"].add(j)
            n += 1
        self.assertEqual(n, 5 * 10 * 5 ** 6)
        self.assertEqual(differ, 0)
        # "STEALTH" since plan T1009 stage B2 (T1029): 5.0's own word, which the grid's master_mode sends
        self.assertEqual(seen, {"master": {"SCM", "NAV", "STEALTH", None}, "jump": {True, False, None}})


class EdgeNumbers(unittest.TestCase):
    """The lead, Dec 13 ~7:31 PM (T733's and T725's notes): a fraction within FRAC_SLACK outside
    0..1 is clamped (the dashboard passes -0.001..1.001, so a boost reserve of 1.0005 still reads
    full); an int too large for a float reads None instead of raising."""

    def test_a_fraction_just_outside_is_clamped_and_one_further_is_none(self):
        from scffb import model
        self.assertEqual(model._frac(1.0005), 1.0)
        self.assertEqual(model._frac(-0.0005), 0.0)
        self.assertEqual(model._frac(0.5), 0.5)
        self.assertIsNone(model._frac(1.002))
        self.assertIsNone(model._frac(-0.002))

    def test_a_huge_int_reads_none(self):
        from scffb import model
        self.assertIsNone(model._num(10 ** 400))
        self.assertIsNone(model._frac(10 ** 400))

if __name__ == "__main__":
    unittest.main()
