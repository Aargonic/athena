#!/usr/bin/env bash
# Creates the "hslab" user on the NUC for trying Hindsight (or other new code) away from Athena.
#   sudo bash ~/nuc-hslab-user.sh            create it
#   sudo bash ~/nuc-hslab-user.sh --remove   delete the user, its home and the rule
#
# hslab can't read athena's home (750, and hslab isn't in the athena group), so it can't see
# Athena's server key, config or logs. The one rule added lets athena run commands AS hslab
# (not as root), so Claude can drive the trial without your password.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
RULE=/etc/sudoers.d/hslab

if [ "${1:-}" = "--remove" ]; then
  pkill -u hslab || true
  userdel -r hslab 2>/dev/null || true
  rm -f "$RULE"
  echo "hslab removed."
  exit 0
fi

id hslab >/dev/null 2>&1 || useradd -m -s /bin/bash hslab
chmod 700 /home/hslab
echo 'athena ALL=(hslab) NOPASSWD: ALL' > "$RULE.tmp"
chmod 440 "$RULE.tmp"
visudo -cf "$RULE.tmp" >/dev/null
mv "$RULE.tmp" "$RULE"
stat -c '%a' /home/athena | grep -q '^7[0-5]0$' || echo "WARNING: /home/athena is readable by others"
echo "hslab ready. athena can run: sudo -u hslab -i <command>"
