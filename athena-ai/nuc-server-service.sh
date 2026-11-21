#!/usr/bin/env bash
# Run Athena's server on the NUC as a system service, so it restarts by itself within
# seconds if it ever crashes, and starts at boot (step E: before this, a crashed server
# stayed down until the PC app started it again).
#
#   sudo bash ~/athena-ai/nuc-server-service.sh            # install and start
#   sudo bash ~/athena-ai/nuc-server-service.sh --remove   # back to the old way
set -euo pipefail
USER_NAME="${SUDO_USER:-athena}"
HOME_DIR="$(getent passwd "$USER_NAME" | cut -d: -f6)"
UNIT=/etc/systemd/system/athena-server.service

if [[ "${1:-}" == "--remove" ]]; then
    systemctl disable --now athena-server 2>/dev/null || true
    rm -f "$UNIT"; systemctl daemon-reload
    echo "Removed. Athena's server is started by the PC app again (athena serve)."; exit 0
fi

cat > "$UNIT" <<EOF
[Unit]
Description=Athena's server (chat, tools, voice) for the PC app
After=network-online.target ollama.service athena-router.service
Wants=network-online.target
# A crash loop shouldn't spin forever: at most 10 restarts in 5 minutes.
StartLimitIntervalSec=300
StartLimitBurst=10

[Service]
User=$USER_NAME
WorkingDirectory=$HOME_DIR
ExecStart=$HOME_DIR/.local/bin/athena serve-foreground
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
# The server the app started the old way holds port 8000; stop it so the service can take over.
pkill -u "$USER_NAME" -f '[j]arvis serve --host 127.0.0.1' || true
sleep 2
systemctl enable --now athena-server
for _ in $(seq 1 120); do ss -ltn | grep -q '127.0.0.1:8000 ' && break; sleep 1; done
systemctl is-active athena-server && ss -ltn | grep -q '127.0.0.1:8000 ' \
    && echo "Athena's server now runs as a service and restarts by itself." \
    || { echo "It didn't come up; see: journalctl -u athena-server -n 50"; exit 1; }
