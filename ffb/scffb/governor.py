"""The governor: the gate, the caps, the rate limits and the refresh; the only caller of a Base
(plan T693 sections 5.2, 5.5 and 13.5, R5 to R9, R12, R13, R18, R59).

`Governor.tick(inputs, age, flags, settings)` is the one function every send passes. In order:

1. the effects run whatever the state, so they keep recording: `effects.wanted` on every tick
   that has Inputs, then `effects.rig_wanted` on every tick, Inputs or none (R91: so a belief
   ends when the stream is lost, not when it comes back), with `flags.rig`, the resolved knob
   (R58), the tick's clock `now` and `live` (R69: whether the tick is `active` by everything
   known before the stand-ins run, so a press made outside the gate is not counted, 13.10.5);
2. the state: `fault` (latched) > `waiting` (a source not ready, `flags.waiting`) > `off` (the rig
   switch when `limits.SWITCH` is set, R8, then `enabled` in settings) > `muted` (the knob, R9,
   only while `limits.MUTED_DETENTS` is not empty: shipped empty since Dec 13, so the knob mutes
   nothing and `muted` never comes) > `ready` with why `internal error` (G1) > `ready` (the gate,
   R7, with freshness, R6) > `active`;
3. leaving `active` by any way calls `stop_all` once, and nothing is refreshed afterwards, so the
   base ends every effect by its duration even when that call fails;
4. in `active`: each effect's `on`, strength x master, the one-shots' least gaps, the spring's slew
   (R18), the cap and the per-axis stacking (R2, R5, section 13.5), the refresh of continuous
   effects every REFRESH_S with MAX_LIFE_MS, and the budget of MAX_CMDS_PER_S calls in any second
   (R13);
5. a base call that raises ends the tick's sends, `stop_all` is tried once (when it raises too,
   the records are kept as live, F-0, so the next good tick plans with them), and the tick
   counts one fault and answers `waiting`, why `base` (G6); FAULT_LATCH ticks in a row with a
   fault latch `fault`, left by a new Governor (a restart) or by the switch seen off (R12).
   Nothing raises out of `tick`. One exception: a `Refused` whose exception carries
   `not_a_fault = True` (`moza.SpringUnconfirmed` while `moza.SPRING_CONFIRMED` is not the record
   of a passed `grip` step at the present saturation scale and ceiling, plan 13.7 and 13.22 R122;
   set since stage G-B, Dec 14) is a skipped command, not a fault: nothing latches, nothing is
   stopped, and that slot and kind are not sent again by this Governor (`_not_a_fault`);
6. an internal error (G1): an effect raised, `flags.error` is set (the service's own code raised
   before the governor was called, the model say), or the governor itself raised (the last catch,
   whose `gate` then has its five keys, each None). That tick is `ready`, why `internal error`,
   unless `fault`, `waiting`, `off` or `muted` holds (they keep their own word); nothing is sent,
   `stop_all` is called when it was `active`, and `counts["errors"]` moves by one, whatever the
   state. It never counts toward FAULT_LATCH, which is the base's. `Result.error` is the class name
   of what the governor caught; with `flags.error` alone it is None (the service has the name).

Flags: `switch` True (the rig switch down), False (up) or None (no readable state); `knob` the MTQ
mode knob's held detent buttons (an int, a collection of ints from KNOB_DETENTS, or None when the
rig state is not readable): one held is that detent; two held, the newest wins, and when that
cannot be told the knob counts as not seen; none held (between detents) keeps the last; `front`
True when the game's window is in front; `waiting` "" when every source is ready, else the first
that is not, one of WAITING_WHYS (any other word is answered as `base`); `error` true on a tick
where the service's own code raised (G1); `rig` the rig's state (a RigNow, section 13.6) or None.

The per-axis stacking (section 13.5, P1). On each axis the governor's cap (`cap()`: HARD_CAP_PCT,
or the lower cap a Governor was made with) is shared in this order, each tick:

1. Events (rank 0) asked this tick, by slot number. An event's room is the cap less the one-shots
   already playing (each keeps the size it started with): it may take the spring's room. It takes
   its size when the room holds it, the room when that is at least half its size, and is dropped
   otherwise, never played small or late.
2. The spring of the axis: its saturation as sent is min(SPRING_CAP_PCT, its effect's saturation x
   strength x master), lowered to what the one-shots leave when an event needs its room (stopped,
   or not started, when lowered under MIN_LIVE_PCT). This is the one case in which another effect
   changes a spring's saturation; it is sent at its own again on the tick the event's record ends.
3. Cadences (rank 1), by slot number: each takes its size, or the room left when that is at least
   half its size; one that does not fit is not sent (a live one is stopped) and is asked again. A
   continuous command that says it is an event (rank 0; no effect makes one) is taken as a cadence,
   so that every continuous command is in the axis's sum, whatever its rank says (review T1057).
4. Beds (rank 2) share what is then left by one factor.
5. A cadence or a bed that gets less than MIN_LIVE_PCT is not sent, and stopped when live. Stops
   and sends that lower a live size go first, so the sum live on an axis never passes the cap
   between two sends either. A one-shot's record ends one tick (TICK_S) after its dated end,
   since the base starts each effect a little after the tick's clock read (S-1); on the tick it
   ends, every continuous effect and the spring of its axis are due at once. Over the call
   budget only the one-shots are sent, fitted beside everything live.

A slot may carry another effect than before (section 13.16, RW10): the tunnel's bed on thrust's
slot 9, the ground-rush alarm on gunfire's slot 12, the cues on slot 24 on either axis. The record
of a slot is the effect last sent on it, so a continuous effect asked on a slot whose record names
another effect is sent on that tick, not at its refresh.

The spring's coefficient (R18) moves at most STIFF_SLEW_PCT_PER_S, and one tick's step counts at
most REFRESH_S of time, however long the tick took; a spring with no live record by the governor's
own record (never sent, stopped, or lapsed after its refreshes were skipped) starts from 0.

Calls into the base are counted in a sliding second. Over the budget the refreshes are skipped
(their effects lapse by their duration) and a new one-shot is sent only if it fits; a `stop` of an
effect that ended waits for room the same way; a spring's refresh, start or change counts among
the refreshes. `stop_all` is never held back by the budget: on the way out of `active`, a stop is
safer than a lapse. It is counted in the window like every call, at most once a tick (G4).
"""
import math
from collections import deque, namedtuple

from . import effects, limits
from .base import AXES, Refused
from .settings import DEFAULTS

STATES = ("waiting", "off", "muted", "ready", "active", "fault")
WAITING_WHYS = ("stream", "rig", "sdk file", "cockpit", "base", "base mode")
OFF_WHYS = ("switch", "settings")
# No knob reason is ever given with the shipped limits (MUTED_DETENTS empty, the user's word of
# Dec 13: the dashboard's switch is the one on/off). A test patches MUTED_DETENTS to show the mute's
# path still works; its words are then "knob on N" and "knob not seen".
MUTED_WHYS = ()
READY_WHYS = ("not seated", "not pilot", "not a spaceship", "game not in front", "no fresh data",
              "internal error")
FAULT_WHYS = ("sdk file changed", "base faults")
GATE_KEYS = ("seated", "pilot", "spaceship", "front", "fresh")
EPS = 1e-6
MIN_LIVE_PCT = 1.0             # a cadence or bed given less is not sent (13.5 rule 4)

Flags = namedtuple("Flags", "switch knob front waiting error rig",
                   defaults=(None, None, None, "", False, None))

# One command as it was sent (for the effect log): the final magnitude, after every scaling.
Sent = namedtuple("Sent", "t effect slot kind wave axis magnitude period_ms duration_ms "
                          "coefficient continuous why")

# What one tick did. `knob` 1 to 5 or None; `gate` {seated, pilot, spaceship, front, fresh}, each
# True, False or None; `stops` the slots stopped one by one; `skipped` the sends held back by the
# budget; `error` the class name of what was caught, or None; `fault` whether a base call failed;
# `playing` the effects live after the tick by the governor's own record, one-shots included;
# `continuous` the names of those whose live record is a continuous send (a bed, a cadence, a
# spring): the effect log's `end` lines follow it (T834 section 4, T837), so a one-shot that shares
# a bed's name (the quantum exit thump, the tunnel's cues) never gets one and never holds a bed's
# back. A Result made without it has frozenset().
Result = namedtuple("Result", "state why switch knob muted gate sent stops stop_all skipped error "
                              "fault playing continuous", defaults=(frozenset(),))

_Live = namedtuple("_Live", "effect axis magnitude continuous end last_send")


def _rank(cmd):
    """A Command's rank (0 event, 1 cadence, 2 bed); one made without a rank is an event when it
    is a one-shot and a bed when it is continuous."""
    rank = getattr(cmd, "rank", None)
    if isinstance(rank, int) and not isinstance(rank, bool) and rank in (0, 1, 2):
        return rank
    return 2 if cmd.continuous else 0


def _gone(rec, now):
    """Whether a record no longer holds its room: a continuous one at its end; a one-shot one tick
    (limits.TICK_S) after its dated end, not at it (S-1, the lead's ruling on review EV, Dec 13
    about 7:45 PM). The end is dated from the tick's clock read before the call, and the base
    starts each effect a little later, so it may still play the one-shot for a few ms past it."""
    if rec.continuous:
        return rec.end <= now
    return rec.end + limits.TICK_S <= now + EPS


def _fit(size, room):
    """Rules 1 and 3 of section 13.5: the size when the room holds it, the room when that is at
    least half the size, else 0."""
    if size <= 0:
        return 0.0
    if size <= room:
        return size
    if room > 0 and (size <= room + EPS or room >= size / 2.0 - EPS):
        return room
    return 0.0


def _unit(pct):
    if isinstance(pct, (int, float)) and not isinstance(pct, bool) and math.isfinite(pct):
        return min(1.0, max(0.0, pct / 100.0))
    return 0.0


def _amount(value):
    """A finite number of 0 or more, else 0 (a magnitude, a saturation or a coefficient)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return max(0.0, float(value))
    return 0.0


class Governor:
    def __init__(self, base, clock, state=None, wanted=None, rig_wanted=None, cap=None):
        self.base = base
        self.clock = clock
        self.effects_state = state if state is not None else effects.State()
        self._wanted = wanted if wanted is not None else effects.wanted
        self._rig_wanted = rig_wanted if rig_wanted is not None else effects.rig_wanted
        self._own_cap = cap         # rule 5 of section 13.5: used only when lower than the limit
        self._previous = None
        self._live = {}             # slot -> _Live, what the governor sent and believes live
        self._coef = {}             # spring slot -> its slewed coefficient
        self._spring = {}           # spring slot -> the last spring Command asked for it
        self._last_fire = {}        # one-shot effect -> when it was last sent
        self._calls = deque()       # the times of the calls into the base in the last second
        self._last_tick = None
        self._was_active = False
        self._fault_run = 0
        self._latched = False
        self._knob = None           # the resolved detent (17 to 21), None when not seen
        self._held = frozenset()
        self.counts = {"commands": 0, "refused": 0, "faults": 0, "lapsed": 0, "errors": 0}
        self._refused = set()       # (slot, kind) refused as not a fault: not asked again
        self._refused_names = set()  # the classes of those refusals already shown once
        self.state, self.why = None, None
        self._log = None

    # --- opening and closing: the service goes through here, so no other module calls a Base --
    def open(self):
        """Open the base: its info dict; BaseUnavailable and the like pass through."""
        return self.base.open()

    def info(self):
        return self.base.info()

    def torque(self):
        """The base's torque reading per axis (a read, section 13.6), passed through."""
        return self.base.torque()

    def cap(self):
        """The cap shared on each axis: limits.HARD_CAP_PCT, read at use, or the cap this Governor
        was made with when that is a finite number under it (13.5 rule 5)."""
        cap = limits.HARD_CAP_PCT
        own = self._own_cap
        if isinstance(own, (int, float)) and not isinstance(own, bool) and math.isfinite(own) \
                and own < cap:
            return max(0.0, float(own))
        return cap

    def close(self):
        """Close the base (it stops everything first); drops every record. Never raises: False
        when the call failed."""
        self._was_active = False
        self._live.clear()
        self._coef.clear()
        self._spring.clear()
        try:
            self.base.close()
        except Exception:
            return False
        return True

    # --- the tick ----------------------------------------------------------------------------
    def tick(self, inputs, age, flags=None, settings=None):
        now = self.clock()
        flags = Flags() if flags is None else flags
        settings = DEFAULTS if settings is None else settings
        # `internal` marks a tick on which our own code raised (G1); it is kept apart from
        # `error`, which a base fault writes too.
        self._log = {"sent": [], "stops": [], "stop_all": False, "skipped": 0, "error": None,
                     "fault": False, "ok": 0, "internal": False}
        try:
            result = self._tick(now, inputs, age, flags, settings)
        except Exception as exc:                     # R12: the loop never ends by an exception
            self._log["error"] = type(exc).__name__
            self._log["internal"] = True
            if self._was_active:
                self._stop_all(now)
            result = self._result("ready", "internal error", None, dict.fromkeys(GATE_KEYS))
        if self._log["internal"]:
            self.counts["errors"] += 1
        if not self._log["fault"] and self._log["ok"]:
            self._fault_run = 0
        self._last_tick = now
        return result

    def _tick(self, now, inputs, age, flags, settings):
        cmds = []
        if getattr(flags, "error", False):           # the service's own code raised (G1)
            self._log["internal"] = True
        if inputs is not None:
            try:
                cmds = list(self._wanted(inputs, self._previous, self.effects_state, settings))
            except Exception as exc:                 # an effect raised: nothing is sent (R12)
                self._log["error"] = type(exc).__name__
                self._log["internal"] = True
                cmds = []
            if self._previous is None or inputs.seq != self._previous.seq:
                self._previous = inputs
        switch_on, off_why, switch_word = self._switch(flags, settings)
        if self._latched and not switch_on:
            self._latched, self._fault_run = False, 0
        self._resolve_knob(flags.knob)
        gate, gate_why = self._gate(inputs, age, flags)
        muted_why = self._muted_why()
        # Section 13.10.6: `live` is whether this tick is `active` by what is known before the
        # stand-ins run; a press made while it is false is not counted (13.10.5, rule 4).
        live = not (self._latched or flags.waiting or not switch_on or muted_why
                    or self._log["internal"] or gate_why)
        try:                                         # the rig's stand-ins and the fire mode (R58),
            cmds += list(self._rig_wanted(getattr(flags, "rig", None),   # on every tick, Inputs
                                          None if self._knob is None else self._knob - 16,
                                          inputs, self.effects_state, settings, now=now,
                                          live=live))  # or none (13.19.11 V2, R91)
        except Exception as exc:                     # as an effect raising: nothing is sent
            self._log["error"] = type(exc).__name__
            self._log["internal"] = True
            cmds = []
        if self._latched:
            state, why = "fault", "base faults"
        elif flags.waiting:
            state, why = "waiting", flags.waiting if flags.waiting in WAITING_WHYS else "base"
        elif not switch_on:
            state, why = "off", off_why
        elif muted_why:
            state, why = "muted", muted_why
        elif self._log["internal"]:
            state, why = "ready", "internal error"
        elif gate_why:
            state, why = "ready", gate_why
        else:
            state, why = "active", ""
        if state != "active":
            if self._was_active:
                self._stop_all(now)
            return self._result(state, why, switch_word, gate)
        self._was_active = True
        if not self._send(now, cmds, settings):
            state, why = ("fault", "base faults") if self._latched else ("waiting", "base")
        return self._result(state, why, switch_word, gate)

    # --- the parts of the state ------------------------------------------------------------
    def _switch(self, flags, settings):
        word = None
        if limits.SWITCH is not None:
            word = "on" if flags.switch is True else ("off" if flags.switch is False else None)
            if flags.switch is not True:
                return False, "switch", word
        if getattr(settings, "enabled", None) is not True:
            return False, "settings", word
        return True, None, word

    def _resolve_knob(self, knob):
        if isinstance(knob, int) and not isinstance(knob, bool):
            knob = (knob,)
        if not isinstance(knob, (set, frozenset, tuple, list)):
            self._knob, self._held = None, frozenset()       # not readable: not seen
            return
        held = frozenset(k for k in knob if isinstance(k, int) and not isinstance(k, bool)
                         and k in limits.KNOB_DETENTS)
        if knob and not held:
            self._knob, self._held = None, frozenset()
            return
        new = held - self._held
        if len(held) == 1:
            self._knob = next(iter(held))
        elif len(held) > 1:
            if len(new) == 1:
                self._knob = next(iter(new))
            elif new or self._knob not in held:      # which is newest cannot be told
                self._knob = None
        self._held = held

    def _muted_why(self):
        if not limits.MUTED_DETENTS:         # no rig mute (the user, Dec 13): the dashboard alone
            return None
        if self._knob is None:
            return "knob not seen"
        if self._knob in limits.MUTED_DETENTS:
            return "knob on %d" % (self._knob - 16)
        return None

    def _gate(self, inputs, age, flags):
        if age is None:
            fresh = None
        else:
            fresh = inputs is not None and isinstance(age, (int, float)) \
                and not isinstance(age, bool) and math.isfinite(age) and age <= limits.FRESH_S
        if inputs is None:
            seated = pilot = spaceship = None
        else:
            seated = None if inputs.locomotion is None else inputs.locomotion == "SEATED"
            # The key keeps its name: a pilot's seat or a crew seat (limits.SEAT_ROLES, since Dec 14).
            pilot = None if inputs.crew_role is None else inputs.crew_role in limits.SEAT_ROLES
            if inputs.in_vehicle is False:
                spaceship = False
            elif inputs.in_vehicle is not True or inputs.vehicle_type is None:
                spaceship = None
            else:
                spaceship = inputs.vehicle_type == "SPACESHIP"
        front = flags.front if isinstance(flags.front, bool) else None
        gate = {"seated": seated, "pilot": pilot, "spaceship": spaceship, "front": front,
                "fresh": fresh}
        for key, word in (("fresh", "no fresh data"), ("seated", "not seated"),
                          ("pilot", "not pilot"), ("spaceship", "not a spaceship"),
                          ("front", "game not in front")):
            if gate[key] is not True:
                return gate, word
        return gate, None

    # --- sending -------------------------------------------------------------------------------
    def _budget(self, now):
        while self._calls and self._calls[0] <= now - 1.0:
            self._calls.popleft()
        return limits.MAX_CMDS_PER_S - len(self._calls)

    def _due(self, now, slot):
        rec = self._live.get(slot)
        return rec is None or rec.end <= now or now - rec.last_send >= limits.REFRESH_S - EPS

    def _spring_saturation(self, cmd, settings):
        """A spring's saturation as sent (plan 5.4 rule 1, G3): its effect's saturation x strength
        x master, at most SPRING_CAP_PCT. It depends on the settings alone; 0 means not sent."""
        scale = _unit(settings.effect(cmd.effect).strength) * _unit(getattr(settings, "master", 0))
        return min(limits.SPRING_CAP_PCT, _amount(cmd.magnitude) * scale)

    def _send(self, now, cmds, settings):
        """Send what this tick asks for; False when a base call raised."""
        # Records that ended go first, and a spring with no live record starts again from
        # coefficient 0 (R18): never sent, stopped, or lapsed after its refreshes were skipped.
        # An axis where a one-shot's record ended has everything due at once (13.5 rule 4).
        ended = {r.axis for r in self._live.values() if _gone(r, now) and not r.continuous}
        for slot in [s for s, r in self._live.items() if _gone(r, now)]:
            del self._live[slot]
        for slot in [s for s in self._coef if s not in self._live]:
            del self._coef[slot]
            self._spring.pop(slot, None)
        master = _unit(getattr(settings, "master", 0))
        periodic, springs = {}, {}
        for cmd in cmds:
            es = settings.effect(effects.setting_name(cmd.effect))
            if not es.on or (cmd.slot, cmd.kind) in self._refused:
                continue
            scale = _unit(es.strength) * master
            if cmd.kind == "spring":
                springs[cmd.slot] = (cmd, min(100.0, _amount(cmd.coefficient) * scale))
                continue
            if not cmd.continuous and cmd.min_gap_ms:
                last = self._last_fire.get(cmd.effect)
                if last is not None and now - last < cmd.min_gap_ms / 1000.0 - EPS:
                    continue
            periodic[cmd.slot] = (cmd, _amount(cmd.magnitude) * scale)
        # The spring's coefficient moves toward its target at most STIFF_SLEW_PCT_PER_S (R18),
        # down too: an effect that stops asking slews to 0 and is then stopped. One tick's step
        # counts at most REFRESH_S of time, however long the tick took.
        step = 0.0
        if self._last_tick is not None and now > self._last_tick:
            step = limits.STIFF_SLEW_PCT_PER_S * min(now - self._last_tick, limits.REFRESH_S)
        want_sat = {}
        for slot in set(self._coef) | set(springs):
            cmd, target = springs.get(slot, (self._spring.get(slot), 0.0))
            if cmd is None:
                continue
            saturation = self._spring_saturation(cmd, settings)
            current = self._coef.get(slot, 0.0)
            new = current + max(-step, min(step, target - current))
            if new <= 0 or saturation <= 0:          # a saturation of 0: not wanted (G3)
                self._coef.pop(slot, None)
                self._spring.pop(slot, None)
            else:
                self._coef[slot], self._spring[slot] = new, cmd
                want_sat[slot] = saturation
        cont = {s: v for s, v in periodic.items() if v[0].continuous}
        shots = {s: v for s, v in periodic.items() if not v[0].continuous}
        for slot, rec in list(self._live.items()):
            if rec.continuous and slot not in cont and slot not in want_sat:
                if self._budget(now) <= 0:
                    self._skip(1)
                    continue
                if not self._stop(now, slot):
                    return False
        for axis in AXES:
            if not self._send_axis(
                    now, axis, {s: v for s, v in shots.items() if v[0].axis == axis},
                    {s: v for s, v in cont.items() if v[0].axis == axis},
                    {s: (self._spring[s], w) for s, w in want_sat.items()
                     if self._spring[s].axis == axis}, axis in ended):
                return False
        return True

    def _plan(self, cap, fixed, shots, cont, springs):
        """Section 13.5's rules 1 to 4 on one axis: {slot: (cmd, size)} of the one-shots to play,
        and {slot: (cmd, size)} of the springs and of the continuous effects (0: not sent, and
        stopped when live). `fixed` is what stays live untouched (the one-shots playing)."""
        taken, play, keep = fixed, {}, {}
        for slot in sorted(s for s, v in shots.items() if _rank(v[0]) == 0):
            cmd, size = shots[slot]
            got = _fit(min(size, cap), cap - taken)
            if got > 0:
                play[slot], taken = (cmd, got), taken + got
        for slot in sorted(springs):
            cmd, want = springs[slot]
            want = min(want, cap)
            got = min(want, max(0.0, cap - taken))
            if got < want - EPS and got < MIN_LIVE_PCT:
                got = 0.0
            keep[slot], taken = (cmd, got), taken + got
        cadences = {s: v for s, v in shots.items() if _rank(v[0]) == 1}
        cadences.update((s, v) for s, v in cont.items() if _rank(v[0]) < 2)
        for slot in sorted(cadences):
            cmd, size = cadences[slot]
            got = _fit(min(size, cap), cap - taken)
            if got < MIN_LIVE_PCT:
                got = 0.0
            if cmd.continuous:
                keep[slot] = (cmd, got)
            elif got > 0:
                play[slot] = (cmd, got)
            taken += got
        beds = {s: v for s, v in cont.items() if s not in cadences}
        total = sum(min(size, cap) for _c, size in beds.values())
        room = max(0.0, cap - taken)
        factor = 1.0 if total <= room else room / total * (1.0 - 1e-12)
        for slot, (cmd, size) in beds.items():
            got = min(size, cap) * factor
            keep[slot] = (cmd, got if got >= MIN_LIVE_PCT else 0.0)
        return play, keep

    def _send_axis(self, now, axis, shots, cont, springs, ended):
        """One axis's sends (section 13.5). `shots` and `cont` are {slot: (cmd, size)} of the
        one-shots and the continuous periodic effects asked for, `springs` {slot: (cmd, its
        saturation as sent)}; `ended` is true when a one-shot's record of this axis ended this
        tick. Everything live that is not asked for again this tick (a one-shot playing, a
        continuous effect whose stop waits for the budget) stays at its size."""
        cap = self.cap()
        live = {s: r for s, r in self._live.items() if r.axis == axis}
        asked = set(cont) | set(springs)
        fixed = sum(r.magnitude for s, r in live.items() if not r.continuous or s not in asked)
        play, keep = self._plan(cap, fixed, shots, cont, springs)
        acts = [(cmd, size) for cmd, size in play.values()]
        stops = []
        for slot, (cmd, size) in keep.items():
            rec = live.get(slot)
            have = rec.magnitude if rec is not None else 0.0
            if size <= 0:
                if rec is not None:
                    stops.append(slot)
            elif rec is None or self._due(now, slot) or abs(size - have) > EPS \
                    or rec.effect != cmd.effect:
                acts.append((cmd, size))
        if not acts and not stops:
            return True
        # A continuous effect whose own size drifted (thrust's load, the buffet's low-pass) waits
        # for its refresh, unless something else on the axis is sent now: then every size that
        # differs goes out together, lowered ones first. A slot that now carries another effect
        # (RW10: the tunnel's bed on thrust's slot, the ground-rush alarm on gunfire's) is sent at
        # once: until the change the governor kept one effect a slot.
        if not play and not stops and not ended and all(
                cmd.kind != "spring" and cmd.slot in live and not self._due(now, cmd.slot)
                and live[cmd.slot].effect == cmd.effect for cmd, _size in acts):
            return True
        room = self._budget(now)
        if len(acts) + len(stops) > room:            # over the budget: only the one-shots
            refreshes = len(acts) + len(stops) - len(play)
            whole = sum(r.magnitude for r in live.values())
            play, _keep = self._plan(cap, whole, shots, {}, {})
            self._skip(refreshes)
            if not play or len(play) > room:
                self._skip(len(play))
                return True
            acts, stops = list(play.values()), []
        order = [(-live[s].magnitude, None, s) for s in stops]
        order += [(size - (live[cmd.slot].magnitude if cmd.slot in live else 0.0), (cmd, size),
                   cmd.slot) for cmd, size in acts]
        order.sort(key=lambda a: a[0])
        for _delta, act, slot in order:
            if act is None:
                if not self._stop(now, slot):
                    return False
            elif not self._play(now, act[0], act[1]):
                return False
        return True

    def _skip(self, n):
        self._log["skipped"] += n
        self.counts["lapsed"] += n

    def _play(self, now, cmd, magnitude):
        duration = limits.MAX_LIFE_MS if cmd.continuous else cmd.duration_ms
        coefficient = self._coef.get(cmd.slot) if cmd.kind == "spring" else None
        self._calls.append(now)
        try:
            if cmd.kind == "spring":
                self.base.spring(cmd.slot, cmd.axis, coefficient, magnitude, duration)
            else:
                self.base.periodic(cmd.slot, cmd.wave, cmd.axis, magnitude, cmd.period_ms,
                                   duration)
        except Exception as exc:
            if isinstance(exc, Refused) and getattr(exc, "not_a_fault", False) is True:
                self._not_a_fault(cmd, exc)
                return True
            self._fault(exc)
            self._stop_all(now)
            return False
        self._log["ok"] += 1
        self.counts["commands"] += 1
        self._live[cmd.slot] = _Live(cmd.effect, cmd.axis, magnitude, cmd.continuous,
                                     now + duration / 1000.0, now)
        if not cmd.continuous:
            self._last_fire[cmd.effect] = now
        self._log["sent"].append(Sent(now, cmd.effect, cmd.slot, cmd.kind, cmd.wave, cmd.axis,
                                      magnitude, cmd.period_ms, duration, coefficient,
                                      cmd.continuous, cmd.why))
        return True

    def _stop(self, now, slot):
        self._calls.append(now)
        try:
            self.base.stop(slot)
        except Exception as exc:
            self._fault(exc)
            self._stop_all(now)
            return False
        self._log["ok"] += 1
        self._live.pop(slot, None)
        self._log["stops"].append(slot)
        return True

    def _stop_all(self, now):
        """Once on every way out of `active`. When it works every record is dropped. When it
        raises (F-0, the lead's ruling on review EV, Dec 13 about 7:45 PM) the records are kept as
        live, since the base may still play what they name: the next good tick plans with them
        until each ends, and nothing is refreshed while the state is not `active`, so the base
        still ends each effect by its duration."""
        self._log["stop_all"] = True
        self._was_active = False
        self._calls.append(now)
        try:
            self.base.stop_all()
        except Exception as exc:
            self._fault(exc)
            return False
        self._live.clear()
        self._coef.clear()
        self._spring.clear()
        self._log["ok"] += 1
        return True

    def _not_a_fault(self, cmd, exc):
        """A refusal whose exception carries `not_a_fault = True` (moza.SpringUnconfirmed while
        SPRING_CONFIRMED does not hold, plan 13.7, 13.22 R122; the lead's ruling, Dec 13): a
        skipped command, not a fault. Nothing is recorded live, nothing is stopped, the fault run
        does not move; the
        command's slot and kind are not asked of the base again by this Governor (the gate is a
        constant, so it holds until a restart), so they take no room in the axis's sum and no
        call of the budget. The first such refusal of each class shows once in its tick's Result:
        `skipped` one more and `error` its class name, with `fault` false."""
        self.counts["not_a_fault"] = self.counts.get("not_a_fault", 0) + 1
        self._refused.add((cmd.slot, cmd.kind))
        name = type(exc).__name__
        if name not in self._refused_names:
            self._refused_names.add(name)
            self._log["skipped"] += 1
            self._log["error"] = name

    def _fault(self, exc):
        self.counts["faults"] += 1
        if isinstance(exc, Refused):
            self.counts["refused"] += 1
        self._log["error"] = type(exc).__name__
        if not self._log["fault"]:
            self._log["fault"] = True
            self._fault_run += 1
            if self._fault_run >= limits.FAULT_LATCH:
                self._latched = True

    def _result(self, state, why, switch_word, gate):
        self.state, self.why = state, why
        now = self.clock()
        return Result(state, why, switch_word,
                      None if self._knob is None else self._knob - 16,
                      self._muted_why() is not None, gate, tuple(self._log["sent"]),
                      tuple(self._log["stops"]), self._log["stop_all"], self._log["skipped"],
                      self._log["error"], self._log["fault"],
                      frozenset(r.effect for r in self._live.values() if r.end > now),
                      frozenset(r.effect for r in self._live.values()
                                if r.continuous and r.end > now))
