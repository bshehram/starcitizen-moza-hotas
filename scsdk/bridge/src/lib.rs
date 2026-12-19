//! scbridge: CIG's telemetry client, printed as lines of JSON for our Python services
//! (plan T1000, sections 7.3 and 7.4).
//!
//! Everything that talks to the game is CIG's `sc-telemetry-client` at the pinned commit (R-S1):
//! this crate opens no socket. It never triggers a game action (R-S4). The passphrase lives only
//! inside CIG's `Passphrase` type, which never shows it (R-S3).
//!
//! - [`profile`] finds the passphrase in the game's profile or `user.cfg`, opening a file only
//!   when its write time or size changed (R-S7).
//! - [`supervisor`] runs CIG's game task, spawns it again only with a passphrase not yet refused
//!   (R-S6), and prints the lines.
//! - [`wire`] makes the lines: a frame as JSON from the descriptor of `scsdk/proto/` (R-S5).
//! - [`addr`] refuses an `--addr` that is not loopback, before any connect.

pub mod addr;
pub mod dump;
pub mod profile;
pub mod sample;
pub mod sha256;
pub mod supervisor;
pub mod wire;

/// This program's version, in the `hello` line.
pub const BRIDGE_VERSION: &str = env!("CARGO_PKG_VERSION");
/// The SDK tag of `scsdk/sdk_manifest.json` at the build.
pub const SDK_TAG: &str = env!("SCBRIDGE_SDK_TAG");
/// The SDK commit of `scsdk/sdk_manifest.json` at the build (Cargo.toml's `rev`, held equal by
/// `tools/scsdk.py check`).
pub const SDK_COMMIT: &str = env!("SCBRIDGE_SDK_COMMIT");
/// The schema package of the protos.
pub const SCHEMA: &str = env!("SCBRIDGE_SCHEMA");
