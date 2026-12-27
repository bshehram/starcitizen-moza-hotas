"""Was the target of a guild's kill job ever made (task T1138), and were a generator job's generators (T1186)?

On Dec 23, 2026 the server never made the last target of a Clear the Board; the user flew there twice, lost 35 minutes and a
ship, and nothing on any screen said so [told]. The log had it. A target is a *step* of the job, an objective of its own,
"Neutralize <name>", in the lines of that day and the one before [seen: 18 targets of 16 jobs, build 13468618]:

- **It is made hidden.** `ObjectiveUpserted ... created 1 - flags=Hidden|HiddenInUI|ShowInLog|` comes when the server makes the target.
  Where a computer names the target, the job goes into a new phase, a second push with the flag `OverallPhase`, and the notice
  "<name> Located at <site>" (or "Go to <site>") comes in the same hundredth of a second; the step 0.6 to 1.5 s later, 5 of 5. Where the
  accept names it, 0.3 s to 7 minutes later: there the step's absence says nothing before the user is at the site.
- **It is shown on arrival.** With the notice that the place is reached, "Objective Complete: ...", comes the step without
  `Hidden`, and "New Objective: Neutralize <name>": 0 to 0.7 s later, 13 of 13 targets reached.

The one that was never made had neither, through two arrivals. So two answers, each gone the moment the step comes:

- `soft`: a computer named the target SOFT_S ago and no step was made;
- `firm`: it named it NEVER_S ago (SHIP_S for a target in a ship), or the user reached its site FIRM_S ago, and there is no step.

NEVER_S came on Dec 26, 2026: the evening before, a Chase Down's target was not made, the soft word stood from 15 s on, and the user flew
there twice and looked for 20 minutes [seen]. Of nine targets a computer named, seven were made, six within 1.5 s and one, in a ship,
after 34 s; the other two never, in 35 and 41 minutes [seen: Dec 22 to 25]. So a minute of silence is the answer, before the flight.
SHIP_S came the same evening: a target in a ship was made 55 s after the computer, five seconds short of a false "never". The phase the
job goes into says which kind it is: a Chase Down's record has two, one with the man on the ground and one with him in a ship [game], under
the ids the log prints. On the ground the step came within 1.5 s, 8 of 11, and never in the other 3; in a ship after 34 and 55 s, 2 of 2
[seen: Dec 22 to 26].

**What the log cannot settle has no answer:** a step that was made and is not shown (never seen; the target is there); "Go to ..." in
a job whose record says a computer must find the target, for that may be the computer's own site; a target named in a log
before this one (a job kept through a crash), for its step may have been made there; a server left while the time ran.

**A generator job** (T1186). On Dec 26, 2026 a Generator Strike's one generator was never made; the user lost a shield to the turrets,
looked for it on foot for ten minutes and died [seen]. Each generator has two objectives of its own, `ObjectiveUpserted ... created 1` twice
in the same hundredth of a second, one `Hidden|SilentUpdates|` (as the job's own can be) and one
`SilentUpdates|DisplayMarkerDistance|AutoAddNewPlayers|`, and only a generator's has that second flag [seen: 8 jobs, Dec 22 to 26, builds
13468618 and 13486822]. In seven of the eight they came 0.5 to 0.7 s after the job's own steps, all of them within 1.4 s: three times right after the
accept, four times as the site loaded; the four sites that were reached had them 44 s to 73 minutes before. The eighth had its own steps 0.2 s
after the arrival and no generator's, then or in the ten minutes after. So one answer, `firm`, FIRM_S after "Go to <site>" is done; before that
their absence says nothing. A generator that was made and is a wreck by the time the user is there (Dec 22 and 23) has its step: no answer.

`Targets` or `Generators` follows one contract and is fed by the state (`c["_kill"]`), in the log's own times. They read no clock:
`missing(now)` and `due(now)` are asked by `guildjobs.block`.
"""
import re

SOFT_S = 15.0        # after a computer named it: the steps came in 0.6 to 1.5 s [seen: 5 of 5, Dec 22 and 23, 2026]
NEVER_S = 60.0       # ... and with none by now it was never made: on the ground the latest came after 1.5 s [seen: 8 made, 3 never, Dec 22 to 26, 2026]
SHIP_S = 180.0       # ... the same for a target in a ship: they came after 34 and 55 s [seen: 2 of 2, Dec 24 and 26, 2026]
KINDS = {"phase_a17dc94b-": "ship", "phase_245bbb0e-": "foot"}      # a Chase Down's two phases after its computer: the target in a ship, one in ten,
                     # or on foot at the site [game, 5.0.205.51942; seen in the log]
FIRM_S = 10.0        # after its site was reached: they came in 0 to 0.7 s [seen: 13 of 13, the same days]; a generator's before it, and at most
                     # 0.7 s after the job's own steps, which in the job without one came 0.2 s after it [seen: 7 of 7, Dec 22 to 26, 2026]
PHASE_S = 1.0        # a place named this soon after a new phase was named by the computer: 0.01 s at most [seen: 5 of 5]
KEPT_S = 5.0         # a job announced this soon after the user came into the world was taken before: 0.5 s [seen: 2 of 2, Dec 9 and 10,
                     # 2026]; the soonest one taken by hand came after 30 s [seen: 157 logs]
MAX_TARGETS = 8      # remembered per contract; the most seen is 2
MAX_IDS = 256        # objectives' ids remembered per contract; the most seen is 16

RECORD_RE = re.compile(r"CB_MG_[A-Z]_[A-Za-z]+_([A-Za-z_-]*KillHVT[A-Za-z_]*)_[A-Z]{1,2}")     # the 16 records [game, 5.0.205.33738]
GENERATORS_RE = re.compile(r"CB_MG_[A-Z]_[A-Za-z]+_Sabotage_Generators_Single_[A-Z]{1,2}")     # the 3 records of one template [game, 5.0.205.51942]
LOCATED_RE = re.compile(r"(.{1,80}?) located at .", re.I)      # "Clement Glidewell Located at Moraine Farm of Dedication"
KILL_RE = re.compile(r"neutralize (.{1,80})", re.I)
GO_TO = "go to "
ONE_COMPUTER = "Locate-KillHVT"      # one computer, then the target: after its phase "Go to ..." is the target's site [seen: Track Down]
PHASE, HIDDEN, LOGGED = "OverallPhase", "Hidden", "ShowInLog"
MARKED = "DisplayMarkerDistance"     # on a generator's own objective, and on no other of its job
ACTIVE, COMPLETE = "active", "complete"


def of(record, kept=False):
    """A `Targets` for a contract's record name, or None where it is no guild job with a target to kill. `kept`: the job was
    taken in another log."""
    m = RECORD_RE.fullmatch(record or "")
    return Targets(m.group(1), kept) if m else None


def generators_of(record, kept=False):
    """A `Generators` for a contract's record name, or None where it is no guild job to destroy generators."""
    return Generators(kept) if GENERATORS_RE.fullmatch(record or "") else None


class Target:
    """One place where a target is said to be. `ids`: its objective's, a new one after each respawn. `asked`: when a computer named it,
    in this log. `never`: how long after that its step may still come. `at`: when the user reached it. `step`: the id of its kill step, once
    there is one. `here`: was it named in this log?"""
    __slots__ = ("ids", "text", "name", "asked", "never", "at", "step", "here")

    def __init__(self, text, name, asked, here, never=NEVER_S):
        self.ids, self.text, self.name, self.asked, self.here, self.never = set(), text, name, asked, here, never
        self.at = self.step = None


class Targets:
    __slots__ = ("shape", "kept", "rows", "steps", "hidden", "others", "phase", "kind")

    def __init__(self, shape, kept=False):
        self.shape, self.kept, self.rows = shape, kept, []
        self.steps = {}              # each kill step's id: is it shown?
        self.hidden = set()          # those that were made hidden, as no other objective is [seen]: they are steps whatever their words
        self.others = set()          # objectives a notice gave other words: a computer's is pushed as a shown step is
        self.phase = None            # when the job last went into a new phase, in this log
        self.kind = None             # what that phase says of the target: "ship", "foot", or None where its id says nothing

    # ---------------------------------------------------------------- what the log says

    def pushed(self, objective_id, flags, created, done, t):
        """An `ObjectiveUpserted` line; `done`: it says completed."""
        if PHASE in flags:
            if created and not done:
                self.phase, self.kind = t, KINDS.get((objective_id or "")[:15])
        elif done:
            if self._row_of(objective_id):
                self._step(objective_id, True)
            elif self.steps.pop(objective_id, None) is not None:
                self.others.add(objective_id)            # over, and nobody knows whose: it speaks for no other target
        elif LOGGED in flags and objective_id not in self.others and (objective_id in self.steps or len(self.steps) < MAX_IDS):
            if HIDDEN in flags:
                self.hidden.add(objective_id)
            self._step(objective_id, HIDDEN not in flags)

    def told(self, state, text, objective_id, t):
        """An objective's notice: `state` as the contract keeps it (active, complete, failed, withdrawn)."""
        text, objective_id = text.strip(), objective_id or None
        kill = KILL_RE.fullmatch(text)
        if kill or objective_id in self.hidden:
            if state in (ACTIVE, COMPLETE) and objective_id and (objective_id in self.steps or len(self.steps) < MAX_IDS):
                self._step(objective_id, True, kill and kill.group(1))
            return
        located = LOCATED_RE.match(text)
        if not located and not self._goes_to_target(text):
            if len(self.others) < MAX_IDS:
                self.others.add(objective_id)
            self.steps.pop(objective_id, None)
            row = self._row_of(objective_id)
            if row:
                row.step = None
            return
        row = next((r for r in self.rows if objective_id in r.ids or r.text == text), None)
        if state not in (ACTIVE, COMPLETE):              # someone else did it, or the game took it back
            if row:
                self.rows.remove(row)
                self.steps.pop(row.step, None)
            return
        if row is None:
            named = state == ACTIVE and self.phase is not None and 0 <= t - self.phase <= PHASE_S
            row = Target(text, located and located.group(1), t if named else None, named or not (self.kept or located), SHIP_S if self.kind == "ship" else NEVER_S)
            self.rows.append(row)
            del self.rows[:-MAX_TARGETS]
        if objective_id and len(row.ids) < MAX_IDS:
            row.ids.add(objective_id)
        if state == ACTIVE:
            if row.at is not None and t < row.at + FIRM_S:
                row.at = None                            # to be reached again, before its time was up
        elif row.at is None:
            row.at = t
            if row.step is None:                         # its step can be shown a few ms before this [seen: Dec 23, 5:20 PM]
                row.step = next((i for i, shown in self.steps.items() if shown and not self._row_of(i)), None)

    def cut(self, t):
        """The user left the server at `t`: what was still being waited for would have come from there."""
        for r in self.rows:
            if r.at is not None and t < r.at + FIRM_S:
                r.at = None
            if r.asked is not None and t < r.asked + r.never:
                r.asked = None

    def _goes_to_target(self, text):
        if not text.casefold().startswith(GO_TO):
            return False
        return "Locate" not in self.shape or (self.shape == ONE_COMPUTER and self.phase is not None)

    def _row_of(self, step):
        return next((r for r in self.rows if step is not None and r.step == step), None)

    def _step(self, step, shown, name=None):
        """A kill step was made or shown: whose? The one of its name; else the one it already is of; else a shown one is of the
        site reached last, or of the only target there is, and a hidden one of the target a computer named last."""
        self.steps[step] = shown = shown or self.steps.get(step, False)
        row = self._row_of(step)
        named = next((r for r in self.rows if r.name and r.name.casefold() == name.casefold()), None) if name else None
        if named is not None and named is not row:
            if row:
                row.step = None
            row = named
        if row is None:
            free = [r for r in self.rows if r.step is None]
            if shown:
                there = [r for r in free if r.at is not None]
                row = max(there, key=lambda r: r.at) if there else free[0] if len(self.rows) == 1 and free else None
            else:
                row = next((r for r in reversed(free) if r.asked is not None), None)
        if row is not None:
            row.step = step

    # ---------------------------------------------------------------- what follows from it

    def missing(self, now):
        """("firm" or "soft", the target's name or None) of a target that was not made, at `now`; None with none, or where the log
        does not settle it. A step nobody owns yet may be the one of a target whose site was not reached."""
        waiting, soft = [r for r in self.rows if r.step is None], None
        spare = sum(1 for i in self.steps if not self._row_of(i))
        for r in waiting:
            if not r.here:
                continue
            if r.at is not None and now >= r.at + FIRM_S:
                if spare <= sum(1 for o in waiting if o.at is None):
                    return "firm", r.name
            elif r.asked is not None and now >= r.asked + SOFT_S and not spare:
                if now >= r.asked + r.never:
                    return "firm", r.name
                soft = "soft", r.name
        return soft

    def due(self, now):
        """When `missing` may next answer something else with no new line in the log, or None."""
        ends = [x for r in self.rows if r.step is None and r.here
                for x in (r.at is not None and r.at + FIRM_S, r.asked is not None and r.asked + SOFT_S,
                          r.asked is not None and r.asked + r.never) if x and x > now]
        return min(ends, default=None)


class Generators:
    """A job to destroy the generators of one site (T1186). `kept`: taken in another log, where they may have been made. `made`: a step of one was
    seen, in this log. `at`: when the user reached the site."""
    __slots__ = ("kept", "made", "at")

    def __init__(self, kept=False):
        self.kept, self.made, self.at = kept, False, None

    def pushed(self, objective_id, flags, created, done, t):
        """An `ObjectiveUpserted` line. Any word of a generator's step will do, for one made before a respawn is not made again."""
        if MARKED in flags:
            self.made = True

    def told(self, state, text, objective_id, t):
        """An objective's notice. "Return to ..." is no arrival: it comes when the user has left the site."""
        if not text.strip().casefold().startswith(GO_TO):
            return
        if state == COMPLETE:
            self.at = t if self.at is None else self.at
        elif state != ACTIVE or (self.at is not None and t < self.at + FIRM_S):
            self.at = None                               # taken back, or to be reached again, before its time was up

    def cut(self, t):
        """The user left the server at `t`: what was still being waited for would have come from there."""
        if self.at is not None and t < self.at + FIRM_S:
            self.at = None

    def missing(self, now):
        """("firm", None) with the site reached FIRM_S ago and no generator made, else None."""
        waiting = self.at is not None and not (self.made or self.kept)
        return ("firm", None) if waiting and now >= self.at + FIRM_S else None

    def due(self, now):
        """When `missing` may next answer something else with no new line in the log, or None."""
        waiting = self.at is not None and not (self.made or self.kept)
        return self.at + FIRM_S if waiting and now < self.at + FIRM_S else None
