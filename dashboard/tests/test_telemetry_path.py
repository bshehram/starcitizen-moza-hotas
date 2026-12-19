"""One request path, forever (stage 6). The game's program file names 12 other
local gRPC paths besides the stream (an editor query engine and a bridge with pause and resume
commands) and 5.0 test builds add methods that make the game act; the dashboard must never be
able to call any of them.

The guarantee is structural, and this file tests each layer:

1. **The choke point** (runtime): every byte the client sends passes `GrpcStream._write()`,
   which refuses any HEADERS frame but the one built at import from STREAM_PATH, any second
   request, and any frame type the client has no reason to send. The socket is private.
2. **The source** (static, every non-test file under dashboard/): no gRPC path but STREAM_PATH,
   no other service or method name, only telemetry.py imports the client, no function in the
   telemetry files takes a path, host, method or endpoint, the client has one socket write and
   one connect, and nothing reaches into the private socket.
3. **The wire** (runtime): every path any fake server in the run was asked for.
4. **The passphrase** (5.0 builds, plan T981 stage A2; `BearerTest`): a bearer adds one field
   after today's block, the check compares the whole frame with a literal of its own, no
   other frame can carry the text, only valid texts are taken, and a text shaped like a
   second header block is still one value: one request, one path.

Each of the three mutations the stage 6 review got past the first version is tested: a path
parameter named `endpoint`, a second module sending its own HEADERS on the stream's socket, and
a fallback path built by string concatenation and sent after a few trailers-only answers.
"""
import ast
import inspect
import re
import socket
import time
import unittest

import scdash_testlib as lib
import test_telemetry_fake as fake

from scdash import telemetry as tm
from scdash import telemetry_h2 as h2
from scdash import telemetry_proto as proto

DASH = lib.DASHBOARD
TELEMETRY = sorted((DASH / "scdash").glob("telemetry*.py"))
GRPC_PATH = re.compile(r"(?<![/\w:])/[A-Za-z_][\w.]*\.[A-Za-z_]\w*/\w+")   # not inside a //URL
OTHER_NAMES = ("TriggerGameAction", "ListTriggerableActions", "TriggerableAction",
               "VqlEngineService", "MightyBridgeService", "MightyStream")
FORBIDDEN_PARAMS = {"path", "host", "hostname", "address", "addr", "method", "rpc", "url", "uri",
                    "authority", "service", "endpoint", "target", "request_path", "headers",
                    "header_block", "block"}
OTHER_PATH = "/sc.game.telemetry.v1.GameTelemetryService/" + "Trigger" + "GameAction"


def scope():
    """Every non-test file under dashboard/ that could hold code: Python, the page's script and
    markup. tests/ is the fake server's side and data/ is the user's (git-ignored)."""
    for p in sorted(DASH.rglob("*")):
        rel = p.relative_to(DASH)
        if not p.is_file() or rel.parts[0] in ("tests", "data") or "__pycache__" in rel.parts:
            continue
        if p.suffix in (".py", ".js", ".html", ".htm", ".mjs"):
            yield p


def py_strings(text):
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


# --------------------------------------------------------------------------- the checkers

def foreign_paths(text, suffix=".py"):
    """gRPC-shaped paths other than STREAM_PATH, and other service or method names. For
    Python, in string literals (what code can send); for the page, anywhere in the text."""
    strings = list(py_strings(text)) if suffix == ".py" else [text]
    bad = []
    for s in strings:
        bad += [m for m in GRPC_PATH.findall(s) if m != h2.STREAM_PATH]
        bad += [n for n in OTHER_NAMES if n in s]
    return bad


def forbidden_params(text):
    bad = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = node.args
            names = {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}
            names |= {x.arg for x in (a.vararg, a.kwarg) if x}
            bad += sorted(names & FORBIDDEN_PARAMS)
    return bad


def imports_client(text):
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import) and any("telemetry_h2" in a.name for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom):
            if "telemetry_h2" in (node.module or "") or any(a.name == "telemetry_h2" for a in node.names):
                return True
    return False


def reaches_private_socket(text):
    return "GrpcStream__" in text or re.search(r"\.__sock\b", text) is not None


INTERNAL_ATTRS = {"h2", "_stream", "_connecting", "__closure__", "cell_contents"}
INTROSPECTION = {"vars", "setattr", "getattr", "delattr"}
# The one telemetry module a file may import and still call getattr() and its kin: telemetry_facts
# (plan T981 stage A7) reads files only and holds no reader, stream or socket, and scdash.py, which
# reads its arguments with getattr(), imports it for the `telemetry-facts` command. That one name,
# as the last part of a module path, and no other (`ImportExemption` below).
FACTS_ONLY = "telemetry_facts"


def counts_as_telemetry(name):
    """Does an imported name make its file a telemetry user, for `touches_telemetry_internals`? Every
    name holding "telemetry" but FACTS_ONLY itself (`telemetry_facts`, `scdash.telemetry_facts`)."""
    return "telemetry" in name and name.rsplit(".", 1)[-1] != FACTS_ONLY


def touches_telemetry_internals(text):
    """What a file outside telemetry*.py must not do (the two routes the second review found):
    reach `.h2`, `._stream`, `._connecting` or the mangled socket name of anything; and, in a
    file that imports a telemetry module, use vars(), setattr(), getattr(), delattr() or
    `__dict__` at all (strict on purpose: such a file has no reason to)."""
    tree = ast.parse(text)
    uses = any((isinstance(n, ast.Import) and any(counts_as_telemetry(a.name) for a in n.names))
               or (isinstance(n, ast.ImportFrom) and (counts_as_telemetry(n.module or "")
                                                      or any(counts_as_telemetry(a.name) for a in n.names)))
               for n in ast.walk(tree))
    hits = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute):
            if n.attr in INTERNAL_ATTRS or "GrpcStream__" in n.attr or n.attr.endswith("__sock"):
                hits.append("." + n.attr)
            elif uses and n.attr == "__dict__":
                hits.append(".__dict__")
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            if "GrpcStream__" in n.value or "__sock" in n.value:
                hits.append(repr(n.value))
        elif uses and isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in INTROSPECTION:
            hits.append(n.func.id + "(")
    return hits


def socket_calls(text):
    """(socket writes, socket connects) in a source: sendall/send/sendto calls, and connect
    calls with an address argument (GrpcStream's own .connect() takes none)."""
    writes = connects = 0
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            if n.func.attr in ("sendall", "send", "sendto", "sendmsg", "write") and "sock" in ast.unparse(n.func.value):
                writes += 1
            if n.func.attr in ("connect", "connect_ex", "create_connection") and (n.args or n.keywords):
                connects += 1
    return writes, connects


def bad_paths(paths):
    return sorted({p for p in paths if p != h2.STREAM_PATH})


# --------------------------------------------------------------------------- the source

class SourceTest(unittest.TestCase):
    def test_the_constant(self):
        self.assertEqual(h2.STREAM_PATH, "/%s/%s" % (proto.SERVICE, proto.METHOD))
        self.assertEqual(h2.STREAM_PATH, "/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream")
        self.assertIs(tm.STREAM_PATH, h2.STREAM_PATH)
        self.assertEqual(h2.LOOPBACK, "127.0.0.1")
        self.assertEqual(h2.path_in_block(h2._PATH_BLOCK + h2._TAIL_BLOCK), h2.STREAM_PATH)

    def test_no_other_path_or_name_anywhere_in_the_dashboard(self):
        files = list(scope())
        self.assertTrue(any(p.name == "telemetry_h2.py" for p in files))
        literal = 0
        for p in files:
            text = p.read_text(encoding="utf-8")
            self.assertEqual(foreign_paths(text, p.suffix), [], p.relative_to(DASH))
            if p.suffix == ".py":
                literal += sum(s == h2.STREAM_PATH for s in py_strings(text))
            elif h2.STREAM_PATH in text:
                literal += 1
        self.assertEqual(literal, 1, "STREAM_PATH must be written out exactly once, in telemetry_h2.py")

    def test_only_telemetry_py_imports_the_client(self):
        for p in scope():
            if p.suffix == ".py" and p.name != "telemetry.py":
                self.assertFalse(imports_client(p.read_text(encoding="utf-8")), p.relative_to(DASH))

    def test_nothing_reaches_into_the_private_socket(self):
        for p in scope():
            if p.name != "telemetry_h2.py":
                self.assertFalse(reaches_private_socket(p.read_text(encoding="utf-8")), p.relative_to(DASH))

    def test_nothing_outside_telemetry_touches_its_internals(self):
        for p in scope():
            if p.suffix == ".py" and not p.name.startswith("telemetry"):
                self.assertEqual(touches_telemetry_internals(p.read_text(encoding="utf-8")), [],
                                 p.relative_to(DASH))

    def test_the_checks_literal_is_the_stream_path(self):
        # _check_outgoing holds the allowed block as a literal of its own (route B); it must
        # name exactly STREAM_PATH, so changing one without the other fails here.
        tree = ast.parse((DASH / "scdash" / "telemetry_h2.py").read_text(encoding="utf-8"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_check_outgoing")
        paths = [c.value for c in ast.walk(fn) if isinstance(c, ast.Constant)
                 and isinstance(c.value, bytes) and b"/sc." in c.value]
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0][4:].decode("ascii"), h2.STREAM_PATH)
        self.assertEqual(paths[0][3], len(h2.STREAM_PATH))
        self.assertTrue(h2.request_headers(4321).startswith(paths[0]))
        self.assertNotIn("STREAM_PATH", ast.unparse(fn))
        self.assertNotIn("_PATH_BLOCK", ast.unparse(fn))
        self.assertNotIn("_TAIL_BLOCK", ast.unparse(fn))

    def test_no_telemetry_function_takes_a_path_host_or_method(self):
        for p in TELEMETRY:
            self.assertEqual(forbidden_params(p.read_text(encoding="utf-8")), [], p.name)
        self.assertEqual(list(inspect.signature(h2.request_headers).parameters), ["port"])

    def test_one_socket_write_and_one_connect(self):
        for p in TELEMETRY:
            writes, connects = socket_calls(p.read_text(encoding="utf-8"))
            if p.name == "telemetry_h2.py":
                self.assertEqual((writes, connects), (1, 1), "one write, in _write; one connect")
            else:
                self.assertEqual((writes, connects), (0, 0), p.name)
        # Read from the file, not the live class: the test helpers wrap connect() with a guard.
        tree = ast.parse((DASH / "scdash" / "telemetry_h2.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "GrpcStream")
        methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
        self.assertIn("_check_outgoing", ast.unparse(methods["_write"]))
        target = next(n for n in ast.walk(methods["connect"]) if isinstance(n, ast.Call)
                      and isinstance(n.func, ast.Attribute) and n.func.attr == "connect" and n.args)
        self.assertEqual(ast.unparse(target.args[0].elts[0]), "LOOPBACK")
        sends = [n for n in ast.walk(cls) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "sendall"]
        self.assertEqual(len(sends), 1)
        self.assertTrue(any(s is sends[0] for s in ast.walk(methods["_write"])))


class ImportExemption(unittest.TestCase):
    """The exemption for telemetry_facts covers that one module and nothing else (plan T981 A7)."""

    CALLS = "getattr(a, 'b')\nsetattr(a, 'b', 1)\nvars(a)\n"

    def test_the_facts_module_alone_is_let_through(self):
        for imp in ("from scdash import telemetry_facts", "import scdash.telemetry_facts as tf",
                    "from scdash.telemetry_facts import facts", "from . import telemetry_facts",
                    "import telemetry_facts"):
            self.assertEqual(touches_telemetry_internals(imp + "\n" + self.CALLS), [], imp)

    def test_every_other_telemetry_module_still_fails(self):
        stems = [p.stem for p in TELEMETRY if p.stem != FACTS_ONLY]
        self.assertIn("telemetry", stems)
        self.assertIn("telemetry_auth", stems)
        names = stems + ["telemetry_facts2", "my_telemetry_facts", "telemetry_facts_x"]
        for stem in names:
            for imp in ("from scdash import %s" % stem, "import scdash.%s as m" % stem,
                        "from scdash.%s import x" % stem, "from scdash import telemetry_facts, %s" % stem,
                        "from scdash.telemetry_facts import %s" % stem):
                self.assertEqual(touches_telemetry_internals(imp + "\n" + self.CALLS),
                                 ["getattr(", "setattr(", "vars("], imp)

    def test_internals_are_still_refused_with_the_facts_module(self):
        text = "from scdash import telemetry_facts\nx = r._stream\ny = r.h2\n"
        self.assertEqual(sorted(touches_telemetry_internals(text)), ["._stream", ".h2"])

    def test_scdash_py_imports_it_and_passes(self):
        text = (DASH / "scdash.py").read_text(encoding="utf-8")
        self.assertIn("telemetry_facts", text)
        self.assertIn("getattr(", text)
        self.assertEqual(touches_telemetry_internals(text), [])


class MutationTest(unittest.TestCase):
    """The three mutations that got past the first version, each caught."""

    def setUp(self):
        self.h2_text = (DASH / "scdash" / "telemetry_h2.py").read_text(encoding="utf-8")

    def test_a_path_parameter_named_endpoint(self):
        mutated = self.h2_text + "\n\ndef call_other(port, endpoint):\n    return endpoint\n"
        self.assertEqual(forbidden_params(mutated), ["endpoint"])

    def test_a_second_module_sending_its_own_headers(self):
        # Statically: the import and the reach into the socket are both flagged ...
        other = ("from scdash import telemetry_h2 as h2\n"
                 "def go(stream, block):\n"
                 "    stream._GrpcStream__sock.sendall(h2.frame(h2.HEADERS, 4, 3, block))\n")
        self.assertTrue(imports_client(other))
        self.assertTrue(reaches_private_socket(other))
        self.assertTrue(imports_client("from .telemetry_h2 import GrpcStream\n"))
        # ... and at run time there is no `sock` to use, and _write refuses the frame.
        with fake.FakeServer([fake.snapshot(fake.make_schema())], record_global=False) as srv:
            s = h2.GrpcStream(srv.port, read_timeout=0.2)
            try:
                self.assertFalse(hasattr(s, "sock"))
                block = h2.request_headers(srv.port).replace(
                    h2.STREAM_PATH.encode(), OTHER_PATH.encode()[:len(h2.STREAM_PATH)])
                for bad in (h2.frame(h2.HEADERS, h2.F_END_HEADERS, 3, block),
                            h2.frame(h2.HEADERS, h2.F_END_HEADERS, 1, h2.request_headers(srv.port)),
                            h2.frame(h2.DATA, h2.F_END_STREAM, 1, b"\0\0\0\0\0"),
                            h2.frame(h2.RST_STREAM, 0, 1, b"\0\0\0\0"),
                            h2.frame(h2.PING, 0, 0, b"\0" * 8),
                            h2.frame(h2.GOAWAY, 0, 0, b"\0" * 8)):
                    with self.assertRaises(h2.SendRefused):
                        s._write(bad)
            finally:
                s.close()
            time.sleep(0.2)
        self.assertEqual(srv.paths, [h2.STREAM_PATH])

    def test_route_a_vars_of_the_readers_stream(self):
        # Another module digs the socket out of the open stream and sends its own request. In
        # Python nothing stops code in the same process at run time; the scan makes it loud.
        for other in (
                "from scdash import telemetry as tm\n"
                "def go(reader, block):\n"
                "    vars(reader._stream)['_Grpc' + 'Stream__sock'].sendall(block)\n",
                "import scdash.telemetry\n"
                "def go(reader):\n"
                "    s = getattr(reader, '_str' + 'eam')\n",
                "from scdash.telemetry import TelemetryReader\n"
                "def go(reader):\n"
                "    return reader.__dict__\n",
                "def go(reader):\n"
                "    return reader._connecting\n"):
            self.assertTrue(touches_telemetry_internals(other), other)

    def test_route_b_rebinding_the_path_constants(self):
        # Another module rebinds the module's constants together: the check's own literal
        # still refuses, and nothing reaches the server.
        mighty = "/sc.game.editor.mightybridge.v1." + "MightyBridgeService/" + "MightyStream"
        other = ("from scdash import telemetry as tm\n"
                 "def go(p):\n"
                 "    tm.h2.STREAM_PATH = p\n"
                 "    setattr(tm.h2, '_PATH_BLOCK', b'')\n")
        self.assertTrue(touches_telemetry_internals(other))
        saved = (h2.STREAM_PATH, h2._PATH_BLOCK, h2._TAIL_BLOCK)
        with fake.FakeServer([fake.snapshot(fake.make_schema())], record_global=False) as srv:
            try:
                tm.h2.STREAM_PATH = mighty
                tm.h2._PATH_BLOCK = bytes([0x83, 0x86]) + h2.hpack_int(4, 4, 0) + h2.hpack_str(mighty)
                with self.assertRaises(h2.SendRefused):
                    h2.GrpcStream(srv.port)
                tm.h2._TAIL_BLOCK = b""
                with self.assertRaises(h2.SendRefused):
                    h2.GrpcStream(srv.port)
            finally:
                h2.STREAM_PATH, h2._PATH_BLOCK, h2._TAIL_BLOCK = saved
            time.sleep(0.2)
        self.assertEqual(srv.paths, [])

    def test_a_concatenated_fallback_path_cannot_be_sent(self):
        schema = fake.make_schema()
        # The mutation's way in: whatever builds the request now builds another path.
        real_headers, real_path = h2.request_headers, h2.STREAM_PATH
        with fake.FakeServer([fake.snapshot(schema)], record_global=False) as srv:
            try:
                h2.request_headers = lambda port: (h2._PATH_BLOCK.replace(real_path.encode(), b"")[:-1]
                                                   + h2.hpack_str(OTHER_PATH) + h2._authority(port)
                                                   + h2._TAIL_BLOCK)
                with self.assertRaises(h2.SendRefused):
                    h2.GrpcStream(srv.port)
            finally:
                h2.request_headers = real_headers
            try:
                h2.STREAM_PATH = OTHER_PATH          # the constant alone rebound at run time:
                s = h2.GrpcStream(srv.port)          # no effect, the real path is still sent
                s.close()
            finally:
                h2.STREAM_PATH = real_path
            deadline = time.monotonic() + 3
            while not srv.paths and time.monotonic() < deadline:
                time.sleep(0.02)
        self.assertEqual(srv.paths, [real_path])
        # And through the reader, after three trailers-only answers, still only the stream.
        with fake.FakeServer([fake.snapshot(schema)],
                             modes=("trailers", "trailers", "trailers", "normal")) as srv:
            r = tm.TelemetryReader(schema=schema, port=srv.port, read_timeout=0.2,
                                   retry_steps=((None, 0.1),))
            r.start()
            try:
                deadline = time.monotonic() + 6
                while r.latest()[0] is None and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertIsNotNone(r.latest()[0])
            finally:
                r.stop()
                r.join(3)
        self.assertGreaterEqual(len(srv.paths), 4)
        self.assertEqual(bad_paths(srv.paths), [])


# --------------------------------------------------------------------------- the wire

class WireTest(unittest.TestCase):
    def test_what_the_client_sends(self):
        schema = fake.make_schema(other_methods=True)
        with fake.FakeServer([fake.snapshot(schema)]) as srv:
            s = h2.GrpcStream(srv.port, read_timeout=0.2)
            try:
                got = []
                for _ in range(50):
                    got += s.poll()
                    if got:
                        break
                self.assertTrue(got)
            finally:
                s.close()
        self.assertEqual(srv.paths, [h2.STREAM_PATH])
        sent = [(t, sid) for _, t, _, sid in srv.client_frames]
        self.assertEqual([t for t, _ in sent].count(h2.HEADERS), 1)
        self.assertLessEqual({sid for _, sid in sent}, {0, 1})
        self.assertLessEqual({t for t, _ in sent}, {h2.SETTINGS, h2.WINDOW_UPDATE, h2.HEADERS,
                                                    h2.DATA, h2.PING})

    def test_the_checker_catches_another_path(self):
        # Proves the recording works: a hand-made request for an action method is recorded
        # (by a server kept out of the run-wide list) and the check flags it.
        with fake.FakeServer([b""], record_global=False) as srv:
            block = (bytes([0x83, 0x86]) + h2.hpack_int(4, 4, 0) + h2.hpack_str(OTHER_PATH)
                     + h2.hpack_int(1, 4, 0) + h2.hpack_str("127.0.0.1:%d" % srv.port))
            c = socket.create_connection(("127.0.0.1", srv.port), timeout=2)
            try:
                c.sendall(h2.PREFACE + h2.frame(h2.SETTINGS, 0, 0)
                          + h2.frame(h2.HEADERS, h2.F_END_HEADERS, 1, block)
                          + h2.frame(h2.DATA, h2.F_END_STREAM, 1, b"\0\0\0\0\0"))
                for _ in range(100):
                    if srv.paths:
                        break
                    c.settimeout(0.02)
                    try:
                        c.recv(100)
                    except OSError:
                        pass
            finally:
                c.close()
        self.assertEqual(bad_paths(srv.paths), [OTHER_PATH])
        self.assertNotIn(OTHER_PATH, fake.PATHS_SEEN)


# --------------------------------------------------------------------------- the passphrase

def todays_block(port):
    """The request's header block as it was before the passphrase, written out."""
    auth = b"127.0.0.1:%d" % port
    return (b"\x83\x86\x04\x3a/sc.game.telemetry.v1.GameTelemetryService/TelemetryStream"
            + b"\x01" + bytes([len(auth)]) + auth
            + b"\x0f\x10\x10application/grpc\x00\x02te\x08trailers"
            + b"\x00\x14grpc-accept-encoding\x08identity"
            + b"\x00\x0auser-agent\x10scdash-telemetry")


def first_messages(port, bearer=None, n=1):
    s = h2.GrpcStream(port, read_timeout=0.1, bearer=bearer)
    got = []
    try:
        for _ in range(50):
            got += s.poll()
            if len(got) >= n:
                break
    finally:
        s.close()
    return got


class BearerTest(unittest.TestCase):
    """Plan T981 stage A2: the passphrase rides in the one HEADERS frame, after today's block,
    and nowhere else (R1, R2, R4, R7)."""

    def test_without_a_bearer_the_bytes_are_todays(self):
        with fake.FakeServer([b"hello"], record_global=False) as srv:
            self.assertTrue(first_messages(srv.port))
            self.assertTrue(first_messages(srv.port, bearer=None))
        self.assertEqual(srv.header_blocks, [todays_block(srv.port)] * 2)
        self.assertEqual(srv.auth_fields, [0, 0])

    def test_the_two_examples(self):
        long = ("canary-walnut-harbor-" * 7)[:128]
        for text, field in (("ab-cd", bytes.fromhex("1f 08 0c 42 65 61 72 65 72 20 61 62 2d 63 64")),
                            (long, b"\x1f\x08\x7f\x08Bearer " + long.encode("ascii"))):
            with self.subTest(length=len(text)):
                self.assertEqual(h2._bearer_field(text), field)
                with fake.FakeServer([b"hello"], passphrase=text, record_global=False) as srv:
                    self.assertTrue(first_messages(srv.port, fake.Bearer(text)))
                self.assertEqual(srv.header_blocks, [todays_block(srv.port) + field])
                self.assertEqual((srv.auth_fields, srv.bearers, srv.refused), ([1], [text], 0))

    def test_only_valid_texts_are_taken(self):
        class Raises:
            def reveal(self):
                raise RuntimeError(fake.CANARY)
        bad = ("", "x" * 129, " canary-walnut", "canary-walnut ", "canary\twalnut", "canary\rwalnut",
               "canary\nwalnut", "caf\u00e9-walnut", "canary\x7fwalnut", "canary\x00walnut",
               b"canary-walnut", None, 12345)
        with fake.FakeServer([b"hello"], record_global=False) as srv:
            for bearer in [fake.Bearer(t) for t in bad] + [fake.CANARY, Raises()]:
                with self.subTest(bearer=repr(getattr(bearer, "_text", bearer))[:12]):
                    with self.assertRaises(ValueError) as cm:
                        h2.GrpcStream(srv.port, bearer=bearer)
                    e = cm.exception
                    self.assertEqual((type(e), e.args), (ValueError, ("bad passphrase",)))
                    self.assertIsNone(e.__context__)
                    self.assertIsNone(e.__cause__)
                    for t in ("canary", "walnut", "x" * 20):
                        self.assertNotIn(t, fake.anywhere(e))
            time.sleep(0.3)
        self.assertEqual(srv.connections, 0)
        for good in ("x", "~", "walnut harbor", "x" * 128, "!" + " " * 126 + "!"):
            s = h2.GrpcStream(fake.free_port(), connect=False, bearer=fake.Bearer(good))
            self.assertNotIn(good if len(good) > 2 else "walnut", repr(s))
            s.close()

    def test_the_bearers_bytes_go_in_the_one_headers_frame_only(self):
        text = fake.CANARY
        field = h2._bearer_field(text)
        value = ("Bearer " + text).encode("ascii")
        with fake.FakeServer([b"hello"], passphrase=text, record_global=False) as srv:
            s = h2.GrpcStream(srv.port, read_timeout=0.1, bearer=fake.Bearer(text))
            try:
                got = []
                for _ in range(50):
                    got += s.poll()
                    if got:
                        break
                self.assertTrue(got)
                for bad in (h2.frame(h2.HEADERS, h2.F_END_HEADERS, 1, todays_block(srv.port) + field),
                            h2.frame(h2.HEADERS, h2.F_END_HEADERS, 3, todays_block(srv.port) + field),
                            h2.frame(h2.HEADERS, h2.F_END_HEADERS, 3, field),
                            h2.frame(h2.CONTINUATION, h2.F_END_HEADERS, 1, field),
                            h2.frame(h2.DATA, 0, 1, b"\0" + len(value).to_bytes(4, "big") + value),
                            h2.frame(h2.DATA, h2.F_END_STREAM, 1, value),
                            h2.frame(h2.SETTINGS, 0, 0, value[:24]),
                            h2.frame(h2.WINDOW_UPDATE, 0, 1, text.encode()[:4]),
                            h2.frame(h2.WINDOW_UPDATE, 0, 0, text.encode()[-4:]),
                            h2.frame(h2.PING, h2.F_ACK, 0, text.encode()[:8]),
                            h2.frame(h2.PING, h2.F_ACK, 0, value[:8]),
                            h2.frame(h2.PING, 0, 0, text.encode()[:8]),
                            h2.frame(h2.RST_STREAM, 0, 1, text.encode()[:4]),
                            h2.frame(h2.GOAWAY, 0, 0, b"\0" * 8 + value)):
                    with self.assertRaises(h2.SendRefused):
                        s._write(bad)
            finally:
                s.close()
            time.sleep(0.2)
        self.assertEqual((srv.paths, srv.auth_fields), ([h2.STREAM_PATH], [1]))
        # Before the request: a stream with a bearer may not send today's block alone, one
        # without may not add a field, and one with a bearer may not send another's.
        start = h2.PREFACE + h2.frame(h2.SETTINGS, 0, 0, h2._SETTINGS)
        for bearer, block in ((fake.Bearer(text), todays_block(4321)),
                              (None, todays_block(4321) + field),
                              (fake.Bearer(text), todays_block(4321) + h2._bearer_field(text + "-x"))):
            s = h2.GrpcStream(4321, connect=False, bearer=bearer)
            try:
                with self.assertRaises(h2.SendRefused):
                    s._write(start + h2.frame(h2.HEADERS, h2.F_END_HEADERS, 1, block))
            finally:
                s.close()

    def test_real_answers_still_pass_the_check(self):
        # A ping's echo and the window updates the reader sends as it reads are still let out.
        with fake.FakeServer([b""], modes=("pingflood",), record_global=False) as srv:
            s = h2.GrpcStream(srv.port, read_timeout=0.1, bearer=fake.Bearer(fake.CANARY))
            with self.assertRaises(h2.ProtocolError) as cm:
                for _ in range(50):
                    s.poll()
            s.close()
            time.sleep(0.2)
        self.assertEqual(cm.exception.reason, "flood")
        self.assertGreaterEqual(sum(1 for _, t, f, _ in srv.client_frames if t == h2.PING and f == h2.F_ACK), 5)
        big = b"x" * 30000
        with fake.FakeServer([big], rate=10.0, record_global=False) as srv:
            got = first_messages(srv.port, fake.Bearer(fake.CANARY), n=8)
            time.sleep(0.2)
        self.assertEqual(len(got), 8)
        self.assertGreaterEqual(sum(1 for _, t, _, _ in srv.client_frames if t == h2.WINDOW_UPDATE), 3)

    def test_a_bearer_made_of_a_second_header_block(self):
        # The attack: a text whose bytes read as a second :path field were the value to end
        # early. Its length prefix keeps it one value: still one request, one path.
        second = bytes([0x44]) + h2.hpack_str(OTHER_PATH)   # literal, incremental, :path
        self.assertTrue(all(0x20 <= b <= 0x7E for b in second))
        text = second.decode("ascii")
        with fake.FakeServer([b"hello"], passphrase=text, record_global=False) as srv:
            self.assertTrue(first_messages(srv.port, fake.Bearer(text)))
            time.sleep(0.1)
        self.assertEqual((srv.paths, srv.auth_fields, srv.bearers), ([h2.STREAM_PATH], [1], [text]))
        self.assertNotIn(OTHER_PATH, fake.PATHS_SEEN)
        # A whole second request block as text is not a passphrase at all.
        with self.assertRaises(ValueError):
            h2.GrpcStream(4321, connect=False,
                          bearer=fake.Bearer(h2.request_headers(4321).decode("latin-1")))

    def test_the_check_builds_its_own_field(self):
        tree = ast.parse((DASH / "scdash" / "telemetry_h2.py").read_text(encoding="utf-8"))
        fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_check_outgoing")
        for name in ("_bearer_field", "hpack_", "request_headers", "_passphrase_ok", "MAX_PASSPHRASE"):
            self.assertNotIn(name, ast.unparse(fn))
        # Rebinding the builder at run time to send another text: the check refuses.
        real = h2._bearer_field
        with fake.FakeServer([b"hello"], record_global=False) as srv:
            try:
                h2._bearer_field = lambda text: real(text + "-x")
                with self.assertRaises(h2.SendRefused):
                    h2.GrpcStream(srv.port, bearer=fake.Bearer(fake.CANARY))
            finally:
                h2._bearer_field = real
            time.sleep(0.2)
        self.assertEqual(srv.paths, [])


class RunWideTest(unittest.TestCase):
    def test_every_path_any_fake_server_saw(self):
        # Runs after test_telemetry.py in a full discovery run (alphabetical order), so it
        # covers every connection the reader made in this run.
        with fake.FakeServer([fake.snapshot(fake.make_schema())]) as srv:
            r = tm.TelemetryReader(schema=fake.make_schema(), port=srv.port, read_timeout=0.2)
            r.start()
            try:
                for _ in range(250):
                    if r.latest()[0] is not None:
                        break
                    time.sleep(0.02)
            finally:
                r.stop()
                r.join(3)
        self.assertTrue(fake.PATHS_SEEN)
        self.assertEqual(bad_paths(fake.PATHS_SEEN), [])


if __name__ == "__main__":
    unittest.main()
