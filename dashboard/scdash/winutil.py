"""Every Windows-only call, each with a harmless fallback elsewhere.

- `open_shared()`: open the game's log so that the game can still write, truncate, rename or
  delete it while we read. Python's own open() shares read and write on Windows but not delete
 . The game empties Game.log in place at each launch in this build, so nothing deletes
  it today, but a patch could change that, and a reader must never be the reason it fails.
- `InstanceLock`: the single-instance lock, a named mutex. Off Windows, an advisory
  lock on a file.
- `process_list()` / `process_table()` / `process_running()`: the running programs (pid, name,
  creation time) from the system's process table, read in one `NtQuerySystemInformation` call
  without opening any process, so the game's process is never touched; a Toolhelp
  snapshot (which opens none either) is the fallback for the list. Never `tasklist`, PowerShell
  or WMI: starting a program every 10 seconds would cost more than the service's whole budget.
- `below_normal_priority()`: the service yields to the game.
- `exclusive_address()`: no second program may bind the service's port.
- `own_memory()`: this process's memory, for `status`.

- `process_created()`: a process's creation time, to tell a live instance of ours from a reused
  process id. `boot_time()`: when Windows last started (the `System` process's creation time).

For `open` and `shortcut` (stage 4, `window.py`):

- `monitors()`: the displays as Windows reports them now, in physical pixels, with their scale.
- `app_path()`: where a program registered itself under App Paths, Microsoft's documented place
  for an installed program's location (how Edge and Chrome are found).
- `message_box()`: a plain message box, for `open` run without a console (from the shortcut).
- `close_windows()`: the service's request to the dashboard's window to close: the one it opened
  itself, or (stage W of T452) the one found by its profile folder's singleton window (below).
- `desktop_folder()`, `write_shortcut()`, `read_shortcut()`: a `.lnk` file through the shell's own
  ShellLink object, with its taskbar identity (plan T627: `app_id`).
- `window_app_ids()`: the taskbar identity Windows holds for each visible window of some processes,
  read from the window's property store, never written. `taskbar_pins()`: the pinned shortcuts,
  listed only. `show_window()`: SC Guide's launcher's (tools/guide_window.py); nothing in
  scdash calls it.
- `dashboard_look()`: whether the dashboard's own window is minimized, covered or shown, read only.
  `bring_back()`: shows that window again without the focus, when it was minimized during the game
  (T1243, `window.WindowWatch`).

One kind of handle is opened to another program's process, never to the game's (plan T452, DECISIONS
TL-13): `open_to_wait(pid)`, SYNCHRONIZE and nothing else, to the RSI Launcher's processes, so the
service learns of the launcher's end as it ends; it can only wait, and reads and changes nothing
(the block "T452: the launcher's end" below). Every other call that takes a process handle uses
`GetCurrentProcess()`, a pseudo-handle for this process, or the handle of a program this process
started itself: the one `CreateProcessW` returned for the terminal's, and the one `subprocess.Popen`
holds for the stream's bridge (`hold_in_job()`). Nothing here, or anywhere in scdash, ends
or signals another program's process; what scdash ends is what it started itself: the terminal's job,
its program and everything that program started (the block "the terminal (stage 4b)" at the
end: `pseudo_console()`, `start_in_pseudo_console()`, `end_job()`, called from `terminal.py` only), and
the bridge, which `telemetry_sdk.py` holds in a job of its own (`kill_on_close_job()`, `hold_in_job()`).
Of the messages that reach another program, `close_windows(pid)` posts `WM_CLOSE`, the request
Alt+F4 makes, to the visible top-level windows of one process. Only the service calls it, for
the browser it started itself for the window, a few minutes after the game has exited, and only
once that process's id, creation time and name still match what it recorded at the launch
(`window.GameWindow`); and, when the RSI Launcher exits, for the dashboard's browser found by its
profile folder (`profile_browser`), whoever started it (plan T452). The window may refuse; the
browser's process is never ended. The other two: `close_launcher_window()`, to the RSI Launcher's
window (stage LW), and `bring_back()`, to the dashboard's own (T1243).
"""
import os
import socket
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    # A private kernel32 instance, so setting argtypes here cannot disturb other ctypes users.
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _CreateFileW = _kernel32.CreateFileW
    _CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _CreateFileW.restype = wintypes.HANDLE
    _CloseHandle = _kernel32.CloseHandle
    _CloseHandle.argtypes = [wintypes.HANDLE]
    _CloseHandle.restype = wintypes.BOOL

    _GENERIC_READ = 0x80000000
    _FILE_SHARE_ALL = 0x1 | 0x2 | 0x4          # read, write, delete
    _OPEN_EXISTING = 3
    _FILE_ATTRIBUTE_NORMAL = 0x80
    _INVALID_HANDLE = wintypes.HANDLE(-1).value
    _NOT_FOUND = (2, 3)                         # ERROR_FILE_NOT_FOUND, ERROR_PATH_NOT_FOUND

    # Named mutex.
    _CreateMutexW = _kernel32.CreateMutexW
    _CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _CreateMutexW.restype = wintypes.HANDLE
    _OpenMutexW = _kernel32.OpenMutexW
    _OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    _OpenMutexW.restype = wintypes.HANDLE
    _ERROR_ALREADY_EXISTS = 183
    _SYNCHRONIZE = 0x00100000

    # Toolhelp process snapshot.
    _TH32CS_SNAPPROCESS = 0x2

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    _CreateToolhelp32Snapshot = _kernel32.CreateToolhelp32Snapshot
    _CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _Process32FirstW = _kernel32.Process32FirstW
    _Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _Process32FirstW.restype = wintypes.BOOL
    _Process32NextW = _kernel32.Process32NextW
    _Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _Process32NextW.restype = wintypes.BOOL

    # This process.
    _GetCurrentProcess = _kernel32.GetCurrentProcess
    _GetCurrentProcess.argtypes = []
    _GetCurrentProcess.restype = wintypes.HANDLE
    _SetPriorityClass = _kernel32.SetPriorityClass
    _SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _SetPriorityClass.restype = wintypes.BOOL
    _GetPriorityClass = _kernel32.GetPriorityClass
    _GetPriorityClass.argtypes = [wintypes.HANDLE]
    _GetPriorityClass.restype = wintypes.DWORD
    _BELOW_NORMAL_PRIORITY_CLASS = 0x00004000

    # This process's creation time, through its pseudo-handle (nothing is opened).
    class _FILETIME(ctypes.Structure):
        _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]

    _GetProcessTimes = _kernel32.GetProcessTimes
    _GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(_FILETIME)] * 4
    _GetProcessTimes.restype = wintypes.BOOL

    # The system's process table in one call, with no handle to any process: pid, image name and
    # creation time of every process (the same table Toolhelp copies from).
    class _UNICODE_STRING(ctypes.Structure):
        _fields_ = [("Length", ctypes.c_ushort), ("MaximumLength", ctypes.c_ushort), ("Buffer", ctypes.c_void_p)]

    class _SYSTEM_PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("NextEntryOffset", ctypes.c_ulong), ("NumberOfThreads", ctypes.c_ulong),
                    ("WorkingSetPrivateSize", ctypes.c_longlong), ("HardFaultCount", ctypes.c_ulong),
                    ("NumberOfThreadsHighWatermark", ctypes.c_ulong), ("CycleTime", ctypes.c_ulonglong),
                    ("CreateTime", ctypes.c_longlong), ("UserTime", ctypes.c_longlong),
                    ("KernelTime", ctypes.c_longlong), ("ImageName", _UNICODE_STRING),
                    ("BasePriority", ctypes.c_long), ("UniqueProcessId", ctypes.c_void_p),
                    ("InheritedFromUniqueProcessId", ctypes.c_void_p)]

    try:
        _ntdll = ctypes.WinDLL("ntdll")
        _NtQuerySystemInformation = _ntdll.NtQuerySystemInformation
        _NtQuerySystemInformation.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong,
                                              ctypes.POINTER(ctypes.c_ulong)]
        _NtQuerySystemInformation.restype = ctypes.c_long
    except (OSError, AttributeError):             # pragma: no cover - ntdll is always there
        _NtQuerySystemInformation = None
    _SYSTEM_PROCESS_INFORMATION_CLASS = 5
    _STATUS_INFO_LENGTH_MISMATCH = 0xC0000004
    _EPOCH_1601 = 11644473600.0                     # seconds from 1601-01-01 to 1970-01-01

    class _PROCESS_MEMORY_COUNTERS_EX2(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                    ("PrivateUsage", ctypes.c_size_t),
                    # Windows 10 1809 and later fill these two when cb covers them.
                    ("PrivateWorkingSetSize", ctypes.c_size_t), ("SharedCommitUsage", ctypes.c_ulonglong)]

    try:
        _psapi = ctypes.WinDLL("psapi", use_last_error=True)
        _GetProcessMemoryInfo = _psapi.GetProcessMemoryInfo
        _GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        _GetProcessMemoryInfo.restype = wintypes.BOOL
    except OSError:                              # pragma: no cover - psapi is always there
        _GetProcessMemoryInfo = None


def open_shared(path):
    """Open `path` read-only in binary mode, sharing read, write and delete with other processes.

    Returns an ordinary unbuffered file object; close it as soon as the read is done. Raises
    FileNotFoundError when the file is missing, OSError otherwise. Off Windows this is plain open().
    """
    if not IS_WINDOWS:
        return open(path, "rb", buffering=0)
    handle = _CreateFileW(str(path), _GENERIC_READ, _FILE_SHARE_ALL, None, _OPEN_EXISTING,
                          _FILE_ATTRIBUTE_NORMAL, None)
    if handle == _INVALID_HANDLE or handle is None:
        err = ctypes.get_last_error()
        if err in _NOT_FOUND:
            raise FileNotFoundError(2, "No such file", str(path))
        raise ctypes.WinError(err)
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except Exception:
        _CloseHandle(handle)
        raise
    # From here the descriptor owns the handle: closing the file object closes both.
    return os.fdopen(fd, "rb", buffering=0)


# ------------------------------------------------------------------------- single instance

class InstanceLock:
    """The single-instance lock. `acquire()` returns True when this process now holds
    it, False when another process does. The operating system drops it when the holder exits,
    however it exits, so a crash never leaves a lock behind.

    On Windows it is a named mutex in the session's own namespace (`Local\\`): the mutex exists
    for as long as one handle to it is open, so holding the handle is holding the lock. `name`
    must be a plain word; it is derived from the data folder, so a test instance and a replay
    (each with a folder of its own) can run beside the live one. Elsewhere it is an advisory
    lock on `lock_path`.
    """

    def __init__(self, name, lock_path):
        self.name = name
        self.lock_path = lock_path
        self._handle = None
        self._file = None

    def acquire(self):
        if self._handle is not None or self._file is not None:
            return True
        if IS_WINDOWS:
            h = _CreateMutexW(None, False, "Local\\" + self.name)
            err = ctypes.get_last_error()
            if not h:
                raise ctypes.WinError(err)
            if err == _ERROR_ALREADY_EXISTS:
                _CloseHandle(h)
                return False
            self._handle = h
            return True
        try:
            import fcntl
        except ImportError:                       # pragma: no cover - no locking at all
            return True
        f = open(self.lock_path, "a+b")
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._file = f
        return True

    def held_elsewhere(self):
        """Is the lock held by some process (not this object)? Read-only: it does not take it."""
        if self._handle is not None or self._file is not None:
            return False
        if IS_WINDOWS:
            h = _OpenMutexW(_SYNCHRONIZE, False, "Local\\" + self.name)
            if h:
                _CloseHandle(h)
                return True
            return False
        try:
            import fcntl
        except ImportError:                       # pragma: no cover
            return False
        if not os.path.exists(self.lock_path):
            return False
        with open(self.lock_path, "a+b") as f:
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        return False

    def release(self):
        if self._handle is not None:
            _CloseHandle(self._handle)
            self._handle = None
        if self._file is not None:
            try:
                self._file.close()
            finally:
                self._file = None


# ------------------------------------------------------------------------- processes

_nt_size = 1 << 19                                  # the snapshot buffer; grown when the table is larger


def _nt_table():
    """[(pid, image name, creation time)] from NtQuerySystemInformation, or None if it fails.
    One call, no handle to any process; the creation time is in seconds since the epoch."""
    global _nt_size
    if _NtQuerySystemInformation is None:
        return None
    for _ in range(6):
        size = _nt_size
        buf = ctypes.create_string_buffer(size)
        need = ctypes.c_ulong(0)
        status = _NtQuerySystemInformation(_SYSTEM_PROCESS_INFORMATION_CLASS, buf, size, ctypes.byref(need))
        if (status & 0xFFFFFFFF) == _STATUS_INFO_LENGTH_MISMATCH:
            _nt_size = max(size * 2, need.value + (64 << 10))
            continue
        if status < 0:
            return None
        break
    else:
        return None
    base = ctypes.addressof(buf)
    entry_size = ctypes.sizeof(_SYSTEM_PROCESS_INFORMATION)
    out, off = [], 0
    while off + entry_size <= size:
        e = _SYSTEM_PROCESS_INFORMATION.from_buffer(buf, off)
        n = e.ImageName
        name = ""
        if n.Buffer and n.Length and base <= n.Buffer and n.Buffer + n.Length <= base + size:
            name = ctypes.wstring_at(n.Buffer, n.Length // 2)
        created = e.CreateTime / 1e7 - _EPOCH_1601 if e.CreateTime > 0 else None
        out.append((e.UniqueProcessId or 0, name, created))
        if not e.NextEntryOffset:
            break
        off += e.NextEntryOffset
    return out


def process_table():
    """[(pid, exe name, creation time or None)] of every running process, in one snapshot with no
    handle to any process. Off Windows (or should the system call fail) the creation time is None."""
    if IS_WINDOWS:
        table = _nt_table()
        if table is not None:
            return table
    return [(pid, name, None) for pid, name in _listed_processes()]


def process_list():
    """[(pid, exe name)] of every running process: the system's process table, read in one call
    without opening any process. Off Windows, from /proc where there is one, else an empty list
    (the game runs on Windows)."""
    if IS_WINDOWS:
        table = _nt_table()
        if table is not None:
            return [(pid, name) for pid, name, _ in table]
    return _listed_processes()


def _listed_processes():
    """The fallback: a Toolhelp snapshot (it opens no process either), or /proc off Windows."""
    if IS_WINDOWS:
        snap = _CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if snap == _INVALID_HANDLE or not snap:
            raise ctypes.WinError(ctypes.get_last_error())
        out = []
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            ok = _Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                out.append((entry.th32ProcessID, entry.szExeFile))
                ok = _Process32NextW(snap, ctypes.byref(entry))
        finally:
            _CloseHandle(snap)
        return out
    out = []
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        return out
    for p in pids:
        try:
            with open("/proc/%s/comm" % p, "rb") as f:
                out.append((int(p), f.read().decode("utf-8", "replace").strip()))
        except OSError:
            continue
    return out


def process_running(name, plist=None):
    """Is a process with this exe name running? Case-insensitive, by name only."""
    want = name.lower()
    for _pid, exe in (plist if plist is not None else process_list()):
        if exe.lower() == want:
            return True
    return False


def process_name(pid, plist=None):
    """The exe name of the process with this id, or None when there is none."""
    for p, exe in (plist if plist is not None else process_list()):
        if p == pid:
            return exe
    return None


PYTHON_NAMES = ("python.exe", "pythonw.exe", "python", "python3", "pythonw")


def process_created(pid=None, table=None):
    """When a process was created, in seconds since the epoch (to 100 ns), or None.

    pid None: this process, through its pseudo-handle. Another pid: from the process table
    (`process_table()`, or the one passed in), so no handle is opened to any process. Used to tell
    a live instance of ours from a reused process id. Off Windows: None."""
    if not IS_WINDOWS:
        return None
    if pid is None or pid == os.getpid():
        times = [_FILETIME() for _ in range(4)]
        if not _GetProcessTimes(_GetCurrentProcess(), *[ctypes.byref(t) for t in times]):
            return None
        ft = (times[0].hi << 32) | times[0].lo          # 100 ns units since 1601-01-01
        return ft / 1e7 - _EPOCH_1601
    for p, _name, created in (table if table is not None else process_table()):
        if p == pid:
            return created
    return None


SYSTEM_PID = 4                                       # the `System` process: created when Windows starts


def boot_time(table=None):
    """When Windows last started, in seconds since the epoch, or None: the creation time of the
    `System` process (id 4) in the process table. An absolute time, where a tick count may or may
    not include time asleep [seen 2026-11-28: 5:57:01 AM from the table, 5:56:59 from the tick
    count]. Off Windows: None."""
    if not IS_WINDOWS:
        return None
    for p, _name, created in (table if table is not None else process_table()):
        if p == SYSTEM_PID:
            return created
    return None


# ------------------------------------------------------------------------- this process

def below_normal_priority():
    """Run this process below normal priority. Returns True when it took. Children started
    afterwards inherit it [seen 2026-11-27]."""
    if IS_WINDOWS:
        return bool(_SetPriorityClass(_GetCurrentProcess(), _BELOW_NORMAL_PRIORITY_CLASS))
    try:
        os.nice(5)
        return True
    except (AttributeError, OSError):
        return False


def is_below_normal():
    if IS_WINDOWS:
        return _GetPriorityClass(_GetCurrentProcess()) == _BELOW_NORMAL_PRIORITY_CLASS
    try:
        return os.nice(0) > 0
    except (AttributeError, OSError):
        return False


def exclusive_address(sock):
    """Before bind(): no other socket may bind this address and port while this one holds it.
    Windows lets a second socket bind a port held under SO_REUSEADDR [seen 2026-11-26];
    SO_EXCLUSIVEADDRUSE refuses that. Elsewhere a listening port is exclusive already."""
    opt = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
    if IS_WINDOWS and opt is not None:
        sock.setsockopt(socket.SOL_SOCKET, opt, 1)


def own_memory():
    """This process's memory in bytes: `private_ws` (the private working set, the figure Task
    Manager shows as memory), `working_set`, `peak_working_set` and `private` (committed). A
    field the platform cannot give is None."""
    out = {"private_ws": None, "working_set": None, "peak_working_set": None, "private": None}
    if IS_WINDOWS and _GetProcessMemoryInfo is not None:
        c = _PROCESS_MEMORY_COUNTERS_EX2()
        c.cb = ctypes.sizeof(c)
        if not _GetProcessMemoryInfo(_GetCurrentProcess(), ctypes.byref(c), c.cb):
            # An older Windows: the structure without the last two fields.
            c.cb = ctypes.sizeof(c) - ctypes.sizeof(ctypes.c_size_t) - ctypes.sizeof(ctypes.c_ulonglong)
            if not _GetProcessMemoryInfo(_GetCurrentProcess(), ctypes.byref(c), c.cb):
                return out
            out["private_ws"] = None
        else:
            out["private_ws"] = c.PrivateWorkingSetSize or None
        out["working_set"] = c.WorkingSetSize
        out["peak_working_set"] = c.PeakWorkingSetSize
        out["private"] = c.PrivateUsage
        return out
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        out["peak_working_set"] = peak if sys.platform == "darwin" else peak * 1024
    except (ImportError, OSError, ValueError):
        pass
    return out


# ------------------------------------------------------------------------- the window (stage 4)

if IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)

    class _MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]

    _MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                          ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    _user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, _MONITORENUMPROC, wintypes.LPARAM]
    _user32.EnumDisplayMonitors.restype = wintypes.BOOL
    _user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
    _user32.GetMonitorInfoW.restype = wintypes.BOOL
    _user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
    _user32.MessageBoxW.restype = ctypes.c_int
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.EnumWindows.restype = wintypes.BOOL
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostMessageW.restype = wintypes.BOOL
    _WM_CLOSE = 0x0010
    try:                                          # Windows 10 1607 and later
        _SetThreadDpiAwarenessContext = _user32.SetThreadDpiAwarenessContext
        _SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        _SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    except AttributeError:                        # pragma: no cover
        _SetThreadDpiAwarenessContext = None
    try:                                          # Windows 8.1 and later
        _GetDpiForMonitor = ctypes.WinDLL("shcore").GetDpiForMonitor
        _GetDpiForMonitor.argtypes = [wintypes.HMONITOR, ctypes.c_int, ctypes.POINTER(wintypes.UINT),
                                      ctypes.POINTER(wintypes.UINT)]
        _GetDpiForMonitor.restype = ctypes.c_long
    except (OSError, AttributeError):             # pragma: no cover
        _GetDpiForMonitor = None
    _PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)   # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    _MONITORINFOF_PRIMARY = 1


def monitors():
    """The displays, as Windows reports them at this moment: a list of {"bounds": (left, top,
    right, bottom), "work": the same without the taskbar, "primary": bool, "scale": 1.0 at 96 DPI,
    1.5 at 144}, in physical pixels on the virtual desktop (the primary display starts at 0, 0).
    Read each time the window is opened, never stored: a display turned to portrait reports its
    new shape at once. Empty off Windows or when the calls fail."""
    if not IS_WINDOWS:
        return []
    out = []

    def one(hmon, _hdc, _rect, _data):
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if not _user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return True
        scale = 1.0
        if _GetDpiForMonitor is not None:
            dx, dy = wintypes.UINT(0), wintypes.UINT(0)
            if _GetDpiForMonitor(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0 and dx.value:
                scale = dx.value / 96.0
        m, w = mi.rcMonitor, mi.rcWork
        out.append({"bounds": (m.left, m.top, m.right, m.bottom), "work": (w.left, w.top, w.right, w.bottom),
                    "primary": bool(mi.dwFlags & _MONITORINFOF_PRIMARY), "scale": scale})
        return True

    # Physical pixels need a DPI-aware thread: set for this call only, then put back.
    old = _SetThreadDpiAwarenessContext(_PER_MONITOR_AWARE_V2) if _SetThreadDpiAwarenessContext else None
    try:
        callback = _MONITORENUMPROC(one)
        if not _user32.EnumDisplayMonitors(None, None, callback, 0):
            return []
    finally:
        if old:
            _SetThreadDpiAwarenessContext(ctypes.c_void_p(old))
    return out


def app_path(exe):
    """Where the program `exe` (such as "msedge.exe") registered itself under App Paths, the
    location Microsoft documents for an installed program to record its path: the current user's
    key first, then the machine's. None off Windows or when there is no entry."""
    if not IS_WINDOWS:
        return None
    import winreg
    key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\%s" % exe
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as k:
                value, kind = winreg.QueryValueEx(k, "")
        except OSError:
            continue
        if isinstance(value, str) and value.strip().strip('"'):
            value = value.strip().strip('"')
            return os.path.expandvars(value) if kind == winreg.REG_EXPAND_SZ else value
    return None


def message_box(title, text, error=False):
    """A plain message box with an OK button, for `open` run without a console. Returns False off
    Windows (nothing shown). The user started the command, so the box may come to the front. A
    problem has the error icon; anything else ("already open") is information, not a warning."""
    if not IS_WINDOWS:
        return False
    flags = (0x10 if error else 0x40) | 0x10000          # MB_ICONERROR or MB_ICONINFORMATION, MB_SETFOREGROUND
    _user32.MessageBoxW(None, str(text), str(title), flags)
    return True


def _window_pid(hwnd):
    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def close_windows(pid, verify=None):
    """Post `WM_CLOSE` (the request Alt+F4 makes) to every visible top-level window of process
    `pid`, and return how many got it. No handle to the process is opened, and nothing waits for
    an answer: the window decides, and its process is never ended.

    The windows are found with `EnumWindows` and `GetWindowThreadProcessId`, never by their
    titles. `verify()` is called after they are found and before anything is posted (the caller's
    check, in a fresh snapshot of the process table, that the id still belongs to the process it
    recorded); each window's process is read again just before its message. Never this process,
    and never ids 0 or 4. Off Windows: 0."""
    if not IS_WINDOWS or isinstance(pid, bool) or not isinstance(pid, int) or pid in (0, SYSTEM_PID) \
            or pid == os.getpid():
        return 0
    found = []

    def one(hwnd, _data):
        if _window_pid(hwnd) == pid and _user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True

    if not _user32.EnumWindows(_WNDENUMPROC(one), 0):
        return 0
    if not found or (verify is not None and not verify()):
        return 0
    posted = 0
    for hwnd in found:
        if _window_pid(hwnd) == pid and _user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0):
            posted += 1
    return posted


def visible_window_count(pids):
    """How many visible top-level windows belong to the processes `pids`, found with `EnumWindows`
    and `GetWindowThreadProcessId` (stage L1: whether the RSI Launcher still shows a window). Read
    only: nothing is sent to any window and no process is opened. None when it cannot be told (off
    Windows, or `EnumWindows` failed)."""
    if not IS_WINDOWS:
        return None
    want = {p for p in pids if isinstance(p, int) and not isinstance(p, bool) and p not in (0, SYSTEM_PID)}
    count = [0]

    def one(hwnd, _data):
        if _window_pid(hwnd) in want and _user32.IsWindowVisible(hwnd):
            count[0] += 1
        return True

    if not want:
        return 0
    if not _user32.EnumWindows(_WNDENUMPROC(one), 0):
        return None
    return count[0]


# ------------------------------------------------------------------------- stage LW: the launcher's window after a quit
# After a game quit the service read in the log, the RSI Launcher comes
# back to the front with the focus on Launch, so a stray spacebar starts the game again. The service
# then posts one WM_CLOSE (the request a click on the window's X makes) to the launcher's main window,
# once, and only when that window is the foreground window: the one a stray key would reach. It is
# the second of the three messages scdash sends another program's window (tests/test_service.py,
# NothingEndsAProcess; the third is T1243's, `bring_back`). Read only up to that post: the process table (no handle to any process) and
# one pass of EnumWindows. Never by title.
#
# A launcher main window: top level, visible, not owned, none of WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE
# or WS_EX_TRANSPARENT, of a class beginning LAUNCHER_CLASS_PREFIX. Seen on the real launcher at
# 1:50 PM on 2026-12-02 (T172's read-only probe, the game not running) [seen]: seven processes, one
# such window (Chrome_WidgetWin_1); hidden beside it a second Chrome_WidgetWin_1 with
# NOACTIVATE|TOPMOST|LAYERED|TRANSPARENT at the screen's bottom-right corner (a toast, by its look),
# tool windows of class Chrome_WidgetWin_0, the tray's window, owned IME windows, and message-only
# windows (which EnumWindows does not list). The three styles keep the toast out even when it shows.

if IS_WINDOWS:
    _user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetWindow.restype = wintypes.HWND
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.GetForegroundWindow.argtypes = []
    _user32.GetForegroundWindow.restype = wintypes.HWND
    _GetWindowLong = getattr(_user32, "GetWindowLongPtrW", None) or _user32.GetWindowLongW   # 32-bit: no Ptr export
    _GetWindowLong.argtypes = [wintypes.HWND, ctypes.c_int]
    _GetWindowLong.restype = ctypes.c_ssize_t

LAUNCHER_CLASS_PREFIX = "Chrome_WidgetWin_"        # Chromium's (and so Electron's) window class
_GW_OWNER = 4
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW, _WS_EX_NOACTIVATE, _WS_EX_TRANSPARENT = 0x00000080, 0x08000000, 0x00000020
_NOT_A_MAIN_WINDOW = _WS_EX_TOOLWINDOW | _WS_EX_NOACTIVATE | _WS_EX_TRANSPARENT


def _foreground_window():
    """The foreground window's handle (`GetForegroundWindow`), 0 for none. The tests' seam: no test
    may make a window the foreground, which would take the focus from the user's own window."""
    return _user32.GetForegroundWindow() or 0


def _main_window(hwnd):
    """Whether a visible top-level window is a launcher main window by its own marks: not owned,
    none of the three extended styles, a class beginning LAUNCHER_CLASS_PREFIX."""
    if _user32.GetWindow(hwnd, _GW_OWNER):
        return False
    if _GetWindowLong(hwnd, _GWL_EXSTYLE) & _NOT_A_MAIN_WINDOW:
        return False
    buf = ctypes.create_unicode_buffer(64)
    n = _user32.GetClassNameW(hwnd, buf, 64)
    return n > 0 and buf.value[:n].startswith(LAUNCHER_CLASS_PREFIX)


def launcher_look(launcher, game):
    """Stage LW, read only: one snapshot of the process table and one pass of EnumWindows.
    `{"game_pids", "launcher_pids", "windows", "foreground"}`: the ids of the processes named
    `game` and `launcher` (any case; never 0 or 4), the launcher's main windows that are shown,
    each `{"hwnd", "pid", "minimized", "foreground"}`, and the foreground window's handle (0 for
    none). None when it cannot be told (off Windows, the table or EnumWindows failed). Nothing is
    sent to any window and no process is opened."""
    if not IS_WINDOWS or not isinstance(launcher, str) or not isinstance(game, str):
        return None
    try:
        plist = process_list()
    except OSError:
        return None
    lw, gw = launcher.lower(), game.lower()
    lp = {p for p, n in plist if (n or "").lower() == lw and p not in (0, SYSTEM_PID)}
    gp = tuple(sorted(p for p, n in plist if (n or "").lower() == gw))
    fg = _foreground_window()
    wins = []

    def one(hwnd, _data):
        pid = _window_pid(hwnd)
        if pid in lp and _user32.IsWindowVisible(hwnd) and _main_window(hwnd):
            wins.append({"hwnd": hwnd, "pid": pid, "minimized": bool(_user32.IsIconic(hwnd)),
                         "foreground": bool(fg) and hwnd == fg})
        return True

    if lp and not _user32.EnumWindows(_WNDENUMPROC(one), 0):
        return None
    return {"game_pids": gp, "launcher_pids": tuple(sorted(lp)), "windows": wins, "foreground": fg}


def close_launcher_window(launcher, game, hwnd):
    """Stage LW: post `WM_CLOSE` once to the RSI Launcher's main window `hwnd` (the one the
    service's watch saw in the foreground), when a fresh look (`launcher_look`, read just before the
    post) still says: no process has the game's name; `hwnd` is the foreground window, a launcher
    main window, not minimized, of a process with the launcher's name, not this process and not
    ids 0 or 4; and its process, read again right before the message, is the same. Refused when the
    launcher's name is the game's. Other shown main windows of the launcher (a second window) do not
    stop it: only the foreground window can take a stray key. Returns (True, words) when the
    message went, else (False, why); nothing waits for an answer and no process is ever ended."""
    if not IS_WINDOWS:
        return False, "not on Windows"
    if not isinstance(launcher, str) or not isinstance(game, str) or not launcher.strip() or not game.strip():
        return False, "no launcher or game name"
    if launcher.strip().lower() == game.strip().lower():
        return False, "the launcher's name is the game's"
    if isinstance(hwnd, bool) or not isinstance(hwnd, int) or hwnd <= 0:
        return False, "no window"
    look = launcher_look(launcher, game)
    if look is None:
        return False, "the process list or the windows could not be read"
    if look["game_pids"]:
        return False, "a game process runs"
    if look["foreground"] != hwnd:
        return False, "the window is not the foreground window"
    mine = [w for w in look["windows"] if w["hwnd"] == hwnd]
    if len(mine) != 1:
        return False, "the foreground window is not a main window of the launcher"
    pid = mine[0]["pid"]
    if mine[0]["minimized"]:
        return False, "the window is minimized"
    if pid in (0, SYSTEM_PID) or pid == os.getpid() or pid not in look["launcher_pids"]:
        return False, "the window's process is not the launcher's"
    if _window_pid(hwnd) != pid:
        return False, "the window's process changed"
    if not _user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0):
        return False, "PostMessageW failed"
    return True, "WM_CLOSE posted to the launcher's window (pid %d)" % pid


# ------------------------------------------------------------------------- T452: the launcher's end, and the profile's browser
# Plan T452 (DECISIONS TL-13). Two things, both for the close the RSI Launcher's exit makes:
#
# - `profile_browser(profile)`, read only: the processes that own Chromium's singleton window for a
#   profile folder, a message-only window of class PROFILE_CLASS titled with the folder (how a second
#   launch of a Chromium browser finds the first). The dashboard's window is the browser running from
#   its profile folder, whoever started it. No handle to any process, nothing sent to any window.
# - The handle API of `window.EndWatch` (`open_to_wait`, `new_event`, `set_event`, `wait_any`,
#   `close_wait`): one handle to each of the launcher's processes, opened with SYNCHRONIZE and nothing
#   else, so the service learns of the launcher's last process ending as it ends. It can only wait:
#   it reads nothing of the process and can change nothing. `open_to_wait` is the one place
#   OpenProcess is named (tests/test_service.py, NothingEndsAProcess). Its handles are closed with
#   `close_wait`, never with the terminal's `close_handle`.

PROFILE_CLASS = "Chrome_MessageWindow"             # Chromium's process singleton window (its title: the profile folder)
_PROFILE_MAX = 64                                  # windows of that class and title looked at, at most

if IS_WINDOWS:
    _user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    _user32.FindWindowExW.restype = wintypes.HWND
    _HWND_MESSAGE = (-3) & ((1 << (8 * ctypes.sizeof(ctypes.c_void_p))) - 1)   # (HWND)-3: the message-only parent


def profile_browser(profile):
    """The ids of the processes that own a message-only window of class PROFILE_CLASS whose title is
    `profile` (Windows compares it without regard to case, the whole title, never a part of it):
    `FindWindowExW` under HWND_MESSAGE in a loop, each window's process by
    `GetWindowThreadProcessId`. A sorted tuple of distinct ids, never 0, 4 or this process. Read
    only: no process is opened and nothing is sent to any window. `()` off Windows, for an empty
    folder, or when nothing is found. Called from `window.GameWindow._found()`, since plan T627
    `window.app_identity()` (which reads the found processes' windows' taskbar ids), and since plan
    T1194 `window.close_profile()` (the `close` commands), alone."""
    if not IS_WINDOWS:
        return ()
    text = str(profile) if profile is not None else ""
    if not text or "\0" in text:
        return ()
    found, after = set(), None
    for _ in range(_PROFILE_MAX):
        hwnd = _user32.FindWindowExW(_HWND_MESSAGE, after, PROFILE_CLASS, text)
        if not hwnd:
            break
        pid = _window_pid(hwnd)
        if pid not in (0, SYSTEM_PID) and pid != os.getpid():
            found.add(pid)
        after = hwnd
    return tuple(sorted(found))


# ------------------------------------------------------------------------- T1243: the dashboard's own window, seen and brought back
# The user lost the dashboard's window in the middle of a session (Dec 29, 2026), and nothing said
# whether it was minimized or covered, or by what. `dashboard_look(pid)` says which, read only: no
# message to any window, no handle to any process, no window's title. `bring_back()` shows the
# window again where it was, without the focus: scdash's third and last message to a window, and the
# only one that moves one. Both are called from `window.WindowWatch` alone, while the game runs.

LOOK_POINTS = ((0.5, 0.5), (0.1, 0.1), (0.9, 0.1), (0.1, 0.9), (0.9, 0.9))   # of the window: its center, and near its corners
_GA_ROOT = 2
_SW_SHOWNOACTIVATE = 4                             # shown at its last size and place, and not activated
_MONITOR_DEFAULTTONULL = 0

if IS_WINDOWS:
    class _WINDOWPLACEMENT(ctypes.Structure):
        _fields_ = [("length", wintypes.UINT), ("flags", wintypes.UINT), ("showCmd", wintypes.UINT),
                    ("ptMinPosition", wintypes.POINT), ("ptMaxPosition", wintypes.POINT),
                    ("rcNormalPosition", wintypes.RECT)]

    _user32.WindowFromPoint.argtypes = [wintypes.POINT]
    _user32.WindowFromPoint.restype = wintypes.HWND
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _user32.GetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(_WINDOWPLACEMENT)]
    _user32.GetWindowPlacement.restype = wintypes.BOOL
    _user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
    _user32.MonitorFromRect.restype = wintypes.HMONITOR
    _user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.MonitorFromWindow.restype = wintypes.HMONITOR


def _another_process(pid):
    """Whether `pid` can be another program's process: a whole number, not 0, 4 or this process."""
    return isinstance(pid, int) and not isinstance(pid, bool) and pid > 0 and pid not in (SYSTEM_PID, os.getpid())


def _own_main_windows(pid):
    """The shown (minimized ones count) main windows of the process `pid`, the front one first, as
    `EnumWindows` gives them (`_main_window`: not owned, not a tool window, a Chromium window). None when
    `EnumWindows` failed."""
    found = []

    def one(hwnd, _data):
        if _window_pid(hwnd) == pid and _user32.IsWindowVisible(hwnd) and _main_window(hwnd):
            found.append(hwnd)
        return True

    return found if _user32.EnumWindows(_WNDENUMPROC(one), 0) else None


def _covering_pid(hwnd, pid):
    """The process whose windows lie over most of LOOK_POINTS of the window `hwnd` (of the process
    `pid`): 0 when at most half of them are another process's (the window is shown), None when it
    cannot be told. The top window at a point is `WindowFromPoint`'s, judged by its root window's
    process, since a browser's page is a child window; a window clicks pass through (an overlay) is not
    counted, because `WindowFromPoint` looks through it. A point off every display is left out."""
    r = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(r)) or r.right <= r.left or r.bottom <= r.top:
        return None
    tops = []
    for fx, fy in LOOK_POINTS:
        top = _user32.WindowFromPoint(wintypes.POINT(int(r.left + (r.right - r.left) * fx),
                                                     int(r.top + (r.bottom - r.top) * fy)))
        owner = _window_pid(_user32.GetAncestor(top, _GA_ROOT) or top) if top else 0
        if owner:
            tops.append(owner)
    others = [p for p in tops if p != pid]
    if not tops:
        return None
    return max(others, key=others.count) if 2 * len(others) > len(tops) else 0    # among equals, the center's


def dashboard_look(pid):
    """T1243, read only: what has become of the window of the dashboard's browser, the process `pid`.
    `{"hwnd", "state", "by"}`: `state` "minimized" (`by` the foreground window's process, None when
    there is none or it is `pid`'s own), "covered" (`by` the covering process, `_covering_pid`),
    "shown", or "none", the process shows no main window (`hwnd` 0). With more than one main window,
    the front one that is not minimized is judged. None when it cannot be told (off Windows, or a call
    failed). One pass of `EnumWindows` and five `WindowFromPoint`; no process is opened."""
    if not IS_WINDOWS or not _another_process(pid):
        return None
    mine = _own_main_windows(pid)
    if mine is None:
        return None
    if not mine:
        return {"hwnd": 0, "state": "none", "by": None}
    hwnd = next((h for h in mine if not _user32.IsIconic(h)), None)
    if hwnd is None:
        front = _window_pid(_foreground_window())
        return {"hwnd": mine[0], "state": "minimized", "by": front if front and front != pid else None}
    old = _SetThreadDpiAwarenessContext(_PER_MONITOR_AWARE_V2) if _SetThreadDpiAwarenessContext else None
    try:                                           # physical pixels, as `monitors`
        by = _covering_pid(hwnd, pid)
    finally:
        if old:
            _SetThreadDpiAwarenessContext(ctypes.c_void_p(old))
    if by is None:
        return None
    return {"hwnd": hwnd, "state": "covered" if by else "shown", "by": by or None}


def _on_display(pids, display):
    """Whether a shown, not minimized top-level window of one of the processes `pids` is on `display`."""
    hit = []

    def one(hwnd, _data):
        if _window_pid(hwnd) in pids and _user32.IsWindowVisible(hwnd) and not _user32.IsIconic(hwnd) \
                and _user32.MonitorFromWindow(hwnd, _MONITOR_DEFAULTTONULL) == display:
            hit.append(hwnd)
        return True

    _user32.EnumWindows(_WNDENUMPROC(one), 0)
    return bool(hit)


def bring_back(hwnd, pid, game_pids=()):
    """T1243: show the dashboard's own minimized window `hwnd`, of its browser's process `pid`, again: at
    its last size and place, full screen when it was, and without the focus, so the game keeps the
    keyboard and the mouse [seen 2026-12-29 on stand-in windows: a full-screen one and a maximized one
    came back as they were, and none was sent an activation]. One word:

    - "asked": Windows took the request (it is the window's own thread that shows it, so nothing waits
      here for a browser that does not answer); "failed": it did not.
    - "changed": nothing was asked, because `hwnd` is not a minimized main window of `pid` any more (its
      process is read again right before the request).
    - "no display": nothing was asked: the display it would return to is not there now, so Windows
      would put it on another one, the game's.
    - "over the game": nothing was asked: a window of the game (`game_pids`) is on that display, and a
      window shown again comes above the others.

    Called from `window.WindowWatch._bring_back` alone. The one place scdash calls ShowWindowAsync
    (tests/test_service.py, NothingEndsAProcess), its signature with it."""
    if not IS_WINDOWS or not _another_process(pid) or isinstance(hwnd, bool) or not isinstance(hwnd, int) or hwnd <= 0:
        return "changed"
    show = _user32.ShowWindowAsync
    if isinstance(_user32, ctypes.WinDLL):
        show.argtypes, show.restype = [wintypes.HWND, ctypes.c_int], wintypes.BOOL
    old = _SetThreadDpiAwarenessContext(_PER_MONITOR_AWARE_V2) if _SetThreadDpiAwarenessContext else None
    try:
        place = _WINDOWPLACEMENT()
        place.length = ctypes.sizeof(place)
        if _window_pid(hwnd) != pid or not _user32.IsWindowVisible(hwnd) or not _user32.IsIconic(hwnd) \
                or not _main_window(hwnd) or not _user32.GetWindowPlacement(hwnd, ctypes.byref(place)):
            return "changed"
        display = _user32.MonitorFromRect(ctypes.byref(place.rcNormalPosition), _MONITOR_DEFAULTTONULL)
        if not display:
            return "no display"
        if _on_display(frozenset(game_pids), display):
            return "over the game"
        if _window_pid(hwnd) != pid:
            return "changed"
        return "asked" if show(hwnd, _SW_SHOWNOACTIVATE) else "failed"
    finally:
        if old:
            _SetThreadDpiAwarenessContext(ctypes.c_void_p(old))


WAIT_MAX = 64                                      # handles one WaitForMultipleObjects takes, at most
_WAIT_INFINITE = 0xFFFFFFFF
_WAIT_ABANDONED_0 = 0x80
_WAIT_TIMEOUT = 0x102
_ERROR_INVALID_PARAMETER = 87

if IS_WINDOWS:
    _CreateEventW = _kernel32.CreateEventW
    _CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    _CreateEventW.restype = wintypes.HANDLE
    _SetEvent = _kernel32.SetEvent
    _SetEvent.argtypes = [wintypes.HANDLE]
    _SetEvent.restype = wintypes.BOOL
    _WaitForMultipleObjects = _kernel32.WaitForMultipleObjects
    _WaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL,
                                        wintypes.DWORD]
    _WaitForMultipleObjects.restype = wintypes.DWORD


def open_to_wait(pid):
    """A handle to process `pid` that can only wait for its end: `OpenProcess` with SYNCHRONIZE and
    nothing else, not inheritable. `(handle, 0)`, or `(None, Windows error code)`: 5 is access denied,
    any other code is taken by the caller as a process that has ended. Never for ids 0 or 4 or this
    process (`(None, 87)`). The one place OpenProcess is named; called from `window.EndWatch` alone.
    Close the handle with `close_wait`."""
    if not IS_WINDOWS or isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0 or pid == SYSTEM_PID \
            or pid == os.getpid():
        return None, _ERROR_INVALID_PARAMETER
    fn = _kernel32.OpenProcess
    fn.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    fn.restype = wintypes.HANDLE
    handle = fn(_SYNCHRONIZE, False, pid)
    if not handle:
        return None, ctypes.get_last_error() or _ERROR_INVALID_PARAMETER
    return handle, 0


def new_event():
    """An unnamed auto-reset event, not set (the wake-up of `window.EndWatch`'s wait). Raises OSError."""
    if not IS_WINDOWS:
        raise OSError("not on Windows")
    handle = _CreateEventW(None, False, False, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def set_event(handle):
    """Set an event `new_event` made."""
    if IS_WINDOWS:
        _SetEvent(handle)


def wait_any(handles, ms=None):
    """`WaitForMultipleObjects` on `handles` (at most WAIT_MAX), any one of them: the index of the one
    signaled, None on a time-out (`ms`; None waits as long as it takes). Raises OSError when the wait
    fails, ValueError for no handle or too many."""
    n = len(handles)
    if not IS_WINDOWS or n == 0 or n > WAIT_MAX:
        raise ValueError("wait_any takes 1 to %d handles" % WAIT_MAX)
    arr = (wintypes.HANDLE * n)(*handles)
    r = _WaitForMultipleObjects(n, arr, False, _WAIT_INFINITE if ms is None else max(0, min(int(ms), 0xFFFFFFFE)))
    if r < n:
        return r
    if _WAIT_ABANDONED_0 <= r < _WAIT_ABANDONED_0 + n:     # only a mutex is abandoned; counted as signaled
        return r - _WAIT_ABANDONED_0
    if r == _WAIT_TIMEOUT:
        return None
    raise ctypes.WinError(ctypes.get_last_error())


def close_wait(handle):
    """Close a handle `open_to_wait` or `new_event` gave, once. Not the terminal's `close_handle`."""
    if IS_WINDOWS and handle:
        _CloseHandle(handle)


# ------------------------------------------------------------------------- shortcuts

if IS_WINDOWS:
    class _GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    def _guid(text):
        import uuid
        return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)

    _ole32 = ctypes.WinDLL("ole32")
    _ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    _ole32.CoInitializeEx.restype = ctypes.c_long
    _ole32.CoUninitialize.argtypes = []
    _ole32.CoUninitialize.restype = None
    _ole32.CoCreateInstance.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, wintypes.DWORD,
                                        ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    _ole32.CoCreateInstance.restype = ctypes.HRESULT
    _ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    _ole32.CoTaskMemFree.restype = None
    _shell32 = ctypes.WinDLL("shell32")
    _shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE,
                                              ctypes.POINTER(ctypes.c_void_p)]
    _shell32.SHGetKnownFolderPath.restype = ctypes.HRESULT

    _CLSID_SHELL_LINK = "00021401-0000-0000-C000-000000000046"
    _IID_SHELL_LINK_W = "000214F9-0000-0000-C000-000000000046"
    _IID_PERSIST_FILE = "0000010B-0000-0000-C000-000000000046"
    _FOLDERID_DESKTOP = "B4BFCC3A-DB2C-424C-B029-7FE99A87C641"
    _FOLDERID_STARTUP = "B97D20BB-F46A-4C97-BA10-5E3608430854"   # the user's own Startup folder


DESKTOP_ENV = "SCDASH_TEST_DESKTOP"     # set by the tests' library: no test can write to the real Desktop
STARTUP_ENV = "SCDASH_TEST_STARTUP"     # the same for the Startup folder (`install`'s fallback, stage 4)


def desktop_folder():
    """The user's Desktop folder, where Windows says it is (it can be moved); the usual place
    under the home folder when it cannot say. `SCDASH_TEST_DESKTOP`, when set, is used instead: the
    test library sets it to a temporary folder for every test and every process a test starts."""
    seam = os.environ.get(DESKTOP_ENV)
    if seam:
        return Path(seam)
    if IS_WINDOWS:
        out = ctypes.c_void_p()
        try:
            _shell32.SHGetKnownFolderPath(ctypes.byref(_guid(_FOLDERID_DESKTOP)), 0, None, ctypes.byref(out))
            if out.value:
                return Path(ctypes.wstring_at(out.value))
        except OSError:
            pass
        finally:
            if out.value:
                _ole32.CoTaskMemFree(out)
    return Path.home() / "Desktop"


def _known_folder(folder_id):
    """Where Windows says one of the user's known folders is (it can be moved), or None."""
    if not IS_WINDOWS:
        return None
    out = ctypes.c_void_p()
    try:
        _shell32.SHGetKnownFolderPath(ctypes.byref(_guid(folder_id)), 0, None, ctypes.byref(out))
        if out.value:
            return Path(ctypes.wstring_at(out.value))
    except OSError:
        pass
    finally:
        if out.value:
            _ole32.CoTaskMemFree(out)
    return None


def startup_folder():
    """The user's own Startup folder (FOLDERID_Startup: what Windows starts at this user's sign-in),
    where Windows says it is; `%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup` when it
    cannot say [seen 2026-11-28: the two are the same folder on this PC]. `install` writes its
    fallback shortcut there (stage 4). `SCDASH_TEST_STARTUP`, when set, is used instead: the test
    library sets it to a temporary folder, so no test can write to the real one."""
    seam = os.environ.get(STARTUP_ENV)
    if seam:
        return Path(seam)
    found = _known_folder(_FOLDERID_STARTUP) if IS_WINDOWS else None
    if found:
        return found
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _com_method(obj, index, *argtypes):
    """Method `index` of a COM object's table, as a function that takes the object first."""
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(table[index])


def _release(obj):
    if obj:
        table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(obj)


class _ShellLink:
    """The shell's ShellLink object and its file interface; released, and COM closed, on exit."""

    def __enter__(self):
        hr = _ole32.CoInitializeEx(None, 0x2)              # apartment threaded
        self._uninit = hr in (0, 1)                        # S_OK, S_FALSE; another mode: leave it be
        self.link, self.file = ctypes.c_void_p(), ctypes.c_void_p()
        try:
            _ole32.CoCreateInstance(ctypes.byref(_guid(_CLSID_SHELL_LINK)), None, 1,
                                    ctypes.byref(_guid(_IID_SHELL_LINK_W)), ctypes.byref(self.link))
            _com_method(self.link, 0, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
                self.link, ctypes.byref(_guid(_IID_PERSIST_FILE)), ctypes.byref(self.file))
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *exc):
        _release(self.file)
        _release(self.link)
        if self._uninit:
            _ole32.CoUninitialize()


def write_shortcut(path, target, arguments="", workdir=None, description="", icon=None, app_id=None):
    """Write a Windows shortcut (.lnk) at `path`: `target` started with `arguments` in `workdir`,
    with a description (its tooltip) and an icon (path, index). Raises OSError on failure.

    Plan T627: with `app_id`, the link also carries that taskbar identity
    (`System.AppUserModel.ID`), set through the link's own property store (`SetValue`, `Commit`)
    before the file is saved; a button pinned from the shortcut and a window with the same id are
    then one taskbar button. The id is checked first (`check_app_id`): one that is not a string,
    empty, over 128 characters, or holds a space or a control character is refused with OSError,
    and nothing is written. `None` writes no id (a link written over one that had an id then has
    none). This is the only `SetValue` and `Commit` in scdash: a window's store is only ever read
    (`window_app_ids`)."""
    if not IS_WINDOWS:
        raise OSError("shortcuts are written on Windows only")
    if app_id is not None:
        check_app_id(app_id)
    s = ctypes.c_wchar_p
    with _ShellLink() as sl:
        _com_method(sl.link, 20, s)(sl.link, str(target))                       # SetPath
        _com_method(sl.link, 11, s)(sl.link, str(arguments))                    # SetArguments
        if workdir:
            _com_method(sl.link, 9, s)(sl.link, str(workdir))                   # SetWorkingDirectory
        if description:
            _com_method(sl.link, 7, s)(sl.link, str(description))               # SetDescription
        if icon:
            _com_method(sl.link, 17, s, ctypes.c_int)(sl.link, str(icon[0]), int(icon[1]))   # SetIconLocation
        if app_id is not None:
            store = _link_store(sl)
            try:
                text = ctypes.create_unicode_buffer(app_id)
                pv = _PROPVARIANT()
                pv.vt = _VT_LPWSTR
                pv.p = ctypes.addressof(text)                                   # borrowed: never cleared
                key = _aum_key()
                _com_method(store, 6, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT))(
                    store, ctypes.byref(key), ctypes.byref(pv))                 # IPropertyStore::SetValue
                _com_method(store, 7)(store)                                    # IPropertyStore::Commit
            finally:
                _release(store)
        _com_method(sl.file, 6, s, wintypes.BOOL)(sl.file, str(path), True)    # IPersistFile::Save


def read_shortcut(path):
    """{"target", "arguments", "workdir", "description", "icon": (path, index), "app_id"} of a .lnk
    file. `app_id` (plan T627) is the link's taskbar identity (`System.AppUserModel.ID`), or None
    when it has none."""
    if not IS_WINDOWS:
        raise OSError("shortcuts are read on Windows only")
    n = 4096
    with _ShellLink() as sl:
        _com_method(sl.file, 5, ctypes.c_wchar_p, wintypes.DWORD)(sl.file, str(path), 0)   # IPersistFile::Load
        out = {}
        buf = ctypes.create_unicode_buffer(n)
        _com_method(sl.link, 3, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)(
            sl.link, buf, n, None, 0x4)                                          # GetPath, SLGP_RAWPATH
        out["target"] = buf.value
        for key, index in (("description", 6), ("workdir", 8), ("arguments", 10)):
            buf = ctypes.create_unicode_buffer(n)
            _com_method(sl.link, index, ctypes.c_wchar_p, ctypes.c_int)(sl.link, buf, n)
            out[key] = buf.value
        buf, idx = ctypes.create_unicode_buffer(n), ctypes.c_int(0)
        _com_method(sl.link, 16, ctypes.c_wchar_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int))(
            sl.link, buf, n, ctypes.byref(idx))                                  # GetIconLocation
        out["icon"] = (buf.value, idx.value)
        store = _link_store(sl)
        try:
            out["app_id"] = _store_text(store)
        finally:
            _release(store)
        return out


# ------------------------------------------------------------------------- plan T627: the taskbar identity
# Windows puts a window on the taskbar button of the shortcut that carries the same AppUserModelID
# (`System.AppUserModel.ID`), and a button pinned from that shortcut shows the shortcut's icon. Edge
# gives the dashboard's app window an id of its own making; scdash reads it from the open window
# (`window_app_ids`, as the taskbar itself reads it, from another process) and writes the same string
# on its shortcut (`write_shortcut(app_id=)`). The window's store is read, never written: no
# `SetValue`, no `Commit` on it, and no id is ever built from an address or a folder (dashboard/
# DECISIONS.md WN-9). `taskbar_pins()` only lists the pinned shortcuts; nothing here pins, unpins or
# writes under that folder. `show_window()` is SC Guide's launcher's (tools/guide_window.py):
# nothing in scdash calls it (tests/test_service.py, NothingEndsAProcess).

PINS_ENV = "SCDASH_TEST_PINS"           # a test's folder of pinned shortcuts, read instead of the real one
APP_ID_MAX = 128                        # what Windows allows an AppUserModelID [ref: Microsoft Learn]

if IS_WINDOWS:
    class _PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", _GUID), ("pid", wintypes.DWORD)]

    class _PROPVARIANT(ctypes.Structure):
        # vt, three reserved words, then a 16-byte union on 64-bit Windows (8 on 32-bit): 24 or 16 bytes.
        _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort),
                    ("r3", ctypes.c_ushort), ("p", ctypes.c_void_p), ("p2", ctypes.c_void_p)]

    _IID_PROPERTY_STORE = "886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"
    _FMTID_APP_USER_MODEL = "9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"
    _PID_APP_USER_MODEL_ID = 5                                  # PKEY_AppUserModel_ID
    _VT_EMPTY, _VT_LPWSTR = 0, 31
    _shell32.SHGetPropertyStoreForWindow.argtypes = [wintypes.HWND, ctypes.POINTER(_GUID),
                                                     ctypes.POINTER(ctypes.c_void_p)]
    _shell32.SHGetPropertyStoreForWindow.restype = ctypes.c_long   # checked here, never raised
    _ole32.PropVariantClear.argtypes = [ctypes.POINTER(_PROPVARIANT)]
    _ole32.PropVariantClear.restype = ctypes.c_long
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _SW_RESTORE = 9                                 # ShowWindow's signature is set in show_window, its one caller

    def _aum_key():
        return _PROPERTYKEY(_guid(_FMTID_APP_USER_MODEL), _PID_APP_USER_MODEL_ID)

    def _link_store(sl):
        """The link's own IPropertyStore (QueryInterface on the ShellLink object); the caller releases it."""
        store = ctypes.c_void_p()
        _com_method(sl.link, 0, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
            sl.link, ctypes.byref(_guid(_IID_PROPERTY_STORE)), ctypes.byref(store))
        if not store.value:
            raise OSError("the shortcut has no property store")
        return store

    def _store_text(store):
        """The AppUserModelID an IPropertyStore holds: its text, or None when it holds none (an
        empty value, or one of another type). `GetValue` only; the variant is always cleared."""
        pv = _PROPVARIANT()
        key = _aum_key()
        try:
            _com_method(store, 5, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT))(
                store, ctypes.byref(key), ctypes.byref(pv))                     # IPropertyStore::GetValue
            if pv.vt == _VT_LPWSTR and pv.p:
                return ctypes.wstring_at(pv.p) or None
            return None
        finally:
            _ole32.PropVariantClear(ctypes.byref(pv))


def check_app_id(app_id):
    """Refuse (OSError) a taskbar identity Windows would not take: not a string, empty, over
    APP_ID_MAX characters, or holding a space (any white space) or a control character. Returns the
    id unchanged."""
    import unicodedata
    if not isinstance(app_id, str):
        raise OSError("a taskbar identity is text, not %s" % type(app_id).__name__)
    if not app_id:
        raise OSError("a taskbar identity cannot be empty")
    if len(app_id) > APP_ID_MAX:
        raise OSError("a taskbar identity holds at most %d characters, not %d" % (APP_ID_MAX, len(app_id)))
    for ch in app_id:
        if ch.isspace() or unicodedata.category(ch) == "Cc":
            raise OSError("a taskbar identity holds no space or control character (U+%04X)" % ord(ch))
    return app_id


def window_app_ids(pids):
    """The visible top-level windows of the processes `pids` (found as `visible_window_count`
    finds them: `EnumWindows`, `GetWindowThreadProcessId`, `IsWindowVisible`), each as
    {"hwnd": int, "pid": int, "app_id": str or None}, in the order `EnumWindows` gives them.

    Each id is read with `SHGetPropertyStoreForWindow(hwnd, IID_IPropertyStore)` and `GetValue`, the
    variant cleared with `PropVariantClear` and the store released. Read only: no `SetValue`, no
    `Commit`, nothing sent to any window, no process opened. COM is initialized around the reads and
    closed after them when this call opened it. A window whose store cannot be read has
    `"app_id": None`. None when it cannot be told (off Windows, or `EnumWindows` failed); `[]` when no
    such window is shown. Ids 0 and 4 are never looked for."""
    if not IS_WINDOWS:
        return None
    want = {p for p in pids if isinstance(p, int) and not isinstance(p, bool) and p not in (0, SYSTEM_PID)}
    if not want:
        return []
    found = []

    def one(hwnd, _data):
        pid = _window_pid(hwnd)
        if pid in want and _user32.IsWindowVisible(hwnd):
            found.append((hwnd, pid))
        return True

    if not _user32.EnumWindows(_WNDENUMPROC(one), 0):
        return None
    out = []
    hr = _ole32.CoInitializeEx(None, 0x2)                  # apartment threaded
    uninit = hr in (0, 1)                                  # S_OK, S_FALSE; another mode: leave it be
    try:
        for hwnd, pid in found:
            out.append({"hwnd": int(hwnd), "pid": int(pid), "app_id": _window_app_id(hwnd)})
    finally:
        if uninit:
            _ole32.CoUninitialize()
    return out


def _window_app_id(hwnd):
    """One window's AppUserModelID, read from its property store; None when it has none or when the
    store cannot be read. Never raises."""
    store = ctypes.c_void_p()
    try:
        hr = _shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(_guid(_IID_PROPERTY_STORE)),
                                                  ctypes.byref(store))
        if hr != 0 or not store.value:
            return None
        return _store_text(store)
    except (OSError, ValueError):
        return None
    finally:
        _release(store)


def taskbar_pins():
    """The pinned taskbar shortcuts: the `.lnk` files in `%APPDATA%\\Microsoft\\Internet
    Explorer\\Quick Launch\\User Pinned\\TaskBar`, where pinning puts a copy of the shortcut pinned
    [ref: Chromium's docs/windows_shortcut_and_taskbar_handling.md], as sorted paths. Only listed:
    nothing is read, written, pinned or unpinned here. `[]` when the folder is not there or cannot
    be listed. `SCDASH_TEST_PINS`, when set, is the folder listed instead (a test's own)."""
    seam = os.environ.get(PINS_ENV)
    if seam:
        folder = Path(seam)
    else:
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        folder = Path(appdata) / "Microsoft" / "Internet Explorer" / "Quick Launch" / "User Pinned" / "TaskBar"
    try:
        return sorted(p for p in folder.iterdir() if p.suffix.lower() == ".lnk" and p.is_file())
    except OSError:
        return []


def show_window(hwnd):
    """Bring one window forward: restore it when it is minimized (`IsIconic`, then
    `ShowWindow(SW_RESTORE)`), then `SetForegroundWindow`. Returns whether Windows took the
    foreground change. False off Windows or for a handle that is not a number. For SC Guide's
    launcher (tools/guide_window.py), when its window is already open and the user starts it
    again; nothing in scdash calls it: the dashboard never takes the focus."""
    if not IS_WINDOWS or isinstance(hwnd, bool) or not isinstance(hwnd, int) or not hwnd:
        return False
    # The one place SetForegroundWindow and ShowWindow stand in scdash (tests/test_service.py,
    # NothingEndsAProcess; ShowWindow since review T635 F2: SW_RESTORE activates the window), their
    # signatures with them.
    foreground, show = _user32.SetForegroundWindow, _user32.ShowWindow
    if isinstance(_user32, ctypes.WinDLL):
        foreground.argtypes, foreground.restype = [wintypes.HWND], wintypes.BOOL
        show.argtypes, show.restype = [wintypes.HWND, ctypes.c_int], wintypes.BOOL
    if _user32.IsIconic(hwnd):
        show(hwnd, _SW_RESTORE)
    return bool(foreground(hwnd))


# ------------------------------------------------------------------------- the account (stage 4, the logon task)
#
# The logon task names the user's own account, as a SID: it is what the scheduler itself
# stores for a user's task [seen 2026-11-28: the Principal of a task Brave registered as this user],
# it is read from this process's own token, so no environment variable can change it, it needs no
# quoting, and it survives a rename of the account. The token is reached through the pseudo-handle
# GetCurrentProcessToken() returns (-4, Windows 8 and later, query rights only): nothing is opened.

if IS_WINDOWS:
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _advapi32.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                              ctypes.POINTER(wintypes.DWORD)]
    _advapi32.GetTokenInformation.restype = wintypes.BOOL
    _advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_wchar_p)]
    _advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    _advapi32.LookupAccountNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p,
                                             ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR,
                                             ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(ctypes.c_int)]
    _advapi32.LookupAccountNameW.restype = wintypes.BOOL
    _kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    _kernel32.LocalFree.restype = ctypes.c_void_p
    _CURRENT_PROCESS_TOKEN = wintypes.HANDLE(-4)      # GetCurrentProcessToken(), an inline function of the headers
    _TOKEN_USER = 1


def _sid_text(psid):
    text = ctypes.c_wchar_p()
    if not _advapi32.ConvertSidToStringSidW(psid, ctypes.byref(text)):
        raise OSError(ctypes.get_last_error(), "ConvertSidToStringSidW failed")
    try:
        return text.value
    finally:
        _kernel32.LocalFree(text)


def current_user_sid():
    """The SID of the account this process runs as ("S-1-5-21-..."), read from its own token."""
    if not IS_WINDOWS:
        raise OSError("an account's SID is read on Windows only")
    need = wintypes.DWORD(0)
    _advapi32.GetTokenInformation(_CURRENT_PROCESS_TOKEN, _TOKEN_USER, None, 0, ctypes.byref(need))
    if not need.value:
        raise OSError(ctypes.get_last_error(), "GetTokenInformation gave no size")
    buf = ctypes.create_string_buffer(need.value)
    if not _advapi32.GetTokenInformation(_CURRENT_PROCESS_TOKEN, _TOKEN_USER, buf, need, ctypes.byref(need)):
        raise OSError(ctypes.get_last_error(), "GetTokenInformation failed")
    return _sid_text(ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0])    # TOKEN_USER.User.Sid


def account_sid(name):
    """The SID of an account given by name ("DOMAIN\\name" or "name"), or None when Windows does
    not know it. For `install`'s read-back: the scheduler could give an account by name."""
    if not IS_WINDOWS or not name or "\0" in name:
        return None
    sid_size, dom_size, use = wintypes.DWORD(0), wintypes.DWORD(0), ctypes.c_int(0)
    _advapi32.LookupAccountNameW(None, name, None, ctypes.byref(sid_size), None, ctypes.byref(dom_size), ctypes.byref(use))
    if not sid_size.value:
        return None
    sid, dom = ctypes.create_string_buffer(sid_size.value), ctypes.create_unicode_buffer(max(1, dom_size.value))
    if not _advapi32.LookupAccountNameW(None, name, sid, ctypes.byref(sid_size), dom, ctypes.byref(dom_size),
                                        ctypes.byref(use)):
        return None
    try:
        return _sid_text(sid)
    except OSError:
        return None


# ------------------------------------------------------------------------- the terminal (stage 4b)
#
# The Claude terminal's own calls (stage 4b): a pseudo-console with its two pipes, a job
# object that ends every process in it when its last handle closes, and one program started in
# both from birth. Only `terminal.py` calls the functions that start or end anything here
# (tests/test_service.py, NothingEndsAProcess). Each handle is returned to the caller, who closes
# it exactly once; a call that fails leaves nothing open. Off Windows (or before Windows 10 1809)
# `pseudo_console_available()` is false and the others raise OSError.

PRIORITY_CLASSES = {"normal": 0x00000020, "below_normal": 0x00004000}

if IS_WINDOWS:
    class _COORD(ctypes.Structure):
        _fields_ = [("X", wintypes.SHORT), ("Y", wintypes.SHORT)]

    class _STARTUPINFOW(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                    ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                    ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                    ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
                    ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]

    class _STARTUPINFOEXW(ctypes.Structure):
        _fields_ = [("StartupInfo", _STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]

    class _PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                    ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]

    class _JOB_BASIC_LIMIT(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount",
                                                    "OtherOperationCount", "ReadTransferCount",
                                                    "WriteTransferCount", "OtherTransferCount")]

    class _JOB_EXTENDED_LIMIT(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", _JOB_BASIC_LIMIT), ("IoInfo", _IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    class _JOB_BASIC_ACCOUNTING(ctypes.Structure):
        _fields_ = [("TotalUserTime", ctypes.c_int64), ("TotalKernelTime", ctypes.c_int64),
                    ("ThisPeriodTotalUserTime", ctypes.c_int64), ("ThisPeriodTotalKernelTime", ctypes.c_int64),
                    ("TotalPageFaultCount", wintypes.DWORD), ("TotalProcesses", wintypes.DWORD),
                    ("ActiveProcesses", wintypes.DWORD), ("TotalTerminatedProcesses", wintypes.DWORD)]

    _CreatePipe = _kernel32.CreatePipe
    _CreatePipe.argtypes = [ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(wintypes.HANDLE), ctypes.c_void_p,
                            wintypes.DWORD]
    _CreatePipe.restype = wintypes.BOOL
    try:                                          # Windows 10 1809 and later
        _CreatePseudoConsole = _kernel32.CreatePseudoConsole
        _CreatePseudoConsole.argtypes = [_COORD, wintypes.HANDLE, wintypes.HANDLE, wintypes.DWORD,
                                         ctypes.POINTER(wintypes.HANDLE)]
        _CreatePseudoConsole.restype = ctypes.c_long
        _ResizePseudoConsole = _kernel32.ResizePseudoConsole
        _ResizePseudoConsole.argtypes = [wintypes.HANDLE, _COORD]
        _ResizePseudoConsole.restype = ctypes.c_long
        _ClosePseudoConsole = _kernel32.ClosePseudoConsole
        _ClosePseudoConsole.argtypes = [wintypes.HANDLE]
        _ClosePseudoConsole.restype = None
    except AttributeError:                        # pragma: no cover - an older Windows
        _CreatePseudoConsole = _ResizePseudoConsole = _ClosePseudoConsole = None
    _InitializeProcThreadAttributeList = _kernel32.InitializeProcThreadAttributeList
    _InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                                   ctypes.POINTER(ctypes.c_size_t)]
    _InitializeProcThreadAttributeList.restype = wintypes.BOOL
    _UpdateProcThreadAttribute = _kernel32.UpdateProcThreadAttribute
    _UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p,
                                           ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
    _UpdateProcThreadAttribute.restype = wintypes.BOOL
    _DeleteProcThreadAttributeList = _kernel32.DeleteProcThreadAttributeList
    _DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    _DeleteProcThreadAttributeList.restype = None
    _CreateProcessW = _kernel32.CreateProcessW
    _CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p,
                                wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p, wintypes.LPCWSTR,
                                ctypes.c_void_p, ctypes.POINTER(_PROCESS_INFORMATION)]
    _CreateProcessW.restype = wintypes.BOOL
    _SetConsoleCtrlHandler = _kernel32.SetConsoleCtrlHandler
    _SetConsoleCtrlHandler.argtypes = [ctypes.c_void_p, wintypes.BOOL]
    _SetConsoleCtrlHandler.restype = wintypes.BOOL
    _CreateJobObjectW = _kernel32.CreateJobObjectW
    _CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _CreateJobObjectW.restype = wintypes.HANDLE
    _SetInformationJobObject = _kernel32.SetInformationJobObject
    _SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _SetInformationJobObject.restype = wintypes.BOOL
    _QueryInformationJobObject = _kernel32.QueryInformationJobObject
    _QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                           ctypes.c_void_p]
    _QueryInformationJobObject.restype = wintypes.BOOL
    _AssignProcessToJobObject = _kernel32.AssignProcessToJobObject
    _AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _AssignProcessToJobObject.restype = wintypes.BOOL
    _TerminateJobObject = _kernel32.TerminateJobObject
    _TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _TerminateJobObject.restype = wintypes.BOOL
    _IsProcessInJob = _kernel32.IsProcessInJob
    _IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    _IsProcessInJob.restype = wintypes.BOOL
    _WaitForSingleObject = _kernel32.WaitForSingleObject
    _WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _WaitForSingleObject.restype = wintypes.DWORD
    _GetExitCodeProcess = _kernel32.GetExitCodeProcess
    _GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _GetExitCodeProcess.restype = wintypes.BOOL
    _GetProcessHandleCount = _kernel32.GetProcessHandleCount
    _GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _GetProcessHandleCount.restype = wintypes.BOOL

    _STARTF_USESTDHANDLES = 0x00000100
    _EXTENDED_STARTUPINFO_PRESENT = 0x00080000
    _CREATE_UNICODE_ENVIRONMENT = 0x00000400
    _PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE = 0x00020016
    _PROC_THREAD_ATTRIBUTE_JOB_LIST = 0x0002000D
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _JOB_BASIC_ACCOUNTING_CLASS = 1
    _JOB_EXTENDED_LIMIT_CLASS = 9
    _WAIT_OBJECT_0 = 0
    _WAIT_TIMEOUT = 0x102
    _INFINITE = 0xFFFFFFFF
else:
    _CreatePseudoConsole = None


def _windows_error(what):
    """OSError for the last Windows error of the call `what`: its number and the system's words."""
    err = ctypes.get_last_error()
    return OSError("%s failed: %s (Windows error %d)" % (what, ctypes.FormatError(err).strip(), err))


def _need_pseudo_console():
    if not pseudo_console_available():
        raise OSError("a pseudo-console needs Windows 10 1809 or later")


def pseudo_console_available():
    """Can this system make a pseudo-console (Windows 10 1809 and later)?"""
    return IS_WINDOWS and _CreatePseudoConsole is not None


def pseudo_console(cols, rows):
    """A pseudo-console of `cols` x `rows` and the two pipes that are its keyboard and its screen.

    Returns (console, input_fd, output_fd): the console's handle for the calls below, a descriptor
    to write keys to and one to read the screen from (binary, blocking). The caller owns all three
    and closes each once: the descriptors with os.close(), the console with
    close_pseudo_console(). The console host keeps its own copies of the two pipe ends it uses, so
    ours are closed here at once. A failure leaves nothing open."""
    _need_pseudo_console()
    in_read, in_write = wintypes.HANDLE(), wintypes.HANDLE()
    out_read, out_write = wintypes.HANDLE(), wintypes.HANDLE()
    console = wintypes.HANDLE()
    mine = []
    try:
        if not _CreatePipe(ctypes.byref(in_read), ctypes.byref(in_write), None, 0):
            raise _windows_error("CreatePipe")
        mine += [in_read, in_write]
        if not _CreatePipe(ctypes.byref(out_read), ctypes.byref(out_write), None, 0):
            raise _windows_error("CreatePipe")
        mine += [out_read, out_write]
        hr = _CreatePseudoConsole(_COORD(int(cols), int(rows)), in_read, out_write, 0, ctypes.byref(console))
        if hr != 0:
            raise OSError("CreatePseudoConsole failed (HRESULT 0x%08X)" % (hr & 0xFFFFFFFF))
    except BaseException:
        for h in mine:
            _CloseHandle(h)
        raise
    _CloseHandle(in_read)                         # the console host holds its own copies of these two
    _CloseHandle(out_write)
    in_fd = out_fd = None
    try:
        in_fd = msvcrt.open_osfhandle(in_write.value, os.O_WRONLY | os.O_BINARY)
        out_fd = msvcrt.open_osfhandle(out_read.value, os.O_RDONLY | os.O_BINARY)
    except BaseException:
        if in_fd is None:
            _CloseHandle(in_write)
        else:
            os.close(in_fd)
        _CloseHandle(out_read)
        # Our end of the screen pipe is closed first, so the close below cannot wait for a reader.
        _ClosePseudoConsole(console)
        raise
    return console.value, in_fd, out_fd


def resize_pseudo_console(console, cols, rows):
    """Give the pseudo-console a new size; the program in it sees the change. Raises OSError."""
    _need_pseudo_console()
    hr = _ResizePseudoConsole(console, _COORD(int(cols), int(rows)))
    if hr != 0:
        raise OSError("ResizePseudoConsole failed (HRESULT 0x%08X)" % (hr & 0xFFFFFFFF))


def close_pseudo_console(console):
    """Close the pseudo-console: its host sends a close event to every program still attached and
    ends. Never call it on the thread that reads the screen pipe: before Windows 11 24H2 it waits
    until that pipe is drained [ref: Microsoft's page for ClosePseudoConsole]."""
    _need_pseudo_console()
    _ClosePseudoConsole(console)


def kill_on_close_job():
    """A new job object whose processes all end when its last handle is closed, the closing at this
    process's own end included, however it ends. That is its only limit: no breakaway. What was seen
    [2026-11-28]: a program in it that starts another, attached to its console or detached, has it
    in the job too; a process started through the system's management service (WMI's
    Win32_Process.Create) was not in the job and outlived it; a scheduled task or a service would
    be the same [verify]. Returns the job's handle (not inheritable); the caller closes it once with
    close_handle()."""
    _need_pseudo_console()
    job = _CreateJobObjectW(None, None)
    if not job:
        raise _windows_error("CreateJobObjectW")
    info = _JOB_EXTENDED_LIMIT()
    info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not _SetInformationJobObject(job, _JOB_EXTENDED_LIMIT_CLASS, ctypes.byref(info), ctypes.sizeof(info)):
        err = _windows_error("SetInformationJobObject")
        _CloseHandle(job)
        raise err
    return job


def hold_in_job(job, process):
    """Put a program this process started itself into `job`, by the handle it already holds for it
    (`subprocess.Popen`'s own): from then on it ends with the job, so with this process. Raises OSError.
    It runs for a moment before the call, unlike `start_in_pseudo_console`'s, which is in its job from
    its first instruction."""
    _need_pseudo_console()
    if not _AssignProcessToJobObject(job, int(process)):
        raise _windows_error("AssignProcessToJobObject")


def end_job(job, code=1):
    """End every process in the job (the terminal's own program and all it started), giving each the
    exit code `code`. Returns True when the call was taken; the processes are gone a moment later
    (job_accounting()'s `processes` reaches 0)."""
    _need_pseudo_console()
    return bool(_TerminateJobObject(job, int(code)))


def job_accounting(job):
    """{"processes": the processes in the job now, "cpu_seconds": the user and kernel time of every
    process that has been in it, "peak_memory": the most memory the job's processes committed at
    once, in bytes}. Raises OSError."""
    _need_pseudo_console()
    acct = _JOB_BASIC_ACCOUNTING()
    if not _QueryInformationJobObject(job, _JOB_BASIC_ACCOUNTING_CLASS, ctypes.byref(acct), ctypes.sizeof(acct),
                                      None):
        raise _windows_error("QueryInformationJobObject")
    ext = _JOB_EXTENDED_LIMIT()
    peak = None
    if _QueryInformationJobObject(job, _JOB_EXTENDED_LIMIT_CLASS, ctypes.byref(ext), ctypes.sizeof(ext), None):
        peak = int(ext.PeakJobMemoryUsed)
    return {"processes": int(acct.ActiveProcesses),
            "cpu_seconds": (acct.TotalUserTime + acct.TotalKernelTime) / 1e7,
            "peak_memory": peak}


def close_handle(handle):
    """Close a handle these calls returned (a job or a process). Each one exactly once."""
    _need_pseudo_console()
    _CloseHandle(handle)


def _environment_block(env):
    """The Unicode environment block CreateProcessW takes: NAME=value, each ended by a NUL, sorted
    by name without regard to case as Windows keeps it, and one more NUL at the end."""
    pairs = []
    for name, value in env.items():
        name, value = str(name), str(value)
        if not name or "=" in name[1:] or "\0" in name or "\0" in value:
            raise ValueError("an environment variable has a name or a value that Windows cannot hold")
        pairs.append((name.upper(), name, value))
    pairs.sort()
    text = "".join("%s=%s\0" % (name, value) for _, name, value in pairs) + "\0"
    if len(pairs) == 0:
        text += "\0"
    return ctypes.create_unicode_buffer(text, len(text))


def start_in_pseudo_console(program, arguments, cwd, env, priority, console, job):
    """Start `program` (a full path) with `arguments` (a list) in the pseudo-console `console` and
    inside `job` from its first instruction, in the folder `cwd`, with the environment `env` (a
    dict; None: this process's own) at the priority `priority` ("normal" or "below_normal", the
    class is set either way). Returns (process handle, process id); the caller closes the handle
    once with close_handle(). Raises OSError; ValueError for a program that is not a full path, a NUL
    in the program, an argument or the folder, or an environment Windows cannot hold.

    Three things this has to get right [seen 2026-11-28, T020 research]:
    - The job is in the start-up attribute list, so the program never runs outside it, and a
      program it starts detached is in it too.
    - STARTF_USESTDHANDLES with the three handle fields left null. Without it a parent whose own
      standard handles are redirected (the service's are the null device) hands them to the
      program, and its output never reaches the pseudo-console.
    - This process stops ignoring Ctrl+C first (SetConsoleCtrlHandler(NULL, FALSE)). The service
      is started with CREATE_NEW_PROCESS_GROUP, which makes it ignore Ctrl+C, and a program it
      starts inherits that: a program reading its keys in the console's normal mode could then
      never be interrupted. The service has no console of its own, so this changes nothing for it."""
    _need_pseudo_console()
    if priority not in PRIORITY_CLASSES:
        raise ValueError("the priority must be one of %s" % ", ".join(sorted(PRIORITY_CLASSES)))
    words = [str(program)] + [str(a) for a in arguments]
    # Windows reads a command line up to its first NUL, and ctypes passes such a string on, cut,
    # without an error [seen 2026-11-28, T040]: the dashboard's own options at the end would be lost.
    if any("\0" in w for w in words) or (cwd is not None and "\0" in str(cwd)):
        raise ValueError("the program, an argument or the folder holds a NUL character")
    if not os.path.isabs(str(program)):
        raise ValueError("the program must be given by its full path")
    import subprocess
    line = subprocess.list2cmdline(words)
    if len(line) >= 32767:
        raise OSError("the command line is longer than Windows allows")
    command_line = ctypes.create_unicode_buffer(line)
    block = _environment_block(env) if env is not None else None
    _SetConsoleCtrlHandler(None, False)

    size = ctypes.c_size_t(0)
    _InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
    buffer = ctypes.create_string_buffer(size.value)
    attributes = ctypes.cast(buffer, ctypes.c_void_p)
    if not _InitializeProcThreadAttributeList(attributes, 2, 0, ctypes.byref(size)):
        raise _windows_error("InitializeProcThreadAttributeList")
    try:
        # For the pseudo-console the value is the handle itself, not a pointer to it.
        if not _UpdateProcThreadAttribute(attributes, 0, _PROC_THREAD_ATTRIBUTE_PSEUDOCONSOLE,
                                          ctypes.c_void_p(console), ctypes.sizeof(wintypes.HANDLE), None, None):
            raise _windows_error("UpdateProcThreadAttribute (pseudo-console)")
        jobs = (wintypes.HANDLE * 1)(job)
        if not _UpdateProcThreadAttribute(attributes, 0, _PROC_THREAD_ATTRIBUTE_JOB_LIST, ctypes.byref(jobs),
                                          ctypes.sizeof(jobs), None, None):
            raise _windows_error("UpdateProcThreadAttribute (job list)")
        info = _STARTUPINFOEXW()
        info.StartupInfo.cb = ctypes.sizeof(_STARTUPINFOEXW)
        info.StartupInfo.dwFlags = _STARTF_USESTDHANDLES          # with the three handles left null
        info.lpAttributeList = attributes
        flags = _EXTENDED_STARTUPINFO_PRESENT | _CREATE_UNICODE_ENVIRONMENT | PRIORITY_CLASSES[priority]
        proc = _PROCESS_INFORMATION()
        if not _CreateProcessW(str(program), command_line, None, None, False, flags,
                               ctypes.cast(block, ctypes.c_void_p) if block is not None else None,
                               str(cwd) if cwd is not None else None, ctypes.byref(info), ctypes.byref(proc)):
            raise _windows_error("CreateProcessW")
    finally:
        _DeleteProcThreadAttributeList(attributes)
    _CloseHandle(proc.hThread)
    return proc.hProcess, proc.dwProcessId


def wait_for_process(process, seconds=None):
    """Wait until the process behind this handle (one start_in_pseudo_console() returned) has ended,
    at most `seconds` (None: no limit). True when it has. Raises OSError when the wait fails."""
    _need_pseudo_console()
    ms = _INFINITE if seconds is None else max(0, min(int(seconds * 1000), _INFINITE - 1))
    r = _WaitForSingleObject(process, ms)
    if r == _WAIT_OBJECT_0:
        return True
    if r == _WAIT_TIMEOUT:
        return False
    raise _windows_error("WaitForSingleObject")


def process_exit_code(process):
    """The exit code of the ended process behind this handle, or None when it cannot be read."""
    _need_pseudo_console()
    code = wintypes.DWORD()
    if not _GetExitCodeProcess(process, ctypes.byref(code)):
        return None
    return int(code.value)


def process_in_job(process, job):
    """Is the process behind this handle in this job?"""
    _need_pseudo_console()
    result = wintypes.BOOL()
    if not _IsProcessInJob(process, job, ctypes.byref(result)):
        raise _windows_error("IsProcessInJob")
    return bool(result.value)


def handle_count():
    """How many handles this process holds now (for the tests' leak check). None off Windows."""
    if not IS_WINDOWS:
        return None
    n = wintypes.DWORD()
    if not _GetProcessHandleCount(_GetCurrentProcess(), ctypes.byref(n)):
        return None
    return int(n.value)


def stored_environment_names():
    """The names (not the values) of the environment variables stored for the user and for the
    system, as Windows keeps them in the registry: what a new terminal would get, before any program
    adds its own. Upper case. Empty off Windows."""
    if not IS_WINDOWS:
        return set()
    import winreg
    names = set()
    for hive, key in ((winreg.HKEY_CURRENT_USER, r"Environment"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(hive, key) as k:
                i = 0
                while True:
                    try:
                        name = winreg.EnumValue(k, i)[0]      # the value itself is not kept
                    except OSError:
                        break
                    names.add(str(name).upper())
                    i += 1
        except OSError:
            continue
    return names
