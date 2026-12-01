#!/bin/bash
# Copies the NUC's whole system (the internal 500 GB NVMe) onto a new, bigger SSD plugged in by USB,
# so the new SSD can replace the old one inside the NUC.
#
#   sudo bash nuc-clone-ssd.sh
#
# The copy keeps the same partition and filesystem IDs, so /etc/fstab, GRUB and the NUC's boot entry
# all match the new drive without changes. Because the IDs are identical:
#   - don't reboot with both drives connected; swap the drive first, then boot;
#   - keep the old drive untouched as the way back (put it back in if the new one won't start).
# The root partition is made to fill the whole new drive. The old drive is only read, never written.
set -euo pipefail

SRC=/dev/nvme0n1
DST_ID=/dev/disk/by-id/usb-JMicron_PCIe_DD0000000000005E-0:0
ROOT_UUID=24b238f2-bb32-4b5d-a78e-5c91110b37b3
SERVICES="athena-server athena-router athena-kuma ollama"
MNT=/mnt/newssd

die() { echo "STOPPED: $*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || die "run it with sudo"

# --- Make sure we're copying FROM the running system TO the empty USB drive, and nothing else ---
[ -e "$DST_ID" ] || die "the new SSD (JMicron USB enclosure) isn't plugged in"
DST=$(readlink -f "$DST_ID")
[ "$DST" != "$SRC" ] || die "source and target are the same disk"
[ "$(findmnt -no SOURCE /)" = "${SRC}p2" ] || die "the running system isn't on ${SRC}p2"
[ "$(lsblk -dno TRAN "$DST")" = usb ] || die "$DST isn't the USB drive"
DST_BYTES=$(blockdev --getsize64 "$DST")
SRC_BYTES=$(blockdev --getsize64 "$SRC")
[ "$DST_BYTES" -gt "$SRC_BYTES" ] || die "$DST is not bigger than the current drive"
[ -z "$(lsblk -nro NAME "$DST" | tail -n +2)" ] || die "$DST already has partitions; not touching it"
[ -z "$(wipefs -n "$DST")" ] || die "$DST has data signatures on it; not touching it"
findmnt -rno SOURCE | grep -q "^$DST" && die "$DST is mounted"

echo "Copy FROM: $SRC  $(lsblk -dno SIZE,MODEL "$SRC")  (the running system, only read)"
echo "Copy TO:   $DST  $(lsblk -dno SIZE "$DST") in the USB enclosure  (EVERYTHING ON IT IS ERASED)"
echo "Athena's services on the NUC stop during the copy (a few minutes) and start again after."
read -r -p "Type ERASE to go ahead: " ok
[ "$ok" = ERASE ] || die "not confirmed"

restart() { umount "$MNT" 2>/dev/null || true; echo "Starting services again..."; systemctl start $SERVICES || true; }

# --- 1. Partition table: same layout and IDs, root partition grown to fill the drive ---
P2_START=$(sgdisk -i 2 "$SRC" | awk '/^First sector:/ {print $3}')
P2_GUID=$(sgdisk -i 2 "$SRC" | awk '/^Partition unique GUID:/ {print $4}')
sgdisk --replicate="$DST" "$SRC" >/dev/null
sgdisk -e "$DST" >/dev/null                     # move the backup table to the end of the bigger drive
sgdisk -d 2 -n "2:$P2_START:0" -t 2:8300 -u "2:$P2_GUID" "$DST" >/dev/null
partprobe "$DST"; udevadm settle
echo "Partitions made:"; lsblk -o NAME,SIZE,PARTUUID "$DST"

# --- 2. Boot partition: copied byte for byte (1 GB, only changes on updates) ---
dd if="${SRC}p1" of="${DST}1" bs=4M conv=fsync status=progress

# --- 3. System partition: new filesystem with the same ID, then copy the files ---
mkfs.ext4 -q -F -U "$ROOT_UUID" "${DST}2"
trap restart EXIT
echo "Stopping: $SERVICES"
systemctl stop $SERVICES
mkdir -p "$MNT"
mount "${DST}2" "$MNT"
# -x stays on the system partition (skips /proc, /sys, /dev, /run, /boot/efi contents); -AXH keeps
# permissions, extended attributes and hard links. The swap file is made fresh instead.
rsync -aAXHx --numeric-ids --info=progress2 --exclude=/swap.img / "$MNT"/ || [ $? = 24 ]  # 24 = a temp file vanished mid-copy
fallocate -l 4G "$MNT/swap.img"; chmod 600 "$MNT/swap.img"; mkswap -q "$MNT/swap.img"
sync

# --- 4. Check the copy ---
LEFT=$(rsync -aAXHxn --numeric-ids --delete --exclude=/swap.img --out-format='%n' / "$MNT"/ | grep -v '/$' | wc -l || true)
echo "Files that differ after the copy (logs written during it; should be a handful): $LEFT"
echo "New system partition ID: $(blkid -s UUID -o value "${DST}2")  (should be $ROOT_UUID)"
echo "Used on the copy: $(df -h --output=used "$MNT" | tail -1)   on the original: $(df -h --output=used / | tail -1)"
restart; trap - EXIT

cat <<'EOF'

DONE. Next:
  1. sudo poweroff
  2. Unplug the power. Open the NUC, take out the old SSD and fit the new one in the M.2 slot
     (and the RAM, if you're doing that now). Keep the old SSD safe and unplugged.
  3. Power on. A first start with new RAM can sit on a black screen for a minute or two while it
     tests the memory; that's normal.
  4. Tell Claude "check it".
If it won't start: put the old SSD back and everything is exactly as it was.
EOF
