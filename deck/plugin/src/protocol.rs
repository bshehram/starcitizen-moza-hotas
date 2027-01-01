//! The Stream Deck app's messages, in and out (docs.elgato.com/streamdeck/sdk, the WebSocket
//! reference for plugins): text frames of JSON.

use std::path::Path;

use serde_json::{json, Value};

use crate::sched::{Ctx, Event};
use crate::stroke::{self, Cell};

/// What the app starts a plugin with. `-info` is handed over too and is not needed.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Launch {
    pub port: u16,
    pub uuid: String,
    pub register_event: String,
}

impl Launch {
    /// Reads `-name value` pairs in any order and passes over the ones it does not know.
    pub fn from_args(args: &[String]) -> Result<Launch, String> {
        let value = |name: &str| {
            let at = args.iter().position(|arg| arg == name);
            at.and_then(|at| args.get(at + 1))
                .ok_or_else(|| format!("no {name}: the Stream Deck app starts this program"))
        };
        Ok(Launch {
            port: value("-port")?
                .parse()
                .map_err(|_| "-port is not a port number".to_owned())?,
            uuid: value("-pluginUUID")?.clone(),
            register_event: value("-registerEvent")?.clone(),
        })
    }

    pub fn registration(&self) -> String {
        json!({ "event": self.register_event, "uuid": self.uuid }).to_string()
    }
}

/// What a message means here.
#[derive(Clone, Debug, PartialEq)]
pub enum Incoming {
    Event(Event),
    /// A key or dial is on the deck now, or its settings changed: show its face.
    Show {
        ctx: Ctx,
        cell: Box<Cell>,
    },
    /// Settings that cannot be read (K-R8): the alert mark, and the reason in the app's log.
    Bad {
        ctx: Ctx,
        why: String,
    },
    Nothing,
}

pub fn read(message: &str) -> Incoming {
    read_known(message).unwrap_or(Incoming::Nothing)
}

/// None for everything this plugin has no use for.
fn read_known(message: &str) -> Option<Incoming> {
    let message: Value = serde_json::from_str(message).ok()?;
    let event = message.get("event")?.as_str()?;
    if event == "deviceDidDisconnect" {
        return Some(Incoming::Event(Event::DeckGone));
    }
    let ctx: Ctx = message.get("context")?.as_str()?.to_owned();
    match event {
        "keyUp" => return Some(Incoming::Event(Event::KeyUp { ctx })),
        "willDisappear" => return Some(Incoming::Event(Event::WillDisappear { ctx })),
        "keyDown" | "dialDown" | "dialRotate" | "willAppear" | "didReceiveSettings" => {}
        _ => return None,
    }
    let payload = message.get("payload")?;
    let cell = match stroke::cell(payload.get("settings").unwrap_or(&Value::Null)) {
        Ok(cell) => cell,
        Err(why) => return Some(Incoming::Bad { ctx, why }),
    };
    let why = match (event, cell.press.is_some()) {
        ("keyDown", false) => Some("a dial's settings on a key"),
        ("dialDown" | "dialRotate", true) => Some("a key's settings on a dial"),
        _ => None,
    };
    if let Some(why) = why {
        let why = why.to_owned();
        return Some(Incoming::Bad { ctx, why });
    }
    Some(match event {
        "keyDown" => Incoming::Event(Event::KeyDown {
            ctx,
            stroke: cell.press?,
        }),
        "dialDown" => Incoming::Event(Event::DialDown {
            ctx,
            stroke: cell.push?,
        }),
        "dialRotate" => {
            let ticks = payload.get("ticks")?.as_f64()?;
            let side = if ticks < 0.0 { cell.left } else { cell.right };
            Incoming::Event(Event::DialRotate {
                ctx,
                stroke: side?,
                ticks: ticks.abs() as u32,
            })
        }
        _ => Incoming::Show {
            ctx,
            cell: Box::new(cell),
        },
    })
}

/// The messages that draw a key or a dial (K-R10, K-R12). Its picture, when the plugin's folder
/// has one by its name; else its words. `folder` is the plugin's own.
pub fn face(ctx: &str, cell: &Cell, folder: &Path) -> Vec<String> {
    let picture = |kind: &str| {
        let path = format!("imgs/{kind}/{}.png", cell.image.as_ref()?);
        folder.join(&path).is_file().then_some(path)
    };
    if cell.press.is_none() {
        let feedback = match picture("strip") {
            Some(path) => json!({ "picture": path, "name": "", "hint": "" }),
            None => json!({ "picture": "", "name": cell.label, "hint": cell.hint }),
        };
        return vec![command("setFeedback", ctx, feedback)];
    }
    // An empty payload puts back what the manifest and the user set.
    let (image, title) = match picture("keys") {
        Some(path) => (json!({ "image": path }), json!({})),
        None => (json!({}), json!({ "title": cell.label })),
    };
    vec![
        command("setImage", ctx, image),
        command("setTitle", ctx, title),
    ]
}

pub fn alert(ctx: &str) -> String {
    json!({ "event": "showAlert", "context": ctx }).to_string()
}

/// A line for the app's own log of this plugin.
pub fn log(message: &str) -> String {
    json!({ "event": "logMessage", "payload": { "message": message } }).to_string()
}

fn command(event: &str, ctx: &str, payload: Value) -> String {
    json!({ "event": event, "context": ctx, "payload": payload }).to_string()
}
