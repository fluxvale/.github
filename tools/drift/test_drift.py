"""Tests for the FluxVale drift checker.

Runs the command over the committed synthetic fixtures and over small
synthetic checkouts built in temporary directories. Standard library
only; nothing here touches the network or executes repository code.
"""

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import drift  # noqa: E402  (same directory as this test)

HERE = Path(__file__).resolve().parent
POSITIVE_FIXTURE = HERE / "fixtures" / "positive"
NEGATIVE_FIXTURE = HERE / "fixtures" / "negative"

PINNED_GUIDE = (
    "# Sample agent guide\n"
    "\n"
    "FluxVale workflow v0.1: "
    "[workflow](https://github.com/fluxvale/.github/blob/v0.1/docs/workflow.md)\n"
)

# Synthetic commit SHAs; never a real repository's commit.
BASELINE_COMMIT = "0123456789abcdef0123456789abcdef01234567"
OTHER_COMMIT = "89abcdef0123456789abcdef0123456789abcdef"
SHORT_COMMIT = "0123456"


def build_manifest(
    baseline_files=("AGENTS.md",),
    command="just check",
    skip=None,
    pattern="github[.]com/fluxvale/[.]github/",
    exceptions=(),
    workflow_commit=None,
    skip_minimum=None,
):
    """Render a baseline manifest for synthetic checkouts."""
    lines = [
        "schema = 1",
        'workflow_version = "v0.1"',
    ]
    if workflow_commit is not None:
        lines.append(f'workflow_commit = "{workflow_commit}"')
    lines += [
        "",
        "baseline_files = ["
        + ", ".join(f'"{name}"' for name in baseline_files)
        + "]",
        "",
        "[entrypoint]",
    ]
    if skip is not None:
        lines.append(f'skip = "{skip}"')
    else:
        lines.append(f'command = "{command}"')
    lines += ["", "[shared_links]", f"pattern = '{pattern}'"]
    if skip_minimum is not None:
        lines.append(f'skip_minimum = "{skip_minimum}"')
    for item in exceptions:
        lines += [
            "",
            "[[exceptions]]",
            f"pattern = '{item['pattern']}'",
            f'kind = "{item.get("kind", "exception")}"',
            f'reason = "{item["reason"]}"',
        ]
    return "\n".join(lines) + "\n"


class DriftTestCase(unittest.TestCase):
    """A synthetic checkout in a temporary directory."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="drift-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def run_tool(self, root=None):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = drift.main(["--root", str(root or self.root)])
        return code, stdout.getvalue(), stderr.getvalue()


class CommittedFixtureTests(DriftTestCase):
    def test_positive_fixture_is_clean(self):
        code, out, err = self.run_tool(POSITIVE_FIXTURE)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("[drift]", out)
        self.assertNotIn("[advise]", out)
        self.assertIn("summary: 0 drift, 0 advisory — no drift", out)
        self.assertIn("workflow version v0.1 documented in AGENTS.md", out)
        self.assertIn("entrypoint justfile defines recipe 'check'", out)
        self.assertIn("shared guide link pinned to v0.1", out)
        self.assertIn("reference-project exception", out)
        self.assertIn("optional-alias exception", out)
        self.assertIn(
            "4 matching versionable shared guide link(s) across baseline "
            "files (minimum 1)",
            out,
        )

    def test_negative_fixture_reports_each_drift(self):
        code, out, err = self.run_tool(NEGATIVE_FIXTURE)
        self.assertEqual(code, 1, out + err)
        self.assertIn("missing baseline file: docs/workflow-notes.md", out)
        self.assertIn("justfile does not define recipe 'check'", out)
        self.assertIn("shared guide link not pinned to v0.1", out)
        self.assertIn(
            "shared guide link pinned to v0.2, expected v0.1", out
        )
        self.assertIn(
            "shared guide link pinned to commit "
            "0123456789abcdef0123456789abcdef01234567, but the manifest "
            "declares no workflow_commit",
            out,
        )
        self.assertIn("reference-project exception", out)
        self.assertIn("matched no versionable links", out)
        self.assertIn("summary: 5 drift, 1 advisory — drift detected", out)


class ManifestValidationTests(DriftTestCase):
    def test_missing_manifest_is_not_opted_in(self):
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("fluxvale-drift.toml", err)
        self.assertIn("opt-in", err)

    def test_unsupported_schema_and_unknown_keys(self):
        self.write(
            "fluxvale-drift.toml",
            "schema = 2\nworkflow_version = 'v0.1'\nextra = true\n"
            'baseline_files = ["AGENTS.md"]\n[entrypoint]\ncommand = "just check"\n'
            "[shared_links]\npattern = 'x'\n",
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("schema", err)
        self.assertIn("unknown manifest key", err)

    def test_baseline_path_traversal_rejected(self):
        self.write(
            "fluxvale-drift.toml", build_manifest(baseline_files=("../outside.md",))
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("must not contain '..'", err)

    def test_unsupported_entrypoint_command(self):
        self.write(
            "fluxvale-drift.toml", build_manifest(command="pip check")
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("entrypoint.command must be one of", err)

    def test_workflow_commit_must_be_full_40_hex(self):
        self.write(
            "fluxvale-drift.toml", build_manifest(workflow_commit=SHORT_COMMIT)
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn(
            "workflow_commit must be a full 40-hex workflow commit SHA", err
        )

    def test_skip_minimum_requires_reason(self):
        self.write(
            "fluxvale-drift.toml", build_manifest(skip_minimum="")
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("skip_minimum must state a non-empty reason", err)

    def test_unknown_shared_links_key_rejected(self):
        self.write(
            "fluxvale-drift.toml",
            "[shared_links]\npattern = 'x'\nunexpected = true\n",
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("unknown shared_links key", err)

    def test_exception_without_reason_rejected(self):
        self.write(
            "fluxvale-drift.toml",
            build_manifest(
                exceptions=({"pattern": "/x/", "reason": ""},)
            ),
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("reason must state why", err)


class EntrypointTests(DriftTestCase):
    def write_clean(self, manifest):
        self.write("fluxvale-drift.toml", manifest)
        self.write("AGENTS.md", PINNED_GUIDE)

    def test_entrypoint_file_missing(self):
        self.write_clean(build_manifest())
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("no entrypoint file for command 'just check'", out)
        self.assertIn("looked for: justfile, Justfile, .justfile", out)

    def test_just_variable_assignment_is_not_a_recipe(self):
        self.write_clean(build_manifest())
        self.write("justfile", 'check := "value"\n')
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("does not define recipe 'check'", out)

    def test_just_recipe_with_arguments_and_attributes(self):
        self.write_clean(build_manifest())
        self.write(
            "justfile",
            "[private]\ncheck target='tests':\n    python3 -m unittest {{target}}\n",
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("entrypoint justfile defines recipe 'check'", out)

    def test_make_entrypoint(self):
        self.write_clean(build_manifest(command="make check"))
        self.write("Makefile", "check:\n\techo ok\n")
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("entrypoint Makefile defines target 'check'", out)

    def test_npm_entrypoint(self):
        self.write_clean(build_manifest(command="npm run check"))
        self.write("package.json", json.dumps({"scripts": {"check": "echo ok"}}))
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("entrypoint package.json defines script 'check'", out)

    def test_npm_missing_script(self):
        self.write_clean(build_manifest(command="npm run check"))
        self.write("package.json", json.dumps({"scripts": {}}))
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("does not define script 'check'", out)

    def test_explicit_skip_is_reported_not_drift(self):
        self.write_clean(build_manifest(skip="Reference project; no local gate."))
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("[skip] entrypoint check skipped (explicit)", out)


class LinkTests(DriftTestCase):
    def setUp(self):
        super().setUp()
        self.write("justfile", "check:\n    echo ok\n")

    def write_with_guide(self, guide, manifest=None):
        self.write("fluxvale-drift.toml", manifest or build_manifest())
        self.write("AGENTS.md", guide)

    def guide_with_link(self, url):
        return f"# Guide\n\nv0.1 [workflow]({url})\n"

    def test_raw_host_url_pin(self):
        manifest = build_manifest(pattern="fluxvale/[.]github")
        self.write_with_guide(
            "# Guide\n\nv0.1 [workflow]"
            "(https://raw.githubusercontent.com/fluxvale/.github/v0.1/"
            "docs/workflow.md)\n",
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("shared guide link pinned to v0.1", out)

    def test_expected_workflow_commit_pin_accepted(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            self.guide_with_link(
                "https://github.com/fluxvale/.github/commit/" + BASELINE_COMMIT
            ),
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"pinned to workflow commit {BASELINE_COMMIT}", out)

    def test_unrelated_commit_is_drift(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            self.guide_with_link(
                "https://github.com/fluxvale/.github/commit/" + OTHER_COMMIT
            ),
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn(
            f"pinned to commit {OTHER_COMMIT}, expected the declared "
            f"workflow commit {BASELINE_COMMIT}",
            out,
        )

    def test_abbreviated_commit_is_drift_even_when_it_prefixes(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            self.guide_with_link(
                "https://github.com/fluxvale/.github/blob/" + SHORT_COMMIT
            ),
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn(
            f"pinned to abbreviated commit {SHORT_COMMIT}, which cannot "
            "prove a baseline match",
            out,
        )
        self.assertIn(f"pin the full 40-hex workflow commit {BASELINE_COMMIT}", out)

    def test_arbitrary_sha_without_declared_commit_is_drift(self):
        for ref in (SHORT_COMMIT, BASELINE_COMMIT, OTHER_COMMIT):
            with self.subTest(ref=ref):
                self.write_with_guide(
                    self.guide_with_link(
                        "https://github.com/fluxvale/.github/blob/" + ref
                    )
                )
                code, out, err = self.run_tool()
                self.assertEqual(code, 1, out + err)
                self.assertIn(
                    f"pinned to commit {ref}, but the manifest declares no "
                    "workflow_commit to compare it with",
                    out,
                )

    def test_link_without_ref_segment_ignored(self):
        self.write_with_guide(
            "# Guide\n\nv0.1 [workflow]"
            "(https://github.com/fluxvale/.github/blob/v0.1/docs/workflow.md) "
            "and [issues](https://github.com/fluxvale/.github/issues/1)\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("without a ref segment ignored as non-versionable", out)

    def test_links_in_fenced_code_ignored(self):
        self.write_with_guide(
            "# Guide\n\nv0.1 "
            "[workflow](https://github.com/fluxvale/.github/blob/v0.1/"
            "docs/workflow.md)\n\n```sh\n"
            "# unpinned example, must not count\n"
            "open https://github.com/fluxvale/.github/blob/main/docs/workflow.md\n"
            "```\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("[drift]", out)

    def test_reference_style_link_scanned(self):
        self.write_with_guide(
            "# Guide\n\nv0.1 [workflow][ref]\n\n"
            "[ref]: https://github.com/fluxvale/.github/blob/main/docs/workflow.md\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("shared guide link not pinned to v0.1", out)

    def test_removed_shared_guide_links_is_drift(self):
        self.write_with_guide(
            "# Guide\n\nFluxVale workflow v0.1, links removed.\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn(
            "no matching versionable shared guide link in any baseline file "
            "(minimum 1)",
            out,
        )
        self.assertIn("may have been removed", out)

    def test_only_non_versionable_links_is_drift(self):
        self.write_with_guide(
            "# Guide\n\nv0.1 [issues](https://github.com/fluxvale/.github/"
            "issues/1)\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("without a ref segment ignored as non-versionable", out)
        self.assertIn(
            "no matching versionable shared guide link in any baseline file",
            out,
        )

    def test_skip_minimum_waives_requirement_with_reason(self):
        manifest = build_manifest(
            skip_minimum="Reference project; no versionable guide links."
        )
        self.write_with_guide(
            "# Guide\n\nFluxVale workflow v0.1, no links.\n", manifest
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn(
            "[skip] minimum versionable link requirement waived (explicit): "
            "Reference project; no versionable guide links.",
            out,
        )

    def test_stale_exception_is_advisory_only(self):
        manifest = build_manifest(
            exceptions=(
                {"pattern": "/nothing-matches-this/", "kind": "optional-alias",
                 "reason": "left over from an earlier guide"},
            )
        )
        self.write_with_guide(PINNED_GUIDE, manifest)
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("[advise] exception 'optional-alias'", out)
        self.assertIn("summary: 0 drift, 1 advisory", out)

    def test_missing_version_documentation(self):
        self.write_with_guide("# Guide\n\nNo version named here.\n")
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("not documented in any baseline file", out)

    def test_missing_version_with_exact_commit_pin_is_advisory(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            "# Guide\n\n[workflow]"
            f"(https://github.com/fluxvale/.github/commit/{BASELINE_COMMIT})\n",
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("[drift]", out)
        self.assertIn(
            "[advise] workflow version v0.1 not documented in any "
            "baseline file, but a shared guide link pins the exact "
            "declared workflow commit",
            out,
        )
        self.assertIn(f"pinned to workflow commit {BASELINE_COMMIT}", out)
        self.assertIn("summary: 0 drift, 1 advisory — no drift", out)

    def test_missing_version_with_wrong_commit_pin_still_drift(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            "# Guide\n\n[workflow]"
            f"(https://github.com/fluxvale/.github/commit/{OTHER_COMMIT})\n",
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn(
            "[drift] workflow version v0.1 not documented in any baseline file",
            out,
        )
        self.assertIn(
            f"pinned to commit {OTHER_COMMIT}, expected the declared "
            f"workflow commit {BASELINE_COMMIT}",
            out,
        )


class DocumentationTests(unittest.TestCase):
    def test_readme_relative_links_resolve(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.strip(), "README.md is empty")
        for url in drift.extract_links(readme):
            if url.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = (HERE / url.split("#", 1)[0]).resolve()
            self.assertTrue(
                target.exists(), f"README link does not resolve: {url}"
            )


if __name__ == "__main__":
    unittest.main()
