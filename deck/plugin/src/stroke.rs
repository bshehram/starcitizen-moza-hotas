//! Settings to strokes: the key table, and what is refused (K-R2, K-R7, K-R8).

use serde_json::{Map, Value};

/// How a key goes out: by scan code alone, or by its virtual key with the scan code beside it.
/// The second way is for keys that share a scan code with another key: the numpad digits share
/// theirs with the arrows, and NumLock would decide which is meant (K-R7).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Way {
    Scan,
    Virtual,
    VirtualExtended,
}

struct Row {
    name: &'static str,
    vk: u16,
    scan: u16,
    way: Way,
}

const fn row(name: &'static str, vk: u16, scan: u16, way: Way) -> Row {
    Row {
        name,
        vk,
        scan,
        way,
    }
}

/// Every key this plugin can press, by the game's own name. Nothing else is ever sent.
const TABLE: [Row; 28] = [
    row("f4", 0x73, 0x3e, Way::Scan),
    row("f5", 0x74, 0x3f, Way::Scan),
    row("f6", 0x75, 0x40, Way::Scan),
    row("f7", 0x76, 0x41, Way::Scan),
    row("f8", 0x77, 0x42, Way::Scan),
    row("lalt", 0xa4, 0x38, Way::Scan),
    row("np_add", 0x6b, 0x4e, Way::Scan),
    row("np_subtract", 0x6d, 0x4a, Way::Scan),
    row("np_multiply", 0x6a, 0x37, Way::Scan),
    row("np_0", 0x60, 0x52, Way::Virtual),
    row("np_1", 0x61, 0x4f, Way::Virtual),
    row("np_2", 0x62, 0x50, Way::Virtual),
    row("np_3", 0x63, 0x51, Way::Virtual),
    row("np_4", 0x64, 0x4b, Way::Virtual),
    row("np_5", 0x65, 0x4c, Way::Virtual),
    row("np_6", 0x66, 0x4d, Way::Virtual),
    row("np_7", 0x67, 0x47, Way::Virtual),
    row("np_8", 0x68, 0x48, Way::Virtual),
    row("np_9", 0x69, 0x49, Way::Virtual),
    row("left", 0x25, 0x4b, Way::VirtualExtended),
    row("right", 0x27, 0x4d, Way::VirtualExtended),
    row("up", 0x26, 0x48, Way::VirtualExtended),
    row("down", 0x28, 0x50, Way::VirtualExtended),
    row("pgup", 0x21, 0x49, Way::VirtualExtended),
    row("pgdn", 0x22, 0x51, Way::VirtualExtended),
    row("p", 0x50, 0x19, Way::Scan),
    row("i", 0x49, 0x17, Way::Scan),
    row("o", 0x4f, 0x18, Way::Scan),
];

/// Windows' virtual key for "an Alt key, left or right".
pub const VK_ANY_ALT: u16 = 0x12;

/// A key of the table: the only thing a sender takes.
#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Key(usize);

/// What a key looks like to `SendInput`.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Wire {
    /// 0 when the scan code alone names the key.
    pub vk: u16,
    pub scan: u16,
    /// `KEYEVENTF_SCANCODE`.
    pub by_scan: bool,
    /// `KEYEVENTF_EXTENDEDKEY`.
    pub extended: bool,
}

impl Key {
    pub const F4: Key = Key(0);
    pub const LALT: Key = Key(5);

    pub fn named(name: &str) -> Option<Key> {
        TABLE.iter().position(|row| row.name == name).map(Key)
    }

    pub fn all() -> impl Iterator<Item = Key> {
        (0..TABLE.len()).map(Key)
    }

    pub fn name(self) -> &'static str {
        TABLE[self.0].name
    }

    /// The virtual key that Windows' key state is asked for.
    pub fn state_vk(self) -> u16 {
        TABLE[self.0].vk
    }

    pub fn wire(self) -> Wire {
        let row = &TABLE[self.0];
        Wire {
            vk: if row.way == Way::Scan { 0 } else { row.vk },
            scan: row.scan,
            by_scan: row.way == Way::Scan,
            extended: row.way == Way::VirtualExtended,
        }
    }
}

impl std::fmt::Debug for Key {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(self.name())
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Down for a moment; with `repeat_ms`, again every that many ms while the deck key is down.
    Tap { repeat_ms: Option<u64> },
    /// Down for as long as the deck key is.
    Through,
}

/// Hold some keys, press one more.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Stroke {
    pub hold: Vec<Key>,
    pub key: Key,
    pub mode: Mode,
}

impl Stroke {
    pub fn uses(&self, key: Key) -> bool {
        self.key == key || self.hold.contains(&key)
    }
}

/// The settings of one key or dial.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Cell {
    pub label: String,
    pub hint: String,
    pub image: Option<String>,
    pub press: Option<Stroke>,
    pub left: Option<Stroke>,
    pub right: Option<Stroke>,
    pub push: Option<Stroke>,
}

/// The slowest repeat a setting may ask for.
const REPEAT_MOST: u64 = 60_000;

/// Reads a key's or a dial's settings. One thing it cannot read refuses the whole cell (K-R8): a
/// half-understood cell would leave a key that looks right and does nothing.
pub fn cell(settings: &Value) -> Result<Cell, String> {
    let map = settings
        .as_object()
        .ok_or("the settings are not an object")?;
    let mut cell = Cell::default();
    for (name, value) in map {
        match name.as_str() {
            "label" => cell.label = text(name, value)?,
            "hint" => cell.hint = text(name, value)?,
            "image" => cell.image = Some(image(value)?),
            "press" => cell.press = Some(stroke(name, value)?),
            "left" => cell.left = Some(stroke(name, value)?),
            "right" => cell.right = Some(stroke(name, value)?),
            "push" => cell.push = Some(stroke(name, value)?),
            _ => return Err(format!("`{name}` is not a setting of SC Keys")),
        }
    }
    let dial = cell.left.is_some() || cell.right.is_some() || cell.push.is_some();
    match (cell.press.is_some(), dial) {
        (true, true) => Err("`press` is a key's, `left`, `right` and `push` are a dial's".into()),
        (false, false) => Err("no stroke is set".into()),
        (true, false) if !cell.hint.is_empty() => Err("`hint` is for dials only".into()),
        _ => Ok(cell),
    }
}

fn text(name: &str, value: &Value) -> Result<String, String> {
    value
        .as_str()
        .map(str::to_owned)
        .ok_or_else(|| format!("`{name}` is not text"))
}

/// A picture is named, never given as a path: nothing outside the plugin's folder is read (K-R9).
fn image(value: &Value) -> Result<String, String> {
    let name = text("image", value)?;
    let plain = |c: char| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_';
    if name.is_empty() || !name.chars().all(plain) {
        return Err(format!("`{name}` is not a picture's name"));
    }
    Ok(name)
}

fn stroke(gesture: &str, value: &Value) -> Result<Stroke, String> {
    let map = value
        .as_object()
        .ok_or_else(|| format!("`{gesture}` is not an object"))?;
    for name in map.keys() {
        if !matches!(name.as_str(), "hold" | "key" | "mode" | "repeat_ms") {
            return Err(format!("`{gesture}` has an unknown setting `{name}`"));
        }
    }
    let hold = hold_names(gesture, map)?;
    let key = map
        .get("key")
        .and_then(Value::as_str)
        .ok_or_else(|| format!("`{gesture}` names no key"))?;

    // K-R2, the first of its two checks: Alt + F4 closes the game. The second is in `gate.rs`.
    let named = |name: &str| key == name || hold.contains(&name);
    if named("f4") && (named("lalt") || named("ralt")) {
        return Err(format!(
            "`{gesture}` has F4 with an Alt key: that closes the game"
        ));
    }

    let known = |name: &str| Key::named(name).ok_or_else(|| format!("unknown key `{name}`"));
    let key = known(key)?;
    let hold = hold.into_iter().map(known).collect::<Result<Vec<_>, _>>()?;
    for (at, held) in hold.iter().enumerate() {
        if *held == key || hold[..at].contains(held) {
            return Err(format!("`{gesture}` names `{}` twice", held.name()));
        }
    }
    Ok(Stroke {
        hold,
        key,
        mode: mode(gesture, map)?,
    })
}

fn hold_names<'a>(gesture: &str, map: &'a Map<String, Value>) -> Result<Vec<&'a str>, String> {
    let wrong = || format!("`{gesture}` has a `hold` that is not a list of key names");
    match map.get("hold") {
        None => Ok(Vec::new()),
        Some(Value::Array(names)) => names.iter().map(|n| n.as_str().ok_or_else(wrong)).collect(),
        Some(_) => Err(wrong()),
    }
}

fn mode(gesture: &str, map: &Map<String, Value>) -> Result<Mode, String> {
    let repeat_ms = match map.get("repeat_ms") {
        None => None,
        Some(value) => Some(
            value
                .as_u64()
                .filter(|ms| (1..=REPEAT_MOST).contains(ms))
                .ok_or_else(|| format!("`{gesture}` has a `repeat_ms` it cannot use"))?,
        ),
    };
    match map.get("mode").and_then(Value::as_str) {
        Some("tap") if repeat_ms.is_some() && gesture != "press" => Err(format!(
            "`{gesture}` cannot repeat: only a key's `press` can"
        )),
        Some("tap") => Ok(Mode::Tap { repeat_ms }),
        Some("through") if gesture != "press" => Err(format!(
            "`{gesture}` can only be a tap: a dial's gestures have no end"
        )),
        Some("through") if repeat_ms.is_some() => {
            Err(format!("`{gesture}` cannot be `through` and repeat"))
        }
        Some("through") => Ok(Mode::Through),
        _ => Err(format!(
            "`{gesture}` has no mode it knows (`tap`, `through`)"
        )),
    }
}
