#!/usr/bin/env python3
"""Local context export pilot: print allowlisted root files from HEAD.

Fixed allowlist: AGENTS.md and README.md, read as git blobs -- never the
working tree -- so uncommitted edits stay private.  Each blob is read by
the exact object ID recorded in the ls-tree snapshot used for
validation, never by re-resolving HEAD, so a commit that moves HEAD
mid-run cannot desynchronize validated metadata from exported content.
Output is stdout only, preceded by a manual-redaction warning; no
network, no file writes, no workflow activation.  Rejects missing,
symlink, non-blob, binary (NUL byte), over-limit, invalid UTF-8 and
unsafe terminal control character entries, exporting nothing (exit 1).

Git subprocesses run with GIT_NO_LAZY_FETCH=1: git must not lazily
fetch missing objects over the network, so the pilot stays offline.  In
a partial or shallow clone whose HEAD blobs are not present locally,
cat-file fails and the pilot exits 2.
"""

import os
import re
import subprocess
import sys

ALLOWLIST = ("AGENTS.md", "README.md")  # fixed root-level tracked files
MAX_BYTES = 262144  # 256 KiB per file

# Characters allowed from the control ranges: tab, newline, carriage
# return.  Everything else in C0 (U+0000-U+001F), DEL (U+007F) and C1
# (U+0080-U+009F) is rejected: ESC and friends can reprogram a terminal.
UNSAFE_CTRL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\x80-\x9f]")

BANNER = (
    "[!] MANUAL REDACTION REQUIRED before sharing this output.\n"
    "[!] Inspect every line for secrets, tokens, internal hostnames,\n"
    "[!] personal data, or anything else not cleared for public release.\n"
)


def git(*args):
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}
    proc = subprocess.run(("git",) + args, capture_output=True, env=env)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        print(f"error: git {' '.join(args)} failed: {detail}", file=sys.stderr)
        sys.exit(2)
    return proc.stdout


def head_entries(root):
    out = git("-C", root, "ls-tree", "-l", "HEAD", "--", *ALLOWLIST).decode()
    entries = {}
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        mode, otype, oid, size = meta.split()
        entries[path] = (mode, otype, oid, size)
    return entries


def collect(root):
    """Validate the allowlist against HEAD; return (blobs, rejections).

    Content is fetched by the OID from the ls-tree snapshot above, so
    validation and exported bytes always describe the same object even
    if HEAD moves between the two git calls.
    """
    blobs, rejects = {}, []
    entries = head_entries(root)
    for path in ALLOWLIST:
        if path not in entries:
            rejects.append(f"{path}: missing (not tracked at HEAD)")
            continue
        mode, otype, oid, size = entries[path]
        if mode == "120000":
            rejects.append(f"{path}: symlink rejected")
            continue
        if otype != "blob":
            rejects.append(f"{path}: not a regular file ({otype})")
            continue
        if int(size) > MAX_BYTES:
            rejects.append(f"{path}: {size} bytes exceeds {MAX_BYTES} limit")
            continue
        blob = git("-C", root, "cat-file", "blob", oid)
        if b"\x00" in blob:
            rejects.append(f"{path}: binary content (NUL byte) rejected")
            continue
        try:
            text = blob.decode("utf-8")
        except UnicodeDecodeError:
            rejects.append(f"{path}: invalid UTF-8 rejected")
            continue
        match = UNSAFE_CTRL.search(text)
        if match:
            char = f"U+{ord(match.group()):04X}"
            rejects.append(
                f"{path}: unsafe terminal control character {char} rejected"
            )
            continue
        blobs[path] = blob
    return blobs, rejects


def main():
    root = git("rev-parse", "--show-toplevel").decode().strip()
    blobs, rejects = collect(root)
    sys.stdout.write(BANNER)
    for reason in rejects:
        print(f"reject: {reason}")
    if rejects:
        return 1
    for path in ALLOWLIST:
        sys.stdout.write(f"\n----- begin {path} @ HEAD -----\n")
        # collect() already validated strict UTF-8 and control characters.
        sys.stdout.write(blobs[path].decode("utf-8"))
        if not blobs[path].endswith(b"\n"):
            sys.stdout.write("\n")
        sys.stdout.write(f"----- end {path} -----\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
