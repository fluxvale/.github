# tools/context

Export committed files from `HEAD` for an outside helper with no
repository access; run it from the exported repository's root. Refs #1.
Shared conventions and pinned consumption: [tools/README.md](../README.md).

## Usage

```sh
python3 <path-to-.github>/tools/context/export_context.py [PATH ...]
```

`PATH` arguments are root-relative tracked paths, nested included; the
default is `AGENTS.md README.md`. Python 3.7+ (stdlib only) and git.

## Behavior

Files are read as blobs from `HEAD`, never the working tree, by the exact
OID from one `git ls-tree` snapshot: uncommitted edits stay private, and
a mid-run commit cannot swap validated content. Git runs offline
(`GIT_NO_LAZY_FETCH=1`); a missing blob (partial clone) exits 2 with
"object not available locally", not by fetching. Section fences are
longer than any backtick run in the export, so boundaries cannot be forged.

The export — banner, then one fenced section per path — goes to stdout
as UTF-8 bytes, locale-independent; diagnostics go to stderr. Exit 0:
exported. Exit 1: rejected, nothing written — untracked path, symlink,
non-blob, over 256 KiB, NUL byte, invalid UTF-8, or control characters
beyond tab/newline/CR; exit 2: usage or environment error (unsafe path,
not a repository, git failure).

## Relation to a reference project's working-tree context tool

That tool bundles tracked working-tree files, including uncommitted
edits, for reviewing work in progress. This tool exports committed
`HEAD` content, validated and offline, for sharing outside the repository.

## Redaction

Nothing is redacted automatically; review every export by hand. Bidi and
zero-width characters are not filtered, so spoofed text passes validation.

## Tests

From the repository root: `python3 -m unittest discover -s tools/context`.
