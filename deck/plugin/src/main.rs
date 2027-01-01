//! The program the Stream Deck app starts: its arguments, its socket, and the one place where the
//! real keyboard is connected.
//!
//! `sckeys --dry ...` prints each key action as a line (`350 up f4`) and sends nothing; it takes
//! the game to be in front and no key of the user's to be down.
//! `sckeys --dry --plan <layout.json>` prints the key actions of every stroke in the file.
//! Exit codes: 0 done, 1 the socket failed, 2 refused (arguments, a layout that cannot be read).

use std::io::{self, Read, Write};
use std::net::{Shutdown, TcpStream};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::mpsc::{channel, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, Instant};

use sckeys::gate::{Front, Gate, KeyState, Sender};
use sckeys::plan;
use sckeys::protocol::{self, Incoming, Launch};
use sckeys::runner::{Clock, Runner};
use sckeys::sched::{Event, Ms};
use sckeys::sim;
use sckeys::stroke::Key;
use tungstenite::protocol::Role;
use tungstenite::{Message, WebSocket};

#[cfg(all(windows, feature = "real-keys", not(test)))]
mod send;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let dry = args.iter().any(|arg| arg == "--dry");
    if let Some(at) = args.iter().position(|arg| arg == "--plan") {
        return match args.get(at + 1).map(|file| show_plan(Path::new(file))) {
            Some(Ok(())) => ExitCode::SUCCESS,
            Some(Err(why)) => refuse(&why),
            None => refuse("--plan needs a file"),
        };
    }
    let launch = match Launch::from_args(&args) {
        Ok(launch) => launch,
        Err(why) => return refuse(&why),
    };
    let clock = Wall(Instant::now());
    if dry {
        let gate = Gate::new(Printer(clock), DryDesk, DryDesk);
        return serve(&launch, Runner::new(clock, gate));
    }
    real(&launch, clock)
}

/// The one place where the real sender is made.
#[cfg(all(windows, feature = "real-keys", not(test)))]
fn real(launch: &Launch, clock: Wall) -> ExitCode {
    let gate = Gate::new(send::Keyboard, send::Window::default(), send::Keys);
    serve(launch, Runner::new(clock, gate))
}

#[cfg(not(all(windows, feature = "real-keys", not(test))))]
fn real(_: &Launch, _: Wall) -> ExitCode {
    refuse("this build cannot press keys (package.py makes one that can): give it --dry")
}

fn refuse(why: &str) -> ExitCode {
    eprintln!("sckeys: {why}");
    ExitCode::from(2)
}

fn show_plan(file: &Path) -> Result<(), String> {
    let text = std::fs::read_to_string(file).map_err(|error| error.to_string())?;
    let layout = serde_json::from_str(&text).map_err(|error| error.to_string())?;
    print!("{}", plan::plan(&layout)?);
    Ok(())
}

#[derive(Clone, Copy)]
struct Wall(Instant);

impl Clock for Wall {
    fn now(&self) -> Ms {
        self.0.elapsed().as_millis() as Ms
    }
}

/// `--dry`: a keyboard that prints.
struct Printer(Wall);

impl Sender for Printer {
    fn send(&mut self, key: Key, down: bool) -> bool {
        let mut out = io::stdout().lock();
        // Nobody reading the lines is no reason to stop letting keys go.
        let _ = writeln!(out, "{}", sim::line(self.0.now(), key, down));
        let _ = out.flush();
        true
    }
}

struct DryDesk;

impl Front for DryDesk {
    fn game_in_front(&mut self) -> bool {
        true
    }
}

impl KeyState for DryDesk {
    fn is_down(&mut self, _: u16) -> bool {
        false
    }
}

/// The plugin's own folder: the program sits at its top.
fn folder() -> PathBuf {
    let program = std::env::current_exe().unwrap_or_default();
    program.parent().map(Path::to_path_buf).unwrap_or_default()
}

/// One socket for two threads: each write is whole before the next starts.
#[derive(Clone)]
struct Link {
    stream: Arc<TcpStream>,
    writing: Arc<Mutex<()>>,
}

impl Read for Link {
    fn read(&mut self, into: &mut [u8]) -> io::Result<usize> {
        (&*self.stream).read(into)
    }
}

impl Write for Link {
    fn write(&mut self, from: &[u8]) -> io::Result<usize> {
        let _turn = self.writing.lock().unwrap_or_else(|held| held.into_inner());
        (&*self.stream).write_all(from)?;
        Ok(from.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        (&*self.stream).flush()
    }
}

fn serve<S: Sender, F: Front, K: KeyState>(
    launch: &Launch,
    runner: Runner<Wall, S, F, K>,
) -> ExitCode {
    match talk(launch, runner) {
        Ok(()) => ExitCode::SUCCESS,
        Err(why) => {
            eprintln!("sckeys: {why}");
            ExitCode::from(1)
        }
    }
}

/// Talks with the app until it closes the socket. This thread runs the strokes and never waits for
/// the socket: reading and writing have a thread each, so an app that hangs cannot hold a key down.
fn talk<S: Sender, F: Front, K: KeyState>(
    launch: &Launch,
    mut runner: Runner<Wall, S, F, K>,
) -> Result<(), String> {
    let stream = TcpStream::connect(("127.0.0.1", launch.port)).map_err(|e| e.to_string())?;
    stream.set_nodelay(true).map_err(|e| e.to_string())?;
    let link = Link {
        stream: Arc::new(stream),
        writing: Arc::default(),
    };
    let url = format!("ws://127.0.0.1:{}", launch.port);
    let (mut inbox, _) = tungstenite::client(url, link.clone()).map_err(|e| e.to_string())?;
    inbox
        .send(Message::text(launch.registration()))
        .map_err(|e| e.to_string())?;

    let (to_app, outgoing) = channel::<String>();
    let mut outbox = WebSocket::from_raw_socket(link.clone(), Role::Client, None);
    thread::spawn(move || {
        for message in outgoing {
            if outbox.send(Message::text(message)).is_err() {
                break;
            }
        }
    });
    let (from_app, incoming) = channel::<String>();
    thread::spawn(move || {
        while let Ok(message) = inbox.read() {
            match message {
                Message::Text(text) if from_app.send(text.to_string()).is_err() => break,
                Message::Close(_) => break,
                _ => {}
            }
        }
    });

    let folder = folder();
    let say = |message: String| {
        // The app gone is seen where its messages come in.
        let _ = to_app.send(message);
    };
    say(protocol::log(concat!(
        "SC Keys ",
        env!("CARGO_PKG_VERSION"),
        " is ready"
    )));
    loop {
        let message = match runner.due() {
            None => incoming.recv().map_err(|_| RecvTimeoutError::Disconnected),
            Some(due) => {
                incoming.recv_timeout(Duration::from_millis(due.saturating_sub(runner.now())))
            }
        };
        match message {
            Ok(message) => match protocol::read(&message) {
                Incoming::Event(event) => runner.feed(event),
                Incoming::Show { ctx, cell } => {
                    protocol::face(&ctx, &cell, &folder)
                        .into_iter()
                        .for_each(&say);
                }
                Incoming::Bad { ctx, why } => {
                    say(protocol::alert(&ctx));
                    say(protocol::log(&format!("SC Keys refused a setting: {why}")));
                }
                Incoming::Nothing => {}
            },
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => {
                runner.feed(Event::SocketClosed);
                break;
            }
        }
        // Whatever came in, a look or a release that is due is not put off by it.
        if runner.due().is_some_and(|due| due <= runner.now()) {
            runner.tick();
        }
        for ctx in runner.take_alerts() {
            say(protocol::alert(&ctx));
        }
        if let Some(why) = runner.take_refusal() {
            say(protocol::log(&format!("SC Keys sent nothing: {why:?}")));
        }
    }
    let _ = link.stream.shutdown(Shutdown::Both);
    Ok(())
}

#[cfg(test)]
#[path = "../tests/program/talk.rs"]
mod tests;
