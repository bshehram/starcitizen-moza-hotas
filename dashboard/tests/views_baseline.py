"""The samples' models, as digests (stage TR1, ruling U69).

    python dashboard/tests/views_baseline.py            # print the digests of this tree
    python dashboard/tests/views_baseline.py --check    # compare them with views_baseline.json
    python dashboard/tests/views_baseline.py --write    # write views_baseline.json

`digests()` replays every sample log of `tests/samples` (`*.log`: the sanitized real ones and the
`built_*` ones made from the game's text), and one invented session (`invented_events`: a logged award
on a held contract, which no sample shows, so a block's `reward` is hashed too), event by event over
a `RefData` of its own: the tracked
`dashboard/reference/` folder, with `prices` pointed at a path in an empty temporary folder, so
that `prices.json`, `pay.json` and everything else under the git-ignored `dashboard/data/` are
missing for it. The digests are then the same on a clean clone and after a price fetch. Its fleet
is the tests' fixed test fleet, `tests/fleet_fixture.json`, named here (`fleet=`) rather than
through SCDASH_TEST_FLEET, which this script does not set (it imports no `scdash_testlib`): the
digests are the same however the script is run, and do not move when the user's fleet does
(plan T442, T5b).

After every event it builds, for each of the eleven views `VIEWS` names (written out here, so that
a view added later changes nothing), the view's model and the status strip (`views.model`,
`views.strip`) the way `board._build` builds them (the rule facts with no plan, no readouts, no
pin and no rig; no user block; the game running; `now` the event's time; the fixed zone `TZ`),
passed through the state's scrubber and the board's 300-character clip. It takes out the keys
`STRIP_TABLE` names (by view and path), and feeds the canonical JSON to one rolling SHA-256 per
sample and view.

**An event after which `rules.leading(state, None)` is not `state.current_contracts()[0]` feeds
nothing and is counted** (`left_out`): stage TR1 makes Now and Mission show the leading contract
and the four views of a kind of their own the leading one when it is of their kind (ruling U69),
so at such an event the models change by design. With nothing held both are none, and the event
feeds.

How it lives on:

- `views_baseline.json` was first written by `--write` at stage TR1, from the code before TR1
  changed anything, and is written again by a stage that changes a tracked table or a sample (the
  last bullet). Its `_meta.commit` names the commit whose code wrote it, and `_meta.scdash_clean`
  says whether the tree's `scdash/` was that commit's. To write it from another commit's code:
  `git archive <commit> dashboard | tar -x -C <scratch>`, copy this script into
  `<scratch>/dashboard/tests/`, run it there with `--write --commit <hash>`, and copy the file
  back. The digests do not depend on the folder: the script reads only the tracked tables, the
  samples and the code beside it.
  The test `SamplesKeepTheirModels` (`tests/test_views_tracker.py`) runs `digests()` and compares.
  `python dashboard/tests/views_baseline.py` on that commit prints the same digests (the Reviewer's
  check), with this script copied in as above.
- **A later model stage** (CB1, CG1a, CG1b, AC2a, AC2b, ...) that adds keys to a model adds them to
  `STRIP_TABLE`, by view and path, and never writes the digests again: the test then holds that
  nothing else of any model changed.
- **A stage that changes a tracked table** (`dashboard/reference/`) **or a sample** writes them again
  with `--write`, in a tree whose `scdash/` is `main`'s (so that only the table or the sample moves
  the digests), and says so in its report. A binding's status in `reference/controls.hand.json`,
  rebuilt into `controls.json`, is such a change: Travel's and Cargo's `controls` blocks carry it
  (`controls.items.*.status`). Commit efbd49c (T598) set three to "flown" (Travel's Left Module
  button, Cargo's gear lever and Right Module switch) without writing the digests again, and the
  test failed on `main` until T602 wrote them from 61ccc27's code.

The word "strip" in `STRIP_TABLE` means taking keys out; the status strip is `views.strip`.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import timedelta, timezone
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DASHBOARD = TESTS.parent
SAMPLES = TESTS / "samples"
BASELINE = TESTS / "views_baseline.json"
if str(DASHBOARD) not in sys.path:
    sys.path.insert(0, str(DASHBOARD))

from scdash import alerts as alertlib  # noqa: E402
from scdash import board, config, pipeline, rules, views  # noqa: E402
from scdash import picks as pickslib  # noqa: E402
from scdash.names import LocationNames  # noqa: E402
from scdash.plan import clean_user  # noqa: E402
from scdash.refdata import RefData  # noqa: E402
from scdash.state import State  # noqa: E402

# The eleven views of `plan.VIEWS` on the commit the digests were made on, less "reference" (a
# static page with no model of its own). Written out: a view added later changes nothing here.
VIEWS = ("now", "travel", "mining", "salvage", "combat", "cargo", "mission", "refinery", "selling",
         "preflight", "idle")
TZ = timezone(timedelta(hours=-8), "PST")

# Stage TR1's new keys of a contract block (rulings U64, U65).
TR1_BLOCK_KEYS = ("n", "of", "pinned", "leads", "time", "payout", "brief", "line", "est_from")
# Stage TR2's new keys of a contract block (T456: the numbers of `count`, and the row's `progress`).
TR2_BLOCK_KEYS = ("obj_n", "obj_of", "progress")
# The keys taken out before hashing: {view: [path, ...]}, a path being the keys from the model's
# top, joined by dots. A key a path names is taken out where it exists; a missing one, or a path
# through a null, is passed over. A later model stage adds its own new keys here.
STRIP_TABLE = {
    view: ["contract." + k for k in TR1_BLOCK_KEYS + TR2_BLOCK_KEYS]
    for view in ("now", "mining", "salvage", "combat", "cargo", "mission")
}
# Stage CB1's new keys of Combat's model (rulings U85 to U91): taken out, never hashed.
CB1_COMBAT_PATHS = ("brief", "after", "after_more", "after_est_from", "tally.recent", "ship.fit", "law.crime")
STRIP_TABLE["combat"] += list(CB1_COMBAT_PATHS)
# Stage CG1a's new keys of Cargo's and Travel's models (rulings U98 to U104).
CG1A_CARGO_PATHS = ("manifest", "brief", "pickup")
CG1A_TRAVEL_PATHS = ("stops_there",)
STRIP_TABLE["cargo"] += list(CG1A_CARGO_PATHS)
STRIP_TABLE["travel"] = list(CG1A_TRAVEL_PATHS)
# Stage CG1b's new keys of Cargo's, Travel's and Selling's models (rulings U98,
# U106 to U109; the addendum's DK1).
CG1B_CARGO_PATHS = ("goods", "goods_from", "goods_line", "buy_here", "trades")
CG1B_TRAVEL_PATHS = ("goods_there",)
CG1B_SELLING_PATHS = ("goods",)
STRIP_TABLE["cargo"] += list(CG1B_CARGO_PATHS)
STRIP_TABLE["travel"] += list(CG1B_TRAVEL_PATHS)
STRIP_TABLE["selling"] = list(CG1B_SELLING_PATHS)
# T544 stage M's new key of each Mining card (`modules`, the ore's mining modules): taken out of every card
# ("*" stands for each item of a list), never hashed.
T544_MINING_PATHS = ("ores.*.modules",)
STRIP_TABLE["mining"] += list(T544_MINING_PATHS)
# Plan T539 stage K2's new key of the idle model (`last_known`, the closing state's block; the samples hand
# no hint, so it is None in each): never hashed.
K2_IDLE_PATHS = ("last_known",)
STRIP_TABLE.setdefault("idle", []).extend(K2_IDLE_PATHS)
# Stage AC2b's new keys (ruling U125): Idle's `fleet` (the fleet block) and Now's
# `health` (the injury line): never hashed.
AC2B_IDLE_PATHS = ("fleet",)
AC2B_NOW_PATHS = ("health",)
STRIP_TABLE["idle"] += list(AC2B_IDLE_PATHS)
STRIP_TABLE["now"] += list(AC2B_NOW_PATHS)
# Stage AC2a's new key (ruling U125): Now's `crafts` (the picked blueprints' digest): never
# hashed. Idle's "Picked" text changes only with a blueprint picked, which no sample's replay has.
AC2A_NOW_PATHS = ("crafts",)
STRIP_TABLE["now"] += list(AC2A_NOW_PATHS)

# Stage K4 (plan T781 §4.7, KY-M10): the keys beside each strip row and the keyboard-only list, on the five
# activity views' `controls`; their `where`, `what` and `status` stay hashed.
K4_CONTROLS_PATHS = ("controls.keys", "controls.extra", "controls.items.*.parts")
for _v in ("travel", "mining", "salvage", "combat", "cargo"):
    STRIP_TABLE.setdefault(_v, []).extend(K4_CONTROLS_PATHS)
# Plan T943 TD3 (R-M1, R-M5, R-M6): the trade desk's keys, Cargo's `desk` and `run` and Travel's `run_there`;
# null in every sample (the samples hand no `hints["trade"]`), never hashed.
TD3_CARGO_PATHS = ("desk", "run")
TD3_TRAVEL_PATHS = ("run_there",)
STRIP_TABLE["cargo"] += list(TD3_CARGO_PATHS)
STRIP_TABLE["travel"] += list(TD3_TRAVEL_PATHS)


def sample_names():
    """The sample logs, in name order."""
    return sorted(p.name for p in SAMPLES.glob("*.log"))


def _strip(obj, path):
    """`obj` with the key `path` (a list of keys) taken out, in place. A key "*" stands for each item of a
    list (T544: `ores.*.modules`, every Mining card's `modules`)."""
    for i, k in enumerate(path[:-1]):
        if k == "*":
            for item in obj if isinstance(obj, list) else ():
                _strip(item, path[i + 1:])
            return
        obj = obj.get(k) if isinstance(obj, dict) else None
        if obj is None:
            return
    if isinstance(obj, dict):
        obj.pop(path[-1], None)


def _canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=True)


def _leads_first(st):
    """Is the leading contract the most recently touched one (both none with nothing held)?"""
    cs = st.current_contracts()
    lead = rules.leading(st, None)
    return (lead is None and not cs) or (bool(cs) and lead is cs[0])


def _frame(st, now):
    """{view: {"model", "strip"}} for the state `st` at `now`, built as `board._build` builds them."""
    u = clean_user(None)
    facts = rules.Facts(st, None, True, None, TZ)
    try:
        timers = alertlib.build_timers(st, None, u, now, TZ)[0]
    except Exception:                                   # noqa: BLE001 - board.build's fallback
        timers = []
    ctx = views.Ctx(st, None, facts, now, TZ, timers)
    try:
        ctx.picks = pickslib.block(ctx, u["picks"], None)
    except Exception:                                   # noqa: BLE001
        ctx.picks = pickslib.empty_block()
    out = {}
    for view in VIEWS:
        try:
            model = views.model(ctx, view, {"name": view})
        except Exception as e:                          # noqa: BLE001 - board.build's fallback, named
            model = {"view": view, "unavailable": True, "error": e.__class__.__name__}
        try:
            strip = views.strip(ctx, view)
        except Exception as e:                          # noqa: BLE001
            strip = {"error": e.__class__.__name__}
        both = board._clip(st.scrub({"model": model, "strip": strip}))
        for path in STRIP_TABLE.get(view, ()):
            _strip(both["model"], path.split("."))
        out[view] = both
    return out


INVENTED = "invented_reward_session"


def invented_events():
    """An invented session, every id, title, place and figure invented: a haul and a bounty held, an
    award logged for each while it is held (a legacy contract's "Awarded" line names its mission),
    then their ends. It shows what no sample does: a block's `reward`."""
    from scdash import events as E
    from scdash.words import parse_time
    b, h = "b0000001-0000-4000-8000-00000000000b", "c0000002-0000-4000-8000-00000000000c"
    steps = [(E.SessionStart, 0, {"name": "Build(1) 30 Nov 26 (08 00 00)", "build": "1", "local": None}),
             (E.Login, 1, {"handle": "Pilot_Example"}), (E.JoinServer, 1, {"shard": "x"}), (E.Spawned, 1, {}),
             (E.ContractAccepted, 1, {"title": "Inter-Outpost Delivery at Example Outpost", "mission_id": h}),
             (E.ObjectiveNew, 1, {"text": "Deliver 0/4 SCU of Titanium to Example Outpost", "mission_id": h,
                                  "objective_id": "h1"}),
             (E.ContractAccepted, 300, {"title": "Verified Bounty: Example Target", "mission_id": b}),
             (E.ObjectiveNew, 1, {"text": "Go to Example Yard", "mission_id": b, "objective_id": "b1"}),
             (E.Reward, 1, {"amount": 15250.0, "mission_id": b}), (E.Reward, 1, {"amount": 4250.0, "mission_id": h}),
             (E.ObjectiveComplete, 1, {"text": "Go to Example Yard", "mission_id": b, "objective_id": "b1"}),
             (E.MissionEnded, 1, {"mission_id": b, "completion": "Complete", "reason": "Mission Ended"}),
             (E.MissionEnded, 1, {"mission_id": h, "completion": "Abandon", "reason": "Player left"})]
    t = parse_time("2026-11-30T16:00:00.000Z")
    out = []
    for i, (cls, dt, kw) in enumerate(steps):
        t += dt
        out.append(cls(session="invented", offset=i + 1, t=t, **kw))
    return out


def digest_sample(name, ref, names):
    """({view: hex digest}, left-out events, events) for one sample (or the invented session)."""
    events = invented_events() if name == INVENTED else pipeline.read_whole(SAMPLES / name, names).events
    st = State(names, ref)
    hashes = {v: hashlib.sha256() for v in VIEWS}
    left = 0
    for ev in events:
        st.apply(ev)
        if not _leads_first(st):
            left += 1
            continue
        for view, both in _frame(st, ev.t).items():
            hashes[view].update(_canon(both).encode("utf-8") + b"\n")
    return {v: h.hexdigest() for v, h in hashes.items()}, left, len(events)


def digests():
    """{"_meta": {"left_out": {sample: n}, "events": {sample: n}}, "digests": {sample: {view: hex}}}
    over every sample, with a RefData of its own (the module's docstring)."""
    names = LocationNames.load(config.LOCATIONS_FILE)
    with tempfile.TemporaryDirectory(prefix="scdash-baseline-") as empty:
        ref = RefData(folder=config.REFERENCE_DIR, prices=Path(empty) / "prices.json",
                      fleet=TESTS / "fleet_fixture.json")
        out = {"_meta": {"left_out": {}, "events": {}}, "digests": {}}
        for name in sample_names() + [INVENTED]:
            d, left, n = digest_sample(name, ref, names)
            out["digests"][name] = d
            out["_meta"]["left_out"][name] = left
            out["_meta"]["events"][name] = n
    return out


def _git(*args):
    try:
        r = subprocess.run(["git", *args], cwd=str(DASHBOARD), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def load():
    return json.loads(BASELINE.read_text(encoding="utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="write views_baseline.json from this tree")
    ap.add_argument("--check", action="store_true", help="compare this tree with views_baseline.json")
    ap.add_argument("--commit", help="with --write in an export of a commit (no git there): that commit's hash")
    a = ap.parse_args(argv)
    got = digests()
    if a.write:
        status = _git("status", "--porcelain", "--", "scdash")
        clean = (status == "") if status is not None else None
        got["_meta"] = {"commit": a.commit or _git("rev-parse", "HEAD"), "scdash_clean": True if a.commit else clean,
                        "made_by": "tests/views_baseline.py --write", **got["_meta"]}
        BASELINE.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        print("wrote %s" % BASELINE)
        return 0
    if a.check:
        want = load()
        bad = [(s, v) for s in sorted(set(want["digests"]) | set(got["digests"])) for v in VIEWS
               if (want["digests"].get(s) or {}).get(v) != (got["digests"].get(s) or {}).get(v)]
        bad_left = want["_meta"]["left_out"] != got["_meta"]["left_out"]
        for s, v in bad:
            print("differs: %s %s" % (s, v))
        if bad_left:
            print("left-out counts differ: %s vs %s" % (want["_meta"]["left_out"], got["_meta"]["left_out"]))
        print("ok" if not bad and not bad_left else "%d differ" % len(bad))
        return 1 if bad or bad_left else 0
    print(json.dumps(got, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
