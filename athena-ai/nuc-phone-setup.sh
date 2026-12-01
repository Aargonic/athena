#!/bin/bash
# Phone access to Athena, private to your Tailscale: run once on the NUC.
#
#   sudo bash nuc-phone-setup.sh            set it up
#   sudo bash nuc-phone-setup.sh --remove   take it away again (Tailscale itself stays)
#
# 1. Installs Tailscale from tailscale.com's official package repository (if missing).
# 2. Installs the athena-phone service (athena_phone.py on 127.0.0.1:8090, as user athena).
# 3. Joins the NUC to your Tailscale as "athena": it prints a sign-in link; open it and approve.
#    --accept-dns=false keeps the NUC's own DNS settings as they are.
# 4. `tailscale serve` (NOT funnel) gives it https://athena.<your tailnet>.ts.net, reachable only
#    from devices signed in to your Tailscale.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run it with sudo."; exit 1; }
USER_NAME=${SUDO_USER:-athena}
HOME_DIR=$(getent passwd "$USER_NAME" | cut -d: -f6)
UNIT=/etc/systemd/system/athena-phone.service

if [ "${1:-}" = "--remove" ]; then
    tailscale serve --https=443 off 2>/dev/null || true
    systemctl disable --now athena-phone 2>/dev/null || true
    rm -f "$UNIT"; systemctl daemon-reload
    echo "Phone access removed. (Tailscale is still installed; 'sudo tailscale down' disconnects it.)"
    exit 0
fi

[ -f "$HOME_DIR/.openjarvis/athena_phone.py" ] || { echo "Missing $HOME_DIR/.openjarvis/athena_phone.py"; exit 1; }
[ -f "$HOME_DIR/.config/athena/phone.json" ] || { echo "Missing $HOME_DIR/.config/athena/phone.json (who may connect)"; exit 1; }

if ! command -v tailscale >/dev/null; then
    echo "== Installing Tailscale (official repository)"
    curl -fsSL https://tailscale.com/install.sh | sh
fi

echo "== Installing the athena-phone service"
cat > "$UNIT" <<EOF
[Unit]
Description=Athena's phone gateway (interface + four calls to her server, Tailscale users only)
After=network-online.target athena-server.service
Wants=network-online.target

[Service]
User=$USER_NAME
ExecStart=/usr/bin/python3 $HOME_DIR/.openjarvis/athena_phone.py
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now athena-phone

echo "== Joining your Tailscale as 'athena' (open the link it prints and approve)"
tailscale up --hostname=athena --accept-dns=false
tailscale serve --bg --https=443 http://127.0.0.1:8090
NAME=$(tailscale status --json | python3 -c "import json,sys; print(json.load(sys.stdin)['Self']['DNSName'].rstrip('.'))")
echo
echo "DONE. On your phone: install the Tailscale app, sign in with the same account, then open"
echo "    https://$NAME/?via=phone"
echo "and use the browser's menu > Add to Home screen."
