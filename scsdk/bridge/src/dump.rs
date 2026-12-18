//! `scbridge dump`: a capture file (CIG's format, what `run --capture` writes: each record a
//! varint length, then one `TelemetryStreamResponse`) printed as `run` prints its frames: the
//! `hello` line, then one `frame` line per record, with the `gap` worked out from the sequence
//! numbers by `run`'s rule ([`wire::gap`]). No network, no passphrase, no `--live`.
//!
//! The file is read as a stream, one record at a time. A record the file ends inside, or one that
//! does not decode, ends the dump there: every whole frame before it is printed. A frame line over
//! 256 KiB is not printed, as in `run`, and its sequence number counts in the next frame's gap.

use std::io::{self, BufReader, Read, Write};

use prost::Message;
use sc_telemetry_proto::v1::TelemetryStreamResponse;

use crate::wire;

/// A record longer than this is taken as a damaged length, not read (CIG's transport refuses a
/// message over 4 MiB by default; this leaves room).
pub const MAX_RECORD: u64 = 64 * 1024 * 1024;

/// How a dump ended. `record` counts from 0.
#[derive(Debug)]
pub enum End {
    /// The file ended at a record's boundary.
    Clean,
    /// The file ends inside this record.
    Cut { record: u64 },
    /// This record does not decode (or its length is past [`MAX_RECORD`]).
    Undecodable { record: u64, why: String },
    /// The file could not be read.
    Read(io::Error),
    /// The output failed.
    Output(io::Error),
}

fn finish(out: &mut impl Write, end: End) -> End {
    match out.flush() {
        Ok(()) => end,
        Err(e) => End::Output(e),
    }
}

/// One byte, or `None` at the end of the input.
fn byte(input: &mut impl Read) -> io::Result<Option<u8>> {
    let mut one = [0u8; 1];
    loop {
        match input.read(&mut one) {
            Ok(0) => return Ok(None),
            Ok(_) => return Ok(Some(one[0])),
            Err(e) if e.kind() == io::ErrorKind::Interrupted => continue,
            Err(e) => return Err(e),
        }
    }
}

/// Prints `input` as lines on `out`; the over-size note goes to stderr.
pub fn dump(input: impl Read, fields: bool, out: &mut impl Write) -> End {
    let mut input = BufReader::new(input);
    if let Err(e) = writeln!(out, "{}", wire::hello()) {
        return End::Output(e);
    }
    let mut last: Option<u64> = None;
    let mut record: u64 = 0;
    loop {
        // The length, a varint of at most ten bytes.
        let mut length: u64 = 0;
        let mut shift = 0u32;
        let mut started = false;
        loop {
            let b = match byte(&mut input) {
                Ok(Some(b)) => b,
                Ok(None) if started => return finish(out, End::Cut { record }),
                Ok(None) => return finish(out, End::Clean),
                Err(e) => return finish(out, End::Read(e)),
            };
            started = true;
            if shift >= 64 {
                return finish(out, End::Undecodable { record, why: "a length of more than ten bytes".to_owned() });
            }
            length |= u64::from(b & 0x7f) << shift;
            if b & 0x80 == 0 {
                break;
            }
            shift += 7;
        }
        if length > MAX_RECORD {
            return finish(out, End::Undecodable { record, why: format!("a length of {length} bytes") });
        }
        let mut body = vec![0u8; length as usize];
        if let Err(e) = input.read_exact(&mut body) {
            let end = if e.kind() == io::ErrorKind::UnexpectedEof { End::Cut { record } } else { End::Read(e) };
            return finish(out, end);
        }
        let frame = match TelemetryStreamResponse::decode(body.as_slice()) {
            Ok(frame) => frame,
            Err(e) => return finish(out, End::Undecodable { record, why: e.to_string() }),
        };
        let seq = frame.header.as_ref().map_or(0, |h| h.sequence);
        match wire::frame(wire::gap(last, seq), &frame, fields) {
            Ok(line) if line.len() <= wire::MAX_LINE => {
                if let Err(e) = writeln!(out, "{line}") {
                    return End::Output(e);
                }
                last = Some(seq);
            }
            Ok(line) => eprintln!("scbridge: record {record} (sequence {seq}) makes a line of {} bytes, over 256 KiB: not printed", line.len()),
            Err(e) => eprintln!("scbridge: record {record} (sequence {seq}) was not printed ({e})"),
        }
        record += 1;
    }
}
