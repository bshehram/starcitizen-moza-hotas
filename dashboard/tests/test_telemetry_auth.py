"""The game's telemetry switches, read from its files (plan T981 stage A1): `read_switches` over invented
files in a temporary folder, with nothing of the passphrase that stands beside them (R-P7). No test reads
the real profile, and every passphrase here is invented (`CANARY`, `OTHER`).

Run: `python -m unittest discover -s dashboard/tests -p "test_telemetry_auth.py"`.
"""
import ast
import builtins
import io
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import canaries
import scdash_testlib as lib

from scdash import telemetry_auth as ta
from scdash import winutil

CANARY = "canary-walnut-harbor"
OTHER = "pilot-vanguard-missile"
PASS_ATTR, PASS_CVAR = "GameTelemetryPassphrase", "server.game.telemetry.passphrase"     # what the module never names
REAL_OPEN_SHARED = winutil.open_shared
NOTHING = {"profile": None, "user.cfg": None}
WORDS = ("walnut", "vanguard")                                   # of CANARY and of OTHER


def on(text="canary-walnut-harbor"):
    """A profile's lines: a passphrase, and Game Telemetry on."""
    return [(PASS_ATTR, text), ("GameTelemetryEnabled", "1")]


def off(text="pilot-vanguard-missile"):
    return [(PASS_ATTR, text), ("GameTelemetryEnabled", "0")]


# An invented profile in the game's shape (`<Attributes Version="35">`, one `<Attr name value/>` a line).
FILLER = [("Setting%03d" % i, str(i % 7)) for i in range(120)]


def profile_text(pairs, root="Attributes"):
    """A profile's text; each value is written as given (the caller escapes it)."""
    lines = ['<%s Version="35">' % root] + [' <Attr name="%s" value="%s"/>' % p for p in pairs]
    return "\n".join(lines + ["</%s>" % root, ""])


class Folders:
    """A LIVE folder in a temporary folder."""

    def __init__(self, d):
        self.live = d / "LIVE"
        self.live.joinpath(*ta.PROFILE[:-1]).mkdir(parents=True)
        self.profile = self.live.joinpath(*ta.PROFILE)
        self.cfg = self.live / "user.cfg"

    def put_profile(self, pairs=(), data=None, root="Attributes"):
        if data is None:
            data = profile_text(FILLER[:60] + list(pairs) + FILLER[60:], root).encode("utf-8")
        lib.write(self.profile, data)

    def put_cfg(self, text, name="user.cfg"):
        lib.write(self.live / name, text.encode("utf-8") if isinstance(text, str) else text)

    def read(self, environ=None):
        return ta.read_switches(self.live, {} if environ is None else environ)


class Case(unittest.TestCase):
    def setUp(self):
        self._td = lib.TempDir()
        self.f = Folders(self._td.__enter__())

    def tearDown(self):
        self._td.__exit__(None, None, None)


# ---------------------------------------------------------------------------- R5 R6: the profile

class Profile(Case):
    def test_missing(self):
        side = self.f.read()
        self.assertEqual((side.profile, side.enabled, side.stamp["profile"]), ("missing", None, None))

    def test_the_example_of_the_brief(self):
        self.f.put_profile([("GameTelemetryEnabled", "1"), (PASS_ATTR, CANARY)])
        os.utime(self.f.profile, ns=(1766000000000000000, 1766000000000000000))
        size = self.f.profile.stat().st_size
        side = self.f.read()
        self.assertEqual(repr(side),
                         "GameSide(enabled=True, port=None, external=None, triggers=None, debug=None, profile='read',"
                         " stamp={'profile': (1766000000000000000, %d), 'user.cfg': None})" % size)
        self.assertEqual(side._fields, ("enabled", "port", "external", "triggers", "debug", "profile", "stamp"))

    def test_300_kib_is_unreadable_and_not_read(self):
        pad = [("Pad%05d" % i, "x" * 40) for i in range(5600)]
        self.f.put_profile(on() + pad)
        size = self.f.profile.stat().st_size
        self.assertGreater(size, 300 * 1024)
        spy = Spy()
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            side = self.f.read()
        self.assertEqual((side.profile, side.enabled), ("unreadable", None))
        self.assertEqual(side.stamp["profile"][1], size, "the stamp of a refused file is kept")
        self.assertNotIn(("read", "attributes.xml"), [e[:2] for e in spy.events])
        self.assertIn(("close", "attributes.xml"), [e[:2] for e in spy.events])

    def test_256_kib_exactly_is_read(self):
        head = profile_text(on()).encode()
        tail = b"</Attributes>\n"
        body = head[:-len(tail)]
        data = body + b"<!--" + b"x" * (ta.PROFILE_CAP - len(body) - len(tail) - 8) + b"-->\n" + tail
        self.assertEqual(len(data), ta.PROFILE_CAP)
        self.f.put_profile(data=data)
        self.assertIs(self.f.read().enabled, True)
        self.f.put_profile(data=data + b"\n")
        self.assertEqual(self.f.read().profile, "unreadable")

    def test_cut_in_half(self):
        self.f.put_profile(on())
        data = self.f.profile.read_bytes()
        self.f.put_profile(data=data[:len(data) // 2])
        side = self.f.read()
        self.assertEqual((side.profile, side.enabled), ("unreadable", None))

    def test_a_doctype_or_an_entity_is_refused_before_any_parsing(self):
        doc = profile_text(on())
        cases = {
            "doctype": '<!DOCTYPE Attributes [<!ENTITY w "walnut">]>\n' + doc,
            "lower case": '<!doctype Attributes>\n' + doc,
            "entity alone": doc.replace("</Attributes>", '<!ENTITY w "walnut"></Attributes>'),
            "laughs": '<!DOCTYPE a [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>\n'
                      + doc.replace(CANARY, "&b;"),
        }
        for case, text in cases.items():
            with self.subTest(case):
                self.f.put_profile(data=text.encode("utf-8"))
                with mock.patch.object(ta.expat, "ParserCreate", side_effect=AssertionError("parsed")) as parse:
                    side = self.f.read()
                parse.assert_not_called()
                self.assertEqual((side.profile, side.enabled), ("unreadable", None))

    def test_another_encoding_cannot_hide_a_doctype(self):
        doc = '<?xml version="1.0" encoding="UTF-16"?>\n<!DOCTYPE Attributes>\n' + profile_text(
            on())
        for case, data in (("utf-16 with its mark", doc.encode("utf-16")),
                           ("utf-16 without", doc.encode("utf-16-le"))):
            with self.subTest(case):
                self.f.put_profile(data=data)
                side = self.f.read()
                self.assertEqual((side.profile, side.enabled), ("unreadable", None))

    def test_a_wrong_root_element(self):
        self.f.put_profile(on(), root="Profile")
        side = self.f.read()
        self.assertEqual((side.profile, side.enabled), ("unreadable", None))

    def test_the_attribute_twice_the_last_wins(self):
        self.f.put_profile(off() + on())
        self.assertIs(self.f.read().enabled, True)

    def test_a_value_is_what_xml_makes_of_it(self):
        self.f.put_profile([("LocalServicesAccess", "&#101;xternal&amp;")])
        self.assertIs(self.f.read().external, True)

    def test_a_byte_order_mark_and_crlf_are_read(self):
        data = b"\xef\xbb\xbf" + profile_text(on()).replace("\n", "\r\n").encode()
        self.f.put_profile(data=data)
        self.assertIs(self.f.read().enabled, True)

    def test_junk_and_an_empty_file_are_unreadable(self):
        for case, data in (("empty", b""), ("junk", bytes(range(1, 256)) * 3), ("text", b"not a profile"),
                           ("bad utf-8", profile_text(on()).encode() + b"\xff")):
            with self.subTest(case):
                self.f.put_profile(data=data)
                side = self.f.read()
                self.assertEqual((side.profile, side.enabled), ("unreadable", None))

    def test_a_folder_in_the_profile_s_place_is_unreadable(self):
        self.f.profile.mkdir()
        side = self.f.read()
        self.assertEqual((side.profile, side.enabled), ("unreadable", None))

    def test_the_stamp_follows_the_file(self):
        self.f.put_profile(on())
        os.utime(self.f.profile, ns=(1766000000000000000, 1766000000000000000))
        first = self.f.read().stamp["profile"]
        self.assertEqual(first, (1766000000000000000, self.f.profile.stat().st_size))
        self.f.put_profile(off())
        os.utime(self.f.profile, ns=(1766000000100000000, 1766000000100000000))
        self.assertNotEqual(self.f.read().stamp["profile"], first)


# ---------------------------------------------------------------------------- R5: how the files are read

class Spy:
    """Wraps `winutil.open_shared`: every open, read and close of the files, in order."""

    def __init__(self, around=None):
        self.events = []
        self.around = around

    def open_shared(self, where):
        f = REAL_OPEN_SHARED(where)
        name = Path(where).name
        self.events.append(("open", name))
        if self.around:
            self.around(Path(where))
        return _Handle(self, name, f)


class _Handle:
    def __init__(self, spy, name, f):
        self.spy, self.name, self.f = spy, name, f

    def read(self, n=-1):
        self.spy.events.append(("read", self.name, n))
        return self.f.read(n)

    def fileno(self):
        return self.f.fileno()

    def close(self):
        self.spy.events.append(("close", self.name))
        self.f.close()


class Reads(Case):
    def both(self):
        self.f.put_profile(on())
        self.f.put_cfg("%s = %s\n%s = 3000\n" % (PASS_CVAR, OTHER, ta.PORT[0]))

    def test_one_read_each_capped_and_closed_at_once(self):
        self.both()
        spy = Spy()
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            side = self.f.read()
        self.assertEqual((side.enabled, side.port), (True, 3000))
        self.assertEqual(spy.events, [
            ("open", "attributes.xml"), ("read", "attributes.xml", ta.PROFILE_CAP), ("close", "attributes.xml"),
            ("open", "user.cfg"), ("read", "user.cfg", ta.USER_CFG_CAP), ("close", "user.cfg")])
        self.assertEqual((ta.PROFILE_CAP, ta.USER_CFG_CAP), (256 * 1024, 64 * 1024))

    def test_no_other_way_of_opening_and_nothing_written(self):
        """Every file is opened through `open_shared` alone (never Python's own `open` or `os.open`), and
        nothing in the temporary folder changes."""
        self.both()
        root = self.f.live.parent
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}
        seen = []
        real_open, real_io_open, real_os_open = builtins.open, io.open, os.open

        def own(real):
            def opener(file, *args, **kwargs):
                if isinstance(file, (str, bytes, os.PathLike)) and str(root) in os.fsdecode(file):
                    seen.append(os.fsdecode(file))
                return real(file, *args, **kwargs)
            return opener

        with mock.patch.object(builtins, "open", own(real_open)), mock.patch.object(io, "open", own(real_io_open)), \
                mock.patch.object(os, "open", own(real_os_open)):
            side = self.f.read()
        self.assertEqual((side.enabled, side.port), (True, 3000))
        self.assertEqual(seen, [])
        after = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}
        self.assertEqual(after, before)

    def test_the_code_names_no_way_of_writing(self):
        tree = ast.parse(Path(ta.__file__).read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = node.func
                names.add(fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None))
        for word in ("open", "write", "write_bytes", "write_text", "replace", "rename", "unlink", "remove",
                     "mkdir", "truncate", "print", "info", "warning", "error", "debug", "exception", "log"):
            self.assertNotIn(word, names)
        self.assertIn("open_shared", names)

    def test_a_writer_s_open_handle_does_not_stop_the_read(self):
        self.f.put_profile(on())
        with open(self.f.profile, "r+b") as writer:
            side = self.f.read()
            writer.seek(0, 2)
            writer.write(b"\n")
        self.assertEqual((side.profile, side.enabled), ("read", True))

    def game_replaces(self, posix):
        """A hook for `Spy`: while our handle on the profile is open (after the open, before the read),
        another handle opens it for writing and writes, then the profile is replaced by a new one, as the
        game may replace it. `posix` False: the held file renamed aside and the new one moved in, both with
        `os.replace`, and the old one removed. `posix` True: one replace onto the held file with POSIX
        semantics (`posix_replace`). A plain `os.replace(new, held)` (MoveFileEx) fails with access denied
        while ANY handle is open on its target, one that shares delete included [seen 2026-12-18, Windows 11
        26300, NTFS], so no way of reading can allow that one."""
        new = self.f.profile.with_name("attributes.new")
        lib.write(new, profile_text(off()).encode())
        replaced = []

        def replace(held):
            if held.name != "attributes.xml":
                return
            with open(held, "r+b") as writer:         # another handle open for writing while ours is
                writer.seek(0, 2)
                writer.write(b"\n")
            if posix:
                posix_replace(new, held)
            else:
                aside = held.with_name("attributes.old")
                os.replace(held, aside)
                os.replace(new, held)
                os.remove(aside)
            replaced.append(held.name)
        return replace, replaced

    @unittest.skipUnless(sys.platform == "win32", "Windows sharing modes")
    def test_the_game_can_replace_the_profile_while_it_is_held(self):
        """The replace succeeds while our handle is open, our read gets the file it opened, and the next
        read the new one."""
        for posix in (False, True):
            with self.subTest(posix=posix):
                self.f.put_profile(on())
                replace, replaced = self.game_replaces(posix)
                with mock.patch.object(ta.winutil, "open_shared", Spy(around=replace).open_shared):
                    side = self.f.read()
                self.assertEqual(replaced, ["attributes.xml"])
                self.assertIs(side.enabled, True)
                self.assertIs(self.f.read().enabled, False)

    @unittest.skipUnless(sys.platform == "win32", "Windows sharing modes")
    def test_the_hook_catches_a_handle_that_does_not_share_delete(self):
        """The check above can fail: with the profile opened by Python's own `open` (which shares read and
        write, not delete) in `open_shared`'s place, neither replace succeeds while it is held."""
        def python_open(where):
            f = builtins.open(where, "rb", buffering=0)
            try:
                replace(Path(where))
            except BaseException:
                f.close()
                raise
            return f

        for posix in (False, True):
            with self.subTest(posix=posix):
                self.f.put_profile(on())
                replace, replaced = self.game_replaces(posix)
                with mock.patch.object(ta.winutil, "open_shared", python_open):
                    side = self.f.read()
                self.assertEqual(replaced, [])
                self.assertEqual(side.profile, "unreadable", "the refused replace is an error inside the read")
                self.assertIs(self.f.read().enabled, True)


def posix_replace(src, dst):
    """Windows only: replace `dst` by `src` in one call with POSIX semantics (`SetFileInformationByHandle`,
    FileRenameInfoEx, REPLACE_IF_EXISTS | POSIX_SEMANTICS; Windows 10 1809 and later, NTFS), which succeeds
    while every handle open on `dst` shares delete. Raises OSError otherwise."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.SetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetFileInformationByHandle.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = k32.CreateFileW(str(src), 0x00010000 | 0x00100000, 7, None, 3, 0x80, None)   # DELETE | SYNCHRONIZE
    if handle in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        name = str(dst)

        class RenameInfo(ctypes.Structure):
            _fields_ = [("Flags", wintypes.DWORD), ("RootDirectory", wintypes.HANDLE),
                        ("FileNameLength", wintypes.DWORD), ("FileName", wintypes.WCHAR * (len(name) + 1))]

        info = RenameInfo(0x1 | 0x2, None, len(name) * 2, name)
        if not k32.SetFileInformationByHandle(handle, 22, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k32.CloseHandle(handle)


# ---------------------------------------------------------------------------- the order of the sources

class UserCfg(Case):
    def test_user_cfg_lines(self):
        name = ta.PORT[0]
        cases = [
            ("GRPC.Client.Server.Port=3000\n", 3000),                      # names case ignored, no spaces
            ("%s = '3000'\n" % name, 3000),                                # single quotes
            ('%s = "3000"\n' % name, 3000),                                # double quotes
            ("%s =   3000 \t\n" % name, 3000),                              # spaces and tabs at the ends
            ("; %s = 3000\n-- %s = 3001\n" % (name, name), None),          # comments
            ("%s 3000\n" % name, None),                                    # no '=': says nothing
            ("%s = 3001\n%s = 3000\n" % (name, name), 3000),               # last wins
            ('%s = "3000\n' % name, None),                                 # a lone quote is kept, so not a port
        ]
        for text, want in cases:
            with self.subTest(text=text):
                self.f.put_cfg(text)
                self.assertEqual(self.f.read().port, want)
        self.assertEqual(ta._cfg_values(b"a.name = a=b\n"), {"a.name": "a=b"}, "the first '=' splits")
        self.f.put_cfg(b"\xef\xbb\xbf" + ("%s = 3000\r\n" % name).encode())
        self.assertEqual(self.f.read().port, 3000, "a byte order mark")

    def test_the_upper_case_name(self):
        self.f.put_cfg("%s = 3000\n" % ta.PORT[0], name="USER.cfg")
        side = self.f.read()
        self.assertEqual(side.port, 3000)
        self.assertIsNotNone(side.stamp["user.cfg"])

    def test_user_cfg_over_64_kib_says_nothing(self):
        self.f.put_cfg("%s = 3000\n" % ta.PORT[0] + ";" * (64 * 1024))
        side = self.f.read()
        self.assertIsNone(side.port)
        self.assertEqual(side.stamp["user.cfg"][1], self.f.cfg.stat().st_size)


# ---------------------------------------------------------------------------- the switches

TRUE_FORMS = ["1", "true", "TRUE", "True", "on", "On", "yes", "YES", " 1 "]
FALSE_FORMS = ["0", "false", "FALSE", "off", "OFF", "no", "No"]
UNKNOWN_FORMS = ["", "2", "maybe", "enabled", "y", "n", "-1", "1.0"]


class Switches(Case):
    def by_source(self, field, source, word):
        cfg_name, env_name, attr = ta.SWITCHES[field]
        for p in (self.f.cfg, self.f.profile):
            if p.exists():
                p.unlink()
        environ = {}
        if source == "user.cfg":
            self.f.put_cfg("%s = %s\n" % (cfg_name, word))
        elif source == "environment":
            environ = {env_name: word}
        else:
            self.f.put_profile([(attr, word)])
        return getattr(self.f.read(environ), field)

    def test_every_boolean_form_from_every_source(self):
        for field in ("enabled", "triggers", "debug"):
            for source in ("user.cfg", "environment", "profile"):
                for words, want in ((TRUE_FORMS, True), (FALSE_FORMS, False), (UNKNOWN_FORMS, None)):
                    for word in words:
                        with self.subTest(field=field, source=source, word=word):
                            self.assertIs(self.by_source(field, source, word), want)

    def test_external(self):
        for source in ("user.cfg", "environment"):
            for words, want in ((TRUE_FORMS, True), (FALSE_FORMS, False), (UNKNOWN_FORMS, None)):
                for word in words:
                    with self.subTest(source=source, word=word):
                        self.assertIs(self.by_source("external", source, word), want)
        for word, want in (("External", True), ("LocalAndExternal", True), ("1", True), ("local", False),
                           ("Local", False), ("0", False), ("", None), ("true", None), ("both", None)):
            with self.subTest(source="profile", word=word):
                self.assertIs(self.by_source("external", "profile", word), want)

    def test_the_names_read(self):
        self.assertEqual(ta.SWITCHES, {
            "enabled": ("server.game.telemetry.enabled", "SERVER_GAME_TELEMETRY_ENABLED", "GameTelemetryEnabled"),
            "external": ("grpc.client.server.external", "GRPC_CLIENT_SERVER_EXTERNAL", "LocalServicesAccess"),
            "triggers": ("server.game.telemetry.trigger.actions.enabled",
                         "SERVER_GAME_TELEMETRY_TRIGGER_ACTIONS_ENABLED", "GameTelemetryTriggerActions"),
            "debug": ("server.game.telemetry.debug.displayinfo", "SERVER_GAME_TELEMETRY_DEBUG_DISPLAYINFO",
                      "GameTelemetryDebugInfo")})
        self.assertEqual(ta.PORT, ("grpc.client.server.port", "GRPC_CLIENT_SERVER_PORT"))
        for names in list(ta.SWITCHES.values()) + [ta.PORT]:
            self.assertFalse([n for n in names if "passphrase" in n.lower()], names)

    def test_the_first_source_that_says_so(self):
        self.f.put_profile([("GameTelemetryEnabled", "1"), ("LocalServicesAccess", "local")])
        self.f.put_cfg("server.game.telemetry.enabled = 0\ngrpc.client.server.external = maybe\n")
        side = self.f.read({"SERVER_GAME_TELEMETRY_ENABLED": "1", "GRPC_CLIENT_SERVER_EXTERNAL": "yes"})
        self.assertEqual((side.enabled, side.external), (False, True))
        side = self.f.read({"GRPC_CLIENT_SERVER_EXTERNAL": "what"})
        self.assertEqual((side.enabled, side.external), (False, False))
        self.f.cfg.unlink()
        self.assertEqual(self.f.read({"SERVER_GAME_TELEMETRY_ENABLED": "off"}).enabled, False)
        self.assertEqual(self.f.read({"SERVER_GAME_TELEMETRY_ENABLED": "?"}).enabled, True)

    def test_the_port(self):
        for word, want in (("3000", 3000), ("1024", 1024), ("65535", 65535), (" 2942 ", 2942), ("02942", 2942),
                           ("1023", None), ("65536", None), ("80", None), ("+3000", None), ("0x10", None),
                           ("3000.0", None), ("", None), ("\u0663\u0660\u0660\u0660", None), ("999999", None)):
            with self.subTest(source="user.cfg", word=word):
                self.f.put_cfg("grpc.client.server.port = %s\n" % word)
                self.assertEqual(self.f.read().port, want)
        self.f.cfg.unlink()
        self.assertEqual(self.f.read({"GRPC_CLIENT_SERVER_PORT": "4100"}).port, 4100)
        self.assertEqual(self.f.read({"GRPC_CLIENT_SERVER_PORT": "70000"}).port, None)
        self.f.put_cfg("grpc.client.server.port = 80\n")
        self.assertEqual(self.f.read({"GRPC_CLIENT_SERVER_PORT": "4100"}).port, 4100)
        self.f.put_cfg("grpc.client.server.port = 5100\n")
        self.assertEqual(self.f.read({"GRPC_CLIENT_SERVER_PORT": "4100"}).port, 5100)
        self.f.put_profile([("GrpcClientServerPort", "4200"), ("grpc.client.server.port", "4200")])
        self.f.cfg.unlink()
        self.assertEqual(self.f.read().port, None, "the profile has no port")

    def test_os_environ_when_none_is_given(self):
        with mock.patch.dict(os.environ, {"SERVER_GAME_TELEMETRY_ENABLED": "on"}):
            self.assertIs(ta.read_switches(self.f.live).enabled, True)


# ---------------------------------------------------------------------------- R-P7: nothing of the passphrase

class NoPassphrase(Case):
    """The profile and `user.cfg` each hold an invented passphrase, as text and as what XML or quotes make of
    it: none of it is in what a read returns, in what the module keeps between reads, in what it prints, or
    in an error."""

    def setUp(self):
        super().setUp()
        ta._forget()
        self.addCleanup(ta._forget)

    def clean(self, text, where):
        for word in (CANARY, OTHER) + WORDS:
            self.assertNotIn(word, text, where)

    def test_it_is_in_nothing_returned_kept_or_printed(self):
        self.f.put_profile(on() + [("SomethingElse", CANARY)])
        self.f.put_cfg('%s = "%s"\n%s = 3000\n; %s\n' % (PASS_CVAR, OTHER, ta.PORT[0], OTHER))
        for where in (self.f.profile, self.f.cfg):              # aged, so that the reads are kept (R16)
            os.utime(where, ns=(1766000000000000000, 1766000000000000000))
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out):
            for _ in range(3):
                side = self.f.read({"SERVER_GAME_TELEMETRY_PASSPHRASE": CANARY})
        self.assertEqual((side.enabled, side.port), (True, 3000), "the files were read")
        self.assertEqual(len(ta._STORE), 2, "and both reads kept")
        self.assertEqual(out.getvalue(), "")
        for text in (repr(side), str(side), json.dumps(side._asdict())):
            self.clean(text, "returned")
        for name, value in vars(ta).items():
            if name != "__builtins__":
                self.clean(repr(value), name)
        for kept in ta._STORE.values():
            self.assertEqual(set(kept.values) - {"GameTelemetryEnabled", ta.PORT[0]}, set(), "the switches' names alone")

    def test_no_function_of_the_module_gives_it_out(self):
        """What the two readers of a file's bytes hand on, the only functions whose result is kept."""
        data = profile_text(on()).encode()
        self.assertEqual(ta._profile_switches(data), {"GameTelemetryEnabled": "1"})
        self.assertEqual(ta._cfg_switches(("%s = %s\n%s = 3000\n" % (PASS_CVAR, OTHER, ta.PORT[0])).encode()),
                         {ta.PORT[0]: "3000"})


class ReadProfile(Case):
    """`read_profile`, the way to the profile for every other reader of it (T1060, review T1057 F1)."""
    EXTRA = [("SysSpec", "3"), ("SysSpec_Water", "2"), ("SysSpec_Fog", "1"), ("Width", "2560"), ("VSync", "0")]

    def test_the_names_asked_for_and_the_prefixes_and_nothing_else(self):
        self.f.put_profile(on() + self.EXTRA)
        live = self.f.live
        self.assertEqual(ta.read_profile(live, ("SysSpec", "Width", "FOV")), {"SysSpec": "3", "Width": "2560"})
        self.assertEqual(ta.read_profile(live, ("VSync",), ("SysSpec_",)), {"VSync": "0", "SysSpec_Water": "2", "SysSpec_Fog": "1"})
        self.assertEqual(ta.read_profile(live), {}, "read, and nothing wanted")

    def test_the_passphrase_is_not_given_even_when_asked_for(self):
        self.f.put_profile(on() + self.EXTRA + [("gametelemetryPASSPHRASE2", CANARY)])
        for got in (ta.read_profile(self.f.live, (PASS_ATTR, "gametelemetryPASSPHRASE2", "SysSpec")),
                    ta.read_profile(self.f.live, ("SysSpec",), ("", "Game", "game"))):
            self.assertEqual(got["SysSpec"], "3")
            for word in (CANARY,) + WORDS:
                self.assertNotIn(word, repr(got))

    def test_missing_unreadable_and_no_folder_are_none(self):
        self.assertIsNone(ta.read_profile(self.f.live, ("SysSpec",)))
        self.assertIsNone(ta.read_profile(None, ("SysSpec",)))
        self.assertIsNone(ta.read_profile(7, ("SysSpec",)))
        for data in (b"", b"<Attributes><Attr name=", b"<!DOCTYPE a><Attributes/>", b"<Other/>", b"\xff\xfe\x00"):
            self.f.put_profile(data=data)
            self.assertIsNone(ta.read_profile(self.f.live, ("SysSpec",)), data)
        self.f.put_profile(on() + self.EXTRA)
        with mock.patch.object(ta, "_read", side_effect=ValueError(CANARY)):
            self.assertIsNone(ta.read_profile(self.f.live, ("SysSpec",)))

    def test_one_open_through_open_shared_and_nothing_kept(self):
        self.f.put_profile(on() + self.EXTRA)
        ta._forget()
        with mock.patch.object(ta.winutil, "open_shared", wraps=ta.winutil.open_shared) as opened:
            ta.read_profile(self.f.live, ("SysSpec",))
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(len(ta._STORE), 0)

    def test_nothing_in_the_process_holds_the_passphrase_after_a_read(self):
        secret = "".join(("invented-", "canary-", "auth-2f"))
        good = '<Attributes><Attr name="SysSpec" value="3"/><Attr name="%s" value="%s"/>' % (PASS_ATTR, secret)
        for end in ("</Attributes>", "<Attr name=", "</Wrong>"):
            with self.subTest(end=end):
                self.f.put_profile(data=(good + end).encode("utf-8"))
                got = (ta.read_profile(self.f.live, ("SysSpec",)), self.f.read())
                self.assertIs(got[0] is None, end != "</Attributes>")
                del good
                self.assertEqual(canaries.holders(secret), [])
                good = '<Attributes><Attr name="SysSpec" value="3"/><Attr name="%s" value="%s"/>' % (PASS_ATTR, secret)


class NeverRaises(Case):
    EMPTY = ta.GameSide(None, None, None, None, None, "missing", NOTHING)

    def test_nothing_there(self):
        self.assertEqual(self.f.read(), self.EMPTY)
        self.assertEqual(ta.read_switches(self.f.live.parent / "no such folder", {}), self.EMPTY)
        self.assertEqual(ta.read_switches(None, {}), self.EMPTY)

    def test_odd_arguments(self):
        for live, environ in ((12, {}), (object(), {}), (b"\x00", {}), (self.f.live, 5),
                              (self.f.live, ["SERVER_GAME_TELEMETRY_ENABLED"]), ("bad\x00folder", {})):
            with self.subTest(live=repr(live), environ=repr(environ)):
                side = ta.read_switches(live, environ)
                self.assertIsInstance(side, ta.GameSide)
                self.assertIn(side.profile, ta.PROFILE_WORDS)
                self.assertIsNone(side.enabled)

    def test_an_environment_that_fails_to_answer(self):
        class Bad(dict):
            def get(self, *a):
                raise RuntimeError(CANARY)
        self.f.put_profile([("GameTelemetryEnabled", "1")])
        self.assertIs(self.f.read(Bad()).enabled, True)

    def test_failures_inside_give_unknown(self):
        self.f.put_profile(on())
        for target, attr, error in ((ta.winutil, "open_shared", RuntimeError(CANARY)),
                                    (ta.winutil, "open_shared", PermissionError(13, "held")),
                                    (ta.os, "fstat", OSError(5, "no")),
                                    (ta.expat, "ParserCreate", RecursionError()),
                                    (ta.expat, "ParserCreate", MemoryError())):
            with self.subTest(attr=attr, error=type(error).__name__):
                with mock.patch.object(target, attr, side_effect=error):
                    side = self.f.read()
                self.assertEqual((side.profile, side.enabled), ("unreadable", None))
        for part in ("_read_switches", "_read"):
            with mock.patch.object(ta, part, side_effect=ValueError(CANARY)):
                self.assertEqual(self.f.read(), ta.GameSide(None, None, None, None, None, "unreadable", NOTHING))

    def test_a_folder_in_each_file_s_place(self):
        self.f.cfg.mkdir()
        side = self.f.read()
        self.assertEqual((side.port, side.profile), (None, "missing"))

    def test_deep_nesting_within_the_cap(self):
        data = ('<Attributes><Attr name="%s" value="%s"/>' % (PASS_ATTR, CANARY)
                + "<a>" * 20000 + "</a>" * 20000 + "</Attributes>").encode()
        self.f.put_profile(data=data)
        side = self.f.read()
        self.assertIn(side.profile, ("read", "unreadable"))


# ---------------------------------------------------------------------------- R16: opened only when changed

SAME_LENGTH = "canary-walnut-harbos"        # invented, as long as CANARY
ALL_OPENED = ["attributes.xml", "user.cfg"]


class OpenedOnlyWhenChanged(Case):
    """R16 (plan T981 section 15, ruling T995): a file of the game's side is opened only when `os.stat`
    shows it may have changed since the last kept read of it in this process. The files are aged 10 s
    back with `os.utime` (a read is kept only 2 s or more after the file's last write); `open_shared`
    is wrapped by the counting `Spy`. Every passphrase is invented."""

    def setUp(self):
        super().setUp()
        ta._forget()
        self.addCleanup(ta._forget)

    @staticmethod
    def age(where, back_s=10):
        when = time.time_ns() - int(back_s * 1_000_000_000)
        os.utime(where, ns=(when, when))
        return when

    def both_aged(self):
        self.f.put_profile(on())
        self.f.put_cfg("%s = %s\n%s = 3000\n" % (PASS_CVAR, OTHER, ta.PORT[0]))
        for where in (self.f.profile, self.f.cfg):
            self.age(where)

    def counted(self, environ=None, around=None):
        """(the GameSide, the names of the files opened, in order) for one call."""
        spy = Spy(around)
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            side = self.f.read(environ)
        return side, [e[1] for e in spy.events if e[0] == "open"]

    def test_t1_unchanged_aged_files_are_not_opened_again(self):
        self.both_aged()
        real_stat, stats = os.stat, []

        def stat(where, *a, **k):              # the lock is never held during a file call
            stats.append(ta._STORE_LOCK.locked())
            return real_stat(where, *a, **k)

        def around(_where):
            stats.append(ta._STORE_LOCK.locked())

        with mock.patch.object(ta.os, "stat", stat):
            first, opened = self.counted(around=around)
            self.assertEqual(opened, ALL_OPENED)
            second, opened = self.counted(around=around)
        self.assertEqual(opened, [])
        for field in ta.GameSide._fields:
            self.assertEqual(getattr(second, field), getattr(first, field), field)
        self.assertEqual((second.enabled, second.port, second.profile), (True, 3000, "read"))
        self.assertEqual(second.stamp["profile"], (self.f.profile.stat().st_mtime_ns, self.f.profile.stat().st_size))
        self.assertTrue(stats)
        self.assertNotIn(True, stats)

    def test_t2_another_switch_of_the_same_length(self):
        self.both_aged()
        first, _ = self.counted()
        size = self.f.profile.stat().st_size
        self.f.put_profile(off(SAME_LENGTH))
        self.assertEqual(self.f.profile.stat().st_size, size)
        self.age(self.f.profile, 8)
        side, opened = self.counted()
        self.assertEqual(opened, ["attributes.xml"])
        self.assertEqual((first.enabled, side.enabled, side.port), (True, False, 3000))
        self.assertNotEqual(side.stamp["profile"], first.stamp["profile"])
        self.assertEqual(side.stamp["user.cfg"], first.stamp["user.cfg"])

    def test_t3_a_fresh_write_is_opened_again_and_the_limit_that_stays(self):
        self.both_aged()
        self.counted()
        self.f.put_profile(off(SAME_LENGTH))     # written now: not settled
        for _ in range(2):
            side, opened = self.counted()
            self.assertEqual(opened, ["attributes.xml"])
            self.assertIs(side.enabled, False)
        # The stated limit, pinned: content changed with the same write time and size, both aged, is
        # not seen.
        when = self.age(self.f.profile)
        side, opened = self.counted()
        self.assertEqual((opened, side.enabled), (["attributes.xml"], False))
        self.f.put_profile(on())
        os.utime(self.f.profile, ns=(when, when))
        side, opened = self.counted()
        self.assertEqual((opened, side.enabled), ([], False))

    def test_t4_a_profile_cut_in_half_is_never_kept(self):
        self.both_aged()
        self.counted()
        whole = self.f.profile.read_bytes()
        lib.write(self.f.profile, whole[:len(whole) // 2])
        self.age(self.f.profile, 9)
        for _ in range(2):
            side, opened = self.counted()
            self.assertEqual((side.profile, opened, side.enabled), ("unreadable", ["attributes.xml"], None))
        lib.write(self.f.profile, whole)
        self.age(self.f.profile, 8)
        side, opened = self.counted()
        self.assertEqual((side.profile, opened, side.enabled), ("read", ["attributes.xml"], True))
        side, opened = self.counted()
        self.assertEqual((side.profile, opened), ("read", []))

    def test_t5_a_deleted_profile_is_missing_without_an_open(self):
        self.both_aged()
        self.counted()
        whole, st = self.f.profile.read_bytes(), self.f.profile.stat()
        self.f.profile.unlink()
        side, opened = self.counted()
        self.assertEqual((side.profile, opened, side.stamp["profile"]), ("missing", [], None))
        self.assertEqual((side.enabled, side.port), (None, 3000))
        # Back again, even with its old write time and size: what was kept did not outlive `missing`.
        lib.write(self.f.profile, whole)
        os.utime(self.f.profile, ns=(st.st_mtime_ns, st.st_mtime_ns))
        side, opened = self.counted()
        self.assertEqual((side.profile, opened, side.enabled), ("read", ["attributes.xml"], True))

    def test_t6_a_failed_stat_opens_the_files_as_today(self):
        self.both_aged()
        first, _ = self.counted()
        with mock.patch.object(ta.os, "stat", side_effect=PermissionError(13, "denied")):
            side, opened = self.counted()
        self.assertEqual((opened, side), (ALL_OPENED, first))
        side, opened = self.counted()               # a failed stat dropped what was kept
        self.assertEqual((opened, side), (ALL_OPENED, first))
        side, opened = self.counted()
        self.assertEqual(opened, [])

    def test_t7_the_environment_is_read_at_every_call(self):
        self.both_aged()
        debug, external = ta.SWITCHES["debug"][1], ta.SWITCHES["external"][1]
        side, _ = self.counted({debug: "1"})
        self.assertEqual((side.debug, side.external), (True, None))
        side, opened = self.counted({debug: "0", external: "1"})
        self.assertEqual((side.debug, side.external, opened), (False, True, []))
        side, opened = self.counted({})
        self.assertEqual((side.debug, side.external, opened), (None, None, []))

    def test_t8_a_ninth_file_drops_the_least_recently_used(self):
        self.assertEqual(ta.STORE_MAX, 8)
        files = []
        for i in range(ta.STORE_MAX + 1):
            where = self.f.live / ("kept%d.cfg" % i)
            lib.write(where, ("%s = 300%d\n" % (ta.PORT[0], i)).encode())
            self.age(where)
            files.append(where)
        spy = Spy()
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            for where in files:
                got, _stamp, word = ta._read_kept(where, ta.USER_CFG_CAP, ta._cfg_switches)
                self.assertEqual((word, got), ("read", {ta.PORT[0]: "300" + where.stem[4:]}))
            self.assertEqual(list(ta._STORE), [str(w) for w in files[1:]])
            ta._read_kept(files[1], ta.USER_CFG_CAP, ta._cfg_switches)   # reused: now the most recent
            ta._read_kept(files[0], ta.USER_CFG_CAP, ta._cfg_switches)   # opened again: files[2] goes
        opens = [e[1] for e in spy.events if e[0] == "open"]
        self.assertEqual(opens, [w.name for w in files] + [files[0].name])
        self.assertEqual(list(ta._STORE), [str(w) for w in files[3:] + files[1:2] + files[:1]])


if __name__ == "__main__":
    unittest.main()
