//! The gate every key action passes on its way out: the last look before a key goes down, and the
//! list of what is really down.

use crate::stroke::{Key, VK_ANY_ALT};

/// Presses and lets go of keys. The real one is `send.rs`, in the program alone.
pub trait Sender {
    /// False when Windows did not take it.
    fn send(&mut self, key: Key, down: bool) -> bool;
}

/// Is the game the window in front?
pub trait Front {
    fn game_in_front(&mut self) -> bool;
}

/// Which keys are down, whoever pressed them.
pub trait KeyState {
    fn is_down(&mut self, vk: u16) -> bool;
}

/// Why a key did not go down.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Refusal {
    /// The game is not the window in front (K-R6).
    NotInFront,
    /// F4 and Alt would both be this program's (K-R2).
    OwnAltF4,
    /// The user's own Alt or F4 is down, and this would make it Alt + F4 (K-R2).
    UserAltF4,
    /// Windows did not take the key.
    NotSent,
}

pub struct Gate<S: Sender, F: Front, K: KeyState> {
    sender: S,
    front: F,
    state: K,
    /// What this program has down. A key leaves the list when its release was sent, not before.
    held: Vec<Key>,
    /// The ones of `held` that were let go of, but Windows did not take the release.
    owed: Vec<Key>,
}

impl<S: Sender, F: Front, K: KeyState> Gate<S, F, K> {
    pub fn new(sender: S, front: F, state: K) -> Self {
        Gate {
            sender,
            front,
            state,
            held: Vec::new(),
            owed: Vec::new(),
        }
    }

    /// A killed run releases nothing: every key of the table that still reads down is let go of,
    /// before anything else is sent (K-R4).
    pub fn sweep(&mut self) {
        for key in Key::all() {
            if self.state.is_down(key.state_vk()) {
                self.sender.send(key, false);
            }
        }
    }

    pub fn holding(&self) -> bool {
        !self.held.is_empty()
    }

    /// Does it hold one of the two keys that close the game together?
    pub fn holding_half(&self) -> bool {
        self.held.contains(&Key::F4) || self.held.contains(&Key::LALT)
    }

    pub fn in_front(&mut self) -> bool {
        self.front.game_in_front()
    }

    /// Is the user's own key down that would make Alt + F4 of what is held?
    pub fn user_clash(&mut self) -> bool {
        let (f4, alt) = (self.held.contains(&Key::F4), self.held.contains(&Key::LALT));
        self.clash(f4, alt)
    }

    fn clash(&mut self, f4: bool, alt: bool) -> bool {
        (f4 && self.state.is_down(VK_ANY_ALT)) || (alt && self.state.is_down(Key::F4.state_vk()))
    }

    pub fn down(&mut self, key: Key) -> Result<(), Refusal> {
        if !self.in_front() {
            return Err(Refusal::NotInFront);
        }
        // K-R2, the second of its two checks, against what is really held.
        let f4 = key == Key::F4 || self.held.contains(&Key::F4);
        let alt = key == Key::LALT || self.held.contains(&Key::LALT);
        if f4 && alt {
            return Err(Refusal::OwnAltF4);
        }
        if self.clash(f4, alt) {
            return Err(Refusal::UserAltF4);
        }
        if !self.sender.send(key, true) {
            return Err(Refusal::NotSent);
        }
        // A release still owed is not wanted any more, now that the key is asked for again.
        self.owed.retain(|owed| *owed != key);
        if !self.held.contains(&key) {
            self.held.push(key);
        }
        Ok(())
    }

    pub fn up(&mut self, key: Key) {
        if !self.held.contains(&key) {
            return;
        }
        if self.sender.send(key, false) {
            self.held.retain(|held| *held != key);
            self.owed.retain(|owed| *owed != key);
        } else if !self.owed.contains(&key) {
            self.owed.push(key);
        }
    }

    /// Sends again the releases that Windows did not take (behind a lock screen it takes none).
    pub fn settle(&mut self) {
        for key in self.owed.clone() {
            self.up(key);
        }
    }

    pub fn release_all(&mut self) {
        for key in self.held.clone().into_iter().rev() {
            self.up(key);
        }
    }
}

/// However the program ends, short of being killed, nothing stays down (K-R4).
impl<S: Sender, F: Front, K: KeyState> Drop for Gate<S, F, K> {
    fn drop(&mut self) {
        self.release_all();
    }
}
