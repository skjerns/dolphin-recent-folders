#!/bin/bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
systemctl --user disable --now dolphin-recent-folders.path dolphin-recent-folders.service || true
rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/dolphin-recent-folders."{path,service}
systemctl --user daemon-reload
/usr/bin/python3 dolphin_recent_folders.py --remove
echo "Uninstalled."
