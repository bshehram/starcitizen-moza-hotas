"""R-P10 (plan T1009 4.6, stage S3): what the source of the two services may not do with the bridge.

Over every non-test Python file of `dashboard/scdash/` and `ffb/scffb/`:
1. the texts `TriggerGameAction`, `trigger_game_action` and `ListTriggerableActions` occur nowhere
   (code, strings and comments alike): neither service ever names the call that makes the game act;
2. the bridge is started only in `telemetry_sdk.py`: no other module starts a process with the text
   `scbridge` or anything of `telemetry_sdk` in the call, starts a process while it names `scbridge`
   anywhere, or, importing telemetry_sdk, reaches the reader's `_spawn` or `_popen`;
3. in `telemetry_sdk.py` the one start is `self._popen(...)` inside `_spawn`, no other process call
   and no `shell=`, and every `_spawn(...)` call's first argument is a literal of `BRIDGE_COMMANDS`.
This replaces, for the bridge, the guarantee `test_telemetry_path.py` gives the old client (D11).
Each rule is also run on mutated sources here, so a checker that stops catching one fails.
"""
import ast
import unittest
from pathlib import Path

import scdash_testlib as lib

DASH = Path(lib.DASHBOARD)
REPO = DASH.parent
ROOTS = (DASH / "scdash", REPO / "ffb" / "scffb")
HOME = "telemetry_sdk.py"
NAMES = ("TriggerGameAction", "trigger_game_action", "ListTriggerableActions")
COMMANDS = ("run", "layout", "facts", "version", "dump")
STARTERS = {"Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput", "system",
            "popen", "startfile", "posix_spawn", "posix_spawnp", "create_subprocess_exec",
            "create_subprocess_shell", "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve",
            "spawnvp", "spawnvpe", "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe"}
MODULES = {"subprocess", "os", "asyncio"}
PRIVATE = {"_spawn", "_popen"}


def modules(roots=ROOTS):
    for root in roots:
        for p in sorted(Path(root).rglob("*.py")):
            if "tests" not in p.parts and "__pycache__" not in p.parts:
                yield p


def _starter(call):
    """Is this call a process start (subprocess.Popen(...), os.system(...), Popen(...))?"""
    f = call.func
    if isinstance(f, ast.Attribute) and f.attr in STARTERS:
        return isinstance(f.value, ast.Name) and f.value.id in MODULES
    return isinstance(f, ast.Name) and f.id in {"Popen", "check_output", "check_call", "startfile"}


def _sdk_names(tree):
    """Names bound by importing telemetry_sdk, or anything from it."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {(a.asname or a.name).split(".")[0] for a in n.names if "telemetry_sdk" in a.name}
        elif isinstance(n, ast.ImportFrom):
            if "telemetry_sdk" in (n.module or ""):
                out |= {a.asname or a.name for a in n.names}
            else:
                out |= {a.asname or a.name for a in n.names if a.name == "telemetry_sdk"}
    return out


def _mentions(node, names):
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and "scbridge" in n.value.lower():
            return True
        if isinstance(n, ast.Name) and n.id in names:
            return True
        if isinstance(n, ast.Attribute) and n.attr in names:
            return True
    return False


def problems(name, text):
    """Every breach of rules 1 to 3 in one module's source."""
    out = ["names %s" % n for n in NAMES if n in text]
    tree = ast.parse(text)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    if name != HOME:
        sdk = _sdk_names(tree)
        says_bridge = any(isinstance(n, ast.Constant) and isinstance(n.value, str) and "scbridge" in n.value.lower()
                          for n in ast.walk(tree))
        for c in calls:
            if _starter(c) and (says_bridge or _mentions(c, sdk)):
                out.append("starts a process with the bridge: line %d" % c.lineno)
        for n in ast.walk(tree) if sdk else ():   # other seams of that name (tradedesk's _popen) are their own
            if isinstance(n, ast.Attribute) and n.attr in PRIVATE:
                out.append("reaches .%s: line %d" % (n.attr, n.lineno))
        return out
    spawns = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_spawn"]
    if len(spawns) != 1:
        return out + ["not one _spawn"]
    inside = {id(n) for n in ast.walk(spawns[0])}
    popen_calls = [c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == "_popen"]
    if len(popen_calls) != 1 or id(popen_calls[0]) not in inside:
        out.append("the start is not one self._popen(...) inside _spawn")
    for c in calls:
        if _starter(c):
            out.append("another process call: line %d" % c.lineno)
        if any(k.arg == "shell" for k in c.keywords):
            out.append("shell=: line %d" % c.lineno)
        f = c.func
        if (isinstance(f, ast.Attribute) and f.attr == "_spawn") or (isinstance(f, ast.Name) and f.id == "_spawn"):
            first = c.args[0] if c.args else None
            if not (isinstance(first, ast.Constant) and first.value in COMMANDS):
                out.append("a _spawn whose command is not a literal of BRIDGE_COMMANDS: line %d" % c.lineno)
    return out


def check_tree(roots=ROOTS):
    found = {}
    seen_home = False
    for p in modules(roots):
        seen_home |= p.name == HOME and p.parent.name == "scdash"
        bad = problems(p.name, p.read_text(encoding="utf-8"))
        if bad:
            found[str(p)] = bad
    if not seen_home:
        found[HOME] = ["not found"]
    return found


class TheTree(unittest.TestCase):
    def test_every_module_passes(self):
        self.assertEqual(check_tree(), {})

    def test_the_constants_agree(self):
        from scdash import telemetry_sdk as sdk
        self.assertEqual(sdk.BRIDGE_COMMANDS, COMMANDS)

    def test_both_services_are_read(self):
        names = {p.name for p in modules()}
        self.assertTrue({"telemetry_sdk.py", "readouts.py", "sources.py", "service.py"} <= names)


HOME_TEXT = (DASH / "scdash" / HOME).read_text(encoding="utf-8")


class Mutations(unittest.TestCase):
    """Each rule catches the mutation it is for (the three of the brief first)."""

    def test_the_text_trigger_game_action_in_a_module(self):
        self.assertTrue(problems("readouts.py", "x = 1  # call trigger_game_action here\n"))
        self.assertTrue(problems(HOME, HOME_TEXT + "\nNAME = 'Trigger' 'GameAction' or 'TriggerGameAction'\n"))
        self.assertTrue(problems("sources.py", "def f(c):\n    return c.ListTriggerableActions()\n"))

    def test_a_second_popen_of_the_bridge_in_another_module(self):
        for src in ("import subprocess\nsubprocess.Popen(['scsdk/bin/scbridge.exe', 'run'])\n",
                    "import subprocess\nBRIDGE = 'scbridge.exe'\n\ndef go(p):\n    return subprocess.run([p, 'run'])\n",
                    "from scdash import telemetry_sdk\nimport subprocess\nsubprocess.Popen([telemetry_sdk.DEFAULT_PROGRAM, 'run'])\n",
                    "from .telemetry_sdk import DEFAULT_PROGRAM as P\nimport os\nos.system(str(P))\n",
                    "from . import telemetry_sdk\n\ndef go(reader):\n    return reader._spawn('run')\n",
                    "from .telemetry_sdk import SdkReader\n\ndef go(reader):\n    return reader._popen(['x'])\n"):
            self.assertTrue(problems("service.py", src), src)
        self.assertEqual(problems("service.py", "import subprocess\nsubprocess.run(['python', 'x.py'])\n"), [])
        self.assertEqual(problems("tradedesk.py", "def go(self):\n    return self._popen(['python'])\n"), [])
        self.assertEqual(problems("readouts.py", "from .telemetry_sdk import SdkReader\nr = SdkReader('x')\n"), [])
        self.assertTrue(problems(HOME, HOME_TEXT + "\nsubprocess.Popen([DEFAULT_PROGRAM, 'run'])\n"))

    def test_a_first_argument_that_is_not_a_literal(self):
        mutated = HOME_TEXT.replace('self._spawn("run", *self._args(port))', 'self._spawn(self.mode, *self._args(port))')
        self.assertNotEqual(mutated, HOME_TEXT)
        self.assertTrue(problems(HOME, mutated))
        mutated = HOME_TEXT.replace('self._spawn("layout")', 'self._spawn("trigger")')
        self.assertNotEqual(mutated, HOME_TEXT)
        self.assertTrue(problems(HOME, mutated))

    def test_the_one_start_stays_in_spawn(self):
        self.assertEqual(problems(HOME, HOME_TEXT), [])
        moved = HOME_TEXT + "\n\ndef again(self):\n    return self._popen(['x'])\n"
        self.assertTrue(problems(HOME, moved))
        shell = HOME_TEXT.replace("creationflags=flags)", "creationflags=flags, shell=False)")
        self.assertNotEqual(shell, HOME_TEXT)
        self.assertTrue(problems(HOME, shell))


if __name__ == "__main__":
    unittest.main()
