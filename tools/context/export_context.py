#!/usr/bin/env python3
"""Export committed files from HEAD for sharing outside a repository."""

import argparse
import os
import re
import subprocess
import sys

MAX_BYTES = 262144  # 256 KiB per file
DEFAULT_PATHS = ("AGENTS.md", "README.md")
# C0, DEL and C1 control characters except tab, newline, carriage return.
UNSAFE_CTRL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\x80-\x9f]")
BANNER = ("[!] MANUAL REDACTION REQUIRED before sharing this output.\n"
          "[!] Inspect every line for secrets, tokens, internal hostnames,\n"
          "[!] personal data, or anything not cleared for public release.\n")


def fail(message):
    sys.stderr.buffer.write(f"error: {message}\n".encode("utf-8", "replace"))
    sys.exit(2)


def git(*args):
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}
    proc = subprocess.run(("git",) + args, capture_output=True, env=env)
    if proc.returncode != 0:
        fail(f"git {' '.join(args)} failed: "
             f"{proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout


def collect(root, paths):
    """Validate paths against one HEAD snapshot; return (blobs, rejects)."""
    out = git("-C", root, "ls-tree", "-l", "-z", "HEAD", "--", *paths)
    entries = {}
    for record in filter(None, out.split(b"\0")):
        meta, tab, path = record.partition(b"\t")
        fields = meta.split()
        if not tab or len(fields) != 4:
            fail(f"unparsable ls-tree output: {record!r}")
        entries[path] = [f.decode("ascii", "replace") for f in fields]
    blobs, rejects = {}, []
    for path in paths:
        entry = entries.get(os.fsencode(path))
        if entry is None:
            rejects.append(f"{path}: not tracked at HEAD")
            continue
        mode, otype, oid, size = entry
        if mode == "120000":
            rejects.append(f"{path}: symlink rejected")
            continue
        if otype != "blob":
            rejects.append(f"{path}: not a regular file ({otype})")
            continue
        if not size.isdigit():
            # BAD (older git: -): sizing the blob would lazy-fetch it.
            fail(f"{path}: object not available locally; fetch the blob first")
        if int(size) > MAX_BYTES:
            rejects.append(f"{path}: {size} bytes exceeds {MAX_BYTES} limit")
            continue
        blob = git("-C", root, "cat-file", "blob", oid)  # snapshotted OID
        if b"\x00" in blob:
            rejects.append(f"{path}: binary content (NUL byte) rejected")
            continue
        try:
            text = blob.decode("utf-8")
        except UnicodeDecodeError:
            rejects.append(f"{path}: invalid UTF-8 rejected")
            continue
        if UNSAFE_CTRL.search(text):
            rejects.append(f"{path}: unsafe control character rejected")
            continue
        blobs[path] = blob
    return blobs, rejects


def render(blobs):
    """Build the export: fences outgrow any backtick run in the content."""
    headers = [f"\n## {path} @ HEAD\n\n".encode("utf-8", "surrogateescape")
               for path in blobs]
    texts = [b if b.endswith(b"\n") else b + b"\n" for b in blobs.values()]
    material = b"".join(headers) + b"".join(texts)
    longest = max(map(len, re.findall(rb"`+", material)), default=0)
    fence = b"`" * max(3, longest + 1)
    sections = [h + fence + b"\n" + t + fence + b"\n"
                for h, t in zip(headers, texts)]
    return b"".join([BANNER.encode()] + sections)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", default=DEFAULT_PATHS)
    args = parser.parse_args(argv)
    for path in args.paths:
        if os.path.isabs(path) or ".." in path.split("/"):
            parser.error(f"unsafe path: {path!r}")
    root = os.fsdecode(git("rev-parse", "--show-toplevel").rstrip())
    blobs, rejects = collect(root, list(dict.fromkeys(args.paths)))
    if rejects:
        for reason in rejects:
            sys.stderr.buffer.write(
                f"reject: {reason}\n".encode("utf-8", "replace"))
        return 1
    sys.stdout.buffer.write(render(blobs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
