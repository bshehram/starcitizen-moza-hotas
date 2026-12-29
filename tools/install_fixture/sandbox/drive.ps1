# Drives the installer inside Windows Sandbox, the throwaway clean Windows, with nobody at the mouse. start.py
# starts it there; RUN.md says how. It gets the repo's ZIP the way a person does, opens Install.cmd the way a
# double-click does, takes a picture of each prompt, types the answers of runs.json, and writes what happened.
#
# It refuses to run anywhere but in the Sandbox. -Dry runs its logic against fakes.ps1 and starts nothing.
#
# For whoever edits this file:
# - Windows PowerShell 5.1 runs it: no newer syntax, plain ASCII only.
# - The functions under "What reaches outside" are the only ones that touch the PC. fakes.ps1 replaces each of
#   them by name, so a new one needs its fake (test_sandbox.py compares the two lists).
# - A step that fails is written down and the run goes on, unless it is called with -Must.

[CmdletBinding()]
param(
    [string]$In = 'C:\SandboxIn',      # read only: this file, runs.json, run.json and the invented game folder
    [string]$Out = 'C:\SandboxOut',    # the one folder it can write to outside the Sandbox
    [string]$Dry                       # the file with the fakes' scene
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$script:Pictures = 0
$script:Events = @()
$script:Consoles = @{}                 # what each opening of the installer showed, by its name
$script:Exits = @{}
$script:KnownWindows = @{}

if (-not $Dry -and $env:USERNAME -ne 'WDAGUtilityAccount') {
    [Console]::Error.WriteLine('This runs only inside Windows Sandbox. See RUN.md. Nothing was changed.')
    exit 2
}

$Plan = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $In 'run.json') | ConvertFrom-Json
$Table = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $In 'runs.json') | ConvertFrom-Json
$Run = $Table.runs.($Plan.run)
$Odd = 'C:\Zo' + [char]0xEB + ' & Sam'  # a space, an "&" and a letter that is not English

$Place = @{
    Downloads = Join-Path $env:USERPROFILE 'Downloads'
    UsualGame = 'C:\Program Files\Roberts Space Industries\StarCitizen\LIVE'
    TypedGame = 'C:\Games\StarCitizen\LIVE'
    Setup     = Join-Path $env:LOCALAPPDATA 'starcitizen-moza-hotas\setup'
    StartMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\SC MOZA'
    Desktop   = Join-Path $env:USERPROFILE 'Desktop'
}

# --- What reaches outside: fakes.ps1 replaces every function from here to the next line of dashes ------------

function Initialize-Outside {
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms, System.Drawing
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

// Another window's console: read what it shows up to the cursor, and type into it. The keys arrive as the
// keyboard's do, wherever the focus is.
public static class SandboxConsole {
    [StructLayout(LayoutKind.Sequential)] struct Point { public short X; public short Y; }
    [StructLayout(LayoutKind.Sequential)] struct Info {
        public Point Size; public Point Cursor; public ushort Attributes;
        public short Left; public short Top; public short Right; public short Bottom; public Point Largest;
    }
    [StructLayout(LayoutKind.Explicit, Size = 20)] struct Key {
        [FieldOffset(0)] public ushort Kind; [FieldOffset(4)] public int Down; [FieldOffset(8)] public ushort Times;
        [FieldOffset(10)] public ushort Code; [FieldOffset(12)] public ushort Scan;
        [FieldOffset(14)] public ushort Letter; [FieldOffset(16)] public uint State;
    }
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool FreeConsole();
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool AttachConsole(uint id);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll", SetLastError = true)] static extern bool GetConsoleScreenBufferInfo(IntPtr h, out Info i);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateFileW(string name, uint access, uint share, IntPtr a, uint how, uint flags, IntPtr t);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool ReadConsoleOutputCharacterW(IntPtr h, [Out] char[] text, uint length, Point from, out uint read);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool WriteConsoleInputW(IntPtr h, Key[] keys, uint length, out uint written);

    static IntPtr Open(string name) {
        return CreateFileW(name, 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
    }

    public static string Read(uint id, int most) {
        FreeConsole();
        if (!AttachConsole(id)) return null;
        IntPtr screen = Open("CONOUT$");
        try {
            Info info;
            if (screen == new IntPtr(-1) || !GetConsoleScreenBufferInfo(screen, out info)) return null;
            StringBuilder all = new StringBuilder();
            for (int y = Math.Max(0, info.Cursor.Y - most); y <= info.Cursor.Y; y++) {
                char[] line = new char[info.Size.X];
                uint read;
                Point from = new Point();
                from.Y = (short)y;
                if (!ReadConsoleOutputCharacterW(screen, line, (uint)line.Length, from, out read)) return null;
                string text = new string(line, 0, (int)read);
                bool last = y == info.Cursor.Y;
                all.Append(last ? text.Substring(0, Math.Min(text.Length, info.Cursor.X)) : text.TrimEnd());
                if (!last) all.Append('\n');
            }
            return all.ToString();
        } finally {
            CloseHandle(screen);
            FreeConsole();
        }
    }

    public static bool Type(uint id, string text) {
        FreeConsole();
        if (!AttachConsole(id)) return false;
        IntPtr keyboard = Open("CONIN$");
        try {
            List<Key> keys = new List<Key>();
            foreach (char letter in text) {
                for (int down = 1; down >= 0; down--) {
                    Key key = new Key();
                    key.Kind = 1; key.Down = down; key.Times = 1; key.Letter = letter;
                    key.Code = (ushort)(letter == '\r' ? 13 : 0);
                    keys.Add(key);
                }
            }
            uint written;
            return WriteConsoleInputW(keyboard, keys.ToArray(), (uint)keys.Count, out written) && written == keys.Count;
        } finally {
            CloseHandle(keyboard);
            FreeConsole();
        }
    }
}

// The windows on the desktop, those owned by another window included.
public static class SandboxDesktop {
    delegate bool Each(IntPtr window, IntPtr more);
    [DllImport("user32.dll")] static extern bool EnumWindows(Each each, IntPtr more);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window, out uint id);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowTextW(IntPtr w, StringBuilder t, int n);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr w, StringBuilder t, int n);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr window, Each each, IntPtr more);
    [DllImport("user32.dll")] static extern int GetDlgCtrlID(IntPtr window);
    [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr window, uint what, IntPtr w, IntPtr l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SendMessageTimeoutW(IntPtr w, uint what, IntPtr n, StringBuilder text, uint how, uint ms, out IntPtr result);

    // The parts of an old-style dialog: {handle, text, class}. UI Automation gave nothing for Explorer's
    // "Open File - Security Warning" (seen in the Sandbox, Dec 28, 2026).
    public static List<object[]> Parts(IntPtr window) {
        List<object[]> found = new List<object[]>();
        EnumChildWindows(window, delegate(IntPtr part, IntPtr more) {
            StringBuilder text = new StringBuilder(1024), kind = new StringBuilder(256);
            IntPtr result;
            SendMessageTimeoutW(part, 0x000D, new IntPtr(1024), text, 2, 2000, out result);     // WM_GETTEXT
            GetClassNameW(part, kind, 256);
            if (IsWindowVisible(part)) found.Add(new object[] { part, text.ToString().Replace("&", ""), kind.ToString() });
            return true;
        }, IntPtr.Zero);
        return found;
    }

    // What the dialog is told when that button of it is pressed (WM_COMMAND, BN_CLICKED). Explorer's Extract All
    // is a wizard and does not take it, nor a click sent to its button from behind (both tried, Dec 28, 2026).
    public static bool Press(IntPtr window, IntPtr button) {
        return PostMessageW(window, 0x0111, new IntPtr(GetDlgCtrlID(button)), button);
    }

    public static List<object[]> Windows() {
        List<object[]> found = new List<object[]>();
        EnumWindows(delegate(IntPtr window, IntPtr more) {
            if (IsWindowVisible(window)) {
                StringBuilder title = new StringBuilder(512), kind = new StringBuilder(256);
                uint id;
                GetWindowTextW(window, title, 512);
                GetClassNameW(window, kind, 256);
                GetWindowThreadProcessId(window, out id);
                found.Add(new object[] { window, title.ToString(), kind.ToString(), id });
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
}
'@
    [void][SandboxDesktop]::SetProcessDPIAware()
}

function Get-Now { return [DateTime]::Now }

function Wait-Moment([double]$Seconds) { Start-Sleep -Milliseconds ([int]($Seconds * 1000)) }

# The whole screen. A locked or secure desktop gives no picture; the reason goes into the event.
function Save-Screen([string]$File) {
    $area = [Windows.Forms.SystemInformation]::VirtualScreen
    $picture = New-Object Drawing.Bitmap $area.Width, $area.Height
    $pen = [Drawing.Graphics]::FromImage($picture)
    try {
        $pen.CopyFromScreen($area.Location, [Drawing.Point]::Empty, $area.Size)
        $picture.Save($File, [Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $pen.Dispose()
        $picture.Dispose()
    }
}

function Get-TopWindow {
    foreach ($one in [SandboxDesktop]::Windows()) {
        $process = Get-Process -Id $one[3] -ErrorAction SilentlyContinue
        New-Object PSObject -Property @{
            Handle = $one[0]; Title = $one[1]; Class = $one[2]; Process = [string]$process.ProcessName
        }
    }
}

# The words in a window: its texts, buttons and links.
function Get-WindowWord($Window) {
    $root = [Windows.Automation.AutomationElement]::FromHandle($Window.Handle)
    $all = $root.FindAll('Descendants', [Windows.Automation.Condition]::TrueCondition)
    $words = @()
    foreach ($part in $all) {
        $kind = $part.Current.ControlType.ProgrammaticName -replace '^ControlType\.', ''
        if ($part.Current.Name -and @('Text', 'Button', 'Hyperlink', 'CheckBox', 'Edit') -contains $kind) {
            $words += "${kind}: $($part.Current.Name)"
        }
        if ($words.Count -ge 60) { break }
    }
    if (-not $words) {
        foreach ($part in [SandboxDesktop]::Parts($Window.Handle)) { if ($part[1]) { $words += "$($part[2]): $($part[1])" } }
    }
    return $words
}

function Push-Button($Window, [string]$Name) {
    $root = [Windows.Automation.AutomationElement]::FromHandle($Window.Handle)
    $same = New-Object Windows.Automation.PropertyCondition ([Windows.Automation.AutomationElement]::NameProperty), $Name
    foreach ($part in $root.FindAll('Descendants', $same)) {
        $way = $null
        if ($part.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern, [ref]$way)) {
            $way.Invoke()
            return $true
        }
    }
    foreach ($part in [SandboxDesktop]::Parts($Window.Handle)) {
        if ($part[2] -eq 'Button' -and $part[1] -eq $Name) { return [SandboxDesktop]::Press($Window.Handle, $part[0]) }
    }
    return $false
}

function Read-Console($Process) { return [SandboxConsole]::Read([uint32]$Process.Id, 4000) }

function Send-Line($Process, [string]$Text) { return [SandboxConsole]::Type([uint32]$Process.Id, "$Text`r") }

function Test-Running($Process) { return (-not $Process.HasExited) }

function Get-ExitCode($Process) {
    $Process.WaitForExit()
    return $Process.ExitCode
}

# What a double-click does: Explorer itself opens the file.
function Start-InExplorer([string]$Path) { Start-Process -FilePath "$env:SystemRoot\explorer.exe" -ArgumentList "`"$Path`"" }

# Install.cmd with a -Home, as a person types it in a console window, with what else a person's name is in the path of
# moved too: Windows' temporary folder, and cargo's home with rustup's programs in it.
function Start-WithHome([string]$Path, [string]$HomeDir, [string]$Temp, [string]$Cargo) {
    foreach ($folder in @($Temp, $Cargo)) { [void][IO.Directory]::CreateDirectory($folder) }
    $rust = "$env:USERPROFILE\.cargo\bin"
    if (Test-Path -LiteralPath $rust) { Copy-Item -Recurse -LiteralPath $rust -Destination "$Cargo\bin" }
    $before = $env:TEMP
    $env:TEMP = $Temp
    $env:TMP = $Temp
    $env:CARGO_HOME = $Cargo
    try {
        Start-Process -FilePath "$env:SystemRoot\System32\cmd.exe" -ArgumentList "/s /c `"`"$Path`" -Home `"$HomeDir`"`""
    } finally {
        $env:TEMP = $before
        $env:TMP = $before
        Remove-Item Env:CARGO_HOME
    }
}

# The console window that runs Install.cmd, or nothing yet. Its handle is taken now, so that the exit code can
# still be read when it has ended.
function Find-Installer {
    $found = Get-CimInstance Win32_Process -Filter "Name = 'cmd.exe'" | Where-Object { $_.CommandLine -match 'Install\.cmd' } |
        Select-Object -First 1
    if (-not $found) { return $null }
    $process = Get-Process -Id $found.ProcessId -ErrorAction SilentlyContinue
    if ($process) { $null = $process.Handle }
    return $process
}

# A program out of sight: its exit code and everything it wrote. Code is -1 when it did not start or finish.
function Invoke-Quiet([string]$Exe, [string]$ArgumentLine, [int]$Minutes = 5) {
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $Exe
    $info.Arguments = $ArgumentLine
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [Text.Encoding]::UTF8
    $info.StandardErrorEncoding = [Text.Encoding]::UTF8
    $result = New-Object PSObject -Property @{ Code = -1; Output = '' }
    try {
        $process = [Diagnostics.Process]::Start($info)
        $said = $process.StandardOutput.ReadToEndAsync()
        $faults = $process.StandardError.ReadToEndAsync()
        if ($process.WaitForExit($Minutes * 60000)) { $result.Code = $process.ExitCode } else { $process.Kill() }
        foreach ($text in @($said, $faults)) { if ($text.Wait(5000)) { $result.Output += $text.Result } }
    } catch { $result.Output += $_.Exception.Message }
    return $result
}

function Test-File([string]$Path) { return (Test-Path -LiteralPath $Path) }

# The mark a browser leaves on what it downloads, as text; '' without one.
function Get-Mark([string]$Path) {
    return [string](Get-Content -Raw -LiteralPath $Path -Stream Zone.Identifier -ErrorAction SilentlyContinue)
}

function Clear-Mark([string]$Path) { Unblock-File -LiteralPath $Path }

function Get-WebText([string]$Url) { return (Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 60).Content }

# A download that ends up as a browser's would: the file, and the mark written as a browser writes it.
function Save-WebFile([string]$Url, [string]$File) {
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $File -TimeoutSec 900
    Set-Content -LiteralPath $File -Stream Zone.Identifier -Value "[ZoneTransfer]`r`nZoneId=3`r`nHostUrl=$Url"
}

function Start-Edge([string]$Url) {
    foreach ($root in @(${env:ProgramFiles(x86)}, $env:ProgramFiles)) {
        $edge = Join-Path $root 'Microsoft\Edge\Application\msedge.exe'
        if (Test-Path -LiteralPath $edge) {
            Start-Process -FilePath $edge -ArgumentList "--no-first-run --no-default-browser-check `"$Url`""
            return $true
        }
    }
    return $false
}

function Close-Edge {
    Get-Process msedge -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } |
        ForEach-Object { [void]$_.CloseMainWindow() }
}

# The ZIPs in Downloads that are whole.
function Get-Download {
    if (Get-ChildItem -LiteralPath $Place.Downloads -Filter '*.crdownload' -ErrorAction SilentlyContinue) { return }
    Get-ChildItem -LiteralPath $Place.Downloads -Filter '*.zip' -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
}

# Explorer's own "Extract All...", from the ZIP's right-click menu. It runs in a PowerShell of its own, because its
# window needs a program that stays open.
function Start-ExtractAll([string]$Zip) {
    $env:SANDBOX_ZIP = $Zip
    $words = '$z = Get-Item -LiteralPath $env:SANDBOX_ZIP;' +
        '$i = (New-Object -ComObject Shell.Application).NameSpace($z.DirectoryName).ParseName($z.Name);' +
        '$v = $i.Verbs() | Where-Object { $_.Name.Replace([string][char]38, [string]::Empty) -like ''Extract All*'' };' +
        'if ($v) { @($v)[0].DoIt() }; Start-Sleep 900'
    # CreateNoWindow, not a hidden window: Windows would hide the wizard with it.
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = "$PSHOME\powershell.exe"
    $info.Arguments = "-NoProfile -Command `"$words`""
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    return [Diagnostics.Process]::Start($info)
}

function Stop-Mine($Process) { if ($Process -and -not $Process.HasExited) { $Process.Kill() } }

# Explorer's copy out of a ZIP, with no window: the way when "Extract All" cannot be driven.
function Copy-OutOfZip([string]$Zip, [string]$Folder) {
    [void][IO.Directory]::CreateDirectory($Folder)
    $shell = New-Object -ComObject Shell.Application
    $shell.NameSpace($Folder).CopyHere($shell.NameSpace($Zip).Items(), 4 + 16 + 1024)
}

function Find-Below([string]$Folder, [string]$Name) {
    return (Get-ChildItem -LiteralPath $Folder -Recurse -Filter $Name -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
}

function Get-FileCount([string]$Folder) {
    return @(Get-ChildItem -LiteralPath $Folder -Recurse -File -Force -ErrorAction SilentlyContinue).Count
}

function Get-MarkCount([string]$Folder) {
    return @(Get-ChildItem -LiteralPath $Folder -Recurse -File -Force -ErrorAction SilentlyContinue |
            Where-Object { Get-Mark $_.FullName }).Count
}

function Get-FolderMB([string]$Folder) {
    if (-not (Test-Path -LiteralPath $Folder)) { return $null }
    $sum = (Get-ChildItem -LiteralPath $Folder -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    return [Math]::Round($sum / 1MB, 1)
}

function Copy-Folder([string]$From, [string]$To) {
    [void][IO.Directory]::CreateDirectory((Split-Path $To))
    Copy-Item -LiteralPath $From -Destination $To -Recurse -Force
}

function Remove-Folder([string]$Folder) {
    if (Test-Path -LiteralPath $Folder) { Remove-Item -LiteralPath $Folder -Recurse -Force }
}

# Names and sizes below a folder, for what is left behind.
function Get-Listing([string]$Folder, [int]$Depth) {
    if (-not (Test-Path -LiteralPath $Folder)) { return "$Folder  (not there)" }
    "$Folder"
    Get-ChildItem -LiteralPath $Folder -Recurse -Depth $Depth -Force -ErrorAction SilentlyContinue |
        ForEach-Object { '  {0}  {1}' -f $_.FullName, $(if ($_.PSIsContainer) { 'folder' } else { "$($_.Length) bytes" }) }
}

function Get-Setting([string]$Key, [string]$Name) {
    return (Get-ItemProperty -Path $Key -Name $Name -ErrorAction SilentlyContinue).$Name
}

function Set-Setting([string]$Key, [string]$Name, [int]$Value) { Set-ItemProperty -Path $Key -Name $Name -Value $Value }

function Test-Elevated {
    $me = New-Object Security.Principal.WindowsPrincipal ([Security.Principal.WindowsIdentity]::GetCurrent())
    return $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# The python.exe of the newest registered Python, as the installer looks for it; '' without one.
function Find-RegisteredPython {
    $found = @()
    foreach ($hive in @('HKCU:', 'HKLM:')) {
        foreach ($key in @(Get-ChildItem "$hive\Software\Python\PythonCore" -ErrorAction SilentlyContinue)) {
            $exe = Get-Setting "$($key.PSPath)\InstallPath" 'ExecutablePath'
            if ($exe -and (Test-Path -LiteralPath $exe)) { $found += $exe }
        }
    }
    if ($found) { return $found[-1] }
    return ''
}

function Set-Network([bool]$On) {
    if ($On) { Get-NetAdapter | Enable-NetAdapter -Confirm:$false } else { Get-NetAdapter | Disable-NetAdapter -Confirm:$false }
}

# -------------------------------------------------------------------------------------------------------------

if ($Dry) { . (Join-Path $PSScriptRoot 'fakes.ps1') }

# --- What it writes ------------------------------------------------------------------------------------------

function Write-Text([string]$Name, [string]$Text) {
    [IO.File]::WriteAllText((Join-Path $Out $Name), $Text, (New-Object Text.UTF8Encoding $false))
}

# One line of steps.jsonl: what was done, when, and what came of it.
function Add-Event([string]$Name, $Fields) {
    $one = [ordered]@{ at = (Get-Now).ToString('HH:mm:ss'); name = $Name }
    foreach ($key in $Fields.Keys) { $one[$key] = $Fields[$key] }
    $script:Events += , $one
    [IO.File]::AppendAllText((Join-Path $Out 'steps.jsonl'), (ConvertTo-Json $one -Compress -Depth 6) + "`n")
}

function Save-Picture([string]$Name) {
    $script:Pictures++
    $file = '{0:00}-{1}.png' -f $script:Pictures, ($Name -replace '[^\w.-]', '-')
    try {
        Save-Screen (Join-Path $Out $file)
        return $file
    } catch { return "none: $($_.Exception.Message)" }
}

function Get-Seconds($From) { return [Math]::Round(((Get-Now) - $From).TotalSeconds) }

# Runs a block, writes its time and what it returned under `note`, and returns it.
function Invoke-Step([string]$Name, [scriptblock]$Do, [switch]$Must) {
    $start = Get-Now
    try {
        $gave = & $Do
        Add-Event $Name ([ordered]@{ ok = $true; seconds = (Get-Seconds $start); note = $gave })
        return $gave
    } catch {
        Add-Event $Name ([ordered]@{ ok = $false; seconds = (Get-Seconds $start); note = $_.Exception.Message; picture = (Save-Picture "$Name-failed") })
        if ($Must) { throw "${Name}: $($_.Exception.Message)" }
    }
}

# A command out of sight, its whole output in a file of its own.
function Invoke-Line([string]$Name, [string]$Exe, [string]$ArgumentLine, [int]$Minutes = 5) {
    $start = Get-Now
    $ran = Invoke-Quiet $Exe $ArgumentLine $Minutes
    Write-Text "$Name.txt" "$Exe $ArgumentLine`r`nexit code $($ran.Code)`r`n`r`n$($ran.Output)"
    $lines = @($ran.Output -split '\r?\n' | Where-Object { $_.Trim() })
    $tail = ''
    if ($lines) { $tail = $lines[-1].Trim() }
    Add-Event $Name ([ordered]@{ seconds = (Get-Seconds $start); exit = (Format-Code $ran.Code); note = $tail })
    return $ran
}

function Format-Code([int]$Code) {
    if ($Code -lt 0) { return ('0x{0:X8}' -f $Code) }
    return "$Code"
}

function Wait-For([double]$Seconds, [scriptblock]$Until) {
    $start = Get-Now
    while ((Get-Seconds $start) -lt $Seconds) {
        $gave = & $Until
        if ($gave) { return $gave }
        Step-Window
        Wait-Moment 1
    }
}

# --- Windows' own prompts ------------------------------------------------------------------------------------

# Looks at every window once: a prompt of runs.json is pictured and answered, and any other new dialog is
# pictured, with its words, so that nothing Windows shows goes unseen.
function Step-Window {
    foreach ($window in @(Get-TopWindow)) {
        $prompt = $null
        foreach ($one in $Table.prompts) {
            if (($one.title -and $window.Title -match $one.title) -or ($one.process -and $window.Process -match $one.process)) {
                $prompt = $one
                break
            }
        }
        $key = "$($window.Process)|$($window.Class)|$($window.Title)|$($window.Handle)"
        if ($script:KnownWindows[$key]) { continue }
        $script:KnownWindows[$key] = $true
        if (-not $prompt -and $window.Class -ne '#32770') {
            if ($window.Title) { Add-Event 'window' ([ordered]@{ note = "$($window.Process): $($window.Title)" }) }
            continue
        }
        Wait-Moment 1
        $words = @()
        try { $words = @(Get-WindowWord $window) } catch { $words = @("its words could not be read: $($_.Exception.Message)") }
        $name = 'dialog'
        if ($prompt) { $name = "prompt-$($prompt.id)" }
        $entry = [ordered]@{ note = "$($window.Process): $($window.Title)"; words = $words; picture = (Save-Picture $name) }
        if ($prompt) {
            $entry.pressed = @()
            foreach ($button in $prompt.press) {
                $done = $false
                for ($turn = 0; -not $done -and $turn -lt 5; $turn++) {
                    try { $done = Push-Button $window $button } catch { $entry.fault = $_.Exception.Message }
                    if (-not $done) { Wait-Moment 1 }
                }
                if ($done) { $entry.pressed += $button } else { $entry.missing = $button }
                Wait-Moment 1
                if ($done -and $button -ne $prompt.press[-1]) { $entry.next = (Save-Picture "$name-next") }
            }
        }
        Add-Event $name $entry
    }
}

# --- The installer's window ----------------------------------------------------------------------------------

# Which question the text ends with, if any: of those whose ending fits, the one whose words come last.
function Find-Question([string]$Text) {
    $best = $null
    $at = -1
    $tail = $Text
    if ($tail.Length -gt 4000) { $tail = $tail.Substring($tail.Length - 4000) }
    foreach ($question in $Table.questions) {
        if ($tail -notmatch "(?:$($question.ends)) *\z") { continue }
        $says = [regex]::Matches($tail, ($question.says -replace ' ', '\s+'))
        if ($says.Count -and $says[$says.Count - 1].Index -gt $at) {
            $best = $question
            $at = $says[$says.Count - 1].Index
        }
    }
    return $best
}

# What to type: this opening's own answer (one of a list, in turn, the last one again and again), else the
# question's usual one.
function Get-Answer($Question, $Answers, $Given) {
    $id = $Question.id
    $turn = [int]$Given[$id]
    $Given[$id] = $turn + 1
    $mine = $null
    if ($Answers -and $Answers.PSObject.Properties[$id]) { $mine = @($Answers.$id) }
    if ($null -eq $mine) { $mine = @($Question.usual) }
    return ([string]$mine[[Math]::Min($turn, $mine.Count - 1)]).Replace('{game}', $script:Game)
}

# Opens the installer, answers it until its window is gone, and writes down each question, step and time.
function Invoke-Installer([string]$Name, [scriptblock]$Open) {
    $start = Get-Now
    $answers = $Run.answers.$Name
    & $Open
    $process = Wait-For 120 { Find-Installer }
    if (-not $process) { throw "$Name did not open: no window runs Install.cmd after two minutes" }
    $given = @{}
    $steps = @()
    $seen = @{}
    $text = ''
    $changed = Get-Now
    $sentFor = $null
    $sent = 0
    while (Test-Running $process) {
        Step-Window
        $read = Read-Console $process
        if ($null -eq $read) {
            Wait-Moment 1
            continue
        }
        if ($read -cne $text) {
            $text = $read
            $changed = Get-Now
            foreach ($line in [regex]::Matches($text, '(?m)^\[(\d+)/(\d+)\] (.+?)\r?$')) {
                if (-not $seen[$line.Value]) {
                    $seen[$line.Value] = $true
                    $steps += New-Object PSObject -Property @{ Text = $line.Value.Trim(); At = (Get-Now) }
                }
            }
        } elseif ($question = Find-Question $text) {
            if ($text -cne $sentFor -or ((Get-Seconds $changed) -gt 20 * $sent -and $sent -lt 4)) {
                if ($text -cne $sentFor) { $sent = 0 }
                if ($sent) { $given[$question.id]-- }    # typed again: the keys did not arrive
                $answer = Get-Answer $question $answers $given
                $picture = Save-Picture "$Name-$($question.id)"
                $typed = Send-Line $process $answer
                Add-Event "$Name question" ([ordered]@{ note = $question.id; typed = $answer; ok = [bool]$typed; picture = $picture })
                $sentFor = $text
                $sent++
            }
        } elseif ((Get-Seconds $changed) -gt 60 * $Table.quiet_minutes) {
            Write-Text "$Name.txt" $text
            Add-Event $Name ([ordered]@{ ok = $false; seconds = (Get-Seconds $start); note = "nothing new for $($Table.quiet_minutes) minutes"; picture = (Save-Picture "$Name-stuck") })
            throw "$Name stood still"
        }
        Wait-Moment 1
    }
    $end = Get-Now
    $code = Get-ExitCode $process
    Write-Text "$Name.txt" $text
    $script:Consoles[$Name] = $text
    $script:Exits[$Name] = $code
    for ($n = 0; $n -lt $steps.Count; $n++) {
        $next = $end
        if ($n + 1 -lt $steps.Count) { $next = $steps[$n + 1].At }
        Add-Event "$Name step" ([ordered]@{ note = $steps[$n].Text; seconds = [Math]::Round(($next - $steps[$n].At).TotalSeconds) })
    }
    Add-Event $Name ([ordered]@{ ok = $true; exit = (Format-Code $code); seconds = (Get-Seconds $start); note = 'the window is gone' })
}

# --- The parts of a run --------------------------------------------------------------------------------------

function Save-Start {
    $system = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'
    $windows = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $script:Uac = Get-Setting $system 'ConsentPromptBehaviorAdmin'
    $script:UacOn = (Get-Setting $system 'EnableLUA') -ne 0
    Add-Event 'this Windows' ([ordered]@{
            build              = "$(Get-Setting $windows 'DisplayVersion'), $(Get-Setting $windows 'CurrentBuild').$(Get-Setting $windows 'UBR')"
            powershell         = [string]$PSVersionTable.PSVersion
            elevated           = (Test-Elevated)
            uac_on             = $script:UacOn
            uac_admin          = $script:Uac
            uac_secure_desktop = (Get-Setting $system 'PromptOnSecureDesktop')
            smart_app_control  = (Get-Setting 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' 'VerifiedAndReputablePolicyState')
            smartscreen        = (Get-Setting 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer' 'SmartScreenEnabled')
            winget             = (Invoke-Quiet 'winget.exe' '--version').Output.Trim()
            python             = (Find-RegisteredPython)
            picture            = (Save-Picture 'start')
        })
    [void](Invoke-Line 'execution-policy' "$PSHOME\powershell.exe" '-NoProfile -Command "Get-ExecutionPolicy -List | Out-String"')
}

# The first of the folders that can be written: Program Files wants an administrator.
function Install-Game([string[]]$Folders) {
    Invoke-Step 'the invented game folder' {
        foreach ($one in $Folders) {
            try {
                Copy-Folder (Join-Path $In 'live') $one
                $script:Game = $one
                return $one
            } catch { $why = $_.Exception.Message }
        }
        throw $why
    } -Must
}

# The ZIP, through Edge; when that brings nothing in three minutes, a download with the same mark written on it.
function Get-RepoZip {
    Invoke-Step 'the ZIP' {
        $way = 'Edge'
        $zip = $null
        if (Start-Edge $Plan.url) { $zip = Wait-For 180 { Get-Download } }
        [void](Save-Picture 'download')
        if (-not $zip) {
            $way = 'not Edge: a plain download, and the mark written as a browser writes it'
            $zip = Join-Path $Place.Downloads $Plan.zip
            Save-WebFile $Plan.url $zip
        }
        Close-Edge
        $script:Zip = @($zip)[0]
        $mark = (Get-Mark $script:Zip) -replace '\s+', ' '
        "$script:Zip; by $way; its mark: $mark"
    } -Must
}

function Expand-RepoZip {
    Invoke-Step 'Extract All' {
        $folder = $script:Zip -replace '\.zip$', ''
        $way = "Explorer's Extract All"
        $helper = Start-ExtractAll $script:Zip
        $wizard = Wait-For 30 { Get-TopWindow | Where-Object { $_.Title -match $Table.extract.title } | Select-Object -First 1 }
        if ($wizard) {
            [void](Save-Picture 'extract-all')
            if ((Push-Button $wizard $Table.extract.press) -and (Wait-For 20 { Test-File $folder })) { [void](Wait-For 300 { Test-Whole $folder }) }
        }
        Stop-Mine $helper
        if (-not (Find-Below $folder 'Install.cmd')) {
            $way = "not Extract All, which could not be driven: Explorer's copy out of the ZIP"
            Copy-OutOfZip $script:Zip $folder
            [void](Wait-For 300 { Test-Whole $folder })
        }
        $script:Install = Find-Below $folder 'Install.cmd'
        if (-not $script:Install) { throw 'there is no Install.cmd in what was extracted' }
        $source = Split-Path $script:Install
        $files = Get-FileCount $source
        $version = Find-Below (Join-Path $source 'tools\scinstall') 'VERSION'
        if ($version) { $version = (Get-Content -Raw -LiteralPath $version).Trim() }
        "$way; $files files, $(Get-MarkCount $source) of them marked; Install.cmd marked: $([bool](Get-Mark $script:Install)); VERSION: $version"
    } -Must
}

# Whole when Install.cmd is there and the count of files stood still for five seconds.
function Test-Whole([string]$Folder) {
    if (-not (Find-Below $Folder 'Install.cmd')) { return $false }
    $files = Get-FileCount $Folder
    Wait-Moment 5
    return ((Get-FileCount $Folder) -eq $files)
}

# winget from its own release page, as packages: Windows Sandbox has none. The way Microsoft documents for the Sandbox
# (learn.microsoft.com/windows/package-manager/winget, Repair-WinGetPackageManager) asks GitHub's API, which answers
# one address only so many times an hour: it refused after about ten runs (Dec 28, 2026).
function Add-Winget {
    Invoke-Step 'winget, as packages' {
        $from = 'https://github.com/microsoft/winget-cli/releases/latest/download'
        $to = 'C:\winget-packages'
        $bundle = 'Microsoft.DesktopAppInstaller_8wekyb3d8bbwe.msixbundle'
        $needs = 'DesktopAppInstaller_Dependencies.zip'
        $add = "Add-AppxPackage -Path $to\$bundle -DependencyPath (Get-ChildItem $to\x64\*.*x).FullName -ErrorAction Stop"
        foreach ($one in @(
            @('curl.exe', "-sSfL --retry 3 --create-dirs -o $to\$bundle $from/$bundle"),
            @('curl.exe', "-sSfL --retry 3 --create-dirs -o $to\$needs $from/$needs"),
            @('tar.exe', "-xf $to\$needs -C $to"),
            @('WindowsPowerShell\v1.0\powershell.exe', "-NoProfile -ExecutionPolicy Bypass -Command `"$add`""))) {
            $ran = Invoke-Quiet "$env:SystemRoot\System32\$($one[0])" $one[1] 10
            if ($ran.Code -ne 0) { throw "$($one[0]) $($one[1]) ended with $($ran.Code): $($ran.Output)" }
        }
        $said = (Invoke-Quiet "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe" '--version').Output.Trim()
        if ($said -notmatch '^v\d') { throw "winget does not answer: $said" }
        $said
    } -Must
}

# Nobody can click a UAC question here, and its desktop cannot be pictured. So this throwaway Windows is told to say
# yes by itself. The installer never does this; the event says that it was done.
# Python's installer had not ended after ten minutes in the Sandbox (Dec 28, 2026; a minute or two on a PC). Smart App
# Control, in evaluation there, looks at every file an installer unpacks; one report of the same, and of this way out:
# qiita.com/DaisukeDaisuke/items/57321866addab567d035. Run a keeps the Windows as it is.
function Set-QuickInstall {
    Invoke-Step 'Smart App Control off, in this throwaway Windows only' {
        Set-Setting 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' 'VerifiedAndReputablePolicyState' 0
        $ran = Invoke-Quiet "$env:SystemRoot\System32\CiTool.exe" '--refresh -json' 2
        "CiTool ended with $($ran.Code)"
    }
}

function Set-ConsentByItself {
    Invoke-Step 'UAC, in this throwaway Windows only' {
        if (-not $script:UacOn) { return 'off from the start: no question comes' }
        if ($script:Uac -eq 0) { return 'says yes by itself from the start: no question comes' }
        Set-Setting 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' 'ConsentPromptBehaviorAdmin' 0
        "changed from $script:Uac to 0, so that it says yes by itself: a person would have to click Yes"
    }
}

# The way the installer's own sentence names when there is no winget: python.org's 64-bit installer, as it comes.
function Install-PythonByHand {
    Invoke-Step 'Python from python.org, by hand' {
        $page = Get-WebText 'https://www.python.org/downloads/windows/'
        $all = [regex]::Matches($page, 'https://www\.python\.org/ftp/python/(\d+\.\d+\.\d+)/python-\1-amd64\.exe')
        $newest = $all | Sort-Object { [version]$_.Groups[1].Value } | Select-Object -Last 1
        if (-not $newest) { throw 'the page names no 64-bit installer' }
        $file = Join-Path $Place.Downloads (Split-Path $newest.Value -Leaf)
        Save-WebFile $newest.Value $file
        $ran = Invoke-Quiet $file '/passive' 15
        "$($newest.Groups[1].Value), exit code $($ran.Code), at $(Find-RegisteredPython)"
    } -Must
}

# What is on this PC now: the parts' own words, the sizes, and what Python's installer did.
function Save-After([string]$Name) {
    $python = Find-RegisteredPython
    $program = Get-Home
    if ($python -and $program) {
        [void](Invoke-Line "$Name-bridge" $python "-X utf8 `"$program\tools\scsdk.py`" check")
        [void](Invoke-Line "$Name-dashboard" $python "-X utf8 `"$program\dashboard\scdash.py`" status")
        [void](Invoke-Line "$Name-guide" $python "-X utf8 `"$program\tools\guide.py`" check")
    }
    [void](Invoke-Line "$Name-task" 'schtasks.exe' '/Query /TN "SC Dashboard" /V /FO LIST')
    Add-Event "$Name sizes in MB" (Get-Size $program)
    if ($python) {
        $folder = Split-Path $python
        Add-Event "$Name Python" ([ordered]@{
                note       = $python
                pythonw    = (Test-File "$folder\pythonw.exe")
                tests      = (Test-File "$folder\Lib\test")
                launcher   = (Test-File "$env:SystemRoot\py.exe")
                on_path    = ([string](Get-Setting 'HKCU:\Environment' 'Path') -like "*$folder*")
                for_a_user = ($python -like "$env:USERPROFILE*")
            })
    }
    Add-Event "$Name on the screen" ([ordered]@{ picture = (Save-Picture "$Name-screen") })
}

function Get-Size($Program) {
    $sizes = [ordered]@{}
    $folders = [ordered]@{
        rustup      = "$env:USERPROFILE\.rustup"
        cargo       = "$env:USERPROFILE\.cargo"
        build_tools = "${env:ProgramFiles(x86)}\Microsoft Visual Studio"
        windows_kit = "${env:ProgramFiles(x86)}\Windows Kits\10"
        vs_packages = "$env:ProgramData\Microsoft\VisualStudio\Packages"
        cargo_build = "$env:TEMP\scsdk-bridge-target"
        python      = "$env:LOCALAPPDATA\Programs\Python"
        winget      = "$env:LOCALAPPDATA\Microsoft\WinGet"
    }
    if ($Program) { $folders.program = $Program }
    foreach ($name in $folders.Keys) {
        $size = Get-FolderMB $folders[$name]
        if ($null -ne $size) { $sizes[$name] = $size }
    }
    return $sizes
}

# Where the installer says it put the program.
function Get-Home {
    $file = Join-Path $Place.Setup 'state.json'
    if (-not (Test-File $file)) { return '' }
    return [string](Get-Content -Raw -Encoding UTF8 -LiteralPath $file | ConvertFrom-Json).home
}

function Save-Listing([string]$Of, [string]$Program) {
    Invoke-Step "$Of listing" {
        $lines = @()
        foreach ($folder in @($Program, $Place.Setup, $Place.StartMenu, $Place.Desktop, "$env:LOCALAPPDATA\scdash", $script:Game)) {
            if ($folder) { $lines += Get-Listing $folder 6 }
        }
        foreach ($folder in @($env:LOCALAPPDATA, "$env:LOCALAPPDATA\Programs", $env:TEMP, $env:ProgramData)) { $lines += Get-Listing $folder 0 }
        $lines += "SCDASH_LIVE: $(Get-Setting 'HKCU:\Environment' 'SCDASH_LIVE')"
        Write-Text "$Of-listing.txt" ($lines -join "`r`n")
        "$($lines.Count) lines in $Of-listing.txt; the program: $(Get-FileCount $Program) files; SCDASH_LIVE: '$(Get-Setting 'HKCU:\Environment' 'SCDASH_LIVE')'"
    }
}

# The installer's own logs and its record, copied out.
function Save-Log {
    Invoke-Step "the installer's logs" {
        if (-not (Test-File $Place.Setup)) { return 'none' }
        Remove-Folder (Join-Path $Out 'setup')
        Copy-Folder $Place.Setup (Join-Path $Out 'setup')
        'in setup\'
    }
}

function Open-Double { Start-InExplorer $script:Install }

function Open-StartMenu { Start-InExplorer (Join-Path $Place.StartMenu 'Setup.lnk') }

# --- The runs ------------------------------------------------------------------------------------------------

# a: the clean Windows as it is. No winget and no Python, so the installer has to say so and stop.
function Invoke-RunA {
    Install-Game $Place.UsualGame, $Place.TypedGame
    Get-RepoZip
    Expand-RepoZip
    Invoke-Installer 'a1' { Open-Double }
}

# b: with winget, the parts 2 and 3 and the bridge, every tool from nothing. Then removed, and built again under a
# folder with a space, an "&" and a letter that is not English, with the temporary folder and cargo's home there too.
function Invoke-RunB {
    Install-Game $Place.UsualGame, $Place.TypedGame
    Set-QuickInstall
    Add-Winget
    Set-ConsentByItself
    Get-RepoZip
    Expand-RepoZip
    Invoke-Installer 'b1' { Open-Double }
    Save-After 'b1'
    $program = Get-Home
    Invoke-Installer 'b2' { Open-StartMenu }
    Save-Listing 'b2' $program
    Invoke-Installer 'b3' { Start-WithHome $script:Install "$Odd\SC MOZA" "$Odd\Temp" "$Odd\cargo" }
    Save-After 'b3'
}

# c: the ZIP unblocked first, Python installed by hand, the dashboard alone; then Check, Repair and Remove.
function Invoke-RunC {
    Install-Game $Place.TypedGame
    Set-QuickInstall
    Get-RepoZip
    Invoke-Step 'the ZIP unblocked' { Clear-Mark $script:Zip; "its mark now: '$(Get-Mark $script:Zip)'" } -Must
    Expand-RepoZip
    Install-PythonByHand
    Invoke-Installer 'c1' { Open-Double }
    Save-After 'c1'
    $program = Get-Home
    Save-Listing 'c1' $program
    Invoke-Installer 'c2' { Open-StartMenu }
    Invoke-Installer 'c3' { Open-StartMenu }
    Save-After 'c3'
    Invoke-Installer 'c4' { Open-StartMenu }
    Save-Listing 'c4' $program
}

# d: what T1201 left to try. Microsoft's build tools without their C++ parts; a No to the UAC question; and the words
# of winget, pip and cargo with no internet.
function Invoke-RunD {
    $id = 'install --id Microsoft.VisualStudio.BuildTools --exact --source winget --accept-source-agreements --accept-package-agreements'
    $winget = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\winget.exe'
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    $parts = '--add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.26100'
    $look = '-products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationVersion'
    Install-Game $Place.UsualGame, $Place.TypedGame
    Set-QuickInstall
    Add-Winget
    if ($script:UacOn -and $script:Uac -ne 0) {
        # Nobody answers, and Windows takes that for a No after two minutes.
        Invoke-Step 'a No to the UAC question' {
            $file = Join-Path $Place.Downloads 'ask.cmd'
            $code = Join-Path $Place.Downloads 'ask.txt'
            [IO.File]::WriteAllText($file, "@`"$winget`" $id --override `"--passive --wait --norestart`"`r`n@echo %errorlevel%> `"$code`"`r`n")
            Start-InExplorer $file
            if (-not (Wait-For 900 { Test-File $code })) { throw 'it did not end in 15 minutes' }
            "winget ended with $(Format-Code ([int](Get-Content -Raw -LiteralPath $code).Trim()))"
        }
    } else { Add-Event 'a No to the UAC question' ([ordered]@{ note = 'cannot be tried: this Windows asks no such question' }) }
    Set-ConsentByItself
    [void](Invoke-Line 'd-bare-build-tools' $winget "$id --override `"--passive --wait --norestart`"" 60)
    [void](Invoke-Line 'd-cpp-before' $vswhere $look)
    Get-RepoZip
    Expand-RepoZip
    Invoke-Installer 'd1' { Open-Double }
    $after = Invoke-Line 'd-cpp-after' $vswhere $look
    if (-not $after.Output.Trim()) {
        $at = (Invoke-Quiet $vswhere '-products * -property installationPath').Output.Trim()
        [void](Invoke-Line 'd-modify' "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\setup.exe" "modify --installPath `"$at`" $parts --passive --norestart" 60)
        [void](Invoke-Line 'd-cpp-modified' $vswhere $look)
    }
    Save-After 'd1'
    $python = Find-RegisteredPython
    $program = Get-Home
    Remove-Folder "$env:USERPROFILE\.cargo\registry"
    Remove-Folder "$env:TEMP\scsdk-bridge-target"
    Invoke-Step 'no internet from here' { Set-Network $false }
    [void](Invoke-Line 'd-offline-winget' $winget 'install --id Google.Protobuf --exact --source winget --accept-source-agreements --accept-package-agreements --force' 10)
    if ($python) {
        [void](Invoke-Line 'd-offline-pip' $python '-m pip install zstandard' 10)
        if ($program) { [void](Invoke-Line 'd-offline-build' $python "-X utf8 `"$program\tools\scsdk.py`" build --progress" 20) }
    }
    Invoke-Step 'the internet back' { Set-Network $true }
}

# What has to hold at the end, from runs.json: words an opening of the installer showed, and its exit code.
function Get-Verdict {
    foreach ($check in $Run.expect) {
        $ok = $false
        if ($script:Consoles.ContainsKey($check.in)) {
            $shown = $script:Consoles[$check.in] -replace '\s+', ' '
            $ok = $true
            if ($check.has) { $ok = $shown -match $check.has }
            if ($check.hasnot) { $ok = $shown -notmatch $check.hasnot }
            if ($null -ne $check.exit) { $ok = $ok -and ($script:Exits[$check.in] -eq $check.exit) }
        }
        [ordered]@{ ok = [bool]$ok; in = $check.in; what = $check.what }
    }
}

# --- Start ---------------------------------------------------------------------------------------------------

$began = Get-Now
$fault = ''
try {
    Initialize-Outside
    Save-Start
    & "Invoke-Run$($Plan.run)"
} catch {
    $fault = "$($_.Exception.Message) (line $($_.InvocationInfo.ScriptLineNumber))"
    Add-Event 'the run broke off' ([ordered]@{ ok = $false; note = $fault; picture = (Save-Picture 'broke-off') })
}
Save-Log
$verdict = @(Get-Verdict)
$good = -not $fault -and -not @($verdict | Where-Object { -not $_.ok }).Count
$done = [ordered]@{ run = $Plan.run; ok = $good; fault = $fault; minutes = [Math]::Round(((Get-Now) - $began).TotalMinutes, 1); checks = $verdict }
Write-Text 'done.json' (ConvertTo-Json $done -Depth 6)
exit ([int](-not $good))
