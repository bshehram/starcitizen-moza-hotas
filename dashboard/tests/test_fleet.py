"""The fleet the tests read, and the one name rule for ships (plan T442; dashboard/DECISIONS.md).

- SeamTest (T6): the test fleet, tests/fleet_fixture.json, reaches every RefData a test builds through
  SCDASH_TEST_FLEET, which scdash_testlib sets; a fleet file that cannot be read gives an empty fleet,
  never the real one; RefData(fleet=refdata.OWN_FLEET) reads the real one.
- RealFleetTest (T7): every ship of the user's real fleet (dashboard/reference/ships.json `fleet`,
  whatever it holds) is known by its own name: tied to its vehicle lines, given its job, its channel
  notices matched. It names no ship, so it follows the fleet: a fleet ship whose name the dashboard
  would not tie fails here before the user meets it.
- VariantTest (cases C1 to C12, C14, C15 of plan section 3.4): a fleet of two ships written by the test
  itself, the Drake Golem Teach's Special (the mining ship) and the Anvil Liberator, so the cases depend
  on neither fleet.
- ShipFitTest (C13): RefData.ship_fit on the real ships table and on none.

Invented data only: the handle is Pilot_Example.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib  # first: it sets SCDASH_TEST_FLEET before anything of scdash is imported
from scdash import config, refdata, rules, words
from scdash import events as E
from scdash.refdata import RefData
from scdash.state import State

S = "s"
HANDLE = "Pilot_Example"
N = "Drake Golem Teach's Special"            # the game's name of DRAK_Golem_Teach [game: ships.json]
C = "DRAK_Golem_Teach"
LOC_A = "LOC_A"
REAL_SHIPS = config.REFERENCE_DIR / "ships.json"


def at(cls, offset, t, *args):
    return cls(S, offset, float(t), *args)


def run(ref, *evs):
    """The state over `ref` after the session start, the login and these events, in order."""
    head = [E.SessionStart(S, 0, 0.0, S, None, None), E.Login(S, 1, 1.0, HANDLE),
            E.JoinServer(S, 2, 2.0, "x"), E.Spawned(S, 3, 3.0)]
    st = State(ref=ref)
    for ev in head + list(evs):
        st.apply(ev)
    return st


def view(st, readouts=None):
    """The view the rules choose, its rule, and the rules' facts."""
    out, facts = rules.choose(st, None, None, True, readouts)
    return out["name"], out["rule"], facts


def fleet_of(ref):
    """The fleet a RefData holds: {class: (name, job)}."""
    ref._ship_table()
    return {k: (f[1], f[2]) for k, f in ref._fleet.items()}


def real_doc():
    with open(REAL_SHIPS, encoding="utf-8") as f:
        return json.load(f)


def write_json(folder, name, data):
    p = Path(folder) / name
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return p


# ------------------------------------------------------------------------------------- the seam (T6)

class SeamTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory(prefix="scdash-test-fleet-")
        cls.dir = Path(cls._td.name)
        cls.fixture = json.loads(lib.TEST_FLEET.read_text(encoding="utf-8"))["fleet"]
        cls.real = real_doc()

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def test_the_library_names_the_fixture(self):
        self.assertEqual(lib.FLEET_ENV, refdata.FLEET_ENV)
        self.assertEqual(lib.FLEET_ENV, "SCDASH_TEST_FLEET")
        self.assertEqual(lib.TEST_FLEET, lib.TESTS / "fleet_fixture.json")
        self.assertEqual(os.environ[refdata.FLEET_ENV], str(lib.TEST_FLEET))
        self.assertTrue(lib.TEST_FLEET.is_file())

    def test_a_refdata_reads_the_test_fleet(self):
        ref = RefData()
        self.assertEqual(ref.fleet_file, lib.TEST_FLEET)
        golem = ref.ship("DRAK_Golem")
        self.assertEqual((golem["job"], golem["fleet"], golem["name"]), ("mining", True, "Drake Golem"))
        self.assertEqual(set(fleet_of(ref)), set(self.fixture))
        self.assertEqual(ref.loaded, ["ships", "fleet"])          # "fleet" noted right after "ships"
        self.assertEqual(refdata.shared().fleet_file, lib.TEST_FLEET)

    def test_own_fleet_reads_the_table_s_block_whatever_the_environment(self):
        ref = RefData(fleet=refdata.OWN_FLEET)
        self.assertIsNone(ref.fleet_file)
        self.assertEqual(set(fleet_of(ref)), set(self.real["fleet"]))
        self.assertEqual(ref.loaded, ["ships"])

    def test_a_path_given_wins_over_the_environment(self):
        p = write_json(self.dir, "one.json", {"fleet": {"ANVL_Liberator": {"name": "Anvil Liberator",
                                                                           "job": "cargo"}}})
        for given in (p, str(p)):
            ref = RefData(fleet=given)
            self.assertEqual(ref.fleet_file, p)
            self.assertEqual(fleet_of(ref), {"ANVL_Liberator": ("Anvil Liberator", "cargo")})
            self.assertEqual(ref.ship("ANVL_Liberator")["job"], "cargo")
            self.assertIsNone(ref.ship("DRAK_Golem")["job"])           # not in this fleet
            self.assertFalse(ref.ship("DRAK_Golem")["fleet"])

    def test_the_environment_is_read_when_the_refdata_is_made(self):
        a = write_json(self.dir, "a.json", {"fleet": {"RSI_Salvation": {"name": "RSI Salvation", "job": "salvage"}}})
        b = write_json(self.dir, "b.json", {"fleet": {"RSI_Perseus": {"name": "RSI Perseus", "job": "combat"}}})
        with mock.patch.dict(os.environ, {refdata.FLEET_ENV: str(a)}):
            ref = RefData()
            os.environ[refdata.FLEET_ENV] = str(b)
            self.assertEqual(set(fleet_of(ref)), {"RSI_Salvation"})     # read after the change: still a
            self.assertEqual(set(fleet_of(RefData())), {"RSI_Perseus"})
        with mock.patch.dict(os.environ, {refdata.FLEET_ENV: ""}):     # set but empty: the table's own
            ref = RefData()
            self.assertIsNone(ref.fleet_file)
            self.assertEqual(set(fleet_of(ref)), set(self.real["fleet"]))

    def test_a_fleet_file_that_cannot_be_read_gives_an_empty_fleet(self):
        cases = {"missing": self.dir / "no-such-file.json",
                 "not json": write_json(self.dir, "bad.json", "{not json"),
                 "a list": write_json(self.dir, "list.json", []),
                 "fleet a list": write_json(self.dir, "fleetlist.json", {"fleet": []}),
                 "no fleet": write_json(self.dir, "nofleet.json", {"_doc": "x"}),
                 "a folder": self.dir}
        for what, path in cases.items():
            with self.subTest(what):
                ref = RefData(fleet=path)
                self.assertEqual(fleet_of(ref), {})                    # never the table's own block
                self.assertEqual(ref.loaded, ["ships", "fleet (missing)"])
                golem = ref.ship("DRAK_Golem")                         # the ships rows still found by class
                self.assertEqual((golem["class"], golem["name"], golem["job"], golem["fleet"]),
                                 ("DRAK_Golem", "Drake Golem", None, False))
                self.assertIsNone(ref.ship(None, "Drake Golem"))       # by name: fleet ships only
                self.assertEqual(ref.ship_fit("Drake Golem", "DRAK_Golem"), 2)

    def test_every_fixture_ship_is_in_the_game_s_table_by_its_name(self):
        # A patch that renames or drops one of the test fleet's classes says which.
        ships = self.real["ships"]
        for cls, entry in self.fixture.items():
            with self.subTest(cls):
                self.assertIn(cls, ships, "%s is no longer a class of the game's ships table" % cls)
                self.assertEqual(entry["name"], ships[cls]["name"],
                                 "%s: the game's table now names it %r" % (cls, ships[cls]["name"]))

    def _child_fleet(self, env):
        code = ("import json, sys; sys.path.insert(0, sys.argv[1]); from scdash import refdata; "
                "r = refdata.RefData(); r._ship_table(); print(json.dumps(sorted(r._fleet)))")
        out = subprocess.run([sys.executable, "-c", code, str(lib.DASHBOARD)], env=env,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_a_process_a_test_starts_reads_the_test_fleet(self):
        self.assertEqual(self._child_fleet(dict(os.environ)), sorted(self.fixture))

    def test_a_process_without_the_variable_reads_the_real_fleet(self):
        env = {k: v for k, v in os.environ.items() if k != refdata.FLEET_ENV}
        self.assertEqual(self._child_fleet(env), sorted(self.real["fleet"]))


# ---------------------------------------------------------------------------- the real fleet (T7)

class RealFleetTest(unittest.TestCase):
    """Generic over whatever the user's fleet is: no ship is named here."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData(fleet=refdata.OWN_FLEET)
        cls.fleet = fleet_of(cls.ref)

    def test_the_fleet_is_not_empty(self):
        self.assertTrue(self.fleet, "the real ships.json has no fleet")

    def test_every_fleet_ship_is_known_by_its_own_name(self):
        names = [name for name, _ in self.fleet.values()]
        for k, (_, job) in sorted(self.fleet.items()):
            with self.subTest(k):
                info = self.ref.ship(k)
                self.assertIsNotNone(info, "%s is not a class of the ships table" % k)
                m = info["name"]
                self.assertEqual(names.count(m), 1, "two fleet ships are named %r" % m)
                by_name = self.ref.ship(None, m)
                self.assertEqual((by_name["class"], by_name["job"]), (k, job))
                self.assertEqual(self.ref.ship_fit(m, k), 2)

    def test_every_fleet_ship_is_tied_to_its_lines(self):
        for k, (_, job) in sorted(self.fleet.items()):
            m = self.ref.ship(k)["name"]
            with self.subTest(k):
                joined = at(E.ChannelJoined, 10, 10, m, HANDLE)
                st = run(self.ref, joined)
                self.assertEqual((st.ship_info()["class"], st.ship_info()["job"]), (k, job))
                if job in ("mining", "salvage", "cargo", "combat"):
                    name, rule, _ = view(st)
                    self.assertEqual((name, rule), (job, "ship"))
                if job == "mining":
                    self.assertEqual(st.mined_t, 10.0)
                target = at(E.QuantumTarget, 11, 20, k, "5", LOC_A)
                st = run(self.ref, joined, target)
                self.assertEqual((st.ship["name"], st.ship["class"], st.ship["vehicle_id"]), (m, k, "5"))
                left = at(E.SeatLeft, 12, 30, k, "5")
                st = run(self.ref, joined, target, left)
                self.assertEqual((st.ship["name"], st.ship["class"], st.ship["vehicle_id"], st.ship["seated"]),
                                 (m, k, "5", False))
                self.assertEqual(st.ship_left["name"], m)
                st = run(self.ref, joined, target, left, at(E.ChannelLeft, 13, 40, m, HANDLE))
                self.assertFalse(st.ship["aboard"])

    def test_every_fleet_ship_read_from_its_lines_alone_takes_its_name(self):
        for k, (_, job) in sorted(self.fleet.items()):
            m = self.ref.ship(k)["name"]
            with self.subTest(k):
                st = run(self.ref, at(E.SeatLeft, 10, 30, k, "7"))
                self.assertEqual((st.ship["name"], st.ship["class"], st.ship["vehicle_id"]), (m, k, "7"))
                self.assertEqual(st.ship_info()["job"], job)
                self.assertIsNone(st.vehicles["7"]["name"])        # a class-made name is no vehicle's


# --------------------------------------------------------------- a variant ship (C1 to C12, C14, C15)

class VariantTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._td = tempfile.TemporaryDirectory(prefix="scdash-test-fleet-")
        path = write_json(cls._td.name, "fleet.json", {"fleet": {
            C: {"name": N, "job": "mining"},
            "ANVL_Liberator": {"name": "Anvil Liberator", "job": None}}})
        cls.ref = RefData(fleet=path)

    @classmethod
    def tearDownClass(cls):
        cls._td.cleanup()

    def run_(self, *evs):
        return run(self.ref, *evs)

    J = at(E.ChannelJoined, 10, 10, N, HANDLE)
    QT = at(E.QuantumTarget, 11, 20, C, "5", LOC_A)
    SL = at(E.SeatLeft, 12, 30, C, "5")
    CL = at(E.ChannelLeft, 13, 40, N, HANDLE)

    def record(self, st):
        sh = st.ship
        return sh["name"], sh["class"], sh["vehicle_id"]

    def test_c1_the_join_gives_the_job(self):
        st = self.run_(self.J)
        self.assertEqual(self.record(st), (N, None, None))
        self.assertTrue(st.ship["aboard"])
        self.assertEqual(st.ship_info()["job"], "mining")
        self.assertEqual(view(st)[:2], ("mining", "ship"))
        self.assertEqual(st.mined_t, 10.0)

    def test_c2_a_quantum_target_ties_the_record(self):
        st = self.run_(self.J, self.QT)
        self.assertEqual(self.record(st), (N, C, "5"))
        self.assertEqual(st.vehicles["5"]["name"], N)
        self.assertEqual(view(st)[0], "travel")

    def test_c3_a_seat_left_keeps_the_record(self):
        st = self.run_(self.J, self.QT, self.SL)
        self.assertEqual(self.record(st), (N, C, "5"))
        self.assertEqual(st.ship["t"], 10.0)                       # the join's record, not a new one
        self.assertEqual((st.ship["seated"], st.ship["aboard"]), (False, True))
        self.assertIn("Left the pilot seat of the %s" % N, [x["text"] for x in st.feed])
        self.assertEqual(st.ship_left["name"], N)
        self.assertEqual(view(st)[0], "now")

    def test_c4_the_channel_left_notice_matches(self):
        st = self.run_(self.J, self.QT, self.SL, self.CL)
        self.assertFalse(st.ship["aboard"])
        self.assertEqual((st.ship["t"], st.ship["vehicle_id"]), (10.0, "5"))  # of the join's record

    def test_c5_boarding_again(self):
        st = self.run_(self.J, self.QT, self.SL, self.CL, at(E.ChannelJoined, 14, 50, N, HANDLE))
        self.assertEqual(self.record(st), (N, C, "5"))
        self.assertEqual((st.ship["aboard"], st.ship["seated"]), (True, None))
        self.assertEqual(view(st)[0], "mining")

    def test_c6_a_retrieved_ship(self):
        st = self.run_(at(E.ShipRetrieved, 9, 5, "5", "XL Hangar"), self.J, self.QT)
        self.assertEqual(self.record(st), (N, C, "5"))

    def test_a_retrieved_ship_whose_class_is_known_is_tied_at_the_join(self):
        # The retrieval rule of `_on_channel_joined` asks whether the channel's name can be the
        # retrieved vehicle's class through the table (R2): with the words alone, "Teach's Special"
        # does not fit DRAK_Golem_Teach and the join stays tied to nothing (review T445, F1).
        st = self.run_(at(E.ShipRetrieved, 9, 5, "5", "XL Hangar"),
                       at(E.QuantumTarget, 10, 6, C, "5", LOC_A), self.J)
        self.assertEqual(self.record(st), (N, C, "5"))
        self.assertEqual(st.vehicles["5"]["name"], N)

    def test_c7_the_stream_puts_the_user_back_by_the_table_s_name(self):
        st = self.run_(self.J)
        st.ship["seated"] = False
        name, _, facts = view(st, {"seat": "pilot", "ship": {"class": C}})
        self.assertTrue(facts.seated)
        self.assertEqual(name, "mining")

    def test_c8_a_carrier_s_line_at_the_same_moment(self):
        lib_ = at(E.QuantumTarget, 11, 20, "ANVL_Liberator", "2", LOC_A)
        own = at(E.QuantumTarget, 12, 20, C, "5", LOC_A)
        own_first = at(E.QuantumTarget, 11, 20, C, "5", LOC_A)
        lib_after = at(E.QuantumTarget, 12, 20, "ANVL_Liberator", "2", LOC_A)
        for order in ((lib_, own), (own_first, lib_after)):
            with self.subTest(order[0].vehicle_class):
                st = self.run_(self.J, *order)
                self.assertEqual(len(st.jumps), 1)
                self.assertEqual(st.quantum["vehicle_class"], C)
                self.assertEqual((st.ship["class"], st.ship["vehicle_id"]), (C, "5"))

    def test_c9_a_ship_read_from_its_seat_line_alone(self):
        st = self.run_(self.SL)
        self.assertEqual((st.ship["name"], st.ship["class"]), (N, C))
        self.assertEqual(st.ship_info()["job"], "mining")
        self.assertEqual(st.mined_t, 30.0)
        st = self.run_(self.SL, self.CL)
        self.assertFalse(st.ship["aboard"])

    def test_c10_a_channel_named_for_the_base_hull(self):
        g = at(E.ChannelJoined, 10, 10, "Drake Golem", HANDLE)
        st = self.run_(g)
        self.assertIsNone(st.ship_info())                          # "Drake Golem" is no ship of this fleet
        self.assertEqual(view(st)[0], "now")
        st = self.run_(g, self.QT)
        self.assertEqual(self.record(st), ("Drake Golem", None, None))
        self.assertEqual(len(st.jumps), 1)
        st = self.run_(g, self.QT, self.SL)
        self.assertEqual(self.record(st), (N, C, "5"))
        self.assertEqual(st.ship_info()["job"], "mining")
        self.assertEqual(st.mined_t, 30.0)

    def test_c11_another_edition_has_no_job(self):
        st = self.run_(at(E.ChannelJoined, 10, 10, "Drake Golem Alliance", HANDLE),
                       at(E.QuantumTarget, 11, 20, "DRAK_Golem_BTALA", "6", LOC_A))
        self.assertEqual(self.record(st), ("Drake Golem Alliance", "DRAK_Golem_BTALA", "6"))
        self.assertEqual((st.ship_info()["job"], st.ship_info()["fleet"]), (None, False))

    def test_c12_the_base_hull_has_no_job_here(self):
        st = self.run_(at(E.ChannelJoined, 10, 10, "Drake Golem", HANDLE),
                       at(E.QuantumTarget, 11, 20, "DRAK_Golem", "4", LOC_A))
        self.assertEqual((st.ship["class"], st.ship["vehicle_id"]), ("DRAK_Golem", "4"))
        self.assertIsNone(st.ship_info()["job"])

    def test_c14_the_notice_with_a_typographic_apostrophe(self):
        st = self.run_(self.SL, at(E.ChannelLeft, 13, 40, N.replace("'", "’"), HANDLE))
        self.assertFalse(st.ship["aboard"])

    def test_c15_the_notice_by_names_norm_and_only_the_ship_s_own(self):
        aurora = "RSI Aurora Mk I  LX"                              # two spaces [game: ships.json]
        self.assertEqual(self.ref.ship("RSI_Aurora_GS_LX")["name"], aurora)
        st = self.run_(at(E.SeatLeft, 12, 30, "RSI_Aurora_GS_LX", "8"))
        self.assertEqual(st.ship["name"], aurora)
        st = self.run_(at(E.SeatLeft, 12, 30, "RSI_Aurora_GS_LX", "8"),
                       at(E.ChannelLeft, 13, 40, "RSI Aurora Mk I LX", HANDLE))
        self.assertFalse(st.ship["aboard"])
        st = self.run_(at(E.ChannelJoined, 10, 10, "Drake Golem OX", HANDLE),
                       at(E.ChannelLeft, 13, 40, "Drake Golem", HANDLE))
        self.assertTrue(st.ship["aboard"])                         # another ship's notice changes nothing
        st = self.run_(at(E.SeatLeft, 12, 30, "RSI_Aurora_GS_LX", "8"),
                       at(E.ChannelLeft, 13, 40, "", HANDLE))
        self.assertTrue(st.ship["aboard"])                         # an empty name is no match
        st = self.run_(at(E.ChannelJoined, 10, 10, "--", HANDLE), at(E.ChannelLeft, 13, 40, "++", HANDLE))
        self.assertTrue(st.ship["aboard"])                         # nor two that normalize to nothing


# ------------------------------------------------------------- names made from a class (R7)

class ClassNameTest(unittest.TestCase):
    """Where no channel named a ship, the state names it by the game's name of its class (R7), on
    the test fleet. Each case is one place that makes such a name, chosen so that the class's words
    ("Anvil C8R Pisces", "Origin m80") differ from the game's name (review T445, F1)."""

    @classmethod
    def setUpClass(cls):
        cls.ref = RefData()

    def test_a_guess_shown_wrong_by_the_class_takes_the_class_s_name(self):
        # The join names the Liberator just retrieved; the seat line's class shows the vehicle is a
        # Pisces: the record, tied to that vehicle, is renamed (`_ship_seen`).
        st = run(self.ref, at(E.ShipRetrieved, 10, 10, "2", "XL Hangar"),
                 at(E.ChannelJoined, 11, 40, "Anvil Liberator", HANDLE),
                 at(E.SeatLeft, 12, 170, "ANVL_C8R_Pisces", "2"))
        self.assertEqual((st.ship["name"], st.ship["class"], st.ship["vehicle_id"]),
                         ("Anvil C8R Pisces Rescue", "ANVL_C8R_Pisces", "2"))
        self.assertIsNone(st.vehicles["2"]["name"])

    def test_thrown_out_names_the_ship_by_its_class_s_name(self):
        st = run(self.ref, at(E.ChannelJoined, 11, 40, "Origin M80", HANDLE),
                 at(E.ThrownOut, 12, 70, HANDLE, "ORIG_m80", "900000000007"))
        self.assertIn("Thrown out of the destroyed Origin M80", [x["text"] for x in st.feed])


# ------------------------------------------------------------------------------- ship_fit (C13)

class ShipFitTest(unittest.TestCase):
    PAIRS = [(N, C), (N.replace("'", "’"), C), (N, C.lower()),
             ("Anvil C8R Pisces Rescue", "ANVL_C8R_Pisces"), ("Drake Golem", C), (N, "DRAK_Golem"),
             ("Drake Golem OX", "DRAK_Golem"), ("Aegis Avenger Titan Renegade", "AEGS_Avenger_Titan"),
             (None, C), (N, None), ("", C), (N, ""), ("Some Ship", "ZZZZ_No_Such_Class")]

    def test_c13_on_the_real_ships_table(self):
        f = RefData().ship_fit
        self.assertEqual([f(n, c) for n, c in self.PAIRS[:10]], [2, 2, 2, 2, 0, 0, 0, 1, 1, 1])
        self.assertEqual((f("", C), f(N, "")), (1, 1))
        self.assertEqual(f("Some Ship", "ZZZZ_No_Such_Class"), words.fit("Some Ship", "ZZZZ_No_Such_Class"))
        # The words alone reject the game's own name: what the table adds.
        self.assertEqual(words.fit(N, C), 0)

    def test_c13_with_no_ships_table_it_is_the_words_rule(self):
        with tempfile.TemporaryDirectory(prefix="scdash-test-fleet-") as empty:
            ref = RefData(folder=empty, fleet=refdata.OWN_FLEET)
            for n, c in self.PAIRS:
                with self.subTest((n, c)):
                    self.assertEqual(ref.ship_fit(n, c), words.fit(n, c))
            self.assertEqual(ref.loaded, ["ships (missing)"])


if __name__ == "__main__":
    unittest.main()
