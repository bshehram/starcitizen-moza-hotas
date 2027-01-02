"""Tests for tools/cockpit_preset.py (T704; the design is T702's, requirements CP-R1 to CP-R8).

    python tools/test_cockpit_preset.py     (or: python -m unittest discover -s tools -p "test_cockpit_preset.py")

Every Cockpit file here is invented (`tools/cockpit_preset_fixture/`: the preset uuid
{11111111-2222-4333-8444-555555555555}, the base id aabbccddeeff001122334455) and copied into a
temporary folder per test; no test reads or writes MOZA Cockpit's real folder, the base, or the
real process list. The base is a stand-in (`FakeBase`), the process list a function, the backup
root a temporary folder. Two tests read the tracked repo files (CP-R8's table against the tracked
preset, and the line-ending rule); they skip when the preset is not there. Set COCKPIT_TOOL to test
another copy of the script (a mutation run).
"""
import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TOOL = Path(os.environ.get("COCKPIT_TOOL") or HERE / "cockpit_preset.py").resolve()
FIXTURE = HERE / "cockpit_preset_fixture"
UUID = "{11111111-2222-4333-8444-555555555555}"
BASE_ID = "aabbccddeeff001122334455"
TRACKED = ROOT / "cockpit" / "MOZA_AB6_Star_Citizen.preset"
DOC = ROOT / "cockpit" / "notes" / "preset.md"
CURVE = "Main_VariablePointCurve_AileronPositiveBack"

_spec = importlib.util.spec_from_file_location("cockpit_preset_under_test", TOOL)
cp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cp)


class FakeBase:
    """A base for `cmd_check(base_opener=...)`: rows from a dict {name: value}; `unreadable` names
    are listed not readable, `failing` names raise on read, `absent` names are not listed."""

    def __init__(self, values, unreadable=(), failing=(), absent=(), error=None):
        self.values, self.unreadable, self.failing = dict(values), set(unreadable), set(failing)
        self.absent, self.error, self.closed, self.reads = set(absent), error, False, []

    def __call__(self):
        if self.error:
            raise self.error
        names = [n for n in self.values if n not in self.absent]
        rows = [(i, n, n not in self.unreadable, True) for i, n in enumerate(names, 1)]
        by_id = {i: n for i, n, _r, _w in rows}

        def read(pid):
            self.reads.append(by_id[pid])
            if by_id[pid] in self.failing:
                raise RuntimeError("read failed")
            return self.values[by_id[pid]]
        return rows, read, self.close

    def close(self):
        self.closed = True


class Case(unittest.TestCase):
    """A fresh copy of the fixture: self.repo (the repo file), self.cockpit (Cockpit's folder),
    self.lib (its preset file), self.backup (an empty backup root)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cockpit_preset_test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        shutil.copytree(FIXTURE, self.tmp / "fx")
        self.repo = self.tmp / "fx" / "repo" / "MOZA_AB6_Star_Citizen.preset"
        self.cockpit = self.tmp / "fx" / "cockpit"
        self.lib = self.cockpit / "PresetLibrary" / (UUID + ".preset")
        self.backup = self.tmp / "backup"

    # -- helpers --
    def load(self, path):
        return cp.read_json(path)

    def save(self, path, data):
        path.write_bytes(cp.json.dumps(data, indent=2).encode() + b"\n")

    def edit(self, path, fn):
        data = self.load(path)
        fn(data)
        self.save(path, data)

    def base_values(self):
        return {k: v for k, v in self.load(self.repo)["device_params"].items()}

    def check(self, base=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cp.cmd_check(self.repo, self.cockpit, base=base is not None,
                                base_opener=base if base is not None else None)
        return code, out.getvalue()

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cp.main(list(args))
        return code, out.getvalue()

    def lines(self, text, status):
        return [ln for ln in text.splitlines() if ln.startswith(status)]

    def snapshot(self):
        return {str(p.relative_to(self.tmp)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(self.tmp.rglob("*")) if p.is_file()}


class Check(Case):
    """CP-R2, CP-R3: each status, its exit code and its line."""

    def test_ok_when_everything_agrees(self):
        code, text = self.check()
        self.assertEqual(code, 0, text)
        n = len(self.load(self.repo)["device_params"]) + len(self.load(self.repo)["telemetry_params"]) + 3
        self.assertIn("OK: %d   PRESET-DIFF: 0   DEVICE-FILE-DIFF: 0   BASE-DIFF: 0" % n, text)
        self.assertIn("Cockpit holds what the repo holds.", text)

    def test_preset_diff_on_a_value(self):
        self.edit(self.lib, lambda d: d["device_params"].update(Main_Steer_DampCoefficient=[75]))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(self.lines(text, "PRESET-DIFF "),
                         ["PRESET-DIFF      device_params.Main_Steer_DampCoefficient  repo [40]  Cockpit's preset [75]"])

    def test_preset_diff_on_a_key_one_side_only(self):
        self.edit(self.lib, lambda d: d["telemetry_params"].update(new_effect=1))
        self.edit(self.repo, lambda d: d["device_params"].pop("Main_Steer_TorqueMax"))
        code, text = self.check()
        self.assertEqual(code, 1)
        got = self.lines(text, "PRESET-DIFF ")
        self.assertIn("PRESET-DIFF      telemetry_params.new_effect  repo (absent)  Cockpit's preset 1", got)
        self.assertIn("PRESET-DIFF      device_params.Main_Steer_TorqueMax  repo (absent)  Cockpit's preset [100]", got)

    def test_preset_diff_on_name_devices_uuid(self):
        for key, value in (("devices", ["AB6", "AB9"]), ("uuid", "{22222222-2222-4333-8444-555555555555}")):
            with self.subTest(key=key):
                self.setUp()
                self.edit(self.lib, lambda d: d.update({key: value}))
                code, text = self.check()
                self.assertEqual(code, 1)
                self.assertTrue(any(ln.split()[1] == key for ln in self.lines(text, "PRESET-DIFF ")), text)
        self.setUp()          # a name the index also gives: found by uuid, the names differ
        self.edit(self.lib, lambda d: d.update(name="Star Citizen 2"))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn('name  repo "Star Citizen"  Cockpit\'s preset "Star Citizen 2"', text)

    def test_date_never_counts(self):
        self.edit(self.lib, lambda d: d.update(date="1800000000"))
        code, text = self.check()
        self.assertEqual(code, 0, text)

    def test_values_compare_as_numbers(self):
        def change(d):
            d["device_params"]["Main_Steer_SpringCoefficient"] = 75.0
            d["device_params"]["Main_Steer_DampCoefficient"] = 40
            d["telemetry_params"]["afterburner_effect_enabled"] = 0
            d["telemetry_params"]["balance_axis_tracking_mode"] = [2.0]
        self.edit(self.lib, change)
        code, text = self.check()
        self.assertEqual(code, 0, text)

    def test_a_list_compares_element_by_element(self):
        self.edit(self.lib, lambda d: d["telemetry_params"]["q_feel_aileron_aero_damping_dynamic_curve"].__setitem__(3, 21))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.lines(text, "PRESET-DIFF ")), 1)
        self.setUp()          # padding is compared too between two preset files
        self.edit(self.lib, lambda d: d["device_params"][CURVE].__setitem__(-1, 255))
        code, text = self.check()
        self.assertEqual(code, 1)

    def test_device_file_diff_on_keys_both_hold(self):
        dev = self.cockpit / "DeviceParameter" / "AB6" / (BASE_ID + ".json")
        self.edit(dev, lambda d: d["device_params"].update(Main_Steer_FricCoefficient=[75], Main_OnlyHere=[9]))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(self.lines(text, "DEVICE-FILE-DIFF"),
                         ["DEVICE-FILE-DIFF device_params.Main_Steer_FricCoefficient  repo [10]  device file 1 [75]"])
        self.assertNotIn(BASE_ID, text)

    def test_no_repo_file(self):
        self.repo.unlink()
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("NO-REPO-FILE", text)
        self.assertIn("pull", text)

    def test_no_preset(self):
        self.edit(self.cockpit / "PresetLibrary" / "PresetIndex.index",
                  lambda d: d["presets"][0].update(name="Other", uuid="{33333333-2222-4333-8444-555555555555}"))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.lines(text, "NO-PRESET")), 1, text)
        self.setUp()          # AB6 not in the entry's devices
        self.edit(self.cockpit / "PresetLibrary" / "PresetIndex.index",
                  lambda d: d["presets"][0].update(devices=["AB9"], uuid="{33333333-2222-4333-8444-555555555555}"))
        self.assertEqual(self.check()[0], 1)
        self.setUp()          # the folder itself missing
        shutil.rmtree(self.cockpit)
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("NO-PRESET", text)

    def test_not_loaded(self):
        self.edit(self.cockpit / "PresetLibrary" / "lastLoadPresets.json",
                  lambda d: d[BASE_ID].update(device="{44444444-2222-4333-8444-555555555555}"))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(self.lines(text, "NOT-LOADED"),
                         ['NOT-LOADED       base 1 has another device preset loaded: "{44444444-2222-4333-8444-555555555555}"'])
        self.assertNotIn(BASE_ID, text)

    def test_idle_at_start(self):
        self.edit(self.cockpit / "user.json", lambda d: d["preset"].update(loadLastOnStartup=False))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.lines(text, "IDLE-AT-START")), 1)
        self.setUp()          # user.json missing: not true either
        (self.cockpit / "user.json").unlink()
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("IDLE-AT-START", text)

    def test_an_unreadable_repo_file_prints_no_path(self):
        self.repo.unlink()
        self.repo.mkdir()                    # opening a folder as a file fails with an OSError
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("ERROR the repo file cannot be read", text)
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn(self.tmp.name, text)

    def test_a_settings_group_not_an_object(self):
        self.edit(self.repo, lambda d: d.update(device_params=[1, 2]))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("ERROR the repo file cannot be read: its device_params is not an object", text)
        self.setUp()          # in Cockpit's preset: no preset to compare
        self.edit(self.lib, lambda d: d.update(telemetry_params="x"))
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(len(self.lines(text, "NO-PRESET")), 1, text)
        self.setUp()          # a repo file nested too deeply
        self.repo.write_bytes(b"[" * 100000 + b"]" * 100000)
        code, text = self.check()
        self.assertEqual(code, 1)
        self.assertIn("nested too deeply", text)

    def test_unreadable_files_are_notes(self):
        (self.cockpit / "DeviceParameter" / "AB6" / (BASE_ID + ".json")).write_bytes(b"{nope")
        (self.cockpit / "PresetLibrary" / "lastLoadPresets.json").write_bytes(b"[1, NaN]")
        code, text = self.check()
        self.assertEqual(code, 0, text)
        self.assertIn("NOTE  device file 1 not read", text)
        self.assertIn("NOTE  lastLoadPresets.json not read", text)

    def test_finds_cockpit_by_itself_or_says_not_found(self):
        orig = cp.documents_folder
        try:
            cp.documents_folder = lambda: None
            folder, label = cp.cockpit_folder(None)
            self.assertIsNone(folder)
            cp.documents_folder = lambda: self.tmp / "docs"
            (self.tmp / "docs" / "MOZA Cockpit 2.0").mkdir(parents=True)
            folder, label = cp.cockpit_folder(None)
            self.assertEqual(folder, self.tmp / "docs" / "MOZA Cockpit 2.0")
            self.assertNotIn(str(self.tmp), label)
        finally:
            cp.documents_folder = orig


class CheckBase(Case):
    """CP-R2 against a stand-in base, and the curve rule (the lead's ruling, T704)."""

    def test_base_ok_and_closed(self):
        fake = FakeBase(self.base_values())
        code, text = self.check(fake)
        self.assertEqual(code, 0, text)
        self.assertTrue(fake.closed)
        self.assertIn("BASE: read 16 of the repo file's 16 device_params", text)

    def test_base_diff(self):
        values = self.base_values()
        values["Main_Steer_AllStrengthCoefficient"] = 75
        code, text = self.check(FakeBase(values))
        self.assertEqual(code, 1)
        self.assertEqual(self.lines(text, "BASE-DIFF"),
                         ["BASE-DIFF        device_params.Main_Steer_AllStrengthCoefficient  repo [100]  base 75"])

    def test_not_on_base_is_one_line_and_exit_0(self):
        fake = FakeBase(self.base_values(), absent=("Main_Steer_TorqueMax", "Main_CtrlModeSet"))
        code, text = self.check(fake)
        self.assertEqual(code, 0, text)
        self.assertEqual(self.lines(text, "NOT-ON-BASE "),
                         ["NOT-ON-BASE      2 of the repo file's device_params have no parameter on the base (told, not counted)"])

    def test_base_not_read(self):
        code, text = self.check(FakeBase({}, error=RuntimeError("no flight base listed")))
        self.assertEqual(code, 0, text)
        self.assertIn("BASE: not read (RuntimeError: no flight base listed)", text)
        self.edit(self.lib, lambda d: d["device_params"].update(Main_Steer_DampCoefficient=[75]))
        self.assertEqual(self.check(FakeBase({}, error=RuntimeError("x")))[0], 1)

    def test_unreadable_and_failed_reads_are_notes(self):
        fake = FakeBase(self.base_values(), unreadable=("Main_Steer_TorqueMax",),
                        failing=("Main_CtrlModeSet",))
        code, text = self.check(fake)
        self.assertEqual(code, 0, text)
        self.assertIn("NOTE  1 device_params are listed on the base but not readable", text)
        self.assertIn("NOTE  1 reads from the base failed: Main_CtrlModeSet", text)
        self.assertNotIn("Main_Steer_TorqueMax", fake.reads)

    def test_curve_same_points_other_padding_is_a_note(self):
        values = self.base_values()
        values[CURVE] = [3, 10, 0, 50, 40, 100, 100, 255, 255, 255, 255, 255]
        code, text = self.check(FakeBase(values))
        self.assertEqual(code, 0, text)
        self.assertEqual(self.lines(text, "BASE-DIFF"), [])
        self.assertIn("NOTE  1 curves agree on their points", text)
        self.assertIn("[inferred]: " + CURVE, text)

    def test_curve_changed_point_is_a_base_diff(self):
        values = self.base_values()
        values[CURVE] = [3, 10, 0, 50, 41, 100, 100, 255, 255, 255, 255]
        code, text = self.check(FakeBase(values))
        self.assertEqual(code, 1)
        self.assertEqual(len(self.lines(text, "BASE-DIFF")), 1)

    def test_curve_other_n_is_a_base_diff(self):
        values = self.base_values()
        values[CURVE] = [2, 10, 0, 50, 40, 100, 100, 0, 0, 0, 0]
        code, text = self.check(FakeBase(values))
        self.assertEqual(code, 1)
        self.assertEqual(len(self.lines(text, "BASE-DIFF")), 1)

    def test_the_padding_rule_is_for_curves_only(self):
        self.edit(self.repo, lambda d: d["device_params"].update(Main_Other_List=[3, 1, 2, 3, 4, 5, 6, 0]))
        self.edit(self.lib, lambda d: d["device_params"].update(Main_Other_List=[3, 1, 2, 3, 4, 5, 6, 0]))
        values = self.base_values()
        values["Main_Other_List"] = [3, 1, 2, 3, 4, 5, 6, 255]
        code, text = self.check(FakeBase(values))
        self.assertEqual(code, 1)


class WritesNothing(Case):
    """CP-R1 and CP-R6."""

    def test_check_leaves_every_byte_and_time(self):
        before = self.snapshot()
        self.check(FakeBase(self.base_values()))
        self.edit_free_check()
        self.assertEqual(self.snapshot(), before)

    def edit_free_check(self):
        done = subprocess.run([sys.executable, str(TOOL), "check", "--cockpit", str(self.cockpit),
                               "--repo-file", str(self.repo)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_output_holds_no_id_and_no_path(self):
        self.edit(self.cockpit / "PresetLibrary" / "lastLoadPresets.json",
                  lambda d: d[BASE_ID].update(device="{44444444-2222-4333-8444-555555555555}"))
        self.edit(self.cockpit / "DeviceParameter" / "AB6" / (BASE_ID + ".json"),
                  lambda d: d["device_params"].update(Main_Steer_FricCoefficient=[75]))
        code, text = self.check(FakeBase({}, error=RuntimeError("device %s gone" % BASE_ID)))
        self.assertEqual(code, 1)
        self.assertNotIn(BASE_ID, text)
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn(self.tmp.name, text)


class Pull(Case):
    """CP-R4: the copy and the fence."""

    def pull(self):
        return self.run_main("pull", "--cockpit", str(self.cockpit), "--repo-file", str(self.repo))

    def test_pull_copies_byte_for_byte(self):
        self.lib.write_bytes(self.lib.read_bytes().replace(b'[\n      40\n    ]', b'[\n      45\n    ]'))
        code, text = self.pull()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.repo.read_bytes(), self.lib.read_bytes())
        self.assertEqual(list(self.repo.parent.glob(".cockpit_preset-*")), [])
        code, text = self.pull()
        self.assertIn("nothing written", text)

    def test_pull_into_a_missing_repo_file(self):
        self.repo.unlink()
        code, text = self.pull()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.repo.read_bytes(), self.lib.read_bytes())

    def refused(self, data, word):
        before = self.repo.read_bytes()
        self.lib.write_bytes(data)
        code, text = self.pull()
        self.assertEqual(code, 1, text)
        self.assertIn("REFUSED", text)
        self.assertIn(word, text)
        self.assertEqual(self.repo.read_bytes(), before)
        self.assertEqual(list(self.repo.parent.glob(".cockpit_preset-*")), [])
        self.assertNotIn(BASE_ID, text)
        self.assertNotIn("Traceback", text)
        return text

    def mutated(self, fn):
        data = self.load(self.repo)          # the repo file: refused() leaves it as it was
        fn(data)
        return cp.json.dumps(data).encode()

    def test_refuses_not_json(self):
        self.refused(b'{"devices": ["AB6"], ', "not valid JSON")
        self.refused(b'{"devices": ["AB6"], "device_params": {"a": NaN}}', "not valid JSON")

    def test_refuses_without_ab6(self):
        self.refused(self.mutated(lambda d: d.update(devices=["AB9"])), "AB6")

    def test_refuses_an_extra_top_level_key(self):
        self.refused(self.mutated(lambda d: d.update(mcuId=BASE_ID)), "mcuId")

    def test_refuses_a_string_inside_the_settings(self):
        self.refused(self.mutated(lambda d: d["device_params"].update(Main_X=["some text"])), "Main_X")
        self.refused(self.mutated(lambda d: d["telemetry_params"].update(t_y=[1, [2, "z"]])), "t_y")
        self.refused(self.mutated(lambda d: d["telemetry_params"].update(t_z={"a": 1})), "t_z")

    # -- T705's review: the fence over the raw bytes and every field --
    def test_refuses_a_key_given_twice(self):
        good = self.repo.read_bytes()
        self.refused(good.replace(b'"name": "Star Citizen",', b'"name": "Star Citizen",\n  "name": "Star Citizen",'), "twice")
        self.refused(good.replace(b'"Main_CtrlModeSet": [', b'"Main_Steer_TorqueMax": [9],\n    "Main_CtrlModeSet": ['), "twice")

    def test_refuses_top_level_fields_of_another_shape(self):
        cases = {"games": ["Star Citizen"], "vehicles": "C172", "product_type": "a/b", "date": "today",
                 "name": 5, "uuid": None, "device_type": "a b", "schemaVersion": "x",
                 "version": "1.0." + BASE_ID, "devices": ["AB6", "a/b"]}
        for key, value in cases.items():
            with self.subTest(key=key):
                self.refused(self.mutated(lambda d: d.update({key: value})), key)
        self.refused(self.mutated(lambda d: d.pop("vehicles")), "missing: vehicles")
        self.refused(self.mutated(lambda d: d.update(uuid="{11111111-2222-4333-8444-55555555555}")), "uuid")
        self.refused(self.mutated(lambda d: d.update({BASE_ID: 1})), "not printed")

    def test_refuses_setting_names_outside_the_pattern(self):
        for group, key in (("device_params", "Main_" + BASE_ID), ("device_params", "Main_x/y.json"),
                           ("device_params", "Other_Name"), ("telemetry_params", "t_a\\b"),
                           ("telemetry_params", "t_" + BASE_ID), ("telemetry_params", "Upper")):
            with self.subTest(key=key):
                text = self.refused(self.mutated(lambda d: d[group].update({key: 1})), "outside the pattern")
                self.assertNotIn(key, text)

    def test_refuses_deep_nesting(self):
        self.refused(b'{"devices": ' + b"[" * 100000 + b"]" * 100000 + b"}", "nested too deeply")

    def test_pull_takes_the_uuid_before_the_name(self):
        """The repo file's uuid sits on an entry renamed in Cockpit, and another entry has the
        repo file's name: pull copies the uuid's file."""
        other = "{66666666-2222-4333-8444-555555555555}"
        (self.lib.parent / (other + ".preset")).write_bytes(
            self.mutated(lambda d: d.update(uuid=other, version="9.9")))
        self.lib.write_bytes(self.lib.read_bytes().replace(b'[\n      40\n    ]', b'[\n      45\n    ]'))

        def change(d):
            d["presets"][0]["name"] = "Renamed"
            d["presets"].insert(0, dict(d["presets"][0], name="Star Citizen", uuid=other,
                                        file_path=other + ".preset"))
        self.edit(self.cockpit / "PresetLibrary" / "PresetIndex.index", change)
        code, text = self.pull()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.repo.read_bytes(), self.lib.read_bytes())


class Install(Case):
    """CP-R5: the refusals, the backup and the copy, all in temporary folders."""

    def setUp(self):
        super().setUp()
        self.edit(self.repo, lambda d: d["device_params"].update(Main_Steer_DampCoefficient=[45]))
        self.old = self.lib.read_bytes()

    def install(self, yes=True, processes=lambda: ["explorer.exe"]):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code = cp.cmd_install(self.repo, self.cockpit, yes=yes, processes=processes,
                                      backup_root=self.backup)
            except cp.Refusal as e:
                return 1, "REFUSED: %s" % e
        return code, out.getvalue()

    def assert_untouched(self, code, text, word):
        self.assertEqual(code, 1, text)
        self.assertIn(word, text)
        self.assertEqual(self.lib.read_bytes(), self.old)
        self.assertFalse(self.backup.exists())

    def test_install_backs_up_then_copies(self):
        code, text = self.install()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.lib.read_bytes(), self.repo.read_bytes())
        stamps = list(self.backup.iterdir())
        self.assertEqual(len(stamps), 1)
        self.assertRegex(stamps[0].name, r"^\d{8}-\d{6}$")
        self.assertEqual((stamps[0] / self.lib.name).read_bytes(), self.old)
        self.assertIn("check --base", text)
        self.assertNotIn(str(self.tmp), text)
        self.assertEqual(list(self.lib.parent.glob(".cockpit_preset-*")), [])
        code, text = self.install()          # a second run the same second: its own folder
        self.assertEqual(code, 0, text)
        self.assertEqual(len(list(self.backup.iterdir())), 2)

    def test_refuses_without_yes(self):
        self.assert_untouched(*self.install(yes=False), "--yes")
        code, text = self.run_main("install", "--cockpit", str(self.cockpit), "--repo-file", str(self.repo))
        self.assert_untouched(code, text, "--yes")

    def test_refuses_while_cockpit_runs(self):
        for name in ("moza cockpit.exe", "cockpit-native.exe"):
            with self.subTest(name=name):
                self.assert_untouched(*self.install(processes=lambda: ["explorer.exe", name]), "tray icon")

    def test_refuses_when_the_process_list_cannot_be_read(self):
        def broken():
            raise OSError("tasklist")
        self.assert_untouched(*self.install(processes=broken), "cannot tell")

    def test_refuses_without_an_index_entry_for_the_uuid(self):
        self.edit(self.cockpit / "PresetLibrary" / "PresetIndex.index",
                  lambda d: d["presets"][0].update(uuid="{55555555-2222-4333-8444-555555555555}"))
        self.assert_untouched(*self.install(), "import")

    def test_refuses_a_repo_file_outside_the_fence(self):
        self.edit(self.repo, lambda d: d["device_params"].update(Main_X="text"))
        self.assert_untouched(*self.install(), "Main_X")
        for key, value in (("uuid", None), ("name", ["Star Citizen"])):
            with self.subTest(key=key):
                self.setUp()
                self.edit(self.repo, lambda d: d.update({key: value}))
                self.assert_untouched(*self.install(), key)

    def test_refuses_when_the_library_file_is_missing(self):
        self.lib.unlink()
        self.assert_untouched_missing(*self.install())

    def assert_untouched_missing(self, code, text):
        self.assertEqual(code, 1, text)
        self.assertIn("missing", text)
        self.assertFalse(self.lib.exists())
        self.assertFalse(self.backup.exists())      # no empty backup folder left behind

    def test_index_file_path_must_be_a_plain_preset_name(self):
        """Without the check, install wrote the repo's preset over lastLoadPresets.json (T705)."""
        index = self.cockpit / "PresetLibrary" / "PresetIndex.index"
        others = [self.cockpit / "PresetLibrary" / "lastLoadPresets.json", self.cockpit / "user.json"]
        before = [p.read_bytes() for p in others]
        for name in ("lastLoadPresets.json", "../user.json", "..\\user.json", "sub/x.preset", ".x.preset"):
            with self.subTest(name=name):
                self.edit(index, lambda d: d["presets"][0].update(file_path=name))
                self.assert_untouched(*self.install(), "file_path")
                self.assertEqual([p.read_bytes() for p in others], before)
                self.assertIn("NO-PRESET", self.check()[1])

    def test_running_processes_reads_names(self):
        if sys.platform != "win32":
            self.assertEqual(cp.running_processes(), [])
        else:
            names = cp.running_processes()          # this test's own interpreter is running
            self.assertIn(Path(sys.executable).name.lower(), names)
            self.assertTrue(all(n == n.lower() for n in names))


class Reader(unittest.TestCase):
    """`check --base` reads beside a running force-feedback service and can send nothing: its base
    is a reader (ffb plan T693 13.18 L4, R78). A stand-in `scffb.moza` sees the constructor's
    arguments; nothing of ffb/ is imported and no DLL is loaded."""

    def test_open_base_makes_a_reader(self):
        import types
        from unittest import mock
        made, closed = [], []

        class Spy:
            def __init__(self, *args, **kw):
                made.append((args, kw))
                self.sdk = types.SimpleNamespace(parameters=lambda handle: [(1, "A", True, True)],
                                                 read=lambda handle, pid, timeout: 7)
                self.handle = 1

            def open(self):
                return {}

            def close(self):
                closed.append(True)
        package = types.ModuleType("scffb")
        package.moza = types.ModuleType("scffb.moza")
        package.moza.MozaBase = Spy
        saved_path, saved_flag = list(sys.path), sys.dont_write_bytecode
        try:
            with mock.patch.dict(sys.modules, {"scffb": package, "scffb.moza": package.moza}):
                rows, read, close = cp.open_base()
        finally:
            sys.path[:] = saved_path
            sys.dont_write_bytecode = saved_flag
        self.assertEqual(made, [((), {"reader": True})])
        self.assertEqual((rows, read(1)), ([(1, "A", True, True)], 7))
        close()
        self.assertEqual(closed, [True])


class Docs(unittest.TestCase):
    """CP-R7, CP-R8 and the line-ending rule, on the tracked files."""

    def test_doc_table_matches_the_tracked_preset(self):
        if not TRACKED.exists():
            self.skipTest("no tracked preset")
        params = cp.read_json(TRACKED)["device_params"]
        rows = re.findall(r"^\|[^|\n]*\|\s*`(Main_[A-Za-z_]+)`\s*\|\s*([^|\n]*)\|", DOC.read_text(encoding="utf-8"), re.M)
        self.assertEqual(len(rows), 14, rows)
        for name, cell in rows:
            with self.subTest(name=name):
                number = re.match(r"\s*\**\s*(-?\d+(?:\.\d+)?)", cell)
                self.assertIsNotNone(number, cell)
                self.assertTrue(cp.same(params[name], float(number.group(1))),
                                "%s: doc %s, preset %s" % (name, number.group(1), params[name]))

    def test_readme_links_only_readmes(self):
        text = (ROOT / "cockpit" / "README.md").read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)#\s]+)", text):
            if not re.match(r"https?:", target):
                self.assertTrue(target.endswith("README.md"), target)
        for word in ("trial", "tray icon", "Load last preset on startup", "Return to Idle Preset"):
            self.assertIn(word, text)
            self.assertIn(word, DOC.read_text(encoding="utf-8"))

    def test_the_tracked_preset_stays_lf(self):
        if not TRACKED.exists():
            self.skipTest("no tracked preset")
        self.assertNotIn(b"\r", TRACKED.read_bytes())
        try:
            done = subprocess.run(["git", "-C", str(ROOT), "check-attr", "eol", "--",
                                   "cockpit/MOZA_AB6_Star_Citizen.preset"], capture_output=True, text=True)
        except OSError:
            self.skipTest("git not found")
        if done.returncode != 0 or not done.stdout.strip():
            self.skipTest("git gives no answer here (an export without .git)")
        self.assertIn("eol: lf", done.stdout)

    def test_the_tracked_preset_passes_the_fence(self):
        """The fence's patterns hold for all 343 settings of the real preset, so it still pulls."""
        if not TRACKED.exists():
            self.skipTest("no tracked preset")
        preset = cp.fence(TRACKED.read_bytes())
        self.assertEqual(len(preset["device_params"]) + len(preset["telemetry_params"]), 343)


if __name__ == "__main__":
    unittest.main()
