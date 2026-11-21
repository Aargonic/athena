#!/usr/bin/env bash
# Sets up Athena on the NUC (Ubuntu Server): her always-on home.
#
# Normally started for you by deploy-to-nuc.ps1 on the gaming PC. To run it by hand:
#   bash ~/athena-ai/nuc-setup.sh
#
# What it does
#   1. System packages, Rust (for Athena's file library), OpenJarvis, Claude Code
#   2. Picks the NUC's own brain from its RAM (32 GB+ -> qwen3.5:35b-a3b, else qwen3.5:9b)
#   3. Installs Athena: personality, your profile and memories, AI team, brain router
#   4. Background services: Ollama keeps her brain loaded; the router uses the gaming
#      PC's brain over the cable whenever the PC is on ("power mode")
#   5. Firewall: only SSH is open, and only from the cable (and the PC that set this up)
#   6. Network (last): Wi-Fi for internet, Ethernet = direct cable to the PC (192.168.50.2)
#
# Safe to run again, e.g. after a RAM upgrade to switch to the bigger brain.

set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OJ="${OPENJARVIS_HOME:-$HOME/.openjarvis}"
VENV="$OJ/.venv"
STAMP="$(date +%Y%m%d-%H%M%S)"
PC_MODEL="qwen3.5:35b-a3b"
CABLE_IP="192.168.50.2"
PC_IP="192.168.50.1"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

step() { echo; echo -e "\e[36m==> $*\e[0m"; }
ok()   { echo -e "\e[32m$*\e[0m"; }
warn() { echo -e "\e[33m$*\e[0m"; }

if [[ $EUID -eq 0 ]]; then echo "Run this as your normal user (not with sudo); it asks for sudo when needed."; exit 1; fi
sudo -v   # ask for the password once up front

# --------------------------------------------------------------------------- 1
step "1/9  System packages"
sudo DEBIAN_FRONTEND=noninteractive apt-get update -q
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    curl git build-essential pkg-config python3 python3-venv ufw wpasupplicant jq

step "2/9  Rust (builds the file-library add-on)"
if ! command -v cargo >/dev/null; then
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal
    source "$HOME/.cargo/env"
else ok "Rust is installed"; fi

step "3/9  OpenJarvis (Athena's engine) and Ollama"
if [[ ! -x "$VENV/bin/jarvis" ]]; then
    curl -fsSL https://open-jarvis.github.io/OpenJarvis/install.sh | bash -s -- --no-analytics --no-bg-orchestrator
else ok "OpenJarvis is installed"; fi
echo "Building the file-library add-on and PDF reader (a few minutes the first time)..."
(cd "$OJ/src" && uv pip install --python "$VENV/bin/python" -e ./rust/crates/openjarvis-python pdfplumber)
# Voice for the HUD (speaking and listening). The CPU build of torch avoids ~3 GB of
# graphics-card libraries the NUC can't use.
(cd "$OJ/src" && uv pip install --python "$VENV/bin/python" torch --index-url https://download.pytorch.org/whl/cpu \
    && uv pip install --python "$VENV/bin/python" -e ".[voice,speech,server]")

# --------------------------------------------------------------------------- 2
step "4/9  Choosing the NUC's own brain"
RAM_GB=$(( $(grep MemTotal /proc/meminfo | awk '{print $2}') / 1024 / 1024 ))
if (( RAM_GB >= 30 )); then MODEL="qwen3.5:35b-a3b"; else MODEL="qwen3.5:9b"; fi
echo "This NUC has about ${RAM_GB} GB of RAM, so its own brain will be $MODEL."
(( RAM_GB < 30 )) && echo "(After upgrading to 32 GB or more, run this script again to switch to qwen3.5:35b-a3b.)"

# Keep the brain loaded between chats (no waiting for it to load).
sudo mkdir -p /etc/systemd/system/ollama.service.d
printf '[Service]\nEnvironment="OLLAMA_KEEP_ALIVE=-1"\n' | sudo tee /etc/systemd/system/ollama.service.d/athena.conf >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now ollama
sudo systemctl restart ollama
for _ in $(seq 1 30); do curl -s http://127.0.0.1:11434 >/dev/null && break; sleep 1; done
ollama pull "$MODEL"

# --------------------------------------------------------------------------- 3
step "5/9  Installing Athena"
mkdir -p "$OJ" "$HOME/AthenaWork" "$HOME/AthenaFiles"
install_file() {   # install_file NAME [keep-if-exists]
    local name="$1" keep="${2:-}" target="$OJ/$1" from="$SRC/$1"
    [[ -f "$SRC/personal/$name" ]] && from="$SRC/personal/$name"   # your exported profile
    if [[ -f "$target" ]]; then
        if [[ -n "$keep" ]]; then echo "Keeping existing $name"; return; fi
        cp "$target" "$target.bak-$STAMP"
    fi
    cp "$from" "$target"; echo "Installed $name"
}
for f in config.toml SOUL.md ai_team.py athena_router.py athena_brief.py athena_library.py; do install_file "$f"; done
for f in USER.md MEMORY.md; do install_file "$f" keep; done
if [[ ! -f "$SRC/personal/USER.md" ]]; then
    warn "No exported profile found. On the PC, run 'athena export' and deploy again to bring your profile over."
fi

# NUC settings: its own brain; talk to Ollama through the brain router (port 11435).
sed -i -E "s|^(\s*default_model\s*=\s*)\"[^\"]+\"|\1\"$MODEL\"|" "$OJ/config.toml"
sed -i -E '/^\[engine\.ollama\]/{n;s|^host\s*=.*|host = "http://127.0.0.1:11435"|}' "$OJ/config.toml"

# Router settings, including the PC's MAC address for "wake my gaming PC".
OLD_MAC=""
[[ -f "$OJ/router.json" ]] && OLD_MAC="$(jq -r '.pc_mac // ""' "$OJ/router.json")"
MAC="${PC_MAC:-$OLD_MAC}"
if [[ -z "$MAC" ]]; then read -rp "Gaming PC's cable MAC address (from cable-setup.ps1), or Enter to skip: " MAC; fi
jq -n --arg mac "$MAC" --arg pc "http://$PC_IP:11434" --arg pm "$PC_MODEL" \
    '{listen_port: 11435, local: "http://127.0.0.1:11434", pc: $pc, pc_model: $pm, pc_mac: $mac}' > "$OJ/router.json"

[[ -f "$OJ/library-folders.txt" ]] || printf '%s\n' \
    "# Folders Athena's library indexes (run: athena library). One full path per line." \
    "$HOME/AthenaFiles" > "$OJ/library-folders.txt"
[[ -f "$OJ/claude-folders.txt" ]] || printf '%s\n' \
    "# Folders Claude may read (and edit when you allow it). Subfolders included." \
    "$HOME/AthenaFiles" > "$OJ/claude-folders.txt"
jq -n --arg uv "$(command -v uv)" --arg team "$OJ/ai_team.py" \
    '[{name: "ai-team", command: $uv, args: ["run", "--script", $team]}]' > "$OJ/mcp-servers.json"
mkdir -p "$HOME/.local/bin"
install -m 755 "$SRC/athena.sh" "$HOME/.local/bin/athena"
ok "Athena installed. Drop files you want her to know about into ~/AthenaFiles."

# --------------------------------------------------------------------------- 4
step "6/9  API keys and Claude"
KEYS="$HOME/.config/athena/keys.env"
mkdir -p "$(dirname "$KEYS")"; touch "$KEYS"; chmod 600 "$KEYS"
for v in GEMINI_API_KEY GROQ_API_KEY OPENROUTER_API_KEY; do
    if grep -q "^$v=" "$KEYS"; then echo "$v is set"; continue; fi
    read -rsp "Paste your $v (Enter to skip): " k; echo
    [[ -n "$k" ]] && echo "$v=$k" >> "$KEYS"
done
if ! command -v claude >/dev/null; then curl -fsSL https://claude.ai/install.sh | bash; fi
warn "Sign in to Claude on the NUC once: run 'claude', type /login, open the link on your PC, then /exit."

# --------------------------------------------------------------------------- 5
step "7/9  Background services"
sudo tee /etc/systemd/system/athena-router.service >/dev/null <<EOF
[Unit]
Description=Athena brain router (uses the gaming PC's brain when it's on)
After=network-online.target ollama.service
Wants=network-online.target

[Service]
User=$USER
ExecStart=$VENV/bin/python $OJ/athena_router.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
sudo tee /etc/systemd/system/athena-preload.service >/dev/null <<EOF
[Unit]
Description=Load Athena's brain into memory at startup
After=ollama.service
Requires=ollama.service

[Service]
Type=oneshot
ExecStartPre=/bin/sh -c 'for i in \$\$(seq 1 60); do curl -s http://127.0.0.1:11434 >/dev/null && exit 0; sleep 1; done'
# Same settings as the router sends (athena_router.py LOCAL_OPTIONS), so the first chat
# doesn't reload the model: 16k context, all but 2 threads, batch 128.
ExecStart=/usr/bin/curl -s -m 900 http://127.0.0.1:11434/api/generate -d '{"model":"$MODEL","keep_alive":-1,"options":{"num_ctx":16384,"num_thread":$(( $(nproc) > 4 ? $(nproc) - 2 : 2 )),"num_batch":128}}'

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now athena-router
sudo systemctl enable athena-preload
# Her server as a service too: back by itself within seconds after a crash (step E).
sudo bash "$SRC/nuc-server-service.sh"
sudo systemctl restart athena-preload &   # loading the brain takes a while; don't wait
ok "Services installed: Athena starts by herself whenever the NUC powers on."

# --------------------------------------------------------------------------- 6
step "8/9  Firewall"
sudo ufw default deny incoming >/dev/null
sudo ufw default allow outgoing >/dev/null
sudo ufw allow from 192.168.50.0/24 to any port 22 proto tcp comment 'SSH over the cable' >/dev/null
SETUP_CLIENT="${SSH_CLIENT%% *}"
if [[ -n "$SETUP_CLIENT" && "$SETUP_CLIENT" != 192.168.50.* ]]; then
    sudo ufw allow from "$SETUP_CLIENT" to any port 22 proto tcp comment 'SSH from the setup PC' >/dev/null
fi
sudo ufw --force enable >/dev/null
ok "Firewall on: only SSH is open, and only from the cable${SETUP_CLIENT:+ and $SETUP_CLIENT}."

# --------------------------------------------------------------------------- 7
step "9/9  Network: Wi-Fi for internet, Ethernet = direct cable to the PC"
WIRED=$(ls /sys/class/net | grep -E '^(en|eth)' | head -1 || true)
WIFI=$(ls /sys/class/net | grep -E '^wl' | head -1 || true)
NEED_CABLE=1
ip -4 addr show "$WIRED" 2>/dev/null | grep -q "$CABLE_IP/" && NEED_CABLE=0

# Asks for Wi-Fi unless it's already connected. (Checking the netplan files for "wifis:"
# wasn't enough: the Ubuntu installer can write an empty Wi-Fi section of its own.)
if [[ -n "$WIFI" ]]; then bash "$SRC/wifi-setup.sh" --if-needed; fi

if (( NEED_CABLE )) && [[ -n "$WIRED" ]]; then
    sudo tee /etc/netplan/90-athena-cable.yaml >/dev/null <<EOF
network:
  version: 2
  ethernets:
    $WIRED:
      dhcp4: false
      addresses: [$CABLE_IP/24]
      optional: true
EOF
    sudo chmod 600 /etc/netplan/90-athena-cable.yaml
fi

echo
ok "Athena is set up on the NUC."
echo "  athena          chat with her (over SSH: ssh $USER@$CABLE_IP, then athena)"
echo "  athena power    is power mode (the gaming PC's brain) in use?"
echo "  athena check    test her AI team"
echo "  athena services check her background services"
if (( NEED_CABLE )) && [[ -n "$WIRED" ]]; then
    echo
    warn "LAST STEP: in a few seconds the Ethernet port switches to the direct-cable address $CABLE_IP."
    warn "If you're connected through it, this session will drop. That's expected:"
    warn "  1. Move the NUC's Ethernet cable from the router to the gaming PC."
    warn "  2. On the PC: ssh $USER@$CABLE_IP"
    sudo systemd-run --on-active=8 --unit=athena-cable-switch /usr/sbin/netplan apply >/dev/null
fi
