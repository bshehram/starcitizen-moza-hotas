//! Makes the descriptor set of the copied protos (`scsdk/proto/`, CIG's, byte for byte) for
//! `src/wire.rs`, and hands the pin of `scsdk/sdk_manifest.json` to the program (the `hello` line).
//! `protoc` is the one on `PATH`, or the one `PROTOC` names, as for CIG's own `sc-telemetry-proto`.

use std::{env, fs, path::PathBuf, process::Command};

const PROTO_FILES: [&str; 2] = [
    "sc/game/telemetry/v1/api.proto",
    "sc/game/telemetry/v1/types.proto",
];

fn main() {
    let bridge = PathBuf::from(env::var("CARGO_MANIFEST_DIR").expect("cargo sets CARGO_MANIFEST_DIR"));
    let scsdk = bridge.parent().expect("bridge/ sits in scsdk/").to_path_buf();
    let proto_root = scsdk.join("proto");
    for file in PROTO_FILES {
        println!("cargo:rerun-if-changed={}", proto_root.join(file).display());
    }
    let manifest = scsdk.join("sdk_manifest.json");
    println!("cargo:rerun-if-changed={}", manifest.display());
    println!("cargo:rerun-if-env-changed=PROTOC");

    let out = PathBuf::from(env::var("OUT_DIR").expect("cargo sets OUT_DIR")).join("telemetry.descriptor");
    let protoc = env::var_os("PROTOC").unwrap_or_else(|| "protoc".into());
    let status = Command::new(&protoc)
        .arg("--include_imports")
        .arg(format!("--descriptor_set_out={}", out.display()))
        .arg(format!("--proto_path={}", proto_root.display()))
        .args(PROTO_FILES)
        .status()
        .expect("protoc runs (on PATH, or named by PROTOC)");
    assert!(status.success(), "protoc refused scsdk/proto");

    let text = fs::read(&manifest).expect("scsdk/sdk_manifest.json is readable");
    let pin: serde_json::Value = serde_json::from_slice(&text).expect("scsdk/sdk_manifest.json is JSON");
    for (key, name) in [
        ("tag", "SCBRIDGE_SDK_TAG"),
        ("commit", "SCBRIDGE_SDK_COMMIT"),
        ("schema", "SCBRIDGE_SCHEMA"),
    ] {
        let value = pin["sdk"][key].as_str().expect("the manifest's sdk table has the key");
        assert!(value.bytes().all(|b| b.is_ascii_graphic()), "a plain manifest value");
        println!("cargo:rustc-env={name}={value}");
    }
}
