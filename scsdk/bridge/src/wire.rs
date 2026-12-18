//! The lines of plan 7.3: one JSON object per line, from closed sets.
//!
//! A frame is printed whole, as JSON made from the descriptor of the copied protos
//! (`scsdk/proto/`, compiled by `build.rs`), never by hand-written mapping: the typed frame of
//! CIG's `sc-telemetry-proto` is encoded and read again as a dynamic message of that descriptor
//! (crate `prost-reflect`, its `serde` feature). The rules: proto field names as written, enums
//! by their full proto names, 64-bit integers as JSON numbers, a field without presence always
//! printed (a zero is `0`), an `optional` field or a sub-message that is not set left out, a
//! repeated field an array also when empty.

use std::sync::LazyLock;

use prost::Message;
use prost_reflect::{DescriptorPool, DynamicMessage, Kind, MessageDescriptor, SerializeOptions};
use sc_field_catalog::{format, Surface, Value as FieldValue, FIELDS};
use sc_telemetry_client::{ConnectionStatus, TrackedContract};
use serde_json::json;

/// The descriptor set `build.rs` made from `scsdk/proto/`.
pub const DESCRIPTOR: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/telemetry.descriptor"));

/// No line is longer than this, in bytes (the newline not counted).
pub const MAX_LINE: usize = 256 * 1024;

/// The frame's message, by its full proto name.
pub const FRAME_MESSAGE: &str = "sc.game.telemetry.v1.TelemetryStreamResponse";

/// The tracked contract's details, by full proto name.
pub const CONTRACT_MESSAGE: &str = "sc.game.telemetry.v1.ContractDetails";

/// The `state` words of a `status` line.
pub const STATES: [&str; 5] = ["connecting", "connected", "disconnected", "unauthenticated", "no-passphrase"];

/// The `auth` words: where the passphrase in use came from.
pub const AUTHS: [&str; 3] = ["profile", "user.cfg", "none"];

/// The `why` words of a `disconnected` line.
pub const WHYS: [&str; 7] = ["ended", "connect", "unavailable", "throttled", "unimplemented", "malformed", "rpc"];

/// The `profile` words of a `no-passphrase` line and of `facts`.
pub const PROFILES: [&str; 3] = ["read", "missing", "unreadable"];

/// The pool of the copied protos.
pub static POOL: LazyLock<DescriptorPool> =
    LazyLock::new(|| DescriptorPool::decode(DESCRIPTOR).expect("the build's descriptor set decodes"));

/// A message of the copied protos, by full name.
pub fn descriptor(name: &str) -> MessageDescriptor {
    POOL.get_message_by_name(name)
        .unwrap_or_else(|| panic!("{name} is in scsdk/proto"))
}

fn options() -> SerializeOptions {
    SerializeOptions::new()
        .stringify_64_bit_integers(false)
        .use_enum_numbers(false)
        .use_proto_field_name(true)
        .skip_default_fields(false)
}

/// The JSON text of a typed message, through the descriptor named `name`.
pub fn message_json<M: Message>(message: &M, name: &str) -> Result<String, String> {
    let bytes = message.encode_to_vec();
    let dynamic = DynamicMessage::decode(descriptor(name), bytes.as_slice()).map_err(|e| e.to_string())?;
    let mut out = Vec::with_capacity(bytes.len() * 4);
    let mut serializer = serde_json::Serializer::new(&mut out);
    dynamic
        .serialize_with_options(&mut serializer, &options())
        .map_err(|e| e.to_string())?;
    String::from_utf8(out).map_err(|e| e.to_string())
}

/// `{"t":"hello",...}`
pub fn hello() -> String {
    json!({
        "t": "hello",
        "bridge": crate::BRIDGE_VERSION,
        "sdk_tag": crate::SDK_TAG,
        "sdk_commit": &crate::SDK_COMMIT[..12.min(crate::SDK_COMMIT.len())],
        "schema": crate::SCHEMA,
        "fields": FIELDS.len(),
    })
    .to_string()
}

/// `{"t":"status","state":"connecting","auth":...,"attempt":n}`
pub fn connecting(auth: &str, attempt: u32) -> String {
    json!({"t": "status", "state": "connecting", "auth": auth, "attempt": attempt}).to_string()
}

/// `{"t":"status","state":"connected","auth":...,"actions":n}`
pub fn connected(auth: &str, actions: usize) -> String {
    json!({"t": "status", "state": "connected", "auth": auth, "actions": actions}).to_string()
}

/// `{"t":"status","state":"disconnected","why":...[,"code":n]}`
pub fn disconnected(why: &str, code: Option<i32>) -> String {
    match code {
        Some(code) => json!({"t": "status", "state": "disconnected", "why": why, "code": code}),
        None => json!({"t": "status", "state": "disconnected", "why": why}),
    }
    .to_string()
}

/// `{"t":"status","state":"unauthenticated","auth":...}`
pub fn unauthenticated(auth: &str) -> String {
    json!({"t": "status", "state": "unauthenticated", "auth": auth}).to_string()
}

/// `{"t":"status","state":"no-passphrase","profile":...}`
pub fn no_passphrase(profile: &str) -> String {
    json!({"t": "status", "state": "no-passphrase", "profile": profile}).to_string()
}

/// The class of a failure, from the text of CIG's `ConnectionStatus::Disconnected { last_error }`:
/// one of [`WHYS`], with the gRPC code when the text gives one. The text itself is never printed.
///
/// `None` (before the first attempt, and after the game ended the stream with OK) is `ended`. CIG's
/// `ClientError` gives the forms: `could not reach the game at ...` and `... is not a usable
/// telemetry endpoint ...` (`connect`), `malformed telemetry frame ...` (`malformed`) and
/// `telemetry RPC failed: code: '<tonic's description of the code>'...` (the code by its
/// description: 14 `unavailable`, 8 `throttled`, 12 `unimplemented`, another `rpc`). A text that
/// fits none is `rpc` with no code.
pub fn why(last_error: Option<&str>) -> (&'static str, Option<i32>) {
    let Some(text) = last_error else {
        return ("ended", None);
    };
    if text.starts_with("could not reach the game at") || text.contains("is not a usable telemetry endpoint") {
        return ("connect", None);
    }
    if text.starts_with("malformed telemetry frame") {
        return ("malformed", None);
    }
    let Some(rest) = text.strip_prefix("telemetry RPC failed: code: '") else {
        return ("rpc", None);
    };
    let Some(end) = rest.find('\'') else {
        return ("rpc", None);
    };
    let description = &rest[..end];
    let code = (0..=16).find(|&n| tonic::Code::from_i32(n).description() == description);
    match code {
        Some(14) => ("unavailable", Some(14)),
        Some(8) => ("throttled", Some(8)),
        Some(12) => ("unimplemented", Some(12)),
        other => ("rpc", other),
    }
}

/// The `disconnected` line for a status, or `None` for a status that is not a disconnection.
pub fn disconnected_line(status: &ConnectionStatus) -> Option<String> {
    match status {
        ConnectionStatus::Disconnected { last_error } => {
            let (why, code) = why(last_error.as_deref());
            Some(disconnected(why, code))
        }
        _ => None,
    }
}

/// `{"t":"frame","gap":n,"frame":{...}[,"fields":{...}]}`
pub fn frame(gap: u64, frame: &sc_telemetry_proto::v1::TelemetryStreamResponse, fields: bool) -> Result<String, String> {
    let body = message_json(frame, FRAME_MESSAGE)?;
    let mut line = format!("{{\"t\":\"frame\",\"gap\":{gap},\"frame\":{body}");
    if fields {
        line.push_str(",\"fields\":");
        line.push_str(&fields_json(frame));
    }
    line.push('}');
    Ok(line)
}

/// For each id of CIG's catalog, `{"v": read(), "text": format(Title)}`, or `null` when `read()`
/// gives none.
pub fn fields_json(frame: &sc_telemetry_proto::v1::TelemetryStreamResponse) -> String {
    let mut out = String::from("{");
    for (index, def) in FIELDS.iter().enumerate() {
        if index > 0 {
            out.push(',');
        }
        out.push_str(&serde_json::to_string(def.id).expect("a string"));
        out.push(':');
        match def.read(frame) {
            None => out.push_str("null"),
            Some(value) => {
                let text = format(def, value, Surface::Title);
                out.push_str("{\"v\":");
                out.push_str(&value_json(value));
                out.push_str(",\"text\":");
                out.push_str(&serde_json::to_string(&text).expect("a string"));
                out.push('}');
            }
        }
    }
    out.push('}');
    out
}

fn number<T: serde::Serialize>(value: T) -> String {
    serde_json::to_string(&value).unwrap_or_else(|_| "null".to_owned())
}

/// A catalog value as JSON. A float is written as its shortest `f32` text (`0.82`, not
/// `0.8199999928474426`); a float that is not finite is `null`.
pub fn value_json(value: FieldValue<'_>) -> String {
    match value {
        FieldValue::F32(v) => number(v),
        FieldValue::Bool(v) => number(v),
        FieldValue::I32(v) => number(v),
        FieldValue::I64(v) => number(v),
        FieldValue::U32(v) => number(v),
        FieldValue::Str(v) => number(v),
        FieldValue::Enum { ordinal, name } => format!("{{\"ordinal\":{},\"name\":{}}}", ordinal, number(name)),
        FieldValue::Gauge { current, max } => format!("{{\"current\":{},\"max\":{}}}", number(current), number(max)),
        FieldValue::Availability { enabled, active } => format!("{{\"enabled\":{enabled},\"active\":{active}}}"),
    }
}

/// `{"t":"contract","revision":n,"details":{...}|null}`: CIG's latched contract. With no tracked
/// contract the revision is 0 and the details `null`.
pub fn contract(tracked: Option<&TrackedContract>) -> Result<String, String> {
    let revision = tracked.map_or(0, |t| t.revision);
    let details = match tracked.and_then(|t| t.details.as_deref()) {
        Some(details) => message_json(details, CONTRACT_MESSAGE)?,
        None => "null".to_owned(),
    };
    Ok(format!("{{\"t\":\"contract\",\"revision\":{revision},\"details\":{details}}}"))
}

/// The `gap` of a frame: how many sequence numbers lie between it and the last frame printed (0
/// for the first, and when the number did not rise). One rule for `run` and `dump`.
pub fn gap(last: Option<u64>, seq: u64) -> u64 {
    match last {
        Some(prev) if seq > prev => seq - prev - 1,
        _ => 0,
    }
}

/// Protobuf's own word for a field's type, in lower case.
fn type_word(kind: &Kind) -> &'static str {
    match kind {
        Kind::Double => "double",
        Kind::Float => "float",
        Kind::Int64 => "int64",
        Kind::Uint64 => "uint64",
        Kind::Int32 => "int32",
        Kind::Fixed64 => "fixed64",
        Kind::Fixed32 => "fixed32",
        Kind::Bool => "bool",
        Kind::String => "string",
        Kind::Message(_) => "message",
        Kind::Bytes => "bytes",
        Kind::Uint32 => "uint32",
        Kind::Enum(_) => "enum",
        Kind::Sfixed32 => "sfixed32",
        Kind::Sfixed64 => "sfixed64",
        Kind::Sint32 => "sint32",
        Kind::Sint64 => "sint64",
    }
}

fn text(value: &str) -> String {
    serde_json::to_string(value).expect("a string")
}

/// `{"t":"layout",...}`, the line of `scbridge layout` (plan T1009 4.2), made from [`POOL`]:
/// every message and enum whose full name starts with the schema's package, in the pool's order,
/// a message's fields in declaration order. `hash` is the first 16 hex digits of the SHA-256 of
/// [`DESCRIPTOR`]; `optional` is the field's `proto3_optional` flag only; `oneof` the index of a
/// real oneof (a proto3 `optional` field's own synthetic oneof is `null`); an enum maps each
/// number to its value's name as the protos write it (the first name, where two share a number).
/// Written by hand, not through `serde_json::Value`, so that the order is the descriptor's.
pub fn layout() -> String {
    let prefix = format!("{}.", crate::SCHEMA);
    let hash = crate::sha256::hex(DESCRIPTOR);
    let mut out = format!(
        "{{\"t\":\"layout\",\"schema\":{},\"hash\":{},\"frame\":{},\"contract\":{},\"messages\":{{",
        text(crate::SCHEMA),
        text(&hash[..16]),
        text(FRAME_MESSAGE),
        text(CONTRACT_MESSAGE)
    );
    for (n, message) in POOL.all_messages().filter(|m| m.full_name().starts_with(&prefix)).enumerate() {
        if n > 0 {
            out.push(',');
        }
        out.push_str(&text(message.full_name()));
        out.push_str(":[");
        for (i, field) in message.fields().enumerate() {
            if i > 0 {
                out.push(',');
            }
            let proto = field.field_descriptor_proto();
            let optional = proto.proto3_optional();
            let kind = field.kind();
            let type_name = match &kind {
                Kind::Message(d) => d.full_name().to_owned(),
                Kind::Enum(d) => d.full_name().to_owned(),
                _ => String::new(),
            };
            let oneof = match (optional, proto.oneof_index) {
                (false, Some(index)) => index.to_string(),
                _ => "null".to_owned(),
            };
            out.push_str(&format!(
                "{{\"name\":{},\"number\":{},\"type\":\"{}\",\"type_name\":{},\"repeated\":{},\"optional\":{},\"oneof\":{}}}",
                text(field.name()),
                field.number(),
                type_word(&kind),
                text(&type_name),
                field.is_list() || field.is_map(),
                optional,
                oneof
            ));
        }
        out.push(']');
    }
    out.push_str("},\"enums\":{");
    for (n, e) in POOL.all_enums().filter(|e| e.full_name().starts_with(&prefix)).enumerate() {
        if n > 0 {
            out.push(',');
        }
        out.push_str(&text(e.full_name()));
        out.push_str(":{");
        let mut seen = Vec::new();
        for value in e.values() {
            if seen.contains(&value.number()) {
                continue;
            }
            if !seen.is_empty() {
                out.push(',');
            }
            seen.push(value.number());
            out.push_str(&format!("\"{}\":{}", value.number(), text(value.name())));
        }
        out.push('}');
    }
    out.push_str("}}");
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use sc_telemetry_proto::v1::{
        FrameHeader, TelemetryStreamResponse, VehicleFlight, VehicleFlightInstruments, VehicleFrame,
        VehicleState,
    };

    fn with_altitude(altitude: Option<f32>) -> TelemetryStreamResponse {
        TelemetryStreamResponse {
            header: Some(FrameHeader { sequence: 7, game_time_unix_ms: 0 }),
            vehicle: Some(VehicleFrame {
                state: Some(VehicleState {
                    flight: Some(VehicleFlight {
                        instruments: Some(VehicleFlightInstruments { altitude, ..Default::default() }),
                        ..Default::default()
                    }),
                    ..Default::default()
                }),
            }),
            ..Default::default()
        }
    }

    fn instruments(line: &str) -> serde_json::Value {
        let v: serde_json::Value = serde_json::from_str(line).expect("a line is JSON");
        v["frame"]["vehicle"]["state"]["flight"]["instruments"].clone()
    }

    #[test]
    fn an_unset_optional_is_absent_and_a_set_zero_is_printed() {
        let unset = instruments(&frame(0, &with_altitude(None), false).unwrap());
        assert!(unset.is_object());
        assert!(unset.get("altitude").is_none(), "unset optional printed: {unset}");
        let zero = instruments(&frame(0, &with_altitude(Some(0.0)), false).unwrap());
        assert_eq!(zero["altitude"], json!(0.0));
    }

    #[test]
    fn a_zero_in_a_field_without_presence_is_printed() {
        let line = frame(0, &with_altitude(None), false).unwrap();
        let ins = instruments(&line);
        assert_eq!(ins["radar_altitude"], json!(0.0), "a no-presence zero is printed: {ins}");
        let v: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(v["frame"]["header"]["game_time_unix_ms"], json!(0));
        assert_eq!(v["frame"]["header"]["sequence"], json!(7), "64-bit integers are numbers");
        // A sub-message that is not set is left out.
        assert!(v["frame"].get("actor").is_none());
    }

    #[test]
    fn floats_keep_their_f32_text() {
        assert_eq!(value_json(FieldValue::F32(0.82)), "0.82");
        assert_eq!(value_json(FieldValue::F32(f32::NAN)), "null");
    }

    #[test]
    fn each_why_text_is_placed_and_never_printed() {
        assert_eq!(why(None), ("ended", None));
        assert_eq!(why(Some("could not reach the game at `127.0.0.1:1` within 5s: x")), ("connect", None));
        assert_eq!(why(Some("malformed telemetry frame, stream abandoned: y")), ("malformed", None));
        let unavailable = format!("telemetry RPC failed: {}", tonic::Status::unavailable("z"));
        assert_eq!(why(Some(&unavailable)), ("unavailable", Some(14)));
        let throttled = format!("telemetry RPC failed: {}", tonic::Status::resource_exhausted("z"));
        assert_eq!(why(Some(&throttled)), ("throttled", Some(8)));
        let unimplemented = format!("telemetry RPC failed: {}", tonic::Status::unimplemented("z"));
        assert_eq!(why(Some(&unimplemented)), ("unimplemented", Some(12)));
        let internal = format!("telemetry RPC failed: {}", tonic::Status::internal("z"));
        assert_eq!(why(Some(&internal)), ("rpc", Some(13)));
        assert_eq!(why(Some("something new")), ("rpc", None));
        let line = disconnected_line(&ConnectionStatus::Disconnected { last_error: Some("secret text".into()) }).unwrap();
        assert!(!line.contains("secret"));
    }
}
