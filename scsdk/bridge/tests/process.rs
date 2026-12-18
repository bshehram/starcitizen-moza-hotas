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

#[test]
fn the_bridge_ends_within_2_s_of_stdin_closing_also_when_nobody_reads_its_stdout() {
    // R-S8, review T1008 F1: a full stdout pipe blocks the run in a write, where it never sees the
    // stop; the stdin thread ends the process anyway. stdout is held open and never read; stderr
    // goes nowhere, so it cannot fill.
    let live = Scratch::new("unread");
    live.profile("invented-unread-words", 5);
    let mock = MockThread::start(|b| {
        b.frames(scbridge::sample::invented_frames(100_000))
            .interval(Duration::from_millis(1))
            .passphrase("invented-unread-words")
    });
    let mut child = Command::new(BRIDGE)
        .args(["run", "--live", live.0.to_str().unwrap(), "--addr", &mock.addr, "--fields", "text"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("the bridge starts");
    let stdout = child.stdout.take().expect("stdout");
    // Long enough to connect and fill the pipe many times over (a frame line with the catalog's
    // fields is some kilobytes, a pipe's buffer a few).
    let deadline = Instant::now() + Duration::from_secs(15);
    while mock_frames(&mock) < 50 {
        assert!(Instant::now() < deadline, "the mock never sent 50 frames");
        std::thread::sleep(Duration::from_millis(50));
    }
    std::thread::sleep(Duration::from_millis(500));
    drop(child.stdin.take());
    let closed = Instant::now();
    let status = loop {
        if let Some(status) = child.try_wait().expect("wait") {
            break status;
        }
        if closed.elapsed() > Duration::from_secs(10) {
            let _ = child.kill();
            panic!("the bridge did not exit after stdin closed with its stdout unread");
        }
        std::thread::sleep(Duration::from_millis(10));
    };
    let took = closed.elapsed();
    drop(stdout);
    assert!(took < Duration::from_secs(2), "the bridge took {took:?} to exit");
    assert!(status.success(), "the bridge exited with {status:?}");
    assert!(mock.finish().trigger_calls.is_empty());
}

fn mock_frames(mock: &MockThread) -> usize {
    mock.counters().frames_sent
}

#[test]
fn an_addr_that_is_not_loopback_is_refused_before_anything_is_printed() {
    // The lead's ruling on review T1008, F2: the passphrase goes where --addr points.
    let live = Scratch::new("far");
    live.profile("invented-far-words", 5);
    for (addr, word) in [("10.0.0.5:2942", "addr-not-loopback"), ("http://example.com:2942", "addr-not-loopback"),
                         ("http://user@127.0.0.1:2942", "addr-malformed"), ("127.0.0.1:", "addr-malformed")] {
        let started = Instant::now();
        let out = Command::new(BRIDGE)
            .args(["run", "--live", live.0.to_str().unwrap(), "--addr", addr])
            .stdin(Stdio::piped())
            .output()
            .expect("runs");
        assert!(started.elapsed() < Duration::from_secs(2), "{addr}: the refusal waited");
        assert_eq!(out.status.code(), Some(2), "{addr}");
        assert!(out.stdout.is_empty(), "{addr}: printed {:?}", String::from_utf8_lossy(&out.stdout));
        let stderr = String::from_utf8(out.stderr).unwrap();
        assert!(stderr.starts_with(&format!("scbridge: {word}:")), "{addr}: {stderr}");
        assert!(scbridge::addr::ADDR_REFUSALS.contains(&word));
        assert!(!stderr.contains(addr), "{addr}: the address is printed");
    }
}

// -- stage S2b: layout, the capture's cap, dump ---------------------------------------------

#[test]
fn layout_prints_the_descriptors_messages_and_enums() {
    use prost_reflect::Kind;
    let out = Command::new(BRIDGE).arg("layout").stdin(Stdio::null()).output().expect("runs");
    assert!(out.status.success());
    let text = String::from_utf8(out.stdout).unwrap();
    assert_eq!(text.lines().count(), 1, "one line");
    let v: serde_json::Value = serde_json::from_str(text.trim_end()).expect("the layout line is JSON");
    assert_eq!(v["t"], "layout");
    assert_eq!(v["schema"], scbridge::SCHEMA);
    assert_eq!(v["frame"], scbridge::wire::FRAME_MESSAGE);
    assert_eq!(v["contract"], scbridge::wire::CONTRACT_MESSAGE);
    assert_eq!(v["hash"], &scbridge::sha256::hex(scbridge::wire::DESCRIPTOR)[..16]);
    let mut keys: Vec<&str> = v.as_object().unwrap().keys().map(String::as_str).collect();
    keys.sort_unstable();
    assert_eq!(keys, ["contract", "enums", "frame", "hash", "messages", "schema", "t"]);
    let prefix = format!("{}.", scbridge::SCHEMA);
    let pool = &*scbridge::wire::POOL;
    let messages = v["messages"].as_object().unwrap();
    let wanted: Vec<_> = pool.all_messages().filter(|m| m.full_name().starts_with(&prefix)).collect();
    assert_eq!(messages.len(), wanted.len(), "every message of the schema");
    // Declaration order: the line's keys come in the pool's order.
    let order: Vec<&str> = text.match_indices("\":[").map(|(i, _)| {
        let start = text[..i].rfind('"').unwrap() + 1;
        &text[start..i]
    }).collect();
    assert_eq!(order, wanted.iter().map(|m| m.full_name()).collect::<Vec<_>>());
    for m in &wanted {
        let fields = messages[m.full_name()].as_array().unwrap_or_else(|| panic!("{}", m.full_name()));
        let names: Vec<(String, u64)> = fields.iter().map(|f| (f["name"].as_str().unwrap().to_owned(), f["number"].as_u64().unwrap())).collect();
        let want: Vec<(String, u64)> = m.fields().map(|f| (f.name().to_owned(), u64::from(f.number()))).collect();
        assert_eq!(names, want, "{}", m.full_name());
        for (f, d) in fields.iter().zip(m.fields()) {
            let mut k: Vec<&str> = f.as_object().unwrap().keys().map(String::as_str).collect();
            k.sort_unstable();
            assert_eq!(k, ["name", "number", "oneof", "optional", "repeated", "type", "type_name"]);
            assert_eq!(f["optional"], d.field_descriptor_proto().proto3_optional(), "{}", d.full_name());
            assert_eq!(f["repeated"], d.is_list(), "{}", d.full_name());
            let type_name = match d.kind() { Kind::Message(x) => x.full_name().to_owned(), Kind::Enum(x) => x.full_name().to_owned(), _ => String::new() };
            assert_eq!(f["type_name"], type_name, "{}", d.full_name());
        }
    }
    let field = |message: &str, name: &str| -> serde_json::Value {
        messages[&format!("{prefix}{message}")].as_array().unwrap().iter().find(|f| f["name"] == name).cloned()
            .unwrap_or_else(|| panic!("{message}.{name}"))
    };
    let mode = field("ActorState", "operator_mode");
    assert_eq!((&mode["optional"], &mode["type"], &mode["type_name"]),
               (&serde_json::json!(true), &serde_json::json!("enum"), &serde_json::json!("sc.game.telemetry.v1.ActorOperatorMode")));
    assert!(mode["oneof"].is_null(), "a proto3 optional's own oneof is null: {mode}");
    let faces = field("VehicleShields", "faces");
    assert_eq!((&faces["repeated"], &faces["type"]), (&serde_json::json!(true), &serde_json::json!("float")));
    let shields = field("VehicleState", "shields");
    assert_eq!(shields["type"], "message");
    let flag = pool.get_message_by_name(&format!("{prefix}VehicleState")).unwrap()
        .get_field_by_name("shields").unwrap().field_descriptor_proto().proto3_optional();
    assert_eq!(shields["optional"], flag);
    // The brief names `GearState`, which the pinned protos (sc-5.0.4) do not have: the gear's
    // enum is VehicleComponentDeploymentState (VehicleFlightState.gear).
    let gear = field("VehicleFlightState", "gear");
    let name = format!("{prefix}VehicleComponentDeploymentState");
    assert_eq!(gear["type_name"], name.as_str());
    let deployment = pool.get_enum_by_name(&name).expect("the gear's enum");
    let zero = deployment.get_value(0).expect("value 0");
    assert_eq!(v["enums"][&name]["0"], zero.name());
    assert!(zero.name().starts_with("VEHICLE_COMPONENT_DEPLOYMENT_STATE_"), "the full value name: {}", zero.name());
    let enums = v["enums"].as_object().unwrap();
    assert_eq!(enums.len(), pool.all_enums().filter(|e| e.full_name().starts_with(&prefix)).count());
}

/// The records of a capture file: each record's length in bytes, its varint included.
fn records(bytes: &[u8]) -> Vec<usize> {
    let mut at = 0;
    let mut out = Vec::new();
    while at < bytes.len() {
        let mut rest = &bytes[at..];
        let before = rest.len();
        let len = prost::encoding::decode_varint(&mut rest).expect("a length") as usize;
        let size = before - rest.len() + len;
        out.push(size);
        at += size;
    }
    assert_eq!(at, bytes.len(), "the capture ends at a record's end");
    out
}

fn frame_lines(stdout: &[u8]) -> Vec<String> {
    stdout.split(|b| *b == b'\n').map(|l| String::from_utf8(l.to_vec()).unwrap())
        .filter(|l| l.starts_with("{\"t\":\"frame\"")).collect()
}

#[test]
fn the_capture_stops_at_its_cap_and_every_frame_is_still_printed() {
    let live = Scratch::new("cap");
    live.profile("invented-cap-words", 5);
    let mock = MockThread::start(|b| b.frames(scbridge::sample::invented_frames(400)).passphrase("invented-cap-words"));
    let capture = live.0.join("capture.bin");
    let run = start(&["run", "--live", live.0.to_str().unwrap(), "--addr", &mock.addr, "--capture", capture.to_str().unwrap(),
                      "--capture-max-bytes", "2000"]);
    let mut lines = Vec::new();
    wait_for(&run.lines, &mut lines, Duration::from_secs(15), "80 frames", |l| l.iter().filter(|v| v["t"] == "frame").count() >= 80);
    let (_, stdout, stderr) = run.close(&mut lines);
    let bytes = std::fs::read(&capture).expect("the capture file");
    let sizes = records(&bytes);
    let last = *sizes.last().expect("a record");
    assert!(bytes.len() <= 2000 + last && bytes.len() - last < 2000, "{} bytes in {} records", bytes.len(), sizes.len());
    let printed = frame_lines(&stdout).len();
    assert!(printed > sizes.len() + 20, "frames go on being printed: {printed} printed, {} captured", sizes.len());
    let warnings = String::from_utf8_lossy(&stderr).matches("--capture-max-bytes").count();
    assert_eq!(warnings, 1, "one warning: {}", String::from_utf8_lossy(&stderr));
    for bad in ["0", "-5", "x", "2.5"] {
        let out = Command::new(BRIDGE).args(["run", "--live", live.0.to_str().unwrap(), "--capture", capture.to_str().unwrap(),
                                             "--capture-max-bytes", bad]).stdin(Stdio::null()).output().unwrap();
        assert_eq!(out.status.code(), Some(2), "--capture-max-bytes {bad}");
        assert!(out.stdout.is_empty());
    }
}

#[test]
fn dump_prints_a_runs_capture_as_the_run_printed_it() {
    let live = Scratch::new("dump");
    live.profile("invented-dump-words", 5);
    let mock = MockThread::start(|b| b.frames(scbridge::sample::invented_frames(300)).passphrase("invented-dump-words"));
    let capture = live.0.join("capture.bin");
    let run = start(&["run", "--live", live.0.to_str().unwrap(), "--addr", &mock.addr, "--fields", "none",
                      "--capture", capture.to_str().unwrap()]);
    let mut lines = Vec::new();
    wait_for(&run.lines, &mut lines, Duration::from_secs(15), "40 frames", |l| l.iter().filter(|v| v["t"] == "frame").count() >= 40);
    let (_, stdout, _) = run.close(&mut lines);
    let ran = frame_lines(&stdout);
    let out = Command::new(BRIDGE).args(["dump", "--capture", capture.to_str().unwrap(), "--fields", "none"])
        .stdin(Stdio::null()).output().expect("runs");
    assert!(out.status.success(), "{:?}", String::from_utf8_lossy(&out.stderr));
    let text = String::from_utf8(out.stdout).unwrap();
    let all: Vec<&str> = text.lines().collect();
    assert_eq!(check_line(all[0])["t"], "hello");
    for line in &all {
        check_line(line);
    }
    let dumped: Vec<&str> = all[1..].to_vec();
    assert_eq!(dumped.len(), ran.len(), "as many frames as the run printed");
    let seq = |line: &str| -> u64 { serde_json::from_str::<serde_json::Value>(line).unwrap()["frame"]["header"]["sequence"].as_u64().unwrap() };
    let by_seq: std::collections::HashMap<u64, &str> = ran.iter().map(|l| (seq(l), l.as_str())).collect();
    for line in &dumped {
        assert_eq!(Some(line), by_seq.get(&seq(line)), "the dump's line differs from the run's");
    }
    // Every frame of the run, so the gaps came out the same too.
    assert!(dumped.iter().map(|l| seq(l)).eq(ran.iter().map(|l| seq(l))));
}

#[test]
fn dump_stops_after_the_whole_frames_of_a_file_cut_short() {
    use prost::Message;
    let live = Scratch::new("cut");
    let frames = scbridge::sample::invented_frames(5);
    let mut bytes = Vec::new();
    let mut ends = Vec::new();
    for frame in &frames {
        bytes.extend_from_slice(&frame.encode_length_delimited_to_vec());
        ends.push(bytes.len());
    }
    let file = live.0.join("cut.bin");
    std::fs::write(&file, &bytes[..ends[1] + (ends[2] - ends[1]) / 2]).unwrap();
    let out = Command::new(BRIDGE).args(["dump", "--capture", file.to_str().unwrap()]).stdin(Stdio::null()).output().unwrap();
    assert_eq!(out.status.code(), Some(1));
    let text = String::from_utf8(out.stdout).unwrap();
    let lines: Vec<serde_json::Value> = text.lines().map(check_line).collect();
    assert_eq!(lines.len(), 3, "hello and two frames: {text}");
    assert_eq!(lines[2]["frame"]["header"]["sequence"], 1002);
    assert_eq!(lines[2]["gap"], 0);
    assert_eq!(String::from_utf8(out.stderr).unwrap().lines().count(), 1);
    // The whole file: every frame, exit 0.
    std::fs::write(&file, &bytes[..ends[4]]).unwrap();
    let whole = Command::new(BRIDGE).args(["dump", "--capture", file.to_str().unwrap()]).stdin(Stdio::null()).output().unwrap();
    assert!(whole.status.success());
    assert_eq!(String::from_utf8(whole.stdout).unwrap().lines().count(), 6);
}
