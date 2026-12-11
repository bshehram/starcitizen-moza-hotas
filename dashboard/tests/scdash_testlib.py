"""Shared helpers for the dashboard tests. Puts dashboard/ on sys.path so `import scdash` finds
the package (see the note in dashboard/scdash.py)."""
import atexit
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DASHBOARD = TESTS.parent
SAMPLES = TESTS / "samples"
if str(DASHBOARD) not in sys.path:
    sys.path.insert(0, str(DASHBOARD))

# No test may start a real browser except through tools/headless.py, and none at all while
# SCDASH_BROWSER_TESTS is set to a value other than empty or "1" (T347, T350): importing browser_gate
# arms its tripwire in this process and, through PYTHONPATH, in every Python process a test starts.
import browser_gate  # noqa: E402,F401

# No test may write to the real Desktop (`shortcut --desktop`): winutil.desktop_folder() answers
# with this temporary folder instead, in this process and in every process a test starts (they
# inherit the environment). One already set (a mutation run's) is kept.
DESKTOP_ENV = "SCDASH_TEST_DESKTOP"
if not os.environ.get(DESKTOP_ENV):
    TEST_DESKTOP = tempfile.mkdtemp(prefix="scdash-test-desktop-")
    os.environ[DESKTOP_ENV] = TEST_DESKTOP
    atexit.register(shutil.rmtree, TEST_DESKTOP, True)
else:
    TEST_DESKTOP = os.environ[DESKTOP_ENV]

# No test may read the user's own pinned taskbar shortcuts, nor the checkout's own git-ignored
# `dashboard/SC Dashboard.lnk` (review T635, F1: `status` read both, and a no-id shortcut in main's
# checkout turned test_identity's one button into two). winutil.taskbar_pins() lists this empty
# temporary folder instead, and scdash.py's repo shortcut is looked for (and `shortcut` with no
# --folder writes it) in another, in this process and in every process a test starts (they inherit
# the environment). One already set (a mutation run's, or a test's own) is kept.
PINS_ENV = "SCDASH_TEST_PINS"
if not os.environ.get(PINS_ENV):
    TEST_PINS = tempfile.mkdtemp(prefix="scdash-test-pins-")
    os.environ[PINS_ENV] = TEST_PINS
    atexit.register(shutil.rmtree, TEST_PINS, True)
else:
    TEST_PINS = os.environ[PINS_ENV]
REPO_SHORTCUT_ENV = "SCDASH_TEST_REPO_SHORTCUT"
if not os.environ.get(REPO_SHORTCUT_ENV):
    TEST_REPO_SHORTCUT = tempfile.mkdtemp(prefix="scdash-test-repo-shortcut-")
    os.environ[REPO_SHORTCUT_ENV] = TEST_REPO_SHORTCUT
    atexit.register(shutil.rmtree, TEST_REPO_SHORTCUT, True)
else:
    TEST_REPO_SHORTCUT = os.environ[REPO_SHORTCUT_ENV]

# No test may reach the Task Scheduler (stage 4, the logon task) or write to the real Startup
# folder. What the scheduler starts runs outside the test run's job object (test_service_helpers.
# contain_the_run) [verify], so a test that went through it could leave a service running, and one
# that ran `uninstall` would delete the user's own task. So SCDASH_SCHTASKS is "refuse" in this
# process and in every process a test starts (they inherit the environment): every scheduler call
# raises task.Blocked before any program is started, whatever value was there before. A test that
# needs a scheduler names a stand-in (test_task.py) in the environment of the one command it runs.
# The Startup folder is a temporary one, like the Desktop above.
SCHTASKS_ENV = "SCDASH_SCHTASKS"
os.environ[SCHTASKS_ENV] = "refuse"

# No test service may see the real game (T141): with this set, in this process and in every process
# a test starts, a service's probe asked for StarCitizen.exe looks for a name no program has
# (service.fenced_game_name), so a test's instance never takes the user's running game for its own,
# whatever it was started with. A test's stand-in game (test_service_helpers.FakeGame, a `--process`
# of its own) is looked for as given. Set whatever value was there before, as SCDASH_SCHTASKS is.
GAME_FENCE_ENV = "SCDASH_TEST_NO_GAME"
os.environ[GAME_FENCE_ENV] = "1"
STARTUP_ENV = "SCDASH_TEST_STARTUP"
if not os.environ.get(STARTUP_ENV):
    TEST_STARTUP = tempfile.mkdtemp(prefix="scdash-test-startup-")
    os.environ[STARTUP_ENV] = TEST_STARTUP
    atexit.register(shutil.rmtree, TEST_STARTUP, True)
else:
    TEST_STARTUP = os.environ[STARTUP_ENV]

# No test may read or write the terminal's real private folder (%LOCALAPPDATA%\scdash\instances\...,
# stage 4b-B): service.private_base() answers with this temporary folder instead, in this process
# and in every process a test starts (they inherit the environment). One already set (a mutation
# run's) is kept. A test file that starts a service or `open` imports this module, directly or
# through test_service_helpers.
PRIVATE_ENV = "SCDASH_PRIVATE"
if not os.environ.get(PRIVATE_ENV):
    TEST_PRIVATE = tempfile.mkdtemp(prefix="scdash-test-private-")
    os.environ[PRIVATE_ENV] = TEST_PRIVATE
    atexit.register(shutil.rmtree, TEST_PRIVATE, True)
else:
    TEST_PRIVATE = os.environ[PRIVATE_ENV]


# No test may start the real `claude` (stage 4b-B's rule 9). `terminal.program` null means
# `claude.exe` in the PATH's folders (terminal.find_program), and `autostart` is on by default, so a
# test that left `program` out would start it. So every PATH folder that find_program would take a
# `claude.exe` from is dropped from PATH, in this process and in every process a test starts (they
# inherit the environment); a test that sets PATH itself sets one of its own. (T065 F6.)
def _without_claude(path):
    kept, dropped = [], 0
    for entry in path.split(os.pathsep):
        folder = entry.strip().strip('"')
        try:
            found = bool(folder) and os.path.isabs(folder) and (Path(folder) / "claude.exe").is_file()
        except OSError:
            found = False
        if found:
            dropped += 1
        else:
            kept.append(entry)
    return os.pathsep.join(kept), dropped


os.environ["PATH"], PATH_FOLDERS_DROPPED = _without_claude(os.environ.get("PATH", ""))

# No test may read the user's real fleet (plan T442, T4): the fleet changes whenever the user buys or
# melts a ship, and the behavior tests were written against a fixed one. So SCDASH_TEST_FLEET names
# the test fleet, tests/fleet_fixture.json, in this process and in every process a test starts (they
# inherit the environment), whatever value was there before, as SCDASH_SCHTASKS is: every RefData
# built without a `fleet` argument (refdata.shared() included) reads its fleet from that file instead
# of ships.json's own `fleet` block. A test about the real fleet builds
# `RefData(fleet=refdata.OWN_FLEET)` (test_fleet.py's RealFleetTest; test_reference.py reads the JSON
# files itself). Nothing else sets the variable. Set before anything of scdash is imported.
FLEET_ENV = "SCDASH_TEST_FLEET"
TEST_FLEET = TESTS / "fleet_fixture.json"
os.environ[FLEET_ENV] = str(TEST_FLEET)

from scdash.names import LocationNames  # noqa: E402

# A small names table of our own, so tests do not depend on reference/locations.json.
NAMES = LocationNames({
    "LOC_RR_S3_L4": {"name": "ARC-L4 Faint Glen Station", "short": "ARC-L4", "kind": "station", "place": "arc-l4"},
    "LOC_RR_S4_L2": {"name": "MIC-L2 Long Forest Station", "short": "MIC-L2", "kind": "station", "place": "mic-l2"},
    "RR_MIC_L2": {"name": "MIC-L2 Long Forest Station", "short": "MIC-L2", "kind": "station", "place": "mic-l2"},
    "Stanton4_NewBabbage": {"name": "New Babbage", "short": "New Babbage", "kind": "landing zone", "place": "new-babbage"},
    "NewBabbage_LOC": {"name": "New Babbage", "short": "New Babbage", "kind": "landing zone", "place": "new-babbage"},
})


def sample_path(name):
    return SAMPLES / name


def sample_bytes(name):
    return (SAMPLES / name).read_bytes()


class TempDir:
    """A temporary folder that is removed afterwards (context manager)."""

    def __enter__(self):
        self._td = tempfile.TemporaryDirectory(prefix="scdash-test-")
        return Path(self._td.name)

    def __exit__(self, *exc):
        self._td.cleanup()


class MemoryLog:
    """A log file held in memory, for driving the follower fast: `opener` is what Follower takes.
    `data` can grow, shrink or be replaced between polls like the real file."""

    def __init__(self, data=b""):
        self.data = bytearray(data)
        self.opens = 0

    def opener(self, path):
        self.opens += 1
        return io.BytesIO(bytes(self.data))


def write(path, data, mode="wb"):
    """Write and close: a reader in this process sees the bytes at once (no fsync needed)."""
    with open(path, mode) as f:
        f.write(data)
