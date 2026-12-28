# What Install.cmd starts. It finds a Python that the parts can use, or offers to install one, and then
# starts tools\install.py, which asks the questions and does the rest. Without a yes it installs nothing.
# It writes one log file, and none in a dry run. (Plan T1194, sections 5.1, 7.1, 9 and 10.)
#
# For whoever edits this file:
# - Windows PowerShell 5.1 runs it, so no newer syntax, and plain ASCII only: 5.1 reads a script without a
#   byte-order mark in the PC's own code page.
# - Text goes out through Write-Host alone. A function that starts winget or Python (Start-Attached) must never
#   have its output assigned or piped: that program would lose the window, its progress bar and its questions.
# - The tests load this file with a dot, replace the functions that reach outside, and call Invoke-Setup:
#   python tools/test_install_bootstrap.py

[CmdletBinding(PositionalBinding = $false)]
param(
    [switch]$DryRun,
    [switch]$Check,
    [Alias('Home')][string]$HomeDir,   # $Home is PowerShell's own and read-only, so only the alias has that name
    [string]$Live,
    [string]$Answers,
    [switch]$SelfTest
)

$PythonId = 'Python.Python.3.15'   # change it when a newer stable Python has passed the repo's own tests
$PythonFloor = '3.12.0'
$ProbeSeconds = 30

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false   # PowerShell 7: an exit code is read, not thrown
$Source = [IO.Path]::GetDirectoryName([IO.Path]::GetDirectoryName($PSScriptRoot))
$InstallPy = [IO.Path]::Combine($Source, 'tools\install.py')
$script:ExitCode = 1
$script:LastCode = 0
$script:LogFile = ''
$script:StorePythonSeen = $false

# --- Pure functions: -SelfTest runs these on made-up input -------------------------------------------------

function Compare-Version([string]$A, [string]$B) {
    $x = $A.Split('.')
    $y = $B.Split('.')
    for ($i = 0; $i -lt 3; $i++) {
        $p = 0
        $q = 0
        if ($i -lt $x.Length) { $p = [int]$x[$i] }
        if ($i -lt $y.Length) { $q = [int]$y[$i] }
        if ($p -lt $q) { return -1 }
        if ($p -gt $q) { return 1 }
    }
    return 0
}

function Test-StorePath([string]$Path) {
    return ($Path.Replace('/', '\') -like '*\WindowsApps\*')
}

function New-Candidate([string]$Path, [string]$Version, [int]$Bits, [bool]$HasPythonw) {
    return (New-Object PSObject -Property @{ Path = $Path; Version = $Version; Bits = $Bits; HasPythonw = $HasPythonw })
}

# Why a Python cannot be used, or '' when it can.
function Get-PythonFault($Candidate) {
    if (Test-StorePath $Candidate.Path) { return "the Microsoft Store's" }
    if (-not $Candidate.HasPythonw) { return 'no pythonw.exe beside it' }
    if (-not $Candidate.Version) { return 'it did not say its version' }
    if ($Candidate.Bits -ne 64) { return 'not 64-bit' }
    if ((Compare-Version $Candidate.Version $PythonFloor) -lt 0) { return 'older than 3.12' }
    return ''
}

# The usable one with the highest version; of two alike, the first (the user's own before the PC's).
function Select-Python([object[]]$Candidates) {
    $best = $null
    foreach ($one in $Candidates) {
        if ($null -eq $one -or (Get-PythonFault $one)) { continue }
        if ($null -eq $best -or (Compare-Version $one.Version $best.Version) -gt 0) { $best = $one }
    }
    return $best
}

function Get-WindowsName([int]$Major, [int]$Minor, [int]$Build, [bool]$Is64) {
    $name = "Windows $Major.$Minor"
    if ($Major -eq 10) { $name = 'Windows 10' }
    if ($Major -eq 10 -and $Build -ge 22000) { $name = 'Windows 11' }
    $bits = '32-bit'
    if ($Is64) { $bits = '64-bit' }
    return "$name, build $Build, $bits"
}

function Test-WindowsUsable([int]$Major, [int]$Build, [bool]$Is64) {
    return ($Is64 -and $Major -ge 10 -and $Build -ge 19045)
}

# Whether this window was started with "Run as administrator" on a PC where other programs are not: then the parts
# would be set up for whichever account gave the password, or with files the person's own programs cannot change.
# Where every program runs elevated there is nothing to correct: with UAC off (its switch is 0), and in two accounts
# that Windows itself makes, told by the end of their SID: 500, the built-in Administrator (unless a policy,
# FilterAdministratorToken, treats it like the others), and 504, the one of Windows Sandbox.
function Test-AsAdministrator([bool]$Elevated, $UacSwitch, $FilterAdministrator, [string]$Sid) {
    if (-not $Elevated -or $UacSwitch -eq 0) { return $false }
    if ($Sid -like 'S-1-5-21-*-504') { return $false }
    return (-not ($Sid -like 'S-1-5-21-*-500' -and $FilterAdministrator -ne 1))
}

# A folder without its last \, which PowerShell 5.1 would join with the closing quote mark on the way to Python.
function Limit-Path([string]$Value) {
    $short = $Value.TrimEnd('\', '/')
    if ($short -match '^[A-Za-z]:$') { return "$short\" }
    return $short
}

function Get-PassedArguments([bool]$Dry, [bool]$CheckOnly, [string]$ForHome, [string]$ForLive, [string]$ForAnswers) {
    $list = @('--bootstrap')
    if ($Dry) { $list += '--dry-run' }
    if ($CheckOnly) { $list += '--check' }
    if ($ForHome) { $list += @('--home', (Limit-Path $ForHome)) }
    if ($ForLive) { $list += @('--live', (Limit-Path $ForLive)) }
    if ($ForAnswers) { $list += @('--answers', (Limit-Path $ForAnswers)) }
    return $list
}

function Get-WingetArguments([string]$Id) {
    return @('install', '--id', $Id, '--exact', '--source', 'winget', '--scope', 'user',
        '--accept-source-agreements', '--accept-package-agreements',
        '--override', '/passive InstallAllUsers=0 InstallLauncherAllUsers=0 PrependPath=1 Include_test=0')
}

# A command as a line to read. Nothing runs this line: programs get their arguments as a list.
function Format-Command([string]$Name, [string[]]$List) {
    $words = @($Name)
    foreach ($word in $List) {
        if ($word -match '\s') { $words += '"' + $word + '"' } else { $words += $word }
    }
    return ($words -join ' ')
}

# 'Y', 'N', 'Q', or '' for an answer that is not understood. Enter is the default, Y; $null, the end of the
# input, is Q: with nobody there to answer, nothing is installed.
function Read-Answer($Typed) {
    if ($null -eq $Typed) { return 'Q' }
    switch ($Typed.Trim().ToLowerInvariant()) {
        '' { return 'Y' }
        'y' { return 'Y' }
        'yes' { return 'Y' }
        'n' { return 'N' }
        'no' { return 'N' }
        'q' { return 'Q' }
        'quit' { return 'Q' }
    }
    return ''
}

# winget's own codes are negative numbers that are known by their hexadecimal form.
function Format-Code([int]$Code) {
    if ($Code -lt 0) { return ('0x{0:X8}' -f $Code) }
    return "$Code"
}

function Split-Text([string]$Text, [int]$Width) {
    $line = ''
    foreach ($word in $Text.Split(' ')) {
        if ($line -and ($line.Length + 1 + $word.Length) -gt $Width) {
            $line
            $line = ''
        }
        if ($line) { $line = "$line $word" } else { $line = $word }
    }
    $line
}

# Takes the person's profile folder, user name and PC name out of a line for the log.
function Hide-Private([string]$Text, [string]$ProfileDir, [string]$User, [string]$Pc) {
    $names = @($User)
    if ($ProfileDir) {
        foreach ($form in @($ProfileDir, $ProfileDir.Replace('\', '/'))) {
            $Text = [regex]::Replace($Text, [regex]::Escape($form) + '(?!\w)', '%USERPROFILE%', 'IgnoreCase')
        }
        $names += [IO.Path]::GetFileName($ProfileDir)
    }
    foreach ($name in $names) {
        if ($name) { $Text = [regex]::Replace($Text, '(?<!\w)' + [regex]::Escape($name) + '(?!\w)', '<user>', 'IgnoreCase') }
    }
    if ($Pc) { $Text = [regex]::Replace($Text, '(?<!\w)' + [regex]::Escape($Pc) + '(?!\w)', '<pc>', 'IgnoreCase') }
    return $Text
}

# --- What reaches outside: the tests replace these ---------------------------------------------------------

function Get-Windows {
    $version = [Environment]::OSVersion.Version
    return (New-Object PSObject -Property @{
            Major = $version.Major; Minor = $version.Minor; Build = $version.Build
            Is64  = [bool][Environment]::Is64BitOperatingSystem
        })
}

# What Test-AsAdministrator needs to know. What cannot be read is $null, and does not stop anybody.
function Get-Rights {
    $rights = New-Object PSObject -Property @{ Elevated = $false; UacSwitch = $null; FilterAdministrator = $null; Sid = '' }
    try {
        $me = [Security.Principal.WindowsIdentity]::GetCurrent()
        $rights.Sid = $me.User.Value
        $role = [Security.Principal.WindowsBuiltInRole]::Administrator
        $rights.Elevated = (New-Object Security.Principal.WindowsPrincipal $me).IsInRole($role)
        $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', 'Registry64')
        $policy = $base.OpenSubKey('SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System')
        if ($null -ne $policy) {
            $rights.UacSwitch = $policy.GetValue('EnableLUA')
            $rights.FilterAdministrator = $policy.GetValue('FilterAdministratorToken')
        }
    } catch { }
    return $rights
}

# The python.exe of every Python registered on this PC, the user's own first (PEP 514). The 64-bit view is named,
# so a 32-bit PowerShell finds the same ones. "python" on the PATH is never used: with no Python installed it is
# a stand-in that opens the Microsoft Store.
function Get-RegisteredPython {
    foreach ($hive in @('CurrentUser', 'LocalMachine')) {
        $core = $null
        try {
            $base = [Microsoft.Win32.RegistryKey]::OpenBaseKey($hive, 'Registry64')
            $core = $base.OpenSubKey('Software\Python\PythonCore')
        } catch { }
        if ($null -eq $core) { continue }
        foreach ($tag in $core.GetSubKeyNames()) {
            try {
                $key = $core.OpenSubKey("$tag\InstallPath")
                if ($null -eq $key) { continue }
                $exe = [string]$key.GetValue('ExecutablePath')
                $folder = [string]$key.GetValue('')
                if (-not $exe -and $folder) { $exe = [IO.Path]::Combine($folder, 'python.exe') }
                if ($exe) { $exe }
            } catch { }
        }
    }
}

# True when the Microsoft Store's own Python is installed. The bare python.exe there is only the stand-in.
function Test-StorePython {
    if (-not $env:LOCALAPPDATA) { return $false }
    $apps = [IO.Path]::Combine($env:LOCALAPPDATA, 'Microsoft\WindowsApps')
    try { return ([IO.Directory]::GetDirectories($apps, 'PythonSoftwareFoundation.Python.3*').Length -gt 0) } catch { return $false }
}

# Runs a program out of sight and returns its exit code and its text; Code is -1 when it did not start or finish.
function Invoke-Quiet([string]$Exe, [string]$ArgumentLine) {
    $result = New-Object PSObject -Property @{ Code = -1; Output = '' }
    try {
        $info = New-Object System.Diagnostics.ProcessStartInfo
        $info.FileName = $Exe
        $info.Arguments = $ArgumentLine
        $info.UseShellExecute = $false
        $info.CreateNoWindow = $true
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardError = $true
        $process = [System.Diagnostics.Process]::Start($info)
        $out = $process.StandardOutput.ReadToEndAsync()
        $err = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($ProbeSeconds * 1000)) {
            $process.Kill()
            return $result
        }
        if ($out.Wait(5000)) { $result.Output = $out.Result }
        $result.Code = $process.ExitCode
    } catch { }
    return $result
}

function Find-Winget {
    $places = @()
    $command = Get-Command -Name 'winget.exe' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { $places += $command.Definition }
    if ($env:LOCALAPPDATA) { $places += [IO.Path]::Combine($env:LOCALAPPDATA, 'Microsoft\WindowsApps\winget.exe') }
    foreach ($place in $places) {
        if ((Invoke-Quiet $place '--version').Code -eq 0) { return $place }
    }
    return ''
}

# Runs a program in this window and leaves its exit code in $script:LastCode. See the top of the file.
function Start-Attached([string]$Exe, [string[]]$List) {
    & $Exe @List
    $script:LastCode = $LASTEXITCODE
}

function Read-Line {
    return [Console]::In.ReadLine()
}

# --- The log and the screens -------------------------------------------------------------------------------

function Get-Stamp([string]$Format) {
    return [DateTime]::Now.ToString($Format, [Globalization.CultureInfo]::InvariantCulture)
}

# install.py goes on writing in the same file: SCINSTALL_LOG, set for this window alone, names it. A log that
# cannot be made is no reason to stop. A dry run and -Check, which only looks, leave no file behind.
function Start-Log {
    if ($DryRun -or $Check -or -not $env:LOCALAPPDATA) { return }
    try {
        $folder = [IO.Path]::Combine($env:LOCALAPPDATA, 'starcitizen-moza-hotas\setup\logs')
        [void][IO.Directory]::CreateDirectory($folder)
        $file = [IO.Path]::Combine($folder, 'setup-' + (Get-Stamp 'yyyyMMdd-HHmmss') + '.log')
        [IO.File]::AppendAllText($file, '')
        $script:LogFile = $file
        $env:SCINSTALL_LOG = $file
    } catch { }
}

# One line for the log; in a dry run it is shown instead.
function Write-Note([string]$Text) {
    $clean = Hide-Private $Text $env:USERPROFILE $env:USERNAME $env:COMPUTERNAME
    if ($DryRun) {
        Write-Host $clean
        return
    }
    if (-not $script:LogFile) { return }
    try {
        [IO.File]::AppendAllText($script:LogFile, (Get-Stamp 'HH:mm:ss') + " bootstrap: $clean`r`n")
    } catch { }
}

# One sentence for the person, wrapped for the window, and in the log.
function Write-Sentence([string]$Text) {
    foreach ($line in (Split-Text $Text 78)) { Write-Host $line }
    if (-not $DryRun) { Write-Note "said: $Text" }
}

# Screen B0.
function Show-Welcome {
    Write-Host 'Star Citizen on a MOZA rig: setup'
    Write-Host 'This window sets up the parts you choose. It asks before it installs anything.'
    Write-Host '(If it ever seems stuck: a click inside this window pauses it. Press Enter.)'
    Write-Host ''
}

# Screen P1, its first two lines: shown with or without winget.
function Show-PythonNeed {
    Write-Host 'This needs Python, a free program from python.org that the parts run on.'
    if ($script:StorePythonSeen) { Write-Host "I found only the Microsoft Store's Python here, which the parts cannot use." }
    else { Write-Host 'I found none on this PC that the parts can use.' }
}

# Screen P1, the question. Returns 'Y', 'N' or 'Q'.
function Request-Python {
    $number = $PythonId.Substring('Python.Python.'.Length)
    Write-Host "Install Python $number now, for your user only? About 150 MB, 2 minutes, no"
    Write-Host "administrator rights. Windows' own installer tool (winget) fetches it."
    $answer = ''
    if ($Answers -and [IO.File]::Exists($Answers)) {
        # An unattended run: a question that the answers file does not answer takes its default.
        Write-Host '[Y/n] Y'
        $answer = 'Y'
    }
    for ($turn = 1; -not $answer -and $turn -le 2; $turn++) {
        if ($turn -eq 2) { Write-Host 'Type one of: Y, N, Q' }
        Write-Host '[Y/n] ' -NoNewline
        $answer = Read-Answer (Read-Line)
    }
    if (-not $answer) { $answer = 'Q' }
    Write-Note "P1: $answer"
    return $answer
}

# --- The steps ---------------------------------------------------------------------------------------------

function Find-Python {
    $found = @()
    foreach ($path in @(Get-RegisteredPython)) {
        if (-not $path -or -not [IO.File]::Exists($path)) { continue }
        $pythonw = [IO.Path]::Combine([IO.Path]::GetDirectoryName($path), 'pythonw.exe')
        $one = New-Candidate $path '' 0 ([IO.File]::Exists($pythonw))
        if (Test-StorePath $path) {
            $script:StorePythonSeen = $true
        } elseif ($one.HasPythonw) {
            $code = "import sys,struct;print('%d.%d.%d %d'%(sys.version_info[:3]+(struct.calcsize('P')*8,)))"
            $ran = Invoke-Quiet $path ('-c "' + $code + '"')
            if ($ran.Code -eq 0 -and $ran.Output -match '(?m)^(\d+\.\d+\.\d+) (\d+)\r?$') {
                $one.Version = $Matches[1]
                $one.Bits = [int]$Matches[2]
            }
        }
        $fault = Get-PythonFault $one
        if ($fault) { $fault = "not used, $fault" } else { $fault = 'ok' }
        Write-Note "Python $($one.Version) at ${path}: $fault"
        $found += $one
    }
    if (-not $script:StorePythonSeen) { $script:StorePythonSeen = Test-StorePython }
    return (Select-Python $found)
}

function Get-VersionLine {
    try {
        $line = [IO.File]::ReadAllText([IO.Path]::Combine($Source, 'tools\scinstall\VERSION')).Trim()
        if ($line.StartsWith('$Format')) { return 'a Git clone' }
        return $line
    } catch { return 'unknown' }
}

function Invoke-Steps {
    $rights = Get-Rights
    if (Test-AsAdministrator $rights.Elevated $rights.UacSwitch $rights.FilterAdministrator $rights.Sid) {
        Write-Sentence 'This was started with "Run as administrator", so it could set up the wrong Windows account. Close this window and double-click Install.cmd instead. Nothing was changed.'
        $script:ExitCode = 2
        return
    }
    Show-Welcome

    # Windows reads the end of "D:\My Games\" as a quote mark in the name, and takes the rest of the line into it.
    # A -DryRun after it is lost that way, so this comes before the log, which a dry run must not write.
    if ("$HomeDir$Live$Answers".Contains('"')) {
        Write-Sentence "Leave out the \ at the end of the folder's name and run this again."
        $script:ExitCode = 2
        return
    }
    Start-Log
    Write-Note "version: $(Get-VersionLine)"

    $windows = Get-Windows
    $name = Get-WindowsName $windows.Major $windows.Minor $windows.Build $windows.Is64
    Write-Note "$name; PowerShell $($PSVersionTable.PSVersion)"
    if (-not (Test-WindowsUsable $windows.Major $windows.Build $windows.Is64)) {
        Write-Sentence "This needs 64-bit Windows 10 (22H2) or Windows 11. This PC has $name. Nothing was changed."
        $script:ExitCode = 2
        return
    }
    $present = [IO.File]::Exists($InstallPy)
    if (-not $present -and -not $DryRun) {
        Write-Sentence 'You opened this inside the ZIP. Right-click the ZIP, choose Extract All, then double-click Install.cmd in the new folder.'
        $script:ExitCode = 2
        return
    }

    $python = Find-Python
    if ($null -eq $python) {
        Show-PythonNeed
        # winget first: nobody is asked for a yes that cannot be carried out.
        $winget = Find-Winget
        if (-not $winget) {
            Write-Sentence "Windows' installer tool (winget) is missing on this PC. Either open the Microsoft Store, update 'App Installer', and run this again; or install Python yourself: python.org/downloads/windows, 'Windows installer (64-bit)' of the newest version, then run this again."
            $script:ExitCode = 2
            return
        }
        $answer = Request-Python
        if ($answer -ne 'Y') {
            $words = 'Nothing more was changed.'
            if ($answer -eq 'N') { $words = 'Without Python I cannot go on. Nothing was changed.' }
            Write-Sentence $words
            $script:ExitCode = 3
            return
        }
        $list = Get-WingetArguments $PythonId
        $line = Format-Command 'winget' $list
        if ($DryRun) {
            Write-Note "Would run: $line"
            Write-Note 'This dry run ends here: the rest of it needs Python.'
            $script:ExitCode = 2
            return
        }
        Write-Note "running: $line"
        Start-Attached $winget $list
        $ended = Format-Code $script:LastCode
        Write-Note "winget ended with $ended"
        $python = Find-Python
        if ($null -eq $python) {
            Write-Sentence "Python was not installed (winget ended with $ended). Check your internet connection and run this again. Or install it yourself: python.org/downloads/windows, 'Windows installer (64-bit)' of the newest version, then run this again."
            $script:ExitCode = 1
            return
        }
        Write-Sentence "Python $($python.Version) is installed."
    }

    $passed = Get-PassedArguments $DryRun $Check $HomeDir $Live $Answers
    $line = Format-Command 'tools\install.py' $passed
    if (-not $present) {
        Write-Note "Would start: $line"
        Write-Note 'tools\install.py is not there, so nothing was started.'
        $script:ExitCode = 2
        return
    }
    Write-Note "Starting: $line"
    Start-Attached $python.Path (@('-X', 'utf8', $InstallPy) + $passed)
    if (-not $DryRun) { Write-Note "tools\install.py ended with $(Format-Code $script:LastCode)" }
    $script:ExitCode = $script:LastCode
}

function Test-Case([string]$Name, $Got, $Want) {
    $script:Cases++
    $mark = 'ok    '
    if ([string]$Got -cne [string]$Want) {
        $mark = 'FAILED'
        $script:Failed++
    }
    Write-Host "$mark $Name -> $Got"
}

function Invoke-SelfTest {
    $script:Cases = 0
    $script:Failed = 0
    Test-Case '3.9.13 against 3.12.0' (Compare-Version '3.9.13' '3.12.0') -1
    Test-Case '3.12.10 against 3.12.9' (Compare-Version '3.12.10' '3.12.9') 1
    Test-Case '3.15.3 against 3.15.3' (Compare-Version '3.15.3' '3.15.3') 0
    Test-Case '4.0.0 against 3.15.3' (Compare-Version '4.0.0' '3.15.3') 1
    Test-Case '3.12 against 3.12.0' (Compare-Version '3.12' '3.12.0') 0

    $old = New-Candidate 'C:\P311\python.exe' '3.11.9' 64 $true
    $floor = New-Candidate 'C:\P312\python.exe' '3.12.0' 64 $true
    $new = New-Candidate 'C:\P315\python.exe' '3.15.3' 64 $true
    $twin = New-Candidate 'D:\P315\python.exe' '3.15.3' 64 $true
    $narrow = New-Candidate 'C:\P316-32\python.exe' '3.16.0' 32 $true
    $bare = New-Candidate 'C:\P316\python.exe' '3.16.0' 64 $false
    $mute = New-Candidate 'C:\Broken\python.exe' '' 0 $true
    $store = New-Candidate 'C:\Users\example\AppData\Local\Microsoft\windowsapps\python.exe' '3.16.0' 64 $true
    $slash = New-Candidate 'C:/Program Files/WindowsApps/Python/python.exe' '3.16.0' 64 $true
    Test-Case 'the best of nine' (Select-Python @($old, $floor, $new, $twin, $narrow, $bare, $mute, $store, $slash)).Path $new.Path
    Test-Case 'the best, the other way round' (Select-Python @($slash, $store, $mute, $bare, $narrow, $new, $floor, $old)).Path $new.Path
    Test-Case '3.12.0 alone' (Select-Python @($floor)).Path $floor.Path
    foreach ($one in @($old, $narrow, $bare, $mute, $store, $slash)) {
        Test-Case "none to use: $(Get-PythonFault $one)" ($null -eq (Select-Python @($one))) $true
    }
    Test-Case 'no Python at all' ($null -eq (Select-Python @())) $true

    Test-Case 'Windows 10 22H2' (Test-WindowsUsable 10 19045 $true) $true
    Test-Case 'Windows 10 21H2' (Test-WindowsUsable 10 19044 $true) $false
    Test-Case '32-bit Windows 10' (Test-WindowsUsable 10 19045 $false) $false
    Test-Case 'Windows 8.1' (Test-WindowsUsable 6 9600 $true) $false
    Test-Case 'the name of 26100' (Get-WindowsName 10 0 26100 $true) 'Windows 11, build 26100, 64-bit'
    Test-Case 'the name of 19045' (Get-WindowsName 10 0 19045 $false) 'Windows 10, build 19045, 32-bit'
    Test-Case 'the name of 9600' (Get-WindowsName 6 3 9600 $true) 'Windows 6.3, build 9600, 64-bit'

    $person = 'S-1-5-21-1-2-3-1001'
    Test-Case 'not elevated' (Test-AsAdministrator $false 1 $null $person) $false
    Test-Case 'run as administrator' (Test-AsAdministrator $true 1 $null $person) $true
    Test-Case 'the same, UAC not to be read' (Test-AsAdministrator $true $null $null $person) $true
    Test-Case 'UAC off' (Test-AsAdministrator $true 0 $null $person) $false
    Test-Case 'the built-in Administrator' (Test-AsAdministrator $true 1 $null 'S-1-5-21-1-2-3-500') $false
    Test-Case 'the same, treated like others' (Test-AsAdministrator $true 1 1 'S-1-5-21-1-2-3-500') $true
    Test-Case 'the account of Windows Sandbox' (Test-AsAdministrator $true 1 $null 'S-1-5-21-1-2-3-504') $false
    Test-Case 'an account whose SID ends alike' (Test-AsAdministrator $true 1 $null 'S-1-5-21-1-2-3-1500') $true

    Test-Case 'a folder with a last \' (Limit-Path 'D:\SC MOZA\') 'D:\SC MOZA'
    Test-Case 'a drive' (Limit-Path 'D:\') 'D:\'
    Test-Case 'arguments, none' ((Get-PassedArguments $false $false '' '' '') -join '|') '--bootstrap'
    Test-Case 'arguments, all' ((Get-PassedArguments $true $true 'D:\SC MOZA\' 'E:\LIVE' 'a.json') -join '|') `
        '--bootstrap|--dry-run|--check|--home|D:\SC MOZA|--live|E:\LIVE|--answers|a.json'

    $read = ''
    foreach ($typed in @('', ' Y ', 'yes', 'n', 'No', 'q', 'QUIT', 'maybe', $null)) { $read += '[' + (Read-Answer $typed) + ']' }
    Test-Case 'answers typed' $read '[Y][Y][Y][N][N][Q][Q][][Q]'
    Test-Case 'a code of winget' (Format-Code -1978335226) '0x8A150006'
    Test-Case 'a plain code' (Format-Code 1602) '1602'
    Test-Case 'a long line in two' ((Split-Text 'one two three' 8) -join '|') 'one two|three'
    Test-Case 'names taken out' (Hide-Private 'c:\users\SAM\x, C:/Users/Sam/y, Sam on DESK-1, C:\Users\Samantha\z' 'C:\Users\sam' 'sam' 'desk-1') `
        '%USERPROFILE%\x, %USERPROFILE%/y, <user> on <pc>, C:\Users\Samantha\z'

    Write-Host "$script:Cases cases, $script:Failed failed"
    $script:ExitCode = [int]($script:Failed -gt 0)
}

function Invoke-Setup {
    if ($SelfTest) {
        Invoke-SelfTest
        return
    }
    try {
        Invoke-Steps
    } catch {
        $why = $_.Exception.Message.Trim().TrimEnd('.')
        $where = ''
        if ($script:LogFile) { $where = ' The whole output is in the log.' }
        Write-Note "error at line $($_.InvocationInfo.ScriptLineNumber): $why"
        Write-Sentence "Getting ready did not work: $why.$where"
        $script:ExitCode = 1
    }
}

if ($MyInvocation.InvocationName -ne '.') {
    Invoke-Setup
    exit $script:ExitCode
}
