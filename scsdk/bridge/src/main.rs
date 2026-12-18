//! `scbridge`: CIG's telemetry client, printed as lines of JSON (plan T1000, 7.3).
//!
//! ```text
//! scbridge run --live <LIVE folder> [--addr 127.0.0.1:2942] [--fields none|text] [--capture <file> [--capture-max-bytes N]]
//! scbridge facts --live <LIVE folder>
//! scbridge layout
//! scbridge dump --capture <file> [--fields none|text]
//! scbridge version
//! ```
//!
//! stdout carries the lines of 7.3 and nothing else; log lines go to stderr. `run` ends when stdin
//! closes, so a bridge never outlives the service that started it. A console program that opens
//! no window of its own (the service starts it with `CREATE_NO_WINDOW`). Exit 0 at a clean end, 1
//! when stdout or the capture file fails, 2 for a usage mistake (and for an `--addr` that is not
//! loopback: `scbridge: addr-not-loopback: ...` or `addr-malformed` on stderr, nothing on stdout).
//! After stdin closes the process ends within 1 s even when a write to a full stdout holds the
//! run, with exit 0.

use std::path::PathBuf;
use std::process::ExitCode;

use scbridge::profile::{facts_line, Finder};
use scbridge::supervisor::{self, Options, Stdout};
use scbridge::wire;

/// How long after stdin closes the process ends even when the run has not stopped (R-S8: 2 s).
const HARD_STOP: std::time::Duration = std::time::Duration::from_millis(1000);

const USAGE: &str = "usage: scbridge run --live <LIVE folder> [--addr HOST:PORT] [--fields none|text] [--capture FILE [--capture-max-bytes N]]\n       scbridge facts --live <LIVE folder>\n       scbridge layout\n       scbridge dump --capture FILE [--fields none|text]\n       scbridge version";

struct Args {
    command: String,
    live: Option<PathBuf>,
    addr: String,
    fields: bool,
    capture: Option<PathBuf>,
    capture_max: Option<u64>,
}

fn parse(mut argv: impl Iterator<Item = std::ffi::OsString>) -> Result<Args, String> {
    let command = argv.next().and_then(|c| c.into_string().ok()).ok_or("no command")?;
    let mut args = Args { command, live: None, addr: "127.0.0.1:2942".to_owned(), fields: false, capture: None, capture_max: None };
    while let Some(flag) = argv.next() {
        let flag = flag.into_string().map_err(|_| "a flag that is not text")?;
        let mut value = || argv.next().ok_or(format!("{flag} needs a value"));
        match flag.as_str() {
            "--live" => args.live = Some(PathBuf::from(value()?)),
            "--capture" => args.capture = Some(PathBuf::from(value()?)),
            "--capture-max-bytes" => {
                let n = value()?.to_str().and_then(|v| v.parse::<u64>().ok()).filter(|n| *n > 0);
                args.capture_max = Some(n.ok_or("--capture-max-bytes is a whole number above 0")?);
            }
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
    if args.capture_max.is_some() && (args.command != "run" || args.capture.is_none()) {
        return Err("--capture-max-bytes goes with run --capture".to_owned());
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
        "layout" => {
            println!("{}", wire::layout());
            ExitCode::SUCCESS
        }
        "dump" => {
            let Some(path) = args.capture else {
                eprintln!("scbridge: dump needs --capture\n{USAGE}");
                return ExitCode::from(2);
            };
            dump(&path, args.fields)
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
            // Loopback only, before anything is printed or dialled: the passphrase goes where
            // --addr points. The word is one of addr::ADDR_REFUSALS; the address is not printed.
            if let Err(word) = scbridge::addr::check(&args.addr) {
                eprintln!("scbridge: {word}: --addr is 127.0.0.1, [::1] or localhost with a port");
                return ExitCode::from(2);
            }
            logging();
            run(
                Options {
                    addr: args.addr,
                    fields: args.fields,
                    capture: args.capture,
                    capture_max: args.capture_max,
                    look_every: supervisor::LOOK_EVERY,
                },
                live,
            )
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
    // stdin closed (or failing) is the end: read it on a thread of its own until EOF, tell the run
    // to stop, and end the process after HARD_STOP whatever the run is doing. A run whose stdout
    // (or stderr) nobody reads blocks in a write once the pipe is full, on the runtime's only
    // thread, and never sees the stop (review T1008, F1): the exit from this thread is what keeps
    // R-S8 then. Every line and every capture record is flushed as it is written, so nothing
    // whole is lost; a line cut by the exit is one nobody was reading.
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
        std::thread::sleep(HARD_STOP);
        std::process::exit(0);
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

/// `scbridge dump`: exit 0 at the file's end, 1 when a record is cut short or does not decode
/// (after every whole frame before it), when the file cannot be read or stdout fails.
fn dump(path: &std::path::Path, fields: bool) -> ExitCode {
    use scbridge::dump::End;
    let file = match std::fs::File::open(path) {
        Ok(file) => file,
        Err(e) => {
            eprintln!("scbridge: the capture file cannot be read ({:?})", e.kind());
            return ExitCode::from(1);
        }
    };
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    match scbridge::dump::dump(file, fields, &mut out) {
        End::Clean => ExitCode::SUCCESS,
        End::Cut { record } => {
            eprintln!("scbridge: the capture file ends inside record {record}: the dump stops there");
            ExitCode::from(1)
        }
        End::Undecodable { record, why } => {
            eprintln!("scbridge: record {record} of the capture file does not decode ({why}): the dump stops there");
            ExitCode::from(1)
        }
        End::Read(e) => {
            eprintln!("scbridge: the capture file cannot be read ({:?})", e.kind());
            ExitCode::from(1)
        }
        End::Output(_) => ExitCode::from(1),
    }
}
