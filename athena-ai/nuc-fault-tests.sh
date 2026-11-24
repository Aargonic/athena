#!/usr/bin/env bash
# Two fixed fault tests for step E that Claude may run without your password, and nothing else.
#
#   athena-wifi-test   Wi-Fi (wlo1) off for 120 s, then back on by itself
#   athena-cable-test  the cable port to the PC (enp114s0) off for 60 s, then back on by itself
#
# Both are owned by root, so nobody else can change what they do. The sudo rule allows exactly
# these two commands with no arguments, for the athena account. Each test runs as a systemd job,
# so it finishes (and the network comes back) even if the SSH session that started it drops.
#
#   sudo bash ~/athena-ai/nuc-fault-tests.sh            # install
#   sudo bash ~/athena-ai/nuc-fault-tests.sh --remove   # take the scripts and the rule away
set -euo pipefail
USER_NAME="${SUDO_USER:-athena}"
RULE=/etc/sudoers.d/athena-fault-tests
WIFI=/usr/local/sbin/athena-wifi-test
CABLE=/usr/local/sbin/athena-cable-test

if [[ "${1:-}" == "--remove" ]]; then
    rm -f "$RULE" "$WIFI" "$CABLE"
    echo "Removed: the two test scripts and their sudo rule."; exit 0
fi

for dev in wlo1 enp114s0; do
    ip link show "$dev" >/dev/null 2>&1 || { echo "No network device $dev on this machine; nothing installed."; exit 1; }
done

make_test() {  # path, unit name, device, seconds
    cat > "$1" <<EOF
#!/bin/sh
# Step E fault test: $3 off for $4 s, then back on by itself (installed by nuc-fault-tests.sh).
exec systemd-run --quiet --collect --unit=$2 /bin/sh -c 'ip link set $3 down; sleep $4; ip link set $3 up; sleep 2; networkctl reconfigure $3 || true'
EOF
    chown root:root "$1"
    chmod 755 "$1"
}
make_test "$WIFI" athena-wifi-test wlo1 120
make_test "$CABLE" athena-cable-test enp114s0 60

# "" after a command means: no arguments allowed.
TMP="$(mktemp)"
printf '%s ALL=(root) NOPASSWD: %s "", %s ""\n' "$USER_NAME" "$WIFI" "$CABLE" > "$TMP"
visudo -cf "$TMP" >/dev/null || { rm -f "$TMP"; echo "The sudo rule didn't validate; nothing changed."; exit 1; }
install -m 440 -o root -g root "$TMP" "$RULE"
rm -f "$TMP"
echo "Installed. $USER_NAME may now run, without a password, only:"
echo "  sudo $WIFI"
echo "  sudo $CABLE"
