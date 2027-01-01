#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="/opt/gsms-bell-agent"
BIN_SRC="${1:-./dist/gsms-bell-agent}"
SERVICE_NAME="gsms-bell-agent"

if [[ ! -f "$BIN_SRC" ]]; then
  echo "Binary not found at $BIN_SRC"
  exit 1
fi

echo "Installing GSMS Bell Agent to $INSTALL_DIR..."
sudo mkdir -p "$INSTALL_DIR"
sudo cp "$BIN_SRC" "$INSTALL_DIR/gsms-bell-agent"
sudo chmod +x "$INSTALL_DIR/gsms-bell-agent"
sudo ln -sf "$INSTALL_DIR/gsms-bell-agent" /usr/local/bin/gsms-bell-agent

mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/${SERVICE_NAME}.service" <<EOF
[Unit]
Description=GSMS Standalone Automated Bell Agent
After=network-online.target sound.target

[Service]
ExecStart=/usr/local/bin/gsms-bell-agent run
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload || true
systemctl --user enable --now "${SERVICE_NAME}.service" || true
echo "Installed! Run 'gsms-bell-agent setup' if not yet configured."
