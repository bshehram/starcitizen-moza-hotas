#!/usr/bin/env python3
"""Tests for tools/scbot.py. Run from the project root:  python tools/test_scbot.py

Everything runs in temporary folders: the script is pointed at a sandbox (SCBOT_ROOT, and
configure() for the calls made in this process), the transcripts are made up here, and install
is given --root and --home. Nothing under the real .claude folders is read or written.

Most hook calls run in this process, with a clock the tests can move (scbot.now). The launcher,
unreadable input and the parallel starts run as real processes, the way Claude Code runs them.
"""
import contextlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("scbot.py")
sys.path.insert(0, str(SCRIPT.parent))
import scbot  # noqa: E402

# OPUS is the model the Designer, the Worker and the Reviewer run on since 2026-12-21, and FABLE
# the Architect's since 2026-12-25 (the user's word, both). OLD_OPUS is another model: sample
# transcript data, and "another model" for the rules.
FABLE, OPUS, OLD_OPUS = "claude-fable-5-2", "claude-opus-5-6", "claude-opus-5-5"
WINDOWS = os.name == "nt"
MIN = 60.0
HOUR = 3600.0
# The two context lines' defaults, read from the script, so the band tests follow a change of
# them: a lead's heads-up is LEAD - 20 and its reserve LEAD + 10; a crew member's heads-up is
# CREW - 20 and its wrap-up CREW - 5.
DEFAULTS = {name: value for name, value, _ in scbot.SETTINGS}
FULL = DEFAULTS["SCBOT_CREW_MAX"]            # as many sub-agents as run at once
LEAD = DEFAULTS["SCBOT_LEAD_LIMIT"]
CREW = DEFAULTS["SCBOT_CREW_LIMIT"]


def pct(percent, plus=0):
    """The tokens at a whole percent of a 1,000,000 window, plus a few."""
    return percent * 10_000 + plus


def entry(tokens, model=FABLE, sidechain=False, kind="assistant", out=500):
    usage = {"input_tokens": 2, "cache_creation_input_tokens": 1000,
             "cache_read_input_tokens": tokens - 1002 - out, "output_tokens": out}
    return json.dumps({"type": kind, "isSidechain": sidechain,
                       "message": {"model": model, "usage": usage}})


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root, self.proj, self.home = base / "repo", base / "projects", base / "home"
        for path in (self.root, self.proj, self.home):
            path.mkdir()
        self.saved_env = os.environ.copy()
        for name in list(os.environ):
            if name.startswith("SCBOT_") or name in ("CLAUDE_CODE_DISABLE_1M_CONTEXT",
                                                     "CLAUDE_CONFIG_DIR"):
                del os.environ[name]
        # The mode (plan T529): every test starts in compact mode, whatever the environment of
        # the session running the suite; a closing-mode test sets one of these itself.
        for name in scbot.COMPACT_OFF:
            os.environ.pop(name, None)
        os.environ["SCBOT_ROOT"] = str(self.root)
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        scbot.configure(self.root)
        scbot.LEARNED = None
        self.shift = 0.0
        self.real_now, self.real_wait = scbot.now, scbot.LOCK_WAIT
        scbot.now = lambda: time.time() + self.shift
        scbot.LOCK_WAIT = 0.3
        self.errors_ok = False
        # The handoff check at a final report (plan T529, R14) is taken as met, since most tests
        # stop members that wrote no note; a test of the check turns it on (handoff_check).
        self.real_found = scbot.handoff_found
        scbot.handoff_found = lambda *args: Path("HANDOFF.md")

    def tearDown(self):
        scbot.now, scbot.LOCK_WAIT = self.real_now, self.real_wait
        scbot.handoff_found = self.real_found
        os.environ.clear()
        os.environ.update(self.saved_env)
        scbot.configure(scbot.find_root())
        scbot.LEARNED = None
        scbot.load_limits()
        for path in Path(self.tmp.name).rglob("*"):
            try:
                os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
            except OSError:
                pass
        self.tmp.cleanup()

    def handoff_check(self):
        scbot.handoff_found = self.real_found

    def closing(self):
        """Closing mode (plan T529, R2): the hook's environment, and a child's, says the session
        cannot compact, so the guard keeps the closing rule of 2026-12-06."""
        os.environ["DISABLE_AUTO_COMPACT"] = "1"
        self.env["DISABLE_AUTO_COMPACT"] = "1"

    # --- making things
    def transcript(self, sid, tokens=None, model=FABLE, agent=None, extra=(), out=500):
        path = self.proj / ("%s.jsonl" % sid)
        if agent:
            path = self.proj / sid / "subagents" / ("agent-%s.jsonl" % agent)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps({"type": "user", "message": {"content": "hi"}})]
        lines += list(extra)
        if tokens:
            lines.append(entry(tokens, model, sidechain=bool(agent), out=out))
        lines.append(json.dumps({"type": "user", "message": {"content": "tool result"}}))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def session_file(self, sid="s1"):
        return self.root / ".claude/scbot/state" / sid / "session.json"

    def session(self, sid="s1"):
        return json.loads(self.session_file(sid).read_text(encoding="utf-8"))

    def edit_session(self, sid, **change):
        record = self.session(sid)
        record.update(change)
        self.session_file(sid).write_text(json.dumps(record), encoding="utf-8")

    def log(self):
        path = self.root / ".claude/scbot/guard.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    # --- calling the hook
    def hook(self, event, sid="s1", **fields):
        payload = {"hook_event_name": event, "session_id": sid,
                   "transcript_path": str(self.proj / ("%s.jsonl" % sid)),
                   "cwd": str(self.root)}
        payload.update(fields)
        result = scbot.run_hook(json.loads(json.dumps(payload)))
        json.dumps(result).encode("ascii")            # what cmd_hook writes must be ASCII JSON
        if not self.errors_ok:
            self.assertNotIn("fault error", self.log())
        return result

    def tool(self, name, sid="s1", agent=None, agent_type=None, tool_use_id=None,
             **tool_input):
        fields = {"tool_name": name, "tool_input": tool_input}
        if tool_use_id:
            fields["tool_use_id"] = tool_use_id
        if agent:
            fields.update(agent_id=agent, agent_type=agent_type or "scbot-worker")
        return self.hook("PreToolUse", sid, **fields)

    def start(self, agent, sid="s1", kind="scbot-worker"):
        return self.hook("SubagentStart", sid, agent_id=agent, agent_type=kind)

    def stop(self, agent, sid="s1", kind="scbot-worker", message="done", **extra):
        return self.hook("SubagentStop", sid, agent_id=agent, agent_type=kind,
                         last_assistant_message=message, **extra)

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = scbot.main(["scbot.py"] + list(args))
        return code, out.getvalue()

    def run_script(self, args, data=b"{}", env=None, timeout=60):
        run = subprocess.run([sys.executable] + list(args), input=data, capture_output=True,
                             env=env or self.env, timeout=timeout)
        return run.returncode, run.stdout, run.stderr

    # --- reading results
    def denied(self, result):
        return bool(result) and result.get("hookSpecificOutput", {}).get(
            "permissionDecision") == "deny"

    def reason(self, result):
        return result["hookSpecificOutput"].get("permissionDecisionReason", "")

    def context(self, result):
        return (result or {}).get("hookSpecificOutput", {}).get("additionalContext", "")

    def told_user(self, result):
        return (result or {}).get("systemMessage", "")

    def running(self, sid="s1"):
        record = self.session(sid)
        running, reserved = scbot.crew_count(record)
        return len(running) + len(reserved)


# ============================================================================================
class Measuring(Sandbox):
    def test_newest_main_entry_wins_and_sidechains_are_skipped(self):
        path = self.transcript("s1", extra=[entry(100_000), entry(250_000),
                                            entry(400_000, sidechain=True),
                                            entry(999_000, kind="progress")])
        self.assertEqual(scbot.last_usage(path, main_only=True), (250_000, FABLE))

    def test_every_usage_figure_counts_output_included(self):
        path = self.transcript("s1", 300_000, out=40_000)
        self.assertEqual(scbot.last_usage(path, main_only=True)[0], 300_000)

    def test_zero_usage_and_synthetic_entries_are_passed_over(self):
        zero = json.dumps({"type": "assistant", "message": {"model": FABLE, "usage": {
            "input_tokens": 0, "output_tokens": 0}}})
        synthetic = entry(700_000, "<synthetic>")
        path = self.transcript("s1", extra=[entry(321_000), zero, synthetic])
        self.assertEqual(scbot.last_usage(path, main_only=True), (321_000, FABLE))

    def test_a_very_long_line_after_the_entry_is_read_past(self):
        blob = json.dumps({"type": "user", "message": {"content": "x" * 3_000_000}})
        path = self.transcript("s1", extra=[entry(321_000), blob, blob])
        self.assertEqual(scbot.last_usage(path, main_only=True)[0], 321_000)

    def test_no_usage_gives_none_and_a_missing_file_is_a_fault(self):
        self.assertIsNone(scbot.last_usage(self.transcript("s1"), main_only=True))
        self.assertIsNone(scbot.measure(self.proj / "s1.jsonl"))
        self.assertEqual(scbot.measure(self.proj / "missing.jsonl")["fault"], "missing")
        self.assertEqual(scbot.measure(self.proj)["fault"], "unreadable")      # a folder

    def test_window_table(self):
        for model, want in ((FABLE, 1_000_000), (OPUS, 1_000_000), (OLD_OPUS, 1_000_000),
                            (OPUS + "[1m]", 1_000_000), ("claude-opus-4-7", 1_000_000),
                            ("claude-opus-4-6", 200_000), ("claude-sonnet-5", 1_000_000),
                            ("claude-sonnet-4-5-20250929", 200_000),
                            ("claude-haiku-5-5", 1_000_000), ("claude-haiku-4-5", 200_000),
                            ("claude-opus-4-6[1m]", 1_000_000), ("claude-mythos-1", 1_000_000)):
            self.assertEqual(scbot.window_for(model), want, model)
        for model in ("something-else", "", "<synthetic>", "gpt-9"):
            self.assertIsNone(scbot.window_for(model), model)

    def test_both_window_overrides(self):
        os.environ["CLAUDE_CODE_DISABLE_1M_CONTEXT"] = "1"
        self.assertEqual(scbot.window_for(OPUS), 200_000)
        del os.environ["CLAUDE_CODE_DISABLE_1M_CONTEXT"]
        os.environ["SCBOT_CONTEXT_WINDOW"] = "500000"
        self.assertEqual(scbot.window_for(OPUS), 500_000)
        self.assertEqual(scbot.window_for("unknown-model"), 500_000)

    def windows(self):
        path = self.root / ".claude/scbot/state/windows.json"
        return json.loads(path.read_text()) if path.exists() else None

    def test_one_conversation_growing_past_the_table_corrects_it_and_says_so(self):
        self.closing()                                  # R2: today's closing rule
        sonnet = "claude-sonnet-4-6"
        for n, tokens in enumerate((300_000, 300_000, 310_000)):
            self.transcript("s1", tokens, sonnet)
            result = self.tool("Read", file_path="x")
            self.assertFalse(self.denied(result))
            self.assertNotIn("table is wrong", self.told_user(result))
        self.assertEqual(len(self.windows()["seen"][sonnet]), 2)      # the repeat is one reading
        self.assertNotIn(sonnet, self.windows()["windows"])
        self.transcript("s3", (LEAD - 10) * 2_000, sonnet)     # under the 200,000 of the table
        self.assertIn("%d%%" % (LEAD - 10), self.context(self.tool("Read", "s3", file_path="y")))
        self.transcript("s2", 310_000, sonnet)                # another conversation: its own run
        self.assertNotIn("table is wrong", self.told_user(self.tool("Read", "s2", file_path="x")))
        self.assertNotIn(sonnet, self.windows()["windows"])
        self.assertEqual(self.windows()["seen"][sonnet][-1], "s2.jsonl|310000")
        self.transcript("s1", 330_000, sonnet)                # the first one's third, rising
        result = self.tool("Read", file_path="x")
        self.assertIn("table is wrong", self.context(result))
        self.assertIn("table is wrong", self.told_user(result))
        self.assertEqual(self.windows()["windows"][sonnet], 1_000_000)
        self.assertIn("3 rising readings above it in s1.jsonl", self.log())
        scbot.LEARNED = None                     # a later process reads the correction back
        self.assertEqual(scbot.window_for(sonnet, 150_000), 1_000_000)

    def test_one_odd_reading_in_each_of_three_transcripts_corrects_nothing(self):
        """Finding 1 of the third review: three sub-agents of a 200k-table model, one odd
        reading each, raised its window to 1,000,000 for good."""
        haiku = "claude-haiku-4-5"
        self.transcript("s1", 100_000)
        for n, tokens in enumerate((250_000, 260_000, 270_000)):
            self.transcript("s1", tokens, haiku, agent="h%d" % n)
            self.assertFalse(self.denied(self.tool("Read", agent="h%d" % n, file_path="x")))
        self.assertNotIn(haiku, self.windows()["windows"])
        self.transcript("s1", 190_000, haiku, agent="h9")       # 95% of its real 200,000
        self.assertTrue(self.denied(self.tool("Read", agent="h9", file_path="x")))

    def test_spikes_and_falls_in_one_transcript_correct_nothing(self):
        haiku = "claude-haiku-4-5"
        self.transcript("s1", 100_000)
        for tokens in (250_000, 100_000, 260_000, 120_000, 270_000):   # spikes between readings
            self.transcript("s1", tokens, haiku, agent="sp")
            self.tool("Bash", agent="sp", command="ls")
            if tokens == 100_000:                     # the end of a run is written down at once
                self.assertEqual(self.windows()["seen"][haiku], [])
        self.assertNotIn(haiku, self.windows()["windows"])
        self.assertEqual(self.windows()["seen"][haiku], ["agent-sp.jsonl|270000"])
        self.transcript("s1", 255_000, haiku, agent="ot")             # another transcript's run
        self.tool("Bash", agent="ot", command="ls")
        for tokens in (290_000, 280_000, 285_000):                 # a fall starts the run again
            self.transcript("s1", tokens, haiku, agent="sp")
            self.tool("Bash", agent="sp", command="ls")
        self.assertNotIn(haiku, self.windows()["windows"])
        self.assertEqual(self.windows()["seen"][haiku], ["agent-ot.jsonl|255000",
                                                         "agent-sp.jsonl|280000",
                                                         "agent-sp.jsonl|285000"])
        self.transcript("s1", 286_000, haiku, agent="sp")
        self.tool("Bash", agent="sp", command="ls")
        self.assertEqual(self.windows()["windows"][haiku], 1_000_000)

    def test_readings_kept_across_many_transcripts_are_bounded(self):
        haiku = "claude-haiku-4-5"
        self.transcript("s1", 100_000)
        for n in range(40):
            self.transcript("s1", 250_000 + n, haiku, agent="m%d" % n)
            self.tool("Bash", agent="m%d" % n, command="ls")
        seen = self.windows()["seen"][haiku]
        self.assertEqual(len(seen), scbot.SEEN_KEPT)
        self.assertEqual(seen[-1], "agent-m39.jsonl|250039")
        self.assertNotIn(haiku, self.windows()["windows"])

    def test_a_reading_exactly_at_the_table_is_at_the_table(self):
        """Review T035, mutants 2 to 4."""
        haiku = "claude-haiku-4-5"
        self.transcript("s1", 100_000)
        self.transcript("s1", 200_000, haiku, agent="ex")
        self.assertTrue(self.denied(self.tool("Read", agent="ex", file_path="x")))   # 100%
        self.assertIsNone(self.windows())
        self.assertEqual(scbot.window_for(haiku, 200_000, "a.jsonl"), 200_000)   # a command
        self.transcript("s1", 250_000, haiku, agent="ra")                      # A's run
        self.tool("Bash", agent="ra", command="ls")
        for tokens in (260_000, 100_000):                                 # B's run, then under
            self.transcript("s1", tokens, haiku, agent="rb")
            self.tool("Bash", agent="rb", command="ls")
        self.assertEqual(self.windows()["seen"][haiku], ["agent-ra.jsonl|250000"])

    def test_a_hand_broken_window_record_keeps_the_cap(self):
        """Review T035, finding 4: a seen list that was not a list raised on every reading."""
        path = self.root / ".claude/scbot/state/windows.json"
        path.parent.mkdir(parents=True)
        self.transcript("s1", 100_000)
        self.transcript("s1", 850_000, OPUS, agent="w1")
        for broken in ({"seen": {OPUS: 5}}, {"seen": {OPUS: "x"}}, {"seen": {OPUS: {"a": 1}}},
                       {"windows": {OPUS: "abc"}}, {"windows": {OPUS: [1]}},
                       {"windows": {OPUS: {"a": 1}}, "seen": {OPUS: None}}):
            path.write_text(json.dumps(broken))
            scbot.LEARNED = None
            self.assertTrue(self.denied(self.tool("Read", agent="w1", file_path="x")), broken)
        for number in ("1e400", "-1e400", "NaN"):              # infinite, or not a number
            path.write_text('{"windows": {"%s": %s}}' % (OPUS, number))
            scbot.LEARNED = None
            self.assertTrue(self.denied(self.tool("Read", agent="w1", file_path="x")), number)
        self.assertNotIn("fault", self.log())

    def test_a_reading_with_no_transcript_or_a_broken_record_counts_nothing(self):
        haiku = "claude-haiku-4-5"
        scbot.CALL = scbot.Call("s1", "PreToolUse")
        try:
            for tokens in (250_000, 260_000, 270_000):
                self.assertEqual(scbot.window_for(haiku, tokens), 1_000_000)
        finally:
            scbot.CALL = None
        self.assertIsNone(self.windows())
        path = self.root / ".claude/scbot/state/windows.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"seen": {haiku: ["agent-bx.jsonl|abc", 7]}}))
        scbot.LEARNED = None
        self.transcript("s1", 100_000)
        self.transcript("s1", 250_000, haiku, agent="bx")
        self.assertFalse(self.denied(self.tool("Bash", agent="bx", command="ls")))
        self.assertEqual(self.windows()["seen"][haiku],
                         ["agent-bx.jsonl|abc", "agent-bx.jsonl|250000"])

    def test_one_odd_reading_never_switches_the_limits_off(self):
        self.closing()                                  # R2: today's closing rule
        self.transcript("s1", 100_000)
        self.transcript("s1", 1_500_000, OPUS, agent="odd")
        result = self.tool("Read", agent="odd", file_path="x")
        self.assertFalse(self.denied(result))
        self.assertIn("cannot believe", self.told_user(result))
        self.assertIsNone(self.windows())
        self.transcript("s1", 850_000, OPUS, agent="b1")
        self.assertTrue(self.denied(self.tool("Read", agent="b1", file_path="x")))
        self.transcript("s2", 950_000, OPUS)
        self.assertTrue(self.denied(self.tool("Agent", "s2", subagent_type="scbot-worker")))
        self.assertIsNone(self.windows())                      # ordinary readings write nothing
        os.environ["SCBOT_CONTEXT_WINDOW"] = "2000000"          # only the user can go higher
        self.transcript("s3", (LEAD - 10) * 20_000, OPUS)      # over 1,000,000: believed
        self.assertIn("%d%%" % (LEAD - 10), self.context(self.tool("Read", "s3", file_path="x")))

    def test_a_learned_window_is_never_above_one_million(self):
        path = self.root / ".claude/scbot/state/windows.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"windows": {OPUS: 2_000_000, "claude-sonnet-4-6": 5_000_000}}))
        self.assertEqual(scbot.window_for(OPUS), 1_000_000)
        self.assertEqual(scbot.window_for("claude-sonnet-4-6"), 1_000_000)

    def test_no_command_writes_the_window_table(self):
        odd = self.proj / "elsewhere.jsonl"
        for tokens, model in ((1_200_000, FABLE), (300_000, "claude-sonnet-4-6")):
            odd.write_text(entry(tokens, model) + "\n", encoding="utf-8")
            for _ in range(3):
                self.cli("meter", "--transcript", str(odd))
        self.transcript("s1", 300_000, "claude-sonnet-4-6")
        self.hook("SessionStart", source="startup")
        self.edit_session("s1", transcript=str(odd))
        for _ in range(3):
            self.cli("status", "--session", "SCBOT")
        self.assertIsNone(self.windows())
        self.assertEqual(scbot.window_for("claude-sonnet-4-6", 300_000, odd), 1_000_000)
        self.assertEqual(scbot.window_for("claude-sonnet-4-6", 150_000, odd), 200_000)
        self.assertIsNone(self.windows())


# ============================================================================================
class Launcher(Sandbox):
    """Finding 1: the hook can never block by accident."""

    def launch(self, script, data=b"{}"):
        return self.run_script(["-I", "-S", "-c", scbot.LAUNCHER, str(script)], data)

    def test_the_launcher_text_survives_any_quoting(self):
        for bad in ('"', "\\", "\n", "\r"):
            self.assertNotIn(bad, scbot.LAUNCHER)
        self.assertIn(scbot.HOOK_MARK, scbot.LAUNCHER)

    def test_a_missing_script_lets_everything_through(self):
        code, out, err = self.launch(self.root / "nowhere" / "scbot.py",
                                     b'{"hook_event_name": "PreToolUse"}')
        self.assertEqual((code, out, err), (0, b"", b""))       # silent, not just exit 0
        code, out, _ = self.run_script(["-I", "-S", "-c", scbot.LAUNCHER])     # no path at all
        self.assertEqual((code, out), (0, b""))

    def test_a_broken_script_exits_0(self):
        for body in ("import sys\nsys.exit(2)\n", "def broken(:\n", "raise MemoryError\n",
                     "import os\nos.environ['X'] = 1\n"):
            bad = self.root / "bad.py"
            bad.write_text(body, encoding="utf-8")
            code, out, _ = self.launch(bad)
            self.assertEqual(code, 0, body)
        main = self.root / "exits.py"
        main.write_text("def main(argv):\n    raise SystemExit(2)\n", encoding="utf-8")
        self.assertEqual(self.launch(main)[0], 0)

    def test_the_real_script_decides_through_the_launcher(self):
        self.closing()                                  # R2: today's closing rule
        self.transcript("s1", 910_000)
        payload = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Agent",
                   "tool_input": {"subagent_type": "scbot-worker"},
                   "transcript_path": str(self.proj / "s1.jsonl")}
        code, out, _ = self.launch(SCRIPT, json.dumps(payload).encode())
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_garbage_input_and_guard_off(self):
        for data in (b"not json", b"[1, 2]", b"null", b'"hi"', b'{"hook_event_name": 5}',
                     b'{"hook_event_name":"PreToolUse","x":"\xff\xfe"}'):
            code, out, _ = self.run_script(["-S", str(SCRIPT), "hook"], data)
            self.assertEqual(code, 0, data)
        code, out, _ = self.run_script(["-S", str(SCRIPT), "hook"], b"not json")
        self.assertEqual(code, 0)
        self.transcript("s1", 990_000)
        off = dict(self.env, SCBOT_GUARD="off")
        code, out, _ = self.run_script(["-S", str(SCRIPT), "hook"], json.dumps(
            {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Agent",
             "transcript_path": str(self.proj / "s1.jsonl")}).encode(), env=off)
        self.assertEqual((code, out), (0, b""))

    def test_unreadable_input_is_said_once(self):
        code, first, _ = self.run_script(["-S", str(SCRIPT), "hook"], b"not json")
        code, second, _ = self.run_script(["-S", str(SCRIPT), "hook"], b"not json")
        self.assertIn("could not read", json.loads(first)["systemMessage"])
        self.assertEqual(second, b"")


# ============================================================================================
class FailOpen(Sandbox):
    """Findings 2 and 3 (part): the guard fails open, visibly, and still decides on what it
    can read."""

    def test_state_it_cannot_write_still_refuses_and_says_so(self):
        self.transcript("s1", 970_000)
        self.hook("SessionStart", source="startup")
        self.edit_session("s1", seen_t=0)               # forces a write on the next call
        os.chmod(self.session_file(), stat.S_IREAD)
        result = self.tool("Read", file_path=str(self.root / "x.py"))
        self.assertTrue(self.denied(result))
        self.assertIn("cannot write", self.reason(result))
        self.assertIn("cannot write", self.told_user(result))
        again = self.tool("Read", file_path=str(self.root / "x.py"))
        self.assertTrue(self.denied(again))
        self.assertNotIn("cannot write", self.reason(again))          # said once, not each call
        self.shift = 6 * MIN
        self.assertIn("cannot write", self.told_user(self.tool("Read", file_path="x")))
        self.assertIn("fault state in session s1", self.log())

    def test_a_sub_agent_whose_marker_cannot_be_written_is_still_held(self):
        self.transcript("s1", 100_000)
        self.start("a1")
        self.transcript("s1", 850_000, OPUS, agent="a1")
        seen = self.root / ".claude/scbot/state/s1/crew/a1.seen"
        seen.write_text("")
        os.utime(seen, (0, 0))
        os.chmod(seen, stat.S_IREAD)
        result = self.tool("Read", agent="a1", file_path="x")
        self.assertTrue(self.denied(result))
        self.assertIn("cannot write", self.told_user(result))

    @unittest.skipUnless(WINDOWS, "share modes are a Windows matter")
    def test_a_record_held_open_with_no_sharing_is_not_replaced(self):
        import ctypes
        self.transcript("s1", 970_000)
        self.hook("SessionStart", source="startup")
        label = self.session()["label"]
        kernel = ctypes.windll.kernel32
        kernel.CreateFileW.restype = ctypes.c_void_p
        handle = kernel.CreateFileW(str(self.session_file()), 0x80000000, 0, None, 3, 0x80, None)
        try:
            result = self.tool("Read", file_path="x")
            self.assertTrue(self.denied(result))
            self.assertIn("cannot read", self.told_user(result))
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
        self.assertEqual(self.session()["label"], label)

    def test_a_missing_transcript_is_said(self):
        self.transcript("s1", 100_000)
        self.start("a1")                                    # its own transcript never written
        result = self.tool("Read", agent="a1", file_path="x")
        self.assertFalse(self.denied(result))
        self.assertIn("cannot find", self.context(result))
        self.assertIn("cannot find", self.told_user(result))
        lead = self.hook("PreToolUse", "s9", tool_name="Read", tool_input={},
                         transcript_path=str(self.proj / "nope.jsonl"))
        self.assertIn("cannot find", self.told_user(lead))
        none = self.hook("PreToolUse", "s8", tool_name="Read", tool_input={}, transcript_path="")
        self.assertIn("cannot find", self.told_user(none))

    def test_a_sub_agent_given_its_own_transcript_path_is_measured_on_it(self):
        self.transcript("s1", 100_000)
        own = self.transcript("s1", 850_000, OPUS, agent="a1")
        result = self.hook("PreToolUse", "s1", tool_name="Read", tool_input={}, agent_id="a1",
                           agent_type="scbot-worker", transcript_path=str(own))
        self.assertTrue(self.denied(result))
        self.assertEqual(self.session()["transcript"], str(self.proj / "s1.jsonl")) \
            if self.session_file().exists() and self.session().get("transcript") else None

    def test_an_unreadable_transcript_is_said_for_a_lead_and_for_a_sub_agent(self):
        """A finished turn with no usage figure the guard can read: the format has changed."""
        reply = json.dumps({"type": "assistant", "message": {"model": FABLE, "tally": {
            "input_tokens": 900_000}, "content": [{"type": "tool_use"}]}})
        self.transcript("s1", extra=[reply])
        first = self.tool("Read", file_path="x")
        self.assertFalse(self.denied(first))
        self.assertIn("not enforced", self.context(first))
        self.assertIn("no usage in", self.log())
        self.assertIsNone(self.tool("Read", file_path="x"))
        side = json.loads(reply)
        side["isSidechain"] = True                       # every entry of a sub-agent's own file
        self.transcript("s1", extra=[json.dumps(side)], agent="a1")
        sub = self.tool("Read", agent="a1", file_path="x")
        self.assertFalse(self.denied(sub))
        self.assertIn("not enforced", self.context(sub))
        renamed = json.dumps({"type": "reply", "message": {"model": FABLE}})
        result = json.dumps({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": "ok"}]}})
        self.transcript("s2", extra=[renamed, result])               # no reply entry it knows
        self.assertIn("not enforced", self.context(self.tool("Read", "s2", file_path="x")))

    def start_of_a_transcript(self):
        """What a transcript holds at the first tool call (seen 2026-11-28): the prompt, big
        attachments and the request, and no reply yet."""
        return [json.dumps({"type": "attachment", "attachment": {"content": "y" * 380_000}}),
                json.dumps({"type": "api-request-blob", "message": {"content": [
                    {"type": "tool_result", "content": "earlier"}], "role": "assistant"},
                    "blob": "z" * 200_000}),
                json.dumps({"type": "user", "message": {"content": [{"type": "text",
                                                                     "text": "assistant"}]}}),
                entry(5_000, "<synthetic>")]

    def test_the_first_call_finds_no_reply_yet_and_says_nothing(self):
        """Finding 3: the first call of every session and sub-agent said the limits were off."""
        start = self.start_of_a_transcript()
        path = self.transcript("s1", extra=start)
        self.assertGreater(path.stat().st_size, 300_000)
        self.assertIsNone(scbot.measure(path))
        first = self.tool("Read", file_path="x")
        self.assertFalse(self.denied(first))
        self.assertNotIn("not enforced", self.context(first))
        self.assertEqual(self.told_user(first), "")
        self.transcript("s1", 100_000)
        self.start("a1")
        self.transcript("s1", extra=start, agent="a1")
        sub = self.tool("Read", agent="a1", file_path="x")
        self.assertNotIn("not enforced", self.context(sub))
        self.assertEqual(self.told_user(sub), "")
        self.assertNotIn("fault", self.log())
        self.transcript("s1", 850_000, OPUS, agent="a1", extra=start)   # the reply comes in
        self.assertTrue(self.denied(self.tool("Read", agent="a1", file_path="x")))
        gone = self.hook("PreToolUse", "s5", tool_name="Read", tool_input={},   # still a fault
                         transcript_path=str(self.proj / "gone.jsonl"))
        self.assertIn("cannot find", self.told_user(gone))

    def changed_formats(self):
        """Review T035, finding 1: formats the guard does not know, 95% full, which read as the
        start state for ever. Each is (name, the file's bytes)."""
        usage = {"input_tokens": 2, "cache_creation_input_tokens": 1000,
                 "cache_read_input_tokens": 948_498, "output_tokens": 500}
        result = {"type": "user", "message": {"content": [{"type": "tool_result"}]}}
        cases = {
            "both entry types renamed": (
                {"type": "model", "message": {"model": OPUS, "usage": usage}},
                {"type": "human", "message": {"content": [{"type": "tool_result"}]}}),
            "'message' key renamed": (
                {"type": "assistant", "msg": {"model": OPUS, "usage": usage}},
                {"type": "user", "msg": {"content": [{"type": "tool_result"}]}}),
            "wrapped one level down": (
                {"v": 2, "entry": {"type": "assistant", "message": {"model": OPUS,
                                                                     "usage": usage}}},
                {"v": 2, "entry": result}),
            "results in their own type, reply renamed": (
                {"type": "assistant_message", "message": {"model": OPUS, "usage": usage}},
                {"type": "tool_result", "toolUseResult": "r"}),
            "message as a JSON string": (
                {"type": "assistant", "message": json.dumps({"model": OPUS, "usage": usage})},
                {"type": "user", "message": json.dumps(result["message"])}),
        }
        start = self.start_of_a_transcript()
        out = []
        for name, (reply, res) in cases.items():
            lines = start + [json.dumps(reply), json.dumps(res)] * 5
            out.append((name, ("\n".join(lines) + "\n").encode("utf-8")))
        today = start + [entry(950_000, OPUS), json.dumps(result)] * 5
        text = "\n".join(today) + "\n"
        import gzip
        out.append(("the file in UTF-16", text.encode("utf-16")))
        out.append(("the file compressed", gzip.compress(text.encode("utf-8"))))
        out.append(("400 KB of NUL bytes", b"\0" * 400_000))
        return out

    def test_a_format_it_does_not_know_is_said_once_the_grace_is_over(self):
        self.transcript("s0", 100_000)
        for n, (name, data) in enumerate(self.changed_formats()):
            sid, agent = "f%d" % n, "g%d" % n
            lead = self.transcript(sid)
            lead.write_bytes(data)
            sub = self.transcript(sid, agent=agent)
            sub.write_bytes(data)
            for who in ({}, {"agent": agent}):
                first = self.tool("Read", sid, file_path="x", **who)
                self.assertEqual(self.told_user(first), "", name)        # inside the grace
                self.shift += 59
                self.assertEqual(self.told_user(self.tool("Read", sid, file_path="x", **who)),
                                 "", name)
                self.shift += 2
                late = self.tool("Read", sid, file_path="x", **who)
                self.assertIn("not enforced", self.context(late), name)
                self.assertIn("not enforced", self.told_user(late), name)
                self.assertIn("no usage and no reply in", self.told_user(late), name)
                self.assertRegex(self.told_user(late), r"\b6\d s after its first tool call")
        self.assertEqual(self.log().count("no usage and no reply in"), 16)

    def test_the_grace_starts_at_the_first_tool_call_and_a_reply_ends_it(self):
        start = self.start_of_a_transcript()
        self.transcript("s1", extra=start)
        self.assertEqual(self.told_user(self.hook("UserPromptSubmit", prompt="hi")), "")
        self.shift += 600                                 # a long first reply before any tool
        self.assertEqual(self.told_user(self.tool("Read", file_path="x")), "")
        self.shift += 30
        self.transcript("s1", 300_000, extra=start)       # the reply reaches the file
        self.shift += 600
        result = self.tool("Read", file_path="x")
        self.assertEqual(self.told_user(result), "")
        self.assertNotIn("fault", self.log())
        self.assertEqual(scbot.held_to_grace(None, self.root / "m", None), None)
        self.assertFalse((self.root / "m").exists())       # no transcript: no marker
        clock = {"t": 5000.0}
        scbot.now = lambda: clock["t"]                     # tearDown puts the real clock back
        path, marker = self.proj / "s1.jsonl", self.root / "g.noreply"
        self.assertIsNone(scbot.held_to_grace(None, marker, path))
        clock["t"] += scbot.NO_REPLY_GRACE                 # exactly the grace: still quiet
        self.assertIsNone(scbot.held_to_grace(None, marker, path))
        clock["t"] += 0.5
        self.assertEqual(scbot.held_to_grace(None, marker, path)["fault"], "unreadable")
        self.assertEqual(scbot.held_to_grace({"pct": 1}, marker, path), {"pct": 1})

    def test_what_counts_as_a_finished_turn(self):
        path = self.proj / "t.jsonl"

        def turn(*lines, main_only=True):
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return scbot.turn_written(path, main_only)
        start = self.start_of_a_transcript()
        self.assertFalse(turn(*start))
        self.assertFalse(turn(*start, main_only=False))
        side = [json.dumps({"type": "assistant", "isSidechain": True,
                            "message": {"model": FABLE, "content": []}}),
                json.dumps({"type": "user", "isSidechain": True, "message": {"content": [
                    {"type": "tool_result"}]}})]
        self.assertFalse(turn(side[0]))                  # in a lead's file: another conversation
        self.assertFalse(turn(side[1]))
        self.assertTrue(turn(side[0], main_only=False))  # a sub-agent's own file is all sidechain
        self.assertTrue(turn(side[1], main_only=False))
        self.assertTrue(turn(json.dumps({"type": "assistant", "message": {"model": ""}})))
        self.assertTrue(turn("not json", json.dumps({"type": "user", "message": {"content": [
            "x", {"type": "tool_result"}]}})))
        self.assertFalse(turn(json.dumps({"type": "assistant", "message": "text"}),
                              json.dumps(["assistant", "tool_result"]),
                              json.dumps({"type": "user", "message": {"content": "tool_result"}})))
        self.assertFalse(turn(*start, '{"type": "assistant", "message": {"mod'))   # half written
        real = scbot.turn_written                     # gone between the two reads: as before,
        scbot.turn_written = lambda *a: (_ for _ in ()).throw(PermissionError("held"))
        try:                                          # nothing to measure, and no fault
            self.assertIsNone(scbot.measure_path(self.transcript("s1"), True))
        finally:
            scbot.turn_written = real
        with open(path, "wb") as f:                                    # too long to tell
            line = b"x" * (1 << 20) + b"\n"
            for _ in range(97):
                f.write(line)
        self.assertTrue(scbot.turn_written(path, True))
        with open(path, "r+b") as f:
            f.truncate(95 << 20)
        self.assertFalse(scbot.turn_written(path, True))

    def landing_between_the_reads(self, path, *lines):
        """Make `lines` reach `path` the moment the next usage read of `path` returns, as
        Claude Code's reply entries did at a first tool call (T378: the faults seen 2026-11-29
        and 2026-12-06, the landing between the reads inferred). Anything the measurement
        works out after that read, such as a size, sees the lines. Undone by the returned
        function."""
        real, landed = scbot.read_usage, []

        def late(*args, **kwargs):
            found = real(*args, **kwargs)
            if not landed and Path(args[0]) == Path(path):
                landed.append(True)
                with open(path, "ab") as f:
                    f.write("".join(line + "\n" for line in lines).encode("utf-8"))
            return found
        scbot.read_usage = late

        def undo():
            scbot.read_usage = real
        self.addCleanup(undo)
        return undo

    def test_a_reply_landing_between_the_two_reads_is_no_fault_at_the_first_call(self):
        """T378: twice a sub-agent's first tool call said the limits were off, on a transcript
        the guard reads well, because the reply landed between its two reads."""
        self.closing()                                  # R2: today's closing rule
        start = self.start_of_a_transcript()
        tool_use = {"type": "tool_use", "name": "Read"}
        self.transcript("s1", 100_000)
        self.start("a1")
        sub = self.transcript("s1", extra=start, agent="a1")
        size = sub.stat().st_size
        reply = json.loads(entry(850_000, OPUS, sidechain=True))
        reply["message"]["content"] = [tool_use]
        undo = self.landing_between_the_reads(sub, entry(850_000, OPUS, sidechain=True),
                                              json.dumps(reply))
        first = self.tool("Read", agent="a1", file_path="x")
        undo()
        self.assertGreater(sub.stat().st_size, size)                # the reply did land
        self.assertFalse(self.denied(first))
        self.assertNotIn("not enforced", self.context(first))
        self.assertEqual(self.told_user(first), "")
        self.assertNotIn("fault", self.log())
        self.assertTrue(self.denied(self.tool("Read", agent="a1", file_path="x")))  # read now
        lead = self.transcript("s2", extra=start)                    # a lead's first call too
        undo = self.landing_between_the_reads(lead, entry(850_000, OPUS))
        first = self.tool("Read", "s2", file_path="x")
        undo()
        self.assertEqual(self.told_user(first), "")
        self.assertNotIn("not enforced", self.context(first))
        self.assertNotIn("fault", self.log())
        later = self.tool("Agent", "s2", subagent_type="scbot-worker", prompt="p")
        self.assertTrue(self.denied(later))                          # read now: past its line
        self.assertIn("at 85%", self.reason(later))

    def test_a_reply_it_cannot_read_still_warns_at_the_next_call(self):
        """The same moment with a reply whose usage the guard cannot read: not in this call's
        reading, so this call is quiet; the next call reads it and warns, as before T378."""
        start = self.start_of_a_transcript()
        self.transcript("s1", 100_000)
        self.start("a1")
        sub = self.transcript("s1", extra=start, agent="a1")
        renamed = json.dumps({"type": "assistant", "isSidechain": True, "message": {
            "model": OPUS, "tally": {"input_tokens": 900_000}, "content": [{"type": "tool_use"}]}})
        undo = self.landing_between_the_reads(sub, renamed)
        first = self.tool("Read", agent="a1", file_path="x")
        undo()
        self.assertEqual(self.told_user(first), "")
        self.assertNotIn("fault", self.log())
        second = self.tool("Read", agent="a1", file_path="x")
        self.assertFalse(self.denied(second))
        self.assertIn("not enforced", self.context(second))
        self.assertIn("not enforced", self.told_user(second))
        self.assertIn("no usage in", self.log())
        self.assertEqual(self.log().count("fault unreadable"), 1)

    def test_both_reads_stop_at_the_size_they_are_given(self):
        path = self.proj / "t.jsonl"
        start = "\n".join(self.start_of_a_transcript()) + "\n"
        reply = entry(300_000, OPUS)
        path.write_bytes((start + reply + "\n").encode("utf-8"))     # LF: the offsets are exact
        before, whole = len(start.encode("utf-8")), path.stat().st_size
        self.assertEqual(whole, before + len(reply.encode("utf-8")) + 1)
        self.assertIsNone(scbot.read_usage(path, True, before))
        self.assertFalse(scbot.turn_written(path, True, before))
        half = before + len(reply) // 2                       # the reply half written
        self.assertIsNone(scbot.read_usage(path, True, half))
        self.assertFalse(scbot.turn_written(path, True, half))
        no_newline = whole - 1                                # all of it but its line end
        self.assertEqual(scbot.read_usage(path, True, no_newline), (300_000, OPUS))
        self.assertTrue(scbot.turn_written(path, True, no_newline))
        no_brace = whole - 2                                  # its closing brace not there yet
        self.assertIsNone(scbot.read_usage(path, True, no_brace))
        self.assertFalse(scbot.turn_written(path, True, no_brace))
        self.assertEqual(scbot.read_usage(path, True, whole), (300_000, OPUS))
        self.assertTrue(scbot.turn_written(path, True, whole))
        self.assertFalse(scbot.turn_written(path, True, 0))
        self.assertEqual(scbot.read_usage(path, True), (300_000, OPUS))   # no size: the file
        self.assertTrue(scbot.turn_written(path, True))
        self.assertIsNone(scbot.measure_path(self.transcript("s1", extra=[]), True))

    def test_an_unknown_model_is_said_and_not_enforced(self):
        self.transcript("s1", 950_000, "totally-new-model-9")
        result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
        self.assertFalse(self.denied(result))
        self.assertIn("no context window", self.told_user(result))

    def test_a_fault_of_its_own_lets_the_call_through_and_says_so(self):
        self.errors_ok = True
        self.transcript("s1", 970_000)
        real = scbot.measure_path
        scbot.measure_path = lambda *a, **k: 1 / 0
        try:
            result = self.tool("Read", file_path="x")
        finally:
            scbot.measure_path = real
        self.assertFalse(self.denied(result))
        self.assertIn("fault of its own", self.told_user(result))
        self.assertIn("ZeroDivisionError", self.log())

    def test_a_record_another_process_holds_for_a_moment_is_read_again(self):
        self.transcript("s1", 100_000)
        self.hook("SessionStart", source="startup")
        real, held = open, {"n": 0}

        def busy_once(path, *a, **k):
            if str(path).endswith("session.json") and held["n"] < 2:
                held["n"] += 1
                raise PermissionError("held by another process")
            return real(path, *a, **k)
        scbot.open = busy_once
        try:
            result = self.tool("Read", file_path="x")
        finally:
            del scbot.open
        self.assertNotIn("cannot read", self.told_user(result))
        self.assertEqual(held["n"], 2)

    def test_a_rename_refused_for_a_moment_is_tried_again(self):
        target = self.root / "x.json"
        real, held = os.replace, {"n": 0}

        def busy_twice(src, dst):
            if held["n"] < 3:
                held["n"] += 1
                raise PermissionError("in use")
            return real(src, dst)
        scbot.os.replace = busy_twice
        try:
            ok = scbot.write_json(target, {"a": 1})
        finally:
            scbot.os.replace = real
        self.assertTrue(ok)
        self.assertEqual(json.loads(target.read_text()), {"a": 1})

    def test_odd_tool_input_is_handled(self):
        self.transcript("s1", 100_000)
        self.transcript("s1", 850_000, OPUS, agent="a1")
        for odd in ("x", [1], None, 5):
            result = self.hook("PreToolUse", tool_name="Read", tool_input=odd, agent_id="a1",
                               agent_type="scbot-worker")
            self.assertTrue(self.denied(result), odd)


# ============================================================================================
class Lead(Sandbox):
    """Today's lead rules, in closing mode (R2): these tests are as they were before plan T529,
    with DISABLE_AUTO_COMPACT=1 set in the hook's environment."""

    def setUp(self):
        super().setUp()
        self.closing()

    def test_quiet_below_the_heads_up_line(self):
        self.transcript("s1", 300_000)
        self.assertIsNone(self.tool("Read", file_path="x"))
        self.assertIsNone(self.tool("Agent", subagent_type="scbot-worker", prompt="p"))

    def test_heads_up_from_20_under_the_line_exactly_and_said_once(self):
        self.transcript("s1", pct(LEAD - 20, -1))
        self.assertIsNone(self.tool("Read", file_path="x"))
        self.transcript("s1", pct(LEAD - 20))
        self.assertIn("%d%%" % (LEAD - 20), self.context(self.tool("Read", file_path="x")))
        self.assertIsNone(self.tool("Read", file_path="y"))
        self.transcript("s1", pct(LEAD - 18))
        self.assertIsNone(self.tool("Read", file_path="y"))           # once per band

    def test_pending_from_the_line_exactly(self):
        self.transcript("s1", pct(LEAD, -1))
        self.assertIsNone(self.tool("Agent", subagent_type="scbot-worker", prompt="p"))
        self.transcript("s2", pct(LEAD))
        self.assertTrue(self.denied(self.tool("Agent", "s2", subagent_type="scbot-worker")))

    def test_pending_closing_refuses_new_sub_agents_and_lets_closing_work_through(self):
        self.transcript("s1", pct(LEAD + 1))
        self.start("a1")
        result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
        self.assertTrue(self.denied(result))
        self.assertIn("pending closing", self.reason(result))
        self.assertIn("1 sub-agent is still running", self.reason(result))
        self.assertTrue(self.denied(self.tool("Workflow", script="x")))
        for name in ("Write", "Edit", "Bash", "Read", "Grep", "AskUserQuestion", "Artifact",
                     "Skill", "mcp__x__y"):
            self.assertFalse(self.denied(self.tool(name, file_path="notes.md")), name)
        prompt = self.hook("UserPromptSubmit", prompt="one more thing")
        self.assertIn("pending closing", self.context(prompt))
        self.assertTrue(self.session()["pending"])

    def test_the_pending_notice_comes_once_per_percent(self):
        self.transcript("s1", pct(LEAD + 1, 2_000))
        self.assertIn("%d%%" % (LEAD + 1), self.context(self.tool("Write", file_path="n.md")))
        self.assertIsNone(self.tool("Write", file_path="n.md"))
        self.transcript("s1", pct(LEAD + 2, 2_000))
        self.assertIn("%d%%" % (LEAD + 2), self.context(self.tool("Write", file_path="n.md")))

    def test_pending_follows_the_meter_down_again(self):
        self.transcript("s1", pct(LEAD + 1))
        self.assertTrue(self.denied(self.tool("Agent", subagent_type="scbot-worker")))
        self.transcript("s1", 100_000)                 # a typed /compact
        result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
        self.assertFalse(self.denied(result))
        self.assertIn("no longer pending closing", self.context(result))
        self.assertNotIn("pending", self.session())
        self.assertNotIn("pending closing", self.context(
            self.hook("UserPromptSubmit", prompt="next")))

    def test_pending_follows_the_meter_in_a_prompt_too(self):
        self.transcript("s1", pct(LEAD + 1))
        self.assertIn("pending closing", self.context(self.hook("UserPromptSubmit", prompt="a")))
        self.transcript("s1", pct(LEAD - 30))
        text = self.context(self.hook("UserPromptSubmit", prompt="b"))
        self.assertIn("no longer pending", text)
        self.assertNotIn("is pending closing", text)

    def test_a_reading_above_the_table_clears_pending(self):
        self.transcript("s1", 185_000, "claude-sonnet-4-6")
        self.assertTrue(self.denied(self.tool("Agent", subagent_type="scbot-worker")))
        self.transcript("s1", 300_000, "claude-sonnet-4-6")
        result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
        self.assertFalse(self.denied(result))
        self.assertIn("no longer pending", self.context(result))

    def test_a_resume_of_a_finished_sub_agent_is_refused_when_pending_by_id_or_name(self):
        self.transcript("s1", pct(LEAD, 5_000))
        self.start("a1")
        self.start("a2")
        self.hook("PostToolUse", tool_name="Agent", tool_input={"name": "helper"},
                  tool_response={"agentId": "a1"})
        self.stop("a1")
        self.assertTrue(self.denied(self.tool("SendMessage", to="a1", message="go on")))
        self.assertTrue(self.denied(self.tool("SendMessage", to="helper", message="go on")))
        self.assertFalse(self.denied(self.tool("SendMessage", to="a2", message="status?")))

    def test_the_reserve_from_10_past_the_line_exactly(self):
        self.transcript("s1", pct(LEAD + 10, -1))
        self.assertFalse(self.denied(self.tool("Grep", pattern="x")))
        self.transcript("s2", pct(LEAD + 10))
        self.assertTrue(self.denied(self.tool("Grep", "s2", pattern="x")))

    def test_a_full_crew_running_is_the_most_and_a_slot_frees_when_one_stops(self):
        self.transcript("s1", 100_000)
        for n in range(FULL):
            self.start("a%d" % n)
        result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
        self.assertTrue(self.denied(result))
        self.assertIn("%d sub-agents are running" % FULL, self.reason(result))
        self.assertIn("crew --session SCBOT", self.reason(result))
        self.assertNotIn("crew clear", self.reason(result))
        self.stop("a3")
        self.assertIsNone(self.tool("Agent", subagent_type="scbot-worker", prompt="p"))
        self.start("a%d" % FULL)
        self.assertTrue(self.denied(self.tool("SendMessage", to="a3", message="more")))

    def test_each_role_runs_on_its_own_model_and_effort(self):
        # The user's rules: two types, both on Opus 5.5 at xhigh, from 2026-11-29 to 2026-12-04
        # (the Architect was on Fable 5.2 until then). From 2026-12-04 four types: the
        # Architect on Fable 5.2, the Designer, the Worker and the Reviewer on Opus 5.5, all at
        # xhigh. From 2026-12-21 all four on Opus 5.6 at xhigh, the Architect included. Since
        # 2026-12-25 the Architect on Fable 5.2 again, the other three on Opus 5.6.
        # Changed on purpose in T244 (this pinned both types to Opus), in T1093 (this held
        # the Architect to Fable and the other three to Opus 5.5) and in T1181.
        self.assertEqual(scbot.CREW_ROLES, {"scbot-architect": (FABLE, "fable"),
                                            "scbot-designer": (OPUS, "opus"),
                                            "scbot-worker": (OPUS, "opus"),
                                            "scbot-reviewer": (OPUS, "opus")})
        self.transcript("s1", 100_000)
        ok = [dict(subagent_type="general-purpose", model="haiku"),
              dict(subagent_type="general-purpose", model="opus"),
              dict(subagent_type="general-purpose", model="fable"),
              dict(subagent_type="general-purpose", model=OLD_OPUS),
              dict(subagent_type="scbot-architect"),
              dict(subagent_type="scbot-architect", model="fable"),
              dict(subagent_type="scbot-architect", model=FABLE, effort="xhigh")]
        bad = [dict(subagent_type="scbot-architect", model="opus"),
               dict(subagent_type="scbot-architect", model=OPUS),
               dict(subagent_type="scbot-architect", model=OLD_OPUS),
               dict(subagent_type="scbot-architect", model="sonnet"),
               dict(subagent_type="scbot-architect", effort="high")]
        for kind in ("scbot-designer", "scbot-worker", "scbot-reviewer"):
            ok += [dict(subagent_type=kind), dict(subagent_type=kind, model="opus"),
                   dict(subagent_type=kind, model=OPUS, effort="xhigh")]
            bad += [dict(subagent_type=kind, model="fable"), dict(subagent_type=kind, model=FABLE),
                    dict(subagent_type=kind, model=OLD_OPUS),
                    dict(subagent_type=kind, model="sonnet"), dict(subagent_type=kind, effort="high")]
        # Every effort but xhigh is refused, above it as below it (review T245, finding F2: its
        # mutation M08, max let through, passed the suite).
        for kind in scbot.CREW_ROLES:
            bad += [dict(subagent_type=kind, effort="max"), dict(subagent_type=kind, effort="low"),
                    dict(subagent_type=kind, model=scbot.CREW_ROLES[kind][1], effort="max")]
        for n, call in enumerate(ok):          # each start's slot is let go after its call
            token = "t%d" % n
            self.assertIsNone(self.tool("Agent", prompt="p", tool_use_id=token, **call), call)
            self.hook("PostToolUse", tool_name="Agent", tool_use_id=token, tool_input={},
                      tool_response={})
        for call in bad:
            self.assertTrue(self.denied(self.tool("Agent", prompt="p", **call)), call)

    def test_a_crew_type_asked_for_on_another_model_is_refused_and_told_why(self):
        # The user may ask for another model by name, but the Agent call does not show whose
        # request it carries, so the guard refuses it for a crew type either way and names the
        # model to use. That member then runs as the general-purpose type, which the guard lets
        # by. Changed on purpose in T244: this was the Architect asked for on Fable, refused
        # while the Architect was held to Opus; in T1093: from 2026-12-21 every role was on
        # Opus 5.6; and in T1181: since 2026-12-25 the Architect is on Fable 5.2, so asked for
        # on any Opus it is refused.
        self.transcript("s1", 100_000)
        cases = [("scbot-architect", ("opus", OPUS, OLD_OPUS), FABLE),
                 ("scbot-designer", ("fable", FABLE), OPUS),
                 ("scbot-reviewer", ("fable", FABLE, OLD_OPUS), OPUS)]
        # The Task tool starts an agent as Agent does, so it is held the same way (review T245,
        # finding F2: its mutation M18, the rule checked for Agent alone, passed the suite).
        for tool in ("Agent", "Task"):
            for kind, asked_for, model in cases + [("scbot-worker", ("fable", FABLE), OPUS)]:
                for asked in asked_for:
                    result = self.tool(tool, prompt="p", subagent_type=kind, model=asked)
                    self.assertTrue(self.denied(result), (tool, kind, asked))
                    said = self.reason(result)
                    self.assertIn("%s role runs on %s only" % (kind, model), said)
                    self.assertIn("model '%s'" % asked, said)
                    self.assertIn("Leave `model` out", said)
            said = self.reason(self.tool(tool, prompt="p", subagent_type="scbot-reviewer",
                                         effort="max"))
            self.assertIn("scbot-reviewer role runs at xhigh effort only", said, tool)
        self.assertEqual(self.running(), 0)             # a refused start holds no slot
        self.assertIsNone(self.tool("Agent", prompt="p", subagent_type="general-purpose",
                                    model=OPUS))

    def test_a_fork_is_refused_from_40_exactly(self):
        self.transcript("s1", 399_999)
        self.assertIsNone(self.tool("Agent", subagent_type="fork", prompt="p"))
        self.transcript("s2", 400_000)
        refused = self.tool("Agent", "s2", subagent_type="fork", prompt="p")
        self.assertTrue(self.denied(refused))
        # It names what to start instead: one of the four crew types (T244).
        for kind in ("scbot-architect", "scbot-designer", "scbot-worker", "scbot-reviewer"):
            self.assertIn(kind, self.reason(refused))

    def test_the_defaults_are_the_users_figures(self):
        # The user, 2026-12-25: twelve running at once (eight from 2026-12-04). The user,
        # 2026-12-04: a crew member's line at 45 (never past 50). The user, 2026-12-06: a lead pending closing at 80 with its reading closed at
        # 90 (65 and 75 from 2026-12-04). Until 2026-12-04 6, 80, 90 and a reserve from 96.
        self.assertEqual((DEFAULTS["SCBOT_CREW_MAX"], CREW, LEAD), (12, 45, 80))
        scbot.load_limits()
        self.assertEqual((scbot.CREW_WRAP, scbot.LEAD_HEADS_UP, scbot.LEAD_LOW), (40, 60, 90))
        # A lead that compacts (plan T529): Claude Code compacts it near 75 percent, the user's
        # point since 2026-12-09 (a window of 783,000; about 90 percent and 930,000 before). The
        # state notice 15 and 10 under it, the hold 5 under, the ceiling 5 over, a compaction
        # 10 under it said as early; 75, 80, 85, 95 and 80 with the point at 90.
        self.assertEqual((scbot.LEAD_STATE, scbot.LEAD_STATE_AGAIN, scbot.LEAD_HOLD,
                          scbot.LEAD_CEILING, scbot.LEAD_COMPACT_MIN), (60, 65, 70, 80, 65))
        self.assertEqual((scbot.CREW_COMPACT_BLOCK, scbot.WINDOW_MIN), (60, 750_000))

    def test_limits_come_from_the_environment(self):
        self.transcript("s1", 520_000)
        os.environ["SCBOT_LEAD_LIMIT"] = "50"
        self.assertTrue(self.denied(self.tool("Agent", subagent_type="scbot-worker")))


# ============================================================================================
class Counting(Sandbox):
    """Finding 3 and 7: the running count reserves, and heals itself."""

    def test_four_starts_in_one_message_while_two_slots_are_free_let_two_through(self):
        self.transcript("s1", 100_000)
        for n in range(FULL - 2):
            self.start("p%d" % n)
        results = [self.tool("Agent", tool_use_id="t%d" % n, subagent_type="scbot-worker")
                   for n in range(4)]
        self.assertEqual([self.denied(r) for r in results], [False, False, True, True])
        self.assertIn("2 starting", self.reason(results[2]))

    def test_four_resumes_while_two_slots_are_free_let_two_through(self):
        self.transcript("s1", 100_000)
        for n in range(4):
            self.start("f%d" % n)
            self.stop("f%d" % n)
        for n in range(FULL - 2):
            self.start("p%d" % n)
        results = [self.tool("SendMessage", to="f%d" % n, message="go") for n in range(4)]
        self.assertEqual([self.denied(r) for r in results], [False, False, True, True])

    def test_workflow_counts_like_agent(self):
        self.transcript("s1", 100_000)
        for n in range(FULL):
            self.start("a%d" % n)
        self.assertTrue(self.denied(self.tool("Workflow", script="x")))
        self.transcript("s1", 100_000, agent="a0")
        self.assertTrue(self.denied(self.tool("Workflow", agent="a0", script="x")))

    def test_a_start_takes_the_slot_held_for_it(self):
        self.transcript("s1", 100_000)
        for n in range(FULL - 1):
            self.start("a%d" % n)
        self.assertIsNone(self.tool("Agent", tool_use_id="t1", subagent_type="scbot-worker"))
        self.assertEqual(self.running(), FULL)
        self.start("a%d" % (FULL - 1))
        self.assertEqual(self.running(), FULL)              # not one more
        self.assertTrue(self.denied(self.tool("Agent", tool_use_id="t2",
                                              subagent_type="scbot-worker")))

    def test_a_held_slot_lapses_and_the_calls_result_frees_it(self):
        self.transcript("s1", 100_000)
        os.environ["SCBOT_CREW_MAX"] = "1"
        self.assertIsNone(self.tool("Agent", tool_use_id="t1", subagent_type="scbot-worker"))
        self.assertTrue(self.denied(self.tool("Agent", tool_use_id="t2",
                                              subagent_type="scbot-worker")))
        self.hook("PostToolUse", tool_name="Agent", tool_use_id="t1", tool_input={},
                  tool_response={"agentId": "x"})          # the call ended, no start seen
        self.assertIsNone(self.tool("Agent", tool_use_id="t3", subagent_type="scbot-worker"))
        self.shift = 110                                    # a start has not come yet
        self.assertTrue(self.denied(self.tool("Agent", tool_use_id="t4",
                                              subagent_type="scbot-worker")))
        self.shift = 125                                    # it never came: the slot lapsed
        self.assertIsNone(self.tool("Agent", tool_use_id="t5", subagent_type="scbot-worker"))

    def test_a_tool_call_refreshes_the_members_mark_within_minutes(self):
        self.transcript("s1", 100_000)
        self.start("k1")
        self.transcript("s1", 50_000, OPUS, agent="k1")
        seen = self.root / ".claude/scbot/state/s1/crew/k1.seen"
        self.tool("Bash", agent="k1", command="ls")
        first = os.stat(seen).st_mtime
        self.shift = 2 * MIN
        self.tool("Bash", agent="k1", command="ls")
        self.assertGreater(os.stat(seen).st_mtime, first + 100)

    def test_a_held_lock_costs_a_call_two_seconds_at_most(self):
        scbot.LOCK_WAIT = self.real_wait
        self.transcript("s1", 100_000)
        (self.root / ".claude/scbot/state/s1/crew").mkdir(parents=True)
        (self.root / ".claude/scbot/state/s1/crew/.lock").write_text("1")
        began = time.time()
        self.assertFalse(self.denied(self.tool("Agent", subagent_type="scbot-worker")))
        self.assertLess(time.time() - began, 3.5)       # the hooks' timeout is 10 s

    def test_a_silent_member_stops_counting_and_a_busy_one_does_not(self):
        self.transcript("s1", 100_000)
        for n in range(FULL):
            self.start("k%d" % n)
        busy = self.transcript("s1", 50_000, OPUS, agent="k0")
        self.shift = 31 * MIN
        os.utime(busy, (time.time() + self.shift, time.time() + self.shift))
        self.transcript("s1", 100_000)
        result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
        self.assertFalse(self.denied(result))
        code, out = self.cli("crew", "--session", "SCBOT")
        self.assertIn("k0", out)
        self.assertIn("silent", out)
        self.assertEqual(self.running(), 2)          # k0, still writing, and the new start

    def test_a_tool_call_keeps_a_member_counted(self):
        self.transcript("s1", 100_000)
        self.start("k1")
        self.transcript("s1", 50_000, OPUS, agent="k1")
        self.shift = 25 * MIN
        self.tool("Bash", agent="k1", command="x")         # refreshes its .seen marker
        self.shift = 50 * MIN
        os.utime(self.proj / "s1/subagents/agent-k1.jsonl", (0, 0))
        self.transcript("s1", 100_000)
        self.assertEqual(self.running(), 1)

    def test_session_end_and_resume_end_the_crew(self):
        self.transcript("s1", 100_000)
        for n in range(FULL):
            self.start("k%d" % n)
        self.hook("SessionEnd")
        self.assertEqual(self.session()["ended"][:2], "20")
        self.assertIn("ended", self.cli("status", "--all")[1])
        self.assertEqual(self.running(), 0)
        for n in range(FULL):
            self.start("m%d" % n)
        self.hook("SessionStart", source="resume")
        self.assertEqual(self.running(), 0)
        self.assertIsNone(self.tool("Agent", subagent_type="scbot-worker", prompt="p"))

    def test_crew_clear_frees_a_stuck_slot_but_not_a_busy_one(self):
        self.transcript("s1", 100_000)
        for n in range(FULL):
            self.start("k%d" % n)
        self.assertTrue(self.denied(self.tool("Agent", subagent_type="scbot-worker")))
        code, out = self.cli("crew", "clear", "--session", "SCBOT", "k3")
        self.assertEqual(code, 1)                           # active a moment ago
        self.assertIn("--force", out)
        self.assertEqual(self.cli("crew", "clear", "--session", "SCBOT", "--all")[0], 1)
        self.assertEqual(self.running(), FULL)
        self.shift = 6 * MIN                                # quiet for six minutes
        self.assertEqual(self.cli("crew", "clear", "--session", "SCBOT", "k3")[0], 0)
        self.assertIsNone(self.tool("Agent", subagent_type="scbot-worker", prompt="p"))
        self.assertEqual(self.cli("crew", "clear", "--session", "SCBOT", "zz")[0], 1)
        self.shift = 0
        self.start("z9")
        self.assertEqual(self.cli("crew", "clear", "--session", "SCBOT", "--all")[0], 1)
        self.assertEqual(self.cli("crew", "clear", "--session", "SCBOT", "--all",
                                  "--force")[0], 0)
        self.assertEqual(self.running(), 0)

    def test_a_cleared_or_silent_member_that_acts_again_counts_again(self):
        self.transcript("s1", 100_000)
        for n in range(FULL):
            self.start("k%d" % n)
        self.cli("crew", "clear", "--session", "SCBOT", "k0", "--force")
        self.assertEqual(self.running(), FULL - 1)
        self.shift = 2 * MIN
        self.tool("Bash", agent="k0", command="ls")         # it was still at work
        self.assertEqual(self.running(), FULL)
        self.assertTrue(self.denied(self.tool("Agent", subagent_type="scbot-worker")))
        self.shift = 40 * MIN                               # all of them silent past the bound
        self.transcript("s1", 100_000)
        self.assertEqual(self.running(), 0)
        self.tool("Bash", agent="k1", command="ls")
        self.assertEqual(self.running(), 1)

    def test_a_workflow_that_fans_out_is_counted_and_blocks_the_next_start(self):
        self.transcript("s1", 100_000)
        for n in range(FULL - 1):
            self.start("q%d" % n)
        self.assertIsNone(self.tool("Workflow", tool_use_id="wf1", script="x"))
        for n in range(4):
            self.start("wf%d" % n, kind="general-purpose")
        self.assertEqual(self.running(), FULL + 3)
        self.assertTrue(self.denied(self.tool("Agent", subagent_type="scbot-worker")))
        self.assertTrue(self.denied(self.tool("Workflow", script="y")))

    def test_a_held_crew_lock_lets_the_start_through_and_says_so(self):
        self.transcript("s1", 100_000)
        self.start("k1")
        lock = self.root / ".claude/scbot/state/s1/crew/.lock"
        lock.write_text("99999")
        result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
        self.assertFalse(self.denied(result))
        self.assertIn("lock file", self.told_user(result))

    def test_a_leftover_lock_cannot_lose_a_stop(self):
        self.transcript("s1", 100_000)
        self.start("L1")
        (self.root / ".claude/scbot/state/s1/crew/.lock").write_text("99999")
        began = time.time()
        self.stop("L1")
        self.assertLess(time.time() - began, 3)
        self.assertEqual(self.running(), 0)

    def test_an_old_or_future_dated_lock_is_broken(self):
        self.transcript("s1", 100_000)
        lock = self.root / ".claude/scbot/state/s1/crew/.lock"
        for offset in (-60, 600):
            self.start("k1")
            lock.write_text("1")
            os.utime(lock, (time.time() + offset, time.time() + offset))
            result = self.tool("Agent", subagent_type="scbot-worker", prompt="p")
            self.assertFalse(self.denied(result))
            self.assertNotIn("lock file", self.told_user(result), offset)
            self.assertFalse(lock.exists())

    def test_a_reader_holding_the_record_cannot_lose_a_stop(self):
        self.transcript("s1", 100_000)
        self.start("h1")
        meta = self.root / ".claude/scbot/state/s1/crew/h1.json"
        with open(meta, "rb"):                     # on Windows this blocks a rename onto it
            self.stop("h1")
        self.assertEqual(self.running(), 0)

    def test_a_mismatched_id_in_the_agent_result_makes_no_phantom(self):
        self.transcript("s1", 100_000)
        self.start("agent-x1")
        self.hook("PostToolUse", tool_name="Agent", tool_input={"description": "d"},
                  tool_response={"agentId": "task_x1"})
        self.stop("agent-x1")
        self.assertEqual(self.running(), 0)

    def test_the_result_of_an_agent_call_names_the_member(self):
        self.transcript("s1", 100_000)
        self.start("a1")
        self.hook("PostToolUse", tool_name="Agent", tool_input={"description": "wire stage 3"},
                  tool_response={"agentId": "a1", "resolvedModel": OPUS})
        self.assertIn("wire stage 3", self.cli("crew", "--session", "SCBOT")[1])

    def test_starts_from_real_processes_at_once_never_pass_the_cap(self):
        self.transcript("s1", 100_000)
        self.hook("SessionStart", source="startup")

        def call(n):
            payload = {"hook_event_name": "PreToolUse", "session_id": "s1", "tool_name": "Agent",
                       "tool_use_id": "par%d" % n, "tool_input": {"subagent_type": "Explore"},
                       "transcript_path": str(self.proj / "s1.jsonl")}
            return self.run_script(["-S", str(SCRIPT), "hook"], json.dumps(payload).encode())

        with ThreadPoolExecutor(FULL + 2) as pool:
            results = list(pool.map(call, range(FULL + 2)))
        allowed = [r for r in results if b'"deny"' not in r[1]]
        self.assertTrue(all(r[0] == 0 for r in results))
        self.assertLessEqual(len(allowed), FULL)
        self.assertGreaterEqual(len(allowed), 1)


# ============================================================================================
class Crew(Sandbox):
    def test_a_sub_agent_cannot_start_sub_agents(self):
        self.transcript("s1", 100_000)
        self.transcript("s1", 50_000, OPUS, agent="a1")
        for name in ("Agent", "Task", "Workflow"):
            self.assertTrue(self.denied(self.tool(name, agent="a1", subagent_type="Explore")),
                            name)
        self.start("a2")
        self.stop("a2")
        self.assertTrue(self.denied(self.tool("SendMessage", agent="a1", to="a2", message="x")))
        self.assertFalse(self.denied(self.tool("SendMessage", agent="a1", to="main",
                                               message="a question")))

    def test_notices_at_20_and_5_under_the_cap_exactly_then_the_cap_exactly(self):
        self.transcript("s1", 100_000)
        self.transcript("s1", pct(CREW - 20, -1), OPUS, agent="a1")
        self.assertIsNone(self.tool("Read", agent="a1", file_path="x"))
        self.transcript("s1", pct(CREW - 20), OPUS, agent="a1")
        self.assertIn("%d%%" % (CREW - 20), self.context(self.tool("Read", agent="a1",
                                                                    file_path="x")))
        self.assertIsNone(self.tool("Read", agent="a1", file_path="x"))
        self.transcript("s1", pct(CREW - 5, -1), OPUS, agent="a1")
        self.assertIsNone(self.tool("Read", agent="a1", file_path="x"))
        self.transcript("s1", pct(CREW - 5), OPUS, agent="a1")
        wrap = self.tool("Grep", agent="a1", pattern="x")
        self.assertFalse(self.denied(wrap))
        self.assertIn("clean boundary", self.context(wrap))
        self.transcript("s1", pct(CREW, -1), OPUS, agent="a1")
        self.assertFalse(self.denied(self.tool("Read", agent="a1", file_path="x")))
        self.transcript("s1", pct(CREW), OPUS, agent="a1")
        self.assertTrue(self.denied(self.tool("Read", agent="a1", file_path="x")))

    def test_the_wrap_and_cap_notices_come_once_per_percent(self):
        self.transcript("s1", 100_000)
        self.transcript("s1", pct(CREW - 4), OPUS, agent="a1")
        self.assertIn("%d%%" % (CREW - 4), self.context(self.tool("Bash", agent="a1", command="x")))
        self.assertIsNone(self.tool("Bash", agent="a1", command="x"))
        self.transcript("s1", pct(CREW - 3), OPUS, agent="a1")
        self.assertIn("%d%%" % (CREW - 3), self.context(self.tool("Bash", agent="a1", command="x")))
        self.transcript("s1", pct(CREW + 1), OPUS, agent="a1")
        self.assertIn("%d%%" % (CREW + 1), self.context(self.tool("Bash", agent="a1", command="x")))
        self.assertIsNone(self.tool("Bash", agent="a1", command="x"))
        self.transcript("s1", pct(CREW + 2), OPUS, agent="a1")
        self.assertIn("%d%%" % (CREW + 2), self.context(self.tool("Bash", agent="a1", command="x")))

    def test_the_cap_is_measured_on_the_sub_agents_own_transcript(self):
        self.transcript("s1", 950_000)
        self.transcript("s1", 100_000, OPUS, agent="a1")
        self.assertIsNone(self.tool("Read", agent="a1", file_path="x"))
        self.transcript("s1", 100_000)
        self.transcript("s1", 170_000, "claude-haiku-4-5", agent="a2")
        self.assertTrue(self.denied(self.tool("Read", agent="a2", file_path="x")))

    def test_start_notice_and_resume_counts_as_running_again(self):
        self.transcript("s1", 100_000)
        text = self.context(self.start("agent-a1", kind="scbot-architect"))
        for part in ("crew member of session SCBOT", "cannot start sub-agents", "%d%%" % CREW,
                     ".claude/scbot/notes/agent-a1/", "SendMessage", "6,000 characters"):
            self.assertIn(part, text)
        self.assertNotIn("characters", self.context(self.start("e1", kind="Explore")))
        self.stop("e1", kind="Explore")
        self.stop("a1", kind="scbot-architect")
        code, out = self.cli("status", "--session", "SCBOT")
        self.assertIn("running 0 of 12", out)
        self.start("a1", kind="scbot-architect")
        self.assertIn("running 1 of 12", self.cli("status", "--session", "SCBOT")[1])

    def test_the_architect_does_not_edit_the_implementation(self):
        self.transcript("s1", 100_000)
        root = self.root.as_posix()
        blocked = ["tools/gamedata.py", "MOZA.xml", "dashboard/scdash/service.py",
                   "dashboard/web/app.js", ".claude/worktrees/agent-x/dashboard/web/style.css",
                   "cards/MOZA_MTQ_ref.svg", "reference/SC_KEYBINDS_DATABASE_v5.0.md",
                   "Tools/GameData.py"]
        allowed = ["dashboard/PLAN.md", "dashboard/design/avionics/index.html",
                   "dashboard/data/design/rig/NOTES.md", ".claude/scbot/notes/T001/PLAN.md",
                   "prompts/SCBOT-WORKER.md"]
        for path in blocked:
            result = self.tool("Write", agent="a1", agent_type="scbot-architect",
                               file_path="%s/%s" % (root, path))
            self.assertTrue(self.denied(result), path)
        relative = self.tool("Edit", agent="a1", agent_type="scbot-architect",
                             file_path="tools\\scbot.py")
        self.assertTrue(self.denied(relative))
        for path in allowed:
            self.assertFalse(self.denied(self.tool("Edit", agent="a1",
                             agent_type="scbot-architect", file_path="%s/%s" % (root, path))))
        self.assertFalse(self.denied(self.tool("Write", agent="a2", agent_type="scbot-worker",
                                               file_path=root + "/tools/gamedata.py")))
        said = self.reason(self.tool("Write", agent="a1", agent_type="scbot-architect",
                                     file_path=root + "/MOZA.xml"))
        self.assertIn("the Architect role does not change it", said)
        self.assertIn("brief for a Worker", said)

    # The fences of 2026-12-04 (T244): the Designer is kept off the implementation as the
    # Architect is, and the Reviewer off the whole repo but .claude/scbot/notes/ (all of
    # .claude/scbot/ until review T245, finding F1).
    FENCED = ["tools/gamedata.py", "MOZA.xml", "dashboard/scdash/service.py",
              "dashboard/web/app.js", ".claude/worktrees/agent-x/dashboard/web/style.css",
              "cards/MOZA_MTQ_ref.svg", "reference/SC_KEYBINDS_DATABASE_v5.0.md",
              "Tools/GameData.py", "dashboard/tests/test_rig.py", "dashboard/scdash.py"]

    def test_the_designer_does_not_edit_the_implementation(self):
        self.transcript("s1", 100_000)
        root = self.root.as_posix()
        for path in self.FENCED:
            for tool, field in (("Write", "file_path"), ("Edit", "file_path"),
                                ("MultiEdit", "file_path"), ("NotebookEdit", "notebook_path")):
                result = self.tool(tool, agent="d1", agent_type="scbot-designer",
                                   **{field: "%s/%s" % (root, path)})
                self.assertTrue(self.denied(result), (tool, path))
        said = self.reason(self.tool("Write", agent="d1", agent_type="scbot-designer",
                                     file_path=root + "/dashboard/web/style.css"))
        self.assertIn("dashboard/web/style.css is part of the implementation", said)
        self.assertIn("the Designer role does not change it", said)
        self.assertIn("design/ folder", said)
        self.assertIn("a Worker's", said)
        self.assertNotIn("Architect", said)
        self.assertTrue(self.denied(self.tool("Edit", agent="d1", agent_type="scbot-designer",
                                              file_path="dashboard\\web\\index.html")))
        allowed = ["dashboard/design/modes/mockup.html", "dashboard/design/modes/shot.png",
                   ".claude/scbot/notes/T001/NOTES.md", "dashboard/DECISIONS.md"]
        for path in allowed:
            self.assertFalse(self.denied(self.tool("Write", agent="d1", agent_type="scbot-designer",
                                                   file_path="%s/%s" % (root, path))), path)
        outside = (self.home / "scratch" / "tools" / "x.py").as_posix()
        self.assertFalse(self.denied(self.tool("Write", agent="d1", agent_type="scbot-designer",
                                               file_path=outside)))
        for tool, extra in (("Read", dict(file_path=root + "/MOZA.xml")),
                            ("Bash", dict(command="python tools/regen_cards.py"))):
            self.assertFalse(self.denied(self.tool(tool, agent="d1", agent_type="scbot-designer",
                                                   **extra)), tool)

    def test_the_implementation_fence_reads_a_relative_path_from_the_calls_cwd(self):
        # Review T245, finding F2 (its mutation M04, the fence handed no cwd, passed the suite):
        # a relative path is the call's cwd joined to it, not the repo root joined to it.
        self.transcript("s1", 100_000)

        def write(kind, cwd, path):
            return self.hook("PreToolUse", agent_id="x1", agent_type=kind, cwd=str(cwd),
                             tool_name="Write", tool_input={"file_path": path})
        scratch = self.home / "scratch"
        for kind in ("scbot-designer", "scbot-architect"):
            # Outside the repo: open, though the same name at the root is implementation.
            for path in ("tools/scbot.py", "MOZA.xml", "dashboard\\web\\app.js"):
                self.assertFalse(self.denied(write(kind, scratch, path)), (kind, path))
            # Inside it, from a subfolder or a worktree: the cwd decides what the path is.
            for cwd, path in ((self.root / "dashboard", "web/app.js"),
                              (self.root / "dashboard", "scdash.py"),
                              (self.root / "dashboard" / "web", "../scdash/service.py"),
                              (self.root / ".claude/worktrees/T1", "MOZA.xml"),
                              (self.root / ".claude/worktrees/T1/tools", "scbot.py")):
                said = self.reason(write(kind, cwd, path))
                self.assertIn("is part of the implementation", said, (kind, cwd, path))
            # And a path that is implementation only from the root is open from a subfolder.
            for cwd, path in ((self.root / "dashboard", "tools/scbot.py"),
                              (self.root / "prompts", "MOZA.xml")):
                self.assertFalse(self.denied(write(kind, cwd, path)), (kind, cwd, path))

    def test_the_reviewer_changes_nothing_in_the_repo(self):
        self.transcript("s1", 100_000)
        root = self.root.as_posix()
        blocked = self.FENCED + [
            "README.md", "prompts/SCBOT-WORKER.md", "dashboard/design/modes/mockup.html",
            "dashboard/DECISIONS.md", ".claude/settings.json", ".claude/agents/scbot-reviewer.md",
            ".claude/worktrees/T1/tools/scbot.py", ".claude/worktrees/T1/README.md",
            ".claude/worktrees/T1/.claude/scbot/notes/T1/NOTES.md",     # a worktree's own copy
            ".claude/scbot/../../MOZA.xml", ".claude/scbotx/notes.md", ".claude/scbot",
            # The rest of .claude/scbot/ (review T245, finding F1): the installed guard every
            # hook runs, the guard's records, the queue, the saved reports.
            ".claude/scbot/bin/scbot.py", ".claude/scbot/BIN/scbot.py",
            ".claude/scbot/state/s1/session.json", ".claude/scbot/queue/T1.md",
            ".claude/scbot/reports/SCBOT/r1.md", ".claude/scbot/installed.json",
            ".claude/scbot/guard.log", ".claude/scbot/notes", ".claude/scbot/notesx/a.md",
            ".claude/scbot/notes/../bin/scbot.py"]
        for path in blocked:
            for tool, field in (("Write", "file_path"), ("Edit", "file_path"),
                                ("MultiEdit", "file_path"), ("NotebookEdit", "notebook_path")):
                result = self.tool(tool, agent="r1", agent_type="scbot-reviewer",
                                   **{field: "%s/%s" % (root, path)})
                self.assertTrue(self.denied(result), (tool, path))
        said = self.reason(self.tool("Write", agent="r1", agent_type="scbot-reviewer",
                                     file_path=root + "/README.md"))
        notes = self.root.as_posix() + "/.claude/scbot/notes/"
        for part in ("readme.md is in the repo", "the Reviewer role changes nothing in the repo",
                     "does not fix it", "scratchpad", "in your report",
                     "your notes under %s (the main checkout's notes folder" % notes):
            self.assertIn(part, said)
        # Refused in a worktree's own .claude/scbot/, it is sent to the main checkout's notes
        # folder by its absolute path, not to ".claude/scbot/", where it just tried (finding F5).
        own = root + "/.claude/worktrees/T1/.claude/scbot/notes/a.md"
        said = self.reason(self.tool("Write", agent="r1", agent_type="scbot-reviewer",
                                     file_path=own))
        self.assertIn("your notes under %s " % notes, said)
        self.assertEqual(notes, scbot.NOTES.as_posix() + "/")
        for relative in ("tools\\scbot.py", "README.md", "./dashboard/web/app.js"):
            self.assertTrue(self.denied(self.tool("Edit", agent="r1", agent_type="scbot-reviewer",
                                                  file_path=relative)), relative)
        allowed = [".claude/scbot/notes/T001/NOTES.md", ".claude/scbot/notes/agent-r1/x.md",
                   ".Claude/SCBOT/notes/T001/a.md", ".claude/scbot/notes/a.md"]
        for path in allowed:
            for tool, field in (("Write", "file_path"), ("Edit", "file_path"),
                                ("NotebookEdit", "notebook_path")):
                self.assertFalse(self.denied(self.tool(
                    tool, agent="r1", agent_type="scbot-reviewer",
                    **{field: "%s/%s" % (root, path)})), (tool, path))
        self.assertFalse(self.denied(self.tool("Write", agent="r1", agent_type="scbot-reviewer",
                                               file_path=".claude/scbot/notes/T001/b.md")))
        # Outside the repo: the scratchpad, a frozen copy, memory.
        outside = [self.home / "scratch" / "T1" / "export" / "MOZA.xml",
                   self.home / ".claude/projects/p/memory/notes.md",
                   Path(self.tmp.name) / "repo-copy" / "tools" / "scbot.py"]
        for path in outside:
            self.assertFalse(self.denied(self.tool("Write", agent="r1", agent_type="scbot-reviewer",
                                                   file_path=path.as_posix())), path)
        scratch = self.home / "scratch"
        self.assertFalse(self.denied(self.hook(
            "PreToolUse", agent_id="r1", agent_type="scbot-reviewer", cwd=str(scratch),
            tool_name="Write", tool_input={"file_path": "tools/scbot.py"})))
        # Reading, searching, commands and the report stay open.
        for tool, extra in (("Read", dict(file_path=root + "/MOZA.xml")),
                            ("Grep", dict(pattern="x", path=root)),
                            ("Bash", dict(command="python tools/test_scbot.py")),
                            ("PowerShell", dict(command="git diff")),
                            ("SubagentHandback", dict(message="findings"))):
            self.assertFalse(self.denied(self.tool(tool, agent="r1", agent_type="scbot-reviewer",
                                                   **extra)), tool)
        # The guard saves the report itself, under reports/, which the Reviewer's own write
        # tools may not touch (finding F1): the hook writing is not the agent's Write call.
        report = self.root / ".claude/scbot/reports/SCBOT/r1.md"
        self.assertEqual(report.read_text(encoding="utf-8"), "findings")
        self.start("r2", kind="scbot-reviewer")
        self.assertIsNone(self.stop("r2", kind="scbot-reviewer", message="closing findings"))
        self.assertEqual((report.parent / "r2.md").read_text(encoding="utf-8"),
                         "closing findings")
        # The other types are not held to it.
        for kind in ("scbot-worker", "scbot-designer", "scbot-architect", "general-purpose"):
            self.assertFalse(self.denied(self.tool("Write", agent="x1", agent_type=kind,
                                                   file_path=root + "/README.md")), kind)

    def test_a_fault_in_a_fence_lets_the_call_through(self):
        # The guard fails open (T244: the new fences too).
        self.transcript("s1", 100_000)
        self.errors_ok = True
        real = scbot.repo_path

        def broken(*_args, **_kwargs):
            raise RuntimeError("fence fault")
        scbot.repo_path = broken
        self.addCleanup(setattr, scbot, "repo_path", real)
        root = self.root.as_posix()
        for kind in ("scbot-reviewer", "scbot-designer", "scbot-architect"):
            self.assertFalse(self.denied(self.tool("Write", agent="f1", agent_type=kind,
                                                   file_path=root + "/MOZA.xml")), kind)
        self.assertIn("fence fault", self.log())

    @unittest.skipUnless(WINDOWS, "/c/... is a drive only on Windows")
    def test_the_fence_knows_the_shell_spelling_of_a_drive(self):
        """Review T035: Write /c/<repo>/MOZA.xml was taken to be outside the repo."""
        self.transcript("s1", 100_000)
        shell = "/" + self.root.as_posix()[0].lower() + self.root.as_posix()[2:]
        for path in ("MOZA.xml", "tools/scbot.py"):
            self.assertTrue(self.denied(self.tool("Write", agent="a1", agent_type="scbot-architect",
                                                  file_path="%s/%s" % (shell, path))), path)
        self.assertFalse(self.denied(self.tool("Write", agent="a1", agent_type="scbot-architect",
                                               file_path=shell + "/dashboard/PLAN.md")))
        self.assertEqual(scbot.repo_path(shell + "/MOZA.xml"), "moza.xml")
        # The Reviewer's fence reads the same spelling (T244).
        for path in ("MOZA.xml", "dashboard/PLAN.md", ".claude/worktrees/T1/README.md"):
            self.assertTrue(self.denied(self.tool("Write", agent="r1", agent_type="scbot-reviewer",
                                                  file_path="%s/%s" % (shell, path))), path)
        self.assertFalse(self.denied(self.tool("Write", agent="r1", agent_type="scbot-reviewer",
                                               file_path=shell + "/.claude/scbot/notes/x.md")))


# ============================================================================================
class AllowLists(Sandbox):
    """Finding 8: every entry of OPEN_AT is open in its state, and what is not listed is shut."""

    def setUp(self):
        super().setUp()
        self.memory = str(self.home / ".claude/projects/c--repo/memory/MEMORY.md")
        self.note = str(self.root / ".claude/scbot/notes/agent-a1/HANDOFF.md")

    def walk(self, state, call):
        for name, scope in scbot.OPEN_AT[state].items():
            if scope == "any":
                self.assertFalse(self.denied(call(name, file_path=str(self.root / "x.py"))), name)
            else:
                self.assertFalse(self.denied(call(name, file_path=self.note)), name)
                self.assertTrue(self.denied(call(name, file_path=str(self.root / "unread.py"))),
                                name)

    def test_a_sub_agent_at_its_cap(self):
        self.transcript("s1", 100_000)
        self.transcript("s1", 810_000, OPUS, agent="a1")

        def call(name, **ti):
            return self.tool(name, agent="a1", message="m", **ti)
        self.walk("crew-cap", call)
        for name in ("PowerShell", "ToolSearch", "SendMessage", "TaskStop", "SubagentHandback"):
            self.assertIn(name, scbot.OPEN_AT["crew-cap"])
        for name in ("Read", "Grep", "Glob", "WebFetch", "WebSearch", "Skill", "LSP",
                     "Artifact", "mcp__a__b", "AskUserQuestion", "SomeNewTool"):
            self.assertTrue(self.denied(call(name, file_path=str(self.root / "unread.py"))),
                            name)

    def test_at_its_cap_a_sub_agent_reads_only_its_own_files(self):
        self.transcript("s1", 100_000)
        self.start("a1")
        self.transcript("s1", pct(CREW - 25), OPUS, agent="a1")
        mine = str(self.root / ".claude/scbot/fix-x/NOTES.md")     # where its brief put them
        self.tool("Write", agent="a1", file_path=mine, content="n")
        Path(mine).parent.mkdir(parents=True)
        Path(mine).write_text("n")                                  # the Write lands
        draft = self.root / "docs/draft.md"
        draft.parent.mkdir()
        draft.write_text("old")
        self.tool("Edit", agent="a1", file_path="docs\\draft.md")    # relative, to cwd
        draft.write_text("new")                                     # the Edit lands
        self.transcript("s1", 810_000, OPUS, agent="a1")
        scbase = self.root / ".claude/scbot"
        for path in (mine, self.note, str(self.root / "docs/draft.md"),
                     str(scbase / "reports/SCBOT/a1.md"), str(scbase / "reports/SCBOT/a1.full.md")):
            self.assertFalse(self.denied(self.tool("Read", agent="a1", file_path=path)), path)
        for path in (str(scbase / "notes/agent-b2/HANDOFF.md"), str(scbase / "reports/SCBOT/b2.md"),
                     str(scbase / "state/s1/session.json"), str(scbase / "fix-x/OTHER.md"),
                     str(self.root / ".claude/settings.json"), self.memory):
            self.assertTrue(self.denied(self.tool("Read", agent="a1", file_path=path)), path)

    def test_at_its_cap_a_write_that_failed_opens_nothing(self):
        """Finding 2 of the third review: one Edit call that failed made any file readable."""
        self.transcript("s1", 100_000)
        self.start("a1")
        self.transcript("s1", 810_000, OPUS, agent="a1")
        secret = self.root / "MOZA_notes_secret.txt"
        secret.write_text("x")

        def read(path):
            return self.denied(self.tool("Read", agent="a1", file_path=str(path)))
        self.assertTrue(read(secret))
        for tool in ("Edit", "MultiEdit", "Write", "NotebookEdit"):     # each fails: no change
            self.assertFalse(self.denied(self.tool(tool, agent="a1", file_path=str(secret),
                                                   old_string="no such text", new_string="y")))
        self.assertTrue(read(secret))
        self.assertTrue(read(str(secret).upper() if WINDOWS else secret))
        secret.write_text("y")                       # an Edit that lands (same size, too)
        self.assertFalse(read(secret))
        if WINDOWS:
            self.assertFalse(read(str(secret).upper()))                # one file, either case
        self.tool("Edit", agent="a1", file_path=str(secret))           # fails: the first state
        self.assertFalse(read(secret))                                 # is the one compared
        wrote = self.root / ".claude/scbot/state/s1/crew/a1.wrote"
        self.assertEqual(len(wrote.read_text().splitlines()), 1)       # one line per file
        handoff = self.root / ".claude/scbot/notes/T9/HANDOFF.md"      # a new file, its brief's
        self.tool("Write", agent="a1", file_path=str(handoff), content="h")
        self.assertTrue(read(handoff))                                 # not written yet
        handoff.parent.mkdir(parents=True)
        handoff.write_text("h")
        self.assertFalse(read(handoff))
        old = self.root / "legacy.md"                  # a line the guard wrote before the change
        old.write_text("z")
        with open(wrote, "a") as f:
            f.write(scbot.norm_path(str(old)) + "\n")
        self.assertFalse(read(old))
        self.assertTrue(read(self.root / "other.md"))

    def test_the_state_of_a_file(self):
        path = self.root / "f.txt"
        self.assertEqual(scbot.file_state(path), "absent")
        path.write_text("abc")
        first = scbot.file_state(path)
        self.assertTrue(first.startswith("3:"))
        os.utime(path, ns=(10**18, 10**18))
        self.assertNotEqual(scbot.file_state(path), first)          # only the time moved
        moved = scbot.file_state(path)
        path.write_text("abd")
        os.utime(path, ns=(10**18, 10**18))
        self.assertNotEqual(scbot.file_state(path), moved)          # only the text moved
        self.assertEqual(scbot.file_state(path), scbot.file_state(path))
        self.assertEqual(scbot.file_state(self.root), scbot.file_state(self.root))   # a folder
        self.assertEqual(scbot.file_state(str(path) + "\0x"), "?")
        self.assertEqual(scbot.abs_path("a\\b.md", "C:/Repo/X"), "C:/Repo/X/a/b.md")

    def test_the_state_is_taken_from_the_path_as_given(self):
        """On a disk where case matters, a lower-cased path is another file (or none)."""
        self.transcript("s1", 100_000)
        self.transcript("s1", 300_000, OPUS, agent="a1")
        real, asked = scbot.file_state, []
        scbot.file_state = lambda path: asked.append(path) or real(path)
        try:
            self.tool("Edit", agent="a1", file_path="Docs\\Mixed.MD")
        finally:
            scbot.file_state = real
        self.assertEqual(asked, [scbot.abs_path("Docs/Mixed.MD", self.root)])
        self.assertIn("Docs/Mixed.MD", asked[0])

    def at_cap(self, agent="a1"):
        self.transcript("s1", 100_000)
        self.start(agent)
        self.transcript("s1", 810_000, OPUS, agent=agent)

    def read(self, path, agent="a1", cwd=None):
        extra = {"cwd": str(cwd)} if cwd else {}
        return self.denied(self.hook("PreToolUse", "s1", tool_name="Read",
                                     tool_input={"file_path": str(path)}, agent_id=agent,
                                     agent_type="scbot-worker", **extra))

    def write(self, path, agent="a1", cwd=None):
        extra = {"cwd": str(cwd)} if cwd else {}
        return self.denied(self.hook("PreToolUse", "s1", tool_name="Write",
                                     tool_input={"file_path": str(path), "content": "c"},
                                     agent_id=agent, agent_type="scbot-worker", **extra))

    def test_a_path_with_a_separator_in_it_forges_no_record(self):
        """Review T035, finding 2: a file_path with a line break in it wrote a second line."""
        self.at_cap()
        secret = self.root / "secret.md"
        secret.write_text("x")
        for sep in ("\n", "\r", "\u2028", "\u2029", "\x85", "\x0c", "\t", "\x0b", "\x00"):
            for forged in (str(secret) + sep + "zz", "zz" + sep + str(secret)):
                self.assertFalse(self.write(forged), repr(forged))      # the write stays open
                self.assertTrue(self.read(secret), repr(forged))
                self.assertTrue(self.read(forged), repr(forged))
        wrote = self.root / ".claude/scbot/state/s1/crew/a1.wrote"
        self.assertFalse(wrote.exists())                                # nothing was recorded

    def test_a_record_is_read_strictly(self):
        self.at_cap()
        files = {name: self.root / name for name in ("a.md", "b.md", "c.md", "d.md", "e.md")}
        for path in files.values():
            path.write_text("x")
        n = {name: scbot.norm_path(str(path)) for name, path in files.items()}
        wrote = self.root / ".claude/scbot/state/s1/crew/a1.wrote"
        wrote.parent.mkdir(parents=True, exist_ok=True)
        wrote.write_bytes(("%s\tgarbage\n%s\t1:2:xyz\n%s\tabsent\textra\n" % (
            n["a.md"], n["b.md"], n["c.md"])).encode("utf-8") +
            n["d.md"].encode("utf-8") + "\x85".encode("utf-8") + b"zz\n" +
            b"\xff\xfe not utf-8\r\n" + ("%s\tabsent\r\n" % n["e.md"]).encode("utf-8"))
        for name in ("a.md", "b.md", "c.md", "d.md"):
            self.assertTrue(self.read(files[name]), name)              # malformed: no record
        self.assertFalse(self.read(files["e.md"]))                     # well formed, CRLF
        self.assertNotIn("fault", self.log())

    def test_what_is_not_a_regular_file_is_never_opened(self):
        """Review T035: a write call on //./CON hung the hook, which read the console."""
        real = open

        def regular_only(path, *args, **kwargs):
            try:
                regular = stat.S_ISREG(os.stat(path).st_mode)
            except (OSError, ValueError):
                regular = True                   # missing: open fails in its own way
            if not regular:
                raise AssertionError("opened %r" % (path,))
            return real(path, *args, **kwargs)
        devices = ["//./CON", "//./NUL", "CON"] if WINDOWS else ["/dev/null"]
        folder = self.root / "was-a-folder"
        folder.mkdir()
        self.at_cap()
        scbot.open = regular_only                # a regression fails here instead of hanging
        try:
            for path in [self.root] + devices:
                self.assertEqual(scbot.file_state(path), "other", path)
            for path in devices + [str(folder)]:
                self.assertFalse(self.write(path), path)               # the write stays open
                self.assertTrue(self.read(path), path)                 # nothing changed
        finally:
            del scbot.open
        folder.rmdir()
        folder.write_text("now a file")                                 # the write landed
        self.assertFalse(self.read(folder))

    def test_a_record_that_cannot_be_written_is_said(self):
        self.at_cap()
        wrote = self.root / ".claude/scbot/state/s1/crew/a1.wrote"
        wrote.mkdir(parents=True)                                       # a folder: no file
        result = self.hook("PreToolUse", "s1", tool_name="Write", agent_id="a1",
                           agent_type="scbot-worker",
                           tool_input={"file_path": str(self.root / "n.md"), "content": "c"})
        self.assertFalse(self.denied(result))
        self.assertIn("cannot write", self.told_user(result))

    def test_the_shell_and_home_spellings_of_a_path_are_one_file(self):
        """Review T035, finding 3: a file written through /c/... or ~/... could not be read
        back at the cap."""
        self.at_cap()
        os.environ["USERPROFILE"] = os.environ["HOME"] = str(self.home)
        home = self.home / "notes.md"
        self.assertFalse(self.write("~/notes.md"))
        home.write_text("h")                                            # the Write lands
        self.assertFalse(self.read("~/notes.md"))
        self.assertFalse(self.read(home))
        self.assertTrue(self.read("~/other.md"))
        self.assertEqual(scbot.fold_path("~"), str(self.home).replace("\\", "/"))
        if not WINDOWS:
            self.assertEqual(scbot.fold_path("/c/x"), "/c/x")           # a real folder there
            return
        posix = self.root.as_posix()
        shell = "/" + posix[0].lower() + posix[2:]
        mine = self.root / "mine.md"
        self.assertFalse(self.write(shell + "/mine.md"))
        mine.write_text("m")
        for spelling in (shell + "/mine.md", mine, str(mine).replace("\\", "/")):
            self.assertFalse(self.read(spelling), spelling)
        self.assertTrue(self.read(shell + "/secret.md"))
        self.assertFalse(self.read(shell + "/.claude/scbot/notes/agent-a1/HANDOFF.md"))
        for raw, want in (("/c/Data/x", "c:/Data/x"), ("/D", "D:/"), ("/c", "c:/"),
                          ("/cd/x", "/cd/x"), ("c:\\a", "c:/a"), ("x/y", "x/y")):
            self.assertEqual(scbot.fold_path(raw), want, raw)

    def test_a_relative_path_is_taken_from_the_call_s_own_folder(self):
        """Review T035, mutants 5 and 6: a worktree agent's relative paths."""
        self.at_cap()
        tree = self.root / ".claude/worktrees/w1"
        (tree / "docs").mkdir(parents=True)
        (self.root / "docs").mkdir()
        secret = tree / "docs/secret.md"
        secret.write_text("s")
        (self.root / "docs/secret.md").write_text("other")
        self.assertFalse(self.write("docs/secret.md", cwd=tree))      # fails: nothing changes
        self.assertTrue(self.read("docs/secret.md", cwd=tree))
        self.assertFalse(self.write("docs/new.md", cwd=tree))
        (tree / "docs/new.md").write_text("n")                          # lands in the worktree
        self.assertFalse(self.read("docs/new.md", cwd=tree))
        self.assertFalse(self.read(tree / "docs/new.md"))

    def test_a_record_opens_only_its_own_path(self):
        """Review T035, mutants 7 and 8."""
        self.at_cap()
        mine = self.root / "notes.md"
        self.write(mine)
        mine.write_text("n")
        longer = self.root / "notes.md.bak"
        longer.write_text("b")
        self.assertFalse(self.read(mine))
        self.assertTrue(self.read(longer))                              # not a prefix match
        self.assertFalse(self.write("docs/../x.md"))
        (self.root / "x.md").write_text("x")
        self.assertFalse(self.read("x.md"))                             # .. folded
        self.assertFalse(self.read(self.root / "y/../x.md"))
        self.assertEqual(scbot.abs_path("a/../b", "C:/R"), "C:/R/b")

    def test_a_lead_in_its_reserve_reads_only_notes_and_memory(self):
        self.transcript("s1", 970_000)
        for path in (str(self.root / ".claude/settings.json"),
                     str(self.root / ".claude/agents/scbot-worker.md"),
                     str(Path(self.tmp.name) / "elsewhere/memory/x.md"),
                     str(self.home / ".claude/projects/memory.md")):
            self.assertTrue(self.denied(self.tool("Read", file_path=path)), path)

    def test_a_lead_in_its_reserve(self):
        self.transcript("s1", 970_000)

        def call(name, **ti):
            return self.tool(name, to="main", message="m", **ti)
        self.walk("lead-reserve", call)
        self.assertFalse(self.denied(call("Read", file_path=self.memory)))
        self.assertFalse(self.denied(call("Read", file_path=str(
            self.root / ".claude/scbot/reports/SCBOT/a1.md"))))
        for name in ("Grep", "Glob", "WebFetch", "Skill", "mcp__claude_ai_Claude_Docs__update",
                     "Agent", "Workflow", "SomeNewTool"):
            self.assertTrue(self.denied(call(name, file_path=str(self.root / "x.py"))), name)


# ============================================================================================
class Reports(Sandbox):
    """Finding 10."""

    def test_a_crew_report_is_held_to_6000_and_saved(self):
        self.transcript("s1", 100_000)
        self.start("a1")
        self.assertTrue(self.denied(self.tool("SubagentHandback", agent="a1", message="z" * 6001)))
        reports = self.root / ".claude/scbot/reports/SCBOT"
        self.assertEqual(len((reports / "a1.full.md").read_text()), 6001)
        self.assertIsNone(self.tool("SubagentHandback", agent="a1", message="y" * 6000))
        self.assertEqual(len((reports / "a1.md").read_text()), 6000)
        self.assertIsNone(self.stop("a1", message="closing words"))
        self.assertEqual(len((reports / "a1.md").read_text()), 6000)

    def test_the_new_crew_types_have_the_length_rule_and_its_notice(self):
        # T244: the rule and the start notice go by CREW_ROLES, so the two types of 2026-12-04
        # get them with no code of their own.
        self.transcript("s1", 100_000)
        reports = self.root / ".claude/scbot/reports/SCBOT"
        for n, kind in enumerate(("scbot-designer", "scbot-reviewer")):
            one, two = "h%d" % n, "s%d" % n
            self.assertIn("6,000 characters", self.context(self.start(one, kind=kind)), kind)
            self.assertTrue(self.denied(self.tool("SubagentHandback", agent=one, agent_type=kind,
                                                  message="z" * 6001)), kind)
            self.assertEqual(len((reports / ("%s.full.md" % one)).read_text()), 6001)
            self.assertIsNone(self.tool("SubagentHandback", agent=one, agent_type=kind,
                                        message="y" * 6000))
            self.start(two, kind=kind)
            self.assertEqual(self.stop(two, kind=kind, message="w" * 7000)["decision"], "block")

    def test_other_agent_types_have_no_length_rule(self):
        self.transcript("s1", 100_000)
        self.start("e1", kind="Explore")
        self.assertIsNone(self.tool("SubagentHandback", agent="e1", agent_type="Explore",
                                    message="w" * 9000))
        self.start("e2", kind="web-fetch")
        self.assertIsNone(self.stop("e2", kind="web-fetch", message="w" * 9000))

    def test_a_send_back_can_never_loop(self):
        self.transcript("s1", 100_000)
        self.start("a1")
        back = self.stop("a1", message="w" * 7000, stop_hook_active=False)
        self.assertEqual(back["decision"], "block")
        self.assertIsNone(self.stop("a1", message="w" * 7000, stop_hook_active=True))
        self.start("a2")
        self.assertEqual(self.stop("a2", message="v" * 7000)["decision"], "block")
        self.assertEqual(self.stop("a2", message="v" * 7000)["decision"], "block")
        self.assertIsNone(self.stop("a2", message="v" * 7000))     # third time: taken
        self.start("a3")
        for _ in range(2):
            self.assertTrue(self.denied(self.tool("SubagentHandback", agent="a3",
                                                  message="u" * 7000)))
        self.assertIsNone(self.tool("SubagentHandback", agent="a3", message="u" * 7000))
        self.assertIsNone(self.hook("SubagentStop", agent_id="zz", agent_type=""))

    def test_a_plain_final_message_is_saved(self):
        self.transcript("s1", 100_000)
        self.start("a1")
        self.stop("a1", message="summary")
        self.assertEqual((self.root / ".claude/scbot/reports/SCBOT/a1.md").read_text(),
                         "summary")


# ============================================================================================
class Sessions(Sandbox):
    def test_labels_and_closing(self):
        self.transcript("s1", 100_000)
        self.transcript("s2", 100_000)
        one = self.context(self.hook("SessionStart", "s1", source="startup", model=OPUS))
        self.assertIn("this top-level session is SCBOT", one)
        self.assertIn("No other live SCBOT session", one)
        two = self.context(self.hook("SessionStart", "s2", source="startup", model=FABLE))
        self.assertIn("SCBOT-2", two)
        self.assertIn("each with its own crew: SCBOT.", two)
        self.start("a1", "s2")
        self.assertEqual(self.cli("close", "--session", "SCBOT-2")[0], 1)
        self.stop("a1", "s2")
        code, out = self.cli("close", "--session", "SCBOT-2", "--note", "stage 3 wired; see PLAN")
        self.assertEqual(code, 0, out)
        shut = self.hook("UserPromptSubmit", "s2", prompt="hello?")
        self.assertEqual(shut["decision"], "block")
        self.assertIn("stage 3 wired; see PLAN", shut["reason"])
        self.transcript("s3", 100_000)
        self.assertIn("is SCBOT-2", self.context(self.hook("SessionStart", "s3",
                                                           source="startup")))
        self.assertEqual(self.cli("reopen", "--session", "s2")[0], 0)
        self.assertIsNone(self.hook("UserPromptSubmit", "s2", prompt="hello?"))

    def test_close_does_not_offer_force(self):
        self.transcript("s1", 100_000)
        self.start("a1")
        code, out = self.cli("close", "--session", "SCBOT", "--note", "n")
        self.assertEqual(code, 1)
        self.assertNotIn("--force", out)
        self.assertNotIn("crew clear", out)
        self.assertIn("crew --session SCBOT", out)

    def test_a_lead_is_never_fenced_whatever_prompt_it_names(self):
        self.transcript("c", 100_000, OPUS)
        self.hook("UserPromptSubmit", "c",
                  prompt="@SCBOT.md then fix a typo in prompts/SCBOT-ARCHITECT.md")
        for f in ("MOZA.xml", "tools/gamedata.py", "dashboard/scdash/server.py"):
            self.assertFalse(self.denied(self.tool("Write", "c",
                                                   file_path=self.root.as_posix() + "/" + f)))
        self.assertEqual(self.session("c")["prompt_file"], "SCBOT.md")
        # Changed on purpose in T244: "d" was on Fable and told its prompt is written for Opus;
        # in T1093: from 2026-12-21 the Architect's prompt was written for Opus 5.6; and in
        # T1181: since 2026-12-25 it is written for Fable 5.2.
        self.transcript("d", 100_000, OPUS)
        said = self.context(self.hook("UserPromptSubmit", "d",
                                      prompt="@prompts/SCBOT-ARCHITECT.md design the page"))
        self.assertIn("written for %s" % FABLE, said)
        self.assertFalse(self.denied(self.tool("Write", "d",
                                               file_path=self.root.as_posix() + "/tools/x.py")))
        # Nor a Designer or a Reviewer lead (T244): their fences hold for the sub-agent types.
        for sid, prompt in (("g", "@prompts/SCBOT-DESIGNER.md draw the page"),
                            ("r", "@prompts/SCBOT-REVIEWER.md review T1")):
            self.transcript(sid, 100_000, OPUS)
            self.hook("UserPromptSubmit", sid, prompt=prompt)
            self.assertEqual(self.session(sid)["prompt_file"], prompt[9:prompt.index(" ")])
            for f in ("MOZA.xml", "tools/x.py", "dashboard/web/app.js", "README.md",
                      ".claude/worktrees/T1/tools/x.py"):
                self.assertFalse(self.denied(self.tool(
                    "Write", sid, file_path=self.root.as_posix() + "/" + f)), (sid, f))
        self.transcript("e", 100_000, OPUS)
        self.hook("UserPromptSubmit", "e", prompt="hi")
        self.hook("UserPromptSubmit", "e", prompt="read prompts/SCBOT-WORKER.md please")
        self.assertEqual(self.session("e")["prompt_file"], "")

    def test_only_a_prompt_that_starts_with_a_whole_file_name_names_it(self):
        # Review T245, finding F2: its mutations M10 (the file found anywhere in the prompt)
        # and M09 (the name's end not checked) passed the suite.
        none = ["please read @prompts/SCBOT-REVIEWER.md", "go: @SCBOT-ARCHITECT.md",
                "x @SCBOT.md", "@SCBOT-REVIEWER.mdx", "@prompts/SCBOT-DESIGNER.mdown review",
                "@SCBOT-WORKER.md_old", "@SCBOT-REVIEWER.md2", "@prompts/SCBOT-ARCHITECTS.md"]
        for prompt in none:
            self.assertEqual(scbot.prompt_file_of(prompt), "", prompt)
        named = {"@prompts/SCBOT-REVIEWER.md": "SCBOT-REVIEWER.md",
                 "  @SCBOT-REVIEWER.md review T1": "SCBOT-REVIEWER.md",
                 "@./prompts/SCBOT-DESIGNER.md, then draw": "SCBOT-DESIGNER.md",
                 "@prompts\\SCBOT-ARCHITECT.md\nplan it": "SCBOT-ARCHITECT.md",
                 "@SCBOT.md": "SCBOT.md"}
        for prompt, name in named.items():
            self.assertEqual(scbot.prompt_file_of(prompt), name, prompt)
        # Through the hook: such a session names no prompt, and its model is not compared.
        for n, prompt in enumerate(("please read @prompts/SCBOT-REVIEWER.md",
                                    "@SCBOT-REVIEWER.mdx")):
            sid = "p%d" % n
            self.transcript(sid, 100_000, FABLE)
            said = self.context(self.hook("UserPromptSubmit", sid, prompt=prompt))
            self.assertEqual(self.session(sid)["prompt_file"], "", prompt)
            self.assertNotIn("written for", said, prompt)

    def test_a_lead_started_on_a_role_prompt_is_told_when_its_model_is_not_the_roles(self):
        # Since 2026-12-25 the Architect's prompt is written for Fable 5.2 at xhigh and the
        # other three for Opus 5.6 (from 2026-12-21 all four for Opus 5.6; from 2026-12-04 the
        # Architect's for Fable 5.2 and the other three for Opus 5.5; from 2026-11-29 both
        # roles for Opus; changed on purpose in T244, T1093 and T1181). A lead's model is the
        # user's choice in the client, so the guard only says so, and only for a role prompt.
        cases = [("a1", OPUS, "@prompts/SCBOT-ARCHITECT.md design the page", FABLE),
                 ("a2", OLD_OPUS, "@SCBOT-ARCHITECT.md", FABLE),
                 ("a3", FABLE, "@prompts/SCBOT-ARCHITECT.md design the page", None),
                 ("a4", FABLE + "[1m]", "@prompts/SCBOT-ARCHITECT.md", None),
                 ("w0", OLD_OPUS, "@prompts/SCBOT-WORKER.md", OPUS),
                 ("w1", FABLE, "@prompts/SCBOT-WORKER.md fix the test", OPUS),
                 ("w2", OPUS, "@prompts/SCBOT-WORKER.md", None),
                 ("d1", FABLE, "@prompts/SCBOT-DESIGNER.md draw the page", OPUS),
                 ("d2", FABLE, "@SCBOT-DESIGNER.md", OPUS),
                 ("d3", OPUS, "@./prompts/SCBOT-DESIGNER.md", None),
                 ("r1", FABLE, "@prompts\\SCBOT-REVIEWER.md review T1", OPUS),
                 ("r2", FABLE, "@SCBOT-REVIEWER.md", OPUS),
                 ("r3", OPUS + "[1m]", "@prompts/SCBOT-REVIEWER.md", None),
                 ("s0", FABLE, "@SCBOT.md", None),
                 ("s1", OPUS, "@SCBOT.md", None)]
        for sid, model, prompt, told in cases:
            self.transcript(sid, 100_000, model)
            said = self.context(self.hook("UserPromptSubmit", sid, prompt=prompt))
            named = re.search(r"SCBOT[A-Z-]*\.md", prompt).group(0)
            self.assertEqual(self.session(sid)["prompt_file"], named, sid)
            if told:
                self.assertIn("%s, which is written for %s at xhigh effort" % (named, told),
                              said, sid)
                self.assertIn("Its model is %s" % model, said, sid)
                self.assertIn("the user's choice in the client", said, sid)
            else:
                self.assertNotIn("written for", said, sid)
        # Said once, at the first prompt only, and nothing is refused because of it.
        again = self.context(self.hook("UserPromptSubmit", "a1", prompt="go on"))
        self.assertNotIn("written for", again)
        self.assertFalse(self.denied(self.tool("Agent", "a1", subagent_type="scbot-worker",
                                               prompt="p")))
        # Without a reading yet, the model the session started with (SessionStart) is used.
        self.hook("SessionStart", "a5", source="startup", model=OPUS)
        said = self.context(self.hook("UserPromptSubmit", "a5",
                                      prompt="@prompts/SCBOT-ARCHITECT.md"))
        self.assertIn("written for %s" % FABLE, said)
        self.assertIn("Its model is %s" % OPUS, said)

    def test_a_session_is_live_for_a_day_and_a_call_keeps_it_so(self):
        self.transcript("s1", 100_000)
        self.hook("SessionStart", "s1", source="startup")
        self.shift = 2 * HOUR
        self.transcript("s2", 100_000)
        self.assertIn("is SCBOT-2", self.context(self.hook("SessionStart", "s2",
                                                           source="startup")))
        self.shift = 23.5 * HOUR
        self.tool("Read", "s1", file_path="x")              # s1 is still at work
        self.shift = 26.5 * HOUR                            # s2 idle 24.5 h, s1 idle 3 h
        self.transcript("s3", 100_000)
        text = self.context(self.hook("SessionStart", "s3", source="startup"))
        self.assertIn("is SCBOT-2", text)                   # s2 went stale, s1 did not
        self.assertIn("each with its own crew: SCBOT.", text)

    def test_labels_stay_unique_when_an_idle_session_comes_back(self):
        self.transcript("old", 100_000)
        self.hook("SessionStart", "old", source="startup")
        self.edit_session("old", seen_t=time.time() - 25 * HOUR)
        os.utime(self.session_file("old").parent, (time.time() - 25 * HOUR,) * 2)
        self.transcript("new", 100_000)
        self.assertIn("is SCBOT.", self.context(self.hook("SessionStart", "new",
                                                           source="startup")))
        back = self.context(self.hook("UserPromptSubmit", "old", prompt="back again"))
        self.assertIn("now SCBOT-2", back)
        labels = [self.session(s)["label"] for s in ("old", "new")]
        self.assertEqual(sorted(labels), ["SCBOT", "SCBOT-2"])
        self.assertEqual(self.cli("close", "--session", "SCBOT", "--note", "n")[0], 0)
        self.assertTrue(self.session("new").get("closed"))
        self.assertFalse(self.session("old").get("closed"))

    def test_close_refuses_a_label_two_live_sessions_hold(self):
        for sid in ("x1", "x2"):
            self.transcript(sid, 100_000)
            self.hook("SessionStart", sid, source="startup")
        self.edit_session("x2", label="SCBOT")
        code, out = self.cli("close", "--session", "SCBOT", "--note", "n")
        self.assertEqual(code, 1)
        self.assertIn("held by 2 live sessions", out)
        self.assertEqual(self.cli("close", "--session", "x2", "--note", "n")[0], 0)

    def test_a_held_state_lock_still_gives_a_label_and_says_so(self):
        lock = self.root / ".claude/scbot/state/.lock"
        lock.parent.mkdir(parents=True)
        lock.write_text("1")
        self.transcript("s1", 100_000)
        result = self.hook("SessionStart", "s1", source="startup")
        self.assertIn("this top-level session is SCBOT.", self.context(result))
        self.assertIn("lock file", self.told_user(result))

    def test_R7_a_lead_s_compaction_is_never_blocked_in_either_mode(self):
        """Rewritten for plan T529 (R7, R8): until then every automatic compaction was blocked.
        Now a lead's own is allowed, by either trigger, in compact and in closing mode."""
        self.transcript("s1", pct(30))
        for closing in (False, True):
            if closing:
                self.closing()
            for trigger in ("auto", "manual"):
                result = self.hook("PreCompact", trigger=trigger)
                self.assertNotIn("decision", result, (closing, trigger))
                self.assertIn("Instructions for this summary", result["_plain"])


# ============================================================================================
class Dashboard(Sandbox):
    """T105: the dashboard's terminal session. The panel sets SCBOT_SESSION_KIND=dashboard in
    Claude's environment, which its hooks inherit; here the variable is set in this process's
    environment around the session's own hook calls (Sandbox clears every SCBOT_ variable)."""

    def as_dashboard(self, on):
        if on:
            os.environ["SCBOT_SESSION_KIND"] = "dashboard"
        else:
            os.environ.pop("SCBOT_SESSION_KIND", None)

    def begin(self, sid, dashboard, source="startup"):
        """A SessionStart of `sid`, from the panel when `dashboard`; its notice."""
        self.as_dashboard(dashboard)
        try:
            self.transcript(sid, 100_000, OPUS)
            return self.context(self.hook("SessionStart", sid, source=source, model=OPUS))
        finally:
            self.as_dashboard(False)

    def prompt(self, sid, text, dashboard=True):
        self.as_dashboard(dashboard)
        try:
            return self.hook("UserPromptSubmit", sid, prompt=text)
        finally:
            self.as_dashboard(False)

    def test_a_dashboard_start_beside_a_live_scbot_gets_dash(self):
        self.assertIn("this top-level session is SCBOT.", self.begin("s1", False))
        dash = self.begin("d1", True)
        self.assertIn("this top-level session is DASH, the dashboard's terminal session.", dash)
        self.assertIn("Other live sessions in this repo, each with its own crew: SCBOT.", dash)
        record = self.session("d1")
        self.assertEqual((record["label"], record["kind"], record["prompt_file"]),
                         ("DASH", "dashboard", "SCBOT-DASHBOARD.md"))
        self.assertFalse(self.session("s1").get("closed"))       # an ordinary session is left
        # The user's next session is SCBOT-2: the dashboard's label is not in their series, and
        # it is listed apart, not as a session with its own crew.
        two = self.begin("s2", False)
        self.assertIn("this top-level session is SCBOT-2.", two)
        self.assertIn("Other live sessions in this repo, each with its own crew: SCBOT.", two)
        self.assertIn("Live in this repo as well: DASH (the dashboard's terminal: answers "
                      "questions, starts at most one Worker).", two)
        code, out = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("DASH  d1  live", out)
        self.assertIn("prompt SCBOT-DASHBOARD.md", out)

    def test_a_second_dashboard_start_ends_the_first_and_hands_over_its_claim(self):
        self.begin("s1", False)
        self.begin("d1", True)
        self.cli("queue", "add", "--title", "Play notes", "--files", "memory/notes.md")
        self.cli("queue", "add", "--title", "SCBOT's own", "--files", "tools/x.py")
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "DASH")[0], 0)
        self.assertEqual(self.cli("queue", "claim", "T002", "--session", "SCBOT")[0], 0)
        said = self.begin("d2", True)
        # The old record is closed first, so its label is free for the new conversation.
        self.assertIn("this top-level session is DASH, the dashboard's terminal session.", said)
        old = self.session("d1")
        self.assertTrue(old.get("closed"))
        self.assertEqual(old["note"], "superseded by a new dashboard conversation")
        self.assertIn("were closed, with the note \"superseded by a new dashboard conversation\""
                      " (the panel had ended them): DASH, which handed over T001.", said)
        listed = self.cli("queue", "list")[1]
        self.assertIn("T001  handed-over", listed)
        self.assertIn("T002  claimed", listed)                    # SCBOT keeps its claim
        shown = self.cli("queue", "show", "T001")[1]
        self.assertIn("superseded by a new dashboard conversation", shown)
        self.assertIn("DASH: handed over: a new dashboard conversation started", shown)
        self.assertFalse(self.session("s1").get("closed"))
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "DASH")[0], 0)
        # Its own conversation resumed in the panel closes nothing of its own.
        again = self.begin("d2", True, source="resume")
        self.assertFalse(self.session("d2").get("closed"))
        self.assertNotIn("Earlier dashboard conversations", again)
        self.assertIn("T001  claimed", self.cli("queue", "list")[1])

    def test_without_the_variable_nothing_changes(self):
        start_keys = {"id", "label", "label_t", "started", "seen_t", "transcript", "model",
                      "mode", "mode_why",               # the mode: plan T529, R20
                      "compactions"}                    # G2, R9
        one = self.begin("s1", False)
        self.assertIn("this top-level session is SCBOT.", one)
        self.assertIn("No other live SCBOT session is registered in this repo.", one)
        os.environ["SCBOT_SESSION_KIND"] = "terminal"             # any other value: no effect
        try:
            self.transcript("s2", 100_000, OPUS)
            two = self.context(self.hook("SessionStart", "s2", source="startup", model=OPUS))
            self.hook("UserPromptSubmit", "s2", prompt="hi")
        finally:
            os.environ.pop("SCBOT_SESSION_KIND", None)
        self.assertIn("this top-level session is SCBOT-2.", two)
        self.assertIn("Other live sessions in this repo, each with its own crew: SCBOT.", two)
        for text in (one, two):
            self.assertNotIn("dashboard", text.lower())
            self.assertNotIn("Live in this repo as well", text)
        self.assertEqual(set(self.session("s1")), start_keys)
        self.assertEqual(set(self.session("s2")), start_keys | {"prompt_checked", "prompt_file",
                                                              "prompt_t"})  # G2, R5
        self.assertEqual(self.session("s2")["prompt_file"], "")
        self.assertFalse(self.session("s1").get("closed"))
        self.begin("s1", False, source="resume")
        self.assertFalse(self.session("s2").get("closed"))

    def test_at_scbot_md_typed_first_in_a_dashboard_session_is_recorded(self):
        self.begin("d1", True)
        self.assertIsNone(self.prompt("d1", "@SCBOT.md check the logs"))
        self.assertEqual(self.session("d1")["prompt_file"], "SCBOT.md")
        self.assertEqual(self.session("d1")["label"], "DASH")
        self.begin("d2", True)
        self.prompt("d2", "what is my next step?")
        self.prompt("d2", "@SCBOT.md, a name later in the conversation never counts")
        self.assertEqual(self.session("d2")["prompt_file"], "SCBOT-DASHBOARD.md")
        code, out = self.cli("status", "--all")
        self.assertIn("prompt SCBOT-DASHBOARD.md", out)
        self.assertIn("prompt SCBOT.md", out)

    def test_a_dashboard_record_first_made_by_a_later_call_is_dash_too(self):
        # The guard installed while a panel conversation runs: its first hook call is a prompt.
        self.begin("s1", False)
        self.transcript("d1", 100_000, OPUS)
        self.prompt("d1", "hello")
        record = self.session("d1")
        self.assertEqual((record["label"], record["kind"], record["prompt_file"]),
                         ("DASH", "dashboard", "SCBOT-DASHBOARD.md"))

    def test_a_record_from_before_takes_a_dash_label_at_its_next_dashboard_start(self):
        # A conversation the panel started before the guard knew the variable holds SCBOT-N.
        self.begin("s1", False)
        self.assertIn("is SCBOT-2.", self.begin("old", False))
        self.prompt("old", "@SCBOT.md", dashboard=False)
        said = self.begin("old", True, source="resume")
        self.assertIn("this top-level session is DASH, the dashboard's terminal session.", said)
        record = self.session("old")
        self.assertEqual((record["kind"], record["prompt_file"]), ("dashboard", "SCBOT.md"))
        self.assertIn("is SCBOT-2.", self.begin("s3", False))      # its old label is free again

    def test_a_superseded_conversation_resumed_in_the_panel_is_open_again(self):
        self.begin("d1", True)
        self.begin("d2", True)
        self.assertTrue(self.session("d1").get("closed"))
        said = self.begin("d1", True, source="resume")
        self.assertNotIn("closed itself", said)
        record = self.session("d1")
        self.assertFalse(record.get("closed"))
        self.assertNotIn("superseded_by", record)
        self.assertNotIn("note", record)
        self.assertTrue(self.session("d2").get("closed"))
        self.assertIsNone(self.prompt("d1", "go on"))
        # Reopened by hand, a superseded record is an ordinary live one, renamed in its own
        # series when its label is taken.
        self.begin("d2", True, source="resume")
        self.assertTrue(self.session("d1").get("superseded_by"))
        self.assertEqual(self.cli("reopen", "--session", "d1")[0], 0)
        self.assertNotIn("superseded_by", self.session("d1"))
        self.assertEqual(self.session("d1")["label"], "DASH-2")
        # A close of its own stays closed at its next start, even one given by hand to a record
        # that was superseded.
        self.begin("d2", True, source="resume")
        self.assertTrue(self.session("d1").get("superseded_by"))
        self.assertEqual(self.cli("close", "--session", "d1", "--note", "by hand")[0], 0)
        self.assertIn("closed itself", self.begin("d1", True, source="resume"))
        self.assertEqual(self.session("d1")["note"], "by hand")
        self.assertTrue(self.session("d1").get("closed"))
        self.assertEqual(self.prompt("d1", "hello?")["decision"], "block")

    def test_a_held_queue_lock_still_closes_the_old_record_and_says_so(self):
        self.begin("d1", True)
        self.cli("queue", "add", "--title", "t")
        self.cli("queue", "claim", "T001", "--session", "DASH")
        lock = self.root / ".claude/scbot/queue/.lock"
        lock.write_text("1")
        self.as_dashboard(True)
        try:
            self.transcript("d2", 100_000, OPUS)
            result = self.hook("SessionStart", "d2", source="startup")
        finally:
            self.as_dashboard(False)
        self.assertIn("is DASH, the dashboard's", self.context(result))
        self.assertTrue(self.session("d1").get("closed"))
        self.assertIn("lock file", self.told_user(result))
        lock.unlink()
        self.assertIn("T001  claimed", self.cli("queue", "list")[1])
        # A closed holder's claim is free to take without --take.
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "DASH")[0], 0)

    # --- the fix round after review T128 (2026-11-30)

    def test_a_conversation_closed_by_mistake_is_open_again_at_its_next_prompt(self):
        # Finding 1: a `claude` started inside the dashboard's session inherits the variable, so
        # its start closes the panel's record while the panel's conversation still runs.
        self.begin("d1", True)
        self.begin("nested", True)
        self.assertTrue(self.session("d1").get("closed"))
        result = self.prompt("d1", "what next?")
        self.assertNotEqual((result or {}).get("decision"), "block")
        said = self.context(result)
        self.assertIn("yet it is still running, so it is open again as DASH-2 (DASH is held by "
                      "another session)", said)
        self.assertIn("queue list", said)
        record = self.session("d1")
        for key in ("closed", "note", "superseded_by"):
            self.assertNotIn(key, record)
        self.assertEqual(record["label"], "DASH-2")
        self.assertIsNone(self.prompt("d1", "and then?"))              # said once
        # Resumed somewhere without the variable (VS Code): its start opens it again, says so.
        self.begin("d3", True)
        said = self.begin("d1", False, source="resume")
        self.assertIn("so it is open again.", said)
        self.assertNotIn("closed itself", said)
        self.assertFalse(self.session("d1").get("closed"))

    def test_the_close_is_made_under_the_state_lock_from_a_fresh_read(self):
        # Finding 6.
        self.begin("d1", True)
        lock = self.root / ".claude/scbot/state/.lock"
        held, real_save, real_live = [], scbot.save_session, scbot.live_sessions

        def save(record):
            if record.get("superseded_by"):
                held.append(lock.exists())
            return real_save(record)

        def live():
            out = real_live()
            if any(r.get("id") == "d1" and not r.get("closed") for r in out):
                self.edit_session("d1", model="changed after the read")
            return out
        scbot.save_session, scbot.live_sessions = save, live
        try:
            self.begin("d2", True)
        finally:
            scbot.save_session, scbot.live_sessions = real_save, real_live
        self.assertEqual(held, [True])
        record = self.session("d1")
        self.assertTrue(record.get("closed"))
        self.assertEqual(record["model"], "changed after the read")

    def test_a_reopen_with_no_rename_is_written_to_disk(self):
        # Confirming round of T128 (r2-reopen-no-save): no rename, and the first prompt already
        # checked, so only reopen_superseded's own save writes the reopening.
        self.begin("d1", True)
        self.prompt("d1", "hi")
        self.begin("d2", True)
        self.assertEqual(self.cli("close", "--session", "d2", "--note", "n")[0], 0)  # DASH free
        self.assertIn("so it is open again.", self.context(self.prompt("d1", "still here")))
        record = self.session("d1")                                  # as on disk
        self.assertFalse(record.get("closed"))
        self.assertNotIn("superseded_by", record)
        self.assertEqual(record["label"], "DASH")

    def test_a_record_closed_after_the_list_was_read_is_left_as_it_closed(self):
        # Confirming round of T128 (r2-supersede-fresh-not-live-ok): its own close stays its own.
        self.begin("d1", True)
        real_live = scbot.live_sessions

        def live():
            out = real_live()
            if any(r.get("id") == "d1" and not r.get("closed") for r in out):
                self.edit_session("d1", closed="2026-11-30 21:00:00", note="its own close")
            return out
        scbot.live_sessions = live
        try:
            self.begin("d2", True)
        finally:
            scbot.live_sessions = real_live
        record = self.session("d1")
        self.assertEqual(record["note"], "its own close")
        self.assertNotIn("superseded_by", record)

    def test_a_start_with_no_session_id_closes_nothing(self):
        # Finding 8.
        self.begin("d1", True)
        self.as_dashboard(True)
        try:
            self.hook("SessionStart", "", source="startup")
        finally:
            self.as_dashboard(False)
        self.assertFalse(self.session("d1").get("closed"))

    def test_an_unreadable_own_record_is_dash_in_a_dashboard_start(self):
        # Finding 8.
        self.begin("d1", True)
        self.session_file("d1").write_text("{not json", encoding="utf-8")
        self.assertIn("this top-level session is DASH-?.", self.begin("d1", True, "resume"))

    def test_a_task_file_with_no_state_breaks_no_start(self):
        # Finding 5 (older than T105): every start's queue count raised on such a file.
        self.begin("d1", True)
        queue = self.root / ".claude/scbot/queue"
        queue.mkdir(parents=True, exist_ok=True)
        (queue / "T009.json").write_text(json.dumps({"id": "T009", "title": "odd"}),
                                         encoding="utf-8")
        self.assertIn("Work queue: 1 unknown.", self.begin("s1", False))
        self.begin("d2", True)
        self.assertTrue(self.session("d1").get("closed"))
        self.assertIn("T009  unknown", self.cli("queue", "list")[1])
        self.assertEqual(self.cli("queue", "claim", "T009", "--session", "SCBOT")[0], 1)
        self.assertEqual(self.cli("close", "--session", "SCBOT", "--note", "n")[0], 0)

    def test_the_variable_is_read_trimmed_and_in_any_case(self):
        # Finding 3: env-no-strip, env-no-lower.
        for sid, value in (("d1", " dashboard\n"), ("d2", "DashBoard")):
            os.environ["SCBOT_SESSION_KIND"] = value
            try:
                self.transcript(sid, 100_000, OPUS)
                self.hook("SessionStart", sid, source="startup")
            finally:
                os.environ.pop("SCBOT_SESSION_KIND", None)
            self.assertEqual(self.session(sid).get("kind"), "dashboard", repr(value))

    def test_a_live_dashboard_alone_is_not_no_other_session(self):
        # Finding 3: notice-no-others-by-sessions.
        self.begin("d1", True)
        said = self.begin("s1", False)
        self.assertNotIn("No other live SCBOT session", said)
        self.assertNotIn("each with its own crew", said)
        self.assertIn("Live in this repo as well: DASH", said)

    def test_a_superseded_record_that_held_nothing_is_named_too(self):
        # Finding 3: supersede-report-only-handed.
        self.begin("d1", True)
        self.assertIn("(the panel had ended them): DASH.", self.begin("d2", True))

    def test_a_close_hands_over_by_session_id_with_its_default_note(self):
        # Finding 3: handover-by-label, close-empty-handover.
        self.begin("s1", False)
        self.cli("queue", "add", "--title", "old")
        self.cli("queue", "claim", "T001", "--session", "SCBOT")
        self.assertEqual(self.cli("close", "--session", "SCBOT")[0], 0)      # no --note
        self.assertIn("closed without a note", self.cli("queue", "show", "T001")[1])
        self.begin("s2", False)                                     # SCBOT again
        self.cli("queue", "add", "--title", "new")
        self.assertEqual(self.cli("queue", "claim", "T002", "--session", "SCBOT")[0], 0)
        self.assertEqual(self.cli("close", "--session", "s1", "--note", "again")[0], 0)
        self.assertIn("T002  claimed", self.cli("queue", "list")[1])   # s2's, not s1's


# ============================================================================================
class Meter(Sandbox):
    """Finding 12."""

    def test_meter_shows_the_session_and_its_sub_agents(self):
        folder = self.home / ".claude/projects" / scbot.re.sub(r"[^A-Za-z0-9]", "-",
                                                               str(self.root)).lower()
        folder.mkdir(parents=True)
        self.proj = folder
        self.transcript("s1", 530_000)
        self.transcript("s1", 610_000, OPUS, agent="b1")
        self.start("b1")
        code, out = self.cli("meter", "--root", str(self.root), "--home", str(self.home))
        self.assertEqual(code, 0, out)
        self.assertIn("session s1 (SCBOT): 53%", out)
        self.assertIn("b1", out)
        self.assertIn("61%", out)
        self.assertIn("running", out)
        code, out = self.cli("meter", "--session", "SCBOT")
        self.assertIn("53%", out)


# ============================================================================================
class Queue(Sandbox):
    def sessions(self):
        for sid in ("s1", "s2"):
            self.transcript(sid, 100_000)
            self.hook("SessionStart", sid, source="startup")

    def test_claims_do_not_collide_and_a_close_hands_over(self):
        self.sessions()
        self.assertIn("T001", self.cli("queue", "add", "--title", "Wire stage 3", "--role",
                                       "worker", "--files", "dashboard/scdash/*")[1])
        self.cli("queue", "add", "--title", "Fix the server", "--files",
                 "dashboard/scdash/server.py")
        self.cli("queue", "add", "--title", "Review it", "--after", "T001")
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT")[0], 0)
        code, out = self.cli("queue", "claim", "T001", "--session", "SCBOT-2")
        self.assertEqual(code, 1)
        self.assertIn("claimed by SCBOT", out)
        self.assertIn("--take", out)
        code, out = self.cli("queue", "claim", "T002", "--session", "SCBOT-2")
        self.assertEqual(code, 1)
        self.assertIn("already holds", out)
        self.assertEqual(self.cli("queue", "claim", "T003", "--session", "SCBOT-2")[0], 1)
        self.cli("close", "--session", "SCBOT", "--note", "notes/T001/HANDOFF.md")
        self.assertIn("T001  handed-over", self.cli("queue", "list")[1])
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT-2")[0], 0)
        self.cli("queue", "done", "T001", "--session", "SCBOT-2", "--commit", "abc123")
        self.assertEqual(self.cli("queue", "claim", "T003", "--session", "SCBOT-2")[0], 0)
        self.assertNotIn("T001", self.cli("queue", "list")[1])
        self.assertIn("handed over", self.cli("queue", "show", "T001")[1])

    def test_a_pending_holder_keeps_its_claim_and_take_takes_it(self):
        self.sessions()
        self.cli("queue", "add", "--title", "t")
        self.cli("queue", "claim", "T001", "--session", "SCBOT")
        self.transcript("s1", pct(LEAD + 1))
        self.tool("Read", "s1", file_path="x")                 # s1 is now pending closing
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT-2")[0], 1)
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT-2",
                                  "--take")[0], 0)

    def test_only_the_holder_marks_a_claimed_task_done(self):
        self.sessions()
        self.cli("queue", "add", "--title", "t")
        self.cli("queue", "claim", "T001", "--session", "SCBOT")
        for verb in ("done", "drop", "handover"):
            code, out = self.cli("queue", verb, "T001", "--session", "SCBOT-2")
            self.assertEqual(code, 1, verb)
            self.assertIn("--take", out)
        self.assertEqual(self.cli("queue", "done", "T001")[0], 1)
        self.assertEqual(self.cli("queue", "done", "T001", "--session", "SCBOT")[0], 0)
        self.cli("queue", "add", "--title", "unclaimed")
        self.assertEqual(self.cli("queue", "done", "T002")[0], 0)          # before the install

    def test_ids_cannot_leave_the_folder(self):
        self.sessions()
        settings = self.root / ".claude/settings.json"
        settings.write_text('{"permissions": {}}')
        for tid in ("../../settings", "../state/s1/session", "T1", "t001", "T001/../x"):
            self.assertEqual(self.cli("queue", "done", tid, "--session", "SCBOT")[0], 1, tid)
            self.assertEqual(self.cli("queue", "show", tid)[0], 1, tid)
        self.assertEqual(settings.read_text(), '{"permissions": {}}')
        self.assertEqual(self.cli("queue", "add", "--title", "x", "--after", "../x")[0], 1)

    def test_overlaps_are_found_after_normalizing(self):
        pairs = [("dashboard/x.py", "./dashboard/x.py"), ("dashboard", "dashboard/scdash/a.py"),
                 ("Dashboard/Scdash/*", "dashboard/scdash/a.py"),
                 ("dashboard\\scdash\\a.py", "dashboard/scdash/a.py"),
                 ("dashboard/scdash/**", "dashboard/scdash/a/b.py"),
                 ("tools/*.py", "tools/sub/x.py"), ("memory/x.md/", "memory/x.md")]
        for a, b in pairs:
            self.assertTrue(scbot.overlap([a], [b]), (a, b))
        self.assertFalse(scbot.overlap(["dashboard/a.py"], ["dashboard/b.py"]))
        self.assertFalse(scbot.overlap(["tools/*.py"], ["tools/*.md"]))

    # --- T267: a take-over of an ended session's overlapping claims (2026-12-04)
    #
    # Seen 2026-12-04: three tasks held by a session that ended without `close` (SessionEnd ran,
    # so its claims stayed) had overlapping files. Each `claim --take` was refused because one of
    # the other two "already holds" those files, so none could be taken over or marked done.

    def add(self, title, files):
        self.cli("queue", "add", "--title", title, "--files", ",".join(files))

    def claim(self, task, session, *extra):
        return self.cli("queue", "claim", task, "--session", session, *extra)

    def new_session(self, sid):
        self.transcript(sid, 100_000)
        self.hook("SessionStart", sid, source="startup")
        return self.session(sid)["label"]

    def test_an_ended_session_s_three_overlapping_tasks_can_all_be_taken_over_and_done(self):
        # The real case's file lists (T205, T206, T234), held by one session that then ended.
        self.sessions()
        self.add("screenshots", ["dashboard/screenshots", "dashboard/tests/test_screenshots.py",
                                 "dashboard/tests/test_privacy.py",
                                 "dashboard/tests/terminal_standin.py", "dashboard/CLAUDE.md",
                                 "CLAUDE.md"])
        self.add("readmes", ["README.md", "dashboard/README.md"])
        self.add("docs batch", ["README.md", "dashboard/README.md", "dashboard/screenshots",
                                "dashboard/tests/test_screenshots.py",
                                "dashboard/tests/test_privacy.py",
                                "dashboard/tests/terminal_standin.py", "CLAUDE.md"])
        for task in ("T001", "T002", "T003"):
            self.assertEqual(self.claim(task, "SCBOT")[0], 0, task)
        self.hook("SessionEnd", "s1")
        self.assertEqual(scbot.session_state(self.session("s1")), "ended")
        self.assertEqual(self.new_session("s3"), "SCBOT")     # the same label, a new session
        self.assertEqual(self.cli("queue", "done", "T001", "--session", "SCBOT")[0], 1)
        for task in ("T001", "T002", "T003"):
            code, out = self.claim(task, "SCBOT", "--take")
            self.assertEqual(code, 0, "%s: %s" % (task, out))
            self.assertIn("taken over from SCBOT", self.cli("queue", "show", task)[1])
            self.assertEqual(json.loads(self.cli("queue", "show", task)[1])["owner_id"], "s3")
        # A take-over makes the taker the holder, so it marks them done, and the session it took
        # them from no longer can, even if that conversation is resumed.
        self.assertEqual(self.cli("queue", "done", "T001", "--session", "s1")[0], 1)
        for task in ("T001", "T002", "T003"):
            self.assertEqual(self.cli("queue", "done", task, "--session", "SCBOT",
                                      "--commit", "abc1234")[0], 0, task)
        self.assertEqual(self.cli("queue", "list")[1].strip(), "the queue is empty")

    def test_a_holder_that_is_no_longer_live_is_named_with_its_state(self):
        # With the same label on a new session, "claimed by SCBOT. Only its holder marks it
        # done" read as a contradiction: the list and the refusal say which session holds it.
        self.sessions()
        self.add("a", ["x.md"])
        self.claim("T001", "SCBOT")
        self.assertIn("T001  claimed     -         SCBOT    a", self.cli("queue", "list")[1])
        code, out = self.cli("queue", "done", "T001", "--session", "SCBOT-2")
        self.assertIn("claimed by SCBOT. Only", out)          # a live holder: its label alone
        self.hook("SessionEnd", "s1")
        self.assertEqual(self.new_session("s3"), "SCBOT")
        self.assertIn("SCBOT (ended)", self.cli("queue", "list")[1])
        code, out = self.cli("queue", "done", "T001", "--session", "SCBOT")
        self.assertEqual(code, 1)
        self.assertIn("claimed by SCBOT (session s1, ended)", out)
        self.assertIn("queue claim T001 --session SCBOT --take", out)
        self.cli("close", "--session", "s1")                   # closing hands it over
        self.assertIn("T001  handed-over", self.cli("queue", "list")[1])

    def test_an_ended_holder_needs_no_take_flag_and_its_overlaps_pass_in_either_order(self):
        self.sessions()
        self.add("a", ["dashboard/screenshots"])
        self.add("b", ["dashboard/screenshots/x.png"])
        self.claim("T001", "SCBOT")
        self.claim("T002", "SCBOT")
        self.hook("SessionEnd", "s1")
        self.assertEqual(self.claim("T002", "SCBOT-2")[0], 0)   # no --take: s1 is not live
        self.assertEqual(self.claim("T001", "SCBOT-2")[0], 0)

    def test_a_live_session_s_overlapping_claim_still_refuses_a_take_over(self):
        self.closing()                                  # R2: today's closing rule
        self.sessions()
        self.add("dead", ["dashboard/screenshots"])
        self.add("live", ["dashboard/screenshots/x.png"])
        self.claim("T001", "SCBOT")
        self.assertEqual(self.claim("T002", "SCBOT-2", "--force")[0], 0)   # set up the overlap
        self.hook("SessionEnd", "s1")
        third = self.new_session("s3")
        for extra in ((), ("--take",)):
            code, out = self.claim("T001", third, *extra)
            self.assertEqual(code, 1, extra)
            self.assertIn("T002 (SCBOT-2", out)
            self.assertIn("already holds", out)
        self.transcript("s2", pct(LEAD + 1))
        self.tool("Read", "s2", file_path="x")                 # s2 is now pending closing
        self.assertEqual(scbot.session_state(self.session("s2")), "pending closing")
        self.assertEqual(self.claim("T001", third, "--take")[0], 1)
        self.assertEqual(json.loads(self.cli("queue", "show", "T001")[1])["owner_id"], "s1")
        # Once that session closes, its claim is handed over and the take-over goes through.
        self.cli("close", "--session", "SCBOT-2", "--force")
        self.assertEqual(self.claim("T001", third)[0], 0)

    def test_taking_from_a_live_holder_with_take_still_refuses_another_live_overlap(self):
        self.sessions()
        third = self.new_session("s3")
        self.add("held", ["tools/scbot.py"])
        self.add("own", ["tools/test_scbot.py"])
        self.add("other", ["tools"])
        self.claim("T001", "SCBOT")
        self.claim("T002", "SCBOT")
        self.assertEqual(self.claim("T003", "SCBOT-2", "--force")[0], 0)
        code, out = self.claim("T001", third, "--take")
        self.assertEqual(code, 1)
        self.assertIn("T003 (SCBOT-2", out)
        self.cli("close", "--session", "SCBOT-2")
        # The holder's own other claim, overlapping or not, does not stop the take-over.
        self.cli("queue", "add", "--title", "own overlap", "--files", "tools/scbot.py")
        self.assertEqual(self.claim("T004", "SCBOT", "--force")[0], 0)
        self.assertEqual(self.claim("T001", third, "--take")[0], 0)
        self.assertEqual(json.loads(self.cli("queue", "show", "T004")[1])["owner_id"], "s1")

    def test_two_ended_sessions_overlapping_claims_do_not_deadlock_a_take_over(self):
        # Overlaps between two sessions' claims can exist (an earlier --take or --force); once
        # both have ended, a take-over of either must still be possible.
        self.sessions()
        self.add("x", ["dashboard/web"])
        self.add("z", ["dashboard/web/app.js"])
        self.claim("T001", "SCBOT")
        self.claim("T002", "SCBOT-2", "--force")
        self.hook("SessionEnd", "s1")
        self.hook("SessionEnd", "s2")
        third = self.new_session("s3")
        self.add("apart", ["tools/x.py"])                     # not live, no overlap: not named
        self.claim("T003", "s2", "--force")
        code, out = self.claim("T001", third)
        self.assertEqual(code, 0)
        # Review T269, F2: each claim passed over is printed and logged, since an ended or stale
        # session comes back at its next call.
        passed = "T002 (SCBOT-2, session s2, ended)"
        self.assertIn("passed over the overlapping claim of %s" % passed, out)
        self.assertIn("passed over overlapping claims: %s" % passed,
                      self.cli("queue", "show", "T001")[1])
        self.assertNotIn("T003", out)
        self.assertEqual(out.count("passed over"), 1)
        self.assertEqual(self.claim("T002", third)[0], 0)
        self.assertNotIn("passed over", self.cli("queue", "show", "T002")[1])   # T001 is s3's
        self.cli("queue", "drop", "T003", "--session", "s2")
        # A stale holder and a holder with no record count as not live too.
        self.add("y", ["memory/a.md"])
        self.add("w", ["memory/a.md"])
        self.assertEqual(self.claim("T004", "s3")[0], 0)
        self.edit_session("s3", seen_t=0)                     # s3 is stale now
        self.assertEqual(scbot.session_state(self.session("s3")), "stale")
        task = json.loads(self.cli("queue", "show", "T005")[1])
        task.update({"state": "claimed", "owner": "SCBOT-9", "owner_id": "gone"})
        (self.root / ".claude/scbot/queue/T005.json").write_text(json.dumps(task))
        fourth = self.new_session("s4")
        code, out = self.claim("T004", fourth)
        self.assertEqual(code, 0)
        self.assertIn("passed over the overlapping claim of T005 (SCBOT-9, session gone, "
                      "no record)", out)

    def test_a_fresh_claim_still_refuses_an_ended_session_s_overlap_and_says_take_it_over(self):
        self.sessions()
        self.add("dead", ["dashboard/screenshots"])
        self.add("new", ["dashboard/screenshots/x.png"])
        self.claim("T001", "SCBOT")
        self.hook("SessionEnd", "s1")
        code, out = self.claim("T002", "SCBOT-2")
        self.assertEqual(code, 1)
        self.assertIn("already holds", out)
        self.assertIn("is no longer live", out)
        self.assertIn("queue claim T001 --session SCBOT-2 --take", out)
        self.assertIn("SCBOT (session s1, ended) is no longer live.", out)
        self.assertEqual(out.count("ended"), 1)                 # the state said once (F7)
        self.assertEqual(self.claim("T001", "SCBOT-2", "--take")[0], 0)
        self.assertEqual(self.claim("T002", "SCBOT-2")[0], 0)

    # --- the fix round after review T269 (2026-12-04)

    def test_ids_that_are_not_texts_read_as_no_record_and_crash_nothing(self):
        # F8: a task whose owner_id is a list, and a session record whose id is a list, made
        # `queue list` and `queue claim` raise.
        self.sessions()
        self.add("a", ["x.md"])
        self.add("b", ["x.md"])
        self.add("c", ["y.md"])
        path = self.root / ".claude/scbot/queue/T001.json"
        task = json.loads(path.read_text(encoding="utf-8"))
        task.update({"state": "claimed", "owner": "SCBOT-9", "owner_id": ["s9"]})
        path.write_text(json.dumps(task), encoding="utf-8")
        code, out = self.cli("queue", "list")
        self.assertEqual(code, 0)
        self.assertIn("SCBOT-9 (no record)", out)
        code, out = self.claim("T002", "SCBOT-2")
        self.assertEqual(code, 1)
        self.assertIn("SCBOT-9 (session not recorded, no record) is no longer live", out)
        self.assertEqual(self.cli("queue", "done", "T001", "--session", "SCBOT-2")[0], 1)
        self.assertEqual(self.claim("T001", "SCBOT-2")[0], 0)  # taken over, no --take needed
        self.assertEqual(self.claim("T003", "SCBOT")[0], 0)
        self.edit_session("s1", id=["s1"])                     # a record whose id is a list
        code, out = self.cli("queue", "list")
        self.assertEqual(code, 0)
        self.assertIn("SCBOT (record unreadable)", out)      # its file is there: counts live
        self.assertEqual(self.claim("T002", "SCBOT-2")[0], 0)
        self.assertEqual(self.cli("queue", "done", "T002", "--session", "SCBOT-2")[0], 0)

    def test_a_session_claims_its_own_task_again_without_a_take_over(self):
        # Confirming review T269, N1: a claim of one's own task is not a take-over (mutation X2).
        self.sessions()
        self.add("mine", ["x.md"])
        self.assertEqual(self.claim("T001", "SCBOT")[0], 0)
        code, out = self.claim("T001", "SCBOT")
        self.assertEqual(code, 0, out)
        self.assertNotIn("taken over", self.cli("queue", "show", "T001")[1])

    def test_a_same_label_live_session_s_overlap_refuses_a_take_over(self):
        # F1: the holders are told apart by session id, not label. s2 ends, s3 takes its label,
        # and s3's live claim must still stop a take-over of s2's task.
        self.sessions()
        self.add("old", ["dashboard/web"])
        self.add("new", ["dashboard/web/app.js"])
        self.claim("T001", "SCBOT-2")
        self.hook("SessionEnd", "s2")
        self.assertEqual(self.new_session("s3"), "SCBOT-2")
        self.assertEqual(self.claim("T002", "SCBOT-2", "--force")[0], 0)
        self.assertEqual(json.loads(self.cli("queue", "show", "T002")[1])["owner_id"], "s3")
        code, out = self.claim("T001", "SCBOT")
        self.assertEqual(code, 1)
        self.assertIn("T002 (SCBOT-2, new) already holds", out)
        self.assertEqual(json.loads(self.cli("queue", "show", "T001")[1])["owner_id"], "s2")

    def test_an_unreadable_session_record_counts_as_live(self):
        # F3: a record that is there but cannot be read counts as live (the queue fails safe);
        # a missing record does not (the stale-and-gone part of the test above).
        self.sessions()
        third = self.new_session("s3")
        self.add("dead", ["dashboard/web"])
        self.add("damaged", ["dashboard/web/app.js"])
        self.add("damaged alone", ["tools/x.py"])
        self.claim("T001", "SCBOT")
        self.claim("T002", "SCBOT-2", "--force")
        self.claim("T003", "SCBOT-2")
        self.hook("SessionEnd", "s1")
        self.session_file("s2").write_text("{not json", encoding="utf-8")
        self.assertIn("SCBOT-2 (record unreadable)", self.cli("queue", "list")[1])
        for extra in ((), ("--take",)):
            code, out = self.claim("T001", third, *extra)
            self.assertEqual(code, 1, extra)
            self.assertIn("T002 (SCBOT-2, damaged) already holds", out)
            self.assertIn(".claude/scbot/state/s2/session.json, cannot be read, so it counts "
                          "as live", out)
            self.assertIn("--force claims past it", out)
        code, out = self.claim("T003", third)                  # its own holder: needs --take
        self.assertEqual(code, 1)
        self.assertIn("which is record unreadable", out)
        self.assertIn("Its session record, .claude/scbot/state/s2/session.json, cannot be read",
                      out)
        self.assertEqual(self.claim("T003", third, "--take")[0], 0)
        self.assertEqual(self.claim("T001", third, "--force")[0], 0)


# ============================================================================================
class PlainLabels(Sandbox):
    """T556 (the user, 2026-12-09: "I want to be able to call it just SCBOT"): one SCBOT session
    at a time, labeled plain SCBOT, and the dashboard's terminal session DASH. A second live one
    of a series, started by mistake, is SCBOT-2 or DASH-2, told, and never refused. A record from
    before, labeled SCBOT-1, still reads, closes and hands over its claims."""

    def begin(self, sid, dashboard=False, prompt="@SCBOT.md"):
        """A session's start, and for any but the dashboard's its first prompt, where a new
        session's series is settled (T557); what both told it."""
        if dashboard:
            os.environ["SCBOT_SESSION_KIND"] = "dashboard"
        try:
            self.transcript(sid, 100_000)
            text = self.context(self.hook("SessionStart", sid, source="startup"))
            if prompt and not dashboard:
                text += "\n" + self.context(self.hook("UserPromptSubmit", sid, prompt=prompt))
            return text
        finally:
            os.environ.pop("SCBOT_SESSION_KIND", None)

    def label(self, sid):
        return self.session(sid)["label"]

    def write_state(self, label, sid, age=0):
        path = self.root / ".claude/scbot/lead" / label / "STATE.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# SCBOT state\nSession: %s · written earlier\n" % sid, encoding="utf-8")
        if age:
            os.utime(path, (time.time() - age,) * 2)
        return path

    def test_the_label_rule(self):
        self.assertEqual(scbot.label_for("SCBOT", set()), "SCBOT")
        self.assertEqual(scbot.label_for("SCBOT", {"SCBOT-1"}), "SCBOT")   # one from before
        self.assertEqual(scbot.label_for("SCBOT", {"SCBOT", "DASH"}), "SCBOT-2")
        self.assertEqual(scbot.label_for("SCBOT", {"SCBOT", "SCBOT-2"}), "SCBOT-3")
        self.assertEqual(scbot.label_for("SCBOT", {"SCBOT", "SCBOT-3"}), "SCBOT-2")
        self.assertEqual(scbot.label_for("DASH", {"SCBOT"}), "DASH")
        self.assertEqual(scbot.label_for("DASH", {"SCBOT", "DASH"}), "DASH-2")
        for label, series in (("SCBOT", "SCBOT"), ("SCBOT-1", "SCBOT"), ("SCBOT-12", "SCBOT"),
                              ("DASH-2", "DASH"), ("SCBOT-?", "SCBOT"), ("", "")):
            self.assertEqual(scbot.label_series(label), series)

    def test_the_first_session_is_plain_scbot_and_a_second_is_scbot_2_told_never_refused(self):
        one = self.begin("s1")
        self.assertEqual(self.label("s1"), "SCBOT")
        self.assertIn("this top-level session is SCBOT.", one)
        self.assertNotIn("does not exist yet", one)               # no state file of the series
        two = self.begin("s2")
        self.assertEqual(self.label("s2"), "SCBOT-2")
        self.assertIn("this top-level session is SCBOT-2.", two)
        self.assertIn("SCBOT-2 is live in this repo beside SCBOT. The user's rule is one SCBOT "
                      "session at a time", two)
        self.assertFalse(self.denied(self.tool("Read", "s2", file_path="x")))
        self.assertNotEqual((self.hook("UserPromptSubmit", "s2", prompt="hi") or {})
                            .get("decision"), "block")
        told = self.hook("UserPromptSubmit", "s1", prompt="hi") or {}
        self.assertNotEqual(told.get("decision"), "block")
        self.assertIn("SCBOT-2 is live in this repo beside SCBOT.",
                      json.dumps(told))                          # the first is told, once
        self.assertEqual(self.begin("s3") and self.label("s3"), "SCBOT-3")
        for label in ("SCBOT", "SCBOT-2", "SCBOT-3"):
            self.assertEqual(self.cli("close", "--session", label, "--note", "n")[0], 0)
        self.assertIn("this top-level session is SCBOT.", self.begin("s4"))
        self.assertEqual(self.label("s4"), "SCBOT")

    def test_the_state_file_is_under_the_plain_label(self):
        self.begin("s1")
        self.assertEqual(scbot.rel(scbot.state_file(self.session("s1"))),
                         ".claude/scbot/lead/SCBOT/STATE.md")
        code, out = self.cli("status", "--session", "SCBOT")
        self.assertEqual(code, 0, out)
        self.assertIn("(.claude/scbot/lead/SCBOT/STATE.md)", out)

    def test_the_dashboard_is_plain_dash_and_its_next_conversation_is_dash_again(self):
        self.begin("s1")
        self.write_state("DASH-1", "dold", age=3600)              # the panel's, from before
        self.write_state("SCBOT-1", "sold", age=60)              # not the dashboard's series
        dash = self.begin("d1", dashboard=True)
        self.assertEqual(self.label("d1"), "DASH")
        self.assertIn("this top-level session is DASH, the dashboard's terminal session.", dash)
        self.assertIn("The newest state file of the DASH sessions is "
                      ".claude/scbot/lead/DASH-1/STATE.md, written by session dold", dash)
        self.begin("d2", dashboard=True)                         # supersedes d1
        self.assertEqual(self.label("d2"), "DASH")
        self.assertTrue(self.session("d1").get("closed"))
        self.assertEqual(self.label("s1"), "SCBOT")
        self.hook("UserPromptSubmit", "d1", prompt="still here")  # d1 was running after all
        self.assertFalse(self.session("d1").get("closed"))
        self.assertEqual(self.label("d1"), "DASH-2")

    def test_an_old_scbot_1_record_still_reads_closes_and_hands_over(self):
        self.begin("old")
        self.edit_session("old", label="SCBOT-1")      # as the guard labeled it until 2026-12-09
        self.write_state("SCBOT-1", "old")
        self.write_state("SCBOT-2", "older", age=7200)
        self.write_state("SCBOT-3", "new", age=-60)                # its own: never named
        self.cli("queue", "add", "--title", "a", "--files", "x.md")
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT-1")[0], 0)
        new = self.begin("new")
        self.assertEqual(self.label("new"), "SCBOT")
        self.assertIn("SCBOT is live in this repo beside SCBOT-1.", new)
        self.assertIn("this session's state file .claude/scbot/lead/SCBOT/STATE.md does not exist "
                      "yet. The newest state file of the SCBOT sessions is "
                      ".claude/scbot/lead/SCBOT-1/STATE.md, written by session old (SCBOT-1, "
                      "live)", new)
        code, out = self.cli("status", "--session", "SCBOT-1")
        self.assertEqual(code, 0, out)
        self.assertIn("state file: .claude/scbot/lead/SCBOT-1/STATE.md, written", out)
        code, out = self.cli("queue", "claim", "T001", "--session", "SCBOT")
        self.assertEqual(code, 1)                                # SCBOT-1 is still live
        self.assertIn("claimed by SCBOT-1", out)
        code, out = self.cli("close", "--session", "SCBOT-1", "--note", "over to SCBOT")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.session("old").get("closed"))
        self.assertFalse(self.session("new").get("closed"))
        self.assertIn("T001  handed-over", self.cli("queue", "list")[1])
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT")[0], 0)
        self.assertEqual(self.cli("queue", "done", "T001", "--session", "SCBOT")[0], 0)

    def test_a_numbered_session_is_not_pointed_at_another_s_state_file(self):
        self.begin("s1")
        self.write_state("SCBOT", "s1")
        self.write_state("SCBOT-1", "gone", age=60)
        two = self.begin("s2")
        self.assertEqual(self.label("s2"), "SCBOT-2")
        self.assertNotIn("does not exist yet", two)
        self.assertNotIn("was written by", two)
        self.assertNotIn("does not exist yet", self.context(self.hook(
            "SessionStart", "s1", source="resume")))            # its own file is there


# ============================================================================================
class RoleLabels(Sandbox):
    """T557 (the user, 2026-12-09: "just individual SCBOT, and other specific stand alone
    sessions if I want"): a stand-alone role session, started with @prompts/SCBOT-<ROLE>.md, is
    labeled by its role (WORKER, then WORKER-2) and is not warned about; only a second session
    started as SCBOT is SCBOT-2, with the warning, and nothing is refused. A start cannot know
    the prompt, so a new session's label is settled at its first prompt, and the warning and the
    state file's notice wait for it there."""

    WARNING = "The user's rule is one SCBOT session at a time"      # ONE_SESSION's words
    begin, label, write_state = PlainLabels.begin, PlainLabels.label, PlainLabels.write_state

    def open_session(self, sid):
        """A start alone, the first prompt still to come: what the start told it."""
        self.transcript(sid, 100_000)
        return self.context(self.hook("SessionStart", sid, source="startup"))

    def test_each_role_is_labeled_by_its_role_with_no_warning(self):
        self.begin("s1")
        for sid, typed, role in (("a1", "@prompts/SCBOT-ARCHITECT.md", "ARCHITECT"),
                                 ("d1", "@SCBOT-DESIGNER.md hi", "DESIGNER"),
                                 ("w1", "@./prompts/SCBOT-WORKER.md", "WORKER"),
                                 ("r1", " @prompts\\SCBOT-REVIEWER.md", "REVIEWER")):
            text = self.begin(sid, prompt=typed)
            self.assertEqual(self.label(sid), role)
            self.assertNotIn(self.WARNING, text)
            self.assertIn("this session is %s from here on (its start called it SCBOT-2), a "
                          "stand-alone %s session" % (role, role), text)
            self.assertIn("Its state file is .claude/scbot/lead/%s/STATE.md." % role, text)
            self.assertEqual(scbot.rel(scbot.state_file(self.session(sid))),
                             ".claude/scbot/lead/%s/STATE.md" % role)
        self.assertNotIn(self.WARNING, json.dumps(self.hook("UserPromptSubmit", "s1",
                                                            prompt="go on") or {}))
        text = self.begin("w2", prompt="@prompts/SCBOT-WORKER.md")
        self.assertEqual(self.label("w2"), "WORKER-2")           # a second one of the role
        self.assertNotIn(self.WARNING, text)
        self.assertFalse(self.denied(self.tool("Agent", "w2", subagent_type="scbot-worker")))
        code, out = self.cli("status", "--session", "WORKER-2")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.label("s1"), "SCBOT")

    def test_a_second_scbot_beside_role_sessions_is_scbot_2_and_warned_of_scbot_only(self):
        self.begin("w1", prompt="@prompts/SCBOT-WORKER.md")
        self.begin("s1")
        self.assertEqual(self.label("s1"), "SCBOT")
        self.begin("a1", prompt="@prompts/SCBOT-ARCHITECT.md")
        self.assertNotIn(self.WARNING, self.open_session("s2"))
        text = self.context(self.hook("UserPromptSubmit", "s2", prompt="@SCBOT.md"))
        self.assertEqual(self.label("s2"), "SCBOT-2")
        self.assertIn("SCBOT guard: SCBOT-2 is live in this repo beside SCBOT. The user's rule is "
                      "one SCBOT session at a time: tell the user.", text)
        self.assertFalse(self.denied(self.tool("Agent", "s2", subagent_type="scbot-worker")))
        self.assertNotEqual((self.hook("UserPromptSubmit", "s2", prompt="hi") or {})
                            .get("decision"), "block")
        self.assertIn("SCBOT-2 is live in this repo beside SCBOT.",
                      json.dumps(self.hook("UserPromptSubmit", "s1", prompt="hi") or {}))
        for sid in ("w1", "a1"):                                  # the role sessions: not told
            self.assertNotIn(self.WARNING, json.dumps(self.hook("UserPromptSubmit", sid,
                                                                prompt="hi") or {}))
        self.assertIn(self.WARNING, self.begin("s3", prompt="hi"))   # a plain first prompt
        self.assertEqual(self.label("s3"), "SCBOT-3")             # counts as SCBOT

    def test_a_role_session_is_not_pointed_at_scbot_s_handover(self):
        self.begin("s0")
        self.write_state("SCBOT", "s0")
        self.write_state("SCBOT-1", "older", age=7200)
        self.assertEqual(self.cli("close", "--session", "SCBOT", "--note", "n")[0], 0)
        kept = len(list((self.root / ".claude/scbot/lead/SCBOT/history").glob("STATE-*.md")))
        start = self.open_session("a1")
        self.assertEqual(self.label("a1"), "SCBOT")              # until its first prompt
        text = start + self.context(self.hook("UserPromptSubmit", "a1",
                                              prompt="@prompts/SCBOT-ARCHITECT.md"))
        self.assertEqual(self.label("a1"), "ARCHITECT")
        self.assertNotIn("lead/SCBOT-1", text)
        self.assertNotIn("was written by", text)
        self.assertNotIn("does not exist yet", text)
        self.assertEqual(len(list((self.root / ".claude/scbot/lead/SCBOT/history")
                                  .glob("STATE-*.md"))), kept)     # nothing kept for it
        text = self.begin("s1")                                  # SCBOT's own next session
        self.assertEqual(self.label("s1"), "SCBOT")
        self.assertIn("the state file .claude/scbot/lead/SCBOT/STATE.md was written by session "
                      "s0 (SCBOT, closed)", text)
        self.assertNotIn(self.WARNING, text)                     # ARCHITECT is no rival
        self.write_state("ARCHITECT", "a1")
        self.assertEqual(self.cli("close", "--session", "ARCHITECT", "--note", "n")[0], 0)
        text = self.begin("a2", prompt="@prompts/SCBOT-ARCHITECT.md")
        self.assertIn("the state file .claude/scbot/lead/ARCHITECT/STATE.md was written by "
                      "session a1 (ARCHITECT, closed)", text)    # its own role's handover

    def test_scbot_takes_the_plain_label_once_a_role_session_gave_it_up(self):
        self.open_session("w1")                                  # still SCBOT
        self.open_session("s1")
        self.assertEqual(self.label("s1"), "SCBOT-2")
        self.hook("UserPromptSubmit", "w1", prompt="@prompts/SCBOT-WORKER.md")
        self.assertEqual(self.label("w1"), "WORKER")
        text = self.context(self.hook("UserPromptSubmit", "s1", prompt="@SCBOT.md"))
        self.assertEqual(self.label("s1"), "SCBOT")
        self.assertIn("this session is SCBOT from here on (its start called it SCBOT-2). Its "
                      "state file is .claude/scbot/lead/SCBOT/STATE.md.", text)
        self.assertNotIn(self.WARNING, text)
        self.assertNotIn("from here on", self.context(self.hook(
            "UserPromptSubmit", "s1", prompt="@prompts/SCBOT-WORKER.md")))   # settled once
        self.open_session("r1")                  # SCBOT-2 for now: may still be a role session
        self.assertEqual(self.label("r1"), "SCBOT-2")
        self.open_session("s2")
        text = self.context(self.hook("UserPromptSubmit", "s2", prompt="@SCBOT.md"))
        self.assertEqual(self.label("s2"), "SCBOT-3")
        self.assertIn("SCBOT-3 is live in this repo beside SCBOT. ", text)   # not r1, unsettled
        self.hook("UserPromptSubmit", "r1", prompt="@prompts/SCBOT-WORKER.md")
        self.assertEqual(self.label("r1"), "WORKER-2")

    def test_the_dashboard_stays_dash_whatever_it_types(self):
        self.begin("s1")
        self.begin("d1", dashboard=True)
        os.environ["SCBOT_SESSION_KIND"] = "dashboard"
        try:
            text = self.context(self.hook("UserPromptSubmit", "d1",
                                          prompt="@prompts/SCBOT-WORKER.md"))
        finally:
            os.environ.pop("SCBOT_SESSION_KIND", None)
        self.assertEqual(self.label("d1"), "DASH")
        self.assertNotIn(self.WARNING, text)
        self.assertNotIn(self.WARNING, self.begin("w1", prompt="@prompts/SCBOT-WORKER.md"))
        self.assertEqual(self.label("w1"), "WORKER")

    def test_an_old_scbot_1_record_hands_over_to_scbot_beside_a_role_session(self):
        self.begin("old")
        self.edit_session("old", label="SCBOT-1")      # as the guard labeled it until 2026-12-09
        self.write_state("SCBOT-1", "old")
        self.cli("queue", "add", "--title", "a", "--files", "x.md")
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT-1")[0], 0)
        text = self.begin("w1", prompt="@prompts/SCBOT-WORKER.md")
        self.assertEqual(self.label("w1"), "WORKER")
        self.assertNotIn(self.WARNING, text)
        self.assertNotIn("SCBOT-1/STATE.md", text)               # not its handover
        new = self.begin("new")
        self.assertEqual(self.label("new"), "SCBOT")
        self.assertIn("SCBOT is live in this repo beside SCBOT-1.", new)
        self.assertIn(".claude/scbot/lead/SCBOT-1/STATE.md, written by session old", new)
        code, out = self.cli("close", "--session", "SCBOT-1", "--note", "over to SCBOT")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.session("old").get("closed"))
        self.assertIn("T001  handed-over", self.cli("queue", "list")[1])
        self.assertEqual(self.cli("queue", "claim", "T001", "--session", "SCBOT")[0], 0)


# ============================================================================================
class HelpWritesNothing(Sandbox):
    """T546: `python tools/scbot.py install --help` ran the install (seen 2026-12-09, 2:36 PM).
    Every command's --help or -h, anywhere after it, prints that command's usage, exits 0, and
    writes nothing: every file and folder of the sandbox (repo, home, transcripts) is the same
    before and after each call. install and uninstall are always given the sandbox's --root and
    --home, so that a script that does run them (as before T546) writes only in the sandbox,
    where the test sees it."""

    def setUp(self):
        super().setUp()
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.home)   # Path.home() too
        self.transcript("s1", 100_000)
        self.hook("SessionStart", "s1", source="startup")
        self.hook("UserPromptSubmit", "s1", prompt="@SCBOT.md")
        self.assertEqual(self.cli("queue", "add", "--title", "a", "--files", "x.md")[0], 0)

    def tree(self):
        out = {}
        for path in Path(self.tmp.name).rglob("*"):
            info = path.stat()
            out[str(path.relative_to(self.tmp.name))] = (
                path.is_dir(), 0 if path.is_dir() else info.st_size, info.st_mtime_ns)
        return out

    # Every command of the script, typed here so that a script without COMMANDS (before T546)
    # still runs the loop; the last test holds the two equal.
    NAMES = ("check", "close", "crew", "hook", "install", "meter", "queue", "reopen", "status",
             "uninstall")

    def calls(self):
        sandbox = ["--root", str(self.root), "--home", str(self.home)]
        out = []
        for name in self.NAMES:
            extra = sandbox if name in ("install", "uninstall") else []
            out += [[name] + extra + ["--help"], [name] + extra + ["-h"]]
        out += [["install", "--scope", "all", "--yes"] + sandbox + ["--help"],
                ["install", "--help", "--scope", "all", "--yes"] + sandbox,
                ["uninstall", "--scope", "all"] + sandbox + ["-h"],
                ["queue", "add", "--title", "x", "--files", "y.md", "--help"],
                ["queue", "claim", "T001", "--session", "SCBOT", "-h"],
                ["queue", "note", "T001", "text", "--session", "SCBOT", "--help"],
                ["queue", "drop", "T001", "--help"],
                ["close", "--session", "SCBOT", "--note", "n", "--help"],
                ["crew", "clear", "--session", "SCBOT", "--all", "--force", "-h"],
                ["reopen", "--session", "s1", "--help"],
                ["status", "--all", "-h"], ["meter", "--all", "--help"], ["check", "-h"]]
        return out

    def test_every_command_s_help_prints_its_usage_and_writes_nothing(self):
        hook_input = json.dumps({"hook_event_name": "SessionStart", "session_id": "s9",
                                 "source": "startup", "cwd": str(self.root),
                                 "transcript_path": str(self.proj / "s9.jsonl")}).encode()
        before = self.tree()
        for args in self.calls():
            with self.subTest(args=args):
                stdin = io.TextIOWrapper(io.BytesIO(hook_input), encoding="utf-8")
                saved, sys.stdin = sys.stdin, stdin
                try:
                    code, out = self.cli(*args)
                finally:
                    sys.stdin = saved
                self.assertEqual(code, 0, out)
                self.assertTrue(out.startswith("usage: python tools/scbot.py %s " % args[0]),
                                out[:200])
                self.assertIn("\n  %s " % args[0], out)          # the command's own lines
                self.assertIn("changes nothing", out)
                self.assertEqual(self.tree(), before)
        for flag in ("--help", "-h"):
            code, out = self.cli(flag)
            self.assertEqual(code, 0)
            self.assertTrue(out.startswith("usage: python tools/scbot.py <command>"))
            self.assertIn("  install [--scope", out)
        self.assertEqual(self.tree(), before)

    def test_install_help_as_a_process_writes_nothing(self):
        before = self.tree()
        code, out, err = self.run_script(
            [str(SCRIPT), "install", "--scope", "all", "--yes", "--root", str(self.root),
             "--home", str(self.home), "--help"], data=b"")
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith(b"usage: python tools/scbot.py install "), out[:200])
        self.assertEqual(self.tree(), before)
        self.assertFalse((self.home / ".claude").exists())
        self.assertFalse((self.root / ".claude/settings.json").exists())

    def test_the_help_text_names_only_that_command(self):
        text = scbot.command_help("queue")
        self.assertIn("  queue add --title T", text)
        self.assertIn("            [--session L]", text)               # a continuation line
        self.assertNotIn("  close ", text)
        self.assertNotIn("  crew ", text)
        self.assertIn("  crew clear --session LABEL", scbot.command_help("crew"))
        self.assertIn("(called by Claude Code, JSON on stdin)", scbot.command_help("hook"))
        self.assertNotIn("<command> --help", scbot.command_help("hook"))
        self.assertEqual(sorted(scbot.COMMANDS), sorted(self.NAMES))


# ============================================================================================
class Install(Sandbox):
    """Finding 9."""

    def setUp(self):
        super().setUp()
        (self.home / ".claude").mkdir()
        (self.root / ".claude").mkdir()
        self.where = ["--root", str(self.root), "--home", str(self.home)]
        self.project = self.root / ".claude/settings.json"
        self.user = self.home / ".claude/settings.json"

    def test_install_merges_keeps_what_was_there_and_uninstall_puts_it_back(self):
        mine = {"model": "opus", "env": {"KEEP": "1", "DISABLE_AUTO_COMPACT": "0"},
                "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                    {"type": "command", "command": "python tools/scbot.py status"}]}]}}
        self.user.write_text(json.dumps({"model": "opus"}))
        self.project.write_text(json.dumps(mine))
        before_user, before_project = self.user.read_bytes(), self.project.read_bytes()
        self.assertEqual(self.cli("check", *self.where)[0], 1)
        self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
        backups = sorted(self.project.parent.glob("settings.json.scbot-backup-*"))
        self.assertTrue(backups)
        self.assertEqual(backups[0].read_bytes(), before_project)
        self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
        project = json.loads(self.project.read_text())
        self.assertEqual(project["model"], "opus")
        self.assertIs(project["autoCompactEnabled"], True)          # on here since T529
        self.assertEqual(project["env"]["KEEP"], "1")
        self.assertEqual(project["env"]["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"], "12")
        self.assertEqual(len(project["hooks"]["PreToolUse"]), 2)
        self.assertNotIn("_about", project)
        hook = project["hooks"]["PreToolUse"][1]["hooks"][0]
        self.assertTrue(Path(hook["command"]).is_absolute())
        self.assertTrue(Path(hook["args"][-1]).is_absolute())
        self.assertEqual(hook["args"][:4], ["-I", "-S", "-c", scbot.LAUNCHER])
        user = json.loads(self.user.read_text())
        self.assertEqual((user["autoCompactEnabled"], user["idleCompaction"]), (False, False))
        self.assertNotIn("hooks", user)
        self.assertTrue((self.root / ".claude/agents/scbot-worker.md").exists())
        code, out = self.cli("check", *self.where)
        self.assertEqual(code, 0, out)
        self.assertIn("SCBOT_FORK_MAX", out)
        self.assertEqual(self.cli("uninstall", *self.where)[0], 0)
        self.assertEqual(self.project.read_bytes(), before_project)
        self.assertEqual(self.user.read_bytes(), before_user)
        self.assertFalse((self.root / ".claude/agents/scbot-worker.md").exists())
        self.assertFalse((self.root / ".claude/scbot/bin/scbot.py").exists())

    def test_a_file_that_is_not_strict_json_is_refused_untouched(self):
        for text in ('{\n  // my notes\n  "model": "opus"\n}\n', '[]', '{"hooks": []}',
                     '{"a": 1,}'):
            self.project.write_text(text, encoding="utf-8")
            code, out = self.cli("install", "--scope", "project", *self.where)
            self.assertEqual(code, 1, text)
            self.assertIn("refused", out)
            self.assertEqual(self.project.read_text(encoding="utf-8"), text)
            self.assertFalse((self.root / ".claude/scbot/bin/scbot.py").exists())
            code, out = self.cli("uninstall", *self.where)
            self.assertEqual(self.project.read_text(encoding="utf-8"), text)

    def test_formatting_and_the_users_own_hooks_survive_and_an_untouched_file_is_left(self):
        original = ('﻿{\r\n    "model": "opus",\r\n    "statusLine": {"type": "command", '
                    '"command": "échø"},\r\n    "env": {},\r\n    "hooks": {"Stop": '
                    '[{"hooks": [{"type": "command", "command": "python tools/scbot.py status"}]}'
                    ']}\r\n}\r\n').encode("utf-8")
        user = b'{\r\n    "theme": "dark",\r\n    "hooks": {}\r\n}\r\n'
        self.project.write_bytes(original)
        self.user.write_bytes(user)
        self.cli("install", "--scope", "project", *self.where)
        self.cli("install", "--scope", "project", *self.where)
        merged = json.loads(self.project.read_text(encoding="utf-8-sig"))
        self.assertEqual(len(merged["hooks"]["PreToolUse"]), 1)
        self.assertIn("Stop", merged["hooks"])
        self.assertIn(b"\r\n    \"model\"", self.project.read_bytes())
        self.assertTrue(self.project.read_bytes().startswith(b"\xef\xbb\xbf"))
        self.assertEqual(self.cli("uninstall", *self.where)[0], 0)
        self.assertEqual(self.project.read_bytes(), original)
        self.assertEqual(self.user.read_bytes(), user)
        self.assertFalse(list(self.user.parent.glob("*scbot*")))

    def test_an_edit_after_the_install_is_kept_and_only_ours_comes_out(self):
        self.project.write_text(json.dumps({"autoCompactEnabled": True, "env": {"A": "1"}}))
        self.cli("install", "--scope", "project", *self.where)
        now = json.loads(self.project.read_text())
        now["permissions"] = {"allow": ["Bash(git status)"]}
        now["hooks"]["Stop"] = [{"hooks": [{"type": "command", "command": "echo mine"}]}]
        self.project.write_text(json.dumps(now, indent=2))
        self.assertEqual(self.cli("uninstall", "--scope", "project", *self.where)[0], 0)
        after = json.loads(self.project.read_text())
        self.assertEqual(after["permissions"], {"allow": ["Bash(git status)"]})
        self.assertIs(after["autoCompactEnabled"], True)
        self.assertNotIn("idleCompaction", after)
        self.assertEqual(after["env"], {"A": "1"})
        self.assertEqual(list(after["hooks"]), ["Stop"])

    def test_an_interrupted_install_is_undone_by_uninstall(self):
        original = json.dumps({"model": "opus"}).encode()
        self.project.write_bytes(original)
        self.user.mkdir()                                     # a folder where the file goes
        code, out = self.cli("install", "--scope", "all", *self.where)
        self.assertEqual(code, 1)
        self.assertEqual(self.project.read_bytes(), original)   # checked before any write
        self.user.rmdir()
        self.user.write_text("{}")
        real = scbot.write_bytes

        def fail_on_user(path, data):
            if Path(path) == self.user:
                return False
            return real(path, data)
        scbot.write_bytes = fail_on_user
        try:
            code, out = self.cli("install", "--scope", "all", *self.where)
        finally:
            scbot.write_bytes = real
        self.assertEqual(code, 1)
        self.assertIn("autoCompactEnabled", self.project.read_text())
        self.assertEqual(self.cli("uninstall", *self.where)[0], 0)
        self.assertEqual(self.project.read_bytes(), original)
        self.assertEqual(self.user.read_text(), "{}")

    def test_check_proves_the_interpreter_runs(self):
        self.cli("install", "--scope", "all", *self.where)
        self.assertEqual(self.cli("check", *self.where)[0], 0)
        settings = json.loads(self.project.read_text())
        for groups in settings["hooks"].values():
            for group in groups:
                for hook in group["hooks"]:
                    hook["command"] = str(self.root / "no-python.exe")
        self.project.write_text(json.dumps(settings))
        code, out = self.cli("check", *self.where)
        self.assertEqual(code, 1)
        self.assertIn("FAIL  the hooks' interpreter runs", out)
        self.assertEqual(self.cli("install", "--scope", "project", "--python",
                                  str(self.root / "no-python.exe"), *self.where)[0], 1)

    def old_install(self, record=True):
        """What the previous version of the script left: its hook form, its install record."""
        old = {"type": "command", "command": "python",
               "args": ["-S", "${CLAUDE_PROJECT_DIR}/.claude/scbot/bin/scbot.py", "hook"],
               "timeout": 10}
        mine = {"type": "command", "command": "python tools/scbot.py status"}
        settings = {"model": "opus", "autoCompactEnabled": False, "env": {
            "DISABLE_AUTO_COMPACT": "1", "KEEP": "1"}, "hooks": {
            "PreToolUse": [{"matcher": "*", "hooks": [old]}],
            "SessionEnd": [{"hooks": [old]}], "Stop": [{"hooks": [mine]}]}}
        self.project.write_text(json.dumps(settings, indent=2))
        (self.root / ".claude/scbot/bin").mkdir(parents=True, exist_ok=True)
        (self.root / ".claude/scbot/bin/scbot.py").write_text("# the old copy\n")
        if record:
            (self.root / ".claude/scbot/installed.json").write_text(json.dumps({
                str(self.project): {"keys": {"autoCompactEnabled": None},
                                    "env": {"DISABLE_AUTO_COMPACT": None}}}))

    def hooks_left(self):
        settings = json.loads(self.project.read_text())
        return [h for groups in settings.get("hooks", {}).values() for g in groups
                for h in g["hooks"]]

    def test_an_install_by_the_previous_version_is_replaced(self):
        for record in (True, False):
            self.old_install(record)
            code, out = self.cli("install", "--scope", "project", *self.where)
            self.assertEqual(code, 0, out)
            left = self.hooks_left()
            self.assertFalse(any("${CLAUDE_PROJECT_DIR}" in json.dumps(h) for h in left))
            self.assertEqual(sum(1 for h in left if scbot.HOOK_MARK in json.dumps(h)), 9)  # + PostCompact (T529)
            self.assertIn({"type": "command", "command": "python tools/scbot.py status"}, left)
            self.assertEqual(self.cli("uninstall", *self.where)[0], 0)
            after = json.loads(self.project.read_text())
            self.assertEqual(list(after["hooks"]), ["Stop"])
            self.assertEqual(after["env"]["KEEP"], "1")
            (self.root / ".claude/scbot/installed.json").unlink(missing_ok=True)

    def test_uninstall_removes_the_previous_versions_install(self):
        self.old_install()
        self.assertEqual(self.cli("uninstall", *self.where)[0], 0)
        after = json.loads(self.project.read_text())
        self.assertEqual(list(after["hooks"]), ["Stop"])
        self.assertNotIn("autoCompactEnabled", after)
        self.assertEqual(after["env"], {"KEEP": "1"})
        self.assertFalse((self.root / ".claude/scbot/bin/scbot.py").exists())

    def test_install_prints_any_path_on_any_console(self):
        root = Path(self.tmp.name) / "repo 漢 é"
        (root / ".claude").mkdir(parents=True)
        env = dict(self.env, SCBOT_ROOT=str(root), PYTHONIOENCODING="ascii")
        run = subprocess.run([sys.executable, str(SCRIPT), "install", "--scope", "project",
                              "--root", str(root), "--home", str(self.home)],
                             capture_output=True, env=env, timeout=120)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(scbot.HOOK_MARK, (root / ".claude/settings.json").read_text("utf-8"))

    def test_the_hooks_keep_the_fragments_timeout(self):
        self.cli("install", "--scope", "project", *self.where)
        fragment = json.loads((SCRIPT.parents[1] / "prompts/settings/"
                               "scbot.project-settings.json").read_text(encoding="utf-8"))
        for event, groups in json.loads(self.project.read_text())["hooks"].items():
            want = fragment["hooks"][event][0]["hooks"][0]["timeout"]
            self.assertEqual(groups[0]["hooks"][0]["timeout"], want, event)
            self.assertLessEqual(want, 10)

    def test_an_interpreter_that_is_not_python_3_is_refused(self):
        if WINDOWS:
            fake = self.root / "fake-python.cmd"
            fake.write_text("@echo off\r\nexit /b 0\r\n")
        else:
            fake = self.root / "fake-python"
            fake.write_text("#!/bin/sh\nexit 0\n")
            fake.chmod(0o755)
        code, out = self.cli("install", "--scope", "project", "--python", str(fake),
                             *self.where)
        self.assertEqual(code, 1)
        self.assertIn("does not run as Python 3", out)
        self.cli("install", "--scope", "project", *self.where)
        settings = json.loads(self.project.read_text())
        settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = str(fake)
        self.project.write_text(json.dumps(settings))
        code, out = self.cli("check", *self.where)
        self.assertIn("FAIL  the hooks' interpreter runs: %s" % fake, out)

    def test_check_runs_the_hook_command_as_written(self):
        self.cli("install", "--scope", "project", *self.where)
        settings = json.loads(self.project.read_text())
        hook = settings["hooks"]["PreToolUse"][0]["hooks"][0]
        hook["args"] = ["-I", "-S", "-c", "M='%s';import sys;sys.exit(3)" % scbot.HOOK_MARK,
                        hook["args"][-1]]
        self.project.write_text(json.dumps(settings))
        code, out = self.cli("check", "--root", str(self.root), "--home", str(self.home))
        self.assertEqual(code, 1)
        self.assertIn("PASS  the hooks' interpreter runs", out)
        self.assertIn("FAIL  the hook command, as written in the settings, runs and exits 0", out)

    def test_R16_check_fails_on_each_thing_that_stops_the_lead_compacting(self):
        self.cli("install", "--scope", "all", *self.where)
        code, out = self.cli("check", *self.where)
        self.assertNotIn("FAIL", "\n".join(l for l in out.splitlines() if "compact" in l.lower()
                                           or "PostCompact" in l), out)
        self.assertIn("PASS  project settings autoCompactEnabled = true", out)
        self.assertIn("PASS  project settings autoCompactWindow = 783000", out)
        self.assertIn("PASS  project settings env CLAUDE_CODE_AUTO_COMPACT_WINDOW = 783000", out)
        self.assertIn("PASS  project settings run the guard on PostCompact", out)
        self.assertIn("PASS  user settings autoCompactEnabled = false", out)
        local = self.root / ".claude/settings.local.json"
        user = json.loads(self.user.read_text())
        project = json.loads(self.project.read_text())
        cases = [
            (local, {"env": {"DISABLE_AUTO_COMPACT": "1"}}, "set DISABLE_AUTO_COMPACT=1"),
            (local, {"env": {"DISABLE_COMPACT": "yes"}}, "set DISABLE_COMPACT=yes"),
            (local, {"autoCompactEnabled": False}, "project local settings set "
                                                   "autoCompactEnabled false"),
            (local, {"idleCompaction": True}, "project local settings turn idleCompaction on"),
            (local, {"autoCompactWindow": 400000}, "the compaction window autoCompactWindow"),
            (local, {"autoCompactWindow": 749999}, "autoCompactWindow to 749999, under 750,000: "
                                                   "a lead would be compacted well before 75%"),
            (local, {"modelSettings": {FABLE: {"autoCompactWindow": 500000}}},
             "modelSettings.%s.autoCompactWindow" % FABLE),
            (local, {"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000"}},
             "env.CLAUDE_CODE_AUTO_COMPACT_WINDOW"),
            (self.user, dict(user, env={"DISABLE_AUTO_COMPACT": "1"}),
             "user settings set DISABLE_AUTO_COMPACT=1"),
            (self.user, dict(user, idleCompaction=True), "user settings turn idleCompaction on"),
            (self.project, dict(project, autoCompactEnabled=False),
             "FAIL  project settings autoCompactEnabled = true"),
            (self.project, dict(project, hooks=dict(project["hooks"], PreCompact=[
                dict(project["hooks"]["PreCompact"][0], matcher="auto")])),
             "for automatic compactions only (matcher auto)"),
            (self.project, dict(project, hooks={k: v for k, v in project["hooks"].items()
                                                if k != "PostCompact"}),
             "FAIL  project settings run the guard on PostCompact"),
        ]
        for path, obj, want in cases:
            before = path.read_bytes() if path.exists() else None
            path.write_text(json.dumps(obj))
            code, out = self.cli("check", *self.where)
            self.assertEqual(code, 1, want)
            self.assertIn(want, out)
            if before is None:
                path.unlink()
            else:
                path.write_bytes(before)
        self.assertEqual(self.cli("check", *self.where)[0], 0)
        local.write_text(json.dumps({"env": {"DISABLE_AUTO_COMPACT": "0"},
                                     "autoCompactWindow": 960000}))
        self.assertEqual(self.cli("check", *self.where)[0], 0)
        os.environ["DISABLE_AUTO_COMPACT"] = "1"                  # the shell's: a note only
        code, out = self.cli("check", *self.where)
        self.assertEqual(code, 0)
        self.assertIn("this shell's session was started before the switch", out)

    def test_R15_install_retires_what_an_earlier_install_set_and_uninstall_puts_all_back(self):
        # Today's installed pair (2026-12-04), as its record keeps it.
        before_user = b'{\n  "theme": "dark"\n}\n'
        self.user.write_bytes(before_user)
        backup = self.home / ".claude/settings.json.scbot-backup-20261128-114306"
        backup.write_bytes(before_user)
        old_user = {"theme": "dark", "autoCompactEnabled": False, "idleCompaction": False,
                    "env": {"DISABLE_AUTO_COMPACT": "1"}}
        old_project = {"autoCompactEnabled": False, "idleCompaction": False,
                       "env": {"DISABLE_AUTO_COMPACT": "1",
                               "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "12",
                               "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1"}}
        self.user.write_text(json.dumps(old_user, indent=2) + "\n")
        self.project.write_text(json.dumps(old_project, indent=2) + "\n")

        def memo(**names):
            return {n: {"had": False, "value": None, "set": v} for n, v in names.items()}
        record = {"version": 2, "targets": {
            str(self.project): {"keys": memo(autoCompactEnabled=False, idleCompaction=False),
                                "env": memo(DISABLE_AUTO_COMPACT="1",
                                            CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS="12",
                                            CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH="1"),
                                "existed": False, "byte_restore": True, "backup": "",
                                "before_sha": None, "state": "installed",
                                "after_sha": scbot.sha(self.project)},
            str(self.user): {"keys": memo(autoCompactEnabled=False, idleCompaction=False),
                             "env": memo(DISABLE_AUTO_COMPACT="1"), "existed": True,
                             "byte_restore": True, "backup": str(backup),
                             "before_sha": scbot.sha(backup), "state": "installed",
                             "after_sha": scbot.sha(self.user)}}}
        record_path = self.root / ".claude/scbot/installed.json"
        record_path.parent.mkdir(parents=True)
        record_path.write_text(json.dumps(record))
        code, out = self.cli("install", "--scope", "all", "--dry-run", *self.where)
        self.assertEqual(code, 0)
        retired = [l for l in out.splitlines() if l.startswith("retire:")]
        self.assertEqual(len(retired), 2, out)
        self.assertTrue(all("env DISABLE_AUTO_COMPACT: removed" in l for l in retired))
        self.assertIn('"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "783000"', out)
        self.assertIn('"autoCompactEnabled": true', out)
        self.assertIn("DISABLE_AUTO_COMPACT", json.dumps(json.loads(self.user.read_text())))
        self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
        user, project = json.loads(self.user.read_text()), json.loads(self.project.read_text())
        self.assertNotIn("env", user)                              # emptied by the retire step
        self.assertEqual(user["autoCompactEnabled"], False)
        self.assertNotIn("DISABLE_AUTO_COMPACT", project["env"])
        self.assertIs(project["autoCompactEnabled"], True)
        self.assertEqual(project["autoCompactWindow"], 783000)
        kept = json.loads(record_path.read_text())["targets"]
        self.assertNotIn("DISABLE_AUTO_COMPACT", kept[str(self.user)]["env"])
        self.assertNotIn("DISABLE_AUTO_COMPACT", kept[str(self.project)]["env"])
        code, out = self.cli("check", *self.where)
        self.assertNotIn("DISABLE", "\n".join(l for l in out.splitlines() if "FAIL" in l))
        user_bytes, project_bytes = self.user.read_bytes(), self.project.read_bytes()
        code, out = self.cli("install", "--scope", "all", *self.where)
        self.assertNotIn("retire:", out)
        self.assertEqual((self.user.read_bytes(), self.project.read_bytes()),
                         (user_bytes, project_bytes))
        self.assertEqual(self.cli("uninstall", "--scope", "all", *self.where)[0], 0)
        self.assertEqual(self.user.read_bytes(), before_user)
        self.assertFalse(self.project.exists())

    def test_R15_a_value_changed_by_hand_since_is_kept_and_dropped_from_the_record(self):
        obj = {"env": {"DISABLE_AUTO_COMPACT": "0", "OTHER": "x"}, "idleCompaction": False}
        memo = {"keys": {"idleCompaction": {"had": True, "value": True, "set": False}},
                "env": {"DISABLE_AUTO_COMPACT": {"had": False, "value": None, "set": "1"}}}
        lines = scbot.retire(obj, {"autoCompactEnabled": True}, memo)
        self.assertEqual(memo, {"keys": {}, "env": {}})
        self.assertEqual(obj, {"env": {"DISABLE_AUTO_COMPACT": "0", "OTHER": "x"},
                               "idleCompaction": True})
        self.assertIn("env DISABLE_AUTO_COMPACT: kept DISABLE_AUTO_COMPACT (changed since the "
                      "install)", lines)
        self.assertIn("idleCompaction: put back to true", lines)

    def test_R15_install_warns_when_a_switch_that_stops_compaction_stays_set(self):
        # Review T535 finding 5: install exited 0 without a word while a DISABLE_AUTO_COMPACT it
        # did not set (before the first install, no record, outside --scope) stayed in place.
        def warnings(out):
            return [l for l in out.splitlines() if l.startswith("warning: ")]
        self.project.write_text(json.dumps({"env": {"DISABLE_AUTO_COMPACT": "1"}}))
        code, out = self.cli("install", "--scope", "project", "--dry-run", *self.where)
        self.assertEqual(code, 0)
        found = warnings(out)
        self.assertEqual(len(found), 1, out)
        for words in (str(self.project), "DISABLE_AUTO_COMPACT=1", "no install record",
                      "No session compacts", "restart the session"):
            self.assertIn(words, found[0])
        self.assertEqual(self.cli("install", "--scope", "project", *self.where)[0], 0)
        # Installed, and the user's own value from before is still there: said at each install.
        code, out = self.cli("install", "--scope", "project", *self.where)
        found = warnings(out)
        self.assertEqual(len(found), 1, out)
        self.assertIn("there before the first install, or was set by hand", found[0])
        # The user file, outside --scope, holding the 2026-12-04 install's value.
        record_path = self.root / ".claude/scbot/installed.json"
        record = json.loads(record_path.read_text())
        record["targets"][str(self.user)] = {
            "keys": {}, "env": {"DISABLE_COMPACT": {"had": False, "value": None, "set": "1"}},
            "existed": False, "byte_restore": True, "backup": "", "before_sha": None,
            "state": "installed", "after_sha": ""}
        record_path.write_text(json.dumps(record))
        self.user.write_text(json.dumps({"env": {"DISABLE_COMPACT": "1"}}))
        project = json.loads(self.project.read_text())
        del project["env"]["DISABLE_AUTO_COMPACT"]
        self.project.write_text(json.dumps(project))
        code, out = self.cli("install", "--scope", "project", *self.where)
        found = warnings(out)
        self.assertEqual(len(found), 1, out)
        self.assertIn(str(self.user), found[0])
        self.assertIn("outside this install's --scope", found[0])
        # Retired by an install of both: no warning; a false value is none either.
        code, out = self.cli("install", "--scope", "all", *self.where)
        self.assertEqual(warnings(out), [], out)
        self.user.write_text(json.dumps({"env": {"DISABLE_AUTO_COMPACT": "0"}}))
        self.assertEqual(warnings(self.cli("install", "--scope", "all", *self.where)[1]), [])

    def test_R16_check_fails_on_the_pct_override_and_a_string_auto_compact_enabled(self):
        # Review T535 finding 6.
        self.cli("install", "--scope", "all", *self.where)
        self.assertEqual(self.cli("check", *self.where)[0], 0)
        local = self.root / ".claude/settings.local.json"
        user = json.loads(self.user.read_text())
        project = json.loads(self.project.read_text())
        cases = [
            (local, {"env": {"CLAUDE_AUTOCOMPACT_PCT_OVERRIDE": "50"}},
             "project local settings set CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=50"),
            (self.user, dict(user, env={"claude_autocompact_pct_override": "95"}),
             "user settings set claude_autocompact_pct_override=95"),
            (self.project, dict(project, env=dict(project["env"],
                                                  CLAUDE_AUTOCOMPACT_PCT_OVERRIDE="100")),
             "project settings set CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=100"),
            (local, {"autoCompactEnabled": "false"},
             'project local settings write autoCompactEnabled as the string "false"'),
            (self.user, dict(user, autoCompactEnabled="false"),
             'user settings write autoCompactEnabled as the string "false"'),
            (self.project, dict(project, autoCompactEnabled="true"),
             'project settings write autoCompactEnabled as the string "true"'),
        ]
        for path, obj, want in cases:
            before = path.read_bytes() if path.exists() else None
            path.write_text(json.dumps(obj))
            code, out = self.cli("check", *self.where)
            self.assertEqual(code, 1, want)
            self.assertIn("FAIL  " + want, out)
            if before is None:
                path.unlink()
            else:
                path.write_bytes(before)
        self.assertEqual(self.cli("check", *self.where)[0], 0)
        os.environ["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"] = "80"     # the shell's: a note only
        try:
            code, out = self.cli("check", *self.where)
        finally:
            del os.environ["CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"]
        self.assertEqual(code, 0)
        self.assertIn("this shell has CLAUDE_AUTOCOMPACT_PCT_OVERRIDE=80 set", out)

    def test_check_reports_the_dashboards_variable_in_a_settings_file(self):
        # T105: SCBOT_SESSION_KIND is the dashboard's, for its own session only.
        self.cli("install", "--scope", "all", *self.where)
        self.assertEqual(self.cli("check", *self.where)[0], 0)
        for name in ("SCBOT_SESSION_KIND", "scbot_session_kind"):    # Windows: any spelling
            (self.root / ".claude/settings.local.json").write_text(
                '{"env": {"%s": "dashboard"}}' % name)
            code, out = self.cli("check", *self.where)
            self.assertEqual(code, 1, name)
            self.assertIn("project local settings set SCBOT_SESSION_KIND", out)

    def test_sessions_past_their_line_are_listed_before_installing(self):
        folder = scbot.project_folder(self.root, self.home)
        folder.mkdir(parents=True)
        self.proj = folder
        self.transcript("hot", 915_000)
        self.transcript("hot", 820_000, OPUS, agent="q1")
        self.transcript("cool", 300_000)
        code, out = self.cli("install", "--scope", "project", *self.where)
        self.assertEqual(code, 1)
        self.assertIn("session hot at 92%", out)
        self.assertIn("agent-q1", out)
        self.assertNotIn("cool", out)
        self.assertFalse(self.project.exists())
        self.assertEqual(self.cli("install", "--scope", "project", "--yes", *self.where)[0], 0)

    def test_an_installed_hook_runs_and_a_removed_script_blocks_nothing(self):
        self.closing()                                  # R2: today's closing rule
        self.cli("install", "--scope", "project", *self.where)
        hook = json.loads(self.project.read_text())["hooks"]["PreToolUse"][0]["hooks"][0]
        self.transcript("s1", 910_000)
        payload = json.dumps({"hook_event_name": "PreToolUse", "session_id": "s1",
                              "tool_name": "Agent", "tool_input": {},
                              "transcript_path": str(self.proj / "s1.jsonl")}).encode()
        run = subprocess.run([hook["command"]] + hook["args"], input=payload,
                             capture_output=True, env=self.env)
        self.assertEqual(run.returncode, 0)
        self.assertIn(b'"deny"', run.stdout)
        (self.root / ".claude/scbot/bin/scbot.py").unlink()
        run = subprocess.run([hook["command"]] + hook["args"], input=payload,
                             capture_output=True, env=self.env)
        self.assertEqual((run.returncode, run.stdout), (0, b""))


# ============================================================================================
class CrewModels(Sandbox):
    """`check` holds the model: line of each sub-agent definition, the source and the installed
    copy, to CREW_ROLES (2026-11-29). Until then a definition could name one model and the
    guard's table another, and check passed."""

    def setUp(self):
        super().setUp()
        (self.home / ".claude").mkdir()
        (self.root / ".claude").mkdir()
        self.where = ["--root", str(self.root), "--home", str(self.home)]
        # A copy of the repo's sources, which install and check take as their own: the real
        # prompts/agents/ is never edited.
        self.src = Path(self.tmp.name) / "source"
        real = SCRIPT.parents[1]
        for pattern in ("tools/scbot.py", "prompts/agents/scbot-*.md", "prompts/settings/*.json"):
            for path in real.glob(pattern):
                copy = self.src / path.relative_to(real)
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(path.read_bytes())
        self.assertTrue(list((self.src / "prompts/agents").glob("scbot-*.md")))
        self.pristine = {p.name: p.read_bytes()
                         for p in (self.src / "prompts/agents").glob("scbot-*.md")}
        real_paths = scbot.install_paths

        def paths(args):
            root, home, _ = real_paths(args)
            return root, home, self.src
        scbot.install_paths = paths
        self.addCleanup(setattr, scbot, "install_paths", real_paths)

    def source(self, name):
        return self.src / "prompts/agents" / name

    # The tests that edit a definition's lines run once with each line ending, from the repo's
    # copies rewritten (sources_with), so that the checkout's own endings decide nothing: with
    # core.autocrlf a fresh checkout on Windows writes prompts/agents/*.md with CRLF, and until
    # T131 three of these tests looked for "\n" alone there and failed (seen 2026-11-30 on an
    # export of main; scbot.py itself reads CRLF: test_crlf_and_a_byte_order_mark_are_read).
    LINE_ENDS = ("\n", "\r\n")

    def sources_with(self, nl):
        """The copied definitions as the repo has them, every line ended with nl, and no other
        file in the folder (a subtest's added definitions go)."""
        folder = self.src / "prompts/agents"
        for path in folder.glob("*.md"):
            path.unlink()
        for name, data in self.pristine.items():
            text = data.decode("utf-8").replace("\r\n", "\n")
            self.write(folder / name, text.replace("\n", nl))
        self.assertEqual(sorted(p.name for p in folder.glob("*.md")), sorted(self.pristine))

    def installed(self, name):
        return self.root / ".claude/agents" / name

    # Bytes in and out, so that a file's line endings and byte order mark are the test's own
    # (read_text and write_text translate line endings on Windows).
    @staticmethod
    def read(path):
        return path.read_bytes().decode("utf-8")

    @staticmethod
    def write(path, text):
        path.write_bytes(text.encode("utf-8"))

    def set_model(self, path, model):
        self.write(path, re.sub(r"(?m)^model:[^\r\n]*", "model: " + model, self.read(path),
                                count=1))

    def check(self):
        code, out = self.cli("check", *self.where)
        return code, out, [x for x in out.splitlines() if "model of " in x]

    @staticmethod
    def passed(label, kind):
        return "PASS  model of %s/%s.md is %s, as CREW_ROLES gives type %s" % (
            label, kind, scbot.CREW_ROLES[kind][0], kind)

    def test_each_definition_names_its_roles_model_in_the_source_and_once_installed(self):
        code, out, lines = self.check()                     # nothing installed yet
        self.assertEqual(code, 1)
        self.assertEqual(lines, [self.passed("prompts/agents", k)
                                 for k in sorted(scbot.CREW_ROLES)])
        self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
        code, out, lines = self.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(lines, [self.passed(label, k) for k in sorted(scbot.CREW_ROLES)
                                 for label in ("prompts/agents", ".claude/agents")])

    def test_the_four_definitions_are_installed_checked_and_uninstalled(self):
        # T244: install, check and uninstall find the definitions by a glob. This pins that the
        # four types of 2026-12-04 all go through them, each held to its own model.
        models = {"scbot-architect": FABLE, "scbot-designer": OPUS, "scbot-reviewer": OPUS,
                  "scbot-worker": OPUS}
        kinds = sorted(models)
        self.assertEqual(sorted(p.stem for p in (self.src / "prompts/agents").glob("scbot-*.md")),
                         kinds)
        self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
        for kind in kinds:
            self.assertTrue(self.installed(kind + ".md").is_file(), kind)
        code, out, lines = self.check()
        self.assertEqual(code, 0, out)
        for kind in kinds:
            self.assertIn("PASS  sub-agent definition %s.md is installed and current" % kind, out)
            for label in ("prompts/agents", ".claude/agents"):
                self.assertIn("PASS  model of %s/%s.md is %s, as CREW_ROLES gives type %s"
                              % (label, kind, models[kind], kind), lines)
        self.assertEqual(self.cli("uninstall", "--scope", "all", *self.where)[0], 0)
        for kind in kinds:
            self.assertFalse(self.installed(kind + ".md").exists(), kind)
        self.assertFalse((self.root / ".claude/scbot/bin/scbot.py").exists())

    def test_the_repos_own_definitions_name_the_models_crew_roles_gives(self):
        # T1093: read straight from the repo's prompts/agents/, not the sandbox's copy, so a
        # role moved to another model in CREW_ROLES or in its definition alone fails here
        # even before an install (the user's words of 2026-12-21 and 2026-12-25: every role on
        # Opus 5.6 but the Architect, on Fable 5.2).
        real = SCRIPT.parents[1] / "prompts" / "agents"
        for kind, (model, alias) in sorted(scbot.CREW_ROLES.items()):
            with self.subTest(kind=kind):
                ok, said = scbot.model_line(real / (kind + ".md"), kind + ".md")
                self.assertTrue(ok, said)
                self.assertEqual(said, "model of %s.md is %s, as CREW_ROLES gives type %s"
                                 % (kind, model, kind))
        self.assertEqual(sorted(p.stem for p in real.glob("scbot-*.md")),
                         sorted(scbot.CREW_ROLES))

    def test_a_crew_type_with_no_definition_fails_check(self):
        # Review T245, finding F3: check walked the definition files it found, so a type of
        # CREW_ROLES whose file was missing from prompts/agents/ gave no line, and check passed.
        def has(kind):
            return "crew type %s has a sub-agent definition in prompts/agents/" % kind
        self.sources_with("\n")
        self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
        code, out, _ = self.check()
        self.assertEqual(code, 0, out)
        for kind in scbot.CREW_ROLES:
            self.assertIn("PASS  " + has(kind), out)
        for kind in sorted(scbot.CREW_ROLES):
            with self.subTest(kind=kind):
                self.sources_with("\n")
                self.cli("install", "--scope", "all", *self.where)
                self.source(kind + ".md").unlink()       # the installed copy is still there
                code, out, _ = self.check()
                self.assertEqual(code, 1, out)
                self.assertEqual([x for x in out.splitlines() if x.startswith("FAIL")],
                                 ["FAIL  " + has(kind)])
                for other in set(scbot.CREW_ROLES) - {kind}:
                    self.assertIn("PASS  " + has(other), out)
                self.installed(kind + ".md").unlink()    # and with no installed copy either
                code, out, _ = self.check()
                self.assertEqual(code, 1, out)
                self.assertIn("FAIL  " + has(kind), out)
        # The type is the definition's name: line, as for its model line: a file under another
        # name that names the type counts, and one that names another type does not.
        self.sources_with("\n")
        self.cli("install", "--scope", "all", *self.where)
        reviewer = self.read(self.source("scbot-reviewer.md"))
        self.source("scbot-reviewer.md").unlink()
        self.write(self.source("scbot-reviews.md"), reviewer)
        self.assertIn("PASS  " + has("scbot-reviewer"), self.check()[1])
        self.write(self.source("scbot-reviews.md"),
                   reviewer.replace("name: scbot-reviewer", "name: scbot-surveyor"))
        self.write(self.source("scbot-reviewer.md"),
                   reviewer.replace("name: scbot-reviewer", "name: scbot-auditor"))
        self.assertIn("FAIL  " + has("scbot-reviewer"), self.check()[1])

    def test_an_installed_copy_that_is_missing_fails_check(self):
        # F3's other half: a type whose source is there and whose installed copy is not fails
        # the line that compares the two, for each of the four types.
        for kind in sorted(scbot.CREW_ROLES):
            with self.subTest(kind=kind):
                self.sources_with("\n")
                self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
                self.installed(kind + ".md").unlink()
                code, out, lines = self.check()
                self.assertEqual(code, 1, out)
                self.assertEqual([x for x in out.splitlines() if x.startswith("FAIL")],
                                 ["FAIL  sub-agent definition %s.md is installed and current"
                                  % kind])
                self.assertIn(self.passed("prompts/agents", kind), lines)

    def test_an_installed_copy_on_another_model_fails_and_names_both_models(self):
        # Changed on purpose in T244: "another model" for the Architect was Opus from
        # 2026-12-04 (it was Fable while the Architect was held to Opus); in T1093: Fable from
        # 2026-12-21; and in T1181: Opus since 2026-12-25, the Architect being on Fable 5.2.
        self.cli("install", "--scope", "all", *self.where)
        self.set_model(self.installed("scbot-architect.md"), OPUS)
        code, out, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  model of .claude/agents/scbot-architect.md is %s, but CREW_ROLES "
                      "gives type scbot-architect %s" % (OPUS, FABLE), lines)
        self.assertIn(self.passed("prompts/agents", "scbot-architect"), lines)
        self.assertIn(self.passed(".claude/agents", "scbot-worker"), lines)

    def test_a_source_on_another_model_fails_and_names_both_models(self):
        self.cli("install", "--scope", "all", *self.where)
        self.set_model(self.source("scbot-worker.md"), "opus")
        code, out, lines = self.check()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  model of prompts/agents/scbot-worker.md is opus, but CREW_ROLES "
                      "gives type scbot-worker %s" % OPUS, lines)
        self.assertIn(self.passed(".claude/agents", "scbot-worker"), lines)

    def test_a_definition_and_its_copy_that_agree_on_another_model_fail_check(self):
        # The case the check was added for: copies current, settings right, model wrong.
        # Changed on purpose in T244 (the wrong model for the Architect was Opus from
        # 2026-12-04), in T1093 (every role on Opus 5.6 from 2026-12-21: Opus 5.5 is wrong) and
        # in T1181 (the Architect on Fable 5.2 since 2026-12-25: Opus is wrong for it again).
        for kind, wrong, right in (("scbot-architect", OPUS, FABLE),
                                   ("scbot-reviewer", OLD_OPUS, OPUS),
                                   ("scbot-designer", "claude-sonnet-5", OPUS)):
            with self.subTest(kind=kind):
                self.sources_with("\n")
                self.set_model(self.source(kind + ".md"), wrong)
                self.assertEqual(self.cli("install", "--scope", "all", *self.where)[0], 0)
                code, out, lines = self.check()
                self.assertEqual(code, 1)
                self.assertIn("PASS  sub-agent definition %s.md is installed and current" % kind,
                              out)
                failed = [x for x in out.splitlines() if x.startswith("FAIL")]
                self.assertEqual(failed, [
                    "FAIL  model of %s/%s.md is %s, but CREW_ROLES gives type %s %s"
                    % (label, kind, wrong, kind, right)
                    for label in ("prompts/agents", ".claude/agents")])

    def test_no_model_line_fails_and_a_line_of_the_description_is_not_one(self):
        for nl in self.LINE_ENDS:
            with self.subTest(line_ends=repr(nl)):
                self.sources_with(nl)
                path = self.source("scbot-worker.md")
                text = re.sub(r"(?m)^model:[^\r\n]*" + re.escape(nl), "", self.read(path))
                self.assertNotRegex(text, r"(?m)^model:")
                text = text.replace("description: >-" + nl,
                                    "description: >-%s  model: %s%s" % (nl, OPUS, nl), 1)
                self.assertIn("%s  model: %s%s" % (nl, OPUS, nl), text)
                self.write(path, text)
                code, out, lines = self.check()
                self.assertIn("FAIL  model of prompts/agents/scbot-worker.md: no model: line, and "
                              "CREW_ROLES gives type scbot-worker %s" % OPUS, lines)

    def test_crlf_and_a_byte_order_mark_are_read(self):
        self.cli("install", "--scope", "all", *self.where)
        for path, bom in ((self.installed("scbot-architect.md"), b""),
                          (self.installed("scbot-worker.md"), b"\xef\xbb\xbf"),
                          (self.source("scbot-worker.md"), b"")):
            data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            path.write_bytes(bom + data)
        code, out, lines = self.check()
        self.assertEqual(lines, [self.passed(label, k) for k in sorted(scbot.CREW_ROLES)
                                 for label in ("prompts/agents", ".claude/agents")])
        self.set_model(self.installed("scbot-worker.md"), FABLE)    # keeps the CRLF and the mark
        self.assertTrue(self.installed("scbot-worker.md").read_bytes().startswith(b"\xef\xbb\xbf"))
        code, out, lines = self.check()
        self.assertIn("FAIL  model of .claude/agents/scbot-worker.md is %s, but CREW_ROLES "
                      "gives type scbot-worker %s" % (FABLE, OPUS), lines)

    def test_the_type_is_the_name_line_and_one_crew_roles_lacks_fails(self):
        for nl in self.LINE_ENDS:
            with self.subTest(line_ends=repr(nl)):
                self.sources_with(nl)
                worker = self.read(self.source("scbot-worker.md"))
                self.assertIn("%sname: scbot-worker%s" % (nl, nl), worker)
                # A made-up type (until T244 the example was scbot-reviewer, a real type since
                # 2026-12-04).
                self.write(self.source("scbot-surveyor.md"),
                           worker.replace("name: scbot-worker", "name: scbot-surveyor"))
                self.write(self.source("scbot-other.md"), worker)              # names scbot-worker
                architect = self.read(self.source("scbot-architect.md"))       # no name: the file's
                self.assertIn("%sname: scbot-architect%s" % (nl, nl), architect)
                self.write(self.source("scbot-architect.md"),
                           re.sub(r"(?m)^name:[^\r\n]*" + re.escape(nl), "", architect))
                self.assertNotIn("name:", self.read(self.source("scbot-architect.md")))
                code, out, lines = self.check()
                self.assertIn("FAIL  model of prompts/agents/scbot-surveyor.md is %s, but "
                              "CREW_ROLES has no type scbot-surveyor" % OPUS, lines)
                self.assertIn("PASS  model of prompts/agents/scbot-other.md is %s, as CREW_ROLES "
                              "gives type scbot-worker" % OPUS, lines)
                self.assertIn(self.passed("prompts/agents", "scbot-architect"), lines)

    def test_several_model_lines_or_no_frontmatter_fail(self):
        for nl in self.LINE_ENDS:
            with self.subTest(line_ends=repr(nl)):
                self.sources_with(nl)
                path = self.source("scbot-worker.md")
                one = "model: %s%s" % (OPUS, nl)
                self.assertIn(nl + one, self.read(path))
                self.write(path, self.read(path).replace(one, one + "model: %s%s" % (FABLE, nl), 1))
                architect = self.source("scbot-architect.md")
                self.assertTrue(self.read(architect).startswith("---" + nl))
                self.write(architect, self.read(architect).split(nl, 1)[1])
                self.assertFalse(self.read(architect).startswith("---"))
                code, out, lines = self.check()
                self.assertEqual(code, 1)
                self.assertIn("FAIL  model of prompts/agents/scbot-worker.md: 2 model: lines "
                              "(%s, %s), and CREW_ROLES gives type scbot-worker %s"
                              % (OPUS, FABLE, OPUS), lines)
                self.assertIn("FAIL  model of prompts/agents/scbot-architect.md: the file does not "
                              "start with a --- line, so it has no frontmatter", lines)

    def test_frontmatter_values_lose_quotes_and_comments_and_stop_at_the_closing_line(self):
        path = self.src / "def.md"
        self.write(path, "---\nname: \"scbot-worker\"\nmodel: 'claude-opus-5-6' # the role's\n"
                         "effort: xhigh # high\nempty:\nnote: # only a comment\n"
                         "description: >-\n  model: indented\n---\nbody\nmodel: after\n")
        keys, problem = scbot.frontmatter(path)
        self.assertEqual((keys, problem), ({"name": ["scbot-worker"], "model": [OPUS],
                                            "effort": ["xhigh"], "empty": [""], "note": [""],
                                            "description": [">-"]}, ""))
        self.assertEqual(scbot.model_line(path, "def.md"), (
            True, "model of def.md is %s, as CREW_ROLES gives type scbot-worker" % OPUS))
        self.write(path, "---\rname: scbot-worker\rmodel: %s\r---\r" % OPUS)      # CR alone
        self.assertEqual(scbot.frontmatter(path),
                         ({"name": ["scbot-worker"], "model": [OPUS]}, ""))
        for data, said in ((b"---\nmodel: x\n", "has no closing --- line"),
                           (b"---\nmodel: \xff\n---\n", "is not UTF-8"),
                           (b"", "does not start with a --- line")):
            path.write_bytes(data)
            self.assertEqual(scbot.frontmatter(path)[0], None)
            self.assertIn(said, scbot.frontmatter(path)[1])
        self.assertIn("cannot be read", scbot.frontmatter(self.src / "missing.md")[1])
        self.write(path, "---\nname: scbot-worker\nmodel:\n---\n")
        self.assertEqual(scbot.model_line(path, "def.md"), (
            False, "model of def.md is empty, but CREW_ROLES gives type scbot-worker %s" % OPUS))


# ============================================================================================
def boundary(pre=897_412, post=16_298, trigger="auto", sidechain=False, uuid="b-1"):
    """A compaction's boundary entry, in the shape seen on this PC (plan T529, F12), with only
    the keys the guard reads."""
    meta = {"trigger": trigger, "preTokens": pre}
    if post is not None:
        meta["postTokens"] = post
    return json.dumps({"type": "system", "subtype": "compact_boundary", "isSidechain": sidechain,
                       "timestamp": "2026-12-09T14:14:07.000Z", "uuid": uuid,
                       "compactMetadata": meta})


SUMMARY = json.dumps({"type": "user", "isCompactSummary": True,
                      "message": {"content": "This session is being continued ..."}})


class Compact(Sandbox):
    """A lead that compacts (plan T529, G1): its mode, the meter across a compaction, the state
    notice, the ceiling, `status` and the start notice."""

    def write(self, sid, *lines):
        path = self.proj / ("%s.jsonl" % sid)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def test_R2_the_mode_comes_from_the_hook_s_environment(self):
        for value, compacts in (("", True), ("0", True), ("false", True), ("No", True),
                                ("OFF", True), ("1", False), ("true", False), ("yes", False)):
            for name in scbot.COMPACT_OFF:
                os.environ[name] = value
                self.assertEqual(scbot.compact_mode(), compacts, (name, value))
                self.assertEqual(scbot.compact_off_by(), "" if compacts else name)
                del os.environ[name]
        self.assertTrue(scbot.compact_mode())

    def test_R1_a_lead_that_compacts_is_never_pending_and_starts_crew_at_any_level(self):
        self.transcript("s1", pct(69))                       # under the hold, at 70 since Dec 9
        self.hook("SessionStart", source="startup")
        self.edit_session("s1", pending="2026-12-09 10:00:00", pending_pct=81.0)
        self.assertFalse(self.denied(self.tool("Agent", subagent_type="scbot-worker", prompt="p")))
        self.assertNotIn("pending", self.session())
        self.start("a1")
        self.stop("a1")
        self.assertFalse(self.denied(self.tool("SendMessage", to="a1", message="more")))
        prompt = self.context(self.hook("UserPromptSubmit", prompt="next"))
        self.assertNotIn("pending closing", prompt)
        self.assertEqual(self.session()["mode"], "compact")
        code, out = self.cli("status", "--session", "SCBOT")
        self.assertIn("SCBOT  s1  live  this session compacts", out)

    def test_R3_the_state_notice_at_60_and_65_once_each_per_compaction_cycle(self):
        # 75 and 80 until the user moved the compaction point from 90 to 75 (2026-12-09).
        self.hook("SessionStart", source="startup")
        self.transcript("s1", pct(59, 9_000))
        self.assertIsNone(self.tool("Read", file_path="x"))
        self.transcript("s1", pct(60))
        text = self.context(self.tool("Read", file_path="x"))
        self.assertIn(".claude/scbot/lead/SCBOT/STATE.md", text)
        self.assertIn("Session: s1 · written ", text)
        self.assertIn("compactions so far: 0", text)
        self.assertIn("Came back, not handled yet", text)
        self.assertIn("compacts this session at about 75% of its context, and from 70%", text)
        self.assertIsNone(self.tool("Read", file_path="y"))
        self.transcript("s1", pct(64))
        self.assertEqual(self.context(self.hook("UserPromptSubmit", prompt="hi")), "")
        self.transcript("s1", pct(65))
        self.assertIn("STATE.md", self.context(self.hook("UserPromptSubmit", prompt="hi")))
        self.assertIsNone(self.tool("Read", file_path="y"))
        self.edit_session("s1", compactions=[{"t": 1.0, "trigger": "auto", "pre": 750_000,
                                              "post": 16_000, "seen": ["PostCompact"]}])
        self.transcript("s1", pct(66))                       # a new cycle: said again, once
        text = self.context(self.tool("Read", file_path="z"))
        self.assertIn("compactions so far: 1", text)
        self.assertIsNone(self.tool("Read", file_path="z"))

    def test_R4_a_figure_from_before_the_newest_boundary_is_never_used(self):
        self.hook("SessionStart", source="startup")
        path = self.write("s1", entry(pct(90)), boundary(), SUMMARY)
        m = scbot.measure(str(path))
        self.assertEqual(m["tokens"], 16_298)
        self.assertEqual(m["model"], FABLE)
        self.assertEqual(m["boundary"]["pre"], 897_412)
        self.assertEqual(m["boundary"]["trigger"], "auto")
        self.assertEqual(scbot.last_usage(path, True), (16_298, FABLE))
        # The meter met a boundary nobody recorded (G2, R9). Nothing it would need read again
        # exists here, so crew starts stay open.
        self.assertFalse(self.denied(self.tool("Agent", subagent_type="scbot-worker", prompt="p")))
        self.assertEqual(self.session()["compactions"][0]["seen"], ["meter"])
        # The boundary is the file's last line, and the model comes from the record.
        path = self.write("s1", boundary(post=20_000))
        m = scbot.measure(str(path), fallback=FABLE)
        self.assertEqual((m["tokens"], m["window"]), (20_000, 1_000_000))
        # A reply after it is the reading again.
        path = self.write("s1", entry(pct(90)), boundary(), SUMMARY, entry(pct(3)))
        self.assertEqual(scbot.measure(str(path))["tokens"], pct(3))
        self.assertNotIn("boundary", scbot.measure(str(path)))
        # Two boundaries: the newest counts.
        path = self.write("s1", entry(pct(90)), boundary(post=11_000, uuid="b-1"), SUMMARY,
                          entry(pct(91)), boundary(post=22_000, uuid="b-2"), SUMMARY)
        self.assertEqual(scbot.measure(str(path))["boundary"]["uuid"], "b-2")
        self.assertEqual(scbot.measure(str(path))["tokens"], 22_000)

    def test_R4_no_post_tokens_is_no_figure_and_no_fault_until_the_next_reply(self):
        self.hook("SessionStart", source="startup")
        self.transcript("s1", pct(50))
        self.assertIsNone(self.tool("Read", file_path="x"))   # the first call: the grace marker
        self.shift += 3 * HOUR                                 # long past NO_REPLY_GRACE
        path = self.write("s1", entry(pct(96)), boundary(post=None), SUMMARY)
        m = scbot.measure(str(path))
        self.assertTrue(m["after_compaction"])
        self.assertNotIn("pct", m)
        result = self.tool("Read", file_path="x")
        self.assertFalse(self.denied(result))                  # not the 96% of before
        self.assertEqual(self.told_user(result), "")
        self.assertNotIn("fault", self.log())
        code, out = self.cli("status", "--session", "SCBOT")
        self.assertIn("not measured since its compaction", out)

    def test_R4_a_reply_after_the_boundary_with_no_usage_is_a_fault_not_the_boundary_s_figure(self):
        # Review T535 finding 1: replies in a format the guard cannot read, after a boundary,
        # were passed over and the reading stuck at postTokens (or at "no figure") for good.
        self.hook("SessionStart", source="startup")
        odd = json.dumps({"type": "assistant", "message": {"model": FABLE, "tokens": {"in": 5}}})
        zero = json.dumps({"type": "assistant", "message": {"model": FABLE, "usage": {
            "input_tokens": 0, "output_tokens": 0}}})
        bad = json.dumps({"type": "assistant", "message": {"model": FABLE, "usage": "many"}})
        result = json.dumps({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": "x"}]}})
        for post in (16_298, None):
            for reply in (odd, zero, bad):
                path = self.write("s1", entry(pct(60)), boundary(post=post), SUMMARY,
                                  *([reply, result] * 3))
                m = scbot.measure(str(path))
                self.assertEqual(m.get("fault"), "unreadable", (post, reply, m))
                self.assertIn("after the compaction", m["detail"])
                self.assertEqual(m["boundary"]["uuid"], "b-1")      # still recorded (R9)
                self.assertIsNone(scbot.last_usage(path, True))
        self.tool("Read", file_path="x")
        self.assertIn("no usage in a reply after the compaction", self.log())
        self.assertEqual(self.session()["compactions"][0]["seen"], ["meter"])
        # Not faults: a synthetic reply, a line still being written, another conversation's
        # reply, and an unreadable reply from before the boundary.
        synthetic = json.dumps({"type": "assistant", "message": {"model": "<synthetic>"}})
        side = json.dumps({"type": "assistant", "isSidechain": True, "message": {"model": FABLE}})
        for lines in ((synthetic,), ('{"type": "assistant", "message": {"mod',), (side,)):
            path = self.write("s1", entry(pct(60)), boundary(), SUMMARY, *lines)
            self.assertEqual(scbot.measure(str(path))["tokens"], 16_298, lines)
        path = self.write("s1", odd, boundary(), SUMMARY)
        self.assertEqual(scbot.measure(str(path))["tokens"], 16_298)
        # A readable reply after the unreadable one is the reading, as before the boundary.
        path = self.write("s1", entry(pct(60)), boundary(), SUMMARY, odd, entry(pct(4)))
        self.assertEqual(scbot.measure(str(path))["tokens"], pct(4))

    def test_R4_a_sub_agent_s_boundary_counts_only_for_that_sub_agent(self):
        path = self.write("s1", entry(pct(60)), boundary(sidechain=True), SUMMARY)
        self.assertEqual(scbot.measure(str(path))["tokens"], pct(60))
        agent = self.proj / "s1" / "subagents" / "agent-a1.jsonl"
        agent.parent.mkdir(parents=True)
        agent.write_text("\n".join((entry(pct(44), sidechain=True), boundary(sidechain=True),
                                    SUMMARY)) + "\n", encoding="utf-8")
        self.assertEqual(scbot.measure(str(self.proj / "s1.jsonl"), "a1")["tokens"], 16_298)

    def test_R6_at_80_reading_closes_and_the_user_is_told_once(self):
        # 95 until the user moved the compaction point from 90 to 75 (2026-12-09).
        self.hook("SessionStart", source="startup")
        self.transcript("s1", pct(80))
        result = self.tool("Read", file_path="dashboard/x.py")
        self.assertTrue(self.denied(result))
        self.assertIn("/compact", self.reason(result))
        self.assertIn("past 80%. The compaction that should have come at about 75% did not",
                      self.reason(result))
        self.assertIn("was not compacted at about 75%", self.told_user(result))
        self.assertIn("/compact", self.told_user(result))
        again = self.tool("Grep", pattern="x")
        self.assertTrue(self.denied(again))
        self.assertEqual(self.told_user(again), "")            # once per WARN_EVERY
        self.assertTrue(self.denied(self.tool("Agent", subagent_type="scbot-worker")))
        for name in ("Write", "Edit", "Bash", "AskUserQuestion"):
            self.assertFalse(self.denied(self.tool(name, file_path="n.md")), name)
        self.assertFalse(self.denied(self.tool(
            "Read", file_path=str(self.root / ".claude/scbot/lead/SCBOT/STATE.md"))))
        self.assertIn("/compact", self.context(self.hook("UserPromptSubmit", prompt="hi")))
        self.transcript("s1", pct(79))
        state = self.root / ".claude/scbot/lead/SCBOT/STATE.md"     # under the hold (G2, R5)
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text("# SCBOT state\n", encoding="utf-8")
        os.utime(state, (time.time() + 5, time.time() + 5))     # newer than the hold's moment
        self.assertFalse(self.denied(self.tool("Read", file_path="dashboard/x.py")))

    def test_R17_status_prints_the_mode_the_compactions_recover_and_the_state_file(self):
        self.transcript("s1", pct(20))
        self.closing()
        self.hook("SessionStart", source="startup")
        code, out = self.cli("status", "--session", "SCBOT")
        self.assertIn("this session cannot compact (DISABLE_AUTO_COMPACT set)", out)
        self.assertIn("compactions 0", out)
        self.assertIn("state file: none (.claude/scbot/lead/SCBOT/STATE.md)", out)
        del os.environ["DISABLE_AUTO_COMPACT"]
        self.hook("UserPromptSubmit", prompt="hi")
        self.edit_session("s1", compactions=[
            {"t": scbot.now(), "trigger": "manual", "pre": 513_526, "post": 16_298,
             "seen": ["PreCompact", "PostCompact", "SessionStart"]},
            {"t": scbot.now(), "trigger": "auto", "pre": 897_412, "post": 17_762,
             "seen": ["PostCompact", "meter"]}],
            recover={"t": scbot.now(), "need": ["SCBOT.md", ".claude/scbot/lead/SCBOT/STATE.md"]})
        state = self.root / ".claude/scbot/lead/SCBOT/STATE.md"
        state.parent.mkdir(parents=True)
        state.write_text("# SCBOT state\n", encoding="utf-8")
        os.utime(state, (time.time() - 600, time.time() - 600))
        code, out = self.cli("status", "--session", "SCBOT")
        self.assertIn("this session compacts", out)
        self.assertIn("compactions 2", out)
        self.assertIn("trigger manual  tokens 513,526 before, 16,298 after", out)
        self.assertIn("seen PostCompact, meter  missing: PreCompact, SessionStart", out)
        self.assertIn("recover: still to read SCBOT.md, .claude/scbot/lead/SCBOT/STATE.md", out)
        self.assertIn("state file: .claude/scbot/lead/SCBOT/STATE.md, written 10 min ago", out)
        self.assertIn("this session compacts", self.cli("crew", "--session", "SCBOT")[1])
        self.assertIn("this session compacts", self.cli("meter", "--session", "SCBOT")[1])

    def test_R13_status_shows_each_member_s_task_and_handoff_state(self):
        self.transcript("s1", pct(20))
        self.hook("SessionStart", source="startup")
        self.start("a1")
        scbot.update_meta("s1", "a1", lambda m: m.update(name="T530-worker", desc="the ore card"))
        self.start("a2")
        scbot.update_meta("s1", "a2", lambda m: m.update(desc="T531 review of T530"))
        self.start("a3")
        note = self.root / ".claude/scbot/notes/T530/HANDOFF.md"
        note.parent.mkdir(parents=True)
        note.write_text("# T530 handoff\nAgent: scbot-worker a1 · updated 2:31 PM\n"
                        "State: wrapping up\n\n## Asked\n", encoding="utf-8")
        self.assertEqual(scbot.member_task({"name": "x", "desc": "T12345 y"}), "T12345")
        self.assertEqual(scbot.member_task({"name": "T530-worker", "desc": "T531"}), "T530")
        code, out = self.cli("status", "--session", "SCBOT")
        self.assertIn("task T530  handoff .claude/scbot/notes/T530/HANDOFF.md: State: wrapping up",
                      out)
        self.assertIn("task T531  handoff .claude/scbot/notes/T531/HANDOFF.md (none yet)", out)
        self.assertIn("task -  handoff .claude/scbot/notes/agent-a3/HANDOFF.md (none yet)", out)

    def test_R20_the_start_notice_names_the_mode_in_the_prompts_words(self):
        text = self.context(self.hook("SessionStart", source="startup", model=FABLE))
        self.assertIn("this session compacts", text)
        self.assertNotIn("cannot compact", text)
        self.assertIn("at about 75% of its context (window 1,000,000 tokens)", text)
        self.assertIn("up to date at 60% and 65%, holds its reading and crew starts from 70%",
                      text)
        self.assertIn(".claude/scbot/lead/SCBOT/STATE.md", text)
        self.assertIn("header line `Session: s1 · written ", text)
        self.assertIn("closes only when the user says so", text)
        self.assertIn("At most %d sub-agents run at once" % DEFAULTS["SCBOT_CREW_MAX"], text)
        self.closing()
        os.environ["DISABLE_AUTO_COMPACT"], os.environ["DISABLE_COMPACT"] = "0", "true"
        text = self.context(self.hook("SessionStart", "s2", source="startup"))
        self.assertIn("this session cannot compact (DISABLE_COMPACT is set", text)
        self.assertIn("pending closing at %d%%" % LEAD, text)
        self.assertIn("capped at %d%%" % CREW, text)
        self.assertEqual(self.session("s2")["mode"], "closing")

    def test_R20_a_second_scbot_session_is_told_and_so_is_the_first_once(self):
        self.hook("SessionStart", source="startup")
        self.hook("UserPromptSubmit", prompt="@SCBOT.md")
        two = self.context(self.hook("SessionStart", "s2", source="startup"))
        self.assertNotIn("one SCBOT session at a time", two)    # its series waits for its prompt
        two = self.context(self.hook("UserPromptSubmit", "s2", prompt="@SCBOT.md"))
        self.assertIn("The user's rule is one SCBOT session at a time: tell the user", two)
        self.assertIn("SCBOT-2 is live in this repo beside SCBOT", two)
        first = self.context(self.hook("UserPromptSubmit", prompt="go on"))
        self.assertIn("one SCBOT session at a time", first)
        self.assertIn("SCBOT-2", first)
        self.assertNotIn("one SCBOT session", self.context(self.hook("UserPromptSubmit",
                                                                    prompt="and on")))
        self.assertFalse(self.denied(self.tool("Agent", "s2", subagent_type="scbot-worker")))
        os.environ["SCBOT_SESSION_KIND"] = "dashboard"            # the dashboard's: no warning
        try:
            dash = self.context(self.hook("SessionStart", "s3", source="startup"))
        finally:
            del os.environ["SCBOT_SESSION_KIND"]
        self.assertNotIn("one SCBOT session", dash)


class Recovery(Sandbox):
    """Compaction and recovery (plan T529, G2): the hold, PreCompact, the record of a
    compaction, the recovery text, the gate, a state file from an earlier session."""

    def state(self, text="# SCBOT state\nSession: s1\n", age=0, label="SCBOT"):
        path = self.root / ".claude/scbot/lead" / label / "STATE.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if age:
            os.utime(path, (time.time() - age, time.time() - age))
        return path

    def compacted(self, sid="s1", uuid="b-1", pre=897_412):
        """The transcript as it stands after a compaction: a reply, the boundary, the summary."""
        path = self.proj / ("%s.jsonl" % sid)
        path.write_text("\n".join((entry(pct(89)), boundary(pre=pre, uuid=uuid), SUMMARY)) + "\n",
                        encoding="utf-8")
        return path

    def task(self, tid, state="claimed", title="a task", **more):
        folder = self.root / ".claude/scbot/queue"
        folder.mkdir(parents=True, exist_ok=True)
        data = dict(id=tid, state=state, role="worker", owner="SCBOT", title=title, **more)
        (folder / ("%s.json" % tid)).write_text(json.dumps(data), encoding="utf-8")

    def read_x(self, sid="s1"):
        return self.tool("Read", sid, file_path="dashboard/x.py")

    def test_R5_the_hold_from_70_until_the_state_file_is_fresh(self):
        # 85 until the user moved the compaction point from 90 to 75 (2026-12-09).
        self.hook("SessionStart", source="startup")
        self.transcript("s1", pct(69))
        self.assertFalse(self.denied(self.read_x()))
        self.transcript("s1", pct(70))
        result = self.read_x()
        self.assertTrue(self.denied(result))
        self.assertIn(".claude/scbot/lead/SCBOT/STATE.md is missing", self.reason(result))
        self.assertIn("Write what changed, then carry on", self.reason(result))
        self.assertIn("`Session: s1 · written ", self.reason(result))
        for name, ti in (("Grep", {"pattern": "x"}), ("Agent", {"subagent_type": "scbot-worker"})):
            self.assertTrue(self.denied(self.tool(name, **ti)), name)
        state = str(self.root / ".claude/scbot/lead/SCBOT/STATE.md")
        for name, ti in (("Bash", {"command": "ls"}), ("AskUserQuestion", {}),
                         ("Read", {"file_path": state})):
            self.assertFalse(self.denied(self.tool(name, **ti)), name)
        self.state(text="")
        self.assertIn("is empty", self.reason(self.read_x()))
        path = self.state()
        self.assertFalse(self.denied(self.read_x()))
        os.utime(path, (time.time() - 60, time.time() - 60))
        self.start("a1")
        self.assertIn("older than the newest start, stop or report of a crew member",
                      self.reason(self.read_x()))
        self.state()
        self.assertFalse(self.denied(self.read_x()))
        os.utime(path, (time.time() - 60, time.time() - 60))
        self.hook("UserPromptSubmit", prompt="next")
        self.assertIn("older than the user's newest prompt", self.reason(self.read_x()))
        self.state()
        self.assertFalse(self.denied(self.read_x()))
        for event in (lambda: self.stop("a1"),
                      lambda: self.tool("SubagentHandback", agent="a1", message="done")):
            now = time.time() + self.shift                  # newer than every earlier event
            os.utime(path, (now, now))
            self.shift += 5
            event()
            self.assertIn("older than the newest start, stop or report of a crew member",
                          self.reason(self.read_x()))
            self.state()
        self.transcript("s1", pct(50))                       # under the line: the moment goes
        self.assertFalse(self.denied(self.read_x()))
        self.assertNotIn("hold_t", self.session())
        self.shift += 120
        self.transcript("s1", pct(71))
        self.assertIn("older than the moment this session reached 70%",
                      self.reason(self.read_x()))
        self.closing()                                       # no hold in closing mode
        self.assertFalse(self.denied(self.read_x()))

    def test_R5_a_write_of_the_state_file_is_open_and_one_that_does_not_land_lifts_it(self):
        self.hook("SessionStart", source="startup")
        self.transcript("s1", pct(73))
        self.assertTrue(self.denied(self.tool("Grep", pattern="x")))
        state = str(self.root / ".claude/scbot/lead/SCBOT/STATE.md")
        for name in ("Edit", "MultiEdit", "Write"):
            self.assertFalse(self.denied(self.tool(name, file_path=state)), name)
        result = self.tool("Grep", pattern="x")              # the write did not land
        self.assertFalse(self.denied(result))
        self.assertIn("hold is lifted", self.told_user(result))
        self.hook("UserPromptSubmit", prompt="next")         # a newer moment: held again
        self.assertTrue(self.denied(self.tool("Grep", pattern="x")))

    def test_R5_a_clock_that_steps_back_does_not_keep_the_hold_on(self):
        # Review T535 finding 2: moments taken while the clock ran an hour ahead held the
        # session after a fresh write of the state file, until the clock caught up.
        self.hook("SessionStart", source="startup")
        self.shift = HOUR                                     # the clock an hour ahead
        self.hook("UserPromptSubmit", prompt="next")          # prompt_t an hour ahead
        self.start("a1")                                      # crew.t an hour ahead
        self.transcript("s1", pct(71))
        self.assertTrue(self.denied(self.read_x()))           # hold_t an hour ahead
        self.shift = 0.0                                      # the clock steps back
        state = self.root / ".claude/scbot/lead/SCBOT/STATE.md"
        self.assertFalse(self.denied(self.tool("Write", file_path=str(state))))
        self.state()                                          # the write lands
        self.assertFalse(self.denied(self.read_x()))
        self.shift = 5.0                                      # and stays enough, later too
        result = self.read_x()
        self.assertFalse(self.denied(result))
        self.assertEqual(self.told_user(result), "")         # fresh, not the fail-open fault
        record = self.session()
        for key in ("hold_t", "prompt_t"):
            self.assertLessEqual(record[key], time.time() + 1, key)
        self.assertLessEqual(os.stat(scbot.session_dir("s1") / "crew.t").st_mtime,
                             time.time() + 1)
        self.assertIn("the clock stepped back", self.log())
        # A crew event after the write still holds it again, as before.
        self.state()
        self.shift = 10.0
        self.stop("a1")
        self.assertIn("older than the newest start, stop or report of a crew member",
                      self.reason(self.read_x()))
        # The reading alone is capped too: a moment ahead never names a time to come.
        self.shift = 20.0
        self.edit_session("s1", prompt_t=time.time() + HOUR)
        self.assertIn("older than the user's newest prompt",
                      scbot.state_stale(self.session()))
        self.assertLessEqual(scbot.newest_moment(self.session()), scbot.now())

    def test_R7_the_lead_s_compaction_writes_the_snapshot_and_keeps_the_state_file(self):
        self.transcript("s1", pct(89))
        self.hook("SessionStart", source="startup")
        self.start("a1")
        scbot.update_meta("s1", "a1", lambda m: m.update(name="T530-worker"))
        self.start("a2")
        scbot.update_meta("s1", "a2", lambda m: m.update(desc="T531 review"))
        self.stop("a2")
        self.task("T530", title="The ore card's best spots")
        self.task("T540", state="open", handover="left at close")
        self.task("T541", state="done")
        state = self.state(text="# SCBOT state\nSession: s1 · written x\n", age=300)
        result = self.hook("PreCompact", trigger="auto")
        self.assertNotIn("decision", result)
        text = result["_plain"]
        self.assertLess(len(text), 2000)
        for word in ("label SCBOT", "lead/SCBOT/STATE.md", "lead/SCBOT/SNAPSHOT.md",
                     "T530 a1 T530-worker", "in their own words", "waiting on the user"):
            self.assertIn(word, text)
        snap = state.with_name("SNAPSHOT.md")
        body = snap.read_text(encoding="utf-8")
        self.assertIn("# SCBOT snapshot (written by the guard at a compaction)", body)
        self.assertIn("trigger auto · context 890,000 of 1,000,000 (89.0%)", body)
        self.assertIn("State file: .claude/scbot/lead/SCBOT/STATE.md, written 5 min before", body)
        self.assertIn("| T530 | scbot-worker | a1 | T530-worker | running |", body)
        self.assertIn("| T531 | scbot-worker | a2 | T531 review | done ", body)
        self.assertIn("T530  claimed", body)
        self.assertIn("T540  handed-over", body)
        self.assertNotIn("T541", body)
        copies = list((state.parent / "history").glob("STATE-*.md"))
        self.assertEqual([c.read_bytes() for c in copies], [state.read_bytes()])
        self.hook("PreCompact", trigger="manual")            # the same bytes: kept once
        self.assertEqual(len(list((state.parent / "history").glob("STATE-*.md"))), 1)
        # Through the real script: plain text on stdout, not JSON.
        payload = json.dumps({"hook_event_name": "PreCompact", "session_id": "s1",
                              "trigger": "auto", "cwd": str(self.root),
                              "transcript_path": str(self.proj / "s1.jsonl")}).encode()
        code, out, _ = self.run_script([str(SCRIPT), "hook"], data=payload)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith(b"Instructions for this summary"), out[:80])
        # A fault here is logged, never printed.
        snap.unlink()
        snap.mkdir()
        result = self.hook("PreCompact", trigger="manual")
        self.assertNotIn("systemMessage", result)
        self.assertIn("(PreCompact, not said)", self.log())

    def test_R8_a_sub_agent_s_early_automatic_compaction_is_blocked_and_said_once(self):
        self.transcript("s1", pct(30))
        self.hook("SessionStart", source="startup")
        self.start("a1")
        path = self.transcript("s1", pct(30), agent="a1")
        first = self.hook("PreCompact", agent_id="a1", trigger="auto")
        self.assertEqual(first["decision"], "block")
        self.assertIn("python tools/scbot.py check", first["reason"])
        self.assertIn("sub-agent a1", self.told_user(first))
        again = self.hook("PreCompact", agent_id="a1", trigger="auto")
        self.assertEqual(again["decision"], "block")
        self.assertEqual(self.told_user(again), "")
        self.assertIn("blocked an automatic compaction of sub-agent a1", self.log())
        only_path = self.hook("PreCompact", transcript_path=str(path), trigger="auto")
        self.assertEqual(only_path["decision"], "block")
        self.assertIsNone(self.hook("PreCompact", agent_id="a1", trigger="manual"))
        self.transcript("s1", pct(59, 9_000), agent="a1")
        self.assertEqual(self.hook("PreCompact", agent_id="a1", trigger="auto")["decision"], "block")
        self.transcript("s1", pct(60), agent="a1")
        self.assertIsNone(self.hook("PreCompact", agent_id="a1", trigger="auto"))
        self.transcript("s1", None, agent="a1")
        self.assertIsNone(self.hook("PreCompact", agent_id="a1", trigger="auto"))
        # The lead's own at 30%: allowed, logged, and said once as early at its next call.
        self.assertNotIn("decision", self.hook("PreCompact", trigger="auto"))
        self.assertIn("came early", self.log())
        self.assertIn("under 65%: early. Claude Code should compact this session at about 75%",
                      self.context(self.tool("Read", file_path="x")))
        self.assertNotIn("early", self.context(self.tool("Read", file_path="y")))

    def test_R9_one_compaction_however_many_signals_report_it(self):
        self.transcript("s1", pct(89))
        self.hook("SessionStart", source="startup")
        self.hook("PreCompact", trigger="auto")
        path = self.compacted()
        self.edit_session("s1", hold_t=1.0)
        self.assertIsNone(self.hook("PostCompact", trigger="auto"))
        self.assertNotIn("hold_t", self.session())          # a compaction ends the hold's moment
        self.hook("SessionStart", source="compact")
        self.tool("Read", file_path="x")
        found = self.session()["compactions"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["seen"], ["PreCompact", "PostCompact", "SessionStart", "meter"])
        self.assertEqual((found[0]["trigger"], found[0]["pre"], found[0]["post"], found[0]["key"]),
                         ("auto", 897_412, 16_298, "b-1"))
        self.assertTrue(self.session()["recover"])
        self.edit_session("s1", recover=None)
        with open(path, "a", encoding="utf-8") as f:          # one only the meter sees
            f.write("\n".join((entry(pct(88)), boundary(pre=880_000, uuid="b-2"), SUMMARY)) + "\n")
        self.tool("Read", file_path="x")
        found = self.session()["compactions"]
        self.assertEqual([c["key"] for c in found], ["b-1", "b-2"])
        self.assertEqual((found[1]["seen"], found[1]["pre"]), (["meter"], 880_000))
        self.assertTrue(self.session()["recover"])
        self.transcript("s1", pct(20))                        # hooks that read no boundary
        self.hook("PostCompact", trigger="manual")
        self.hook("SessionStart", source="compact")
        found = self.session()["compactions"]
        self.assertEqual(len(found), 3)
        self.assertEqual((found[2]["seen"], found[2]["trigger"]),
                         (["PostCompact", "SessionStart"], "manual"))
        # A session from before this plan: the boundary already in its transcript is known.
        self.compacted("s9")
        self.hook("SessionStart", "s9", source="startup")
        record = self.session("s9")
        self.assertEqual((record["compactions"], record["known_boundary"]), ([], "b-1"))
        del record["compactions"], record["known_boundary"]
        self.session_file("s9").write_text(json.dumps(record), encoding="utf-8")
        self.tool("Read", "s9", file_path="x")
        record = self.session("s9")
        self.assertEqual((record["compactions"], record["known_boundary"]), ([], "b-1"))
        self.assertNotIn("recover", record)

    def test_R10_the_recovery_text_is_short_whatever_the_crew_and_the_queue(self):
        self.transcript("s1", pct(20))
        self.hook("SessionStart", source="startup")
        self.hook("UserPromptSubmit", prompt="@SCBOT.md")
        for n in range(40):
            bare = "a%02d" % n
            self.start(bare)
            scbot.update_meta("s1", bare, lambda m, n=n: m.update(
                name="T6%02d-worker-%s" % (n, "x" * 60), desc="y" * 200))
            if n % 2:
                self.stop(bare)
        for n in range(200):
            self.task("T7%03d" % n, title="z" * 300)
        running = self.running()
        self.compacted()
        result = self.hook("SessionStart", source="compact")
        text = self.context(result)
        self.assertLess(len(text), 6000)
        self.assertIn("compaction 1 of this session, at 897,412 tokens", text)
        self.assertIn("read SCBOT.md whole", text)
        self.assertIn("28 more: `python tools/scbot.py status --session SCBOT`", text)
        self.assertIn("188 more: `python tools/scbot.py queue list`", text)
        lines = text.splitlines()
        self.assertEqual(sum(1 for line in lines if line.startswith("T7")), 12)
        self.assertEqual(sum(1 for line in lines if line.startswith("| T6")), 12)
        self.assertEqual(self.told_user(result), "SCBOT compacted (the 1st time in this "
                         "session) at 897,412 tokens. State: .claude/scbot/lead/SCBOT/STATE.md")
        self.assertEqual(self.running(), running)            # the crew is left as it is

    def test_R10_what_each_kind_of_session_is_told_to_read(self):
        self.transcript("s1", pct(20))
        self.hook("SessionStart", source="startup")
        self.hook("UserPromptSubmit", prompt="@prompts/SCBOT-WORKER.md go")
        self.compacted()
        text = self.context(self.hook("SessionStart", source="compact"))
        self.assertIn("read prompts/SCBOT-WORKER.md whole; read SCBOT.md whole", text)
        os.environ["SCBOT_SESSION_KIND"] = "dashboard"
        try:
            self.transcript("s2", pct(20))
            self.hook("SessionStart", "s2", source="startup")
            self.hook("UserPromptSubmit", "s2", prompt="what is my fuel")
            self.compacted("s2")
            text = self.context(self.hook("SessionStart", "s2", source="compact"))
        finally:
            del os.environ["SCBOT_SESSION_KIND"]
        self.assertIn(".claude/scbot/lead/DASH/STATE.md", text)
        self.assertIn("play-notes.md", text)
        self.assertNotIn("SCBOT.md whole", text)
        self.assertEqual(self.session("s2")["recover"]["need"],        # R11: the state only
                         [".claude/scbot/lead/DASH/SNAPSHOT.md"])

    def test_R11_crew_starts_wait_for_the_two_reads_in_either_mode(self):
        (self.root / "SCBOT.md").write_text("the brief", encoding="utf-8")
        for closing in (False, True):
            sid, member = "c%d" % closing, "m%d" % closing
            if closing:
                self.closing()
            self.transcript(sid, pct(20))
            self.hook("SessionStart", sid, source="startup")
            self.hook("UserPromptSubmit", sid, prompt="@SCBOT.md")
            label = self.session(sid)["label"]
            state = self.state(label=label)
            self.start(member, sid)
            self.stop(member, sid)
            self.compacted(sid)
            self.hook("SessionStart", sid, source="compact")
            refused = self.tool("Agent", sid, subagent_type="scbot-worker")
            self.assertIn("SCBOT.md; .claude/scbot/lead/%s/STATE.md" % label, self.reason(refused))
            self.assertTrue(self.denied(self.tool("SendMessage", sid, to=member, message="x")))
            self.assertTrue(self.denied(self.tool("Workflow", sid)))
            self.assertFalse(self.denied(self.tool("Grep", sid, pattern="x")))
            self.tool("Read", sid, file_path=str(self.root / "SCBOT.md"), limit=10)
            self.tool("Read", sid, file_path=str(state))
            reason = self.reason(self.tool("Agent", sid, subagent_type="scbot-worker"))
            self.assertIn("with the Read tool: SCBOT.md (", reason)
            self.assertNotIn("STATE.md", reason)
            done = self.tool("Read", sid, file_path="SCBOT.md")
            self.assertIn("re-read done: crew starts are open", self.context(done))
            self.assertFalse(self.denied(self.tool("Agent", sid, subagent_type="scbot-worker")))
            self.assertNotIn("recover", self.session(sid))

    def test_R11_what_the_gate_needs_and_a_missing_file_is_never_needed(self):
        self.transcript("s1", pct(20))
        self.hook("SessionStart", source="startup")
        self.hook("UserPromptSubmit", prompt="@prompts/SCBOT-REVIEWER.md")
        self.assertEqual(self.session()["label"], "REVIEWER")   # a role session (T557)
        old = self.state(age=7200, label="REVIEWER")         # older than this session's start
        (self.root / "prompts").mkdir()
        (self.root / "prompts/SCBOT-REVIEWER.md").write_text("role", encoding="utf-8")
        (self.root / "SCBOT.md").write_text("the brief", encoding="utf-8")
        self.hook("PreCompact", trigger="manual")            # writes the snapshot
        self.compacted()
        self.hook("PostCompact", trigger="manual")
        self.assertEqual(self.session()["recover"]["need"], [
            "prompts/SCBOT-REVIEWER.md", "SCBOT.md", ".claude/scbot/lead/REVIEWER/SNAPSHOT.md"])
        self.tool("Read", file_path=str(old))                # the old state file does not count
        self.tool("Read", file_path="prompts/SCBOT-REVIEWER.md", offset=5)
        self.assertIn("prompts/SCBOT-REVIEWER.md",
                      self.reason(self.tool("Agent", subagent_type="scbot-worker")))
        self.tool("Read", file_path="prompts/SCBOT-REVIEWER.md")
        self.tool("Read", file_path=str(old.with_name("SNAPSHOT.md")), offset=3)
        self.assertEqual(self.session()["recover"]["need"], ["SCBOT.md"])
        (self.root / "SCBOT.md").unlink()                    # gone: never needed
        self.assertIn("re-read done", self.context(self.tool("Bash", command="ls")))

    def test_R12_a_state_file_left_by_an_earlier_session(self):
        self.transcript("s0", pct(20))
        self.hook("SessionStart", "s0", source="startup")
        state = self.state(text="# SCBOT state\nSession: s0 · written 2026-12-08 9:00 PM\n")
        code, out = self.cli("close", "--session", "s0", "--note", "bye")
        self.assertIn("state file kept as .claude/scbot/lead/SCBOT/history/STATE-", out)
        start = self.context(self.hook("SessionStart", "s1", source="startup"))
        self.assertNotIn("was written by", start)    # a new session's series waits for its prompt
        text = self.context(self.hook("UserPromptSubmit", "s1", prompt="@SCBOT.md"))
        self.assertIn("the state file .claude/scbot/lead/SCBOT/STATE.md was written by session "
                      "s0 (SCBOT, closed)", text)
        self.assertIn("read it before anything else", text)
        history = state.parent / "history"
        self.assertEqual(len(list(history.glob("STATE-*.md"))), 1)   # the same bytes: once
        self.state(text="# SCBOT state\nSession: s1 · written x\n")
        self.assertNotIn("was written by", self.context(self.hook("SessionStart", "s1",
                                                                   source="resume")))
        self.state(text="# notes\n", age=7200)
        self.assertIn("an earlier session (its second line names none)",
                      self.context(self.hook("SessionStart", "s1", source="resume")))
        self.assertEqual(len(list(history.glob("STATE-*.md"))), 2)


class Handoff(Sandbox):
    """The crew's handoff (plan T529, R13, R14): a member's task bound at its start, the notices
    that name its note and its queue command, and the check at its final report."""

    def setUp(self):
        super().setUp()
        self.transcript("s1", pct(20))
        self.hook("SessionStart", source="startup")

    def agent(self, tool_use_id, **tool_input):
        return self.hook("PreToolUse", tool_name="Agent", tool_input=tool_input,
                         tool_use_id=tool_use_id)

    def note(self, folder, age=0):
        path = self.root / ".claude/scbot/notes" / folder / "HANDOFF.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# handoff\nAgent: x\nState: working\n", encoding="utf-8")
        t = time.time() + self.shift - age                  # on the guard's clock
        os.utime(path, (t, t))
        return path

    def test_R13_a_member_s_name_and_task_are_bound_at_its_start(self):
        self.agent(subagent_type="scbot-worker", name="T530-worker",
                  description="the ore card", tool_use_id="u1")
        self.start("a1")
        meta = scbot.member_meta("s1", "a1")
        self.assertEqual((meta["name"], meta["desc"], scbot.member_task(meta)),
                         ("T530-worker", "the ore card", "T530"))
        self.agent(subagent_type="scbot-worker", name="T531-worker", tool_use_id="u2")
        self.agent(subagent_type="scbot-worker", name="T532-worker", tool_use_id="u3")
        self.start("a2")                                    # two waiting: which is not known
        self.assertNotIn("name", scbot.member_meta("s1", "a2"))
        self.agent(subagent_type="scbot-reviewer", name="T533-reviewer", tool_use_id="u4")
        self.start("a3", kind="scbot-reviewer")             # the only one of its type
        self.assertEqual(scbot.member_meta("s1", "a3")["name"], "T533-reviewer")
        self.hook("PostToolUse", tool_name="Agent", tool_use_id="u2", tool_input={},
                  tool_response={})                         # its PostToolUse: the kept start goes
        self.start("a4")
        self.assertEqual(scbot.member_meta("s1", "a4")["name"], "T532-worker")
        self.hook("SubagentStart", agent_id="a5", agent_type="scbot-architect",
                  name="T534-architect")                    # the input's own name wins
        self.assertEqual(scbot.member_task(scbot.member_meta("s1", "a5")), "T534")
        self.assertIn("SubagentStart carried a name", self.log())
        brief = self.root / ".claude/scbot/queue/T530.brief.md"
        brief.parent.mkdir(parents=True, exist_ok=True)
        brief.write_text("brief", encoding="utf-8")
        self.assertIn("task T530  brief .claude/scbot/queue/T530.brief.md  handoff",
                      self.cli("status", "--session", "SCBOT")[1])

    def test_R14_the_notices_name_the_handoff_note_and_the_queue_command(self):
        self.agent(subagent_type="scbot-worker", name="T530-worker", tool_use_id="u1")
        text = self.context(self.start("a1b2c3d4"))
        self.assertIn("Your handoff note: .claude/scbot/notes/T530/HANDOFF.md; a status line: "
                      "`python tools/scbot.py queue note T530 --session worker-a1b2c3 "
                      "\"<text>\"`", text)
        self.assertIn("`Agent:` line and a `State:` line, with the headings Asked; Done; Files "
                      "touched; Tests; Left; Next step; Questions; Tried, did not work", text)
        text = self.context(self.start("b2", kind="scbot-reviewer"))
        self.assertIn("HANDOFF.md in your task's notes folder, or .claude/scbot/notes/agent-b2/",
                      text)
        self.assertIn("queue note <task id> --session reviewer-b2 ", text)
        for percent, read in ((26, self.context), (41, self.context), (46, self.reason)):
            self.transcript("s1", pct(percent), agent="a1b2c3d4")
            result = self.tool("Grep", agent="a1b2c3d4", pattern="x")
            self.assertIn(".claude/scbot/notes/T530/HANDOFF.md", read(result), percent)

    def test_R14_a_final_report_is_sent_back_once_when_no_handoff_note_is_found(self):
        self.handoff_check()
        self.start("a1")
        result = self.tool("SubagentHandback", agent="a1", message="my report")
        self.assertIn("Write or refresh it first: .claude/scbot/notes/agent-a1/HANDOFF.md",
                      self.reason(result))
        self.assertIn("Asked; Done; Files touched", self.reason(result))
        report = self.root / ".claude/scbot/reports/SCBOT/a1.md"
        self.assertEqual(report.read_text(encoding="utf-8"), "my report")   # saved either way
        self.assertIsNone(self.tool("SubagentHandback", agent="a1", message="again"))  # once
        self.shift += 5
        self.start("a1")                                    # a new run: sent back again
        self.assertTrue(self.denied(self.tool("SubagentHandback", agent="a1", message="x")))
        self.note("agent-a1", age=3600)                     # older than its first start
        self.shift += 5
        self.start("a1")
        self.assertTrue(self.denied(self.tool("SubagentHandback", agent="a1", message="x")))
        self.note("agent-a1")                               # its own folder, fresh: counts
        self.shift += 5
        self.start("a1")
        self.assertIsNone(self.tool("SubagentHandback", agent="a1", message="x"))
        # In its task's folder, or among the files it wrote itself.
        self.agent(subagent_type="scbot-worker", name="T540-worker", tool_use_id="u1")
        self.start("a2")
        self.note("T540")
        self.assertIsNone(self.tool("SubagentHandback", agent="a2", message="x"))
        self.start("a3")
        elsewhere = self.note("T541/guard")
        self.tool("Write", agent="a3", file_path=str(elsewhere))
        self.assertIsNone(self.tool("SubagentHandback", agent="a3", message="x"))
        # Without the hand-back tool: the stop is sent back once, the report saved.
        self.start("a4")
        result = self.stop("a4", message="final words")
        self.assertEqual(result["decision"], "block")
        self.assertIn("agent-a4/HANDOFF.md", result["reason"])
        self.assertEqual((self.root / ".claude/scbot/reports/SCBOT/a4.md").read_text(
            encoding="utf-8"), "final words")
        self.assertIsNone(self.stop("a4", message="final words"))
        # Not a crew role: no check.
        self.start("a5", kind="general-purpose")
        self.assertIsNone(self.tool("SubagentHandback", agent="a5", agent_type="general-purpose",
                                    message="x"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
