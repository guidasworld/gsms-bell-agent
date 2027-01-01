param(
    [string]$BinaryPath = "",
    [string]$Version = "latest",
    [string]$Repo = "guidasworld/gsms-bell-agent"
)

$ErrorActionPreference = "Stop"
$InstallDir = "C:\Program Files\GSMS Bell Agent"
$TargetExe = Join-Path $InstallDir "gsms-bell-agent.exe"
$AssetName = "gsms-bell-agent-windows-x64.zip"
$TempDir = $null

try {
    if ($BinaryPath -and -Not (Test-Path $BinaryPath)) {
        Write-Error "Binary not found at $BinaryPath"
        exit 1
    }

    if (-Not $BinaryPath) {
        foreach ($candidate in @(".\gsms-bell-agent.exe", ".\dist\gsms-bell-agent.exe", ".\gsms-bell-agent-windows-x64.exe")) {
            if (Test-Path $candidate) {
                $BinaryPath = $candidate
                Write-Host "Using local binary: $BinaryPath"
                break
            }
        }
    }

    if (-Not $BinaryPath) {
        $BaseUrl = if ($Version -eq "latest") {
            "https://github.com/$Repo/releases/latest/download"
        } else {
            "https://github.com/$Repo/releases/download/$Version"
        }
        $DownloadUrl = "$BaseUrl/$AssetName"
        $TempDir = Join-Path $env:TEMP ("gsms-bell-agent-" + [System.Guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Force -Path $TempDir | Out-Null
        $ZipPath = Join-Path $TempDir $AssetName

        Write-Host "Downloading $DownloadUrl..."
        Invoke-WebRequest -Uri $DownloadUrl -OutFile $ZipPath -UseBasicParsing
        Expand-Archive -Path $ZipPath -DestinationPath $TempDir -Force

        foreach ($candidate in @(
            (Join-Path $TempDir "gsms-bell-agent.exe"),
            (Join-Path $TempDir "gsms-bell-agent-windows-x64.exe"),
            (Join-Path $TempDir "dist\gsms-bell-agent.exe")
        )) {
            if (Test-Path $candidate) {
                $BinaryPath = $candidate
                break
            }
        }

        if (-Not $BinaryPath) {
            Write-Error "Could not find gsms-bell-agent.exe inside $AssetName"
            exit 1
        }
    }

    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    Copy-Item -Force $BinaryPath $TargetExe

    $Action = New-ScheduledTaskAction -Execute $TargetExe -Argument "run"
    $Trigger = New-ScheduledTaskTrigger -AtLogOn
    $Settings = New-ScheduledTaskSettingsSet -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

    Register-ScheduledTask -TaskName "GSMS Bell Agent" -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
    Write-Host "Installed GSMS Bell Agent to $TargetExe and registered auto-start task."
    Write-Host "Run: & '$TargetExe' setup"
}
finally {
    if ($TempDir -and (Test-Path $TempDir)) {
        Remove-Item -Recurse -Force $TempDir -ErrorAction SilentlyContinue
    }
}
