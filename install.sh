#!/bin/bash
# Installs for the current user only; no root needed. Safe to run again.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
data="${XDG_DATA_HOME:-$HOME/.local/share}"
places="$data/user-places.xbel"
units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

fail() { echo "Error: $1" >&2; exit 1; }
[ "$(id -u)" -ne 0 ] || fail "run this as your normal user, not as root."
[ -x /usr/bin/python3 ] || fail "/usr/bin/python3 is missing."
systemctl --user show-environment >/dev/null 2>&1 || fail "no systemd user session found."
[ -f "$places" ] || fail "$places not found. Open Dolphin once, then try again."
[ -f "$data/kactivitymanagerd/resources/database" ] || fail "KDE's activity database was not found."
/usr/bin/python3 dolphin_recent_folders.py --dry-run >/dev/null || fail "the script does not work with this KDE version."

[ -e "$places.before-recent-folders" ] || cp -p "$places" "$places.before-recent-folders"
mkdir -p "$units"
for unit in dolphin-recent-folders.service dolphin-recent-folders.path; do
    sed "s|@DIR@|$PWD|" "$unit" > "$units/$unit"
done
systemctl --user daemon-reload
systemctl --user enable --quiet dolphin-recent-folders.service dolphin-recent-folders.path
systemctl --user restart dolphin-recent-folders.path
/usr/bin/python3 dolphin_recent_folders.py
echo "Installed. The folders are at the end of \"Places\" in Dolphin's sidebar."
