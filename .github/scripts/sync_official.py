#!/usr/bin/env python3
"""
Import new upstream KeePass 2.x source releases into the 'official' branch.

Release announcements are taken from the KeePass SourceForge news feed. For
each 2.x release newer than the one at HEAD of the given repository, the
source zip is downloaded from SourceForge, the working tree is replaced with
its contents, and a commit "KeePass <version>" is created with Dominik Reichl
as author and the announcement's publication time as author date.

Usage: sync_official.py [--dry-run] <path-to-official-checkout>
"""

import argparse
import datetime
import email.utils
import io
import os
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

FEED_URL = "https://sourceforge.net/p/keepass/news/feed"
ZIP_URL = (
    "https://sourceforge.net/projects/keepass/files/"
    "KeePass%202.x/{v}/KeePass-{v}-Source.zip/download"
)
AUTHOR_NAME = "Dominik Reichl"
AUTHOR_EMAIL = "dominik.reichl@t-online.de"
USER_AGENT = "KeePass2.x-official-sync"

TITLE_RE = re.compile(r"^KeePass:\s*(2\.\d+(?:\.\d+)*)\s+released$")
SUBJECT_RE = re.compile(r"^KeePass (2\.\d+(?:\.\d+)*)$")


def vtuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in v.split("."))


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def git(repo: str, *args: str, env: dict | None = None) -> str:
    return subprocess.run(
        ["git", "-C", repo, "-c", "core.autocrlf=false", *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    ).stdout.strip()


def current_version(repo: str) -> str:
    subject = git(repo, "log", "-1", "--format=%s")
    m = SUBJECT_RE.match(subject)
    if not m:
        sys.exit(f"error: cannot determine version from HEAD subject {subject!r}")
    return m.group(1)


def releases() -> list[tuple[str, str]]:
    """Returns (version, ISO 8601 date) for each 2.x release in the feed."""
    root = ET.fromstring(fetch(FEED_URL))
    found = {}
    for item in root.iter("item"):
        m = TITLE_RE.match((item.findtext("title") or "").strip())
        if not m:
            continue
        date = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
        if date.tzinfo is None:
            # The feed uses "-0000", which parses as naive but means UTC.
            date = date.replace(tzinfo=datetime.timezone.utc)
        found[m.group(1)] = date.isoformat()
    return sorted(found.items(), key=lambda r: vtuple(r[0]))


def import_release(repo: str, version: str, date: str) -> None:
    print(f"Downloading KeePass {version} source...", flush=True)
    data = fetch(ZIP_URL.format(v=version))
    if not zipfile.is_zipfile(io.BytesIO(data)):
        sys.exit(f"error: download for {version} is not a zip file")

    # Replace the entire tree so that removed/renamed upstream files go away.
    git(repo, "rm", "-rq", "--ignore-unmatch", ".")
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        zf.extractall(repo)
    git(repo, "add", "-A")

    if not git(repo, "status", "--porcelain"):
        print(f"KeePass {version}: no changes, skipping")
        return

    env = dict(
        os.environ,
        GIT_AUTHOR_NAME=AUTHOR_NAME,
        GIT_AUTHOR_EMAIL=AUTHOR_EMAIL,
        GIT_AUTHOR_DATE=date,
    )
    git(repo, "commit", "-q", "-m", f"KeePass {version}", env=env)
    print(f"Committed KeePass {version} ({date}): {git(repo, 'rev-parse', 'HEAD')}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("repo", help="path to a checkout of the official branch")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # Files must be committed byte-for-byte as in the upstream zip (CRLF line
    # endings etc.). core.autocrlf=false is passed to every git command, and
    # info/attributes (highest precedence) disables any text/eol conversion or
    # filters even if upstream ever ships a .gitattributes file.
    info = git(args.repo, "rev-parse", "--git-path", "info")
    os.makedirs(os.path.join(args.repo, info), exist_ok=True)
    with open(os.path.join(args.repo, info, "attributes"), "w") as f:
        f.write("* -text -filter -ident\n")

    have = current_version(args.repo)
    print(f"official branch is at KeePass {have}")

    new = [r for r in releases() if vtuple(r[0]) > vtuple(have)]
    if not new:
        print("Nothing to do.")
        return

    for version, date in new:
        if args.dry_run:
            print(f"Would import KeePass {version} ({date})")
        else:
            import_release(args.repo, version, date)


if __name__ == "__main__":
    main()
