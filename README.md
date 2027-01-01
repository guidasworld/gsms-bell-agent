# GSMS Bell Agent (`gsms-bell-agent`)

Standalone, cross-platform automated school bell agent for **Linux**, **Windows**, and **macOS**.
Connects to any Guidasworld School Management System (GSMS) Cloud Gateway or demo portal using a dedicated least-privilege **`bell_sync_api_key`**.

## One-Line Install (Auto-Downloads from GitHub Releases)

- **Linux:**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/guidasworld/gsms-bell-agent/main/install_linux.sh | bash
  ```
  *(Pass `--zip` to force `.zip` instead of `.tar.gz`, or `--version v1.0.0` to pin a release.)*

- **macOS:**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/guidasworld/gsms-bell-agent/main/install_macos.sh | bash
  ```

- **Windows (PowerShell):**
  ```powershell
  iwr -useb https://raw.githubusercontent.com/guidasworld/gsms-bell-agent/main/install_windows.ps1 | iex
  ```

### Manual Download (`.tar.gz` or `.zip`)
Download the latest release archive from [GitHub Releases](https://github.com/guidasworld/gsms-bell-agent/releases/latest):
- **Linux:** `gsms-bell-agent-linux-x64.tar.gz` or `gsms-bell-agent-linux-x64.zip`
- **macOS:** `gsms-bell-agent-macos.tar.gz` or `gsms-bell-agent-macos.zip`
- **Windows:** `gsms-bell-agent-windows-x64.zip`

Extract it and run the installer (`./install_linux.sh`, `./install_macos.sh`, or `.\install_windows.ps1`). The installer automatically picks up the local `gsms-bell-agent` binary if present.

## Quick Start (From Source)

```bash
pip install -r requirements.txt
python -m bell_agent.cli setup \
  --cloud-url https://app.yourschool.com \
  --bell-key bell_xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
python -m bell_agent.cli run
```

## Commands

| Command | Description |
| :--- | :--- |
| `gsms-bell-agent setup` | Interactive setup wizard (URL, Bell Sync API Key, optional demo slug). |
| `gsms-bell-agent run` | Starts the offline-first scheduler, cloud sync loop, heartbeat, and remote command listener. |
| `gsms-bell-agent sync-now` | Forces an immediate two-way sync of schedules, holidays, themes, and audio files. |
| `gsms-bell-agent status` | Shows sync version, active schedule, next bell time, and queued offline pushes. |
| `gsms-bell-agent logs [-n N] [-f]` | View trailing logs or stream live logs (like `tail -f`) on Linux, macOS, and Windows. |
| `gsms-bell-agent test-bell` | Plays a local chime to verify PA speaker output. |

## Audio Requirements
- Recommended on all OSes: **`ffmpeg`** (`ffplay` on PATH) for MP3/WAV playback and looping.
- Built-in fallbacks: `paplay`/`aplay` (Linux), `afplay` (macOS), PowerShell `SoundPlayer`/`WMPlayer` (Windows).

## CI & Builds
- **GitHub Actions (Primary — Linux, Windows `.exe`, macOS; `.tar.gz` + `.zip`):** `.github/workflows/build-bell-agent.yml`
- **Codemagic (Fallback — macOS & Linux; `.tar.gz` + `.zip`):** `codemagic.yaml`
