//! The bridge as a program, against CIG's mock: the lines of a clean run, R-S3's canary, R-S4,
//! R-S8 and `facts`. Every passphrase here is invented.

mod common;

use std::io::Read;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::time::{Duration, Instant};

use common::{check_line, is_state, wait_for, MockThread, Scratch};

const BRIDGE: &str = env!("CARGO_BIN_EXE_scbridge");

struct Running {
    child: Child,
    lines: mpsc::Receiver<String>,
    stdout_bytes: std::sync::Arc<std::sync::Mutex<Vec<u8>>>,
    stderr: std::thread::JoinHandle<Vec<u8>>,
    args: Vec<String>,
}

fn start(args: &[&str]) -> Running {
    let args: Vec<String> = args.iter().map(|a| (*a).to_owned()).collect();
    let mut child = Command::new(BRIDGE)
        .args(&args)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("the bridge starts");
    let mut stdout = child.stdout.take().expect("stdout");
    let mut stderr = child.stderr.take().expect("stderr");
    let (tx, lines) = mpsc::channel();
    let stdout_bytes = std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
    let kept = std::sync::Arc::clone(&stdout_bytes);
    std::thread::spawn(move || {
        let mut pending = Vec::new();
        let mut buf = [0u8; 65536];
        loop {
            let n = match stdout.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => n,
            };
            kept.lock().unwrap().extend_from_slice(&buf[..n]);
            pending.extend_from_slice(&buf[..n]);
            while let Some(end) = pending.iter().position(|b| *b == b'\n') {
                let line: Vec<u8> = pending.drain(..=end).collect();
                let text = String::from_utf8(line).expect("stdout is UTF-8");
                let _ = tx.send(text.trim_end_matches('\n').to_owned());
            }
        }
        assert!(pending.is_empty(), "stdout ended in the middle of a line");
    });
    let stderr = std::thread::spawn(move || {
        let mut all = Vec::new();
        let _ = stderr.read_to_end(&mut all);
        all
    });
    Running { child, lines, stdout_bytes, stderr, args }
}

impl Running {
    /// Closes stdin and returns how long the bridge took to exit, and its stdout and stderr bytes.
    fn close(mut self, lines: &mut Vec<serde_json::Value>) -> (Duration, Vec<u8>, Vec<u8>) {
        drop(self.child.stdin.take());
        let closed = Instant::now();
        let status = loop {
            if let Some(status) = self.child.try_wait().expect("wait") {
                break status;
            }
            if closed.elapsed() > Duration::from_secs(10) {
                let _ = self.child.kill();
                panic!("the bridge did not exit after stdin closed");
            }
            std::thread::sleep(Duration::from_millis(10));
        };
        let took = closed.elapsed();
        assert!(status.success(), "the bridge exited with {status:?}");
        let stderr = self.stderr.join().expect("stderr thread");
        while let Ok(line) = self.lines.recv_timeout(Duration::from_millis(200)) {
            lines.push(check_line(&line));
        }
        let stdout = self.stdout_bytes.lock().unwrap().clone();
        (took, stdout, stderr)
    }
}

#[test]
fn a_clean_run_prints_the_closed_lines_and_ends_when_stdin_closes() {
    let live = Scratch::new("clean");
    live.profile("invented-clean-words", 5);
    let mock = MockThread::start(|b| {
        b.frames(scbridge::sample::invented_frames(200))
            .passphrase("invented-clean-words")
            .actions([("invented_action", "invented")])
    });
    let run = start(&["run", "--live", live.0.to_str().unwrap(), "--addr", &mock.addr, "--fields", "text"]);
    let mut lines = Vec::new();
    wait_for(&run.lines, &mut lines, Duration::from_secs(15), "a clean run", |l| {
        l.iter().filter(|v| v["t"] == "frame" && v["gap"] == 0).count() >= 5
            && l.iter().any(|v| v["t"] == "contract" && v["revision"] == scbridge::sample::CONTRACT_REVISION)
    });
    let (took, _, _) = run.close(&mut lines);
    // R-S8: within 2 s of stdin closing.
    assert!(took < Duration::from_secs(2), "the bridge took {took:?} to exit");
    assert_eq!(lines[0]["t"], "hello");
    assert_eq!(lines[0]["sdk_commit"], &scbridge::SDK_COMMIT[..12]);
    let first = |p: &dyn Fn(&serde_json::Value) -> bool| lines.iter().position(|v| p(v)).expect("seen");
    let connecting = first(&|v| is_state(v, "connecting"));
    let connected = first(&|v| is_state(v, "connected"));
    let frame = first(&|v| v["t"] == "frame");
    assert!(connecting < connected && connected < frame, "the order of a clean run: {lines:?}");
    assert_eq!(lines[connecting]["attempt"], 0);
    assert_eq!(lines[connected]["auth"], "profile");
    assert_eq!(lines[connected]["actions"], 1);
    let contract = lines.iter().find(|v| v["t"] == "contract" && v["revision"] == 3).unwrap();
    assert_eq!(contract["details"]["title"], "Invented Contract");
    let f = &lines[frame];
    assert!(f["fields"]["heart_rate"]["v"].is_number(), "the catalog's fields: {f}");
    assert!(f["frame"]["header"]["sequence"].as_u64().unwrap() >= 1001);
    assert!(!lines.iter().any(|v| is_state(v, "disconnected")), "a clean run disconnected: {lines:?}");
    let counters = mock.finish();
    assert!(counters.trigger_calls.is_empty(), "R-S4: the bridge triggered {:?}", counters.trigger_calls);
}

#[test]
fn the_canary_passphrase_is_in_no_output_and_the_bridge_recovers_from_a_refusal() {
    // R-S3: a refusal, then the profile rewritten with the right passphrase, then frames; the
    // canary is in no byte of stdout, stderr, the capture file, the arguments or the environment.
    const CANARY: &str = "canary-quokka-zephyr-marmot";
    let live = Scratch::new("canary");
    let file = live.profile("wrong-invented-words", 30);
    let mock = MockThread::start(|b| b.frames(scbridge::sample::invented_frames(500)).passphrase(CANARY));
    let capture = live.0.join("capture.bin");
    let run = start(&["run", "--live", live.0.to_str().unwrap(), "--addr", &mock.addr, "--fields", "text",
                      "--capture", capture.to_str().unwrap()]);
    let mut lines = Vec::new();
    wait_for(&run.lines, &mut lines, Duration::from_secs(10), "unauthenticated", |l| l.iter().any(|v| is_state(v, "unauthenticated")));
    std::fs::write(&file, std::fs::read_to_string(&file).unwrap().replace("wrong-invented-words", CANARY)).unwrap();
    wait_for(&run.lines, &mut lines, Duration::from_secs(10), "frames after the fix", |l| {
        l.iter().filter(|v| v["t"] == "frame").count() >= 3
    });
    let args = run.args.join(" ");
    let (_, stdout, stderr) = run.close(&mut lines);
    let counters = mock.finish();
    assert!(counters.trigger_calls.is_empty(), "R-S4");
    assert!(counters.rejected_calls >= 1, "the first passphrase was refused");
    let needle = CANARY.as_bytes();
    let holds = |hay: &[u8]| hay.windows(needle.len()).any(|w| w == needle);
    assert!(!holds(&stdout), "the canary is in stdout");
    assert!(!holds(&stderr), "the canary is in stderr");
    let captured = std::fs::read(&capture).expect("the capture file");
    assert!(!captured.is_empty() && !holds(&captured), "the capture file");
    assert!(!args.contains(CANARY), "the arguments");
    assert!(std::env::vars().all(|(k, v)| !k.contains(CANARY) && !v.contains(CANARY)), "the environment");
    // The refusal and the recovery are said in words.
    let unauth = lines.iter().position(|v| is_state(v, "unauthenticated")).unwrap();
    let back = lines.iter().rposition(|v| is_state(v, "connected")).unwrap();
    assert!(unauth < back);
}

#[test]
fn the_source_names_no_call_that_presses_a_game_action() {
    // R-S4, by name: neither CIG's function nor the generated client's method appears in src/.
    let mut files = Vec::new();
    common::sources(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src"), &mut files);
    assert!(files.len() >= 6, "the sources are found: {files:?}");
    for file in files {
        let text = std::fs::read_to_string(&file).unwrap();
        for name in ["trigger_game_action", "TriggerGameAction", "triggergameaction"] {
            assert!(!text.contains(name), "{} names {name}", file.display());
        }
    }
}

#[test]
fn facts_print_one_line_with_the_length_and_shape_and_no_character() {
    let live = Scratch::new("facts");
    live.profile("QZXJK-VWYBF-HGQ", 0);
    let out = Command::new(BRIDGE).args(["facts", "--live", live.0.to_str().unwrap()]).output().expect("runs");
    assert!(out.status.success());
    let text = String::from_utf8(out.stdout).unwrap();
    assert_eq!(text.lines().count(), 1, "{text}");
    let v: serde_json::Value = serde_json::from_str(text.trim()).unwrap();
    assert_eq!(v["t"], "facts");
    assert_eq!(v["profile"], "read");
    assert_eq!(v["passphrase"]["found"], true);
    assert_eq!(v["passphrase"]["source"], "profile");
    assert_eq!(v["passphrase"]["length"], 15);
    assert_eq!(v["passphrase"]["generated_shape"], false);
    for c in "QZXJKVWYBFHG".chars() {
        assert!(!text.contains(c), "facts show {c:?}: {text}");
    }
    let none = Scratch::new("facts-none");
    let out = Command::new(BRIDGE).args(["facts", "--live", none.0.to_str().unwrap()]).output().expect("runs");
    let v: serde_json::Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(v["profile"], "missing");
    assert_eq!(v["passphrase"]["found"], false);
}

#[test]
fn no_passphrase_is_said_and_nothing_is_dialled() {
    let live = Scratch::new("none");
    let mock = MockThread::start(|b| b.frames(scbridge::sample::invented_frames(10)));
    let run = start(&["run", "--live", live.0.to_str().unwrap(), "--addr", &mock.addr]);
    let mut lines = Vec::new();
    wait_for(&run.lines, &mut lines, Duration::from_secs(10), "no-passphrase", |l| l.iter().any(|v| is_state(v, "no-passphrase")));
    let (took, _, _) = run.close(&mut lines);
    assert!(took < Duration::from_secs(2));
    assert_eq!(lines.iter().find(|v| is_state(v, "no-passphrase")).unwrap()["profile"], "missing");
    let counters = mock.finish();
    assert_eq!(counters.stream_opens + counters.list_actions_calls.len() + counters.rejected_calls, 0, "a call with no passphrase");
}
