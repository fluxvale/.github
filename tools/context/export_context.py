#!/usr/bin/env python3
"""Local context export pilot: print allowlisted root files from HEAD.

Fixed allowlist: AGENTS.md and README.md, read as git blobs from HEAD --
never the working tree -- so uncommitted edits stay private.  Output is
stdout only, preceded by a manual-redaction warning; no network, no file
writes, no workflow activation.  Rejects missing, symlink, non-blob,
binary (NUL byte) and over-limit entries, exporting nothing (exit 1).
"""

import subprocess
import sys

ALLOWLIST = ("AGENTS.md", "README.md")  # fixed root-level tracked files
MAX_BYTES = 262144  # 256 KiB per file

BANNER = (
    "[!] MANUAL REDACTION REQUIRED before sharing this output.\n"
    "[!] Inspect every line for secrets, tokens, internal hostnames,\n"
    "[!] personal data, or anything else not cleared for public release.\n"
)


def git(*args):
    proc = subprocess.run(("git",) + args, capture_output=True)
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
        mode, otype, _sha, size = meta.split()
        entries[path] = (mode, otype, size)
    return entries


def collect(root):
    """Validate the allowlist against HEAD; return (blobs, rejections)."""
    blobs, rejects = {}, []
    entries = head_entries(root)
    for path in ALLOWLIST:
        if path not in entries:
            rejects.append(f"{path}: missing (not tracked at HEAD)")
            continue
        mode, otype, size = entries[path]
        if mode == "120000":
            rejects.append(f"{path}: symlink rejected")
            continue
        if otype != "blob":
            rejects.append(f"{path}: not a regular file ({otype})")
            continue
        if int(size) > MAX_BYTES:
            rejects.append(f"{path}: {size} bytes exceeds {MAX_BYTES} limit")
            continue
        blob = git("-C", root, "cat-file", "blob", f"HEAD:{path}")
        if b"\x00" in blob:
            rejects.append(f"{path}: binary content (NUL byte) rejected")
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
        sys.stdout.write(blobs[path].decode("utf-8", "replace"))
        if not blobs[path].endswith(b"\n"):
            sys.stdout.write("\n")
        sys.stdout.write(f"----- end {path} -----\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
