"""Tests for the FluxVale drift checker.

Runs the command over the committed synthetic fixtures and over small
synthetic checkouts built in temporary directories. Standard library
only; nothing here touches the network or executes repository code.
"""

import contextlib
import io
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
    workflow_commit=None,
    version="v0.1",
):
    """Render a baseline manifest for synthetic checkouts."""
    lines = ["schema = 1", f'workflow_version = "{version}"']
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
        self.assertNotIn("[advisory]", out)
        self.assertIn("summary: 0 drift — no drift", out)
        self.assertIn("[ok] baseline file: AGENTS.md", out)
        self.assertIn("[ok] baseline file: docs/workflow-notes.md", out)
        self.assertIn("entrypoint justfile defines recipe 'check'", out)
        self.assertIn("shared guide link pinned to v0.1", out)
        self.assertIn(f"shared guide link pinned to workflow commit {BASELINE_COMMIT}", out)
        self.assertIn("2 shared guide link(s) pinned across baseline files", out)

    def test_negative_fixture_reports_each_drift(self):
        code, out, err = self.run_tool(NEGATIVE_FIXTURE)
        self.assertEqual(code, 1, out + err)
        self.assertIn("missing baseline file: docs/workflow-notes.md", out)
        self.assertIn("justfile does not define recipe 'check'", out)
        self.assertIn(
            "shared guide link not pinned to v0.1 or workflow_commit "
            f"{BASELINE_COMMIT}: "
            "https://github.com/fluxvale/.github/blob/main/docs/workflow.md (AGENTS.md)",
            out,
        )
        self.assertIn(
            "no shared guide link pinned to v0.1 or workflow_commit "
            f"{BASELINE_COMMIT}",
            out,
        )
        self.assertIn("summary: 6 drift — drift detected", out)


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
        self.assertIn("schema must be 1", err)
        self.assertIn("unknown manifest key", err)

    def test_removed_manifest_options_are_unknown_keys(self):
        self.write(
            "fluxvale-drift.toml",
            build_manifest() + "\n[[exceptions]]\npattern = '/x/'\nreason = 'why'\n",
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("unknown manifest key(s): exceptions", err)

    def test_skip_minimum_is_no_longer_a_shared_links_key(self):
        self.write(
            "fluxvale-drift.toml",
            build_manifest() + 'skip_minimum = "waived"\n',
        )
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("unknown shared_links key(s): skip_minimum", err)

    def test_workflow_version_must_be_a_release_tag(self):
        for version in ("main", "master", "v1", "0.1", "v0.1-rc1"):
            with self.subTest(version=version):
                self.write("fluxvale-drift.toml", build_manifest(version=version))
                self.write("AGENTS.md", PINNED_GUIDE)
                code, out, err = self.run_tool()
                self.assertEqual(code, 2)
                self.assertIn("workflow_version must be a release tag", err)

    def test_baseline_path_rejected_when_absolute_or_escaping(self):
        for rel in ("/etc/passwd", "../outside.md"):
            with self.subTest(rel=rel):
                self.write("fluxvale-drift.toml", build_manifest(baseline_files=(rel,)))
                code, out, err = self.run_tool()
                self.assertEqual(code, 2)
                self.assertIn("must be a relative path without '..'", err)

    def test_workflow_commit_must_be_full_40_hex(self):
        self.write("fluxvale-drift.toml", build_manifest(workflow_commit=SHORT_COMMIT))
        self.write("AGENTS.md", PINNED_GUIDE)
        code, out, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("workflow_commit must be a full 40-hex", err)

    def test_unsupported_entrypoint_command(self):
        for command in ("make check", "npm run check", "pip check", "just"):
            with self.subTest(command=command):
                self.write("fluxvale-drift.toml", build_manifest(command=command))
                self.write("AGENTS.md", PINNED_GUIDE)
                code, out, err = self.run_tool()
                self.assertEqual(code, 2)
                self.assertIn("must be of the form 'just <recipe>'", err)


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

    def test_explicit_skip_is_reported_not_drift(self):
        self.write_clean(build_manifest(skip="Reference project; no local gate."))
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn(
            "[ok] entrypoint check skipped (explicit): "
            "Reference project; no local gate.",
            out,
        )


class LinkTests(DriftTestCase):
    def setUp(self):
        super().setUp()
        self.write("justfile", "check:\n    echo ok\n")

    def write_with_guide(self, guide, manifest=None):
        self.write("fluxvale-drift.toml", manifest or build_manifest())
        self.write("AGENTS.md", guide)

    def guide_with_link(self, url):
        return f"# Guide\n\n[workflow]({url})\n"

    def test_raw_host_url_pin(self):
        manifest = build_manifest(pattern="fluxvale/[.]github")
        self.write_with_guide(
            self.guide_with_link(
                "https://raw.githubusercontent.com/fluxvale/.github/v0.1/"
                "docs/workflow.md"
            ),
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn("shared guide link pinned to v0.1", out)

    def test_expected_workflow_commit_pin_accepted(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            self.guide_with_link("https://github.com/fluxvale/.github/commit/" + BASELINE_COMMIT),
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"pinned to workflow commit {BASELINE_COMMIT}", out)

    def test_unrelated_full_commit_is_drift(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            self.guide_with_link("https://github.com/fluxvale/.github/commit/" + OTHER_COMMIT),
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn(f"not pinned to v0.1 or workflow_commit {BASELINE_COMMIT}", out)

    def test_abbreviated_commit_is_drift_even_when_it_prefixes(self):
        manifest = build_manifest(workflow_commit=BASELINE_COMMIT)
        self.write_with_guide(
            self.guide_with_link("https://github.com/fluxvale/.github/blob/" + SHORT_COMMIT),
            manifest,
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn(f"not pinned to v0.1 or workflow_commit {BASELINE_COMMIT}", out)

    def test_arbitrary_sha_without_declared_commit_is_drift(self):
        for ref in (SHORT_COMMIT, BASELINE_COMMIT, OTHER_COMMIT):
            with self.subTest(ref=ref):
                self.write_with_guide(
                    self.guide_with_link("https://github.com/fluxvale/.github/blob/" + ref)
                )
                code, out, err = self.run_tool()
                self.assertEqual(code, 1)
                self.assertIn("not pinned to v0.1: ", out)

    def test_link_without_ref_segment_ignored(self):
        self.write_with_guide(
            "# Guide\n\n"
            "[workflow](https://github.com/fluxvale/.github/blob/v0.1/docs/workflow.md) "
            "and [issues](https://github.com/fluxvale/.github/issues/1)\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("[drift]", out)

    def test_markdown_link_inside_fence_is_ignored(self):
        self.write_with_guide(
            "# Guide\n\n"
            "[workflow](https://github.com/fluxvale/.github/blob/v0.1/docs/workflow.md)\n"
            "\n```sh\n"
            "# unpinned example link, must not count as drift\n"
            "[example](https://github.com/fluxvale/.github/blob/main/docs/workflow.md)\n"
            "```\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("[drift]", out)
        self.assertNotIn("blob/main", out)

    def test_unclosed_fence_at_eof_is_advisory_not_drift(self):
        self.write_with_guide(
            "# Guide\n\n"
            "[workflow](https://github.com/fluxvale/.github/blob/v0.1/docs/workflow.md)\n"
            "\n```sh\n"
            "[example](https://github.com/fluxvale/.github/blob/main/docs/workflow.md)\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("[drift]", out)
        self.assertIn("[advisory] unclosed code fence at end of AGENTS.md", out)

    def test_reference_style_link_scanned(self):
        self.write_with_guide(
            "# Guide\n\n[workflow][ref]\n\n"
            "[ref]: https://github.com/fluxvale/.github/blob/main/docs/workflow.md\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("not pinned to v0.1: ", out)

    def test_removed_shared_guide_links_is_drift(self):
        self.write_with_guide("# Guide\n\nFluxVale workflow v0.1, links removed.\n")
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("no shared guide link pinned to v0.1 in any baseline file", out)

    def test_only_non_versionable_links_is_drift(self):
        self.write_with_guide(
            "# Guide\n\n[issues](https://github.com/fluxvale/.github/issues/1)\n"
        )
        code, out, err = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("no shared guide link pinned to v0.1 in any baseline file", out)


class StripFencedCodeTests(unittest.TestCase):
    def test_content_lines_between_fences_are_dropped(self):
        stripped, unclosed = drift.strip_fenced_code(
            "para\n```sh\n[hidden](x)\n```\ndone\n"
        )
        self.assertFalse(unclosed)
        self.assertNotIn("[hidden](x)", stripped)
        self.assertIn("para", stripped)
        self.assertIn("done", stripped)

    def test_unclosed_fence_hides_the_rest_and_is_reported(self):
        stripped, unclosed = drift.strip_fenced_code("para\n```\n[hidden](x)\n")
        self.assertTrue(unclosed)
        self.assertNotIn("[hidden](x)", stripped)


class PythonFloorTests(DriftTestCase):
    def test_missing_tomllib_exits_2_with_message(self):
        original = drift.tomllib
        drift.tomllib = None
        try:
            code, out, err = self.run_tool()
        finally:
            drift.tomllib = original
        self.assertEqual(code, 2)
        self.assertIn("Python 3.11+ is required", err)


class DocumentationTests(unittest.TestCase):
    def test_readme_relative_links_resolve(self):
        readme = (HERE / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.strip(), "README.md is empty")
        stripped, _ = drift.strip_fenced_code(readme)
        for url in drift.extract_links(stripped):
            if url.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = (HERE / url.split("#", 1)[0]).resolve()
            self.assertTrue(target.exists(), f"README link does not resolve: {url}")


if __name__ == "__main__":
    unittest.main()
