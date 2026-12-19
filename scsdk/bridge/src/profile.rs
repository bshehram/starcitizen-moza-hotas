// SPDX-FileCopyrightText: Cloud Imperium Games
// SPDX-License-Identifier: LicenseRef-StarCitizen-Developer-Terms
//
// Adapted from sc-stardeck-plugin `crates/sc-streamdeck/src/game_install.rs` at commit 8e7c47f9f883.
// (CIG's file carries these two lines through the repo's REUSE.toml, not in the file itself.)
// Changes:
// - The root is the `--live` folder given, not the running game's folder or a default install;
//   `sysinfo`, `running_exe`, `roots`, `lookup`, `DEFAULT_ROOTS`, `channel_root`, `channel_name`
//   and `newest_profile` are left out.
// - Every read is gated by a `stat`: a file is opened only when its write time or size changed
//   since the last read, and the outcome of the last read is kept (plan T981's R16, plan T1000's
//   R-S7). The open goes through a function the caller gives, so a test can count the opens.
// - `<live>/user.cfg` (`server.game.telemetry.passphrase = ...`) is a second source, after the
//   profiles.
// - quick-xml 0.38's `unescape_value` in place of `normalized_value(XmlVersion::Implicit1_0)`.
// - The passphrase's length and whether it has the game's generated shape (`word-word-word`) are
//   kept beside it, for `scbridge facts`; neither can rebuild it.
// - `Found` names its source (`profile` or `user.cfg`) in place of the channel and the file.
// - The tests are rewritten for these changes, with invented passphrases.

//! Finds the telemetry passphrase the game saved: in each client's default profile under the LIVE
//! folder (`USER/Client/*/Profiles/default/attributes.xml`, newest first, any case), then in
//! `user.cfg`. Never from the command line or the environment.

use std::collections::HashMap;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

use quick_xml::events::{BytesStart, Event};
use quick_xml::Reader;
use sc_telemetry_client::Passphrase;

const PASSPHRASE_ATTRIBUTE: &str = "GameTelemetryPassphrase";

/// The key of `user.cfg` that holds the passphrase.
pub const CFG_KEY: &str = "server.game.telemetry.passphrase";

/// Where a passphrase came from.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Source {
    Profile,
    UserCfg,
}

impl Source {
    /// The `auth` word of the lines.
    pub fn word(self) -> &'static str {
        match self {
            Source::Profile => "profile",
            Source::UserCfg => "user.cfg",
        }
    }
}

/// A passphrase, with what may be said about it. Its `Debug` never shows it (CIG's type).
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Found {
    pub passphrase: Passphrase,
    pub source: Source,
    /// Its length in characters.
    pub length: usize,
    /// Whether it has the game's generated shape: lower-case words joined by `-`.
    pub generated_shape: bool,
    /// The write time of the file it came from.
    pub modified: Option<SystemTime>,
}

/// What one file says about the passphrase.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Lookup {
    Found { passphrase: Passphrase, length: usize, generated_shape: bool },
    Missing,
    Invalid,
}

/// Whether any profile file was found and read.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ProfileState {
    /// At least one profile file was read.
    Read,
    /// No profile file is there.
    Missing,
    /// Profile files are there and none could be read.
    Unreadable,
}

impl ProfileState {
    /// The `profile` word of the lines.
    pub fn word(self) -> &'static str {
        match self {
            ProfileState::Read => "read",
            ProfileState::Missing => "missing",
            ProfileState::Unreadable => "unreadable",
        }
    }
}

/// One look: the passphrase found, and the state of the profiles.
#[derive(Debug, Clone)]
pub struct Look {
    pub found: Option<Found>,
    pub profile: ProfileState,
    /// A passphrase was there that `Passphrase::parse` refused (not printable ASCII, too long).
    pub invalid: bool,
    /// The write time of the newest profile file.
    pub newest_modified: Option<SystemTime>,
}

fn shape(text: &str) -> bool {
    let parts: Vec<&str> = text.split('-').collect();
    parts.len() >= 2 && parts.iter().all(|p| !p.is_empty() && p.bytes().all(|b| b.is_ascii_lowercase()))
}

/// Parses a pasted or saved value, keeping its length and shape.
pub fn parse(value: &str) -> Lookup {
    match Passphrase::parse(value) {
        Ok(Some(passphrase)) => {
            let trimmed = value.trim();
            Lookup::Found { passphrase, length: trimmed.chars().count(), generated_shape: shape(trimmed) }
        }
        Ok(None) => Lookup::Missing,
        Err(_) => Lookup::Invalid,
    }
}

/// Every client's default profile under the root, newest modified first.
#[must_use]
pub fn profile_files(root: &Path) -> Vec<PathBuf> {
    let Some(clients) = child(root, "USER").and_then(|user| child(&user, "Client")) else {
        return Vec::new();
    };
    let Ok(entries) = fs::read_dir(clients) else {
        return Vec::new();
    };
    let mut files: Vec<(Option<SystemTime>, PathBuf)> = entries
        .flatten()
        .filter_map(|client| {
            let profile = child(&client.path(), "Profiles")?;
            let file = child(&child(&profile, "default")?, "attributes.xml")?;
            file.is_file().then(|| (modified(&file), file))
        })
        .collect();
    files.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    files.into_iter().map(|(_, file)| file).collect()
}

fn child(dir: &Path, name: &str) -> Option<PathBuf> {
    fs::read_dir(dir)
        .ok()?
        .flatten()
        .find(|entry| entry.file_name().to_string_lossy().eq_ignore_ascii_case(name))
        .map(|entry| entry.path())
}

/// Reads the passphrase row out of a profile's XML; malformed XML reads as missing.
#[must_use]
pub fn passphrase_in(xml: &str) -> Lookup {
    let mut reader = Reader::from_str(xml);
    loop {
        match reader.read_event() {
            Ok(Event::Start(tag) | Event::Empty(tag)) if tag.name().as_ref() == b"Attr" => {
                if let Some(lookup) = passphrase_row(&tag) {
                    return lookup;
                }
            }
            Ok(Event::Eof) | Err(_) => return Lookup::Missing,
            Ok(_) => {}
        }
    }
}

fn passphrase_row(tag: &BytesStart<'_>) -> Option<Lookup> {
    let name = tag.try_get_attribute("name").ok()??;
    if name.value.as_ref() != PASSPHRASE_ATTRIBUTE.as_bytes() {
        return None;
    }
    let Ok(Some(value)) = tag.try_get_attribute("value") else {
        return Some(Lookup::Missing);
    };
    let Ok(value) = value.unescape_value() else {
        return Some(Lookup::Invalid);
    };
    Some(parse(&value))
}

/// Reads `server.game.telemetry.passphrase` out of `user.cfg` text (`key = value` lines; `--`,
/// `;`, `#` and `//` start a comment line; the last line with the key wins; quotes around the
/// value are dropped).
#[must_use]
pub fn passphrase_in_cfg(text: &str) -> Lookup {
    let mut last = Lookup::Missing;
    for line in text.lines() {
        let line = line.trim();
        if line.is_empty() || ["--", ";", "#", "//"].iter().any(|c| line.starts_with(c)) {
            continue;
        }
        let Some((key, value)) = line.split_once('=') else {
            continue;
        };
        if key.trim().eq_ignore_ascii_case(CFG_KEY) {
            last = parse(value.trim().trim_matches('"'));
        }
    }
    last
}

/// When the file was last modified, if the system says.
#[must_use]
pub fn modified(file: &Path) -> Option<SystemTime> {
    fs::metadata(file).and_then(|meta| meta.modified()).ok()
}

type Stamp = (Option<SystemTime>, u64);

#[derive(Clone)]
enum Outcome {
    Lookup(Lookup),
    Unreadable,
}

/// Opens a file and returns its text. The default is `fs::read_to_string`.
pub type Opener = Box<dyn FnMut(&Path) -> io::Result<String> + Send>;

/// Looks for the passphrase under one LIVE folder, opening a file only when its `stat` changed.
pub struct Finder {
    live: PathBuf,
    open: Opener,
    seen: HashMap<PathBuf, (Stamp, Outcome)>,
}

impl Finder {
    /// A finder for `live`, reading files with `fs::read_to_string`.
    pub fn new(live: impl Into<PathBuf>) -> Self {
        Self::with_opener(live, Box::new(|path: &Path| fs::read_to_string(path)))
    }

    /// A finder that opens files with `open` (tests count the opens).
    pub fn with_opener(live: impl Into<PathBuf>, open: Opener) -> Self {
        Self { live: live.into(), open, seen: HashMap::new() }
    }

    fn outcome(&mut self, file: &Path, cfg: bool) -> Option<Outcome> {
        let meta = fs::metadata(file).ok()?;
        if !meta.is_file() {
            return None;
        }
        let stamp: Stamp = (meta.modified().ok(), meta.len());
        if let Some((kept, outcome)) = self.seen.get(file) {
            if *kept == stamp {
                return Some(outcome.clone());
            }
        }
        let outcome = match (self.open)(file) {
            Ok(text) if cfg => Outcome::Lookup(passphrase_in_cfg(&text)),
            Ok(text) => Outcome::Lookup(passphrase_in(&text)),
            Err(_) => Outcome::Unreadable,
        };
        self.seen.insert(file.to_path_buf(), (stamp, outcome.clone()));
        Some(outcome)
    }

    /// Looks once: the profiles, newest first, then `user.cfg`. The first valid passphrase wins.
    pub fn look(&mut self) -> Look {
        let files = profile_files(&self.live);
        let newest_modified = files.first().and_then(|f| modified(f));
        let mut read = false;
        let mut invalid = false;
        let mut found = None;
        for file in &files {
            match self.outcome(file, false) {
                Some(Outcome::Lookup(lookup)) => {
                    read = true;
                    match lookup {
                        Lookup::Found { passphrase, length, generated_shape } => {
                            found = Some(Found { passphrase, source: Source::Profile, length, generated_shape, modified: modified(file) });
                            break;
                        }
                        Lookup::Invalid => invalid = true,
                        Lookup::Missing => {}
                    }
                }
                Some(Outcome::Unreadable) | None => {}
            }
        }
        if found.is_none() {
            let cfg = self.live.join("user.cfg");
            if let Some(Outcome::Lookup(lookup)) = self.outcome(&cfg, true) {
                match lookup {
                    Lookup::Found { passphrase, length, generated_shape } => {
                        found = Some(Found { passphrase, source: Source::UserCfg, length, generated_shape, modified: modified(&cfg) });
                    }
                    Lookup::Invalid => invalid = true,
                    Lookup::Missing => {}
                }
            }
        }
        let profile = match (files.is_empty(), read) {
            (true, _) => ProfileState::Missing,
            (false, true) => ProfileState::Read,
            (false, false) => ProfileState::Unreadable,
        };
        Look { found, profile, invalid, newest_modified }
    }
}

/// Milliseconds since the Unix epoch.
pub fn unix_ms(time: Option<SystemTime>) -> Option<u64> {
    time.and_then(|t| t.duration_since(SystemTime::UNIX_EPOCH).ok())
        .map(|d| u64::try_from(d.as_millis()).unwrap_or(u64::MAX))
}

/// The `facts` line: never a character of the passphrase.
pub fn facts_line(look: &Look) -> String {
    let (found, source, length, generated, modified) = match &look.found {
        Some(f) => (true, f.source.word(), f.length, f.generated_shape, unix_ms(f.modified)),
        None => (false, "none", 0, false, unix_ms(look.newest_modified)),
    };
    serde_json::json!({
        "t": "facts",
        "profile": look.profile.word(),
        "passphrase": {"found": found, "source": source, "length": length,
                       "generated_shape": generated, "invalid": look.invalid},
        "modified_unix_ms": modified,
    })
    .to_string()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::{AtomicUsize, Ordering};
    use std::sync::Arc;
    use std::time::Duration;

    const FAKE: &str = "invented-sample-words";

    pub(crate) struct Scratch(pub PathBuf);

    impl Scratch {
        pub(crate) fn new(name: &str) -> Self {
            let dir = std::env::temp_dir().join(format!("scbridge-profile-{name}-{}", std::process::id()));
            let _ = fs::remove_dir_all(&dir);
            fs::create_dir_all(&dir).expect("temp dir is writable");
            Self(dir)
        }

        fn profile(&self, client: &str, xml: &str, age_secs: u64) -> PathBuf {
            let dir = self.0.join("USER").join("Client").join(client).join("Profiles").join("default");
            fs::create_dir_all(&dir).expect("profile dir is writable");
            let file = dir.join("attributes.xml");
            fs::write(&file, xml).expect("profile is writable");
            let when = SystemTime::now() - Duration::from_secs(age_secs);
            fs::File::options().write(true).open(&file).and_then(|h| h.set_modified(when)).expect("mtime is settable");
            file
        }
    }

    impl Drop for Scratch {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn attributes(rows: &str) -> String {
        format!("<Attributes Version=\"35\">\n {rows}\n</Attributes>\n")
    }

    fn row(value: &str) -> String {
        attributes(&format!("<Attr name=\"GameTelemetryPassphrase\" value=\"{value}\"/>"))
    }

    fn counting(live: &Path) -> (Finder, Arc<AtomicUsize>) {
        let opens = Arc::new(AtomicUsize::new(0));
        let counter = Arc::clone(&opens);
        let finder = Finder::with_opener(
            live,
            Box::new(move |path: &Path| {
                counter.fetch_add(1, Ordering::SeqCst);
                fs::read_to_string(path)
            }),
        );
        (finder, opens)
    }

    #[test]
    fn the_attribute_is_read_and_unescaped() {
        let xml = attributes("<Attr name=\"Other\" value=\"x\"/>\n <Attr name=\"GameTelemetryPassphrase\" value=\"pilot&amp;sample\"/>");
        let Lookup::Found { passphrase, length, generated_shape } = passphrase_in(&xml) else { panic!("found") };
        assert_eq!(Some(passphrase), Passphrase::parse("pilot&sample").unwrap());
        assert_eq!(length, 12);
        assert!(!generated_shape);
        assert_eq!(passphrase_in(&attributes("<Attr name=\"Other\" value=\"x\"/>")), Lookup::Missing);
        assert_eq!(passphrase_in(&row("  ")), Lookup::Missing);
        assert_eq!(passphrase_in(&row("pilot-é")), Lookup::Invalid);
        assert_eq!(passphrase_in("<Attributes><Attr name=\"Game"), Lookup::Missing);
    }

    #[test]
    fn user_cfg_is_a_second_source() {
        let scratch = Scratch::new("cfg");
        fs::write(scratch.0.join("user.cfg"), format!("-- {CFG_KEY} = commented-out\nr_x = 1\n{CFG_KEY} = \"{FAKE}\"\n")).unwrap();
        let look = Finder::new(&scratch.0).look();
        let found = look.found.expect("found in user.cfg");
        assert_eq!(found.source, Source::UserCfg);
        assert_eq!(found.length, FAKE.len());
        assert!(found.generated_shape);
        assert_eq!(look.profile, ProfileState::Missing);
        // A profile with the row wins over user.cfg.
        scratch.profile("0", &row("other-invented-words"), 5);
        let look = Finder::new(&scratch.0).look();
        assert_eq!(look.found.expect("found").source, Source::Profile);
        assert_eq!(look.profile, ProfileState::Read);
    }

    #[test]
    fn the_newest_profile_with_the_row_wins_and_any_case_matches() {
        let scratch = Scratch::new("newest");
        scratch.profile("0", &row("older-invented-words"), 600);
        scratch.profile("1", &attributes("<Attr name=\"Other\" value=\"x\"/>"), 10);
        let look = Finder::new(&scratch.0).look();
        assert_eq!(look.found.expect("found").passphrase, Passphrase::parse("older-invented-words").unwrap().unwrap());
        let files = profile_files(&scratch.0);
        assert_eq!(files.len(), 2);
    }

    #[test]
    fn an_unchanged_profile_is_opened_once_over_ten_looks() {
        // R-S7: a file whose write time and size did not change is not opened again.
        let scratch = Scratch::new("r-s7");
        let file = scratch.profile("0", &row(FAKE), 60);
        let (mut finder, opens) = counting(&scratch.0);
        for _ in 0..10 {
            assert!(finder.look().found.is_some());
        }
        assert_eq!(opens.load(Ordering::SeqCst), 1, "an unchanged profile was opened again");
        // A change of size (or of write time) is read again, once.
        fs::write(&file, row("changed-invented-words-here")).unwrap();
        for _ in 0..10 {
            finder.look();
        }
        assert_eq!(opens.load(Ordering::SeqCst), 2);
        let when = SystemTime::now() - Duration::from_secs(5);
        fs::File::options().write(true).open(&file).and_then(|h| h.set_modified(when)).unwrap();
        finder.look();
        finder.look();
        assert_eq!(opens.load(Ordering::SeqCst), 3);
    }

    #[test]
    fn facts_never_show_a_character_of_the_passphrase() {
        // Upper-case letters, none of which a facts line holds otherwise.
        let scratch = Scratch::new("facts");
        scratch.profile("0", &row("QZXJK-VWYBF"), 0);
        let line = facts_line(&Finder::new(&scratch.0).look());
        let v: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(v["passphrase"]["found"], true);
        assert_eq!(v["passphrase"]["length"], 11);
        assert_eq!(v["passphrase"]["generated_shape"], false);
        for c in "QZXJKVWYBF".chars() {
            assert!(!line.contains(c), "facts show {c:?}: {line}");
        }
    }

    #[test]
    fn missing_and_unreadable_profiles_are_told_apart() {
        let scratch = Scratch::new("states");
        assert_eq!(Finder::new(&scratch.0).look().profile, ProfileState::Missing);
        scratch.profile("0", &row(FAKE), 0);
        let mut broken = Finder::with_opener(&scratch.0, Box::new(|_: &Path| Err(io::Error::other("held"))));
        let look = broken.look();
        assert_eq!(look.profile, ProfileState::Unreadable);
        assert!(look.found.is_none());
    }
}
