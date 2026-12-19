//! The supervisor and the descriptor, in this process, against CIG's mock: R-S6 on a paused clock,
//! the four failures of the mock, and the round trip of a full frame. Every passphrase is invented.

mod common;

use std::collections::HashSet;
use std::time::Duration;

use common::{check_line, is_state, Scratch};
use prost::Message;
use prost_reflect::{DynamicMessage, Kind, MessageDescriptor, Value};
use sc_telemetry_mock::{MockServer, MockServerBuilder};
use scbridge::profile::Finder;
use scbridge::supervisor::{self, Options};
use serde_json::Value as Json;
use tokio::sync::{mpsc, oneshot};

struct Bridge {
    lines: mpsc::UnboundedReceiver<String>,
    seen: Vec<Json>,
    stop: Option<oneshot::Sender<()>>,
    done: tokio::task::JoinHandle<std::io::Result<()>>,
}

fn bridge(live: &Scratch, addr: String) -> Bridge {
    bridge_every(live, addr, supervisor::LOOK_EVERY)
}

fn bridge_every(live: &Scratch, addr: String, look_every: Duration) -> Bridge {
    let (tx, lines) = mpsc::unbounded_channel();
    let (stop_tx, stop_rx) = oneshot::channel::<()>();
    let options = Options { addr, fields: false, capture: None, capture_max: None, look_every };
    let finder = Finder::new(live.0.clone());
    let done = tokio::spawn(supervisor::run(options, finder, tx, async move {
        let _ = stop_rx.await;
    }));
    Bridge { lines, seen: Vec::new(), stop: Some(stop_tx), done }
}

impl Bridge {
    /// Reads lines (each checked against the closed sets) until `done` holds, on the real clock.
    async fn until(&mut self, within: Duration, what: &str, done: impl Fn(&[Json]) -> bool) {
        let deadline = std::time::Instant::now() + within;
        while !done(&self.seen) {
            let left = deadline.saturating_duration_since(std::time::Instant::now());
            match tokio::time::timeout(left, self.lines.recv()).await {
                Ok(Some(line)) => self.seen.push(check_line(&line)),
                _ => panic!("never saw {what} within {within:?}: {:?}", self.seen),
            }
        }
    }

    async fn stop(mut self) {
        let _ = self.stop.take().unwrap().send(());
        let ended = tokio::time::timeout(Duration::from_secs(2), self.done).await;
        ended.expect("the run ends within 2 s of its stop").expect("joined").expect("the run ended well");
    }
}

#[tokio::test]
async fn after_a_refusal_no_call_goes_out_until_a_new_passphrase_then_one_connect() {
    // R-S6: 0 calls over 60 s of a paused clock after the refusal; one connect within 7 s of the
    // profile changing.
    let live = Scratch::new("r-s6");
    let file = live.profile("wrong-invented-words", 30);
    let mock = MockServer::builder().frames(scbridge::sample::invented_frames(1000)).passphrase("right-invented-words-now").start().await;
    let mut b = bridge(&live, mock.addr().to_string());
    b.until(Duration::from_secs(10), "unauthenticated", |l| l.iter().any(|v| is_state(v, "unauthenticated"))).await;
    let before = mock.counters();

    tokio::time::pause();
    for _ in 0..60 {
        tokio::time::advance(Duration::from_secs(1)).await;
        tokio::task::yield_now().await;
    }
    let paused = mock.counters();
    assert_eq!(
        (paused.list_actions_calls.len(), paused.stream_opens, paused.rejected_calls),
        (before.list_actions_calls.len(), before.stream_opens, before.rejected_calls),
        "a call went out after the refusal with the same passphrase"
    );
    tokio::time::resume();

    std::fs::write(&file, std::fs::read_to_string(&file).unwrap().replace("wrong-invented-words", "right-invented-words-now")).unwrap();
    let changed = std::time::Instant::now();
    b.until(Duration::from_secs(7), "connected within 7 s", |l| l.iter().any(|v| is_state(v, "connected"))).await;
    assert!(changed.elapsed() < Duration::from_secs(7));
    let after = mock.counters();
    assert_eq!(after.list_actions_calls.len(), before.list_actions_calls.len() + 1, "one connect");
    assert_eq!(after.rejected_calls, before.rejected_calls);
    assert!(after.trigger_calls.is_empty());
    b.stop().await;
}

async fn failure(name: &str, setup: impl FnOnce(MockServerBuilder) -> MockServerBuilder, why: &str) {
    let live = Scratch::new(name);
    live.profile("invented-failure-words", 5);
    let mock = setup(MockServer::builder().frames(scbridge::sample::invented_frames(6)).passphrase("invented-failure-words")).start().await;
    let mut b = bridge(&live, mock.addr().to_string());
    b.until(Duration::from_secs(15), "a disconnect, a later connect and the line after it", |l| {
        l.iter().position(|v| is_state(v, "disconnected")).is_some_and(|d| {
            l[d..].iter().position(|v| is_state(v, "connected")).is_some_and(|c| l.len() > d + c + 1)
        })
    })
    .await;
    let d = b.seen.iter().find(|v| is_state(v, "disconnected")).unwrap().clone();
    assert_eq!(d["why"], why, "{name}: {d}");
    // Plan 7.3: the contract line comes right after each connect, the reconnect's too (M5 of
    // review T1008: on a reconnect CIG's latch holds the same revision, so only the connect
    // prints it).
    let mut connects = 0;
    for (i, v) in b.seen.iter().enumerate() {
        if let (true, Some(next)) = (is_state(v, "connected"), b.seen.get(i + 1)) {
            assert_eq!(next["t"], "contract", "{name}: the line after a connect: {:?}", b.seen);
            connects += 1;
        }
    }
    assert!(connects >= 2, "{name}: {connects} connects followed by a line: {:?}", b.seen);
    assert!(mock.counters().trigger_calls.is_empty());
    b.stop().await;
}

#[tokio::test]
async fn end_stream_is_ended_and_reconnects() {
    failure("end", MockServerBuilder::end_stream, "ended").await;
}

#[tokio::test]
async fn abort_is_unavailable_and_reconnects() {
    failure("abort", MockServerBuilder::abort, "unavailable").await;
    let line = scbridge::wire::disconnected("unavailable", Some(14));
    assert_eq!(check_line(&line)["code"], 14);
}

#[tokio::test]
async fn corrupt_frames_are_malformed_and_reconnect() {
    failure("corrupt", |b| b.corrupt_frames([2]), "malformed").await;
}

#[tokio::test]
async fn a_hung_stream_stays_connected_and_the_bridge_still_stops() {
    // CIG's client has no idle timeout ("never wait for a frame, which a game on the main menu
    // may not send"), so a stream that sends nothing is a live session, not a failure: the
    // bridge stays connected, says nothing false, and still ends at once when told to.
    let live = Scratch::new("hang");
    live.profile("invented-hang-words", 5);
    let mock = MockServer::builder().frames(scbridge::sample::invented_frames(3)).hang().passphrase("invented-hang-words").start().await;
    let mut b = bridge(&live, mock.addr().to_string());
    b.until(Duration::from_secs(10), "three frames", |l| l.iter().filter(|v| v["t"] == "frame").count() >= 3).await;
    tokio::time::sleep(Duration::from_secs(2)).await;
    while let Ok(line) = b.lines.try_recv() {
        b.seen.push(check_line(&line));
    }
    assert!(!b.seen.iter().any(|v| is_state(v, "disconnected")), "{:?}", b.seen);
    b.stop().await;
}

fn sample(kind: &Kind, depth: usize) -> Value {
    match kind {
        Kind::Double => Value::F64(1.5),
        Kind::Float => Value::F32(2.5),
        Kind::Int32 | Kind::Sint32 | Kind::Sfixed32 => Value::I32(-3),
        Kind::Int64 | Kind::Sint64 | Kind::Sfixed64 => Value::I64(-4_000_000_000),
        Kind::Uint32 | Kind::Fixed32 => Value::U32(5),
        Kind::Uint64 | Kind::Fixed64 => Value::U64(6_000_000_000),
        Kind::Bool => Value::Bool(true),
        Kind::String => Value::String("invented".to_owned()),
        Kind::Bytes => Value::Bytes(b"invented".to_vec().into()),
        Kind::Enum(e) => Value::EnumNumber(e.values().last().expect("an enum value").number()),
        Kind::Message(m) => Value::Message(full(m, depth + 1)),
    }
}

/// A message with every field set to a value that is not its default (the first field of each
/// oneof; a list of two), to the depth of the schema.
fn full(desc: &MessageDescriptor, depth: usize) -> DynamicMessage {
    assert!(depth < 12, "the schema nests deeper than expected at {}", desc.full_name());
    let mut message = DynamicMessage::new(desc.clone());
    let mut oneofs = HashSet::new();
    for field in desc.fields() {
        assert!(!field.is_map(), "a map field ({}): extend this test", field.full_name());
        if let Some(oneof) = field.containing_oneof() {
            if !oneofs.insert(oneof.full_name().to_owned()) {
                continue;
            }
        }
        let value = sample(&field.kind(), depth);
        let value = if field.is_list() { Value::List(vec![value.clone(), value]) } else { value };
        message.set_field(&field, value);
    }
    message
}

#[test]
fn the_descriptor_and_cigs_types_agree_on_a_full_frame() {
    // The JSON comes from the descriptor of scsdk/proto/, the frames from CIG's typed
    // sc-telemetry-proto: a field one side lacks or types differently breaks this round trip.
    let desc = scbridge::wire::descriptor(scbridge::wire::FRAME_MESSAGE);
    let dynamic = full(&desc, 0);
    let bytes = dynamic.encode_to_vec();
    let typed = sc_telemetry_proto::v1::TelemetryStreamResponse::decode(bytes.as_slice()).expect("CIG's type reads it");
    let again = typed.encode_to_vec();
    let back = DynamicMessage::decode(desc.clone(), again.as_slice()).expect("the descriptor reads it back");
    assert_eq!(back, dynamic, "the descriptor and sc_telemetry_proto disagree");
    let count = desc.fields().count();
    assert!(count >= 8, "the frame has {count} fields");
    // And the line made from the typed frame is the descriptor's JSON of the full frame.
    let line = scbridge::wire::frame(0, &typed, true).expect("a line");
    let parsed = check_line(&line);
    assert!(parsed["frame"]["vehicle"]["state"]["flight"]["instruments"]["altitude"].is_number());
}

#[tokio::test]
async fn a_new_passphrase_after_a_refusal_waits_cigs_gap_before_its_first_call() {
    // M2 of review T1008: the task spawned after a refusal is told so (`after_rejection`), and
    // CIG's task then waits AUTH_RETRY_GAP (1 s) before its first call. The passphrase is looked
    // for every 50 ms here, so the time from the change to `connecting` shows the gap.
    let live = Scratch::new("gap");
    let file = live.profile("wrong-invented-gap-words", 30);
    let mock = MockServer::builder().frames(scbridge::sample::invented_frames(1000)).passphrase("right-invented-gap-words").start().await;
    let mut b = bridge_every(&live, mock.addr().to_string(), Duration::from_millis(50));
    b.until(Duration::from_secs(10), "unauthenticated", |l| l.iter().any(|v| is_state(v, "unauthenticated"))).await;
    let at = b.seen.len();
    std::fs::write(&file, std::fs::read_to_string(&file).unwrap().replace("wrong-invented-gap-words", "right-invented-gap-words")).unwrap();
    let changed = std::time::Instant::now();
    b.until(Duration::from_secs(7), "connecting after the change", |l| l[at..].iter().any(|v| is_state(v, "connecting"))).await;
    let waited = changed.elapsed();
    let gap = sc_telemetry_client::stream::AUTH_RETRY_GAP;
    assert!(waited >= gap - Duration::from_millis(100), "the first call after a refusal came {waited:?} after the change (CIG's gap {gap:?})");
    b.until(Duration::from_secs(7), "connected", |l| l[at..].iter().any(|v| is_state(v, "connected"))).await;
    b.stop().await;
}

#[tokio::test]
async fn a_contract_line_over_256_kib_is_not_printed() {
    // M4 of review T1008: the 256 KiB cap holds for every line, not only frames. The first frame
    // carries a contract whose title is 300 KiB: neither its frame nor its contract line is printed
    // (check_line refuses a line over the cap, so a printed one fails in `until`).
    let live = Scratch::new("big");
    live.profile("invented-big-words", 5);
    let mut frames = scbridge::sample::invented_frames(20);
    let contract = frames[0].actor.as_mut().unwrap().state.as_mut().unwrap().tracked_contract.as_mut().unwrap();
    contract.details.as_mut().unwrap().title = "x".repeat(300 * 1024);
    let mock = MockServer::builder().frames(frames).passphrase("invented-big-words").start().await;
    let mut b = bridge(&live, mock.addr().to_string());
    b.until(Duration::from_secs(10), "frames", |l| l.iter().filter(|v| v["t"] == "frame").count() >= 5).await;
    tokio::time::sleep(Duration::from_millis(300)).await;
    while let Ok(line) = b.lines.try_recv() {
        b.seen.push(check_line(&line));
    }
    assert!(!b.seen.iter().any(|v| v["t"] == "contract" && v["revision"] == scbridge::sample::CONTRACT_REVISION),
            "the big contract was printed");
    b.stop().await;
}
