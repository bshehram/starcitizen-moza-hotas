//! `--plan <file>`: every stroke of a layout file, made on a clock that is not real, as the timed
//! list of its key actions. Nothing is sent. A stroke that is refused fails the whole run.

use std::fmt::Write;

use serde_json::Value;

use crate::sched::{Event, Ms};
use crate::sim::Sim;
use crate::stroke::{self, Cell, Mode, Stroke};

/// A finger that pushes a key and lets it go, and one that stays on it.
const SHORT: Ms = 80;
const LONG: Ms = 600;
/// A turn of several ticks that arrive together.
const SPIN: u32 = 3;

/// The plan of a layout file: `pages`, each with `keys` and `dials` by place, each cell of ours
/// with a `stroke` (its settings). Cells without one are another plugin's and are passed over.
pub fn plan(layout: &Value) -> Result<String, String> {
    let mut out = String::new();
    let mut refused: Vec<String> = Vec::new();
    let pages = layout.get("pages").and_then(Value::as_array);
    for page in pages.ok_or("the file has no `pages`")? {
        let page_name = page.get("name").and_then(Value::as_str).unwrap_or("?");
        for (kind, is_dial) in [("keys", false), ("dials", true)] {
            let Some(cells) = page.get(kind).and_then(Value::as_object) else {
                continue;
            };
            for (place, body) in cells {
                let Some(settings) = body.get("stroke") else {
                    continue;
                };
                let at = format!(
                    "{page_name} / {} {place}",
                    if is_dial { "dial" } else { "key" }
                );
                match stroke::cell(settings) {
                    Ok(cell) if cell.press.is_some() == is_dial => refused.push(format!(
                        "{at}: a key has `press`, a dial has `left`, `right` and `push`"
                    )),
                    Ok(cell) => show(&mut out, &at, &cell),
                    Err(why) => refused.push(format!("{at}: {why}")),
                }
            }
        }
    }
    if !refused.is_empty() {
        return Err(refused.join("\n"));
    }
    if out.is_empty() {
        return Err("the file has no stroke".into());
    }
    Ok(out)
}

fn show(out: &mut String, at: &str, cell: &Cell) {
    let ctx = || at.to_owned();
    let mut part = |what: &str, script: Vec<(Ms, Event)>| {
        let sim = Sim::new();
        let mut runner = sim.runner();
        sim.play(&mut runner, script);
        sim.finish(&mut runner);
        let _ = writeln!(out, "{at} / {} / {what}", cell.label);
        for line in sim.lines() {
            let _ = writeln!(out, "  {line}");
        }
    };
    if let Some(stroke) = &cell.press {
        let mut press = |what: &str, ms: Ms| {
            let down = Event::KeyDown {
                ctx: ctx(),
                stroke: stroke.clone(),
            };
            part(what, vec![(0, down), (ms, Event::KeyUp { ctx: ctx() })]);
        };
        press("down for 80 ms", SHORT);
        if stroke.mode != (Mode::Tap { repeat_ms: None }) {
            press("down for 600 ms", LONG);
        }
    }
    let turn = |stroke: &Stroke, ticks: u32| Event::DialRotate {
        ctx: ctx(),
        stroke: stroke.clone(),
        ticks,
    };
    for (stroke, side) in [(&cell.left, "left"), (&cell.right, "right")] {
        if let Some(stroke) = stroke {
            part(&format!("{side}, 1 tick"), vec![(0, turn(stroke, 1))]);
            part(
                &format!("{side}, {SPIN} ticks"),
                vec![(0, turn(stroke, SPIN))],
            );
        }
    }
    if let Some(stroke) = &cell.push {
        let push = Event::DialDown {
            ctx: ctx(),
            stroke: stroke.clone(),
        };
        part("push", vec![(0, push)]);
    }
}
