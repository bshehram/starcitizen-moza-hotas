//! The program's own loop (`talk` in `src/main.rs`) against the made-up app, where `--dry` cannot
//! go: with another window in front. On `sim.rs`, the PC that is not there. `src/main.rs` takes
//! this file in, and only in a test.

use std::net::TcpListener;

use sckeys::sim::Sim;
use serde_json::{json, Value};

use super::*;

/// K-R6 to its end: nothing is sent, and the key shows the alert mark.
#[test]
fn k_r6_the_alert_of_a_refused_stroke_reaches_the_app() {
    let server = TcpListener::bind(("127.0.0.1", 0)).unwrap();
    let launch = Launch {
        port: server.local_addr().unwrap().port(),
        uuid: "the-plugin".into(),
        register_event: "registerPlugin".into(),
    };
    let app = thread::spawn(move || {
        let (stream, _) = server.accept().unwrap();
        // Ends the test, should the alert never come.
        stream
            .set_read_timeout(Some(Duration::from_secs(5)))
            .unwrap();
        let mut socket = tungstenite::accept(stream).unwrap();
        let stroke = json!({ "hold": ["f4"], "key": "np_add", "mode": "tap" });
        let press = json!({ "event": "keyDown", "context": "cam",
            "payload": { "settings": { "label": "CAM +", "press": stroke } } });
        socket.send(Message::text(press.to_string())).unwrap();
        let mut heard: Vec<Value> = Vec::new();
        while let Ok(message) = socket.read() {
            let message: Value = serde_json::from_str(message.to_text().unwrap()).unwrap();
            let last = message["event"] == "showAlert";
            heard.push(message);
            if last {
                break;
            }
        }
        heard
    });

    let sim = Sim::new();
    sim.set_front(false);
    let gate = Gate::new(sim.clone(), sim.clone(), sim.clone());
    talk(&launch, Runner::new(Wall(Instant::now()), gate)).unwrap();

    let alert = json!({ "event": "showAlert", "context": "cam" });
    let heard = app.join().unwrap();
    assert_eq!(heard.last(), Some(&alert), "{heard:?}");
    assert!(sim.sent().is_empty());
}
