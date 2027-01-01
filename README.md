# GSMS Bell Agent (`gsms-bell-agent`)

Standalone, cross-platform automated school bell agent for **Linux**, **Windows**, and **macOS**.
Connects to any Guidasworld School Management System (GSMS) Cloud Gateway or demo portal using a dedicated least-privilege **`bell_sync_api_key`**.

## Quick Start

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
| `gsms-bell-agent test-bell` | Plays a local chime to verify PA speaker output. |

## Audio Requirements
- Recommended on all OSes: **`ffmpeg`** (`ffplay` on PATH) for MP3/WAV playback and looping.
- Built-in fallbacks: `paplay`/`aplay` (Linux), `afplay` (macOS), PowerShell `SoundPlayer`/`WMPlayer` (Windows).

## CI & Builds
- **GitHub Actions (Primary — Linux, Windows `.exe`, macOS):** `.github/workflows/build-bell-agent.yml`
- **Codemagic (Fallback — macOS & Linux):** `codemagic.yaml`
