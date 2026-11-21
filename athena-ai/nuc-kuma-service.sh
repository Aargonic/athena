#!/usr/bin/env bash
# Run Uptime Kuma on the NUC as a system service: the outside observer for step E. It watches
# Athena's server, the brain router, both brains and the internet, and keeps a record of every
# outage, separate from Athena herself.
#
# It listens on the NUC itself only (127.0.0.1:3001). The PC app's link forwards it, so on the
# PC it's at http://localhost:3001 while the app is open.
#
# Install first (no sudo): Node 22 in ~/.local/opt/node, Uptime Kuma in ~/uptime-kuma
# (see docs/STEP-E.md). Then:
#   sudo bash ~/athena-ai/nuc-kuma-service.sh            # install and start
#   sudo bash ~/athena-ai/nuc-kuma-service.sh --remove   # stop and remove the service
set -euo pipefail
USER_NAME="${SUDO_USER:-athena}"
HOME_DIR="$(getent passwd "$USER_NAME" | cut -d: -f6)"
UNIT=/etc/systemd/system/athena-kuma.service

if [[ "${1:-}" == "--remove" ]]; then
    systemctl disable --now athena-kuma 2>/dev/null || true
    rm -f "$UNIT"; systemctl daemon-reload
    echo "Removed. Its files are still in $HOME_DIR/uptime-kuma."; exit 0
fi

[[ -x "$HOME_DIR/.local/opt/node/bin/node" && -f "$HOME_DIR/uptime-kuma/server/server.js" ]] \
    || { echo "Node or Uptime Kuma isn't installed in $HOME_DIR yet."; exit 1; }
install -d -m 700 -o "$USER_NAME" -g "$USER_NAME" "$HOME_DIR/uptime-kuma/data"

cat > "$UNIT" <<EOF
[Unit]
Description=Uptime Kuma: watches Athena's parts and records every outage
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=300
StartLimitBurst=10

[Service]
User=$USER_NAME
WorkingDirectory=$HOME_DIR/uptime-kuma
Environment=UPTIME_KUMA_HOST=127.0.0.1
Environment=UPTIME_KUMA_PORT=3001
Environment=UPTIME_KUMA_DB_TYPE=sqlite
Environment=DATA_DIR=$HOME_DIR/uptime-kuma/data/
Environment=NODE_ENV=production
ExecStart=$HOME_DIR/.local/opt/node/bin/node server/server.js
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now athena-kuma
for _ in $(seq 1 60); do ss -ltn | grep -q '127.0.0.1:3001 ' && break; sleep 1; done
systemctl is-active athena-kuma && ss -ltn | grep -q '127.0.0.1:3001 ' \
    && echo "Uptime Kuma is running and starts at boot (NUC only, port 3001)." \
    || { echo "It didn't come up; see: journalctl -u athena-kuma -n 50"; exit 1; }
