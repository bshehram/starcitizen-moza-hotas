"""T555: the planet or moon the log last placed the user near is never said once the user is known to
be elsewhere (State.body and State.near, `State._drop_far_body` and `State._respawn`).

samples/stale_body/nyx_respawn.log holds the lines the dashboard reads from the session of 2026-12-09, 2:40 to
3:36 PM (sanitized; long runs of repeated terrain and lost-item lines thinned to their first lines). A
physics stats block at 2:50:46 PM placed the user near microTech, in Stanton; the user jumped to Nyx at
3:02 PM, died on foot there at 3:24:05 PM and respawned at 3:24:18 PM in the C8R Pisces' med bed, a
respawn that logs no place. Before the fix the band read "Near microTech" from 3:24:18 until the
quantum target at 3:26:28 PM [seen on the page, T553], and the Pisces' seat left in Nyx at 3:19:15 PM
recorded microTech as where the ship was left.
"""
import scdash_testlib as lib  # noqa: F401  (the browser tripwire and the service fence)
import unittest
from datetime import datetime, timedelta, timezone

from scdash import board, timeline
from scdash.events import EventParser
from scdash.state import State

NAMES = timeline.load_names()
PACIFIC = timezone(timedelta(hours=-8), "PST")
SAMPLE = lib.SAMPLES / "stale_body" / "nyx_respawn.log"   # not in samples/*.log: the
# tests that walk every sample (views_baseline, test_reference's contracts, test_joysticks) pin theirs
MICROTECH = "OOC_Stanton_4_Microtech"


def utc(text):
    """'23:24:18' on 2026-12-09 (UTC, as the log writes it) -> epoch seconds."""
    h, m, s = (int(x) for x in text.split(":"))
    return datetime(2026, 12, 9, h, m, s, tzinfo=timezone.utc).timestamp()


def events(keep=None):
    """The sample's events, in order; `keep(line)` picks lines (all by default)."""
    raw = SAMPLE.read_bytes().replace(b"\r\n", b"\n").split(b"\n")
    lines = [x for x in raw if keep is None or keep(x)]
    p = EventParser()
    p.begin(lines[0])
    out = []
    for i, x in enumerate(lines):
        p.lines([x + b"\n"], [i])
        out.extend(p.take())
    p.flush()
    out.extend(p.take())
    return out


def walk(evs):
    """(event, the band's where text, State) after each timed event, the state built one event at a
    time and the payload built half a second after it, the game running."""
    st = State(NAMES)
    for ev in evs:
        st.apply(ev)
        if ev.t > 1e9:
            yield ev, board.build(st, None, {}, ev.t + 0.5, True, tz=PACIFIC)["strip"]["where"]["text"], st


def stanton_words():
    """Every display name of a Stanton place in the location table, as the band could word it."""
    out = set()
    for code, e in NAMES.table.items():
        if e.get("system") == "Stanton" and e.get("name"):
            out.add(e["name"])
            if e.get("short"):
                out.add(e["short"])
    return out


class InNyx(unittest.TestCase):
    def test_the_band_names_no_stanton_place_while_in_nyx(self):
        # From the arrival at Stanton Gateway, on the Nyx side (its inventory line at 3:02:26.386 PM), to
        # the respawn in New Babbage (3:36:18 PM). The jump's own two lines just before it
        # (3:02:26.003 and .382) read "Left Nyx Gateway (Stanton)", the place left on the way in.
        start, end = utc("23:02:26") + 0.386, utc("23:36:18")
        seen = [(ev.t, w) for ev, w, _ in walk(events()) if start <= ev.t < end]
        self.assertGreater(len(seen), 50)
        bad = stanton_words()
        for t, w in seen:
            self.assertFalse(w and (w in bad or w.startswith("Near ") or "microTech" in w),
                             "%s at %s" % (w, datetime.fromtimestamp(t, PACIFIC).strftime("%H:%M:%S")))
        texts = []
        for _, w in seen:
            if not texts or texts[-1] != w:
                texts.append(w)
        self.assertEqual(texts, ["Stanton Gateway", "Left Stanton Gateway (Nyx)", "To Stanton Gateway (Nyx)",
                                 "Stanton Gateway", "Left Stanton Gateway (Nyx)", None, "To Mission beacon",
                                 "Mission beacon"])

    def test_the_respawn_in_nyx_says_no_place(self):
        at = [(w, st.body, st.near) for ev, w, st in walk(events()) if ev.kind == "spawned"
              and abs(ev.t - utc("23:24:18")) < 1]
        self.assertEqual(at, [(None, None, None)])

    def test_the_body_goes_on_reaching_another_system(self):
        body, left = {}, None
        for ev, _, st in walk(events()):
            body[ev.t] = (st.body or {}).get("name")
            if ev.kind == "seat_left" and utc("23:19:00") < ev.t < utc("23:20:00"):
                left = dict(st.ship_left)                  # the Pisces left in Nyx, 3:19:15 PM
        self.assertEqual(body[max(t for t in body if t < utc("23:02:26"))], MICROTECH)   # kept in Stanton
        self.assertIsNone(body[max(t for t in body if t < utc("23:02:27"))])             # Stanton Gateway, Nyx
        self.assertIsNotNone(left)
        self.assertIsNone(left["body"])                                                 # not microTech
        self.assertIsNone(left["code"])                                                 # left a place already


class Respawn(unittest.TestCase):
    def test_a_respawn_forgets_a_body_read_before_the_death(self):
        # The session to 3:00 PM (microTech read at 2:50:46, still in Stanton), then the death at 3:24:05
        # and the respawn at 3:24:18 straight after: no other system is ever reached, so only the
        # respawn can drop the body.
        def keep(x):
            if not x.startswith(b"<2026-12-09T"):
                return True
            t = x[12:20].decode()
            return t < "23:00:00" or "23:24:05" <= t <= "23:24:19"
        out = [(ev.kind, w, (st.body or {}).get("name")) for ev, w, st in walk(events(keep))]
        before = [o for o in out if o[0] == "planet_cells"]
        self.assertEqual(before[-1][2], MICROTECH)
        spawned = [o for o in out if o[0] == "spawned"][-1]
        self.assertEqual(spawned, ("spawned", None, None))
        self.assertNotIn("Near microTech", [o[1] for o in out[out.index(spawned):]])


if __name__ == "__main__":
    unittest.main()
