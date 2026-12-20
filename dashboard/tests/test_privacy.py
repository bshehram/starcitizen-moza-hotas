"""Privacy: no file that git would publish under dashboard/ holds a personal value
from the local game logs: any player's name (the user's or anyone else's), the Windows user
name, the PC name, the account id, player and character ids, server shard names, session ids or
server addresses.

The values are learned at run time from every log of the newest builds it can read within a
few seconds (newest first), using every context a name was found in (`sanitize.NAME_CONTEXTS`).
They are never printed: a failure names the kind of value and the file, not the value. The test
skips when there is no local game log (a clone on another machine), and says so on stderr with the
places it looked, as well as in the skip's reason.

The game's LIVE folder is found by `find_live` (T368): `SCDASH_LIVE` first, as
`config.default_live` has it; then the checkout's own place in the game install (the fifth folder
above it); then, for a linked worktree (`.claude/worktrees/<task>`, where the checkout's place is
inside the main checkout), the main checkout's place, named by `git rev-parse --git-common-dir`
(the main checkout's `.git`). Until T368 every worktree skipped the log tests without a word.

A captured word that is a word of the game's own text is not taken for a player's name
(`player_names`, the rule `law.guessable` keeps for the live page): the game writes such words
where a name would stand. On 2026-12-05 an [Error] line of a mission marker named "Player: <an
ordinary notice word>[0]" (player id 0, nobody), and the test then counted that word in 11 files
that quote the game's notices (T365). The user's own handle, from the login line, is kept
whatever it is. The sample maker (`sanitize.Sanitizer`) keeps learning every capture: in a sample,
replacing a game word does no harm, and leaving a real name that happens to be one would.

A PNG is read without its image data (`scannable`, the rule of the privacy scan helper privscan2.py
since T141): the bodies of its IDAT and fdAT chunks are left out, every other byte is scanned raw,
and so is the decompressed text of each zTXt and iTXt chunk. Compressed pixels hold every byte
pattern sooner or later (that helper once found an "e-mail" in a card's image data), and the
screenshots (dashboard/screenshots/) put megabytes of them here, against short learned names. It
fails closed: a compressed text that cannot be read whole is a hit, and a PNG whose chunks cannot
be walked is scanned whole. What a PNG shows on its pixels is checked by eye and, for the
screenshots, through the page's own text when they are made (screenshots/CLAUDE.md)."""
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import sanitize
from scdash import config, law

MIN_LOGS = 15                      # always learn from at least the newest 15 logs, however slow
BUDGET_S = 4.0                     # then go on, newest first, until this long has passed
NAMES = [re.compile(p.encode("utf-8")) for p in sanitize.NAME_CONTEXTS]
OWN_HANDLE = re.compile(rb"(?:User Login Success - Handle|Fully authenticated : handle)\[([^\]]+)\]")     # 4.10's line, 5.0's
GAME_WORDS = law.fixed_words() | law.NOTICE_WORDS   # the stoplist, crimes, jurisdictions, notice words
IDS = {
    "windows user": [rb"username (\S+) signedIn"],
    "pc name": [rb"<Hostname> Name: ([^,\r\n]+), Hostname: ([^\s\]]+)"],
    "account id": [rb"accountId (\d+)"],
    "player or character id": [rb"geid (\d+)", rb"playerGEID=(\d+)", rb"PlayerId\[(\d+)\]",
                               rb"playerId\[(\d+)\]", rb"Local client node \[(\d+)\]"],
    "shard": [rb"shard\[([^\]]+)\]"],
    "session id": [rb"session=([0-9a-f]{16,})", rb"@session:\s+'([^']+)'"],
    "server address": [rb"address\[([\d.]+)\]", rb"remoteAddr=([\d.]+):", rb"localAddr=([\d.]+):"],
}
IDS = {k: [re.compile(p) for p in v] for k, v in IDS.items()}
NOT_SECRET = {"0.0.0.0", "127.0.0.1"}


def logs(live):
    d = config.backups_dir(live)
    found = []
    if d.is_dir():
        found = sorted(d.glob("Game Build*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    gl = config.game_log(live)
    return ([gl] if gl.exists() else []) + found


def learn_names(data, captured, own):
    """Add to `captured` every name-context capture in a log's bytes that `sanitize.is_name`
    accepts, and to `own` the user's handle from its login line."""
    for rx in NAMES:
        for m in rx.finditer(data):
            for g in m.groups():
                v = (g or b"").decode("utf-8", "replace").strip()
                if sanitize.is_name(v):
                    captured.add(v)
    for m in OWN_HANDLE.finditer(data):
        own.add(m.group(1).decode("utf-8", "replace").strip())


def game_word(value):
    """Is the value a word of the game's own text: handle-shaped, but refused by `law.guessable`
    (a stoplist, crime or jurisdiction word, a word of the game's notices, or a plural of one)?"""
    t = law.token(value)
    return (bool(law.HANDLE_RE.match(t)) and any(c.isalpha() for c in t)
            and law.guessable(t, GAME_WORDS) is None)


def player_names(captured, own):
    """The captures that count as player names: all but the words of the game's own text, and
    the user's own handle always."""
    return {v for v in captured if v in own or not game_word(v)}


def _live_above(checkout):
    """The game's LIVE folder for a checkout standing at the repo's place in the game install
    (LIVE/user/client/0/controls/mappings: LIVE is its fifth parent folder), when that folder has a
    Game.log or a logbackups folder; else None. The rule of `config.default_live`, for any checkout."""
    parents = Path(checkout).parents
    if len(parents) > 4:
        live = parents[4]
        if (live / "Game.log").exists() or (live / "logbackups").is_dir():
            return live
    return None


def find_live(checkout=None):
    """(the game's LIVE folder or None, how it was found or where it was looked for). `checkout` is
    the repo's root (default: this checkout's). SCDASH_LIVE first, whatever it names; then the
    checkout's own place; then, when git names another checkout as the main one (a linked worktree:
    `git rev-parse --git-common-dir` gives the main checkout's .git), that checkout's place."""
    env = os.environ.get(config.LIVE_ENV)
    if env:
        return Path(env), "%s names it" % config.LIVE_ENV
    checkout = Path(checkout) if checkout else lib.DASHBOARD.parent
    live = _live_above(checkout)
    if live is not None:
        return live, "the checkout's place in the game install"
    looked = "%s is unset; no Game.log or logbackups five folders above the checkout %s" % (config.LIVE_ENV, checkout)
    try:
        r = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=str(checkout), capture_output=True,
                           timeout=30)
        common = r.stdout.decode("utf-8").strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        common = ""
    if not common:
        return None, looked + "; git named no common git folder for it"
    common = Path(common)
    if not common.is_absolute():
        common = checkout / common
    common = common.resolve()
    if common.name != ".git":
        return None, looked + "; its common git folder %s is not a checkout's .git" % common
    main = common.parent
    if main == checkout.resolve():
        return None, looked + " (it is the main checkout itself)"
    live = _live_above(main)
    if live is not None:
        return live, "the main checkout's place (git's common folder), for the worktree %s" % checkout
    return None, looked + "; nor above its main checkout %s" % main


def identifiers():
    """{kind: set of values}, or None without local logs (`identifiers.why` then says why)."""
    live, how = find_live()
    identifiers.why = how
    if live is None:
        return None
    found = {"player name": set()}
    found.update({k: set() for k in IDS})
    captured, own = set(), set()
    start, read = time.monotonic(), 0
    for path in logs(live):
        if read >= MIN_LOGS and time.monotonic() - start > BUDGET_S:
            break
        try:
            if path.stat().st_size > 32 * 1024 * 1024:
                continue                        # the old error floods hold nothing new, and slowly
            data = path.read_bytes()
        except OSError:
            continue
        read += 1
        learn_names(data, captured, own)
        for kind, rxs in IDS.items():
            for rx in rxs:
                for m in rx.finditer(data):
                    for g in m.groups():
                        v = (g or b"").decode("utf-8", "replace").strip()
                        if len(v) >= 3 and v not in NOT_SECRET and v.strip("0.") != "":
                            found[kind].add(v)
    found["player name"] = player_names(captured, own)
    identifiers.logs_read = read
    identifiers.logs_available = len([p for p in logs(live) if p.stat().st_size <= 32 * 1024 * 1024])
    if not read:
        identifiers.why = "no game log could be read in %s (%s)" % (live, how)
        return None
    found["windows user"].update(v for v in (os.environ.get("USERNAME"), Path.home().name) if v)
    found["pc name"].update(v for v in (os.environ.get("COMPUTERNAME"),) if v)
    return found


def publishable_files():
    """Tracked files plus untracked ones git does not ignore, under dashboard/."""
    root = lib.DASHBOARD.parent
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", "dashboard"],
                             cwd=str(root), capture_output=True, check=True, timeout=60).stdout
        return [root / p for p in out.decode("utf-8").split("\0") if p]
    except (OSError, subprocess.SubprocessError):
        return [p for p in lib.DASHBOARD.rglob("*") if p.is_file()
                and "data" not in p.relative_to(lib.DASHBOARD).parts[:1] and "__pycache__" not in p.parts]


def matcher(kind, values):
    """One pattern per kind: numbers must stand alone, names must be whole words."""
    alts = b"|".join(re.escape(v.encode("utf-8")) for v in sorted(values, key=len, reverse=True))
    if kind in ("account id", "player or character id"):
        return re.compile(rb"(?<!\d)(?:" + alts + rb")(?!\d)")
    return re.compile(rb"(?<![A-Za-z0-9_])(?:" + alts + rb")(?![A-Za-z0-9_])", re.I)


PNG_SIG = b"\x89PNG\r\n\x1a\n"
IMAGE_DATA = (b"IDAT", b"fdAT")
MAX_CHUNK_TEXT = 16 * 1024 * 1024


def _inflate(raw):
    """(bytes, None), or (None, why) for a compressed text that cannot be read whole."""
    d = zlib.decompressobj()
    try:
        out = d.decompress(raw, MAX_CHUNK_TEXT)
    except zlib.error:
        return None, "cannot be decompressed"
    if d.unconsumed_tail:
        return None, "holds more than %d MB of text" % (MAX_CHUNK_TEXT >> 20)
    return out + b"\n" + d.unused_data, None


def png_scannable(data):
    """(bytes, problems) of a PNG: every byte but the bodies of its image-data chunks, then the
    decompressed text of each zTXt and iTXt (and what follows its compressed stream). A problem is a
    compressed text that could not be read whole (the caller counts it as a hit). Raises ValueError
    when the chunks cannot be walked."""
    pos, n, keep, texts, problems = len(PNG_SIG), len(data), [data[:len(PNG_SIG)]], [], []
    while pos < n:
        if pos + 12 > n:
            raise ValueError("a chunk runs past the end of the file")
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        if pos + 12 + length > n:
            raise ValueError("a chunk runs past the end of the file")
        body = data[pos + 8:pos + 8 + length]
        if ctype in IMAGE_DATA:                       # its length and type, a break, its CRC: never its body
            keep += [data[pos:pos + 8], b"\n", data[pos + 8 + length:pos + 12 + length]]
        else:                                         # its body between breaks: a name right after the chunk's
            keep += [data[pos:pos + 8], b"\n", body,  # type ("prVtName") is still a whole word to `matcher`
                     b"\n", data[pos + 8 + length:pos + 12 + length]]
        pos += 12 + length
        _key, _, rest = body.partition(b"\0")
        if ctype == b"zTXt":
            got, why = _inflate(rest[1:]) if rest[:1] == b"\0" else (None, "uses an unknown compression method")
            if why:
                problems.append("zTXt " + why)
            else:
                texts.append(got)
        elif ctype == b"iTXt" and len(rest) >= 2 and rest[0] == 1:
            _lang, _, rest2 = rest[2:].partition(b"\0")
            _tkey, _, txt = rest2.partition(b"\0")
            got, why = _inflate(txt) if rest[1] == 0 else (None, "uses an unknown compression method")
            if why:
                problems.append("iTXt " + why)
            else:
                texts.append(got)
        elif ctype == b"IEND":
            break
    keep.append(data[pos:])                           # bytes after IEND
    return b"".join(keep) + b"\n" + b"\n".join(texts), problems


def scannable(data):
    """(bytes, problems): what the scan reads of a file. A PNG without its image data (above); one
    whose chunks cannot be walked, and any other file, whole."""
    if data.startswith(PNG_SIG):
        try:
            return png_scannable(data)
        except ValueError:
            return data, []
    return data, []


class PrivacyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ids = identifiers()
        cls.why = "no local game log to read identifiers from: " + identifiers.why
        if cls.ids is None:                   # said out loud, not only as an "s" in the run's dots (T368)
            print("\n*** test_privacy: the log tests SKIP, %s ***" % cls.why, file=sys.stderr)

    def test_no_identifier_in_publishable_files(self):
        if self.ids is None:
            self.skipTest(self.why)
        checks = [(kind, matcher(kind, vs)) for kind, vs in self.ids.items() if vs]
        files = publishable_files()
        self.assertTrue(any(p.name == "scdash.py" for p in files), "file list looks wrong")
        hits = []
        for path in files:
            try:
                data, problems = scannable(path.read_bytes())
            except OSError:
                continue
            name = path.relative_to(lib.DASHBOARD.parent).as_posix()
            hits += ["a PNG's compressed text that cannot be read (%s) in %s" % (why, name) for why in problems]
            for kind, rx in checks:
                if rx.search(data):
                    hits.append("%s in %s" % (kind, name))
        self.assertEqual(hits, [], "personal values found (values not shown)")

    def test_identifiers_were_found(self):
        if self.ids is None:
            self.skipTest(self.why)
        for kind in ("player name", "player or character id", "shard", "session id", "server address"):
            self.assertTrue(self.ids[kind], "could not read any %s: the test would be blind" % kind)
        # A long history holds dozens of other players' names, so few names there means the
        # contexts broke. A fresh install has one short session: 3 names on 2026-11-27, the day
        # a Windows reinstall emptied logbackups. Hold the bar only once there is a history.
        if identifiers.logs_read >= 10:
            self.assertGreater(len(self.ids["player name"]), 20, "too few names learned: contexts broken?")

    def test_a_slow_machine_still_learns_from_the_minimum(self):
        if self.ids is None:
            self.skipTest(self.why)
        global BUDGET_S
        saved, BUDGET_S = BUDGET_S, 0.0                 # as if the clock ran out at once
        try:
            identifiers()
        finally:
            BUDGET_S = saved
        self.assertGreaterEqual(identifiers.logs_read, min(MIN_LOGS, identifiers.logs_available))


class FindLive(unittest.TestCase):
    """`find_live` on folders of its own (T368): a game install's layout in a temporary folder, its
    repo at the game's place with a linked worktree under .claude/worktrees/, and a repo outside any
    game install. Git makes the worktree (`--orphan`, so no commit is needed); no real LIVE folder is
    read."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="scdash-findlive-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)   # no commit: git wrote no read-only object
        cls.live = cls.tmp / "LIVE"
        cls.main = cls.live / "user" / "client" / "0" / "controls" / "mappings"
        cls.elsewhere = cls.tmp / "clone" / "mappings"
        cls.live.mkdir()
        (cls.live / "Game.log").write_bytes(b"")
        cls.worktree = cls.main / ".claude" / "worktrees" / "T1"
        cls.other_tree = cls.elsewhere / ".claude" / "worktrees" / "T1"

        def git(*args):
            try:
                r = subprocess.run(["git"] + list(args), capture_output=True, timeout=60)
            except OSError:
                raise unittest.SkipTest("git is not installed")
            if r.returncode != 0:
                raise AssertionError("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")))
        for repo, tree in ((cls.main, cls.worktree), (cls.elsewhere, cls.other_tree)):
            repo.mkdir(parents=True)
            git("-C", str(repo), "init", "-q")
            git("-C", str(repo), "worktree", "add", "-q", "--orphan", "-b", "t1", str(tree))
        # A repo whose git folder is kept apart (`git init --separate-git-dir`) in a folder not named
        # .git, standing at the repo's place in another game install (LIVE2): git names that folder
        # as the common one for the repo and its worktree, and its parent is no checkout.
        cls.live2 = cls.tmp / "LIVE2"
        cls.store = cls.live2 / "user" / "client" / "0" / "controls" / "mappings" / "store"
        cls.apart = cls.tmp / "apart" / "mappings"
        cls.apart_tree = cls.apart / ".claude" / "worktrees" / "T1"
        cls.store.parent.mkdir(parents=True)
        (cls.live2 / "Game.log").write_bytes(b"")
        cls.apart.parent.mkdir()
        git("init", "-q", "--separate-git-dir", str(cls.store), str(cls.apart))
        git("-C", str(cls.apart), "worktree", "add", "-q", "--orphan", "-b", "t1", str(cls.apart_tree))
        cls.plain = cls.tmp / "plain"
        cls.plain.mkdir()

    def find(self, checkout, live_env=None):
        env = {k: v for k, v in os.environ.items() if k != config.LIVE_ENV}
        if live_env is not None:
            env[config.LIVE_ENV] = str(live_env)
        with mock.patch.dict(os.environ, env, clear=True):
            return find_live(checkout)

    def test_a_worktree_finds_live_through_its_main_checkout(self):
        live, how = self.find(self.worktree)
        self.assertEqual(live, self.live.resolve())
        self.assertIn("main checkout", how)

    def test_the_main_checkout_finds_its_own_place(self):
        self.assertEqual(self.find(self.main), (self.live, "the checkout's place in the game install"))

    def test_scdash_live_comes_first(self):
        for checkout in (self.worktree, self.main, self.plain):
            self.assertEqual(self.find(checkout, live_env=self.plain), (self.plain, "SCDASH_LIVE names it"))

    def test_a_worktree_of_a_clone_outside_the_game_says_where_it_looked(self):
        live, why = self.find(self.other_tree)
        self.assertIsNone(live)
        self.assertIn(str(self.other_tree), why)
        self.assertIn("nor above its main checkout %s" % self.elsewhere.resolve(), why)

    def test_a_clone_outside_the_game_and_a_folder_git_does_not_know(self):
        live, why = self.find(self.elsewhere)
        self.assertIsNone(live)
        self.assertIn("it is the main checkout itself", why)
        live, why = self.find(self.plain)
        self.assertIsNone(live)
        self.assertIn("git named no common git folder", why)

    def test_a_common_git_folder_not_named_dot_git_names_no_checkout(self):
        """T368's review, finding F3: the common git folder of a repo made with --separate-git-dir is
        the folder it names, and that folder's parent is no checkout, even where it stands at the
        repo's place in a game install (LIVE2 here): neither the repo nor its worktree finds LIVE2."""
        for checkout in (self.apart, self.apart_tree):
            live, why = self.find(checkout)
            self.assertIsNone(live, "%s: %s" % (checkout, why))
            self.assertIn("its common git folder %s is not a checkout's .git" % self.store.resolve(), why)

    def test_a_skip_says_why_on_stderr_and_in_its_reason(self):
        out = io.StringIO()
        why = "SCDASH_LIVE is unset; looked at nothing (a test)"
        with mock.patch.object(sys.modules[__name__], "find_live", return_value=(None, why)), \
                mock.patch.object(sys, "stderr", out):
            result = unittest.TestResult()
            # a loader of its own: `-k` (a class run alone, as run_parallel splits a file) sets its
            # patterns on the default loader, which then loads none of PrivacyTest's tests
            unittest.TestLoader().loadTestsFromTestCase(PrivacyTest).run(result)
        self.assertIn("*** test_privacy: the log tests SKIP, no local game log to read identifiers from: " + why,
                      out.getvalue())
        self.assertEqual(sorted(reason for _test, reason in result.skipped),
                         ["no local game log to read identifiers from: " + why] * 3)


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def _png(*chunks):
    ihdr = _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 3, 0, 0, 0))
    return PNG_SIG + ihdr + b"".join(chunks) + _chunk(b"IEND", b"")


class PngRule(unittest.TestCase):
    """A PNG is scanned without its image data, and every other part of it is still scanned."""

    VALUES = ("Zed_Invented", "Quill_Invented")

    def found(self, data):
        got, problems = scannable(data)
        return [v for v in self.VALUES if matcher("player name", {v}).search(got)], problems

    def test_a_value_in_a_text_chunk_is_found_and_one_inside_the_image_data_is_not(self):
        data = _png(_chunk(b"tEXt", b"Comment\0made by Zed_Invented"), _chunk(b"IDAT", b"\0Quill_Invented\0"))
        self.assertEqual(self.found(data), (["Zed_Invented"], []))
        self.assertTrue(matcher("player name", {"Quill_Invented"}).search(data), "read raw, the image data is a hit")

    def test_compressed_text_is_read_and_one_that_cannot_be_is_a_problem(self):
        z = _png(_chunk(b"zTXt", b"Comment\0\0" + zlib.compress(b"by Zed_Invented")))
        self.assertEqual(self.found(z), (["Zed_Invented"], []))
        i = _png(_chunk(b"iTXt", b"Comment\0\x01\x00en\0\0" + zlib.compress(b"by Quill_Invented")))
        self.assertEqual(self.found(i), (["Quill_Invented"], []))
        bad = _png(_chunk(b"zTXt", b"Comment\0\0not zlib at all"))
        self.assertEqual(len(self.found(bad)[1]), 1, "it fails closed")

    def test_other_chunks_a_png_that_cannot_be_walked_and_other_files_are_read_whole(self):
        priv = _png(_chunk(b"prVt", b"Zed_Invented"), _chunk(b"fdAT", b"\0\0\0\1Quill_Invented"))
        self.assertEqual(self.found(priv)[0], ["Zed_Invented"])
        cut = _png(_chunk(b"IDAT", b"\0Quill_Invented\0"))[:-6]     # its IEND cut short
        self.assertEqual(self.found(cut)[0], ["Quill_Invented"], "a PNG cut short is scanned whole")
        after = _png(_chunk(b"IDAT", b"Quill_Invented")) + b" Zed_Invented"
        self.assertEqual(self.found(after)[0], ["Zed_Invented"], "bytes after IEND")
        self.assertEqual(self.found(b"plain Quill_Invented text")[0], ["Quill_Invented"])


class NameLearning(unittest.TestCase):
    """T365: a word of the game's own text standing where a name would is not learned as one
    (it then hit 11 files that quote the game's notices); a handle is, and so is the user's own
    handle whatever it is. Runs without game logs: the log text here is invented in the real
    lines' shapes."""

    MARKER = ("<2026-11-26T23:20:00.000Z> [Error] <CObjectiveMarkerComponent::RemoveFromPlayerDataBank> "
              "MissionObjectiveMarker_10001[10001] - Player: %s[0] has no ObjectDataBank "
              "[Team_MissionFeatures][Missions]")

    def learned(self, *lines):
        captured, own = set(), set()
        learn_names("\r\n".join(lines).encode("utf-8"), captured, own)
        return player_names(captured, own)

    def test_a_notice_word_in_a_name_context_is_not_a_name(self):
        for word in ("Pending", "Offline", "Disconnected"):
            self.assertIn(word.lower(), law.NOTICE_WORDS, "the probe must be a notice word")
            self.assertNotIn(word.lower(), sanitize.NOT_NAMES, "the probe must pass is_name")
            self.assertEqual(self.learned(self.MARKER % word), set(), word)

    def test_a_stoplist_word_and_a_plural_of_a_game_word_are_not_names(self):
        self.assertEqual(self.learned(self.MARKER % "Officer", self.MARKER % "Beacons"), set())

    def test_a_handle_in_the_same_line_is_still_learned(self):
        self.assertEqual(self.learned(self.MARKER % "Quill_Invented", self.MARKER % "Pending"),
                         {"Quill_Invented"})

    def test_the_users_own_handle_is_kept_even_when_it_is_a_game_word(self):
        login = ("<2026-11-26T23:11:39.902Z> [Notice] <Legacy login response> [CIG-net] "
                 "User Login Success - Handle[Pending] - Time[1]")
        self.assertEqual(self.learned(login, self.MARKER % "Offline"), {"Pending"})

    def test_a_name_that_is_not_handle_shaped_is_still_learned(self):
        line = "<2026-11-26T23:13:40.877Z> [Notice] <X> killer 'Zed.Invented' [1]"
        self.assertEqual(self.learned(line), {"Zed.Invented"})


class SanitizerTest(unittest.TestCase):
    def test_every_name_context_is_replaced(self):
        lines = [
            '<2026-11-26T23:11:39.902Z> [Notice] <Legacy login response> [CIG-net] User Login Success - Handle[Zed_Invented] - Time[1]',
            '<2026-11-26T23:13:40.877Z> [Notice] <Actor Position Divergence> [Quill_Invented] [AI 0] diverging 7.6m',
            '<2026-11-26T23:13:40.877Z> [Error] <Trying to QT when not in Idle> Location: X, User: Vex_Invented, Client: Zed_Invented, Current State: 10,',
            '<2026-11-26T23:13:40.877Z> [Notice] <CEntity::OnOwnerRemoved - unblock removal> Moving zone hosted child id = 204741593437 name = Moss_Invented to unblock removal',
        ]
        san = sanitize.Sanitizer()
        san.learn("\n".join(lines))
        out = "\n".join(san.line(x) for x in lines)
        for name in ("Zed_Invented", "Quill_Invented", "Vex_Invented", "Moss_Invented"):
            self.assertNotIn(name, out)
        self.assertEqual(san.leftovers(out), [])


if __name__ == "__main__":
    unittest.main()
