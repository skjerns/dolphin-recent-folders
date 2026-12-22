#!/usr/bin/python3
"""Show frequently/recently used folders directly in Dolphin's sidebar.

Reads KDE's folder usage statistics and appends the top folders to the
"Places" section of the Places panel (user-places.xbel).
"""
import argparse
import fnmatch
import hashlib
import os
import re
import sqlite3
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit
from xml.sax.saxutils import escape, quoteattr

# ---- settings ---------------------------------------------------------------
MAX_FOLDERS = 7        # number of folders to show
HALF_LIFE_DAYS = 7     # lower = favour recent folders, higher = favour frequent ones
SEPARATOR = "───────"  # divider above the folders, "" for none
SEPARATOR_ICON = "folder-black"
EXCLUDE = []           # path patterns never to show, e.g. ["/tmp/*", "*/node_modules*"]
# -----------------------------------------------------------------------------

DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
DATABASE = DATA / "kactivitymanagerd/resources/database"
PLACES = DATA / "user-places.xbel"
TAG = "dolphin-recent-folders"
SEPARATOR_ID = "<ID>recent-folder/separator</ID>"
BOOKMARK = re.compile(r"[ \t]*<bookmark\b[^>]*>.*?</bookmark>[ \t]*\n?", re.S)


def is_ours(block):
    return f"<{TAG}>" in block


def folder_of(block):
    """Local folder a bookmark points to, or None."""
    href = ET.fromstring(re.sub(r"</?[\w-]+:[^>]*>", "", block)).get("href", "")
    url = urlsplit(href)
    if url.scheme == "file":
        return os.path.normpath(unquote(url.path))
    if url.scheme == "recentlyused":
        return parse_qs(url.query).get("path", [None])[0]
    return None


def usable(path):
    return (
        path != "/"
        and not any(part.startswith(".") for part in Path(path).parts)
        and not any(fnmatch.fnmatch(path, pattern) for pattern in EXCLUDE)
        and os.path.isdir(path)
    )


def ranked_folders(skip):
    """Top folders by usage score, decayed by the time since the last visit."""
    db = sqlite3.connect(f"{DATABASE.as_uri()}?mode=ro", uri=True, timeout=10)
    try:
        rows = db.execute(
            """SELECT s.targettedResource, SUM(s.cachedScore), MAX(s.lastUpdate)
               FROM ResourceScoreCache s
               JOIN ResourceInfo i ON i.targettedResource = s.targettedResource
               WHERE s.initiatingAgent IN ('org.kde.dolphin', 'dolphin')
                 AND s.targettedResource LIKE '/%'
                 AND i.mimetype = 'inode/directory'
               GROUP BY s.targettedResource"""
        ).fetchall()
    finally:
        db.close()

    now = time.time()

    def rank(row):
        _, score, last = row
        age_days = max(0, now - last) / 86400
        return (score + 1) * 0.5 ** (age_days / HALF_LIFE_DAYS)

    result = []
    for path, _, _ in sorted(rows, key=rank, reverse=True):
        path = os.path.normpath(path)
        if path not in skip and path not in result and usable(path):
            result.append(path)
            if len(result) == MAX_FOLDERS:
                break
    return result


def labels(paths):
    names = [os.path.basename(p) for p in paths]
    return [
        f"{n} ({os.path.basename(os.path.dirname(p)) or '/'})" if names.count(n) > 1 else n
        for p, n in zip(paths, names)
    ]


def make_bookmark(path, label, ident=None, icon="inode-directory"):
    # Plain folder links always land in the "Places" section. recentlyused:/ links
    # would land in "Recent", but Dolphin then ignores the folder's own view style.
    href = f"file://{quote(path)}"
    ident = ident or hashlib.md5(path.encode()).hexdigest()[:12]
    return f""" <bookmark href={quoteattr(href)}>
  <title>{escape(label)}</title>
  <info>
   <metadata owner="http://freedesktop.org">
    <bookmark:icon name="{icon}"/>
   </metadata>
   <metadata owner="http://www.kde.org">
    <ID>recent-folder/{ident}</ID>
    <{TAG}>true</{TAG}>
   </metadata>
  </info>
 </bookmark>
"""


def signature(blocks):
    """Content of our entries, independent of formatting changes made by KDE."""
    icons = [re.search(r'<bookmark:icon [^>]*name="([^"]*)"', b) for b in blocks]
    elements = [ET.fromstring(re.sub(r"</?[\w-]+:[^>]*>", "", b)) for b in blocks]
    return [(e.get("href", "").split(":")[0], folder_of(b), e.findtext("title"), i and i[1])
            for e, b, i in zip(elements, blocks, icons)]


def update(text, remove=False):
    """Return (new file content, folders shown)."""
    blocks = BOOKMARK.findall(text)
    ours = [b for b in blocks if is_ours(b)]
    # entries hidden by the user ("Hide" in the context menu) stay hidden
    hidden = [b for b in ours if "<IsHidden>true</IsHidden>" in b]
    shown = [b for b in ours if b not in hidden]

    folders = []
    if not remove:
        skip = {folder_of(b) for b in blocks if not is_ours(b)}
        skip |= {folder_of(b) for b in hidden}
        folders = ranked_folders(skip)
        new = [make_bookmark(p, l) for p, l in zip(folders, labels(folders))]
        if SEPARATOR and new and not any(SEPARATOR_ID in b for b in hidden):
            # Dolphin has no real separators; this is an entry that opens Home
            new.insert(0, make_bookmark(str(Path.home()), SEPARATOR, "separator", SEPARATOR_ICON))
        # places added by the user later end up below our entries: move ours down again
        at_end = all(is_ours(b) for b in blocks[len(blocks) - len(ours):])
        if at_end and signature(shown) == signature(new):
            return text, folders

    text = BOOKMARK.sub(lambda m: "" if is_ours(m[0]) else m[0], text)
    if not remove:
        ends = [match.end() for match in BOOKMARK.finditer(text)]
        anchor = ends[-1] if ends else text.rindex("</xbel>")
        text = text[:anchor] + "".join(new + hidden) + text[anchor:]
    return text, folders


def write_atomic(path, data, expected):
    path = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, path.stat().st_mode & 0o777)
        if path.read_bytes() != expected:
            sys.exit("places file changed in the meantime, nothing written")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="only print the folders")
    parser.add_argument("--remove", action="store_true", help="remove all added entries")
    parser.add_argument("--places", type=Path, default=PLACES, help="places file to edit")
    args = parser.parse_args()

    old = args.places.read_bytes()
    ET.fromstring(old)  # refuse to touch a broken file
    text, folders = update(old.decode("utf-8"), args.remove)
    new = text.encode("utf-8")
    ET.fromstring(new)

    if args.dry_run:
        for folder, label in zip(folders, labels(folders)):
            print(f"{label:35} {folder}")
    elif new != old:
        write_atomic(args.places, new, old)
        print("removed" if args.remove else "updated: " + ", ".join(labels(folders)))


if __name__ == "__main__":
    main()
