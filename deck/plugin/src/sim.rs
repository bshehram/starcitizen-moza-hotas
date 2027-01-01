//! A PC that is not there: a clock that moves only when told, a keyboard that only records, a
//! window in front and keys of the user's own that are set by hand. `--plan` and the tests run on
//! it; nothing in it can reach Windows.

use std::cell::{Ref, RefCell};
use std::collections::BTreeSet;
use std::rc::Rc;

use crate::gate::{Front, Gate, KeyState, Sender};
use crate::runner::{Clock, Runner};
use crate::sched::{Event, Ms};
use crate::stroke::{Key, VK_ANY_ALT};

pub const VK_LEFT_ALT: u16 = 0xa4;
pub const VK_RIGHT_ALT: u16 = 0xa5;

/// One key action, as the keyboard got it.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Sent {
    pub at: Ms,
    pub key: Key,
    pub down: bool,
}

/// The line `--dry` and `--plan` print for a key action: `350 up f4`.
pub fn line(at: Ms, key: Key, down: bool) -> String {
    format!("{at} {} {}", if down { "down" } else { "up" }, key.name())
}

#[derive(Default)]
struct World {
    now: Ms,
    away: bool,
    /// Keys that are down and not by this program, as virtual keys.
    others: BTreeSet<u16>,
    ours: BTreeSet<Key>,
    sent: Vec<Sent>,
    deaf: bool,
}

/// Every copy is the same PC.
#[derive(Clone, Default)]
pub struct Sim(Rc<RefCell<World>>);

pub type SimRunner = Runner<Sim, Sim, Sim, Sim>;

impl Sim {
    /// The game in front, no key down, the clock at 0.
    pub fn new() -> Sim {
        Sim::default()
    }

    pub fn runner(&self) -> SimRunner {
        Runner::new(
            self.clone(),
            Gate::new(self.clone(), self.clone(), self.clone()),
        )
    }

    pub fn set_front(&self, front: bool) {
        self.0.borrow_mut().away = !front;
    }

    pub fn front(&self) -> bool {
        !self.0.borrow().away
    }

    /// A key goes down or up that is not this program's doing.
    pub fn set_other(&self, vk: u16, down: bool) {
        let mut world = self.0.borrow_mut();
        if down {
            world.others.insert(vk);
        } else {
            world.others.remove(&vk);
        }
    }

    pub fn other(&self, vk: u16) -> bool {
        self.0.borrow().others.contains(&vk)
    }

    /// While deaf, the keyboard takes nothing, as Windows behind a lock screen.
    pub fn set_deaf(&self, deaf: bool) {
        self.0.borrow_mut().deaf = deaf;
    }

    /// The keys this program has down.
    pub fn ours(&self) -> Vec<Key> {
        self.0.borrow().ours.iter().copied().collect()
    }

    pub fn sent(&self) -> Ref<'_, Vec<Sent>> {
        Ref::map(self.0.borrow(), |world| &world.sent)
    }

    pub fn lines(&self) -> Vec<String> {
        let sent = self.sent();
        sent.iter().map(|s| line(s.at, s.key, s.down)).collect()
    }

    /// Moves the clock to `to`, with every tick the runner asks for on the way. `late` says how
    /// many ms after its time the next tick comes.
    pub fn run_to(&self, runner: &mut SimRunner, to: Ms, mut late: impl FnMut() -> Ms) {
        let mut ticks = 0;
        while let Some(due) = runner.due().filter(|due| *due <= to) {
            let now = self.0.borrow().now;
            self.0.borrow_mut().now = now.max((due + late()).min(to));
            runner.tick();
            ticks += 1;
            assert!(ticks < 1_000_000, "the runner asks for a tick without end");
        }
        let mut world = self.0.borrow_mut();
        world.now = world.now.max(to);
    }

    /// The same, on time.
    pub fn play(&self, runner: &mut SimRunner, script: impl IntoIterator<Item = (Ms, Event)>) {
        for (at, event) in script {
            self.run_to(runner, at, || 0);
            runner.feed(event);
        }
    }

    /// On until nothing is left to do. No stroke lasts a minute: what still asks for a tick by then
    /// holds a key that it never lets go of.
    pub fn finish(&self, runner: &mut SimRunner) {
        let end = self.0.borrow().now + 60_000;
        while let Some(due) = runner.due() {
            assert!(due < end, "left down: {:?}", self.ours());
            self.run_to(runner, due, || 0);
        }
    }
}

impl Clock for Sim {
    fn now(&self) -> Ms {
        self.0.borrow().now
    }
}

impl Sender for Sim {
    fn send(&mut self, key: Key, down: bool) -> bool {
        let mut world = self.0.borrow_mut();
        if world.deaf {
            return false;
        }
        let at = world.now;
        world.sent.push(Sent { at, key, down });
        if down {
            world.ours.insert(key);
        } else {
            world.ours.remove(&key);
            world.others.remove(&key.state_vk());
        }
        true
    }
}

impl Front for Sim {
    fn game_in_front(&mut self) -> bool {
        self.front()
    }
}

impl KeyState for Sim {
    fn is_down(&mut self, vk: u16) -> bool {
        let world = self.0.borrow();
        let down = |vk: u16| {
            world.others.contains(&vk) || world.ours.iter().any(|key| key.state_vk() == vk)
        };
        match vk {
            VK_ANY_ALT => down(VK_LEFT_ALT) || down(VK_RIGHT_ALT),
            vk => down(vk),
        }
    }
}
