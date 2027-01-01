//! The timing core (K-R11): events and the time go in, key actions and alerts come out. It knows
//! no clock, no keyboard, no window and no socket, so every order of events can be tried in a test.

use std::collections::{HashMap, VecDeque};

use crate::stroke::{Key, Mode, Stroke};

/// Milliseconds on whatever clock the caller keeps.
pub type Ms = u64;
/// The app's name for one key or dial on the deck.
pub type Ctx = String;

/// From the last hold key going down to the key it holds for.
pub const LEAD: Ms = 40;
/// How long a tapped key is down.
pub const TAP: Ms = 60;
/// Between one key coming up and the next going down.
pub const GAP: Ms = 50;
/// Hold keys stay down at least this long: an F4 let go within 250 ms is the game's *Cycle camera
/// view* (K-R3).
pub const MIN_HOLD: Ms = 350;
/// Hold keys stay down this long after a tap, for the next one to share them.
pub const LINGER: Ms = 250;
/// The longest a deck key can hold a `through` stroke that has F4 in it, or repeat a tap.
pub const MAX_THROUGH: Ms = 10_000;
/// The same for a `through` stroke without F4 (the pips' MAX and MIN).
pub const MAX_THROUGH_NO_F4: Ms = 30_000;
/// How often the window in front is looked at while anything is held.
pub const LOOK: Ms = 100;
/// How often the user's own F4 and Alt are looked at while this program holds the other one.
pub const USER_LOOK: Ms = 20;
/// The most strokes that wait (K-R5).
pub const QUEUE: usize = 16;
/// The most taps one turn of a dial sends (K-R5).
pub const TICKS: u32 = 8;

#[derive(Clone, Debug, PartialEq)]
pub enum Event {
    KeyDown {
        ctx: Ctx,
        stroke: Stroke,
    },
    KeyUp {
        ctx: Ctx,
    },
    DialRotate {
        ctx: Ctx,
        stroke: Stroke,
        ticks: u32,
    },
    DialDown {
        ctx: Ctx,
        stroke: Stroke,
    },
    /// The key or dial left the deck: a page change. No `KeyUp` follows.
    WillDisappear {
        ctx: Ctx,
    },
    /// The deck itself is gone: everything on it left.
    DeckGone,
    /// The game is no longer the window in front.
    FocusLost,
    /// The user's own Alt went down while F4 is held, or their F4 while Alt is.
    UserClash,
    /// The last `Act::Down` was not sent.
    Refused,
    SocketClosed,
    Tick,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Act {
    Down(Key),
    Up(Key),
    Alert(Ctx),
}

/// One stroke, waiting or being made.
#[derive(Clone, Debug)]
struct Job {
    ctx: Ctx,
    stroke: Stroke,
    /// Made by a key that is still down, not by a press of its own.
    repeat: bool,
    /// The deck key of a `through` stroke is up again.
    let_go: bool,
}

/// The keys that are down now, and why.
#[derive(Debug)]
struct Run {
    hold: Vec<Key>,
    /// How many of `hold` are down, and when the last of them went down.
    down: usize,
    since: Ms,
    /// The stroke being made. None: the hold keys linger.
    job: Option<Job>,
    pressed: Option<(Key, Ms)>,
    /// Whose stroke was the last one.
    owner: Ctx,
    last_up: Ms,
    linger: Ms,
    min_hold: Ms,
}

/// A deck key that repeats while it is down.
#[derive(Debug)]
struct Repeat {
    stroke: Stroke,
    every: Ms,
    next: Ms,
    end: Ms,
}

#[derive(Debug, Default)]
pub struct Core {
    jobs: VecDeque<Job>,
    run: Option<Run>,
    repeats: HashMap<Ctx, Repeat>,
    /// No key goes down before this: `GAP` after the last stroke's keys came up.
    quiet_until: Ms,
    due: Option<Ms>,
    closed: bool,
    #[cfg(test)]
    pub panic_next: bool,
}

fn limit(stroke: &Stroke) -> Ms {
    if stroke.uses(Key::F4) {
        MAX_THROUGH
    } else {
        MAX_THROUGH_NO_F4
    }
}

impl Core {
    pub fn new() -> Core {
        Core::default()
    }

    /// When the next `Tick` is needed. None: nothing happens until the next event.
    pub fn due(&self) -> Option<Ms> {
        self.due
    }

    /// Takes one event at the time `now`. At most one `Act::Down` comes back and it is the last of
    /// the list: the caller sends it, or answers with `Event::Refused`, and then ticks again.
    pub fn step(&mut self, now: Ms, event: Event) -> Vec<Act> {
        #[cfg(test)]
        assert!(!self.panic_next, "a panic inside the core, made by a test");
        let mut acts = Vec::new();
        if self.closed {
            return acts;
        }
        match event {
            Event::Tick => {}
            Event::KeyDown { ctx, stroke } => {
                // A key that goes down again came up before, whether or not that was told.
                self.key_up(&ctx);
                if let Mode::Tap {
                    repeat_ms: Some(every),
                } = stroke.mode
                {
                    let repeat = Repeat {
                        stroke: stroke.clone(),
                        every,
                        next: now + every,
                        end: now + MAX_THROUGH,
                    };
                    self.repeats.insert(ctx.clone(), repeat);
                }
                self.wait(ctx, stroke, false);
            }
            Event::KeyUp { ctx } => self.key_up(&ctx),
            Event::DialRotate { ctx, stroke, ticks } => {
                for _ in 0..ticks.min(TICKS) {
                    self.wait(ctx.clone(), stroke.clone(), false);
                }
            }
            Event::DialDown { ctx, stroke } => self.wait(ctx, stroke, false),
            Event::WillDisappear { ctx } => self.leave(now, Some(&ctx), &mut acts),
            Event::DeckGone => self.leave(now, None, &mut acts),
            Event::FocusLost | Event::UserClash => self.drop_all(now, true, &mut acts),
            Event::Refused => {
                // The last key asked for never went down, so it is not let go of.
                if let Some(run) = &mut self.run {
                    if run.pressed.take().is_none() {
                        run.down = run.down.saturating_sub(1);
                    }
                }
                self.drop_all(now, true, &mut acts);
            }
            Event::SocketClosed => {
                self.drop_all(now, false, &mut acts);
                self.closed = true;
            }
        }
        self.repeat(now);
        self.due = self.advance(now, &mut acts);
        let next_repeat = self.repeats.values().map(|r| r.next).min();
        self.due = self.due.into_iter().chain(next_repeat).min();
        acts
    }

    fn wait(&mut self, ctx: Ctx, stroke: Stroke, repeat: bool) {
        if self.jobs.len() < QUEUE {
            self.jobs.push_back(Job {
                ctx,
                stroke,
                repeat,
                let_go: false,
            });
        }
    }

    /// A tap that was asked for is made to its end: a finger is often up before it is over. What
    /// ends is the repeating, and the holding of a `through` stroke.
    fn key_up(&mut self, ctx: &str) {
        self.repeats.remove(ctx);
        self.jobs.retain(|job| !(job.repeat && job.ctx == ctx));
        let running = self.run.iter_mut().filter_map(|run| run.job.as_mut());
        for job in self.jobs.iter_mut().chain(running) {
            if job.ctx == ctx {
                job.let_go = true;
            }
        }
    }

    /// A key or dial (None: all of them) left the deck. Its key comes up now; an F4 that held for
    /// it still gets its `MIN_HOLD`, because letting go sooner would cycle the camera.
    fn leave(&mut self, now: Ms, ctx: Option<&str>, acts: &mut Vec<Act>) {
        let left = |of: &str| ctx.is_none_or(|ctx| ctx == of);
        self.repeats.retain(|of, _| !left(of));
        self.jobs.retain(|job| !left(&job.ctx));
        if let Some(run) = self.run.as_mut().filter(|run| left(&run.owner)) {
            if let Some((key, _)) = run.pressed.take() {
                acts.push(Act::Up(key));
                run.last_up = now;
            }
            run.job = None;
            run.linger = 0;
            if !run.hold.contains(&Key::F4) {
                run.min_hold = 0;
            }
        }
    }

    /// Lets go of everything at once and forgets what waits.
    fn drop_all(&mut self, now: Ms, alert: bool, acts: &mut Vec<Act>) {
        let mut whose: Vec<Ctx> = Vec::new();
        if let Some(run) = self.run.take() {
            if let Some((key, _)) = run.pressed {
                acts.push(Act::Up(key));
            }
            for key in run.hold[..run.down].iter().rev() {
                acts.push(Act::Up(*key));
            }
            self.quiet_until = now + GAP;
            whose.push(run.owner);
        }
        whose.extend(self.jobs.drain(..).map(|job| job.ctx));
        whose.extend(self.repeats.drain().map(|(ctx, _)| ctx));
        if alert {
            let mut told: Vec<Ctx> = Vec::new();
            for ctx in whose {
                if !told.contains(&ctx) {
                    acts.push(Act::Alert(ctx.clone()));
                    told.push(ctx);
                }
            }
        }
    }

    /// Puts the next tap of a repeating key in line, one at a time: a tap that still waits is not
    /// joined by another, so nothing is left to send when the key comes up.
    fn repeat(&mut self, now: Ms) {
        self.repeats.retain(|_, repeat| now < repeat.end);
        let mut ready: Vec<(Ctx, Stroke)> = Vec::new();
        for (ctx, repeat) in &mut self.repeats {
            if now >= repeat.next {
                repeat.next += repeat.every;
                if repeat.next <= now {
                    repeat.next = now + repeat.every;
                }
                if !self.jobs.iter().any(|job| job.ctx == *ctx) {
                    ready.push((ctx.clone(), repeat.stroke.clone()));
                }
            }
        }
        ready.sort_by(|a, b| a.0.cmp(&b.0));
        for (ctx, stroke) in ready {
            self.wait(ctx, stroke, true);
        }
    }

    /// Makes the strokes, one at a time and in order (K-R1), as far as the time allows. Returns
    /// when to come back.
    fn advance(&mut self, now: Ms, acts: &mut Vec<Act>) -> Option<Ms> {
        loop {
            let Some(run) = &mut self.run else {
                if self.jobs.is_empty() {
                    return None;
                }
                if now < self.quiet_until {
                    return Some(self.quiet_until);
                }
                let job = self.jobs.pop_front()?;
                self.run = Some(Run {
                    hold: job.stroke.hold.clone(),
                    down: 0,
                    since: now,
                    pressed: None,
                    owner: job.ctx.clone(),
                    last_up: 0,
                    linger: 0,
                    min_hold: if job.stroke.hold.is_empty() {
                        0
                    } else {
                        MIN_HOLD
                    },
                    job: Some(job),
                });
                continue;
            };

            if let Some(job) = &run.job {
                let through = job.stroke.mode == Mode::Through;
                if let Some((key, since)) = run.pressed {
                    let held = through && !job.let_go;
                    let end = since + if held { limit(&job.stroke) } else { TAP };
                    if now < end {
                        return Some(end);
                    }
                    acts.push(Act::Up(key));
                    run.pressed = None;
                    run.last_up = now;
                    run.linger = if through { 0 } else { LINGER };
                    run.job = None;
                    if held {
                        // Held past its limit: what waits behind it is as old as it is.
                        self.jobs.clear();
                    }
                    continue;
                }
                if run.down < run.hold.len() {
                    acts.push(Act::Down(run.hold[run.down]));
                    run.down += 1;
                    run.since = now;
                    return Some(now);
                }
                if !run.hold.is_empty() && now < run.since + LEAD {
                    return Some(run.since + LEAD);
                }
                acts.push(Act::Down(job.stroke.key));
                run.pressed = Some((job.stroke.key, now));
                return Some(now);
            }

            // The hold keys linger. A stroke with the same ones uses them as they are.
            if !run.hold.is_empty() {
                if let Some(next) = self.jobs.front() {
                    if next.stroke.hold == run.hold {
                        if now < run.last_up + GAP {
                            return Some(run.last_up + GAP);
                        }
                        run.owner = next.ctx.clone();
                        run.min_hold = MIN_HOLD;
                        run.job = self.jobs.pop_front();
                        continue;
                    }
                }
                let end = (run.since + run.min_hold).max(run.last_up + run.linger);
                if now < end {
                    return Some(end);
                }
            }
            for key in run.hold[..run.down].iter().rev() {
                acts.push(Act::Up(*key));
            }
            self.run = None;
            self.quiet_until = now + GAP;
        }
    }
}
