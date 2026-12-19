//! `scbridge-mock`: a fake game for the Python side's tests, around CIG's `MockServer`.
//!
//! ```text
//! scbridge-mock [--frames N] [--replay CAPTURE] [--interval-ms MS] [--after freeze|end|abort|hang]
//!               [--corrupt I,J,...] [--passphrase-file FILE] [--actions N]
//! ```
//!
//! It binds a free port on 127.0.0.1 and prints `{"t":"mock","addr":"127.0.0.1:PORT"}`; when its
//! stdin closes it prints `{"t":"counters",...}` (the calls it received, `trigger_calls` among
//! them) and exits. The frames are `scbridge::sample::invented_frames` unless `--replay` names a
//! capture file. The passphrase it requires is read from a file, never from the command line.

use std::time::Duration;

use sc_telemetry_mock::MockServer;

fn usage(e: &str) -> ! {
    eprintln!("scbridge-mock: {e}");
    std::process::exit(2)
}

fn main() {
    let mut frames = 100usize;
    let mut replay = None;
    let mut interval = 20u64;
    let mut after = "freeze".to_owned();
    let mut corrupt: Vec<usize> = Vec::new();
    let mut passphrase = None;
    let mut actions = 0usize;
    let mut argv = std::env::args().skip(1);
    while let Some(flag) = argv.next() {
        let mut value = || argv.next().unwrap_or_else(|| usage(&format!("{flag} needs a value")));
        match flag.as_str() {
            "--frames" => frames = value().parse().unwrap_or_else(|_| usage("--frames is a number")),
            "--replay" => replay = Some(value()),
            "--interval-ms" => interval = value().parse().unwrap_or_else(|_| usage("--interval-ms is a number")),
            "--after" => after = value(),
            "--corrupt" => {
                corrupt = value().split(',').map(|i| i.trim().parse().unwrap_or_else(|_| usage("--corrupt is numbers"))).collect()
            }
            "--passphrase-file" => {
                let text = std::fs::read_to_string(value()).unwrap_or_else(|_| usage("the passphrase file is not readable"));
                passphrase = Some(text.trim().to_owned());
            }
            "--actions" => actions = value().parse().unwrap_or_else(|_| usage("--actions is a number")),
            _ => usage(&format!("unknown flag {flag}")),
        }
    }
    let runtime = tokio::runtime::Builder::new_current_thread().enable_all().build().expect("a runtime");
    runtime.block_on(async move {
        let mut builder = MockServer::builder().interval(Duration::from_millis(interval));
        builder = match &replay {
            Some(path) => builder.replay_file(path),
            None => builder.frames(scbridge::sample::invented_frames(frames)),
        };
        builder = match after.as_str() {
            "freeze" => builder.freeze(),
            "end" => builder.end_stream(),
            "abort" => builder.abort(),
            "hang" => builder.hang(),
            _ => usage("--after is freeze, end, abort or hang"),
        };
        if !corrupt.is_empty() {
            builder = builder.corrupt_frames(corrupt);
        }
        if let Some(passphrase) = passphrase {
            builder = builder.passphrase(passphrase);
        }
        let names: Vec<String> = (0..actions).map(|i| format!("invented_action_{i}")).collect();
        builder = builder.actions(names.iter().map(|n| (n.as_str(), "invented")));
        let mock = builder.start().await;
        println!("{}", serde_json::json!({"t": "mock", "addr": mock.addr().to_string()}));
        let (tx, rx) = tokio::sync::oneshot::channel::<()>();
        std::thread::spawn(move || {
            let _ = std::io::copy(&mut std::io::stdin().lock(), &mut std::io::sink());
            let _ = tx.send(());
        });
        let _ = rx.await;
        let c = mock.counters();
        println!(
            "{}",
            serde_json::json!({"t": "counters", "stream_opens": c.stream_opens, "list_actions_calls": c.list_actions_calls.len(),
                               "trigger_calls": c.trigger_calls.len(), "frames_sent": c.frames_sent,
                               "frames_corrupted": c.frames_corrupted, "rejected_calls": c.rejected_calls})
        );
    });
}
