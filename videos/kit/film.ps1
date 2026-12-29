# Films a storyboard inside Windows Sandbox, the throwaway clean Windows: it moves the mouse, clicks and types as a
# person does, records the screen with ffmpeg, and writes down what was where and when, so that make.py can zoom,
# draw the pointer and fit the pictures to the words. film.py starts it there.
#
# It refuses to run anywhere but in the Sandbox.
#
# For whoever edits this file:
# - Windows PowerShell 5.1 runs it: no newer syntax, plain ASCII only.
# - What it shares with the installer's own runs (reading and typing into the installer's window, its questions,
#   winget, the invented game folder) is not written here again: it takes the functions of drive.ps1, next to it.
# - A storyboard's `do = "open-page"` calls Do-OpenPage with the step's `with`. A new action is a new function here.

[CmdletBinding()]
param([string]$In = 'C:\SandboxIn', [string]$Out = 'C:\SandboxOut', [string]$Tools = 'C:\SandboxTools')

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
if ($env:USERNAME -ne 'WDAGUtilityAccount') {
    [Console]::Error.WriteLine('This runs only inside Windows Sandbox. See README.md. Nothing was changed.')
    exit 2
}

# drive.ps1's functions, without running it.
$tree = [Management.Automation.Language.Parser]::ParseFile((Join-Path $In 'drive.ps1'), [ref]$null, [ref]$null)
foreach ($one in $tree.FindAll({ param($n) $n -is [Management.Automation.Language.FunctionDefinitionAst] }, $false)) {
    . ([scriptblock]::Create($one.Extent.Text))
}
$script:Pictures = 0
$script:Events = @()
$script:KnownWindows = @{}
$Plan = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $In 'film.json') | ConvertFrom-Json
$Table = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $In 'runs.json') | ConvertFrom-Json
$Run = $null
$Place = @{
    Downloads = Join-Path $env:USERPROFILE 'Downloads'
    UsualGame = 'C:\Program Files\Roberts Space Industries\StarCitizen\LIVE'
    TypedGame = 'C:\Games\StarCitizen\LIVE'
    Setup     = Join-Path $env:LOCALAPPDATA 'starcitizen-moza-hotas\setup'
}

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

// The mouse and the keyboard as the person's own, the rectangle of a window, and how large Windows draws.
public static class Film {
    [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)] struct Mouse { public int X, Y; public uint Data, Flags, Time; public IntPtr More; }
    [StructLayout(LayoutKind.Sequential)] struct Input { public uint Kind; public Mouse Mouse; }
    [DllImport("user32.dll")] static extern uint SendInput(uint count, Input[] what, int size);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr how);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindowW(string kind, string title);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr window, int how);
    [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr w, int x, int y, int width, int height, bool draw);
    [StructLayout(LayoutKind.Sequential)] struct Screen { public short Wide, High, X, Y; public ushort Color; public short Left, Top, Right, Bottom, MostX, MostY; }
    [DllImport("kernel32.dll")] static extern bool FreeConsole();
    [DllImport("kernel32.dll")] static extern bool AttachConsole(uint id);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr CreateFileW(string name, uint access, uint share, IntPtr a, uint how, uint flags, IntPtr t);
    [DllImport("kernel32.dll")] static extern bool GetConsoleScreenBufferInfo(IntPtr screen, out Screen info);
    // The line of a console window its cursor is in, counted from the window's top; -1 when it cannot be read.
    public static int Row(uint id) {
        FreeConsole();
        if (!AttachConsole(id)) return -1;
        IntPtr screen = CreateFileW("CONOUT$", 0xC0000000, 3, IntPtr.Zero, 3, 0, IntPtr.Zero);
        Screen info;
        bool good = GetConsoleScreenBufferInfo(screen, out info);
        CloseHandle(screen);
        FreeConsole();
        return good ? info.Y - info.Top : -1;
    }
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out Rect rect);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr window, int what, out Rect rect, int size);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern bool SystemParametersInfoW(uint what, uint n, string text, uint how);
    [DllImport("user32.dll")] static extern bool SetSysColors(int count, int[] which, uint[] colors);
    [DllImport("user32.dll")] static extern void keybd_event(byte key, byte scan, uint flags, IntPtr more);

    static void Send(uint flags, uint data) {
        Input[] one = new Input[1];
        one[0].Mouse.Flags = flags;
        one[0].Mouse.Data = data;
        SendInput(1, one, Marshal.SizeOf(typeof(Input)));
    }
    public static void Down(bool right) { Send(right ? 8u : 2u, 0); }
    public static void Up(bool right) { Send(right ? 16u : 4u, 0); }
    public static void Wheel(int notches) { Send(0x800, unchecked((uint)(notches * 120))); }
    public static void Nudge() { Send(1, 0); }
    public static void Key(byte key) { keybd_event(key, 0, 0, IntPtr.Zero); keybd_event(key, 0, 2, IntPtr.Zero); }

    // What is seen of a window, without the invisible border Windows adds to it.
    public static int[] Where(IntPtr window) {
        Rect r;
        if (DwmGetWindowAttribute(window, 9, out r, 16) != 0) return null;
        return new int[] { r.Left, r.Top, r.Right - r.Left, r.Bottom - r.Top };
    }
    public static int[] Box(IntPtr part) {
        Rect r;
        GetWindowRect(part, out r);
        return new int[] { r.Left, r.Top, r.Right - r.Left, r.Bottom - r.Top };
    }
    public static void PlainDesktop() {
        SystemParametersInfoW(20, 0, "", 3);
        SetSysColors(1, new int[] { 1 }, new uint[] { 0x3A2A1E });
    }
}
'@
[void][Film]::SetProcessDpiAwarenessContext([IntPtr](-4))
Initialize-Outside

# --- What it writes for make.py --------------------------------------------------------------------------------------

$script:Lines = New-Object Text.StringBuilder
$epoch = New-Object DateTime 1970, 1, 1, 0, 0, 0, ([DateTimeKind]::Utc)
function Get-Clock { return [Math]::Round(([DateTime]::UtcNow - $epoch).TotalSeconds, 3) }

function Add-Mark([string]$Kind, $Fields = @{}) {
    $one = [ordered]@{ t = (Get-Clock); kind = $Kind }
    foreach ($key in $Fields.Keys) { $one[$key] = $Fields[$key] }
    [void]$script:Lines.AppendLine((ConvertTo-Json $one -Compress -Depth 4))
}

function Save-Marks {
    [IO.File]::AppendAllText((Join-Path $Out 'marks.jsonl'), $script:Lines.ToString())
    [void]$script:Lines.Clear()
}

# The window in front and where it is, each time that changes: what the view "window" follows.
$script:Front = ''
$script:Row = -1
$script:Installer = $null
function Add-Front {
    if ($script:Installer -and -not $script:Installer.HasExited) {
        $row = [Film]::Row([uint32]$script:Installer.Id)
        if ($row -ge 0 -and $row -ne $script:Row) { $script:Row = $row; Add-Mark 'row' @{ row = $row } }
    }
    $handle = [Film]::GetForegroundWindow()
    $window = [SandboxDesktop]::Windows() | Where-Object { $_[0] -eq $handle } | Select-Object -First 1
    if (-not $window -or -not $window[1] -or $window[1] -match '^(PopupHost|Program Manager|Start|Search|System tray.*|\d+% complete)$') { return }
    $box = [Film]::Where($handle)
    if (-not $box -or $box[2] -lt 300 -or $box[3] -lt 120) { return }
    $now = "$($window[1])|$($box -join ',')"
    if ($now -eq $script:Front) { return }
    $script:Front = $now
    Add-Mark 'front' @{ title = $window[1]; rect = $box }
}

# --- A person's hands ------------------------------------------------------------------------------------------------

$script:At = @(400, 500)

# The mouse on its way: slow at both ends, longer for a longer way, in a slight arc.
function Move-Mouse([double]$X, [double]$Y, [double]$Seconds = 0) {
    $fromX, $fromY = $script:At
    $far = [Math]::Sqrt(($X - $fromX) * ($X - $fromX) + ($Y - $fromY) * ($Y - $fromY))
    if (-not $Seconds) { $Seconds = [Math]::Min(1.4, 0.45 + $far / 1400) }
    $watch = [Diagnostics.Stopwatch]::StartNew()
    $bend = [Math]::Min(40, $far / 12)
    while ($true) {
        $u = [Math]::Min(1, $watch.Elapsed.TotalSeconds / $Seconds)
        $s = $u * $u * $u * (10 - 15 * $u + 6 * $u * $u)
        $px = [int]($fromX + ($X - $fromX) * $s)
        $py = [int]($fromY + ($Y - $fromY) * $s - $bend * [Math]::Sin([Math]::PI * $s))
        [void][Film]::SetCursorPos($px, $py)
        Add-Mark 'mouse' @{ x = $px; y = $py }
        if ($u -ge 1) { break }
        Start-Sleep -Milliseconds 14
    }
    [Film]::Nudge()
    $script:At = @([int]$X, [int]$Y)
}

function Push-Mouse([switch]$Right, [int]$Times = 1) {
    Wait-Moment 0.35
    for ($n = 0; $n -lt $Times; $n++) {
        Add-Mark 'click' @{ x = $script:At[0]; y = $script:At[1]; right = [bool]$Right }
        [Film]::Down([bool]$Right)
        Start-Sleep -Milliseconds 60
        [Film]::Up([bool]$Right)
        Start-Sleep -Milliseconds 90
    }
}

# A part of a window by the name it shows, waited for: the middle of what is seen of it.
function Find-Part([string]$Like, [string]$Kind = '', $Root = $null, [double]$Seconds = 15, [string]$Not = '') {
    $deadline = (Get-Now).AddSeconds($Seconds)
    $which = [Windows.Automation.Condition]::TrueCondition
    if ($Like -notmatch '[*?]') { $which = New-Object Windows.Automation.PropertyCondition ([Windows.Automation.AutomationElement]::NameProperty), $Like }
    while ((Get-Now) -lt $deadline) {
        Add-Front
        try {
            $from = $Root
            if (-not $from) {
                # By way of the desktop: from its handle alone, Explorer gives an empty list of folders at its left.
                $front = [Film]::GetForegroundWindow()
                $same = New-Object Windows.Automation.PropertyCondition ([Windows.Automation.AutomationElement]::NativeWindowHandleProperty), ([int]$front)
                $from = [Windows.Automation.AutomationElement]::RootElement.FindFirst('Children', $same)
                if (-not $from) { $from = [Windows.Automation.AutomationElement]::FromHandle($front) }
            }
            if ($from) {
                foreach ($part in $from.FindAll('Descendants', $which)) {
                    $now = $part.Current
                    if ($now.Name -notlike $Like -or ($Not -and $now.Name -like $Not) -or $now.IsOffscreen) { continue }
                    if ($Kind -and $now.ControlType.ProgrammaticName -ne "ControlType.$Kind") { continue }
                    $box = $now.BoundingRectangle
                    if ($box.Width -gt 1 -and $box.Height -gt 1) { return $part }
                }
            }
        } catch { $script:Why = $_.Exception.Message }
        Wait-Moment 0.3
    }
    $there = @()
    try { $there = $from.FindAll('Descendants', [Windows.Automation.Condition]::TrueCondition) | ForEach-Object { $_.Current } | Where-Object { $_.Name } | Select-Object -First 60 | ForEach-Object { "$($_.ControlType.ProgrammaticName -replace '^ControlType\.', ''): $($_.Name)" } } catch { $script:Why = $_.Exception.Message }
    $script:Why = "There was: $($there -join '; ')"
    throw "nothing called '$Like' $Kind came up in $Seconds seconds"
}

function Get-Middle($Part, [double]$Across = 0.5) {
    $box = $Part.Current.BoundingRectangle
    return @(($box.X + $box.Width * $Across), ($box.Y + $box.Height / 2))
}

function Move-To($Part, [double]$Across = 0.5) {
    $x, $y = Get-Middle $Part $Across
    Move-Mouse $x $y
}

function Wait-Window([string]$Title, [double]$Seconds = 30) {
    $found = Wait-Quiet $Seconds { Get-TopWindow | Where-Object { $_.Title -match $Title } | Select-Object -First 1 }
    if (-not $found) { throw "no window called $Title came up in $Seconds seconds" }
    return $found
}

# drive.ps1's Wait-For answers Windows' prompts by itself; here a person does it, so this one only waits.
function Wait-Quiet([double]$Seconds, [scriptblock]$Until) {
    $deadline = (Get-Now).AddSeconds($Seconds)
    while ((Get-Now) -lt $deadline) {
        Add-Front
        $gave = & $Until
        if ($gave) { return $gave }
        Wait-Moment 0.25
    }
}

# A window where the film wants it: in the middle, as large as it is told to be (0: as large as it is).
function Set-Window($Window, [int]$Width, [int]$Height) {
    $screen = [Windows.Forms.SystemInformation]::PrimaryMonitorSize
    $handle = $Window.Handle
    [void][Film]::ShowWindow($handle, 9)
    $box = [Film]::Box($handle)
    if (-not $Width) { $Width = $box[2] }
    if (-not $Height) { $Height = $box[3] }
    [void][Film]::MoveWindow($handle, [int](($screen.Width - $Width) / 2), [int]([Math]::Max(0, ($screen.Height - 48 - $Height) / 2)), $Width, $Height, $true)
    [void][Film]::SetForegroundWindow($handle)
}

# --- The installer's window ------------------------------------------------------------------------------------------

function Get-Installer {
    if (-not $script:Installer -or $script:Installer.HasExited) {
        $script:Installer = Wait-Quiet 120 { Find-Installer }
        if (-not $script:Installer) { throw 'no window runs Install.cmd after two minutes' }
        $window = Wait-Window 'on a MOZA rig: setup$' 30
        Set-Window $window 0 0
        Add-Front
    }
    return $script:Installer
}

# Waits until the installer's window asks that question of runs.json.
function Wait-Question([string]$Id, [double]$Seconds = 300) {
    $process = Get-Installer
    $deadline = (Get-Now).AddSeconds($Seconds)
    while ((Get-Now) -lt $deadline) {
        Add-Front
        $text = Read-Console $process
        if ($text) {
            $asked = Find-Question $text
            if ($asked -and $asked.id -eq $Id) { return $text }
            if ($asked -and $asked.id -eq 'failed') { throw "a step of the installer failed: $($text.Substring([Math]::Max(0, $text.Length - 600)))" }
        }
        Wait-Moment 0.4
    }
    throw "the installer did not ask $Id in $Seconds seconds"
}

# Until the step's words are over.
function Wait-Said { while ((Get-Clock) -lt $script:Until) { Add-Front; Wait-Moment 0.2 } }

# --- What a storyboard can call --------------------------------------------------------------------------------------

function Do-Hold { }

function Do-OpenPage {
    $edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
    Start-Process -FilePath $edge -ArgumentList "--no-first-run --no-default-browser-check --force-device-scale-factor=1.5 `"$($Plan.page)`""
    $edge = Wait-Window 'Edge$' 30
    Set-Window $edge 1500 860
    [void](Find-Part 'the ZIP' 'Hyperlink' $null 60)
    Move-Mouse 760 520
}

function Do-ClickZip {
    Move-To (Find-Part 'the ZIP' 'Hyperlink')
    Push-Mouse
    $script:Zip = Wait-Quiet 180 { Get-Download }
    if (-not $script:Zip) { throw 'the ZIP did not arrive in three minutes' }
    $script:Zip = @($script:Zip)[0]
    Wait-Moment 1.5
}

function Do-OpenDownloads {
    $bar = [SandboxDesktop]::Windows() | Where-Object { $_[2] -eq 'Shell_TrayWnd' } | Select-Object -First 1
    $script:Bar = [Windows.Automation.AutomationElement]::FromHandle($bar[0])
    Move-To (Find-Part 'File Explorer*' 'Button' $script:Bar)
    Push-Mouse
    $window = Wait-Window 'File Explorer$'
    Set-Window $window 960 480
    foreach ($other in @(Get-TopWindow | Where-Object { $_.Title -match 'Edge$' })) { [void][Film]::ShowWindow($other.Handle, 7) }
    Wait-Moment 1
    Move-To (Find-Part 'Downloads*' 'TreeItem') 0.4
    Push-Mouse
    Move-To (Find-Part 'starcitizen-moza-hotas-*' 'ListItem') 0.12
    Push-Mouse
    Wait-Moment 0.4
    Push-Mouse -Right
}

# A line of the menu that is open now, in whatever window Windows draws it.
function Find-MenuLine([string]$Like) {
    $line = Wait-Quiet 10 {
        foreach ($window in [SandboxDesktop]::Windows()) {
            if ($window[2] -notmatch 'Popup|#32768|Xaml') { continue }
            try { return (Find-Part $Like 'MenuItem' ([Windows.Automation.AutomationElement]::FromHandle($window[0])) 0.2) } catch { $script:Why = $_ }
        }
    }
    if (-not $line) { throw "no line '$Like' in the open menu" }
    return $line
}

function Do-ExtractAll {
    Move-To (Find-MenuLine 'Extract All*') 0.3
    Push-Mouse
    $wizard = Wait-Window '^Extract Compressed'
    Set-Window $wizard 0 0
    Wait-Moment 1.2
    Move-To (Find-Part 'Extract' 'Button')
    Push-Mouse
    $folder = $script:Zip -replace '\.zip$', ''
    $window = Wait-Quiet 240 {
        Get-TopWindow | Where-Object { $_.Title -like "$(Split-Path $folder -Leaf)*Explorer" -and $_.Handle -eq [Film]::GetForegroundWindow() } | Select-Object -First 1
    }
    if (-not $window) { throw 'the folder that was unpacked did not open' }
    Set-Window $window 960 480
}

function Do-OpenFolder {
    Move-To (Find-Part 'starcitizen-moza-hotas-*' 'ListItem') 0.12
    Push-Mouse -Times 2
    $box = [Film]::Where([Film]::GetForegroundWindow())
    Wait-Moment 0.5
    Move-Mouse ($box[0] + $box[2] * 0.8) ($box[1] + $box[3] * 0.6)
    [void](Find-Part 'Install' 'ListItem')
}

function Do-OpenInstall {
    Move-To (Find-Part 'Install' 'ListItem') 0.06
    Push-Mouse -Times 2
}

function Do-LookAtWarning {
    $script:Warning = Wait-Window '^Open File - Security Warning'
    Set-Window $script:Warning 0 0
    $box = [Film]::Where($script:Warning.Handle)
    Move-Mouse ($box[0] + $box[2] * 0.45) ($box[1] + $box[3] * 0.4)
}

function Do-PressRun {
    $run = [SandboxDesktop]::Parts($script:Warning.Handle) | Where-Object { $_[1] -eq 'Run' } | Select-Object -First 1
    if (-not $run) { throw 'the warning has no Run' }
    $box = [Film]::Box($run[0])
    Move-Mouse ($box[0] + $box[2] / 2) ($box[1] + $box[3] / 2)
    Push-Mouse
    [void](Get-Installer)
    foreach ($other in @(Get-TopWindow | Where-Object { $_.Title -match 'File Explorer$' })) { [void][Film]::ShowWindow($other.Handle, 7) }
    $box = [Film]::Where([Film]::GetForegroundWindow())
    Move-Mouse ($box[0] + $box[2] * 0.93) ($box[1] + $box[3] * 0.55)
}

function Do-Read($With) { [void](Wait-Question $With) }

function Do-Answer($With) {
    $id, $text = $With
    [void](Wait-Question $id)
    Wait-Said                                     # the words first, the keys at their end
    foreach ($letter in $text.ToCharArray()) {
        Add-Mark 'key' @{ key = ([string]$letter).ToUpper() }
        [void][SandboxConsole]::Type([uint32]$script:Installer.Id, [string]$letter)
        Wait-Moment 0.5
    }
    Add-Mark 'key' @{ key = 'Enter' }
    Wait-Moment 0.25
    [void][SandboxConsole]::Type([uint32]$script:Installer.Id, "`r")
    Wait-Moment 0.7
}

function Do-Watch { $script:Began = Get-Clock }

function Do-WaitForDashboard {
    $deadline = (Get-Now).AddMinutes(90)
    $window = $null
    while (-not $window -and (Get-Now) -lt $deadline) {
        $window = Wait-Quiet 5 { Get-TopWindow | Where-Object { $_.Title -eq 'SC Dashboard' } | Select-Object -First 1 }
        $asked = Find-Question ([string](Read-Console $script:Installer))
        if ($asked -and $asked.id -eq 'failed') { throw 'a step of the installer failed' }
        Save-Marks
    }
    if (-not $window) { throw 'the dashboard did not open in 90 minutes' }
    Add-Mark 'waited' @{ seconds = (Get-Clock) - $script:Began }
    $script:Dashboard = $window
    Wait-Moment 1.5                               # it is white until its page is drawn; cut.py leaves that out
}

function Do-ShowDashboard {
    [void][Film]::SetForegroundWindow($script:Dashboard.Handle)
    Wait-Moment 1
    Add-Front
    $box = [Film]::Where($script:Dashboard.Handle)
    Move-Mouse ($box[0] + $box[2] * 0.5) ($box[1] + $box[3] * 0.6)
}

function Do-BackToInstaller($With) {
    Move-To (Find-Part 'Command Prompt*' 'Button' $script:Bar)
    Push-Mouse
    [void](Wait-Question 'close' 120)
    $box = [Film]::Where([Film]::GetForegroundWindow())
    Move-Mouse ($box[0] + $box[2] * 0.93) ($box[1] + $box[3] * 0.5)
    # Back up to the words of `with`, so that they are on the window's second line: three lines a notch.
    $lines = @((Read-Console $script:Installer) -split '\n')
    $at = 0
    for ($n = 0; $n -lt $lines.Count; $n++) { if ($lines[$n] -like "*$With*") { $at = $n } }
    $up = [Math]::Ceiling(($lines.Count - $Plan.console.rows - $at + 1) / 3)
    for ($n = 0; $n -lt $up; $n++) { [Film]::Wheel(1); Wait-Moment 0.12 }
}

function Do-CloseInstaller {
    Wait-Said
    Add-Mark 'key' @{ key = 'Enter' }
    [void][SandboxConsole]::Type([uint32]$script:Installer.Id, "`r")
    Wait-Moment 1
}

# Start does not show up among the desktop's windows, and what is in front is its search box: it has to be asked for.
function Do-StartMenu {
    Move-To (Find-Part 'Start' 'Button' $script:Bar)
    Push-Mouse
    Wait-Moment 1.5
    $window = [Film]::FindWindowW('Windows.UI.Core.CoreWindow', 'Start')
    if ($window -eq [IntPtr]::Zero) { throw 'the Start menu did not open' }
    $start = [Windows.Automation.AutomationElement]::FromHandle($window)
    $folder = $null
    for ($n = 0; -not $folder -and $n -lt 40; $n++) {
        if ($n -eq 1) {
            $box = [Film]::Where($window)
            Move-Mouse ($box[0] + $box[2] / 2) ($box[1] + $box[3] * 0.6)
        }
        try { $folder = Find-Part 'SC MOZA*' '' $start 0.3 } catch { [Film]::Wheel(-1); Wait-Moment 0.3 }
    }
    if (-not $folder) { [void](Find-Part 'SC MOZA*' '' $start 1) }
    Wait-Moment 0.6
    Move-To (Find-Part 'SC MOZA*' '' $start) 0.3
    Push-Mouse
    Wait-Moment 1
    [void](Save-Picture 'start-menu')
    Move-To (Find-Part 'Setup*' '' $start) 0.3
}

function Do-OpenSetup {
    Push-Mouse
    $script:Installer = $null
    [void](Wait-Question 'R1' 120)
}

# --- The film --------------------------------------------------------------------------------------------------------

# winget from its own release page, as packages. drive.ps1's way asks GitHub's API, which answers one address only so
# often an hour: after ten takes in an hour it refused (Dec 28, 2026).
function Add-WingetPackage {
    Invoke-Step 'winget, as packages' {
        $from = 'https://github.com/microsoft/winget-cli/releases/latest/download'
        $to = 'C:\winget'
        [void][IO.Directory]::CreateDirectory($to)
        foreach ($file in @('Microsoft.DesktopAppInstaller_8wekyb3d8bbwe.msixbundle', 'DesktopAppInstaller_Dependencies.zip')) {
            $ran = Invoke-Quiet "$env:SystemRoot\System32\curl.exe" "-sSfL --retry 3 -o $to\$file $from/$file" 10
            if ($ran.Code -ne 0) { throw "$file did not come: $($ran.Output)" }
        }
        Expand-Archive -LiteralPath "$to\DesktopAppInstaller_Dependencies.zip" -DestinationPath "$to\more"
        Add-AppxPackage -Path "$to\Microsoft.DesktopAppInstaller_8wekyb3d8bbwe.msixbundle" -DependencyPath @(Get-ChildItem "$to\more\x64\*.*x" | ForEach-Object { $_.FullName })
        $said = (Invoke-Quiet "$env:LOCALAPPDATA\Microsoft\WindowsApps\winget.exe" '--version').Output.Trim()
        if ($said -notmatch '^v\d') { throw "winget does not answer: $said" }
        $said
    } -Must
}

function Set-Stage {
    Install-Game @($Place.UsualGame, $Place.TypedGame)
    Set-QuickInstall
    Add-WingetPackage
    [Film]::PlainDesktop()
    Get-ChildItem "$env:USERPROFILE\Desktop", "$env:PUBLIC\Desktop" -Filter '*.lnk' -ErrorAction SilentlyContinue | Remove-Item -ErrorAction SilentlyContinue
    # The installer's window in large letters: every console window that opens from now on.
    $console = @{ FontSize = ([int]$Plan.console.font -shl 16); WindowSize = (([int]$Plan.console.rows -shl 16) + [int]$Plan.console.columns)
        ScreenBufferSize = ((9000 -shl 16) + [int]$Plan.console.columns); FontFamily = 54; FontWeight = 400 }
    foreach ($name in $console.Keys) { Set-ItemProperty -Path 'HKCU:\Console' -Name $name -Value $console[$name] -Type DWord }
    Set-ItemProperty -Path 'HKCU:\Console' -Name 'FaceName' -Value 'Consolas'
    # Start's All as a list, where a folder shows its name: a new Windows shows it by category, and a script's mouse
    # cannot change that (tried six ways, Dec 28, 2026). Start reads it when it starts.
    Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Start' -Name 'AllAppsViewMode' -Value 2 -Type DWord
    Get-Process StartMenuExperienceHost -ErrorAction SilentlyContinue | Stop-Process -Force
    [void](Save-Picture 'stage')
}

function Start-Camera {
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = Join-Path $Tools 'ffmpeg.exe'
    $info.Arguments = "-hide_banner -loglevel warning -y -f gdigrab -framerate 30 -draw_mouse 0 -i desktop -copyts " +
        "-vf `"crop=trunc(iw/2)*2:trunc(ih/2)*2`" -c:v libx264 -preset ultrafast -crf 12 -pix_fmt yuv444p `"$Out\take.mkv`""
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardInput = $true
    $info.RedirectStandardError = $true
    $camera = [Diagnostics.Process]::Start($info)
    $script:CameraSaid = $camera.StandardError.ReadToEndAsync()
    Wait-Moment 2
    if ($camera.HasExited) { throw "ffmpeg did not start: $($script:CameraSaid.Result)" }
    return $camera
}

function Stop-Camera($Camera) {
    if (-not $Camera -or $Camera.HasExited) { return }
    $Camera.StandardInput.Write('q')
    if (-not $Camera.WaitForExit(20000)) { $Camera.Kill() }
    Write-Text 'camera.txt' $script:CameraSaid.Result
}

$fault = ''
$camera = $null
$script:Bar = $null
try {
    [void](Wait-Quiet 90 { [Math]::Abs([Windows.Forms.SystemInformation]::PrimaryMonitorSize.Width - $Plan.screen[0]) -le 8 })
    Set-Stage
    $camera = Start-Camera
    $size = [Windows.Forms.SystemInformation]::PrimaryMonitorSize
    Add-Mark 'screen' @{ w = $size.Width; h = $size.Height }
    foreach ($step in $Plan.steps) {
        $began = Get-Clock
        $script:Until = $began + $step.seconds
        Add-Mark 'step' @{ id = $step.id }
        $name = 'Do-' + (($step.do -split '-' | ForEach-Object { $_.Substring(0, 1).ToUpper() + $_.Substring(1) }) -join '')
        & $name $step.with
        Add-Front
        Wait-Said
        Wait-Moment 0.3
        Save-Marks
    }
    Add-Mark 'end'
} catch {
    $fault = "$($_.Exception.Message) ($($_.InvocationInfo.ScriptLineNumber))"
    Add-Mark 'fault' @{ why = $fault }
    [void](Save-Picture 'fault')
    Write-Text 'fault.txt' ($fault + "`r`n" + $_.ScriptStackTrace + "`r`n" + $script:Why + "`r`n" + ((Get-TopWindow | ForEach-Object { "$($_.Process)|$($_.Class)|$($_.Title)" }) -join "`r`n"))
}
Save-Marks
Stop-Camera $camera
Write-Text 'done.json' (ConvertTo-Json @{ ok = (-not $fault); fault = $fault })
