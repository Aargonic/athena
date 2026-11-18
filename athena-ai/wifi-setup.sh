#!/usr/bin/env bash
# Connects the NUC to Wi-Fi (its internet once the Ethernet port is the direct cable to the PC).
# nuc-setup.sh runs this; to (re)do it by hand, e.g. after changing your Wi-Fi password:
#   ssh -t athena@192.168.50.2 bash ~/athena-ai/wifi-setup.sh
# Pass --if-needed to skip when Wi-Fi is already connected.

set -euo pipefail
WIFI=$(ls /sys/class/net | grep -E '^wl' | head -1 || true)
CONF=/etc/netplan/80-athena-wifi.yaml

if [[ -z "$WIFI" ]]; then echo "No Wi-Fi adapter found on this machine."; exit 1; fi
has_ip() { ip -4 addr show "$WIFI" | grep -q inet; }
if [[ "${1:-}" == "--if-needed" ]] && has_ip; then echo "Wi-Fi already connected ($WIFI)."; exit 0; fi

echo "The NUC needs Wi-Fi for internet (its Ethernet port is the cable to the PC)."
read -rp "Wi-Fi name (SSID): " SSID
read -rsp "Wi-Fi password: " WPASS; echo
# Escape for a double-quoted YAML string.
esc() { local s=${1//\\/\\\\}; printf '%s' "${s//\"/\\\"}"; }
sudo install -m 600 /dev/null "$CONF"
sudo tee "$CONF" >/dev/null <<EOF
network:
  version: 2
  wifis:
    $WIFI:
      dhcp4: true
      optional: true
      access-points:
        "$(esc "$SSID")":
          password: "$(esc "$WPASS")"
EOF
unset WPASS
sudo netplan apply
echo -n "Waiting for Wi-Fi"
for _ in $(seq 1 30); do has_ip && break; echo -n .; sleep 1; done; echo
if has_ip; then
    echo -e "\e[32mWi-Fi connected: $(ip -4 -br addr show "$WIFI" | awk '{print $3}')\e[0m"
else
    echo -e "\e[33mWi-Fi didn't connect. Check the name and password, then run this again.\e[0m"; exit 1
fi
