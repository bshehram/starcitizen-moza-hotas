//! `scbridge`: CIG's telemetry client, printed as lines of JSON (plan T1000, 7.3).
//!
//! ```text
//! scbridge run --live <LIVE folder> [--addr 127.0.0.1:2942] [--fields none|text] [--capture <file>]
//! scbridge facts --live <LIVE folder>
//! scbridge version
//! ```
//!
//! stdout carries the lines of 7.3 and nothing else; log lines go to stderr. `run` ends when stdin
//! closes, so a bridge never outlives the service that started it. A console program that opens
//! no window of its own (the service starts it with `CREATE_NO_WINDOW`). Exit 0 at a clean end, 1
//! when stdout or the capture file fails, 2 for a usage mistake.

use std::path::PathBuf;
use std::process::ExitCode;

use scbridge::profile::{facts_line, Finder};
use scbridge::supervisor::{self, Options, Stdout};
use scbridge::wire;

const USAGE: &str = "usage: scbridge run --live <LIVE folder> [--addr HOST:PORT] [--fields none|text] [--capture FILE]\n       scbridge facts --live <LIVE folder>\n       scbridge version";

struct Args {
    command: String,
    live: Option<PathBuf>,
    addr: String,
    fields: bool,
    capture: Option<PathBuf>,
}

fn parse(mut argv: impl Iterator<Item = std::ffi::OsString>) -> Result<Args, String> {
    let command = argv.next().and_then(|c| c.into_string().ok()).ok_or("no command")?;
    let mut args = Args { command, live: None, addr: "127.0.0.1:2942".to_owned(), fields: false, capture: None };
    while let Some(flag) = argv.next() {
        let flag = flag.into_string().map_err(|_| "a flag that is not text")?;
        let mut value = || argv.next().ok_or(format!("{flag} needs a value"));
        match flag.as_str() {
            "--live" => args.live = Some(PathBuf::from(value()?)),
            "--capture" => args.capture = Some(PathBuf::from(value()?)),
            "--addr" => args.addr = value()?.into_string().map_err(|_| "--addr is not text")?,
            "--fields" => {
                args.fields = match value()?.to_str() {
                    Some("text") => true,
                    Some("none") => false,
                    _ => return Err("--fields is none or text".to_owned()),
                }
            }
            _ => return Err(format!("unknown flag {flag}")),
        }
    }
    Ok(args)
}

fn logging() {
    use tracing_subscriber::filter::{LevelFilter, Targets};
    use tracing_subscriber::prelude::*;
    // Fixed: no environment variable can raise the level to the transport's trace output.
    let filter = Targets::new()
        .with_default(LevelFilter::WARN)
        .with_target("scbridge", LevelFilter::INFO)
        .with_target("sc_telemetry_client", LevelFilter::INFO);
    tracing_subscriber::registry()
        .with(tracing_subscriber::fmt::layer().with_writer(std::io::stderr).with_ansi(false))
        .with(filter)
        .init();
}

fn main() -> ExitCode {
    let args = match parse(std::env::args_os().skip(1)) {
        Ok(args) => args,
        Err(e) => {
            eprintln!("scbridge: {e}\n{USAGE}");
            return ExitCode::from(2);
        }
    };
    match args.command.as_str() {
        "version" => {
            println!("{}", wire::hello());
            ExitCode::SUCCESS
        }
        "facts" => {
            let Some(live) = args.live else {
                eprintln!("scbridge: facts needs --live\n{USAGE}");
                return ExitCode::from(2);
            };
            println!("{}", facts_line(&Finder::new(live).look()));
            ExitCode::SUCCESS
        }
        "run" => {
            let Some(live) = args.live else {
                eprintln!("scbridge: run needs --live\n{USAGE}");
                return ExitCode::from(2);
            };
            logging();
            run(Options { addr: args.addr, fields: args.fields, capture: args.capture, look_every: supervisor::LOOK_EVERY }, live)
        }
        _ => {
            eprintln!("scbridge: unknown command\n{USAGE}");
            ExitCode::from(2)
        }
    }
}

fn run(options: Options, live: PathBuf) -> ExitCode {
    let runtime = match tokio::runtime::Builder::new_current_thread().enable_all().build() {
        Ok(runtime) => runtime,
        Err(e) => {
            eprintln!("scbridge: no runtime ({e})");
            return ExitCode::from(1);
        }
    };
    // stdin closed (or failing) is the end: read it on a thread of its own until EOF.
    let (closed_tx, closed_rx) = tokio::sync::oneshot::channel::<()>();
    std::thread::spawn(move || {
        let mut sink = [0u8; 256];
        let mut stdin = std::io::stdin().lock();
        loop {
            match std::io::Read::read(&mut stdin, &mut sink) {
                Ok(0) | Err(_) => break,
                Ok(_) => {}
            }
        }
        let _ = closed_tx.send(());
    });
    let stop = async {
        let _ = closed_rx.await;
    };
    let result = runtime.block_on(supervisor::run(options, Finder::new(live), Stdout, stop));
    // Do not wait for CIG's task to wind down: the process ends here.
    runtime.shutdown_background();
    match result {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            tracing::warn!(kind = ?e.kind(), "the bridge stopped: output failed");
            ExitCode::from(1)
        }
    }
}
