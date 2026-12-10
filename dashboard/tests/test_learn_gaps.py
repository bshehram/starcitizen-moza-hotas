"""T416: a name written with gap characters is read as the same name without them.

A player's name becomes "seen" when a notice, an objective or a contract title of a known shape is
read and its slot passes the handle test. Before T416 both tests read the text with its gap
characters in (words.GAP, T391), so a name written with one was not learned and a shape whose fixed
words held one was not read: the name was published as written. Now every shape test and the handle
test read the bare view of the text (gap characters out), and every text that is kept stays as
written, so the scrubber still sees its gap characters (dashboard/CLAUDE.md, "Interfaces from stage
1"; the design is .claude/scbot/notes/T416/DESIGN.md, revision 2).

The cases are named as the design names them: C1 to C20, each in a test's name; the placements of a
gap character are p1 to p12 (`PLACEMENTS`). C1 to C19 and p1 to p11 are the T416 design's; C20 (a
tip with a gap character between its colon and the space, requirement LR16), C16 read over the whole
table (LR17) and p12 (a gap character between a colon and its space) come from T438's rulings
(.claude/scbot/notes/T438/RULINGS.md); C16's check that the guard's sub-contract names are the ones
the lookup reads (no leading zero, ASCII digits) comes from review T455 (T459). Every character is built with chr() here and every name
is invented. The tests of a case that leaked before T416 assert what shows or what is learned and
read none of the new names (`words.bare`, `events.KEPT_FIELDS`), so run against the code before
T416 they fail by their own assertion; only C14 and the table check of C9 (b) read them. The same
holds for C20's first test against the code before T438.
"""
import copy
import dataclasses
import json
import random
import re
import tempfile
import unittest
from pathlib import Path

import scdash_testlib  # noqa: F401  (puts dashboard/ on the path, as every test file does)
from scdash import events as E
from scdash import law
from scdash import refdata
from scdash.words import GAP
from test_review3 import Lines, everything, notice

NAME, SEEN_NAME = "Bob_Pilot", "Zed_Owner"
D, K, H, F = chr(0x07), chr(0x200B), chr(0x00AD), chr(0x3164)
FSI, PDI = chr(0x2068), chr(0x2069)
# The gap characters a case runs with, as (the one put before, the one put after): D dropped, B the
# bidi isolates a text layout puts around an inserted name (dropped), K and H kept invisible, F kept
# invisible and a word character to \w and \b.
KINDS = {"D": (D, D), "B": (FSI, PDI), "K": (K, K), "H": (H, H), "F": (F, F)}
TWO = {"D": KINDS["D"], "K": KINDS["K"]}
US, NEL = chr(0x1F), chr(0x85)                  # two of the seven white-space gap characters (L6)

MID = "e0000302-0000-4000-8000-000000000302"     # a contract of another kind
BEACON = "e0000401-0000-4000-8000-000000000401"
UNKNOWN = "e0000402-0000-4000-8000-000000000402"  # a contract not placed
BOUNTY = "e0000403-0000-4000-8000-000000000403"
MARKER = ("[Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: missionId [%s], "
          "generator name [%s], contract [%s] [Team_X]")
SEEN = notice("%s has joined the party." % SEEN_NAME)      # learns Zed_Owner
OTHER_KIND = "Contract Accepted: Deliver Cargo to Lorville"


# ------------------------------------------------------------------ placements (DESIGN section 7)

def _first_fixed(s, a):
    """a inside the first word of s that is not the name."""
    words = s.split(" ")
    for i, w in enumerate(words):
        if NAME not in w and SEEN_NAME not in w and len(w) >= 2:
            words[i] = w[:len(w) // 2] + a + w[len(w) // 2:]
            break
    return " ".join(words)


def _every_fixed(s, a):
    """a inside every word of s that is not a name."""
    return " ".join(w if NAME in w or SEEN_NAME in w or len(w) < 2 else w[:len(w) // 2] + a + w[len(w) // 2:]
                    for w in s.split(" "))


PLACEMENTS = {
    "p1": lambda s, a, z: s.replace(NAME, "Bob" + a + "_Pilot"),          # inside the slot
    "p2": lambda s, a, z: s.replace(NAME, a + NAME),                      # before it
    "p3": lambda s, a, z: s.replace(NAME, NAME + z),                      # after it
    "p4": lambda s, a, z: s.replace(NAME, a + NAME + z),                  # on both sides
    "p5": lambda s, a, z: _first_fixed(s, a),                             # inside the first fixed word
    "p6": lambda s, a, z: _every_fixed(s, a),                             # inside every fixed word
    "p7": lambda s, a, z: a + s,                                          # at the start of the text
    "p8": lambda s, a, z: s + z,                                          # at its end
    "p9": lambda s, a, z: s.replace(" ", " " + a + " "),                  # between two spaces, at every space
    "p10": lambda s, a, z: a + " " + s,                                   # before the text, with a space
    "p11": lambda s, a, z: s + " " + z,                                   # after it, with a space
    "p12": lambda s, a, z: s.replace(": ", ":" + a + " "),                # between a colon and its space (T438)
}
ALL = tuple(PLACEMENTS)


def frame(line, f):
    """The notice line with f() applied to the notice's own text."""
    a = line.index('"') + 1
    b = line.index(': " [1]')
    return line[:a] + f(line[a:b]) + line[b:]


def placed(line, p, pair):
    a, z = pair
    return frame(line, lambda s: PLACEMENTS[p](s, a, z))


# ------------------------------------------------------------------ reading and comparing

def read(lines):
    g = Lines()
    for x in lines:
        g.add(x)
    return g.read()


def one(s):
    """Gap characters out and runs of spaces made one: how a stored text is compared with the plain
    text's (at p9 to p11 a kept text holds ' <g> ' as written)."""
    return re.sub(" +", " ", GAP.sub("", s or "")).strip()


def view(r):
    """What "as the plain text" compares: the feed, the contracts' titles and objectives, the names
    learned, the two withheld counts."""
    st = r.state
    feed = [one(x["text"]) for x in st.to_dict()["feed"]]
    cs = sorted((one(c["title"]), tuple(one(o["text"]) for o in c["objectives"])) for c in st.contracts.values())
    return feed, cs, sorted(st._others), st.session["withheld"], st.session["withheld_tips"]


def public(r, full=False):
    """Every public output of the reader, gap characters taken out: the state, the feed lines not
    yet taken, and with `full` every view's payload, the summary and the timeline."""
    st = r.state
    out = json.dumps(st.to_dict(), ensure_ascii=False) + json.dumps(r.take_lines(), ensure_ascii=False)
    if full:
        out += everything(r)
    return GAP.sub("", out)


def show(s):
    """A text with its gap characters written as <U+XXXX>, for a failure message."""
    return "".join(c if GAP.match(c) is None else "<U+%04X>" % ord(c) for c in s)


def stored(st):
    """Every stored title, objective and feed text, as written."""
    return ([c["title"] or "" for c in st.contracts.values()]
            + [o["text"] for c in st.contracts.values() for o in c["objectives"]] + [x["text"] for x in st.feed])


def player_objective_sample(rx):
    """The plain text of an objective shape, its slot filled with NAME."""
    t = rx.pattern.strip("^$").replace(r"(\S{1,100})", NAME).replace(r"(\S{1,100}?)", NAME)
    return t.replace(r"(.{1,200}?)", "Drake Cutlass").replace(r"\.?", ".").replace(".{1,200}", "Lorville")


class GapCase(unittest.TestCase):
    maxDiff = 2000

    def as_plain(self, lines, plain, full=False, label=""):
        """The lines read as the plain lines: the same view, and the name shows in no public output
        unless it shows for the plain lines too."""
        rg, rp = read(lines), read(plain)
        self.assertEqual(view(rg), view(rp), label)
        got, want = public(rg, full), public(rp, full)
        for name in (NAME, SEEN_NAME):
            if name not in want:
                self.assertNotIn(name, got, "%s: the name shows" % label)
        return rg

    def bulk(self, runs):
        """runs: (label, lines, plain lines). Every one as the plain text; the first failures named."""
        bad, cache = [], {}
        for label, lines, plain in runs:
            key = tuple(plain)
            if key not in cache:
                rp = read(plain)
                cache[key] = (view(rp), public(rp))
            want, pub = cache[key]
            rg = read(lines)
            got, gpub = view(rg), public(rg)
            shows = [n for n in (NAME, SEEN_NAME) if n in gpub and n not in pub]
            if got != want or shows:
                bad.append("%s: %s%s" % (label, "shows %s " % shows if shows else "",
                                         "" if got == want else "got %r want %r" % (got, want)))
        self.assertEqual(bad[:4], [], "%d of %d differ from the plain text" % (len(bad), len(runs)))

    def hidden(self, lines, name, holds=None):
        """No public output shows `name` (gap characters out first); `holds`: some stored title,
        objective or feed text still holds that character."""
        r = read(lines)
        texts = stored(r.state)
        self.assertNotIn(name, public(r, full=True))
        if holds is not None:
            self.assertTrue(any(holds in s for s in texts), [show(s) for s in texts])
        return r


# ------------------------------------------------------------------ C1

class HandleTest(GapCase):
    def test_c1_token_learnable_guessable(self):
        """C1: the handle test reads a word without its gap characters, p1 to p4, each kind."""
        gw = law.fixed_words()
        for kind, pair in KINDS.items():
            for p in ("p1", "p2", "p3", "p4"):
                w = PLACEMENTS[p](NAME, *pair)
                with self.subTest(kind=kind, p=p):
                    self.assertEqual(law.token(w), NAME)
                    self.assertEqual(law.learnable(w, gw), NAME)
                    self.assertEqual(law.guessable(w, gw), NAME)


# ------------------------------------------------------------------ C2, C3

def c2_contexts(t):
    """The four contexts of C2 for the objective text t: (label, lines, index of the objective line)."""
    return (("not placed", [notice("New Objective: " + t, UNKNOWN, "o1")], 0),
            ("beacon", [notice("Contract Accepted: Medical Rescue", BEACON), notice("New Objective: " + t, BEACON, "o1")], 1),
            ("bounty", [notice("Contract Accepted: Pro Tem Suspect Apprehension", BOUNTY),
                        notice("Objective Complete: " + t, BOUNTY, "o1")], 1),
            ("placed later", [notice("New Objective: " + t, BEACON, "o1"), notice("Contract Accepted: Medical Rescue", BEACON)], 0))


def with_gaps(lines, at, p, pair):
    return [placed(x, p, pair) if i == at else x for i, x in enumerate(lines)]


class ObjectiveTest(GapCase):
    def test_c2_objective_shapes_every_placement(self):
        """C2: each of the 14 objective shapes, not placed, in a beacon, in a player bounty and in a
        contract placed afterwards (_look_again), p1 to p12, each kind: as the plain text."""
        self.assertEqual(len(law.PLAYER_OBJECTIVES), 14)
        runs = []
        for _key, rx, _words, _who in law.PLAYER_OBJECTIVES:
            t = player_objective_sample(rx)
            self.assertTrue(rx.match(t), t)
            for label, lines, at in c2_contexts(t):
                for kind, pair in KINDS.items():
                    for p in ALL:
                        runs.append(("%s %s %s %s" % (t, label, kind, p), with_gaps(lines, at, p, pair), lines))
        self.bulk(runs)

    def test_c2_placed_later_hides_the_name_before_the_placement(self):
        """C2: in a contract placed afterwards no feed line from before the placement shows the name."""
        for kind, pair in KINDS.items():
            line = placed(notice("New Objective: Rescue Bob_Pilot", BEACON, "o1"), "p1", pair)
            r = read([line, notice("Contract Accepted: Medical Rescue", BEACON)])
            self.assertNotIn(NAME, public(r, full=True), kind)
            self.assertIn(NAME, r.state._others, kind)

    def test_c2_nameless_objective_in_a_beacon(self):
        """C2: the game's nameless objective with a gap character is shown as written, not counted."""
        for kind, (a, _z) in KINDS.items():
            text = "Stay at Current Loc" + a + "ation."
            r = read([notice("Contract Accepted: Medical Rescue", BEACON), notice("New Objective: " + text, BEACON, "o1")])
            objs = [o["text"] for c in r.state.contracts.values() for o in c["objectives"]]
            self.assertEqual(objs, [text], kind)
            self.assertEqual(r.state.session["withheld"], 0, kind)

    def test_c3_optional_prefix(self):
        """C3: OPT<g>IONAL:, OPTIONAL:<g> and OPTIONAL: <g>, not placed and in a beacon: as the plain
        text, the feed line with "OPTIONAL: "."""
        for kind, (a, _z) in KINDS.items():
            for t in ("OPT%sIONAL: Rescue Bob_Pilot" % a, "OPTIONAL:%s Rescue Bob_Pilot" % a,
                      "OPTIONAL: %sRescue Bob_Pilot" % a):
                for plain in ([notice("New Objective: OPTIONAL: Rescue Bob_Pilot", UNKNOWN, "o1")],
                              [notice("Contract Accepted: Medical Rescue", BEACON),
                               notice("New Objective: OPTIONAL: Rescue Bob_Pilot", BEACON, "o1")]):
                    lines = plain[:-1] + [plain[-1].replace("OPTIONAL: Rescue Bob_Pilot", t)]
                    r = self.as_plain(lines, plain, label="%s %s" % (kind, show(t)))
                    self.assertTrue(any("OPTIONAL: " in x["text"] for x in r.state.to_dict()["feed"]), show(t))


# ------------------------------------------------------------------ C4, C5

class ContractTest(GapCase):
    def objective_for(self, title):
        return "Rescue Bob_Pilot" if title in law.BEACON_TITLES else "Locate Bob_Pilot"

    def test_c4_titles(self):
        """C4: each of the 16 player contract titles with a gap character inside and at its end."""
        self.assertEqual(len(law.PLAYER_CONTRACT_TITLES), 16)
        for title in sorted(law.PLAYER_CONTRACT_TITLES):
            want = law.player_contract({"title": title})
            for kind, (a, z) in KINDS.items():
                for t in (title[:len(title) // 2] + a + title[len(title) // 2:], title + z):
                    with self.subTest(title=show(t), kind=kind):
                        self.assertEqual(law.player_contract({"title": t}), want)
                        r = read([notice("Contract Accepted: " + t, BEACON),
                                  notice("New Objective: " + self.objective_for(title), BEACON, "o1")])
                        self.assertIn(NAME, r.state._others)
                        self.assertNotIn(NAME, public(r, full=True))

    def test_c4_marker_names(self):
        """C4: marker names with a gap character, one or a run of 250, inside or before the name."""
        for kind, (a, _z) in KINDS.items():
            for g in (a, a * 250):
                for gen, con, obj in (("Beacon" + g + "ContractGenerator", "Revive" + g + "Beacon", "Rescue Bob_Pilot"),
                                      (g + "BeaconContractGenerator", g + "ReviveBeacon", "Rescue Bob_Pilot"),
                                      ("NorthRock_Bounty_General_P" + g + "VP", "NorthRock_P" + g + "VP", "Locate Bob_Pilot")):
                    with self.subTest(kind=kind, run=len(g), gen=show(gen)[:60]):
                        r = read([MARKER % (BEACON, gen, con), notice("New Objective: " + obj, BEACON, "o1")])
                        st = r.state
                        self.assertIn(NAME, st._others)
                        self.assertNotIn(NAME, public(r, full=True))
                        for c in st.contracts.values():
                            for n in (c.get("internal"), c.get("giver")):
                                self.assertLessEqual(len(n or ""), 200)

    def test_c4_player_contract_by_itself(self):
        """C4: law.player_contract with a whole name holding a run of 250; a title of gap characters
        alone and no marker is no title."""
        for kind, (a, _z) in KINDS.items():
            self.assertEqual(law.player_contract({"title": None, "internal": "Revive" + a * 250 + "Beacon",
                                                  "giver": None}), "beacon", kind)
            self.assertIsNone(law.player_contract({"title": a, "internal": None, "giver": None}), kind)

    def test_c5_player_bounty_titles(self):
        """C5: both player bounty title shapes through the four contract notices, p1 to p12."""
        runs = []
        for t in ("Apprehend Suspect: Bob_Pilot", "Escapee Bounty Assignment: Bob_Pilot"):
            for k in ("Accepted", "Complete", "Failed", "Withdrawn"):
                plain = [notice("Contract %s: %s" % (k, t), BOUNTY)]
                for kind, pair in KINDS.items():
                    for p in ALL:
                        runs.append(("%s %s %s %s" % (k, t, kind, p), [placed(plain[0], p, pair)], plain))
        self.bulk(runs)

    def test_c5_suspect_colon(self):
        """C5: Apprehend Suspect<g>: Bob_Pilot."""
        for kind, (a, _z) in KINDS.items():
            self.as_plain([notice("Contract Accepted: Apprehend Suspect%s: Bob_Pilot" % a, BOUNTY)],
                          [notice("Contract Accepted: Apprehend Suspect: Bob_Pilot", BOUNTY)], full=True, label=kind)


# ------------------------------------------------------------------ C6

# One plain sample for each of NOTICE_KINDS, in its order.
KIND_SAMPLES = [
    "Contract Accepted: Escort Bob_Pilot home", "Contract Complete: Escort Bob_Pilot home",
    "New Objective: Rescue Bob_Pilot", "Objective Complete: Rescue Bob_Pilot",
    "Contract Failed: Escort Bob_Pilot home", "Contract Withdrawn: Escort Bob_Pilot home",
    "Objective Failed: Rescue Bob_Pilot", "Objective Withdrawn: Rescue Bob_Pilot",
    "Awarded 1,500 aUEC", "CrimeStat Rating Increased", "Crime Committed: Homicide against Bob_Pilot",
    "Bob_Pilot committed Homicide against you", "Fined 1,500 UEC", "Vehicle Impounded: Drake Cutter",
    "Monitored Space Down", "Joined hangar queue. Your place: 3. Max. estimated wait: 42.5 s",
    "Hangar Request Completed", "2 Refinery Work Orders have been Completed at ARC-L1 Station",
    "Received Blueprint: Karna Rifle", "Quantum Travel: Your destination is obstructed",
    "Entered Hurston Dynamics Jurisdiction", "Entering Armistice Zone", "Entered Monitored Space",
    "You have joined channel 'Drake Cutter : Bob_Pilot'.", "You have left the channel 'Drake Cutter : Bob_Pilot'.",
    "Incapacitated: Seek medical attention", "Standby, Local Emergency Services Are En Route",
    "Severe Injury Detected - Torso - Tier 1 Treatment Required", "Regeneration - Location Set",
    "Medical Bed: Regeneration location set", "Cargo Transfer Complete",
    "Cargo Transfer Interrupted: Loading Area Obstruction", "Cargo Repossessed: Failure to Collect",
    "Entering Hostile Territory - Caution Advised",
]
# The field of each class that is kept as the notice wrote it (DESIGN 5.4's table), by class name:
# compared with its gap characters out. Every other field must equal the plain sample's exactly.
KEPT_BY_NAME = {"ContractAccepted": "title", "ContractComplete": "title", "ContractFailed": "title",
                "ContractWithdrawn": "title", "ObjectiveNew": "text", "ObjectiveComplete": "text",
                "ObjectiveFailed": "text", "ObjectiveWithdrawn": "text", "Impounded": "vehicle",
                "RefineryDone": "station", "BlueprintReceived": "name", "Jurisdiction": "name",
                "ChannelJoined": "name", "ChannelLeft": "name", "Injury": "part"}
BASE_FIELDS = {f.name for f in dataclasses.fields(E.Event)}


def last_event(lines):
    return read(lines).events[-1]


def fields_of(ev):
    return {f.name: getattr(ev, f.name) for f in dataclasses.fields(ev) if f.name not in BASE_FIELDS}


class NoticeKindTest(GapCase):
    def test_c6_samples_cover_every_kind(self):
        """C6: each sample is read by its own entry of NOTICE_KINDS, one sample an entry."""
        self.assertEqual(len(KIND_SAMPLES), len(E.NOTICE_KINDS))
        for i, s in enumerate(KIND_SAMPLES):
            text = E.notice_text(s + ": ")
            self.assertFalse(any(rx.match(text) for rx, _w in E.BEFORE_KINDS), s)
            first = next(j for j, (rx, _m) in enumerate(E.NOTICE_KINDS) if rx.match(text))
            self.assertEqual(first, i, s)

    def test_c6_every_kind_with_gaps_in_its_fixed_words(self):
        """C6: the event class and every field not kept equal the plain sample's; a kept field equals
        it with its gap characters out (`Awarded 1<g>,500 aUEC` is 1500)."""
        for s in KIND_SAMPLES:
            want = last_event([notice(s)])
            for kind, (a, _z) in KINDS.items():
                for p in ("p5", "p6"):
                    t = PLACEMENTS[p](s, a, a)
                    with self.subTest(sample=show(t), kind=kind):
                        got = last_event([notice(t)])
                        self.assertEqual(type(got).__name__, type(want).__name__)
                        kept = KEPT_BY_NAME.get(type(got).__name__)
                        g, w = fields_of(got), fields_of(want)
                        if kept:
                            self.assertEqual(GAP.sub("", g.pop(kept)), w.pop(kept))
                        self.assertEqual(g, w)

    def test_c6_amount_and_crimestat(self):
        """C6: two named examples of the design."""
        for kind, (a, _z) in KINDS.items():
            ev = last_event([notice("Awarded 1%s,500 aUEC" % a)])
            self.assertEqual((type(ev).__name__, getattr(ev, "amount", None)), ("Reward", 1500.0), kind)
            ev = last_event([notice("CrimeStat Rating Incr%seased" % a)])
            self.assertEqual((type(ev).__name__, getattr(ev, "up", None)), ("CrimeStat", True), kind)


# ------------------------------------------------------------------ C7, C8

# The notice samples of the design's probe 3 (.claude/scbot/notes/T416/probes/probe3_samples.py):
# the crime and charge notices, the ship channel notices, the "Please rate" toast and the named
# notices (C7), then the toasts, the bare name, the one-word notice and the five families (C8).
N = NAME
NAMED_SAMPLES = [
    "Crime Committed: Homicide against %s" % N, "%s committed Homicide against you" % N,
    "Party member %s committed Homicide against you" % N,
    "You have joined channel 'Drake Cutter : %s'." % N, "You have left the channel 'Drake Cutter : %s'." % N,
    "Contract Complete: Your Medical Rescue contract's complete. Please rate %s." % N,
    "Victim: %s" % N, "Trespassing on %s's Private Property" % N, "WARNING: %s's Private Property. Enter at own risk" % N,
    "You have joined %s's party." % N, "You have joined the group 'Wolves : %s'." % N,
    "You have joined the channel 'Drake Cutter Two : %s' now" % N,
    "You have left the group 'Wolves : %s'." % N, "You have left the channel 'Drake Cutter : %s' now" % N,
    "You have been kicked from the group 'Wolves : %s'." % N, "You have been kicked from the channel 'Drake Cutter : %s'." % N,
    "%s has joined the party." % N, "%s has joined the channel 'Drake Cutter : Zed_Owner'." % N,
    "%s has left the party." % N, "%s has left the channel 'Drake Cutter : Zed_Owner'." % N,
    "%s has been kicked from the party." % N, "%s has been kicked from the channel 'Drake Cutter : Zed_Owner'." % N,
    "%s has declined invitation to party." % N, "%s has invited you to their party." % N, "%s has accepted your invitation." % N,
    "The invitation you sent to %s has timed out." % N, "Target player invited to channel 'Drake Cutter : %s'." % N,
    "%s invited to party." % N, "%s is now party leader." % N, "%s is already in a party." % N,
    "Created channel 'Drake Cutter : %s'." % N, "The channel 'Drake Cutter : %s' has been disbanded." % N,
    "Comms Channel Joined: Drake Cutter : %s" % N, "Comms Channel Disconnected: Drake Cutter : %s" % N,
    "Invited to Comms Channel: Drake Cutter : %s" % N, "Hail Target: %s" % N,
    "%s has sent you a contact request." % N, "You have added %s to your Contacts." % N, "Sent contact request to %s" % N,
    "%s has granted you access to their hangar. Go now" % N, "%s has revoked your access to their hangar." % N,
    "Initiated by party leader %s." % N, "Party launch received from party leader %s. Join" % N,
    "%s is already in your instance." % N, "%s connected." % N, "%s disconnected." % N, "%s canceled their join queue." % N,
    "Join queue canceled by party leader %s." % N, "%s has started to QT to your current location." % N,
    "Quantum Travel Calibration Started By %s" % N, "Quantum Travel Calibration Complete By %s" % N,
    "Quantum Travel Calibration Cancelled By %s" % N, "%s is starting to calibrate coordinates towards Lorville." % N,
    "%s has completed calibrating coordinates towards Lorville." % N, "%s has failed to calibrate coordinates towards Lorville." % N,
    "%s wants to send you 500 aUEC" % N, "%s has sent you: 500 aUEC" % N, "You sent %s: 500 aUEC" % N,
    "Your transfer to %s has failed to send." % N, "The transfer from %s has failed." % N,
    "%s accepted your Medical Rescue contract." % N, "%s has arrived at your location." % N,
    "Combat Assistance Request From: %s. Payment: 500" % N, "Rescue Beacon Activated By: %s. Payment: 500. Distance: 2 km." % N,
    "%s accepted the Rescue Beacon and is 2 km away." % N, "Your Medical Rescue contract's complete. Please rate %s." % N,
]
TOAST_SAMPLES = [
    "New Member Joined: %s has joined the party." % N, "Friend Request: %s" % N,
    "Friend Added: you and %s are friends" % N, N,
    "%s committed Homicide against your ship" % N, "%s has joined the wing leader" % N,
    "The party of %s is full" % N, "Transfer Sent by %s" % N, "A beacon was set by %s" % N,
]
NOTICE_PLACEMENTS = ("p1", "p4", "p5", "p6", "p9", "p10", "p11", "p12")


class NamedNoticeTest(GapCase):
    def run_samples(self, samples):
        runs = []
        for s in samples:
            for kind, pair in KINDS.items():
                for p in NOTICE_PLACEMENTS:
                    runs.append(("%s %s %s" % (s, kind, p), [placed(notice(s), p, pair)], [notice(s)]))
        self.bulk(runs)

    def test_c7_named_notices(self):
        """C7: the named notices, the crime and charge notices, the ship channel notices and the
        "Please rate" toast, at p1, p4, p5, p6, p9, p10, p11, p12, each kind: as the plain text."""
        self.assertEqual(len(NAMED_SAMPLES), 66)
        self.run_samples(NAMED_SAMPLES)

    def test_c7_ship_channel_name_is_kept(self):
        """C7: in the ship channel notices at p6 the ship's name is as written (a kept piece)."""
        for kind, (a, _z) in KINDS.items():
            for s in NAMED_SAMPLES[3:5]:
                ev = last_event([notice(_every_fixed(s, a))])
                self.assertIn(type(ev).__name__, ("ChannelJoined", "ChannelLeft"), kind)
                self.assertEqual((ev.name, ev.owner), ("Dr%sake Cut%ster" % (a, a), NAME), kind)

    def test_c8_toasts_bare_name_one_word_families(self):
        """C8: the toasts, the bare name under a title, the one-word notice and the five family
        samples, at p1, p4, p5, p6, p9, p10, p11, p12, each kind: as the plain text."""
        self.run_samples(TOAST_SAMPLES)


# ------------------------------------------------------------------ C9

KEPT_SAMPLES = {  # class name: (text with <g> as %(g)s in its fixed words and K in the kept field, field, piece)
    "ContractAccepted": ("Con%(g)stract Accepted: Deliver Car%(k)sgo home", "title", "Deliver Car%(k)sgo home"),
    "ContractComplete": ("Con%(g)stract Complete: Deliver Car%(k)sgo home", "title", "Deliver Car%(k)sgo home"),
    "ContractFailed": ("Con%(g)stract Failed: Deliver Car%(k)sgo home", "title", "Deliver Car%(k)sgo home"),
    "ContractWithdrawn": ("Con%(g)stract Withdrawn: Deliver Car%(k)sgo home", "title", "Deliver Car%(k)sgo home"),
    "ObjectiveNew": ("New Obj%(g)sective: Deliver Car%(k)sgo", "text", "Deliver Car%(k)sgo"),
    "ObjectiveComplete": ("Objec%(g)stive Complete: Deliver Car%(k)sgo", "text", "Deliver Car%(k)sgo"),
    "ObjectiveFailed": ("Objec%(g)stive Failed: Deliver Car%(k)sgo", "text", "Deliver Car%(k)sgo"),
    "ObjectiveWithdrawn": ("Objec%(g)stive Withdrawn: Deliver Car%(k)sgo", "text", "Deliver Car%(k)sgo"),
    "Impounded": ("Vehi%(g)scle Impounded: Drake Cut%(k)ster", "vehicle", "Drake Cut%(k)ster"),
    "RefineryDone": ("A Refinery Work Order has been Comp%(g)sleted at ARC%(k)s-L1", "station", "ARC%(k)s-L1"),
    "BlueprintReceived": ("Recei%(g)sved Blueprint: Karna Ri%(k)sfle", "name", "Karna Ri%(k)sfle"),
    "Jurisdiction": ("Ent%(g)sered Hurston Dyn%(k)samics Jurisdiction", "name", "Hurston Dyn%(k)samics"),
    "ChannelJoined": ("You have jo%(g)sined channel 'Drake Cut%(k)ster : Bob_Pilot'.", "name", "Drake Cut%(k)ster"),
    "ChannelLeft": ("You have le%(g)sft the channel 'Drake Cut%(k)ster : Bob_Pilot'.", "name", "Drake Cut%(k)ster"),
    "Injury": ("Sev%(g)sere Injury Detected - Tor%(k)sso - Tier 1 Treatment Required", "part", "Tor%(k)sso"),
}


class KeptPieceTest(GapCase):
    def test_c9a_kept_title_and_objectives_beside_a_seen_name(self):
        """C9 (a): with Zed_Owner seen, the stored title or objective still holds its U+0007 and no
        public output shows the name (guards LR5 and LR8: mutants M5, M19, M21)."""
        z = SEEN_NAME
        for kind, (a, _z) in TWO.items():
            for label, lines in (
                    ("title", [notice("Con%stract Accepted: Escort%s%s home" % (a, D, z), MID)]),
                    ("objective not placed", [notice("New Obj%sective: Meet%s%s" % (a, D, z), UNKNOWN, "o1")]),
                    ("objective, another kind", [notice(OTHER_KIND, MID), notice("New Obj%sective: Meet%s%s" % (a, D, z), MID, "o1")]),
                    ("a word of the game in the slot", [notice("New Obj%sective: Locate and neutralize Pilots at Camp%s%s" % (a, D, z),
                                                               UNKNOWN, "o1")]),
                    ("OPTIONAL:", [notice("New Objective: OPTIONAL: Meet%s%s" % (D, z), UNKNOWN, "o1")]),
                    ("OPT<g>IONAL:", [notice("New Objective: OPT%sIONAL: Meet%s%s" % (a, D, z), UNKNOWN, "o1")])):
                with self.subTest(kind=kind, case=label):
                    self.hidden([SEEN] + lines, z, holds=D)

    def test_c9b_each_kept_field_is_the_piece_as_written(self):
        """C9 (b): each class's kept field is cut from the notice as written, gap characters in."""
        for name, (text, field, piece) in KEPT_SAMPLES.items():
            for kind, (a, _z) in TWO.items():
                with self.subTest(cls=name, kind=kind):
                    ev = last_event([notice(text % {"g": a, "k": K})])
                    self.assertEqual(type(ev).__name__, name)
                    self.assertEqual(getattr(ev, field), piece % {"k": K})

    def test_c9b_gap_characters_at_the_sides_of_a_kept_field_stay_out(self):
        """C9 (b): a kept field runs from its first character to its last; the gap characters at its
        sides are not in it (DESIGN 5.1, T391's rule for a span; mutant M6, the piece cut one long)."""
        for name, (text, field, piece) in KEPT_SAMPLES.items():
            inner = piece % {"k": K}
            for kind, (a, _z) in TWO.items():
                with self.subTest(cls=name, kind=kind):
                    t = (text % {"g": a, "k": K}).replace(inner, a + inner + a)
                    ev = last_event([notice(t)])
                    self.assertEqual(type(ev).__name__, name)
                    self.assertEqual(getattr(ev, field), inner)

    def test_c9b_table_against_the_design(self):
        """C9 (b): KEPT_FIELDS names the design's fields and groups, and each group is the one its
        NOTICE_KINDS pattern fills the field from (reads the new name)."""
        want = {getattr(E, n): f for n, f in KEPT_BY_NAME.items()}
        self.assertEqual({c: f for c, (f, _g) in E.KEPT_FIELDS.items()}, want)
        groups = {"RefineryDone": 2, "Injury": 2}
        self.assertEqual({c.__name__: g for c, (_f, g) in E.KEPT_FIELDS.items()},
                         {n: groups.get(n, 1) for n in KEPT_BY_NAME})

    def test_c9c_nameless_notice_kept_as_written(self):
        """C9 (c): the nameless notice Party cre<g>ated keeps its gap character, and is counted and
        flagged as Party created is (mutant M20)."""
        for kind, (a, _z) in TWO.items():
            r = self.hidden([notice("Party cre%sated" % a)], NAME, holds=a)
            self.assertIn("Party cre%sated" % a, [x["text"] for x in r.state.feed], kind)
            self.as_plain([notice("Party cre%sated" % a)], [notice("Party created")], label=kind)
            ev = last_event([notice("Party cre%sated" % a)])
            self.assertEqual((type(ev).__name__, ev.text, ev.hint), ("Notice", "Party cre%sated" % a, False))


# ------------------------------------------------------------------ C10, C11, C12, C18

class MarkupTest(GapCase):
    def test_c10_split_markup(self):
        """C10: markup that a gap character split is read as the text without the markup."""
        for kind, (a, _z) in TWO.items():
            for lines, plain in (
                    ([notice("New Objective: Rescue <E%sM4>Bob_Pilot</EM4>" % a, UNKNOWN, "o1")],
                     [notice("New Objective: Rescue Bob_Pilot", UNKNOWN, "o1")]),
                    ([notice("<E%sM4>New Objective: Rescue Bob_Pilot" % a, UNKNOWN, "o1")],
                     [notice("New Objective: Rescue Bob_Pilot", UNKNOWN, "o1")]),
                    ([notice("[B%sP] Contract Accepted: Apprehend Suspect: Bob_Pilot" % a, BOUNTY)],
                     [notice("Contract Accepted: Apprehend Suspect: Bob_Pilot", BOUNTY)]),
                    ([notice("<EM4>New Obj%sective: Rescue Bob_Pilot</EM4>" % a, UNKNOWN, "o1")],
                     [notice("New Objective: Rescue Bob_Pilot", UNKNOWN, "o1")])):
                with self.subTest(kind=kind, text=show(lines[0])[60:140]):
                    self.as_plain(lines, plain, full=True)

    def test_c11_trailing_colon(self):
        """C11: a colon with a gap character after it is taken off as the trailing colon. The title and
        the objective of a contract of another kind are kept as written, so a colon left on shows
        there (mutant M11); the objective not placed is worded either way."""
        for kind, (a, _z) in TWO.items():
            self.as_plain([notice("New Objective: Rescue Bob_Pilot:%s" % a, UNKNOWN, "o1")],
                          [notice("New Objective: Rescue Bob_Pilot", UNKNOWN, "o1")], full=True, label=kind)
            self.as_plain([notice("Contract Accepted: Deliver Cargo to Lorville:%s" % a, MID),
                           notice("New Objective: Deliver the cargo:%s" % a, MID, "o1")],
                          [notice(OTHER_KIND, MID), notice("New Objective: Deliver the cargo", MID, "o1")], label=kind)

    def test_c12_fails_closed(self):
        """C12: a text that is no shape bare but is one as written gets the feed line it got before
        T416, never its text as written (mutants M7, M8)."""
        for kind, (a, _z) in TWO.items():
            r = read([notice("Bob_Pilot%scommitted Homicide against%syou" % (a, a))])
            self.assertEqual(r.state.feed[-1]["text"], E.REDACTED, kind)
            self.assertNotIn(NAME, public(r, full=True))
            r = read([notice("Victim: %s" % a)])
            self.assertEqual(r.state.feed[-1]["text"], "Victim: someone", kind)

    def test_c18_seen_name_behind_split_markup(self):
        """C18: with Zed_Owner seen, a title or objective with split markup before the name keeps the
        markup's gap character and none of its own characters; the two plain notices are kept as
        they were before T416; the name shows nowhere (mutant M18)."""
        z = SEEN_NAME
        for kind, (a, _z) in TWO.items():
            with self.subTest(kind=kind, case="title"):
                r = self.hidden([SEEN, notice("Contract Accepted: Escort<E%sM4>%s home" % (a, z), MID)], z)
                self.assertEqual([c["title"] for c in r.state.contracts.values()], ["Escort%s%s home" % (a, z)])
            with self.subTest(kind=kind, case="objective"):
                r = self.hidden([SEEN, notice("New Objective: Meet<E%sM4>%s" % (a, z), UNKNOWN, "o1")], z)
                objs = [o["text"] for c in r.state.contracts.values() for o in c["objectives"]]
                self.assertEqual(objs, ["Meet%s%s" % (a, z)])
            for text in ("Hello<E%sM4>%s there" % (a, z), "Hello[B%sP]%s there" % (a, z)):
                with self.subTest(kind=kind, case=show(text)):
                    self.hidden([SEEN, notice(text)], z)
                    ev = last_event([SEEN, notice(text)])
                    self.assertEqual((type(ev).__name__, ev.text), ("Notice", text))


# ------------------------------------------------------------------ C13

ORACLE_CHARS = [chr(c) for c in (0x07, 0x1B, 0x7F, 0x9F, 0x61C, 0x200E, 0x202E, 0x2066, 0x2069, 0x200B, 0x200D,
                                 0xFEFF, 0xAD, 0x34F, 0xFE0F, 0x3164, 0xE0041)]


def oracle_cases():
    """The 150 cases of the design's oracle (.claude/scbot/notes/T416/proto/oracle.py)."""
    cases = [[notice(s)] for s in NAMED_SAMPLES + TOAST_SAMPLES]
    for _key, rx, _words, _who in law.PLAYER_OBJECTIVES:
        t = player_objective_sample(rx)
        cases.append([notice("New Objective: " + t, UNKNOWN, "o1")])
        cases.append([notice("Contract Accepted: Medical Rescue", BEACON), notice("New Objective: OPTIONAL: " + t, BEACON, "o1")])
        cases.append([notice("Contract Accepted: Pro Tem Suspect Apprehension", BOUNTY), notice("Objective Complete: " + t, BOUNTY, "o1")])
        cases.append([notice("New Objective: " + t, BEACON, "o1"), notice("Contract Accepted: Medical Rescue", BEACON)])
    for t in ("Apprehend Suspect: Bob_Pilot", "Escapee Bounty Assignment: Bob_Pilot"):
        for k in ("Accepted", "Complete", "Failed", "Withdrawn"):
            cases.append([notice("Contract %s: %s" % (k, t), BOUNTY)])
    cases += [[notice(OTHER_KIND, MID), notice("New Objective: Protect Bob_Pilot", MID, "o1")],
              [notice("Awarded 1,500 aUEC", MID)], [notice("Fined 1500 UEC")], [notice("Vehicle Impounded: Drake Cutter")],
              [notice("Entered Hurston Dynamics Jurisdiction")], [notice("CrimeStat Rating Increased")],
              [notice("Severe Injury Detected - Torso - Tier 1 Treatment Required")], [notice("Received Blueprint: Karna Rifle")],
              [notice("A Refinery Work Order has been Completed at ARC-L1")], [notice("Party created")],
              [notice("Squad Invite: Accept Invitation?")]]
    return cases


def oracle_view(r):
    st = r.state
    feed = [GAP.sub("", x["text"]) for x in st.to_dict()["feed"]]
    cs = sorted((GAP.sub("", c["title"] or ""), tuple(GAP.sub("", o["text"]) for o in c["objectives"]))
                for c in st.contracts.values())
    return feed, cs, sorted(st._others), st.session["withheld"], st.session["withheld_tips"]


class OracleTest(GapCase):
    def run_oracle(self, seed, rounds=6):
        rnd = random.Random(seed)

        def inject(s):
            spots = [i for i in range(1, len(s)) if s[i - 1] != " " and s[i] != " "]
            for i in sorted(rnd.sample(spots, min(len(spots), rnd.randint(1, 6))), reverse=True):
                s = s[:i] + rnd.choice(ORACLE_CHARS) * rnd.randint(1, 2) + s[i:]
            return s

        cases = oracle_cases()
        self.assertEqual(len(cases), 150)
        bad, n = [], 0
        for case in cases:
            want = oracle_view(read(case))
            for _ in range(rounds):
                lines = [frame(x, inject) for x in case]
                n += 1
                r = read(lines)
                got = oracle_view(r)
                shows = NAME in public(r) and NAME not in public(read(case))
                if got != want or shows:
                    bad.append("%s: got %r want %r" % ([show(x)[100:200] for x in lines], got, want))
        self.assertEqual(n, 900)
        self.assertEqual(bad[:3], [], "%d of %d differ" % (len(bad), n))

    def test_c13_every_placement_seed_1(self):
        """C13: the oracle, seed 1: 900 texts with 1 to 6 runs of gap characters read as the plain."""
        self.run_oracle(1)

    def test_c13_every_placement_seed_2(self):
        """C13: the oracle, seed 2."""
        self.run_oracle(2)


# ------------------------------------------------------------------ C14

class BareViewTest(unittest.TestCase):
    def test_c14_no_gap_character_same_object(self):
        """C14: a text with no gap character comes back as the same object, with None (LR11)."""
        from scdash.words import bare
        for t in ("A  B ", " lead", "Rescue Bob_Pilot", "", "  "):
            b, at = bare(t)
            self.assertIs(b, t)
            self.assertIsNone(at)

    def test_c14_the_design_examples(self):
        """C14: the two examples of DESIGN 5.1, and a text of gap characters only."""
        from scdash.words import bare
        t = "Res" + D + "cue " + K + " Bob" + K + "_Pilot" + D
        self.assertEqual(bare(t), ("Rescue Bob_Pilot", [0, 1, 2, 4, 5, 6, 7, 10, 11, 12, 14, 15, 16, 17, 18, 19]))
        t = " " + D + " A  B" + K + "C " + D + " "
        self.assertEqual(bare(t), ("A BC", [3, 4, 6, 8]))
        self.assertEqual(bare(D + K), ("", []))

    def test_c14_spaces_beside_gap_characters(self):
        """C14: p9 to p11 by themselves (mutant M2: a double, a leading, a trailing space kept)."""
        from scdash.words import bare
        for a in (D, K, H, F, FSI):
            self.assertEqual(bare("a " + a + " b"), ("a b", [0, 1, 4]))
            self.assertEqual(bare(a + " a b"), ("a b", [2, 3, 4]))
            self.assertEqual(bare("a b " + a), ("a b", [0, 1, 2]))
            t = "New Objective: Rescue Bob_Pilot".replace(" ", " " + a + " ")
            b, at = bare(t)
            self.assertEqual(b, "New Objective: Rescue Bob_Pilot")
            self.assertEqual("".join(t[i] for i in at), b)


# ------------------------------------------------------------------ C15, C16

def player_kind_places(data):
    """Every dict in a contracts table, at any depth, whose `kind` is one of law.PLAYER_KINDS, as
    (path, dict), the path being the keys and list indexes from the top. `_meta` is not searched."""
    out, todo = [], [((k,), v) for k, v in data.items() if k != "_meta"]
    while todo:
        path, node = todo.pop()
        if isinstance(node, dict):
            if node.get("kind") in law.PLAYER_KINDS:
                out.append((path, node))
            todo.extend((path + (k,), v) for k, v in node.items())
        elif isinstance(node, list):
            todo.extend((path + (i,), v) for i, v in enumerate(node))
    return sorted(out, key=lambda x: [str(p) for p in x[0]])


def guard_contract_names(data, name):
    """The names `beacon_guard_problems` checks for the row contracts[name]: the row's own name and,
    when the row has `subs` n, each sub-contract's, <name>_0 to <name>_<n-1>, written as the
    reference builder writes its sub-contract rows ("%s_%d") and as RefData.contract reads a
    sub-contract's index (refdata.SUB_RE: ASCII digits, no leading zero; T459)."""
    subs = data["contracts"][name].get("subs")
    return [name] + ["%s_%d" % (name, i) for i in range(subs if isinstance(subs, int) else 0)]


def beacon_guard_problems(data):
    """LR17 (T438): one line per place of `player_kind_places` that a marker name read bare could
    miss, each starting with the place (`contracts/Invented_Haul_A/also/0: ...`); [] when there is
    none. The lookup (refdata.contract) reads marker names as written, and law.player_contract
    knows a beacon by BEACON_MARKER_RE as written or bare, so a player kind is safe only where that
    pattern also matches every name the lookup gives it under:
    (a) a row contracts[X]: X, and when the row has `subs` n, every sub-contract name X_0 to X_<n-1>;
    (b) a row generators[G]: G;
    (c) an entry of a row's `also` list, contracts[X]["also"][i]: its `generator`, or X and every
        sub-contract name of X as in (a).
    A player kind anywhere else (a title, a title pattern, a rule, a type, a key not known today)
    is a problem."""
    def ok(name):
        return isinstance(name, str) and law.BEACON_MARKER_RE.match(name) is not None

    def contract_names(name):               # the row's name and each sub-contract's (<name>_<n>)
        return guard_contract_names(data, name)

    problems = []
    for path, row in player_kind_places(data):
        where = "/".join(str(p) for p in path)
        if len(path) == 2 and path[0] == "contracts":
            bad = [n for n in contract_names(path[1]) if not ok(n)]
            if bad:
                problems.append("%s: BEACON_MARKER_RE does not match %s" % (where, ", ".join(bad)))
        elif len(path) == 2 and path[0] == "generators":
            if not ok(path[1]):
                problems.append("%s: BEACON_MARKER_RE does not match the generator's name" % where)
        elif len(path) == 4 and path[0] == "contracts" and path[2] == "also":
            if not ok(row.get("generator")) and not all(ok(n) for n in contract_names(path[1])):
                problems.append("%s: BEACON_MARKER_RE matches neither the entry's generator nor every "
                                "name of its contract" % where)
        else:
            problems.append("%s: a player kind in a place the guard does not know" % where)
    return problems


SB = law.PLAYER_KINDS[0]
BASE_TABLE = {   # the shape of reference/contracts.json, a few invented rows; `_meta` is never searched
    "_meta": {"kind": SB}, "types": {}, "titles": {}, "title_patterns": [], "rules": [],
    "generators": {"BeaconContractGenerator": {"kind": SB, "view": "mission"},
                   "Invented_Hauling": {"kind": "hauling", "view": "cargo"}},
    "contracts": {"ReviveBeacon": {"kind": SB, "generator": "BeaconContractGenerator", "view": "mission"},
                  "Invented_Haul_A": {"kind": "hauling", "generator": "Invented_Hauling", "view": "cargo"}},
}


def _also(generator):
    return [{"generator": generator, "view": "mission", "kind": SB}]


INVENTED_TABLES = [   # (label, the number of problems, the change made to a copy of BASE_TABLE)
    ("the base table", 0, lambda d: None),
    ("a contracts row with no beacon's name", 1,
     lambda d: d["contracts"].update(Invented_Medical_Assist={"kind": SB})),
    ("a generators row", 1, lambda d: d["generators"].update(Invented_Assist_Generator={"kind": SB})),
    ("a titles row", 1, lambda d: d["titles"].update({"Invented Assistance": {"kind": SB}})),
    ("a title_patterns row", 1, lambda d: d["title_patterns"].append({"kind": SB, "pattern": "^Invented .+$"})),
    ("a rules row", 1, lambda d: d["rules"].append({"kind": SB, "pattern": "(?i)invented"})),
    ("an also entry, an invented generator", 1,
     lambda d: d["contracts"]["Invented_Haul_A"].update(also=_also("Invented_Assist_Generator"))),
    ("an also entry, the beacon generator", 0,
     lambda d: d["contracts"]["Invented_Haul_A"].update(also=_also("BeaconContractGenerator"))),
    ("an also entry under a beacon-named row", 0,
     lambda d: d["contracts"]["ReviveBeacon"].update(also=_also("Invented_Assist_Generator"))),
    ("the same, the row with subs 2 (the row and its also entry)", 2,
     lambda d: d["contracts"]["ReviveBeacon"].update(subs=2, also=_also("Invented_Assist_Generator"))),
    ("a beacon row with subs 2 (ReviveBeacon_0 is no match)", 1,
     lambda d: d["contracts"]["ReviveBeacon"].update(subs=2)),
    ("ServiceBeaconInvented with subs 2", 0,
     lambda d: d["contracts"].update(ServiceBeaconInvented={"kind": SB, "subs": 2})),
    ("a player kind under types", 1, lambda d: d["types"].update(Invented={"name": "Invented", "kind": SB})),
    ("a player kind under a key not known today", 1,
     lambda d: d["contracts"]["Invented_Haul_A"].update(variants={"x": {"kind": SB}})),
]


class WhiteSpaceAndReferenceTest(GapCase):
    def test_c15_white_space_gap_characters_stay_spaces(self):
        """C15: U+001F and U+0085 in a notice are a space, as before T416 (L6, LR12, mutant M16)."""
        for w in (US, NEL):
            for text, want in (("Rescue Bob%s_Pilot" % w, "Rescue Bob _Pilot"),
                               ("Rescue%sBob_Pilot" % w, "Rescue the target"),
                               ("Res%scue Bob_Pilot" % w, "Res cue Bob_Pilot")):
                r = read([notice("New Objective: " + text, UNKNOWN, "o1")])
                objs = [o["text"] for c in r.state.contracts.values() for o in c["objectives"]]
                self.assertEqual(objs, [want], "U+%04X %s" % (ord(w), want))

    def test_c16_the_real_table_gives_player_kinds_only_under_beacon_names(self):
        """C16 (LR14, read whole by T438's LR17): in reference/contracts.json every place that gives
        a kind of law.PLAYER_KINDS is one a marker name read bare still reaches."""
        path = Path(__file__).resolve().parents[1] / "reference" / "contracts.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(player_kind_places(data))
        self.assertEqual(beacon_guard_problems(data), [])

    def test_c16_the_guard_names_exactly_the_sub_contracts_the_lookup_reads(self):
        """C16 (T459, review T455): the names the guard checks for a row with `subs` are the names
        RefData.contract gives that row's entry, no more. Before T459 the lookup read a
        sub-contract's index as one to three digits of any script, through int(), so X_00, X_01,
        X_000 and the digits of other scripts (U+0661, U+FF11, U+0966) reached the row's kind
        though the guard checked none of them, and a beacon row whose X_0 just fits
        BEACON_MARKER_RE's 80 word characters gave the player kind to X_00, a name the pattern does
        not match. Each table has one invented row,
        read by RefData from a contracts.json in a temporary folder (the reference is not copied):
        one with 12 sub-contracts, so a two-digit index of another script ("1" and U+0660, ten) is
        in range, and the beacon row with 3."""
        endings = ["00", "01", "02", "000", "002", "010", "3", "12", "1000",
                   chr(0x661), chr(0xFF11), chr(0x966), "0" + chr(0x661), "1" + chr(0x660)]
        for name, subs in (("ServiceBeaconInvented", 12), ("ServiceBeacon" + "A" * 78, 3)):
            row = {"kind": SB, "view": "mission", "generator": "BeaconContractGenerator", "src": "game", "subs": subs}
            data = {"contracts": {name: row}, "generators": {}, "titles": {}, "title_patterns": [],
                    "rules": [], "types": {}}
            guarded = guard_contract_names(data, name)
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "contracts.json").write_text(json.dumps(data), encoding="utf-8")
                ref = refdata.RefData(folder=tmp)
                got = {n: ref.contract(n) for n in guarded + [name + "_" + e for e in endings]}
                self.assertEqual(ref.loaded, ["contracts"])
            with self.subTest(row=name[:24], length=len(name)):
                self.assertEqual(beacon_guard_problems(data), [])
                leaks = sorted(n for n, info in got.items()
                               if info["kind"] in law.PLAYER_KINDS and not law.BEACON_MARKER_RE.match(n))
                self.assertEqual(leaks, [], "a player kind under a name BEACON_MARKER_RE does not match")
                read = sorted(n for n, info in got.items() if info["how"] in ("contract", "sub-contract"))
                self.assertEqual(read, sorted(guarded), "names the lookup gives the row's entry")

    def test_c16_the_guard_can_fail(self):
        """C16: the guard on invented tables, built in memory from a small base table (no file is
        written, the reference is not copied): each way a player kind can sit outside a beacon's
        names gives its problems, and each allowed place gives none."""
        for label, want, change in INVENTED_TABLES:
            data = copy.deepcopy(BASE_TABLE)
            change(data)
            with self.subTest(table=label):
                problems = beacon_guard_problems(data)
                self.assertEqual(len(problems), want, problems)
                for line in problems:
                    self.assertRegex(line, r"^(contracts|generators|titles|title_patterns|rules|types)/.+: ")


# ------------------------------------------------------------------ C17, C19

class EndToEndTest(GapCase):
    def test_c17_each_exit(self):
        """C17: a name learned from a beacon objective written with gap characters is hidden in a
        later plain title, through every public output and the feed lines."""
        for kind, (a, z) in KINDS.items():
            r = read([notice("Contract Accepted: Medical Rescue", BEACON),
                      notice("New Obj%sective: Res%scue Bob%s_Pilot" % (a, a, z), BEACON, "o1"),
                      notice("Contract Accepted: Escort Bob_Pilot home", MID)])
            self.assertNotIn(NAME, GAP.sub("", everything(r)), kind)
            self.assertNotIn(NAME, GAP.sub("", json.dumps(r.take_lines(), ensure_ascii=False)), kind)

    def test_c19_the_bare_reading_wins(self):
        """C19: a notice that is one shape bare and a family's cue as written is read as its plain
        text, and the name SHOWS, as it does for the plain text. This pins limit L9 of the design on
        purpose (the bare reading is asked first, P5; mutant M23): do not "fix" it."""
        for kind, (a, _z) in TWO.items():
            for lines, plain in (
                    ([notice("Con%stract Accepted: Bob_Pilot has joined the party" % a, MID)],
                     [notice("Contract Accepted: Bob_Pilot has joined the party", MID)]),
                    ([notice("Ent%sered Bob_Pilot's party Jurisdiction" % a)],
                     [notice("Entered Bob_Pilot's party Jurisdiction")]),
                    ([notice(OTHER_KIND, MID), notice("New Obj%sective: Bob_Pilot committed theft" % a, MID, "o1")],
                     [notice(OTHER_KIND, MID), notice("New Objective: Bob_Pilot committed theft", MID, "o1")])):
                with self.subTest(kind=kind, text=show(lines[-1])[60:130]):
                    r = self.as_plain(lines, plain)
                    self.assertIn(NAME, public(read(lines)))
                    self.assertEqual((r.state.session["withheld"], sorted(r.state._others)), (0, []))


# ------------------------------------------------------------------ C20 (T438, LR16)

TOPIC = "Trading Tip"
TIP_LONG = "%s says the best prices are found at the far station today"
TIP_LATER = "%s says the best prices are found at the far station: today"   # a second ': ' further on
TIP_CUE = "Bob_Pilot has joined the party and wants to fly with you today"


class TipTest(GapCase):
    """C20: a tip ("Topic: a long sentence") is never shown. A gap character between its colon and
    the space takes the ': ' out of the text as written, so before T438 the bare view was a tip, the
    text as written was not, and the notice was shown whole as a plain notice, a name in it too. Now
    the plain notice it ends as is a tip when either reading's tip test says so (LR16)."""

    def test_c20_a_tip_with_a_gap_character_after_its_colon(self):
        """C20: the tip at the colon, each kind, the sentence with and without a later ': ', and with
        a name seen before: as the plain text (no feed line, the name in no public output)."""
        for kind, (a, _z) in KINDS.items():
            for sentence in (TIP_LONG, TIP_LATER):
                with self.subTest(kind=kind, sentence=sentence[-12:]):
                    self.as_plain([notice("%s:%s %s" % (TOPIC, a, sentence % NAME))],
                                  [notice("%s: %s" % (TOPIC, sentence % NAME))], full=True)
            with self.subTest(kind=kind, seen=True):
                self.as_plain([SEEN, notice("%s:%s %s" % (TOPIC, a, TIP_LONG % SEEN_NAME))],
                              [SEEN, notice("%s: %s" % (TOPIC, TIP_LONG % SEEN_NAME))], full=True)

    def test_c20_a_shape_found_as_written_still_stands(self):
        """C20: a shape the as-written reading finds is not made a tip (mutants M25, M28): a family's
        cue in the sentence is the family's neutral line, counted as withheld and not as a tip; a
        reward whose bare view is no shape and a tip (the gap character glues "aUEC" to the next
        word) is the reward as written, and keeps its amount."""
        for kind, (a, _z) in TWO.items():
            with self.subTest(kind=kind, text="a family's cue"):
                r = read([notice("%s:%s %s" % (TOPIC, a, TIP_CUE))])
                feed, _cs, _others, withheld, tips = view(r)
                self.assertEqual((feed[-1], withheld, tips), (E.REDACTED_PARTY, 1, 0))
                self.assertNotIn(NAME, public(r, full=True))
            with self.subTest(kind=kind, text="a reward"):
                r = read([notice("Awarded 1500 aUEC%sbonus: this is a long sentence of more than forty "
                                 "characters" % a)])
                self.assertEqual(view(r)[0][-1], "Awarded 1,500 aUEC")

    def test_c20_a_tip_only_as_written_stays_a_tip(self):
        """C20: a text that is a tip only as written (30 gap characters make its sentence long
        enough) stays a tip (mutant M26). Its plain text is short, no tip, and shows: this pins
        "never less hidden than before T438", not "as the plain text"."""
        empty = view(read([]))[0]
        for kind, (a, _z) in TWO.items():
            with self.subTest(kind=kind):
                r = read([notice("%s: %s says hi%s" % (TOPIC, NAME, a * 30))])
                self.assertEqual(view(r)[0], empty)
                self.assertNotIn(NAME, public(r, full=True))

    def test_c20_no_tip_in_either_reading_is_shown(self):
        """C20: a short sentence after the colon is no tip in either reading, and is shown as its
        plain text is (mutant M27)."""
        for kind, (a, _z) in TWO.items():
            with self.subTest(kind=kind):
                r = self.as_plain([notice("%s:%s prices are low today" % (TOPIC, a))],
                                  [notice("%s: prices are low today" % TOPIC)])
                self.assertEqual(view(r)[0][-1], "%s: prices are low today" % TOPIC)


if __name__ == "__main__":
    unittest.main()
