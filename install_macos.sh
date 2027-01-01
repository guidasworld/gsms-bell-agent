#!/usr/bin/env bash
set -euo pipefail

BIN_SRC="${1:-./dist/gsms-bell-agent}"
TARGET_BIN="/usr/local/bin/gsms-bell-agent"
PLIST_PATH="$HOME/Library/LaunchAgents/com.guidasworld.gsms-bell-agent.plist"

if [[ ! -f "$BIN_SRC" ]]; then
  echo "Binary not found at $BIN_SRC"
  exit 1
fi

echo "Installing GSMS Bell Agent to $TARGET_BIN..."
sudo cp "$BIN_SRC" "$TARGET_BIN"
sudo chmod +x "$TARGET_BIN"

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
echo "Installed! Run 'gsms-bell-agent setup' if not yet configured."
