//! The supervisor of plan 7.4: ours and small, on CIG's game task, modelled on StarDeck's
//! `game.rs`.
//!
//! CIG's task connects, backs off, refuses to retry after `Unauthenticated` and latches the
//! contract. This loop finds the passphrase (`profile`), spawns the task, prints what the task
//! publishes, and, as CIG's docs prescribe, aborts the task and spawns a new one with
//! `after_rejection: true` when a passphrase not yet refused turns up (R-S6). It ends when `stop`
//! completes (stdin closed, R-S8).

use std::future::Future;
use std::io::{self, Write};
use std::path::PathBuf;
use std::time::Duration;

use prost::Message;
use sc_telemetry_client::{stream, ConnectionStatus, GameTask, Passphrase, Receivers};

use crate::profile::{Finder, Found};
use crate::wire;

/// How often the passphrase is looked for (a look opens a file only when it changed).
pub const LOOK_EVERY: Duration = Duration::from_secs(5);

/// How long after the start CIG's task retries sooner (`fast_until`): the bridge is started when
/// the game starts.
pub const FAST_FOR: Duration = Duration::from_secs(60);

/// At most this many refused passphrases are remembered (inside CIG's type).
const REFUSED_KEPT: usize = 8;

/// Where the lines go: stdout in the program, a channel in tests.
pub trait Sink {
    /// Writes one line (no newline in it). An error ends the run.
    fn line(&mut self, line: &str) -> io::Result<()>;
}

/// stdout, flushed per line.
pub struct Stdout;

impl Sink for Stdout {
    fn line(&mut self, line: &str) -> io::Result<()> {
        let mut out = io::stdout().lock();
        out.write_all(line.as_bytes())?;
        out.write_all(b"\n")?;
        out.flush()
    }
}

/// A channel of lines, for tests.
impl Sink for tokio::sync::mpsc::UnboundedSender<String> {
    fn line(&mut self, line: &str) -> io::Result<()> {
        self.send(line.to_owned()).map_err(|_| io::Error::other("the reader is gone"))
    }
}

/// What to run.
pub struct Options {
    /// The game's address, `127.0.0.1:2942` by default.
    pub addr: String,
    /// Print CIG's catalog fields with each frame (`--fields text`).
    pub fields: bool,
    /// Write each printed frame to this capture file (CIG's format: length-delimited frames).
    pub capture: Option<PathBuf>,
    /// Once the capture file holds this many bytes no more frames are written to it (one warning
    /// on stderr); frames go on being printed. `None`: no cap. So the file ends at most one frame
    /// past it.
    pub capture_max: Option<u64>,
    /// How often to look for the passphrase.
    pub look_every: Duration,
}

fn emit<S: Sink>(sink: &mut S, line: &str) -> io::Result<()> {
    if line.len() > wire::MAX_LINE {
        tracing::warn!(bytes = line.len(), "a line over 256 KiB was not printed");
        return Ok(());
    }
    sink.line(line)
}

struct Session {
    task: GameTask,
    rx: Receivers,
    auth: &'static str,
    attempt: u32,
    last_seq: Option<u64>,
    last_contract: Option<u32>,
}

impl Drop for Session {
    fn drop(&mut self) {
        self.task.abort();
    }
}

fn spawn(addr: &str, found: &Found, after_rejection: bool, fast_until: Option<tokio::time::Instant>) -> Session {
    let (senders, rx) = stream::channels();
    let task = stream::spawn(
        stream::Dial {
            addr: addr.to_owned(),
            passphrase: Some(found.passphrase.clone()),
            after_rejection,
            fast_until,
        },
        senders,
    );
    Session { task, rx, auth: found.source.word(), attempt: 0, last_seq: None, last_contract: None }
}

/// Waits for a change on `rx`; `false` when its sender is gone; never completes with no receiver.
async fn changed<T>(rx: Option<&mut tokio::sync::watch::Receiver<T>>) -> bool {
    match rx {
        Some(rx) => rx.changed().await.is_ok(),
        None => std::future::pending().await,
    }
}

/// Runs until `stop` completes or the sink fails.
pub async fn run<S: Sink>(options: Options, mut finder: Finder, mut sink: S, stop: impl Future<Output = ()>) -> io::Result<()> {
    emit(&mut sink, &wire::hello())?;
    let mut capture = match &options.capture {
        Some(path) => Some(io::BufWriter::new(std::fs::File::create(path)?)),
        None => None,
    };
    tokio::pin!(stop);
    let fast_until = Some(tokio::time::Instant::now() + FAST_FOR);
    let mut look = tokio::time::interval(options.look_every);
    look.set_missed_tick_behavior(tokio::time::MissedTickBehavior::Delay);

    let mut session: Option<Session> = None;
    let mut current: Option<Found> = None;
    let mut refused: Vec<Passphrase> = Vec::new();
    let mut rejected_last = false;
    let mut said_none: Option<&'static str> = None;
    let mut captured: u64 = 0;
    let mut said_full = false;

    loop {
        let (status_rx, frames_rx, contract_rx) = match session.as_mut() {
            Some(s) => (Some(&mut s.rx.status), Some(&mut s.rx.frames), Some(&mut s.rx.contract)),
            None => (None, None, None),
        };
        tokio::select! {
            biased;
            () = &mut stop => break,
            _ = look.tick() => {
                let seen = finder.look();
                match seen.found {
                    Some(found) => {
                        said_none = None;
                        let same = current.as_ref().is_some_and(|c| c.passphrase == found.passphrase);
                        if !same && !refused.contains(&found.passphrase) {
                            // A passphrase not refused yet: a new task, after CIG's gap if the
                            // last one was refused.
                            drop(session.take());
                            session = Some(spawn(&options.addr, &found, rejected_last, fast_until));
                            current = Some(found);
                            rejected_last = false;
                        }
                    }
                    None => {
                        let word = seen.profile.word();
                        if session.is_none() && said_none != Some(word) {
                            emit(&mut sink, &wire::no_passphrase(word))?;
                            said_none = Some(word);
                        }
                    }
                }
            }
            open = changed(status_rx) => {
                if !open {
                    // CIG's task ended on its own (a panic): look again and spawn anew.
                    tracing::warn!("the game task ended");
                    session = None;
                    current = None;
                    continue;
                }
                let s = session.as_mut().expect("live");
                let status = s.rx.status.borrow_and_update().clone();
                match status {
                    ConnectionStatus::Connecting => {
                        emit(&mut sink, &wire::connecting(s.auth, s.attempt))?;
                        s.attempt = s.attempt.saturating_add(1);
                    }
                    ConnectionStatus::Connected => {
                        let actions = s.rx.actions.borrow().as_ref().map_or(0, |a| a.len());
                        emit(&mut sink, &wire::connected(s.auth, actions))?;
                        s.last_seq = None;
                        let latch = s.rx.contract.borrow_and_update().clone();
                        s.last_contract = Some(latch.current().map_or(0, |c| c.revision));
                        match wire::contract(latch.current()) {
                            Ok(line) => emit(&mut sink, &line)?,
                            Err(e) => tracing::warn!(error = %e, "a contract was not printed"),
                        }
                    }
                    ConnectionStatus::Disconnected { .. } => {
                        // Every change to it is an event: the start state is never a change, and a
                        // `Connecting` the watch channel coalesced away still leaves this one.
                        if let Some(line) = wire::disconnected_line(&status) {
                            emit(&mut sink, &line)?;
                        }
                    }
                    ConnectionStatus::Unauthenticated => {
                        emit(&mut sink, &wire::unauthenticated(s.auth))?;
                        if let Some(found) = current.take() {
                            refused.push(found.passphrase);
                            if refused.len() > REFUSED_KEPT {
                                refused.remove(0);
                            }
                        }
                        rejected_last = true;
                        session = None;
                    }
                    ConnectionStatus::Stale => {}
                }
            }
            open = changed(frames_rx) => {
                if !open {
                    // CIG's task ended on its own (a panic): look again and spawn anew.
                    tracing::warn!("the game task ended");
                    session = None;
                    current = None;
                    continue;
                }
                let s = session.as_mut().expect("live");
                let frame = s.rx.frames.borrow_and_update().clone();
                let Some(frame) = frame else { continue };
                let seq = frame.header.as_ref().map_or(0, |h| h.sequence);
                let gap = wire::gap(s.last_seq, seq);
                match wire::frame(gap, &frame, options.fields) {
                    Ok(line) if line.len() <= wire::MAX_LINE => {
                        sink.line(&line)?;
                        s.last_seq = Some(seq);
                        if let Some(out) = capture.as_mut() {
                            if options.capture_max.is_some_and(|max| captured >= max) {
                                if !said_full {
                                    tracing::warn!(bytes = captured, "the capture file reached --capture-max-bytes: no more frames are written to it");
                                    said_full = true;
                                }
                            } else {
                                let record = frame.encode_length_delimited_to_vec();
                                out.write_all(&record)?;
                                out.flush()?;
                                captured += record.len() as u64;
                            }
                        }
                    }
                    // Not printed: its sequence number counts in the next frame's gap.
                    Ok(line) => tracing::warn!(bytes = line.len(), seq, "a frame over 256 KiB was not printed"),
                    Err(e) => tracing::warn!(error = %e, seq, "a frame was not printed"),
                }
            }
            open = changed(contract_rx) => {
                if !open {
                    // CIG's task ended on its own (a panic): look again and spawn anew.
                    tracing::warn!("the game task ended");
                    session = None;
                    current = None;
                    continue;
                }
                let s = session.as_mut().expect("live");
                let latch = s.rx.contract.borrow_and_update().clone();
                let revision = latch.current().map_or(0, |c| c.revision);
                if s.last_contract != Some(revision) {
                    s.last_contract = Some(revision);
                    match wire::contract(latch.current()) {
                        Ok(line) => emit(&mut sink, &line)?,
                        Err(e) => tracing::warn!(error = %e, "a contract was not printed"),
                    }
                }
            }
        }
    }
    drop(session);
    Ok(())
}
