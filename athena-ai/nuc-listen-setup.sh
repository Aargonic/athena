#!/usr/bin/env bash
# Athena's ears on the NUC (athena_listen.py): run once, with sudo, on the NUC.
#
#   sudo bash ~/athena-ai/nuc-listen-setup.sh            set up and start
#   sudo bash ~/athena-ai/nuc-listen-setup.sh --remove   stop and remove (the mic is free again)
#
# What it does:
#   1. Installs alsa-utils from Ubuntu (arecord/aplay; about 4-5 MB with its libraries).
#   2. Adds the athena user to the "audio" group, so the service may open the microphone.
#   3. Installs and starts the athena-listen service (runs as athena, restarts by itself).
# Turn the microphone off any time without sudo:  touch ~/.openjarvis/LISTEN_OFF
set -euo pipefail

USER_NAME=athena
HOME_DIR=/home/$USER_NAME
UNIT=/etc/systemd/system/athena-listen.service

if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo: sudo bash $0" >&2
  exit 1
fi

if [[ "${1:-}" == "--remove" ]]; then
  systemctl disable --now athena-listen 2>/dev/null || true
  rm -f "$UNIT"
  systemctl daemon-reload
  echo "athena-listen removed. (alsa-utils and the audio group are left in place.)"
  exit 0
fi

echo "== 1/3 alsa-utils"
apt-get install -y alsa-utils

echo "== 2/3 audio group"
usermod -aG audio "$USER_NAME"

echo "== 3/3 service"
cat > "$UNIT" <<EOF
[Unit]
Description=Athena's ears: the microphone on the NUC ("Athena, ...")
After=network-online.target athena-server.service
Wants=network-online.target

[Service]
User=$USER_NAME
SupplementaryGroups=audio
Environment=HF_HUB_OFFLINE=1
ExecStart=$HOME_DIR/.openjarvis/.venv/bin/python $HOME_DIR/.openjarvis/athena_listen.py
Restart=always
RestartSec=5
Nice=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now athena-listen
sleep 3
systemctl --no-pager --lines=3 status athena-listen || true
echo
echo "Done. Say \"Athena, switch on the PC\" near the microphone to try it."
