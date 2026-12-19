//! Shared parts of the bridge's tests: a scratch LIVE folder, CIG's mock on a thread of its own,
//! and the check of every line against the closed sets of plan 7.3. Every passphrase is invented.
#![allow(dead_code)]

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::mpsc;
use std::time::{Duration, Instant, SystemTime};

use sc_telemetry_mock::{Counters, MockServer, MockServerBuilder};
use scbridge::wire::{AUTHS, PROFILES, STATES, WHYS};
use serde_json::Value;

pub struct Scratch(pub PathBuf);

impl Scratch {
    pub fn new(name: &str) -> Self {
        let dir = std::env::temp_dir().join(format!("scbridge-test-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).expect("temp dir is writable");
        Self(dir)
    }

    /// Writes the passphrase into client 0's default profile, with a write time `age_secs` ago.
    pub fn profile(&self, passphrase: &str, age_secs: u64) -> PathBuf {
        let dir = self.0.join("USER").join("Client").join("0").join("Profiles").join("default");
        fs::create_dir_all(&dir).expect("profile dir is writable");
        let file = dir.join("attributes.xml");
        fs::write(
            &file,
            format!("<Attributes Version=\"35\">\n <Attr name=\"GameTelemetryPassphrase\" value=\"{passphrase}\"/>\n</Attributes>\n"),
        )
        .expect("profile is writable");
        let when = SystemTime::now() - Duration::from_secs(age_secs);
        fs::File::options().write(true).open(&file).and_then(|h| h.set_modified(when)).expect("mtime");
        file
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

/// CIG's mock, run on a thread of its own so that a test can block on a child process.
pub struct MockThread {
    pub addr: String,
    live: std::sync::Arc<std::sync::Mutex<Option<Counters>>>,
    stop: Option<mpsc::Sender<()>>,
    done: Option<std::thread::JoinHandle<Counters>>,
}

impl MockThread {
    pub fn start(build: impl FnOnce(MockServerBuilder) -> MockServerBuilder + Send + 'static) -> Self {
        let (addr_tx, addr_rx) = mpsc::channel();
        let (stop_tx, stop_rx) = mpsc::channel::<()>();
        let live = std::sync::Arc::new(std::sync::Mutex::new(None));
        let shared = std::sync::Arc::clone(&live);
        let done = std::thread::spawn(move || {
            let runtime = tokio::runtime::Builder::new_current_thread().enable_all().build().expect("runtime");
            runtime.block_on(async move {
                let mock = build(MockServer::builder()).start().await;
                addr_tx.send(mock.addr().to_string()).expect("addr");
                while stop_rx.try_recv() == Err(mpsc::TryRecvError::Empty) {
                    *shared.lock().expect("counters") = Some(mock.counters());
                    tokio::time::sleep(Duration::from_millis(20)).await;
                }
                mock.counters()
            })
        });
        let addr = addr_rx.recv_timeout(Duration::from_secs(10)).expect("the mock starts");
        Self { addr, live, stop: Some(stop_tx), done: Some(done) }
    }

    /// The mock's counters as of its last look (every 20 ms), while it runs.
    pub fn counters(&self) -> Counters {
        self.live.lock().expect("counters").clone().unwrap_or_default()
    }

    pub fn finish(mut self) -> Counters {
        let _ = self.stop.take().expect("once").send(());
        self.done.take().expect("once").join().expect("the mock thread")
    }
}

impl Drop for MockThread {
    fn drop(&mut self) {
        if let Some(stop) = self.stop.take() {
            let _ = stop.send(());
        }
    }
}

fn keys(v: &Value) -> Vec<&str> {
    let mut k: Vec<&str> = v.as_object().expect("an object").keys().map(String::as_str).collect();
    k.sort_unstable();
    k
}

/// Checks one stdout line against the closed sets of plan 7.3; returns it parsed.
pub fn check_line(line: &str) -> Value {
    assert!(line.len() <= scbridge::wire::MAX_LINE, "a line over 256 KiB");
    let v: Value = serde_json::from_str(line).unwrap_or_else(|e| panic!("not JSON ({e}): {line}"));
    let word = |key: &str| v[key].as_str().unwrap_or_else(|| panic!("{key} is not a word: {line}")).to_owned();
    let is_uint = |key: &str| v[key].is_u64();
    match word("t").as_str() {
        "hello" => assert_eq!(keys(&v), ["bridge", "fields", "schema", "sdk_commit", "sdk_tag", "t"], "{line}"),
        "frame" => {
            assert!(is_uint("gap") && v["frame"].is_object(), "{line}");
            let k = keys(&v);
            assert!(k == ["frame", "gap", "t"] || k == ["fields", "frame", "gap", "t"], "{line}");
        }
        "contract" => {
            assert_eq!(keys(&v), ["details", "revision", "t"], "{line}");
            assert!(is_uint("revision") && (v["details"].is_null() || v["details"].is_object()), "{line}");
        }
        "status" => {
            let state = word("state");
            assert!(STATES.contains(&state.as_str()), "{line}");
            let k = keys(&v);
            match state.as_str() {
                "connecting" => assert!(k == ["attempt", "auth", "state", "t"] && is_uint("attempt") && AUTHS.contains(&word("auth").as_str()), "{line}"),
                "connected" => assert!(k == ["actions", "auth", "state", "t"] && is_uint("actions") && AUTHS.contains(&word("auth").as_str()), "{line}"),
                "unauthenticated" => assert!(k == ["auth", "state", "t"] && AUTHS.contains(&word("auth").as_str()), "{line}"),
                "no-passphrase" => assert!(k == ["profile", "state", "t"] && PROFILES.contains(&word("profile").as_str()), "{line}"),
                "disconnected" => {
                    assert!(WHYS.contains(&word("why").as_str()), "{line}");
                    assert!(k == ["state", "t", "why"] || (k == ["code", "state", "t", "why"] && is_uint("code")), "{line}");
                }
                _ => unreachable!(),
            }
        }
        other => panic!("a line of type {other}: {line}"),
    }
    v
}

/// Whether a parsed line is a status line in `state`.
pub fn is_state(v: &Value, state: &str) -> bool {
    v["t"] == "status" && v["state"] == state
}

/// Reads lines from `rx` until `done` holds for the lines so far, or panics after `within`.
pub fn wait_for(rx: &mpsc::Receiver<String>, lines: &mut Vec<Value>, within: Duration, what: &str, done: impl Fn(&[Value]) -> bool) {
    let deadline = Instant::now() + within;
    while !done(lines) {
        let left = deadline.saturating_duration_since(Instant::now());
        match rx.recv_timeout(left) {
            Ok(line) => lines.push(check_line(&line)),
            Err(_) => panic!("never saw {what} within {within:?}; lines: {lines:?}"),
        }
    }
}

/// The source files of the bridge.
pub fn sources(dir: &Path, out: &mut Vec<PathBuf>) {
    for entry in fs::read_dir(dir).expect("src/ is readable").flatten() {
        let path = entry.path();
        if path.is_dir() {
            sources(&path, out);
        } else {
            out.push(path);
        }
    }
}
