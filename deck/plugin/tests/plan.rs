//! `sckeys --dry --plan`: every stroke of a layout file as its timed list of key actions.
//! After a change that is meant to move the timings: `SCKEYS_WRITE=1 cargo test --test plan`
//! writes the expected file again; read what changed before committing it.

use std::fs;
use std::path::PathBuf;
use std::process::{Command, Output};

fn file(name: &str) -> PathBuf {
    let tests = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests");
    tests.join(name)
}

fn plan(layout: &str) -> Output {
    Command::new(env!("CARGO_BIN_EXE_sckeys"))
        .args(["--dry", "--plan"])
        .arg(file(layout))
        .output()
        .unwrap()
}

#[test]
fn the_sample_layouts_plan_is_the_expected_one() {
    let got = plan("layout_sample.json");
    let errors = String::from_utf8_lossy(&got.stderr);
    assert_eq!(got.status.code(), Some(0), "{errors}");
    let got = String::from_utf8(got.stdout).unwrap().replace("\r\n", "\n");
    let expected = file("layout_sample.expected.txt");
    if std::env::var_os("SCKEYS_WRITE").is_some() {
        fs::write(&expected, &got).unwrap();
    }
    let want = fs::read_to_string(expected).unwrap().replace("\r\n", "\n");
    for (at, (got, want)) in got.lines().zip(want.lines()).enumerate() {
        assert_eq!(got, want, "line {}", at + 1);
    }
    assert_eq!(got.lines().count(), want.lines().count());
}

#[test]
fn a_layout_with_f4_and_alt_in_one_stroke_exits_2() {
    let got = plan("layout_alt_f4.json");
    assert_eq!(got.status.code(), Some(2));
    assert!(
        got.stdout.is_empty(),
        "nothing is shown of a layout that is refused"
    );
    let errors = String::from_utf8_lossy(&got.stderr);
    assert!(errors.contains("Bad / key 1,0"), "{errors}");
    assert!(errors.contains("closes the game"), "{errors}");
}
