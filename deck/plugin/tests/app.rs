//! The built program against a Stream Deck app that is not one: a WebSocket server in this test
//! registers it, shows it two cells, presses a key and turns a dial. Always with `--dry`.

use std::io::{BufRead, BufReader};
use std::net::{TcpListener, TcpStream};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{channel, Receiver};
use std::thread;
use std::time::Duration;

use serde_json::{json, Value};
use tungstenite::{Message, WebSocket};

const WAIT: Duration = Duration::from_secs(10);

/// Ends the program when a test fails half way.
struct Program(Child);

impl Drop for Program {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

struct App {
    socket: WebSocket<TcpStream>,
    lines: Receiver<String>,
    program: Program,
}

fn start() -> App {
    let server = TcpListener::bind(("127.0.0.1", 0)).unwrap();
    let port = server.local_addr().unwrap().port().to_string();
    let mut program = Command::new(env!("CARGO_BIN_EXE_sckeys"))
        .args(["--dry", "-port", &port, "-pluginUUID", "the-plugin"])
        .args(["-registerEvent", "registerPlugin", "-info", "{}"])
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let out = BufReader::new(program.stdout.take().unwrap());
    let program = Program(program);
    let (send, lines) = channel();
    thread::spawn(move || {
        for line in out.lines().map_while(Result::ok) {
            if send.send(line).is_err() {
                break;
            }
        }
    });
    let (stream, _) = server.accept().unwrap();
    stream.set_read_timeout(Some(WAIT)).unwrap();
    App {
        socket: tungstenite::accept(stream).unwrap(),
        lines,
        program,
    }
}

impl App {
    fn hear(&mut self) -> Value {
        loop {
            if let Message::Text(text) = self.socket.read().unwrap() {
                return serde_json::from_str(&text).unwrap();
            }
        }
    }

    /// The next message that is not a line for the log.
    fn hear_command(&mut self) -> Value {
        loop {
            let heard = self.hear();
            if heard["event"] != "logMessage" {
                return heard;
            }
        }
    }

    fn say(&mut self, event: &str, ctx: &str, settings: &Value, ticks: i64) {
        let message = json!({
            "action": "com.scmoza.sckeys.stroke", "event": event, "context": ctx,
            "device": "a-deck",
            "payload": { "settings": settings, "ticks": ticks, "isInMultiAction": false },
        });
        self.socket
            .send(Message::text(message.to_string()))
            .unwrap();
    }

    /// The next key actions: each `down f4` or the like, and the times they came at.
    fn keys(&self, count: usize) -> (Vec<String>, Vec<u64>) {
        let mut names = Vec::new();
        let mut times = Vec::new();
        for _ in 0..count {
            let line = self.lines.recv_timeout(WAIT).unwrap();
            let (time, name) = line.split_once(' ').unwrap();
            names.push(name.to_owned());
            times.push(time.parse().unwrap());
        }
        (names, times)
    }
}

#[test]
fn the_program_talks_with_the_app_and_makes_its_strokes() {
    let mut app = start();
    let want = json!({ "event": "registerPlugin", "uuid": "the-plugin" });
    assert_eq!(app.hear(), want);

    let key = json!({ "label": "VIEW 1", "image": "view_1",
        "press": { "hold": ["f4"], "key": "np_1", "mode": "through" } });
    let dial = json!({ "label": "WEAPONS", "hint": "- / +",
        "left": { "hold": ["lalt"], "key": "f5", "mode": "tap" },
        "right": { "hold": [], "key": "f5", "mode": "tap" } });
    app.say("willAppear", "key", &key, 0);
    assert_eq!(app.hear_command()["event"], "setImage");
    let title = app.hear_command();
    assert_eq!(title["event"], "setTitle");
    assert_eq!(title["context"], "key");
    assert_eq!(title["payload"]["title"], "VIEW 1");
    app.say("willAppear", "dial", &dial, 0);
    let strip = app.hear_command();
    assert_eq!(strip["event"], "setFeedback");
    assert_eq!(strip["payload"]["name"], "WEAPONS");

    app.say("keyDown", "key", &key, 0);
    assert_eq!(app.keys(2).0, ["down f4", "down np_1"]);
    app.say("keyUp", "key", &key, 0);
    assert_eq!(app.keys(2).0, ["up np_1", "up f4"]);

    app.say("dialRotate", "dial", &dial, -3);
    let (names, times) = app.keys(8);
    let tap = ["down f5", "up f5"];
    let want = [&["down lalt"][..], &tap, &tap, &tap, &["up lalt"]].concat();
    assert_eq!(names, want);
    assert!(times.is_sorted());
    assert!(times[7] - times[0] >= 350);

    // Settings it cannot read: the alert mark.
    app.say(
        "keyDown",
        "bad",
        &json!({ "press": { "key": "f9", "mode": "tap" } }),
        0,
    );
    let alert = app.hear_command();
    assert_eq!(
        (&alert["event"], &alert["context"]),
        (&json!("showAlert"), &json!("bad"))
    );
}

/// The app goes away while a key is held: everything is let go of and the program ends.
#[test]
fn k_r4_the_app_closing_its_socket_ends_the_program_with_every_key_up() {
    let mut app = start();
    app.hear();
    let key = json!({ "press": { "hold": ["f4"], "key": "up", "mode": "through" } });
    app.say("keyDown", "key", &key, 0);
    assert_eq!(app.keys(2).0, ["down f4", "down up"]);
    let App {
        socket,
        lines,
        mut program,
    } = app;
    drop(socket);
    let rest: Vec<String> = lines.iter().collect();
    let names: Vec<&str> = rest.iter().map(|l| l.split_once(' ').unwrap().1).collect();
    assert_eq!(names, ["up up", "up f4"]);
    assert_eq!(program.0.wait().unwrap().code(), Some(0));
}
