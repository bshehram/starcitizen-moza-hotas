//! The real keyboard. This file is the only one that can press a key or ask Windows anything, and
//! it is in a program only when that was built with the feature `real-keys`.

use std::mem::size_of;

use sckeys::gate::{Front, KeyState, Sender};
use sckeys::stroke::Key;
use windows_sys::Win32::Foundation::{CloseHandle, INVALID_HANDLE_VALUE};
use windows_sys::Win32::System::Diagnostics::ToolHelp::{
    CreateToolhelp32Snapshot, Process32FirstW, Process32NextW, PROCESSENTRY32W, TH32CS_SNAPPROCESS,
};
use windows_sys::Win32::UI::Input::KeyboardAndMouse::{
    GetAsyncKeyState, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_EXTENDEDKEY,
    KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE,
};
use windows_sys::Win32::UI::WindowsAndMessaging::{GetForegroundWindow, GetWindowThreadProcessId};

/// Keys go to this program's window and to no other (K-R6).
const GAME: &str = "StarCitizen.exe";

pub struct Keyboard;

impl Sender for Keyboard {
    fn send(&mut self, key: Key, down: bool) -> bool {
        let wire = key.wire();
        let mut flags = 0;
        if wire.by_scan {
            flags |= KEYEVENTF_SCANCODE;
        }
        if wire.extended {
            flags |= KEYEVENTF_EXTENDEDKEY;
        }
        if !down {
            flags |= KEYEVENTF_KEYUP;
        }
        let input = INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT {
                    wVk: wire.vk,
                    wScan: wire.scan,
                    dwFlags: flags,
                    time: 0,
                    dwExtraInfo: 0,
                },
            },
        };
        // SAFETY: one INPUT, and its size, for the length of the call.
        unsafe { SendInput(1, &input, size_of::<INPUT>() as i32) == 1 }
    }
}

pub struct Keys;

impl KeyState for Keys {
    fn is_down(&mut self, vk: u16) -> bool {
        // SAFETY: takes a number, gives a number. The top bit says "down now".
        unsafe { GetAsyncKeyState(i32::from(vk)) < 0 }
    }
}

/// The window in front. The game's process is found by its number in Windows' own list, so no
/// handle to it is ever opened.
#[derive(Default)]
pub struct Window {
    /// The last answer, for one window of one process: Windows gives a process number again after
    /// the process ends, but not together with the same window.
    last: Option<((usize, u32), bool)>,
}

impl Front for Window {
    fn game_in_front(&mut self) -> bool {
        let mut process = 0;
        // SAFETY: no window in front gives a null handle, and then no process number.
        let window = unsafe {
            let window = GetForegroundWindow();
            GetWindowThreadProcessId(window, &mut process);
            window as usize
        };
        if process == 0 {
            return false;
        }
        let asked = (window, process);
        match self.last {
            Some((known, is_game)) if known == asked => is_game,
            _ => {
                let is_game = program_of(process).is_some_and(|p| p.eq_ignore_ascii_case(GAME));
                self.last = Some((asked, is_game));
                is_game
            }
        }
    }
}

/// The file name of a running program.
fn program_of(process: u32) -> Option<String> {
    // SAFETY: the snapshot is checked before it is read and closed after; the entry carries its
    // size, as the calls ask.
    unsafe {
        let list = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
        if list == INVALID_HANDLE_VALUE {
            return None;
        }
        let mut entry: PROCESSENTRY32W = std::mem::zeroed();
        entry.dwSize = size_of::<PROCESSENTRY32W>() as u32;
        let mut found = None;
        let mut more = Process32FirstW(list, &mut entry);
        while more != 0 {
            if entry.th32ProcessID == process {
                let name = &entry.szExeFile;
                let end = name.iter().position(|c| *c == 0).unwrap_or(name.len());
                found = Some(String::from_utf16_lossy(&name[..end]));
                break;
            }
            more = Process32NextW(list, &mut entry);
        }
        CloseHandle(list);
        found
    }
}
