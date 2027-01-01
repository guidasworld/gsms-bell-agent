param(
    [string]$BinaryPath = ".\dist\gsms-bell-agent.exe"
)

$ErrorActionPreference = "Stop"
$InstallDir = "C:\Program Files\GSMS Bell Agent"
$TargetExe = Join-Path $InstallDir "gsms-bell-agent.exe"

if (-Not (Test-Path $BinaryPath)) {
    Write-Error "Binary not found at $BinaryPath"
    exit 1
}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
Copy-Item -Force $BinaryPath $TargetExe

$Action = New-ScheduledTaskAction -Execute $TargetExe -Argument "run"
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName "GSMS Bell Agent" -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
Write-Host "Installed GSMS Bell Agent to $TargetExe and registered auto-start task."
Write-Host "Run: & '$TargetExe' setup"
