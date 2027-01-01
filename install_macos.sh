#!/usr/bin/env bash
set -euo pipefail

REPO="guidasworld/gsms-bell-agent"
VERSION="latest"
PREFER_ZIP=0
BIN_SRC=""
TARGET_BIN="/usr/local/bin/gsms-bell-agent"
PLIST_PATH="$HOME/Library/LaunchAgents/com.guidasworld.gsms-bell-agent.plist"
ASSET_BASE="gsms-bell-agent-macos"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --version)
      VERSION="${2:?--version requires a tag (e.g. v1.0.0)}"
      shift 2
      ;;
    --repo)
      REPO="${2:?--repo requires owner/name}"
      shift 2
      ;;
    --zip)
      PREFER_ZIP=1
      shift
      ;;
    -h|--help)
      cat <<EOF
Usage: install_macos.sh [local_binary_path] [options]

Options:
  --version <tag>    Release tag to download (default: latest)
  --zip              Download .zip instead of .tar.gz
  --repo <owner/rep> GitHub repository (default: ${REPO})
  -h, --help         Show this help message
EOF
      exit 0
      ;;
    *)
      BIN_SRC="$1"
      shift
      ;;
  esac
done

TMP_DIR=""
cleanup() {
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

download_file() {
  local url="$1"
  local dest="$2"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$url" -o "$dest"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$dest" "$url"
  else
    echo "Error: Neither curl nor wget is installed." >&2
    exit 1
  fi
}

extract_zip() {
  local archive="$1"
  local dest="$2"
  if command -v unzip >/dev/null 2>&1; then
    unzip -q "$archive" -d "$dest"
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c "import zipfile, sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$archive" "$dest"
  else
    echo "Error: Neither unzip nor python3 is available to extract ${archive}." >&2
    exit 1
  fi
}

resolve_binary() {
  # 1. Explicit path passed by user
  if [[ -n "$BIN_SRC" ]]; then
    if [[ ! -f "$BIN_SRC" ]]; then
      echo "Binary not found at $BIN_SRC" >&2
      exit 1
    fi
    return
  fi

  # 2. Local pre-extracted binary fallback
  local candidate
  for candidate in "./gsms-bell-agent" "./dist/gsms-bell-agent" "./${ASSET_BASE}"; do
    if [[ -f "$candidate" ]]; then
      BIN_SRC="$candidate"
      echo "Using local binary: $BIN_SRC"
      return
    fi
  done

  # 3. Auto-download from GitHub Releases
  TMP_DIR="$(mktemp -d)"
  local base_url
  if [[ "$VERSION" == "latest" ]]; then
    base_url="https://github.com/${REPO}/releases/latest/download"
  else
    base_url="https://github.com/${REPO}/releases/download/${VERSION}"
  fi

  local use_zip="$PREFER_ZIP"
  if [[ "$use_zip" -eq 0 ]] && ! command -v tar >/dev/null 2>&1; then
    use_zip=1
  fi

  if [[ "$use_zip" -eq 1 ]]; then
    local archive="${TMP_DIR}/${ASSET_BASE}.zip"
    echo "Downloading ${base_url}/${ASSET_BASE}.zip..."
    download_file "${base_url}/${ASSET_BASE}.zip" "$archive"
    extract_zip "$archive" "$TMP_DIR"
  else
    local archive="${TMP_DIR}/${ASSET_BASE}.tar.gz"
    echo "Downloading ${base_url}/${ASSET_BASE}.tar.gz..."
    if ! download_file "${base_url}/${ASSET_BASE}.tar.gz" "$archive"; then
      echo "Fallback: trying ${base_url}/${ASSET_BASE}.zip..."
      archive="${TMP_DIR}/${ASSET_BASE}.zip"
      download_file "${base_url}/${ASSET_BASE}.zip" "$archive"
      extract_zip "$archive" "$TMP_DIR"
    else
      tar -xzf "$archive" -C "$TMP_DIR"
    fi
  fi

  for candidate in "${TMP_DIR}/gsms-bell-agent" "${TMP_DIR}/${ASSET_BASE}" "${TMP_DIR}/dist/gsms-bell-agent"; do
    if [[ -f "$candidate" ]]; then
      BIN_SRC="$candidate"
      return
    fi
  done

  echo "Error: Could not find gsms-bell-agent binary inside downloaded archive." >&2
  exit 1
}

resolve_binary

echo "Installing GSMS Bell Agent to $TARGET_BIN..."
launchctl unload "$PLIST_PATH" 2>/dev/null || true
sudo install -m 0755 "$BIN_SRC" "${TARGET_BIN}.new"
sudo mv -f "${TARGET_BIN}.new" "$TARGET_BIN"
sudo xattr -d com.apple.quarantine "$TARGET_BIN" 2>/dev/null || true

mkdir -p "$(dirname "$PLIST_PATH")"
cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.guidasworld.gsms-bell-agent</string>
  <key>ProgramArguments</key>
  <array>
    <string>${TARGET_BIN}</string>
    <string>run</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
</dict>
</plist>
EOF

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"

if ! command -v ffplay >/dev/null 2>&1; then
  echo "Tip: Install ffmpeg for best MP3/WAV playback & looping (e.g. brew install ffmpeg)."
fi

echo "Installed! Run 'gsms-bell-agent setup' if not yet configured."
