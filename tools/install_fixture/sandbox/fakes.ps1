# The stand-ins of drive.ps1's dry mode: every function under its "What reaches outside", acting on a scene (JSON,
# made by test_sandbox.py) instead of a PC. Nothing here starts a program, opens a window, reaches the internet or
# writes outside -Out. What the driver asked for is written to calls.txt, one line each.

$Scene = Get-Content -Raw -Encoding UTF8 -LiteralPath $Dry | ConvertFrom-Json
$script:Clock = [DateTime]'2026-01-01T10:00:00'
$script:Opened = 0
$script:Mark = $true
$script:Settings = @{}
$script:Pending = New-Object Collections.ArrayList
$script:Installer = $null
$script:Deaf = [int]$Scene.deaf
foreach ($key in @($Place.Keys)) { $Place[$key] = Join-Path $Out "pc\$key" }
[void][IO.Directory]::CreateDirectory($Place.Downloads)
[void][IO.Directory]::CreateDirectory($Place.Setup)

function Write-Call([string]$Text) { [IO.File]::AppendAllText((Join-Path $Out 'calls.txt'), "$Text`n") }

function New-Window([string]$Title, [string]$Class, [string]$Process, $Words) {
    return (New-Object PSObject -Property @{ Handle = "$Title$($script:Opened)"; Title = $Title; Class = $Class; Process = $Process; Words = @($Words) })
}

function Open-Next {
    $one = @($Scene.installers)[$script:Opened]
    $script:Opened++
    if (-not $one) { return }
    foreach ($window in @($one.windows)) {
        if ($window) { [void]$script:Pending.Add((New-Window $window.title $window.class $window.process $window.words)) }
    }
    $script:Installer = New-Object PSObject -Property @{
        Id = $script:Opened; Running = $true; Text = [string]@($one.chunks)[0]; Chunks = @($one.chunks); Turn = 0; Exit = $one.exit
    }
    if ($one.home) { [IO.File]::WriteAllText((Join-Path $Place.Setup 'state.json'), (ConvertTo-Json @{ home = $one.home })) }
}

function Initialize-Outside { Write-Call 'initialize' }
function Get-Now { return $script:Clock }
function Wait-Moment([double]$Seconds) { $script:Clock = $script:Clock.AddSeconds($Seconds) }
function Save-Screen([string]$File) { [IO.File]::WriteAllText($File, 'a picture') }

function Get-TopWindow {
    New-Window 'Program Manager' 'Progman' 'explorer' @()
    foreach ($window in $script:Pending) { $window }
}

function Get-WindowWord($Window) { return $Window.Words }

function Push-Button($Window, [string]$Name) {
    if ($Window.Words -notcontains "Button: $Name" -and $Window.Words -notcontains "Hyperlink: $Name") { return $false }
    Write-Call "press $Name in $($Window.Title)"
    if ($Name -ne 'More info') { $script:Pending.Remove($Window) }
    return $true
}

function Read-Console($Process) { return $Process.Text }

function Send-Line($Process, [string]$Text) {
    if ($script:Deaf -gt 0) {
        $script:Deaf--
        Write-Call "lost $Text"
        return $true
    }
    Write-Call "type $Text"
    $Process.Turn++
    $Process.Text += "$Text`n"
    if ($Process.Turn -lt $Process.Chunks.Count) { $Process.Text += $Process.Chunks[$Process.Turn] } else { $Process.Running = $false }
    return $true
}

function Test-Running($Process) { return $Process.Running }
function Get-ExitCode($Process) { return $Process.Exit }

function Start-InExplorer([string]$Path) {
    Write-Call "explorer $(Split-Path -Leaf $Path)"
    if ($Path -like '*ask.cmd') { [IO.File]::WriteAllText(($Path -replace '\.cmd$', '.txt'), "-1978335226`r`n") } else { Open-Next }
}

function Start-WithHome([string]$Path, [string]$HomeDir, [string]$Temp, [string]$Cargo) {
    Write-Call "cmd $(Split-Path -Leaf $Path) -Home $HomeDir, TEMP $Temp, CARGO_HOME $Cargo"
    Open-Next
}

# Only once nothing stands in front of it, as a prompt of Windows' does.
function Find-Installer {
    if ($script:Installer -and $script:Installer.Running -and -not $script:Pending.Count) { return $script:Installer }
}

function Invoke-Quiet([string]$Exe, [string]$ArgumentLine, [int]$Minutes = 5) {
    Write-Call "run $(Split-Path -Leaf $Exe) $ArgumentLine"
    foreach ($one in @($Scene.quiet)) {
        if ($one -and "$Exe $ArgumentLine" -match $one.match) { return (New-Object PSObject -Property @{ Code = $one.code; Output = $one.output }) }
    }
    return (New-Object PSObject -Property @{ Code = 0; Output = 'fine' })
}

function Test-File([string]$Path) { return ($Path.StartsWith($Out) -and (Test-Path -LiteralPath $Path)) }
function Get-Mark([string]$Path) { if ($script:Mark) { return "[ZoneTransfer]`r`nZoneId=3" } else { return '' } }

function Clear-Mark([string]$Path) {
    Write-Call "unblock $(Split-Path -Leaf $Path)"
    $script:Mark = $false
}

function Get-WebText([string]$Url) { return $Scene.python_page }

function Save-WebFile([string]$Url, [string]$File) {
    Write-Call "download $Url"
    [IO.File]::WriteAllText($File, 'a download')
}

function Start-Edge([string]$Url) {
    Write-Call "edge $Url"
    if ($Scene.edge) { [IO.File]::WriteAllText((Join-Path $Place.Downloads 'repo-branch.zip'), 'a zip') }
    return $true
}

function Close-Edge { Write-Call 'close edge' }
function Get-Download { Get-ChildItem -LiteralPath $Place.Downloads -Filter '*.zip' | ForEach-Object { $_.FullName } }

function New-Extracted([string]$Folder) {
    $source = Join-Path $Folder 'repo-branch'
    [void][IO.Directory]::CreateDirectory((Join-Path $source 'tools\scinstall'))
    [IO.File]::WriteAllText((Join-Path $source 'Install.cmd'), 'rem')
    [IO.File]::WriteAllText((Join-Path $source 'tools\scinstall\VERSION'), 'abc 2026-01-01')
}

function Start-ExtractAll([string]$Zip) {
    Write-Call 'extract all'
    if ($Scene.wizard) {
        [void]$script:Pending.Add((New-Window 'Extract Compressed (Zipped) Folders' 'NativeHWNDHost' 'powershell' @('Button: Extract')))
        New-Extracted ($Zip -replace '\.zip$', '')
    }
}

function Stop-Mine($Process) { Write-Call 'stop the helper' }

function Copy-OutOfZip([string]$Zip, [string]$Folder) {
    Write-Call 'copy out of the zip'
    New-Extracted $Folder
}

function Find-Below([string]$Folder, [string]$Name) {
    if (-not (Test-Path -LiteralPath $Folder)) { return $null }
    return (Get-ChildItem -LiteralPath $Folder -Recurse -Filter $Name | Select-Object -First 1).FullName
}

function Get-FileCount([string]$Folder) { return 2 }
function Get-MarkCount([string]$Folder) { if ($script:Mark) { return 2 } else { return 0 } }
function Get-FolderMB([string]$Folder) { return 1.5 }
function Copy-Folder([string]$From, [string]$To) { Write-Call "copy $(Split-Path -Leaf $From)" }
function Remove-Folder([string]$Folder) { Write-Call "delete $(Split-Path -Leaf $Folder)" }
function Get-Listing([string]$Folder, [int]$Depth) { return "$Folder  (not there)" }

function Get-Setting([string]$Key, [string]$Name) {
    if ($script:Settings.ContainsKey($Name)) { return $script:Settings[$Name] }
    return $Scene.settings.$Name
}

function Set-Setting([string]$Key, [string]$Name, [int]$Value) {
    Write-Call "set $Name to $Value"
    $script:Settings[$Name] = $Value
}

function Test-Elevated { return $true }
function Find-RegisteredPython { return 'C:\Python\python.exe' }
function Set-Network([bool]$On) { Write-Call "network $On" }
