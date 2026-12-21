# tools/context

Local pilot for sharing repository context with an outside helper, such
as a support assistant that has no repository access. Refs #1.

## Usage

Run from anywhere inside the repository checkout:

```sh
python3 tools/context/export_context.py
```

The pilot prints a manual-redaction warning and then the contents of a
fixed allowlist of root files — `AGENTS.md` and `README.md` — exactly as
tracked at `HEAD`, never as they exist in the working tree. Output goes
to stdout only: the tool writes no files, uses no network, and activates
no workflows.

Capture the output, review and redact it by hand, then share it:

```sh
python3 tools/context/export_context.py > context.txt
```

## Rejection rules

The allowlist is fixed in [export_context.py](export_context.py). The
export is all-or-nothing: if any allowlisted file fails a check, nothing
is exported and the exit code is 1.

| Rejection | Meaning |
| --- | --- |
| missing | path is not tracked at `HEAD` |
| symlink | tracked entry has mode `120000` |
| not a regular file | entry is a tree or submodule, not a blob |
| binary | blob contains a NUL byte |
| oversized | blob exceeds 256 KiB |

Exit code 2 means a local `git` command failed, for example when run
outside a git repository.

## Manual redaction

The tool performs no automated redaction. Every output starts with a
warning banner; a human must review the captured text for secrets,
tokens, internal hostnames and personal data before sharing it anywhere.

## Tests

Run the unit tests with synthetic positive and negative fixtures from
[test_export_context.py](test_export_context.py):

```sh
cd tools/context && python3 -m unittest -v
```

The tests build throwaway git repositories in temporary directories and
never read repository content.
