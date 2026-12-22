# dolphin-recent-folders

Shows your most used recent folders directly in Dolphin's sidebar, similar to Quick Access in Windows Explorer.

KDE already records which folders you visit. This script ranks them by usage and recency and adds the top 7 to the
end of "Places", below a divider. The list updates about 30 seconds after folder activity.

## Install

Needs KDE Plasma with systemd and Python 3. No root and no extra packages. Tested with Dolphin 25.12 on Plasma 6.6.

    git clone https://github.com/skjerns/dolphin-recent-folders.git
    cd dolphin-recent-folders
    ./install.sh

It runs from this directory, so keep it. If you move it, run `install.sh` again.

`./uninstall.sh` stops it and removes the added entries, including which ones you had hidden.

## Usage

- Settings (number of folders, recency weighting, divider, exclusions) are at the top of `dolphin_recent_folders.py`.
- To keep a folder off the list, right-click it and choose Hide. Other changes to these entries, such as removing or
  renaming them, are undone by the next update.
- `./dolphin_recent_folders.py --dry-run` prints the current list.
- Folders already in Places and hidden folders are skipped.

## Good to know

- Dolphin has no real separators: the divider is an ordinary entry that opens Home.
- The entries are in "Places" and not "Recent", because Dolphin ignores a folder's own view style for links in "Recent".
- It edits `~/.local/share/user-places.xbel`. A copy of the original is saved next to it as
  `user-places.xbel.before-recent-folders`.
- This relies on KDE internals, so a major KDE update could break it.

## License

[GPL-3.0](LICENSE)
