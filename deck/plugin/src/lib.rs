//! SC Keys: everything but the real keyboard. The program (`main.rs`) adds the socket and, only in
//! a build with the feature `real-keys`, the real sender (`send.rs`).
//!
//! The names K-R1 to K-R12 in the comments are the plugin's requirements; `src/tests.rs` has a
//! test named after each.

pub mod gate;
pub mod plan;
pub mod protocol;
pub mod runner;
pub mod sched;
pub mod sim;
pub mod stroke;

#[cfg(test)]
mod tests;
