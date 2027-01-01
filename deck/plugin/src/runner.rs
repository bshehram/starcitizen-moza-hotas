//! The core and the gate, run by a clock: each event goes to the core, each key action through the
//! gate, and what the gate refuses goes back to the core before anything else is sent.

use std::panic::{catch_unwind, AssertUnwindSafe};

use crate::gate::{Front, Gate, KeyState, Refusal, Sender};
use crate::sched::{Act, Core, Ctx, Event, Ms, LOOK, USER_LOOK};

pub trait Clock {
    fn now(&self) -> Ms;
}

pub struct Runner<C: Clock, S: Sender, F: Front, K: KeyState> {
    clock: C,
    pub(crate) core: Core,
    pub(crate) gate: Gate<S, F, K>,
    alerts: Vec<Ctx>,
    refused: Option<Refusal>,
    look_at: Ms,
    user_look_at: Ms,
}

impl<C: Clock, S: Sender, F: Front, K: KeyState> Runner<C, S, F, K> {
    /// Nothing is pressed at the start; what a killed run left down is let go of first (K-R4).
    pub fn new(clock: C, mut gate: Gate<S, F, K>) -> Self {
        gate.sweep();
        Runner {
            clock,
            core: Core::new(),
            gate,
            alerts: Vec::new(),
            refused: None,
            look_at: 0,
            user_look_at: 0,
        }
    }

    pub fn now(&self) -> Ms {
        self.clock.now()
    }

    /// When to call `tick`. None: not before the next event.
    pub fn due(&self) -> Option<Ms> {
        let look = self.gate.holding().then_some(self.look_at);
        let user = self.gate.holding_half().then_some(self.user_look_at);
        self.core.due().into_iter().chain(look).chain(user).min()
    }

    /// The keys and dials that are to show the alert mark.
    pub fn take_alerts(&mut self) -> Vec<Ctx> {
        std::mem::take(&mut self.alerts)
    }

    /// Why the last refused key did not go down.
    pub fn take_refusal(&mut self) -> Option<Refusal> {
        self.refused.take()
    }

    pub fn tick(&mut self) {
        let now = self.clock.now();
        if self.gate.holding() && now >= self.look_at {
            self.look_at = now + LOOK;
            self.gate.settle();
            if !self.gate.in_front() {
                return self.feed(Event::FocusLost);
            }
        }
        if self.gate.holding_half() && now >= self.user_look_at {
            self.user_look_at = now + USER_LOOK;
            if self.gate.user_clash() {
                return self.feed(Event::UserClash);
            }
        }
        self.feed(Event::Tick);
    }

    pub fn feed(&mut self, event: Event) {
        let mut next = Some(event);
        while let Some(event) = next.take() {
            let now = self.clock.now();
            let Ok(acts) = catch_unwind(AssertUnwindSafe(|| self.core.step(now, event))) else {
                // The core cannot be trusted any more: let go of everything, start with a new one.
                self.gate.release_all();
                self.core = Core::new();
                return;
            };
            for act in acts {
                match act {
                    Act::Up(key) => self.gate.up(key),
                    Act::Alert(ctx) => self.alerts.push(ctx),
                    Act::Down(key) => {
                        if !self.gate.holding() {
                            self.look_at = now + LOOK;
                            self.user_look_at = now + USER_LOOK;
                        }
                        next = Some(match self.gate.down(key) {
                            Ok(()) => Event::Tick,
                            Err(why) => {
                                self.refused = Some(why);
                                Event::Refused
                            }
                        });
                    }
                }
            }
        }
    }
}
