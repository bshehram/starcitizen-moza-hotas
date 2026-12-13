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
                                speed_mps=10.0, weapon_preset="x")
        snap["other"] = fx.density(1.0)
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


if __name__ == "__main__":
    unittest.main()
