"""R-P10 (plan T1009 4.6, stage S3): what the source of the two services may not do with the bridge.

Over every non-test Python file of `dashboard/scdash/` and `ffb/scffb/`:
1. the texts `TriggerGameAction`, `trigger_game_action` and `ListTriggerableActions` occur nowhere
   (code, strings and comments alike): neither service ever names the call that makes the game act;
2. the bridge is started only in `telemetry_sdk.py`: no other module starts a process with the text
   `scbridge` or anything of `telemetry_sdk` in the call, starts a process while it names `scbridge`
   anywhere, or, importing telemetry_sdk, reaches the reader's `_spawn` or `_popen`;
3. in `telemetry_sdk.py` the one start is `self._popen(...)` inside `_spawn`, no other process call
   and no `shell=`, and every `_spawn(...)` call's first argument is a literal of `BRIDGE_COMMANDS`.
Since stage S7 (our own reader gone) two more, in place of `test_telemetry_path.py`:
4. no `telemetry*.py`, nor `readouts.py` or `sources.py`, imports a network module, and no function of a
   `telemetry*.py` takes a parameter that could steer the bridge elsewhere (FORBIDDEN_PARAMS);
5. no module names the passphrase's place in the game's files (SECRET_PLACES): Python never reads it;
6. the game's settings file, which the passphrase is in, is opened and parsed in `telemetry_auth.py` alone
   (T1060, review T1057 F1: two readers of its graphics settings went past rule 5 without its name): no
   other module has `attributes.xml` in a text that is not a docstring, or reaches into `telemetry_auth` for
   the file's place or its inner readers (PROFILE_PARTS); in `telemetry_auth.py` the place is used only by
   `read_profile` and `_read_switches`, and the one XML parse is in `_profile_values`, which takes the names
   wanted and builds no tree. So a new reader has to say which attributes it wants.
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
NETWORK = {"socket", "ssl", "http", "urllib", "asyncio", "selectors", "select", "socketserver", "ftplib", "xmlrpc",
           "requests", "httpx", "h2", "grpc"}
FORBIDDEN_PARAMS = {"path", "host", "hostname", "address", "addr", "method", "rpc", "url", "uri", "endpoint",
                    "target", "service"}
STREAM_FILES = ("readouts.py", "sources.py")        # beside telemetry*.py: what holds the reader
AUTH = "telemetry_auth.py"
SETTINGS_FILE = "attributes.xml"
PROFILE_PARTS = {"PROFILE", "_profile_values", "_profile_switches", "_read", "_read_kept"}
SECRET_PLACES = ("GameTelemetryPassphrase", "server.game.telemetry.passphrase", "passphrase.txt")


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


def _docstrings(tree):
    """The ids of the string constants that stand as a statement of their own."""
    return {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}


def _profile_problems(name, tree):
    """Rule 6: the game's settings file goes through telemetry_auth's one helper."""
    out = []
    if name != AUTH:
        docs, auth = _docstrings(tree), _names_of(tree, "telemetry_auth")
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, (str, bytes)) and id(n) not in docs:
                said = n.value if isinstance(n.value, str) else n.value.decode("latin-1")
                if SETTINGS_FILE in said.lower():
                    out.append("names the game's settings file: line %d" % n.lineno)
            if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[-1] == "telemetry_auth":
                out += ["takes %s from telemetry_auth: line %d" % (a.name, n.lineno) for a in n.names
                        if a.name in PROFILE_PARTS or a.name == "*"]
            if isinstance(n, ast.Attribute) and n.attr in PROFILE_PARTS and auth and (
                    n.attr != "_read" or isinstance(n.value, ast.Call) or getattr(n.value, "id", None) in auth):
                out.append("reaches telemetry_auth.%s: line %d" % (n.attr, n.lineno))
        return out
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    inside = lambda *names: {id(x) for f in names if f in funcs for x in ast.walk(funcs[f])}   # noqa: E731
    for n in ast.walk(tree):
        mods = [a.name for a in n.names] if isinstance(n, ast.Import) else (
            [n.module or ""] if isinstance(n, ast.ImportFrom) else [])
        out += ["builds a tree (%s): line %d" % (m, n.lineno) for m in mods
                if m.startswith("xml.") and m != "xml.parsers"]
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
            if n.id == "expat" and id(n) not in inside("_profile_values"):
                out.append("parses outside _profile_values: line %d" % n.lineno)
            if n.id == "PROFILE" and id(n) not in inside("read_profile", "_read_switches"):
                out.append("uses the profile's place outside its two readers: line %d" % n.lineno)
    for f in ("read_profile", "_profile_values"):
        args = [a.arg for a in funcs[f].args.args] if f in funcs else []
        if args[1:3] != ["names", "prefixes"]:
            out.append("%s does not take the names wanted" % f)
    return out


def _names_of(tree, module):
    """The names a module of this package is imported under."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            out |= {a.asname or a.name for a in n.names if a.name.split(".")[-1] == module}
    return out


def problems(name, text):
    """Every breach of rules 1 to 6 in one module's source."""
    out = ["names %s" % n for n in NAMES + SECRET_PLACES if n in text]
    tree = ast.parse(text)
    out += _profile_problems(name, tree)
    if name.startswith("telemetry") or name in STREAM_FILES:
        for n in ast.walk(tree):
            mods = [a.name for a in n.names] if isinstance(n, ast.Import) else (
                [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else [])
            out += ["imports %s: line %d" % (m, n.lineno) for m in mods if m.split(".")[0] in NETWORK]
    if name.startswith("telemetry"):
        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = n.args
                for p in a.posonlyargs + a.args + a.kwonlyargs:
                    if p.arg in FORBIDDEN_PARAMS:
                        out.append("takes a parameter %s: line %d" % (p.arg, n.lineno))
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

    def test_a_network_import_a_steering_parameter_and_the_passphrases_place(self):
        self.assertTrue(problems(HOME, "import socket\n" + HOME_TEXT))
        self.assertTrue(problems("readouts.py", "def f():\n    from http.client import HTTPConnection\n"))
        self.assertTrue(problems("sources.py", "import urllib.request\n"))
        self.assertEqual(problems("service.py", "import socket\n"), [], "the dashboard's own server")
        self.assertTrue(problems("telemetry_facts.py", "def facts(log_file, *, host=None):\n    pass\n"))
        self.assertTrue(problems("telemetry_auth.py", "ATTR = 'GameTelemetryPassphrase'\n"))
        self.assertTrue(problems("service.py", "CVAR = 'server.game.telemetry.passphrase'\n"))

    def test_a_second_reader_of_the_games_settings_file(self):
        """Rule 6. The first two are the readers review T1057 found, as they were."""
        for name, src in (
                ("sysstats.py", "from . import frames, winutil\ndef read_settings(live):\n"
                                "    with winutil.open_shared(live.joinpath('user', 'attributes.xml')) as f:\n        return f.read()\n"),
                ("frames.py", "ATTRIBUTES = ('user', 'client', '0', 'Profiles', 'default', 'attributes.xml')\n"),
                ("service.py", "P = 'user/client/0/Profiles/default/Attributes.XML'\n"),
                ("sources.py", "P = b'default\\\\attributes.xml'\n"),
                ("board.py", "def f(n):\n    return f'{n}/attributes.xml'\n"),
                ("sysstats.py", "from . import telemetry_auth\nwhere = telemetry_auth.PROFILE\n"),
                ("sysstats.py", "from . import telemetry_auth as ta\nx = ta._read('a', 9)\n"),
                ("sources.py", "def _ta():\n    from scdash import telemetry_auth\n    return telemetry_auth\nx = _ta().PROFILE\n"),
                ("sources.py", "from scdash.telemetry_auth import PROFILE\n"),
                ("sources.py", "from scdash.telemetry_auth import *\n")):
            self.assertTrue(_profile_problems(name, ast.parse(src)), src)
        for name, src in (
                ("frames.py", '"""Reads attributes.xml through telemetry_auth."""\n'),
                ("sysstats.py", "from . import telemetry_auth\na = telemetry_auth.read_profile('x', ('Width',))\n")):
            self.assertEqual(problems(name, src), [], src)

    def test_the_one_reader_of_the_settings_file_takes_names_and_builds_no_tree(self):
        auth = (DASH / "scdash" / AUTH).read_text(encoding="utf-8")
        self.assertEqual(problems(AUTH, auth), [])
        for old, new in (("from xml.parsers import expat\n", "from xml.parsers import expat\nimport xml.etree.ElementTree as ET\n"),
                         ("def read_profile(live_dir, names=(), prefixes=()):", "def read_profile(live_dir):"),
                         ("def _bool(text):", "def everything(live):\n    return _read(live.joinpath(*PROFILE), 9)\n\n\ndef _bool(text):"),
                         ("def _bool(text):", "def again(text):\n    return expat.ParserCreate()\n\n\ndef _bool(text):")):
            self.assertEqual(auth.count(old), 1, old)
            self.assertTrue(problems(AUTH, auth.replace(old, new)), new)

    def test_the_old_readers_modules_are_gone(self):
        for gone in ("telemetry.py", "telemetry_h2.py", "telemetry_proto.py"):
            self.assertFalse((DASH / "scdash" / gone).exists(), gone)

    def test_the_one_start_stays_in_spawn(self):
        self.assertEqual(problems(HOME, HOME_TEXT), [])
        moved = HOME_TEXT + "\n\ndef again(self):\n    return self._popen(['x'])\n"
        self.assertTrue(problems(HOME, moved))
        shell = HOME_TEXT.replace("creationflags=flags)", "creationflags=flags, shell=False)")
        self.assertNotEqual(shell, HOME_TEXT)
        self.assertTrue(problems(HOME, shell))


if __name__ == "__main__":
    unittest.main()
