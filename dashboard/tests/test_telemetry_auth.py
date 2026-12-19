"""The game's side of 5.0's telemetry, read from its files (plan T981 stage A1): `Secret`, `valid` and
`read_game_side` over invented files in a temporary folder. No test reads the real profile, and every
passphrase here is invented (`CANARY`).

Run: `python -m unittest discover -s dashboard/tests -p "test_telemetry_auth.py"`.
"""
import ast
import builtins
import copy
import copyreg
import io
import json
import os
import pickle
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib

from scdash import telemetry_auth as ta
from scdash import winutil

CANARY = "canary-walnut-harbor"
OTHER = "pilot-vanguard-missile"
THIRD = "harbor-lantern-quartz"
REAL_OPEN_SHARED = winutil.open_shared
NOTHING = {"profile": None, "user.cfg": None, "file": None}

# An invented profile in the game's shape (`<Attributes Version="35">`, one `<Attr name value/>` a line).
FILLER = [("Setting%03d" % i, str(i % 7)) for i in range(120)]


def profile_text(pairs, root="Attributes"):
    """A profile's text; each value is written as given (the caller escapes it)."""
    lines = ['<%s Version="35">' % root] + [' <Attr name="%s" value="%s"/>' % p for p in pairs]
    return "\n".join(lines + ["</%s>" % root, ""])


class Folders:
    """A LIVE folder and a data folder in a temporary folder."""

    def __init__(self, d):
        self.live = d / "LIVE"
        self.live.joinpath(*ta.PROFILE[:-1]).mkdir(parents=True)
        self.data = d / "data"
        self.data.mkdir()
        self.profile = self.live.joinpath(*ta.PROFILE)
        self.cfg = self.live / "user.cfg"
        self.rescue = self.data.joinpath(*ta.RESCUE)

    def put_profile(self, pairs=(), data=None, root="Attributes"):
        if data is None:
            data = profile_text(FILLER[:60] + list(pairs) + FILLER[60:], root).encode("utf-8")
        lib.write(self.profile, data)

    def put_cfg(self, text, name="user.cfg"):
        lib.write(self.live / name, text.encode("utf-8") if isinstance(text, str) else text)

    def put_rescue(self, data):
        self.rescue.parent.mkdir(exist_ok=True)
        lib.write(self.rescue, data.encode("utf-8") if isinstance(data, str) else data)

    def read(self, environ=None, data_dir=True):
        return ta.read_game_side(self.live, self.data if data_dir else None, {} if environ is None else environ)


def texts(side):
    return [(source, s.reveal()) for source, s in side.candidates]


class Case(unittest.TestCase):
    def setUp(self):
        self._td = lib.TempDir()
        self.f = Folders(self._td.__enter__())

    def tearDown(self):
        self._td.__exit__(None, None, None)


# ---------------------------------------------------------------------------- R4: only valid texts

# (case, text, the profile's value, the user.cfg value (None: a line cannot hold it), the rescue file's bytes
# (None: its first line cannot hold it))
REFUSED = [
    ("empty", "", "", '""', b""),
    ("129 characters", "a" * 129, "a" * 129, "a" * 129, b"a" * 129),
    ("leading space", " " + CANARY, " " + CANARY, '" %s"' % CANARY, (" " + CANARY).encode()),
    ("trailing space", CANARY + " ", CANARY + " ", '"%s "' % CANARY, (CANARY + " ").encode()),
    ("tab", "canary\twalnut", "canary&#9;walnut", '"canary\twalnut"', b"canary\twalnut"),
    ("CR", "canary\rwalnut", "canary&#13;walnut", '"canary\rwalnut"', b"canary\rwalnut"),
    ("LF", "canary\nwalnut", "canary&#10;walnut", None, None),
    ("non-ASCII letter", "canary-w\u00e1lnut", "canary-w\u00e1lnut", '"canary-w\u00e1lnut"',
     "canary-w\u00e1lnut".encode("utf-8")),
]
ACCEPTED = [
    ("128 characters", "b" * 128),
    ("an inner space", "canary walnut harbor"),
]


class Valid(Case):
    def test_the_refused_table(self):
        for case, text, *_ in REFUSED:
            with self.subTest(case):
                self.assertFalse(ta.valid(text))
        for other in (None, b"canary", 12, ["canary"], "\x7f", "canary\x00", "\u00a0canary"):
            with self.subTest(other=repr(other)):
                self.assertFalse(ta.valid(other))

    def test_the_accepted_table(self):
        for case, text in ACCEPTED + [("generated", OTHER), ("every printable", "".join(map(chr, range(0x21, 0x7F)))),
                                      ("one character", "~")]:
            with self.subTest(case):
                self.assertTrue(ta.valid(text))

    def test_no_refused_text_is_a_candidate_from_any_source(self):
        for case, text, value, cfg, rescue in REFUSED:
            with self.subTest(case=case, source="profile"):
                self.f.put_profile([(ta.PASSPHRASE_ATTR, value)])
                side = self.f.read()
                self.assertEqual(side.profile, "read")
                self.assertEqual(side.candidates, [])
            self.f.profile.unlink()
            if cfg is not None:
                with self.subTest(case=case, source="user.cfg"):
                    self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, cfg))
                    self.assertEqual(self.f.read().candidates, [])
                self.f.cfg.unlink()
            if rescue is not None:
                with self.subTest(case=case, source="file"):
                    self.f.put_rescue(rescue)
                    self.assertEqual(self.f.read().candidates, [])
                self.f.rescue.unlink()

    def test_the_accepted_texts_are_candidates_from_each_source(self):
        for case, text in ACCEPTED:
            with self.subTest(case=case, source="profile"):
                self.f.put_profile([(ta.PASSPHRASE_ATTR, text)])
                self.assertEqual(texts(self.f.read()), [("profile", text)])
            self.f.profile.unlink()
            with self.subTest(case=case, source="user.cfg"):
                self.f.put_cfg("%s = %s\r\n" % (ta.PASSPHRASE_CVAR, text))
                self.assertEqual(texts(self.f.read()), [("user.cfg", text)])
            self.f.cfg.unlink()
            with self.subTest(case=case, source="file"):
                self.f.put_rescue(text + "\r\n")
                self.assertEqual(texts(self.f.read()), [("file", text)])
            self.f.rescue.unlink()


# ---------------------------------------------------------------------------- R5 R6: the profile

class Profile(Case):
    def test_missing(self):
        side = self.f.read()
        self.assertEqual((side.profile, side.candidates, side.stamp["profile"]), ("missing", [], None))

    def test_the_example_of_the_brief(self):
        self.f.put_profile([("GameTelemetryEnabled", "1"), (ta.PASSPHRASE_ATTR, CANARY)])
        os.utime(self.f.profile, ns=(1766000000000000000, 1766000000000000000))
        size = self.f.profile.stat().st_size
        side = self.f.read()
        self.assertEqual(repr(side),
                         "GameSide(candidates=[('profile', <passphrase>)], enabled=True, port=None, external=None,"
                         " triggers=None, debug=None, profile='read', stamp={'profile': (1766000000000000000, %d),"
                         " 'user.cfg': None, 'file': None})" % size)
        self.assertEqual(side._fields, ("candidates", "enabled", "port", "external", "triggers", "debug",
                                        "profile", "stamp"))
        self.assertEqual(texts(side), [("profile", CANARY)])

    def test_300_kib_is_unreadable_and_not_read(self):
        pad = [("Pad%05d" % i, "x" * 40) for i in range(5600)]
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")] + pad)
        size = self.f.profile.stat().st_size
        self.assertGreater(size, 300 * 1024)
        spy = Spy()
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            side = self.f.read()
        self.assertEqual((side.profile, side.candidates, side.enabled), ("unreadable", [], None))
        self.assertEqual(side.stamp["profile"][1], size, "the stamp of a refused file is kept")
        self.assertNotIn(("read", "attributes.xml"), [e[:2] for e in spy.events])
        self.assertIn(("close", "attributes.xml"), [e[:2] for e in spy.events])

    def test_256_kib_exactly_is_read(self):
        head = profile_text([(ta.PASSPHRASE_ATTR, CANARY)]).encode()
        tail = b"</Attributes>\n"
        body = head[:-len(tail)]
        data = body + b"<!--" + b"x" * (ta.PROFILE_CAP - len(body) - len(tail) - 8) + b"-->\n" + tail
        self.assertEqual(len(data), ta.PROFILE_CAP)
        self.f.put_profile(data=data)
        self.assertEqual(texts(self.f.read()), [("profile", CANARY)])
        self.f.put_profile(data=data + b"\n")
        self.assertEqual(self.f.read().profile, "unreadable")

    def test_cut_in_half(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")])
        data = self.f.profile.read_bytes()
        self.f.put_profile(data=data[:len(data) // 2])
        side = self.f.read()
        self.assertEqual((side.profile, side.candidates, side.enabled), ("unreadable", [], None))

    def test_a_doctype_or_an_entity_is_refused_before_any_parsing(self):
        doc = profile_text([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")])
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
                with mock.patch.object(ta.ET, "fromstring", side_effect=AssertionError("parsed")) as parse:
                    side = self.f.read()
                parse.assert_not_called()
                self.assertEqual((side.profile, side.candidates, side.enabled), ("unreadable", [], None))

    def test_another_encoding_cannot_hide_a_doctype(self):
        doc = '<?xml version="1.0" encoding="UTF-16"?>\n<!DOCTYPE Attributes>\n' + profile_text(
            [(ta.PASSPHRASE_ATTR, CANARY)])
        for case, data in (("utf-16 with its mark", doc.encode("utf-16")),
                           ("utf-16 without", doc.encode("utf-16-le"))):
            with self.subTest(case):
                self.f.put_profile(data=data)
                side = self.f.read()
                self.assertEqual((side.profile, side.candidates), ("unreadable", []))

    def test_a_wrong_root_element(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")], root="Profile")
        side = self.f.read()
        self.assertEqual((side.profile, side.candidates, side.enabled), ("unreadable", [], None))

    def test_the_attribute_twice_the_last_wins(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, OTHER), ("GameTelemetryEnabled", "0"),
                            (ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")])
        side = self.f.read()
        self.assertEqual((texts(side), side.enabled), ([("profile", CANARY)], True))

    def test_an_escaped_ampersand_is_unescaped(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, "walnut&amp;harbor&lt;3")])
        self.assertEqual(texts(self.f.read()), [("profile", "walnut&harbor<3")])

    def test_a_byte_order_mark_and_crlf_are_read(self):
        data = b"\xef\xbb\xbf" + profile_text([(ta.PASSPHRASE_ATTR, CANARY)]).replace("\n", "\r\n").encode()
        self.f.put_profile(data=data)
        self.assertEqual(texts(self.f.read()), [("profile", CANARY)])

    def test_junk_and_an_empty_file_are_unreadable(self):
        for case, data in (("empty", b""), ("junk", bytes(range(1, 256)) * 3), ("text", b"not a profile"),
                           ("bad utf-8", profile_text([(ta.PASSPHRASE_ATTR, CANARY)]).encode() + b"\xff")):
            with self.subTest(case):
                self.f.put_profile(data=data)
                side = self.f.read()
                self.assertEqual((side.profile, side.candidates), ("unreadable", []))

    def test_a_folder_in_the_profile_s_place_is_unreadable(self):
        self.f.profile.mkdir()
        side = self.f.read()
        self.assertEqual((side.profile, side.candidates), ("unreadable", []))

    def test_the_stamp_follows_the_file(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
        os.utime(self.f.profile, ns=(1766000000000000000, 1766000000000000000))
        first = self.f.read().stamp["profile"]
        self.assertEqual(first, (1766000000000000000, self.f.profile.stat().st_size))
        self.f.put_profile([(ta.PASSPHRASE_ATTR, OTHER)])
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
    def all_three(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, OTHER))
        self.f.put_rescue(THIRD + "\n")

    def test_one_read_each_capped_and_closed_at_once(self):
        self.all_three()
        spy = Spy()
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            side = self.f.read()
        self.assertEqual(len(side.candidates), 3)
        self.assertEqual(spy.events, [
            ("open", "attributes.xml"), ("read", "attributes.xml", ta.PROFILE_CAP), ("close", "attributes.xml"),
            ("open", "user.cfg"), ("read", "user.cfg", ta.USER_CFG_CAP), ("close", "user.cfg"),
            ("open", "passphrase.txt"), ("read", "passphrase.txt", ta.RESCUE_CAP), ("close", "passphrase.txt")])
        self.assertEqual((ta.PROFILE_CAP, ta.USER_CFG_CAP), (256 * 1024, 64 * 1024))

    def test_no_other_way_of_opening_and_nothing_written(self):
        """Every file is opened through `open_shared` alone (never Python's own `open` or `os.open`), and
        nothing in the temporary folder changes."""
        self.all_three()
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
        self.assertEqual(len(side.candidates), 3)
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
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
        with open(self.f.profile, "r+b") as writer:
            side = self.f.read()
            writer.seek(0, 2)
            writer.write(b"\n")
        self.assertEqual((side.profile, texts(side)), ("read", [("profile", CANARY)]))

    def game_replaces(self, posix):
        """A hook for `Spy`: while our handle on the profile is open (after the open, before the read),
        another handle opens it for writing and writes, then the profile is replaced by a new one, as the
        game may replace it. `posix` False: the held file renamed aside and the new one moved in, both with
        `os.replace`, and the old one removed. `posix` True: one replace onto the held file with POSIX
        semantics (`posix_replace`). A plain `os.replace(new, held)` (MoveFileEx) fails with access denied
        while ANY handle is open on its target, one that shares delete included [seen 2026-12-18, Windows 11
        26300, NTFS], so no way of reading can allow that one."""
        new = self.f.profile.with_name("attributes.new")
        lib.write(new, profile_text([(ta.PASSPHRASE_ATTR, OTHER)]).encode())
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
                self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
                replace, replaced = self.game_replaces(posix)
                with mock.patch.object(ta.winutil, "open_shared", Spy(around=replace).open_shared):
                    side = self.f.read()
                self.assertEqual(replaced, ["attributes.xml"])
                self.assertEqual(texts(side), [("profile", CANARY)])
                self.assertEqual(texts(self.f.read()), [("profile", OTHER)])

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
                self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
                replace, replaced = self.game_replaces(posix)
                with mock.patch.object(ta.winutil, "open_shared", python_open):
                    side = self.f.read()
                self.assertEqual(replaced, [])
                self.assertEqual(side.profile, "unreadable", "the refused replace is an error inside the read")
                self.assertEqual(texts(self.f.read()), [("profile", CANARY)])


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

class Order(Case):
    def test_profile_then_user_cfg_then_file(self):
        self.f.put_rescue(THIRD)
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, OTHER))
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
        self.assertEqual(texts(self.f.read()), [("profile", CANARY), ("user.cfg", OTHER), ("file", THIRD)])

    def test_two_sources_with_the_same_text_give_one_candidate(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, CANARY))
        self.f.put_rescue(CANARY)
        self.assertEqual(texts(self.f.read()), [("profile", CANARY)])
        self.f.profile.unlink()
        self.assertEqual(texts(self.f.read()), [("user.cfg", CANARY)])
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, OTHER))
        self.f.put_profile([(ta.PASSPHRASE_ATTR, OTHER)])
        self.assertEqual(texts(self.f.read()), [("profile", OTHER), ("file", CANARY)])

    def test_no_data_folder_no_rescue_file(self):
        self.f.put_rescue(CANARY)
        side = self.f.read(data_dir=False)
        self.assertEqual((side.candidates, side.stamp["file"]), ([], None))
        side = self.f.read()
        self.assertEqual(texts(side), [("file", CANARY)])
        self.assertEqual(side.stamp["file"], (self.f.rescue.stat().st_mtime_ns, self.f.rescue.stat().st_size))

    def test_the_rescue_file_s_first_line_only(self):
        for data, want in ((b"\xef\xbb\xbf" + CANARY.encode() + b"\r\nsecond", [("file", CANARY)]),
                           (CANARY.encode() + b"\n" + OTHER.encode(), [("file", CANARY)]),
                           (b"\n" + CANARY.encode(), []),
                           (b"x" * 5000, [])):
            with self.subTest(data=data[:24]):
                self.f.put_rescue(data)
                self.assertEqual(texts(self.f.read()), want)

    def test_user_cfg_lines(self):
        cases = [
            ("SERVER.Game.Telemetry.Passphrase=%s\n" % CANARY, CANARY),          # names case ignored, no spaces
            ("%s = '%s'\n" % (ta.PASSPHRASE_CVAR, CANARY), CANARY),               # single quotes
            ("%s =   %s \t\n" % (ta.PASSPHRASE_CVAR, CANARY), CANARY),            # spaces and tabs at the ends
            ("; %s = %s\n-- %s = %s\n" % (ta.PASSPHRASE_CVAR, CANARY, ta.PASSPHRASE_CVAR, OTHER), None),
            ("%s %s\n" % (ta.PASSPHRASE_CVAR, CANARY), None),                     # no '=': says nothing
            ("%s = %s\n%s = %s\n" % (ta.PASSPHRASE_CVAR, OTHER, ta.PASSPHRASE_CVAR, CANARY), CANARY),   # last wins
            ("%s = a=b\n" % ta.PASSPHRASE_CVAR, "a=b"),                           # the first '=' splits
            ('%s = "%s\n' % (ta.PASSPHRASE_CVAR, CANARY), '"' + CANARY),          # a lone quote is kept
        ]
        for text, want in cases:
            with self.subTest(text=text):
                self.f.put_cfg(text)
                self.assertEqual(texts(self.f.read()), [("user.cfg", want)] if want else [])
        self.f.put_cfg(b"\xef\xbb\xbf" + ("%s = %s\r\n" % (ta.PASSPHRASE_CVAR, CANARY)).encode())
        self.assertEqual(texts(self.f.read()), [("user.cfg", CANARY)], "a byte order mark")

    def test_the_upper_case_name(self):
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, CANARY), name="USER.cfg")
        side = self.f.read()
        self.assertEqual(texts(side), [("user.cfg", CANARY)])
        self.assertIsNotNone(side.stamp["user.cfg"])

    def test_user_cfg_over_64_kib_says_nothing(self):
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, CANARY) + ";" * (64 * 1024))
        side = self.f.read()
        self.assertEqual(side.candidates, [])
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
        self.assertEqual((ta.PASSPHRASE_CVAR, ta.PASSPHRASE_ATTR, ta.PORT),
                         ("server.game.telemetry.passphrase", "GameTelemetryPassphrase",
                          ("grpc.client.server.port", "GRPC_CLIENT_SERVER_PORT")))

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
            self.assertIs(ta.read_game_side(self.f.live).enabled, True)


# ---------------------------------------------------------------------------- R3 (A1's part): no trace of the text

class NoTrace(Case):
    def shown(self, obj):
        out = [repr(obj), str(obj), "%s" % (obj,), "%r" % (obj,), f"{obj}", f"{obj!r}", f"{obj!s}",
               json.dumps(obj, default=str), json.dumps([obj, {"k": obj}], default=str), "{}".format(obj)]
        if isinstance(obj, ta.Secret):
            out += [format(obj, ">40"), f"{obj:^30}", "%-30s|" % obj]
        return out

    def test_a_secret(self):
        s = ta.Secret(CANARY)
        for text in self.shown(s):
            self.assertNotIn(CANARY, text)
            self.assertNotIn("walnut", text)
        self.assertEqual(repr(s), "<passphrase>")
        self.assertEqual(str(s), "<passphrase>")
        self.assertEqual(s.reveal(), CANARY)

    def test_a_game_side(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")])
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, OTHER))
        side = self.f.read()
        self.assertEqual(len(side.candidates), 2)
        for text in self.shown(side) + self.shown(side.candidates) + self.shown(side._asdict()):
            for word in (CANARY, OTHER, "walnut", "vanguard"):
                self.assertNotIn(word, text)

    def test_a_secret_keeps_its_text_to_itself(self):
        s = ta.Secret(CANARY)
        self.assertFalse(hasattr(s, "__dict__"))
        with self.assertRaises(TypeError):
            vars(s)
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            with self.assertRaises(TypeError) as caught:
                pickle.dumps(s, protocol)
            self.assertNotIn(CANARY, str(caught.exception))
        with self.assertRaises(AttributeError):
            s.text = OTHER
        with self.assertRaises(AttributeError):
            s._Secret__text = OTHER
        with self.assertRaises(AttributeError):
            del s._Secret__text
        self.assertIs(copy.copy(s), s)
        self.assertIs(copy.deepcopy([s])[0], s)
        self.assertEqual(s.reveal(), CANARY)
        with self.assertRaises(TypeError) as caught:
            ta.Secret(CANARY.encode())
        self.assertNotIn("walnut", str(caught.exception))

    def test_a_secret_gives_no_state(self):
        # Review T992 finding 4: since Python 3.11 `object.__getstate__` is public and, for a
        # slotted class, returns the slots, the text among them; an explicit call is blocked too.
        s = ta.Secret(CANARY)
        with self.assertRaises(TypeError) as caught:
            s.__getstate__()
        for text in (str(caught.exception), repr(caught.exception), repr(caught.exception.args)):
            self.assertNotIn("walnut", text)
        self.assertEqual(s.reveal(), CANARY, "the text is untouched")
        # The pickling paths that reach for the state: the base class's reductions and copyreg's.
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            with self.subTest(protocol=protocol):
                with self.assertRaises(TypeError):
                    object.__reduce_ex__(s, protocol)
        with self.assertRaises(TypeError):
            copyreg._reduce_ex(s, 1)

    def test_equality_and_hash_by_text(self):
        a, b, c = ta.Secret(CANARY), ta.Secret(CANARY), ta.Secret(OTHER)
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(hash(a), hash(b))
        self.assertEqual(len({a, b, c}), 2)
        self.assertNotEqual(a, CANARY, "a Secret is not equal to its text")
        self.assertFalse(a == CANARY)
        self.assertNotEqual(ta.Secret("caf\u00e9\ud800"), a)


# ---------------------------------------------------------------------------- R6: never raises, unknown is None

class NeverRaises(Case):
    EMPTY = ta.GameSide([], None, None, None, None, None, "missing", NOTHING)

    def test_nothing_there(self):
        self.assertEqual(self.f.read(), self.EMPTY)
        self.assertEqual(ta.read_game_side(self.f.live.parent / "no such folder", self.f.data / "nor this", {}),
                         self.EMPTY)
        self.assertEqual(ta.read_game_side(None, None, {}), self.EMPTY)

    def test_odd_arguments(self):
        for live, data, environ in ((12, object(), {}), (b"\x00", 3.5, {}), (self.f.live, self.f.data, 5),
                                    (self.f.live, self.f.data, ["SERVER_GAME_TELEMETRY_ENABLED"]),
                                    ("bad\x00folder", None, {})):
            with self.subTest(live=repr(live), environ=repr(environ)):
                side = ta.read_game_side(live, data, environ)
                self.assertIsInstance(side, ta.GameSide)
                self.assertIn(side.profile, ta.PROFILE_WORDS)
                self.assertEqual(side.candidates, [])

    def test_an_environment_that_fails_to_answer(self):
        class Bad(dict):
            def get(self, *a):
                raise RuntimeError(CANARY)
        self.f.put_profile([("GameTelemetryEnabled", "1")])
        self.assertIs(self.f.read(Bad()).enabled, True)

    def test_failures_inside_give_unknown(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
        self.f.put_cfg("%s = %s\n" % (ta.PASSPHRASE_CVAR, OTHER))
        for target, attr, error in ((ta.winutil, "open_shared", RuntimeError(CANARY)),
                                    (ta.winutil, "open_shared", PermissionError(13, "held")),
                                    (ta.os, "fstat", OSError(5, "no")),
                                    (ta.ET, "fromstring", RecursionError()),
                                    (ta.ET, "fromstring", MemoryError())):
            with self.subTest(attr=attr, error=type(error).__name__):
                with mock.patch.object(target, attr, side_effect=error):
                    side = self.f.read()
                self.assertEqual(side.profile, "unreadable")
                self.assertNotIn(("profile", CANARY), texts(side))
        with mock.patch.object(ta, "_read_game_side", side_effect=ValueError(CANARY)):
            side = self.f.read()
        self.assertEqual(side, ta.GameSide([], None, None, None, None, None, "unreadable", NOTHING))

    def test_a_folder_in_each_file_s_place(self):
        self.f.cfg.mkdir()
        self.f.rescue.mkdir(parents=True)
        side = self.f.read()
        self.assertEqual((side.candidates, side.profile), ([], "missing"))

    def test_deep_nesting_within_the_cap(self):
        data = ('<Attributes><Attr name="%s" value="%s"/>' % (ta.PASSPHRASE_ATTR, CANARY)
                + "<a>" * 20000 + "</a>" * 20000 + "</Attributes>").encode()
        self.f.put_profile(data=data)
        side = self.f.read()
        self.assertIn(side.profile, ("read", "unreadable"))


# ---------------------------------------------------------------------------- R16: opened only when changed

SAME_LENGTH = "canary-walnut-harbos"        # invented, as long as CANARY
ALL_OPENED = ["attributes.xml", "user.cfg", "passphrase.txt"]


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

    def all_three_aged(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")])
        self.f.put_cfg("%s = %s\n%s = 3000\n" % (ta.PASSPHRASE_CVAR, OTHER, ta.PORT[0]))
        self.f.put_rescue(THIRD + "\n")
        for where in (self.f.profile, self.f.cfg, self.f.rescue):
            self.age(where)

    def counted(self, environ=None, around=None):
        """(the GameSide, the names of the files opened, in order) for one call."""
        spy = Spy(around)
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            side = self.f.read(environ)
        return side, [e[1] for e in spy.events if e[0] == "open"]

    def test_t1_unchanged_aged_files_are_not_opened_again(self):
        self.all_three_aged()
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
        self.assertEqual(texts(second), [("profile", CANARY), ("user.cfg", OTHER), ("file", THIRD)])
        self.assertEqual((second.enabled, second.port, second.profile), (True, 3000, "read"))
        self.assertEqual(second.stamp["profile"], (self.f.profile.stat().st_mtime_ns, self.f.profile.stat().st_size))
        self.assertTrue(stats)
        self.assertNotIn(True, stats)

    def test_t2_a_new_passphrase_of_the_same_length(self):
        self.all_three_aged()
        first, _ = self.counted()
        size = self.f.profile.stat().st_size
        self.f.put_profile([(ta.PASSPHRASE_ATTR, SAME_LENGTH), ("GameTelemetryEnabled", "1")])
        self.assertEqual(self.f.profile.stat().st_size, size)
        self.age(self.f.profile, 8)
        side, opened = self.counted()
        self.assertEqual(opened, ["attributes.xml"])
        self.assertEqual(texts(side), [("profile", SAME_LENGTH), ("user.cfg", OTHER), ("file", THIRD)])
        self.assertNotEqual(side.stamp["profile"], first.stamp["profile"])
        self.assertEqual((side.stamp["user.cfg"], side.stamp["file"]), (first.stamp["user.cfg"], first.stamp["file"]))

    def test_t3_a_fresh_write_is_opened_again_and_the_limit_that_stays(self):
        self.all_three_aged()
        self.counted()
        self.f.put_profile([(ta.PASSPHRASE_ATTR, SAME_LENGTH)])     # written now: not settled
        for _ in range(2):
            side, opened = self.counted()
            self.assertEqual(opened, ["attributes.xml"])
            self.assertEqual(texts(side)[0], ("profile", SAME_LENGTH))
        # The stated limit, pinned: content changed with the same write time and size, both aged, is
        # not seen.
        when = self.age(self.f.profile)
        side, opened = self.counted()
        self.assertEqual((opened, texts(side)[0]), (["attributes.xml"], ("profile", SAME_LENGTH)))
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY)])
        os.utime(self.f.profile, ns=(when, when))
        side, opened = self.counted()
        self.assertEqual((opened, texts(side)[0]), ([], ("profile", SAME_LENGTH)))

    def test_t4_a_profile_cut_in_half_is_never_kept(self):
        self.all_three_aged()
        self.counted()
        whole = self.f.profile.read_bytes()
        lib.write(self.f.profile, whole[:len(whole) // 2])
        self.age(self.f.profile, 9)
        for _ in range(2):
            side, opened = self.counted()
            self.assertEqual((side.profile, opened), ("unreadable", ["attributes.xml"]))
            self.assertNotIn(("profile", CANARY), texts(side))
        lib.write(self.f.profile, whole)
        self.age(self.f.profile, 8)
        side, opened = self.counted()
        self.assertEqual((side.profile, opened, texts(side)[0]), ("read", ["attributes.xml"], ("profile", CANARY)))
        side, opened = self.counted()
        self.assertEqual((side.profile, opened), ("read", []))

    def test_t5_a_deleted_profile_is_missing_without_an_open(self):
        self.all_three_aged()
        self.counted()
        whole, st = self.f.profile.read_bytes(), self.f.profile.stat()
        self.f.profile.unlink()
        side, opened = self.counted()
        self.assertEqual((side.profile, opened, side.stamp["profile"]), ("missing", [], None))
        self.assertEqual(texts(side), [("user.cfg", OTHER), ("file", THIRD)])
        # Back again, even with its old write time and size: what was kept did not outlive `missing`.
        lib.write(self.f.profile, whole)
        os.utime(self.f.profile, ns=(st.st_mtime_ns, st.st_mtime_ns))
        side, opened = self.counted()
        self.assertEqual((side.profile, opened, texts(side)[0]), ("read", ["attributes.xml"], ("profile", CANARY)))

    def test_t6_a_failed_stat_opens_the_files_as_today(self):
        self.all_three_aged()
        first, _ = self.counted()
        with mock.patch.object(ta.os, "stat", side_effect=PermissionError(13, "denied")):
            side, opened = self.counted()
        self.assertEqual((opened, side), (ALL_OPENED, first))
        side, opened = self.counted()               # a failed stat dropped what was kept
        self.assertEqual((opened, side), (ALL_OPENED, first))
        side, opened = self.counted()
        self.assertEqual(opened, [])

    def test_t7_no_global_of_the_module_holds_a_passphrase_in_plain(self):
        self.all_three_aged()
        self.counted()
        self.counted()
        self.assertEqual(len(ta._STORE), 3)
        for kept in ta._STORE.values():
            self.assertIsInstance(kept.digest.secret, ta.Secret)
        for name, value in vars(ta).items():
            text = repr(value)
            for word in (CANARY, OTHER, THIRD, "walnut", "vanguard", "lantern"):
                self.assertNotIn(word, text, name)

    def test_t8_the_environment_is_read_at_every_call(self):
        self.all_three_aged()
        debug, external = ta.SWITCHES["debug"][1], ta.SWITCHES["external"][1]
        side, _ = self.counted({debug: "1"})
        self.assertEqual((side.debug, side.external), (True, None))
        side, opened = self.counted({debug: "0", external: "1"})
        self.assertEqual((side.debug, side.external, opened), (False, True, []))
        side, opened = self.counted({})
        self.assertEqual((side.debug, side.external, opened), (None, None, []))

    def test_t9_a_ninth_file_drops_the_least_recently_used(self):
        self.assertEqual(ta.STORE_MAX, 8)
        files = []
        for i in range(ta.STORE_MAX + 1):
            where = self.f.data / ("kept%d.txt" % i)
            lib.write(where, ("canary-%d\n" % i).encode())
            self.age(where)
            files.append(where)
        spy = Spy()
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            for where in files:
                got, _stamp, word = ta._read_kept(where, ta.RESCUE_CAP, ta._rescue_digest)
                self.assertEqual((word, got.secret.reveal()), ("read", "canary-%s" % where.stem[4:]))
            self.assertEqual(list(ta._STORE), [str(w) for w in files[1:]])
            ta._read_kept(files[1], ta.RESCUE_CAP, ta._rescue_digest)   # reused: now the most recent
            ta._read_kept(files[0], ta.RESCUE_CAP, ta._rescue_digest)   # opened again: files[2] goes
        opens = [e[1] for e in spy.events if e[0] == "open"]
        self.assertEqual(opens, [w.name for w in files] + [files[0].name])
        self.assertEqual(list(ta._STORE), [str(w) for w in files[3:] + files[1:2] + files[:1]])


# ---------------------------------------------------------------------------- read_switches (plan T1009 S4a)

class Switches_Only(Case):
    """`read_switches` (plan T1009 stage S4a, R-P7): the switches `read_game_side` gives for the same
    files, no candidate, nothing of the passphrase in what it returns or in what the module keeps, and
    R16's rule (an unchanged file opened once). Every passphrase is invented."""

    age = staticmethod(OpenedOnlyWhenChanged.age)
    all_three_aged = OpenedOnlyWhenChanged.all_three_aged
    counted = OpenedOnlyWhenChanged.counted

    def setUp(self):
        super().setUp()
        ta._forget()
        self.addCleanup(ta._forget)

    def switches(self, environ=None, around=None):
        spy = Spy(around)
        with mock.patch.object(ta.winutil, "open_shared", spy.open_shared):
            side = ta.read_switches(self.f.live, {} if environ is None else environ)
        return side, [e[1] for e in spy.events if e[0] == "open"]

    def test_s1_the_same_switches_as_read_game_side(self):
        cases = [
            ([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1"), ("LocalServicesAccess", "external"),
              ("GameTelemetryTriggerActions", "0"), ("GameTelemetryDebugInfo", "yes")],
             "%s = %s\n%s = 3001\n" % (ta.PASSPHRASE_CVAR, OTHER, ta.PORT[0]), {}),
            ([("GameTelemetryEnabled", "0")], "server.game.telemetry.enabled = 1\n", {"GRPC_CLIENT_SERVER_PORT": "4001"}),
            ([], None, {"SERVER_GAME_TELEMETRY_ENABLED": "off"}),
        ]
        for i, (pairs, cfg, env) in enumerate(cases):
            ta._forget()
            self.f.cfg.unlink(missing_ok=True)
            self.f.put_profile(pairs)
            if cfg is not None:
                self.f.put_cfg(cfg)
            self.f.put_rescue(THIRD + "\n")
            full = ta.read_game_side(self.f.live, self.f.data, env)
            ta._forget()
            only, _ = self.switches(env)
            self.assertEqual(only.candidates, [], i)
            for name in ("enabled", "port", "external", "triggers", "debug", "profile"):
                self.assertEqual(getattr(only, name), getattr(full, name), (i, name))
            self.assertEqual(only.stamp, dict(full.stamp, file=None), "no rescue file is looked for (%d)" % i)
        self.f.profile.unlink()
        self.f.cfg.unlink(missing_ok=True)
        ta._forget()
        side, opened = self.switches()
        self.assertEqual((side.profile, side.enabled, side.port, opened), ("missing", None, None, []))
        self.f.put_profile(data=b"<Attributes><Attr name=")
        self.assertEqual(self.switches()[0].profile, "unreadable")

    def test_s2_a_canary_passphrase_is_in_nothing_it_returns_or_keeps(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")])
        self.f.put_cfg("%s = %s\n%s = 3000\n" % (ta.PASSPHRASE_CVAR, OTHER, ta.PORT[0]))
        self.f.put_rescue(THIRD + "\n")
        for where in (self.f.profile, self.f.cfg, self.f.rescue):
            self.age(where)
        for _ in range(3):
            side, _ = self.switches()
        self.assertEqual((side.enabled, side.port), (True, 3000))
        with ta._STORE_LOCK:
            kept = list(ta._STORE.items())
        self.assertTrue(kept, "the reads are kept (R16)")
        self.assertTrue(all(isinstance(k, tuple) and k[0] == "switches" for k, _ in kept), kept)
        blob = repr(side) + repr(side._asdict()) + repr(kept)
        for name, value in vars(ta).items():
            if not name.startswith("__") and not callable(value) and not isinstance(value, type(ta)):
                blob += repr(value)
        for canary in (CANARY, OTHER, THIRD):
            self.assertNotIn(canary, blob)
        self.assertFalse(any(isinstance(v, ta.Secret) for _, kv in kept for v in (kv.digest.secret,)
                             if kv.digest is not None), "no Secret is kept")

    def test_s3_an_unchanged_file_is_opened_once_over_ten_calls(self):
        self.f.put_profile([(ta.PASSPHRASE_ATTR, CANARY), ("GameTelemetryEnabled", "1")])
        self.f.put_cfg("%s = 3000\n" % ta.PORT[0])
        for where in (self.f.profile, self.f.cfg):
            self.age(where)
        opened = []
        for _ in range(10):
            side, names = self.switches()
            opened += names
        self.assertEqual(sorted(opened), ["attributes.xml", "user.cfg"])
        self.assertEqual((side.enabled, side.port), (True, 3000))
        self.f.put_cfg("%s = 3002\n" % ta.PORT[0])
        self.age(self.f.cfg, 5)
        side, names = self.switches()
        self.assertEqual((names, side.port), (["user.cfg"], 3002), "a changed file is opened again")

    def test_s4_the_two_reads_never_share_a_kept_read(self):
        self.all_three_aged()
        self.switches()
        full, opened = self.counted()
        self.assertEqual(texts(full), [("profile", CANARY), ("user.cfg", OTHER), ("file", THIRD)])
        self.assertEqual(opened, ALL_OPENED, "read_game_side reads its own files: no switches-only read reused")
        only, opened = self.switches()
        self.assertEqual((only.candidates, opened), ([], []), "and the other way: its own kept read")

    def test_s5_never_raises(self):
        with mock.patch.object(ta, "_read", side_effect=RuntimeError("invented")):
            self.f.put_profile([("GameTelemetryEnabled", "1")])
            side = ta.read_switches(self.f.live, {})
        self.assertEqual(side.candidates, [])
        self.assertEqual(ta.read_switches(object(), {}).profile, "missing")


if __name__ == "__main__":
    unittest.main()
