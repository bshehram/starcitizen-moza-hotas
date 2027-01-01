//! A test for each requirement, named after it. All of them run on `sim.rs`, the PC that is not
//! there; the real keyboard is not in a test build at all.

use std::collections::BTreeMap;
use std::fs;
use std::path::PathBuf;

use serde_json::{json, Value};

use crate::gate::{Gate, Refusal};
use crate::protocol::{self, Incoming};
use crate::sched::{
    Act, Core, Event, Ms, GAP, LEAD, LINGER, MIN_HOLD, QUEUE, TAP, TICKS, USER_LOOK,
};
use crate::sim::{Sim, SimRunner, VK_LEFT_ALT, VK_RIGHT_ALT};
use crate::stroke::{cell, Key, Mode, Stroke, Wire};

const VK_F4: u16 = 0x73;

fn key(name: &str) -> Key {
    Key::named(name).unwrap()
}

fn stroke(hold: &[&str], name: &str, mode: Mode) -> Stroke {
    Stroke {
        hold: hold.iter().map(|name| key(name)).collect(),
        key: key(name),
        mode,
    }
}

const TAP_ONCE: Mode = Mode::Tap { repeat_ms: None };

fn cam_plus() -> Stroke {
    let mode = Mode::Tap {
        repeat_ms: Some(150),
    };
    stroke(&["f4"], "np_add", mode)
}

fn zoom() -> Stroke {
    stroke(&["f4"], "np_add", TAP_ONCE)
}

fn view_1() -> Stroke {
    stroke(&["f4"], "np_1", Mode::Through)
}

fn pip_minus() -> Stroke {
    stroke(&["lalt"], "f5", TAP_ONCE)
}

fn pip_plus() -> Stroke {
    stroke(&[], "f5", TAP_ONCE)
}

fn pip_max() -> Stroke {
    stroke(&[], "f5", Mode::Through)
}

fn press(ctx: &str, stroke: Stroke) -> Event {
    let ctx = ctx.to_owned();
    Event::KeyDown { ctx, stroke }
}

fn let_go(ctx: &str) -> Event {
    Event::KeyUp {
        ctx: ctx.to_owned(),
    }
}

fn turn(ctx: &str, stroke: Stroke, ticks: u32) -> Event {
    let ctx = ctx.to_owned();
    Event::DialRotate { ctx, stroke, ticks }
}

fn gone(ctx: &str) -> Event {
    Event::WillDisappear {
        ctx: ctx.to_owned(),
    }
}

/// Plays a script to its end and gives the lines.
fn lines(script: impl IntoIterator<Item = (Ms, Event)>) -> Vec<String> {
    let sim = Sim::new();
    let mut runner = sim.runner();
    sim.play(&mut runner, script);
    sim.finish(&mut runner);
    sim.lines()
}

fn start() -> (Sim, SimRunner) {
    let sim = Sim::new();
    let runner = sim.runner();
    (sim, runner)
}

// ---- K-R1 ----

#[test]
fn k_r1_one_stroke_at_a_time_in_order() {
    let got = lines([
        (0, press("a", pip_plus())),
        (10, press("b", pip_minus())),
        (20, press("c", stroke(&[], "p", TAP_ONCE))),
    ]);
    let want = [
        "0 down f5",
        "60 up f5",
        "110 down lalt",
        "150 down f5",
        "210 up f5",
        "460 up lalt",
        "510 down p",
        "570 up p",
    ];
    assert_eq!(got, want);
}

#[test]
fn k_r1_strokes_with_the_same_hold_keys_share_them() {
    let other = stroke(&["f4"], "np_subtract", TAP_ONCE);
    let got = lines([(0, turn("dial", zoom(), 1)), (200, turn("dial", other, 1))]);
    let want = [
        "0 down f4",
        "40 down np_add",
        "100 up np_add",
        "200 down np_subtract",
        "260 up np_subtract",
        "510 up f4",
    ];
    assert_eq!(got, want);
}

// ---- K-R2 ----

#[test]
fn k_r2_settings_with_f4_and_an_alt_key_are_refused() {
    for alt in ["lalt", "ralt"] {
        for press in [
            json!({ "hold": ["f4", alt], "key": "np_add", "mode": "tap" }),
            json!({ "hold": [alt, "f4"], "key": "np_1", "mode": "through" }),
            json!({ "hold": [alt], "key": "f4", "mode": "tap" }),
            json!({ "hold": ["f4"], "key": alt, "mode": "tap" }),
        ] {
            let why = cell(&json!({ "press": press })).unwrap_err();
            assert!(why.contains("closes the game"), "{press}: {why}");
        }
        for side in ["left", "right", "push"] {
            let dial = json!({ side: { "hold": ["f4"], "key": alt, "mode": "tap" } });
            assert!(cell(&dial).unwrap_err().contains("closes the game"));
        }
    }
}

/// The gate's own check, with the settings' check and the core's order both out of the way.
#[test]
fn k_r2_the_gate_never_has_f4_and_alt_down_together() {
    for (first, second) in [(Key::F4, Key::LALT), (Key::LALT, Key::F4)] {
        let sim = Sim::new();
        let mut gate = Gate::new(sim.clone(), sim.clone(), sim.clone());
        assert_eq!(gate.down(first), Ok(()));
        assert_eq!(gate.down(second), Err(Refusal::OwnAltF4));
        assert_eq!(sim.ours(), [first]);
        gate.up(first);
        assert_eq!(gate.down(second), Ok(()), "once the first is up, it may");
    }
}

/// The same through the whole program: a stroke the settings would have refused.
#[test]
fn k_r2_a_stroke_with_both_is_stopped_at_the_second_key() {
    let (sim, mut runner) = start();
    runner.feed(press("bad", stroke(&["lalt", "f4"], "f5", TAP_ONCE)));
    sim.finish(&mut runner);
    assert_eq!(sim.lines(), ["0 down lalt", "0 up lalt"]);
    assert_eq!(runner.take_alerts(), ["bad"]);
}

#[test]
fn k_r2_f4_is_not_pressed_while_the_users_alt_is_down() {
    for alt in [VK_LEFT_ALT, VK_RIGHT_ALT] {
        for stroke in [zoom(), view_1(), stroke(&[], "f4", TAP_ONCE)] {
            let (sim, mut runner) = start();
            sim.set_other(alt, true);
            runner.feed(press("cam", stroke));
            sim.finish(&mut runner);
            assert!(sim.sent().is_empty());
            assert_eq!(runner.take_alerts(), ["cam"]);
            assert_eq!(runner.take_refusal(), Some(Refusal::UserAltF4));
        }
    }
}

#[test]
fn k_r2_alt_is_not_pressed_while_the_users_f4_is_down() {
    let (sim, mut runner) = start();
    sim.set_other(VK_F4, true);
    runner.feed(turn("pips", pip_minus(), 3));
    sim.finish(&mut runner);
    assert!(sim.sent().is_empty());
    assert_eq!(runner.take_alerts(), ["pips"]);
    // A stroke with neither key is no danger, and is sent.
    sim.play(&mut runner, [(100, press("pips", pip_plus()))]);
    assert_eq!(sim.ours(), [key("f5")]);
}

/// The look is made before every key-down, not once for a stroke.
#[test]
fn k_r2_the_users_keys_are_looked_at_before_every_key_down() {
    let sim = Sim::new();
    let mut gate = Gate::new(sim.clone(), sim.clone(), sim.clone());
    for (held, theirs) in [(Key::F4, VK_RIGHT_ALT), (Key::LALT, VK_F4)] {
        assert_eq!(gate.down(held), Ok(()));
        sim.set_other(theirs, true);
        assert_eq!(gate.down(key("f5")), Err(Refusal::UserAltF4));
        sim.set_other(theirs, false);
        gate.up(held);
    }
}

/// F4 goes up at once when the user's Alt goes down, whatever the 350 ms say; and Alt for their F4.
#[test]
fn k_r2_a_hold_ends_when_the_users_other_key_goes_down() {
    for (stroke, held, theirs) in [
        (view_1(), Key::F4, VK_LEFT_ALT),
        (stroke(&["lalt"], "f5", Mode::Through), Key::LALT, VK_F4),
    ] {
        let (sim, mut runner) = start();
        sim.play(&mut runner, [(0, press("a", stroke))]);
        sim.run_to(&mut runner, 125, || 0);
        assert!(sim.ours().contains(&held));
        sim.set_other(theirs, true);
        sim.finish(&mut runner);
        assert!(sim.ours().is_empty());
        assert!(sim.sent().last().unwrap().at <= 145, "{:?}", sim.lines());
        assert_eq!(runner.take_alerts(), ["a"]);
    }
}

// ---- K-R3 ----

#[test]
fn k_r3_a_single_tap_keeps_f4_down_350_ms() {
    for stroke in [zoom(), view_1(), stroke(&["f4"], "left", Mode::Through)] {
        let (sim, mut runner) = start();
        sim.play(&mut runner, [(0, press("a", stroke)), (30, let_go("a"))]);
        sim.finish(&mut runner);
        let sent = sim.sent();
        let f4 = |down| sent.iter().find(|s| s.key == Key::F4 && s.down == down);
        assert!(f4(false).unwrap().at - f4(true).unwrap().at >= 350);
        assert_eq!(sent.iter().filter(|s| s.key == Key::F4).count(), 2);
    }
}

#[test]
fn k_r3_a_spin_of_five_ticks_presses_f4_once() {
    let got = lines([(0, turn("dial", zoom(), 5))]);
    assert_eq!(got.iter().filter(|l| l.ends_with("down f4")).count(), 1);
    assert_eq!(got.iter().filter(|l| l.ends_with("down np_add")).count(), 5);
    assert_eq!(got.last().unwrap(), "790 up f4");
}

/// A page change lets go of the tapped key at once and of F4 at its 350 ms; a pip "-" pressed on
/// the new page meanwhile waits for it.
#[test]
fn k_r3_a_page_change_does_not_cut_f4_short() {
    let got = lines([
        (0, press("view", view_1())),
        (100, gone("view")),
        (150, press("pips", pip_minus())),
    ]);
    let want = [
        "0 down f4",
        "40 down np_1",
        "100 up np_1",
        "350 up f4",
        "400 down lalt",
        "440 down f5",
        "500 up f5",
        "750 up lalt",
    ];
    assert_eq!(got, want);
}

// ---- K-R4 ----

/// Every key that went down came up, and nothing was sent after `after`.
fn assert_all_up(sim: &Sim, after: Ms, what: &str) {
    assert!(sim.ours().is_empty(), "{what}: {:?}", sim.lines());
    let last = sim.sent().last().copied().unwrap();
    assert!(!last.down, "{what}");
    assert!(last.at <= after, "{what}: {:?}", sim.lines());
}

#[test]
fn k_r4_the_deck_keys_release_ends_a_through_stroke() {
    let (sim, mut runner) = start();
    sim.play(&mut runner, [(0, press("a", view_1())), (700, let_go("a"))]);
    assert_eq!(sim.sent().last().unwrap().at, 700);
    sim.finish(&mut runner);
    assert_all_up(&sim, 700, "the release");
}

#[test]
fn k_r4_the_deck_keys_release_ends_a_repeat() {
    let (sim, mut runner) = start();
    sim.play(
        &mut runner,
        [(0, press("a", cam_plus())), (420, let_go("a"))],
    );
    sim.finish(&mut runner);
    let want = [
        "0 down f4",
        "40 down np_add",
        "100 up np_add",
        "150 down np_add",
        "210 up np_add",
        "300 down np_add",
        "360 up np_add",
        "610 up f4",
    ];
    assert_eq!(sim.lines(), want);
}

/// The repeat that fell due behind another key's stroke goes with the finger, too.
#[test]
fn k_r4_the_deck_keys_release_drops_its_repeat_that_waits() {
    let mode = Mode::Tap {
        repeat_ms: Some(200),
    };
    let got = lines([
        (0, press("pip", stroke(&[], "f5", mode))),
        (190, press("view", view_1())),
        (300, let_go("pip")),
        (900, let_go("view")),
    ]);
    let want = [
        "0 down f5",
        "60 up f5",
        "190 down f4",
        "230 down np_1",
        "900 up np_1",
        "900 up f4",
    ];
    assert_eq!(got, want);
}

/// A release that was never told: the key going down again is the end of the first press.
#[test]
fn k_r4_a_second_press_of_a_key_ends_the_first() {
    let got = lines([
        (0, press("max", pip_max())),
        (500, press("max", pip_max())),
        (700, let_go("max")),
    ]);
    let want = ["0 down f5", "500 up f5", "550 down f5", "700 up f5"];
    assert_eq!(got, want);
}

#[test]
fn k_r4_a_page_change_ends_the_hold_and_drops_what_waits() {
    for stroke in [view_1(), cam_plus(), pip_max()] {
        let (sim, mut runner) = start();
        sim.play(
            &mut runner,
            [
                (0, press("a", stroke.clone())),
                (450, turn("a", stroke, 4)),
                (460, gone("a")),
            ],
        );
        sim.finish(&mut runner);
        assert_all_up(&sim, 460, "a page change");
    }
}

#[test]
fn k_r4_a_deck_that_is_unplugged_is_everything_leaving() {
    let (sim, mut runner) = start();
    sim.play(
        &mut runner,
        [
            (0, press("a", cam_plus())),
            (450, press("b", pip_plus())),
            (460, Event::DeckGone),
        ],
    );
    sim.finish(&mut runner);
    assert_all_up(&sim, 460, "the deck unplugged");
}

#[test]
fn k_r4_the_game_leaving_the_front_ends_the_hold() {
    for stroke in [view_1(), cam_plus(), pip_max()] {
        let (sim, mut runner) = start();
        sim.play(&mut runner, [(0, press("a", stroke))]);
        sim.run_to(&mut runner, 120, || 0);
        sim.set_front(false);
        sim.finish(&mut runner);
        assert_all_up(&sim, 200, "another window in front");
        assert_eq!(runner.take_alerts(), ["a"]);
    }
}

#[test]
fn k_r4_a_through_stroke_has_a_limit() {
    for (stroke, limit) in [(view_1(), 10_000), (pip_max(), 30_000)] {
        let (sim, mut runner) = start();
        sim.play(
            &mut runner,
            [(0, press("a", stroke.clone())), (500, press("b", stroke))],
        );
        sim.run_to(&mut runner, limit - 1, || 0);
        assert!(!sim.ours().is_empty());
        sim.finish(&mut runner);
        assert_all_up(&sim, limit + LEAD, "the limit");
        assert!(sim.sent().last().unwrap().at >= limit);
        assert_eq!(runner.due(), None, "what waited is dropped");
    }
}

#[test]
fn k_r4_a_repeat_has_a_limit() {
    let (sim, mut runner) = start();
    sim.play(&mut runner, [(0, press("a", cam_plus()))]);
    sim.finish(&mut runner);
    assert_all_up(&sim, 10_000 + TAP + LINGER, "the limit");
    assert!(sim.sent().last().unwrap().at > 9_900);
}

#[test]
fn k_r4_the_socket_closing_releases_everything_and_ends_it() {
    for stroke in [view_1(), cam_plus(), pip_max()] {
        let (sim, mut runner) = start();
        sim.play(
            &mut runner,
            [
                (0, press("a", stroke.clone())),
                (100, turn("b", pip_minus(), 2)),
                (120, Event::SocketClosed),
            ],
        );
        assert_all_up(&sim, 120, "the socket closed");
        runner.feed(press("a", stroke));
        sim.finish(&mut runner);
        assert_all_up(&sim, 120, "nothing is taken after it");
    }
}

#[test]
fn k_r4_a_panic_in_the_core_releases_everything() {
    let (sim, mut runner) = start();
    sim.play(
        &mut runner,
        [(0, press("a", view_1())), (50, turn("b", zoom(), 2))],
    );
    assert_eq!(sim.ours().len(), 2);
    sim.run_to(&mut runner, 60, || 0);
    runner.core.panic_next = true;
    runner.feed(Event::Tick);
    assert_all_up(&sim, 60, "a panic");
    sim.finish(&mut runner);
    assert_all_up(&sim, 60, "a panic");
    // The next press is taken by a new core.
    runner.feed(press("a", pip_plus()));
    assert_eq!(sim.ours(), [key("f5")]);
}

#[test]
fn k_r4_the_end_of_the_program_releases_everything() {
    let (sim, mut runner) = start();
    sim.play(&mut runner, [(0, press("a", view_1()))]);
    sim.run_to(&mut runner, 60, || 0);
    drop(runner);
    assert_all_up(&sim, 60, "the end");
}

#[test]
fn k_r4_a_fresh_start_lets_go_of_what_a_killed_run_left_down() {
    let sim = Sim::new();
    sim.set_other(VK_F4, true);
    sim.set_other(0x61, true);
    sim.set_other(0x20, true); // the space bar is no key of ours
    let mut runner = sim.runner();
    runner.feed(press("a", zoom()));
    assert_eq!(sim.lines()[..3], ["0 up f4", "0 up np_1", "0 down f4"]);
}

/// Behind a lock screen Windows takes nothing: the release is sent again until it is taken, and
/// until then the key counts as down.
#[test]
fn k_r4_a_release_windows_did_not_take_is_sent_again() {
    let (sim, mut runner) = start();
    sim.play(&mut runner, [(0, press("a", view_1()))]);
    sim.run_to(&mut runner, 400, || 0);
    sim.set_deaf(true);
    sim.set_front(false);
    sim.run_to(&mut runner, 900, || 0);
    assert_eq!(sim.ours().len(), 2);
    sim.set_deaf(false);
    sim.set_front(true);
    runner.feed(press("b", pip_minus()));
    assert!(!sim.ours().contains(&Key::LALT), "F4 is still down");
    sim.finish(&mut runner);
    assert!(sim.ours().is_empty());
}

// ---- K-R5 ----

#[test]
fn k_r5_a_dial_sends_eight_taps_at_most_and_sixteen_strokes_wait() {
    let taps = |lines: Vec<String>| lines.iter().filter(|l| l.ends_with("down f5")).count();
    assert_eq!(
        taps(lines([(0, turn("a", pip_plus(), 40))])),
        TICKS as usize
    );
    let spins = (0..9).map(|_| (0, turn("a", pip_plus(), 8)));
    // One is being made, sixteen wait.
    assert_eq!(taps(lines(spins)), 1 + QUEUE);
}

// ---- K-R6 ----

#[test]
fn k_r6_nothing_is_sent_to_another_window() {
    for stroke in [zoom(), view_1(), pip_plus(), pip_minus(), cam_plus()] {
        let (sim, mut runner) = start();
        sim.set_front(false);
        runner.feed(press("a", stroke.clone()));
        runner.feed(turn("b", stroke, 3));
        sim.finish(&mut runner);
        assert!(sim.sent().is_empty(), "{:?}", sim.lines());
        assert_eq!(runner.take_alerts(), ["a", "b"]);
        assert_eq!(runner.take_refusal(), Some(Refusal::NotInFront));
    }
}

/// Before every key-down, not once for a stroke: F4 went to the game, the tap would not.
#[test]
fn k_r6_the_window_is_looked_at_before_every_key_down() {
    let (sim, mut runner) = start();
    runner.feed(press("a", zoom()));
    sim.set_front(false);
    sim.finish(&mut runner);
    assert_eq!(sim.lines(), ["0 down f4", "40 up f4"]);
    assert_eq!(runner.take_alerts(), ["a"]);
}

// ---- K-R7 ----

#[test]
fn k_r7_the_numpads_digits_go_out_as_the_numpads_own_keys() {
    let wire = |vk, scan, by_scan, extended| Wire {
        vk,
        scan,
        by_scan,
        extended,
    };
    assert_eq!(key("np_1").wire(), wire(0x61, 0x4f, false, false));
    for (digit, scan) in [0x52, 0x4f, 0x50, 0x51, 0x4b, 0x4c, 0x4d, 0x47, 0x48, 0x49]
        .into_iter()
        .enumerate()
    {
        let vk = 0x60 + digit as u16;
        assert_eq!(
            key(&format!("np_{digit}")).wire(),
            wire(vk, scan, false, false)
        );
    }
    // The arrows share the digits' scan codes and differ by the extended flag.
    for (name, vk, scan) in [
        ("left", 0x25, 0x4b),
        ("right", 0x27, 0x4d),
        ("up", 0x26, 0x48),
        ("down", 0x28, 0x50),
        ("pgup", 0x21, 0x49),
        ("pgdn", 0x22, 0x51),
    ] {
        assert_eq!(key(name).wire(), wire(vk, scan, false, true), "{name}");
    }
    for (name, scan) in [
        ("f4", 0x3e),
        ("f5", 0x3f),
        ("f6", 0x40),
        ("f7", 0x41),
        ("f8", 0x42),
        ("lalt", 0x38),
        ("np_add", 0x4e),
        ("np_subtract", 0x4a),
        ("np_multiply", 0x37),
        ("p", 0x19),
        ("i", 0x17),
        ("o", 0x18),
    ] {
        assert_eq!(key(name).wire(), wire(0, scan, true, false), "{name}");
    }
}

// ---- K-R8 ----

fn message(event: &str, settings: Value) -> String {
    json!({ "event": event, "context": "a", "payload": { "settings": settings, "ticks": 2 } })
        .to_string()
}

#[test]
fn k_r8_settings_it_cannot_read_send_nothing_and_alert() {
    let bad = |press: Value| json!({ "label": "X", "press": press });
    let dial = |left: Value| json!({ "label": "X", "left": left });
    let keys = [
        bad(json!({ "hold": [], "key": "f9", "mode": "tap" })),
        bad(json!({ "hold": ["shift"], "key": "f5", "mode": "tap" })),
        bad(json!({ "hold": [], "key": "f5", "mode": "hold" })),
        bad(json!({ "hold": [], "key": "f5" })),
        bad(json!({ "hold": "f4", "key": "np_add", "mode": "tap" })),
        bad(json!({ "hold": ["f4", "f4"], "key": "np_add", "mode": "tap" })),
        bad(json!({ "hold": [], "key": "f5", "mode": "through", "repeat_ms": 200 })),
        bad(json!({ "hold": [], "key": "f5", "mode": "tap", "repeat_ms": 0 })),
        bad(json!({ "hold": [], "key": "f5", "mode": "tap", "repeat": 200 })),
        bad(json!({ "mode": "tap" })),
        json!({ "label": "X", "presss": { "key": "f5", "mode": "tap" } }),
        json!({ "image": "../../secret", "press": { "key": "f5", "mode": "tap" } }),
        json!({}),
        json!(null),
        json!({ "left": { "key": "f5", "mode": "tap" } }),
    ];
    for settings in keys {
        let read = protocol::read(&message("keyDown", settings.clone()));
        assert!(matches!(read, Incoming::Bad { .. }), "{settings}: {read:?}");
    }
    for settings in [
        dial(json!({ "key": "f9", "mode": "tap" })),
        dial(json!({ "key": "f5", "mode": "through" })),
        dial(json!({ "key": "f5", "mode": "tap", "repeat_ms": 200 })),
        json!({ "image": "a/b", "left": { "key": "f5", "mode": "tap" } }),
        json!({ "press": { "key": "f5", "mode": "tap" } }),
    ] {
        let read = protocol::read(&message("dialRotate", settings.clone()));
        assert!(matches!(read, Incoming::Bad { .. }), "{settings}: {read:?}");
    }
}

#[test]
fn messages_become_events() {
    let key = json!({ "label": "X", "press": { "key": "f5", "mode": "tap" } });
    let dial = json!({ "right": { "hold": ["lalt"], "key": "f5", "mode": "tap" } });
    let ours = |event, settings: &Value| protocol::read(&message(event, settings.clone()));
    assert_eq!(
        ours("keyDown", &key),
        Incoming::Event(press("a", pip_plus()))
    );
    assert_eq!(ours("keyUp", &key), Incoming::Event(let_go("a")));
    assert_eq!(ours("willDisappear", &key), Incoming::Event(gone("a")));
    assert_eq!(
        ours("dialRotate", &dial),
        Incoming::Event(turn("a", pip_minus(), 2))
    );
    // A gesture that is not set does nothing, and is no fault.
    assert_eq!(ours("dialDown", &dial), Incoming::Nothing);
    let back = json!({ "event": "dialRotate", "context": "a",
        "payload": { "settings": dial, "ticks": -1 } });
    assert_eq!(protocol::read(&back.to_string()), Incoming::Nothing);
    assert_eq!(
        protocol::read(r#"{"event":"deviceDidDisconnect","device":"x"}"#),
        Incoming::Event(Event::DeckGone)
    );
    assert_eq!(protocol::read("no json"), Incoming::Nothing);
}

// ---- K-R10 and K-R12 ----

#[test]
fn k_r12_a_picture_is_shown_when_its_file_is_there_and_the_words_when_not() {
    let folder = TempFolder::new("k_r12");
    fs::create_dir_all(folder.0.join("imgs/keys")).unwrap();
    fs::create_dir_all(folder.0.join("imgs/strip")).unwrap();
    fs::write(folder.0.join("imgs/keys/drawn.png"), b"x").unwrap();
    fs::write(folder.0.join("imgs/strip/drawn.png"), b"x").unwrap();
    let face = |settings: Value| -> Vec<Value> {
        protocol::face("a", &cell(&settings).unwrap(), &folder.0)
            .iter()
            .map(|message| serde_json::from_str(message).unwrap())
            .collect()
    };
    let key = |image: &str| json!({ "label": "CAM +", "image": image, "press": { "key": "f5", "mode": "tap" } });
    let drawn = face(key("drawn"));
    assert_eq!(drawn[0]["event"], "setImage");
    assert_eq!(drawn[0]["context"], "a");
    assert_eq!(
        drawn[0]["payload"],
        json!({ "image": "imgs/keys/drawn.png" })
    );
    assert_eq!(drawn[1]["payload"], json!({}));
    let plain = face(key("not_drawn"));
    assert_eq!(plain[0]["payload"], json!({}));
    assert_eq!(plain[1]["event"], "setTitle");
    assert_eq!(plain[1]["payload"], json!({ "title": "CAM +" }));

    let dial = |image: &str| {
        json!({ "label": "WEAPONS", "hint": "- / +", "image": image,
            "left": { "key": "f5", "mode": "tap" } })
    };
    let drawn = face(dial("drawn"));
    assert_eq!(drawn.len(), 1);
    assert_eq!(drawn[0]["event"], "setFeedback");
    let want = json!({ "picture": "imgs/strip/drawn.png", "name": "", "hint": "" });
    assert_eq!(drawn[0]["payload"], want);
    let want = json!({ "picture": "", "name": "WEAPONS", "hint": "- / +" });
    assert_eq!(face(dial("not_drawn"))[0]["payload"], want);
}

/// The strip's names in the code are the layout file's, and the manifest's names are the ones the
/// layout tool writes into the profile.
#[test]
fn the_manifest_and_the_strip_layout_agree_with_the_code() {
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("sdPlugin");
    let read = |file: &str| -> Value {
        serde_json::from_str(&fs::read_to_string(root.join(file)).unwrap()).unwrap()
    };
    let layout = read("layouts/sckeys.json");
    let items = layout["items"].as_array().unwrap();
    let names: Vec<_> = items.iter().map(|i| i["key"].as_str().unwrap()).collect();
    assert_eq!(names, ["picture", "name", "hint"]);
    for item in items {
        let at: Vec<i64> = item["rect"]
            .as_array()
            .unwrap()
            .iter()
            .flat_map(Value::as_i64)
            .collect();
        assert!(at[0] + at[2] <= 200 && at[1] + at[3] <= 100, "{item}");
    }
    let manifest = read("manifest.json");
    assert_eq!(manifest["UUID"], "com.scmoza.sckeys");
    assert_eq!(manifest["Name"], "SC Keys");
    assert_eq!(manifest["Version"], "0.1.0.0");
    assert_eq!(
        manifest["Version"],
        concat!(env!("CARGO_PKG_VERSION"), ".0")
    );
    let action = &manifest["Actions"][0];
    assert_eq!(action["UUID"], "com.scmoza.sckeys.stroke");
    assert_eq!(action["Name"], "SC Keys");
    assert_eq!(action["Controllers"], json!(["Keypad", "Encoder"]));
    assert!(root
        .join(action["Encoder"]["layout"].as_str().unwrap())
        .is_file());
    for image in [
        &manifest["Icon"],
        &manifest["CategoryIcon"],
        &action["Icon"],
        &action["Encoder"]["Icon"],
        &action["States"][0]["Image"],
    ] {
        let image = image.as_str().unwrap();
        let there = |end: &str| root.join(format!("{image}.{end}")).is_file();
        assert!(there("png") || there("svg"), "{image}");
    }
}

// ---- K-R9 and K-R11: what the source must not hold ----

/// Only `send.rs` names a call of Windows, only `main.rs` takes it in, and only in a build with
/// the feature `real-keys` that is no test.
#[test]
fn k_r11_the_real_keyboard_is_in_one_file_behind_one_gate() {
    let src = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("src");
    let gate = r#"#[cfg(all(windows, feature = "real-keys", not(test)))]"#;
    for entry in fs::read_dir(src).unwrap() {
        let path = entry.unwrap().path();
        let name = path.file_name().unwrap().to_str().unwrap().to_owned();
        let text = fs::read_to_string(&path).unwrap();
        if name == "main.rs" {
            let lines: Vec<&str> = text.lines().collect();
            let uses: Vec<usize> = (0..lines.len())
                .filter(|at| lines[*at].contains("mod send") || lines[*at].contains("send::"))
                .collect();
            assert_eq!(uses.len(), 2, "the module, and the one place that uses it");
            assert!(lines[..uses[0]].ends_with(&[gate]));
            assert!(lines[..uses[1] - 1].ends_with(&[gate]));
        } else if name != "send.rs" && name != "tests.rs" {
            assert!(!text.contains("windows_sys"), "{name}");
        }
    }
}

// ---- made-up orders ----

/// xorshift64*: the same seed gives the same order.
struct Dice(u64);

impl Dice {
    fn roll(&mut self, sides: u64) -> u64 {
        self.0 ^= self.0 >> 12;
        self.0 ^= self.0 << 25;
        self.0 ^= self.0 >> 27;
        (self.0.wrapping_mul(0x2545_F491_4F6C_DD1D) >> 33) % sides
    }
}

const ORDERS: u64 = 12_000;

/// The cells an order presses and turns: camera and pips, side by side.
fn cells() -> Vec<Stroke> {
    let repeat = |hold: &[&str], name: &str, ms: Ms| {
        let repeat_ms = Some(ms);
        stroke(hold, name, Mode::Tap { repeat_ms })
    };
    vec![
        cam_plus(),
        zoom(),
        view_1(),
        stroke(&["f4"], "left", Mode::Through),
        stroke(&["f4"], "np_multiply", TAP_ONCE),
        pip_minus(),
        pip_plus(),
        pip_max(),
        repeat(&["lalt"], "f6", 200),
        repeat(&[], "f7", 200),
        stroke(&["lalt"], "f7", Mode::Through),
        stroke(&[], "f4", TAP_ONCE),
    ]
}

/// One made-up order of events, ended by the socket closing. `rough` mixes in the game leaving the
/// front and the user's own Alt and F4 going down and up, at any moment.
fn order(seed: u64, rough: bool, check: &mut impl FnMut(&Sim, &mut SimRunner)) -> Sim {
    let mut dice = Dice(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) | 1);
    let (sim, mut runner) = start();
    let cells = cells();
    let mut now = 0;
    for _ in 0..8 + dice.roll(30) {
        now += match dice.roll(4) {
            0 => 0,
            1 => dice.roll(60),
            2 => dice.roll(200),
            _ => dice.roll(700),
        };
        sim.run_to(&mut runner, now, || dice.roll(18));
        check(&sim, &mut runner);
        let at = dice.roll(cells.len() as u64) as usize;
        let (ctx, stroke) = (format!("cell {at}"), cells[at].clone());
        let event = match dice.roll(if rough { 13 } else { 10 }) {
            0..=3 => press(&ctx, stroke),
            4..=5 => let_go(&ctx),
            6..=7 => turn(&ctx, stroke, 1 + dice.roll(10) as u32),
            8 => Event::DialDown { ctx, stroke },
            9 if dice.roll(8) == 0 => Event::DeckGone,
            9 => gone(&ctx),
            10 => {
                sim.set_front(dice.roll(3) > 0);
                continue;
            }
            _ => {
                let vk = [VK_LEFT_ALT, VK_RIGHT_ALT, VK_F4][dice.roll(3) as usize];
                sim.set_other(vk, dice.roll(3) == 0);
                continue;
            }
        };
        runner.feed(event);
        check(&sim, &mut runner);
    }
    runner.feed(Event::SocketClosed);
    check(&sim, &mut runner);
    // Not the gate's doing at the end of the program: the keys are up before that.
    assert!(sim.ours().is_empty(), "seed {seed}: {:?}", sim.lines());
    sim
}

/// K-R1, K-R2 and K-R4 over made-up orders, looked at in what the keyboard got.
#[test]
fn k_r2_and_k_r4_hold_over_made_up_orders_of_events() {
    let mut met = BTreeMap::new();
    for seed in 1..=ORDERS {
        let mut refusals = Vec::new();
        let sim = order(seed, true, &mut |sim, runner| {
            refusals.extend(runner.take_refusal());
            let held = sim.ours();
            let has = |key| held.contains(&key);
            assert!(!(has(Key::F4) && has(Key::LALT)), "seed {seed}");
        });
        // The core alone keeps F4 and Alt apart: the gate never had to.
        assert!(!refusals.contains(&Refusal::OwnAltF4), "seed {seed}");
        let mut down: Vec<Key> = Vec::new();
        for sent in sim.sent().iter() {
            if sent.down {
                assert!(!down.contains(&sent.key), "seed {seed}: {sent:?} twice");
                down.push(sent.key);
            } else {
                assert!(
                    down.contains(&sent.key),
                    "seed {seed}: {sent:?} was not down"
                );
                down.retain(|key| *key != sent.key);
            }
            let both = down.contains(&Key::F4) && down.contains(&Key::LALT);
            assert!(!both, "seed {seed}: Alt + F4 at {}", sent.at);
        }
        assert!(down.is_empty(), "seed {seed}: {down:?} left down");
        for why in refusals {
            *met.entry(format!("{why:?}")).or_insert(0) += 1;
        }
    }
    // The orders did meet what they are made for.
    assert!(
        met["UserAltF4"] > 1_000 && met["NotInFront"] > 1_000,
        "{met:?}"
    );
}

/// K-R2's look at the user's keys and K-R6's at the window, seen from outside: whenever a key goes
/// down, neither stands against it. Checked by a keyboard of its own.
#[test]
fn k_r2_and_k_r6_hold_at_every_key_down_of_made_up_orders() {
    for seed in 1..=ORDERS {
        let mut seen = 0;
        let mut since = None;
        order(seed, true, &mut |sim, runner| {
            // A hold that the user's own key makes dangerous is over within two looks.
            let alt = sim.other(VK_LEFT_ALT) || sim.other(VK_RIGHT_ALT);
            let held = sim.ours();
            let clash =
                (held.contains(&Key::F4) && alt) || (held.contains(&Key::LALT) && sim.other(VK_F4));
            since = clash.then(|| since.unwrap_or(runner.now()));
            if let Some(since) = since {
                assert!(runner.now() - since <= 2 * USER_LOOK, "seed {seed}");
            }
            // Nothing changes between two checks but at the moment of the last one.
            let sent = sim.sent();
            for sent in &sent[seen..] {
                if !sent.down {
                    continue;
                }
                assert!(sim.front(), "seed {seed}: {sent:?} to another window");
                let alt = sim.other(VK_LEFT_ALT) || sim.other(VK_RIGHT_ALT);
                assert!(!(sent.key == Key::F4 && alt), "seed {seed}: {sent:?}");
                let clash = sent.key == Key::LALT && sim.other(VK_F4);
                assert!(!clash, "seed {seed}: {sent:?}");
            }
            seen = sent.len();
        });
    }
}

/// K-R3 and K-R1 over the orders in which nothing forces a hold to end early.
#[test]
fn k_r3_holds_over_made_up_orders_of_events() {
    let mut holds = 0;
    for seed in 1..=ORDERS {
        let sim = order(seed, false, &mut |_, _| {});
        let sent = sim.sent();
        let end = sent.last().map_or(0, |s| s.at);
        for (at, down) in sent.iter().enumerate() {
            let hold = down.down && matches!(sent.get(at + 1), Some(next) if next.down);
            if !hold {
                continue;
            }
            let up = sent[at..]
                .iter()
                .find(|s| s.key == down.key && !s.down)
                .unwrap();
            // The closing socket is the one thing here that ends a hold at once.
            if down.key == Key::F4 && up.at != end {
                assert!(
                    up.at - down.at >= MIN_HOLD,
                    "seed {seed}: {down:?} to {}",
                    up.at
                );
                holds += 1;
            }
        }
        // K-R1: a hold key goes down only when nothing else is, and GAP after the last one.
        let mut held = 0;
        let mut last_up = None;
        for s in sent.iter() {
            if s.down && held == 0 {
                assert!(
                    last_up.is_none_or(|up| s.at >= up + GAP),
                    "seed {seed}: {s:?}"
                );
            }
            held = if s.down { held + 1 } else { held - 1 };
            assert!(held <= 2, "seed {seed}");
            if !s.down {
                last_up = Some(s.at);
            }
        }
    }
    assert!(holds > 5_000, "{holds}");
}

/// The core says when it wants to be asked again, and gives one key-down at a time.
#[test]
fn k_r11_the_core_is_a_function_of_events_and_time() {
    let script = [
        (0, press("a", zoom())),
        (40, Event::Tick),
        (100, Event::Tick),
    ];
    let play = || -> Vec<Vec<Act>> {
        let mut core = Core::new();
        script
            .iter()
            .map(|(at, event)| core.step(*at, event.clone()))
            .collect()
    };
    let f4 = Act::Down(Key::F4);
    let (down, up) = (Act::Down(key("np_add")), Act::Up(key("np_add")));
    assert_eq!(play(), [vec![f4], vec![down], vec![up]]);
    assert_eq!(play(), play());
}

/// One connection, to the app on this PC, and no file written.
#[test]
fn k_r9_the_program_connects_to_the_app_alone_and_writes_no_file() {
    let src = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("src");
    let mut connects = Vec::new();
    for entry in fs::read_dir(src).unwrap() {
        let path = entry.unwrap().path();
        if path.ends_with("tests.rs") {
            continue;
        }
        let text = fs::read_to_string(&path).unwrap();
        connects.extend(
            text.lines()
                .filter(|l| l.contains("connect("))
                .map(str::to_owned),
        );
        for writes in [
            "File::",
            "fs::write",
            "OpenOptions",
            "create_dir",
            "UdpSocket",
            "Command::",
        ] {
            assert!(!text.contains(writes), "{} has {writes}", path.display());
        }
    }
    assert_eq!(connects.len(), 1, "{connects:?}");
    assert!(connects[0].contains(r#"TcpStream::connect(("127.0.0.1", launch.port))"#));
}

struct TempFolder(PathBuf);

impl TempFolder {
    fn new(name: &str) -> TempFolder {
        let name = format!("sckeys-{name}-{}", std::process::id());
        let path = std::env::temp_dir().join(name);
        fs::create_dir_all(&path).unwrap();
        TempFolder(path)
    }
}

impl Drop for TempFolder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}
