"""The governor: the gate, the caps, the rate limits and the refresh; the only caller of a Base
(plan T693 sections 5.2 and 5.5, R5 to R9, R12, R13, R18).

`Governor.tick(inputs, age, flags, settings)` is the one function every send passes. In order:

1. the effects run on every tick that has Inputs, whatever the state, so they keep recording;
2. the state: `fault` (latched) > `waiting` (a source not ready, `flags.waiting`) > `off` (the rig
   switch when `limits.SWITCH` is set, R8, then `enabled` in settings) > `muted` (the knob, R9) >
   `ready` with why `internal error` (G1) > `ready` (the gate, R7, with freshness, R6) > `active`;
3. leaving `active` by any way calls `stop_all` once, and nothing is refreshed afterwards, so the
   base ends every effect by its duration even when that call fails;
4. in `active`: each effect's `on`, strength x master, the one-shots' least gaps, the spring's slew
   (R18), the cap and the per-axis sum (R2, R5), the refresh of continuous effects every REFRESH_S
   with MAX_LIFE_MS, and the budget of MAX_CMDS_PER_S calls in any second (R13);
5. a base call that raises ends the tick's sends, `stop_all` is tried once, and the tick counts one
   fault and answers `waiting`, why `base` (G6); FAULT_LATCH ticks in a row with a fault latch
   `fault`, left by a new Governor (a restart) or by the switch seen off (R12). Nothing raises out
   of `tick`;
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
where the service's own code raised (G1).

The per-axis sum (plan 5.4, R5, G3) counts each live periodic effect's magnitude and a live
spring's saturation as sent, whole, whatever its coefficient. A spring's saturation as sent is
min(SPRING_CAP_PCT, its effect's saturation x strength x master): it follows the settings alone,
and no other effect starting, playing or ending changes it (0 means the spring is not sent). A
spring first starts, or rises, only on a tick when it fits beside the one-shots already playing on
its axis; until then it waits (a one-shot lasts at most 120 ms). The periodic effects to be sent
on an axis share what the spring and the playing one-shots leave, scaled by one factor, and the
continuous ones are sent again with it; a one-shot already playing keeps its magnitude. Sends that
lower a live magnitude go first, so the sum of what is live never passes HARD_CAP_PCT, between two
sends either.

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
MUTED_WHYS = ("knob on 3", "knob on 4", "knob on 5", "knob not seen")
READY_WHYS = ("not seated", "not pilot", "not a spaceship", "game not in front", "no fresh data",
              "internal error")
FAULT_WHYS = ("sdk file changed", "base faults")
GATE_KEYS = ("seated", "pilot", "spaceship", "front", "fresh")
EPS = 1e-6

Flags = namedtuple("Flags", "switch knob front waiting error",
                   defaults=(None, None, None, "", False))

# One command as it was sent (for the effect log): the final magnitude, after every scaling.
Sent = namedtuple("Sent", "t effect slot kind wave axis magnitude period_ms duration_ms "
                          "coefficient continuous why")

# What one tick did. `knob` 1 to 5 or None; `gate` {seated, pilot, spaceship, front, fresh}, each
# True, False or None; `stops` the slots stopped one by one; `skipped` the sends held back by the
# budget; `error` the class name of what was caught, or None; `fault` whether a base call failed;
# `playing` the effects live after the tick by the governor's own record.
Result = namedtuple("Result", "state why switch knob muted gate sent stops stop_all skipped error "
                              "fault playing")

_Live = namedtuple("_Live", "effect axis magnitude continuous end last_send")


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
    def __init__(self, base, clock, state=None, wanted=None):
        self.base = base
        self.clock = clock
        self.effects_state = state if state is not None else effects.State()
        self._wanted = wanted if wanted is not None else effects.wanted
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
        self.state, self.why = None, None
        self._log = None

    # --- opening and closing: the service goes through here, so no other module calls a Base --
    def open(self):
        """Open the base: its info dict; BaseUnavailable and the like pass through."""
        return self.base.open()

    def info(self):
        return self.base.info()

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
            pilot = None if inputs.crew_role is None else inputs.crew_role == "PILOT"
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
        for slot in [s for s, r in self._live.items() if r.end <= now]:
            del self._live[slot]
        for slot in [s for s in self._coef if s not in self._live]:
            del self._coef[slot]
            self._spring.pop(slot, None)
        master = _unit(getattr(settings, "master", 0))
        periodic, springs = {}, {}
        for cmd in cmds:
            es = settings.effect(cmd.effect)
            if not es.on:
                continue
            scale = _unit(es.strength) * master
            if cmd.kind == "spring":
                springs[cmd.slot] = (cmd, min(100.0, _amount(cmd.coefficient) * scale))
                continue
            if not cmd.continuous and cmd.min_gap_ms:
                last = self._last_fire.get(cmd.effect)
                if last is not None and now - last < cmd.min_gap_ms / 1000.0 - EPS:
                    continue
            periodic[cmd.slot] = (cmd, cmd.magnitude * scale)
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
                     if self._spring[s].axis == axis}):
                return False
        return True

    def _send_axis(self, now, axis, shots, cont, springs):
        """One axis's sends (plan 5.4, G3). `shots` and `cont` are {slot: (cmd, magnitude)} of the
        periodic effects, `springs` {slot: (cmd, its saturation as sent)}.

        1. `playing`: what is live on the axis and is none of these (the one-shots already
           playing, and a continuous effect whose stop waits for the budget), whole.
        2. A spring's saturation: the one wanted when it is no higher than the live one, or when
           it fits beside `playing` (and the springs before it); else the live one, and a spring
           that is not live waits, unsent.
        3. The periodic effects to be sent share what is left by one factor; the springs are
           never scaled by it.
        4. Sends that lower a live magnitude go first, then the rest (a spring that starts or
           rises after the periodic effects were lowered)."""
        playing = sum(r.magnitude for s, r in self._live.items() if r.axis == axis
                      and s not in shots and s not in cont and s not in springs)
        use, send_springs = {}, {}
        for slot in sorted(springs):
            cmd, want = springs[slot]
            rec = self._live.get(slot)
            live = rec.magnitude if rec is not None and rec.axis == axis else 0.0
            if want <= live + EPS or playing + sum(use.values()) + want <= limits.HARD_CAP_PCT + EPS:
                use[slot] = want
            elif live > 0:
                use[slot] = live
            else:
                continue                             # it waits: a one-shot lasts at most 120 ms
            if rec is None or self._due(now, slot) or abs(use[slot] - live) > EPS:
                send_springs[slot] = (cmd, use[slot])
        if not shots and not send_springs and not any(self._due(now, s) for s in cont):
            return True
        group = dict(cont)
        group.update(shots)
        room = self._budget(now)
        if len(group) + len(send_springs) > room:   # over the budget: refreshes are skipped
            self._skip(len(cont) + len(send_springs))
            group, send_springs = dict(shots), {}
            if not group or len(group) > room:
                self._skip(len(group))
                return True
        # What stays live unsent (a spring at its live saturation, a skipped refresh, a one-shot
        # playing) is fixed; the springs sent take their saturation whole.
        fixed = sum(r.magnitude for s, r in self._live.items() if r.axis == axis
                    and s not in group and s not in send_springs)
        fixed += sum(saturation for _c, saturation in send_springs.values())
        total = sum(m for _c, m in group.values())
        factor = 1.0
        if total > 0 and fixed + total > limits.HARD_CAP_PCT:
            factor = max(0.0, (limits.HARD_CAP_PCT - fixed) / total) * (1.0 - 1e-12)
        sends = [(cmd, min(magnitude * factor, limits.HARD_CAP_PCT))
                 for cmd, magnitude in group.values()]
        sends += list(send_springs.values())         # never x factor (G3)
        sends.sort(key=lambda cm: cm[1] - (
            self._live[cm[0].slot].magnitude if cm[0].slot in self._live else 0.0))
        for cmd, magnitude in sends:
            if not self._play(now, cmd, magnitude):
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
        """Once on every way out of `active`; whether or not it works, every record is dropped,
        so nothing is refreshed and the base ends each effect by its duration."""
        self._log["stop_all"] = True
        self._was_active = False
        self._live.clear()
        self._coef.clear()
        self._spring.clear()
        self._calls.append(now)
        try:
            self.base.stop_all()
        except Exception as exc:
            self._fault(exc)
            return False
        self._log["ok"] += 1
        return True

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
                      frozenset(r.effect for r in self._live.values() if r.end > now))
