"""PLANNING_DISABLED=1 opts out of the shipped plugin and canonical helpers.

A one-shot CI bot or sub-orchestrator that shares a cwd with an incomplete plan
must be able to opt out without plan injection, stop followup, or plan-file
mutation. These tests run the real plugin dispatcher and canonical scripts in a
temp dir containing a legacy root task_plan.md, with and without the env var.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLAUDE_HOOK = REPO / "hooks" / "claude-hook.sh"
SCRIPTS = REPO / "scripts"

PLAN = "# Test Plan\n### Phase 1: something\n**Status:** in_progress\n"
CLAUDE_EVENTS = (
    "session-start",
    "user-prompt-submit",
    "pre-tool-use",
    "post-tool-use",
    "pre-compact",
    "stop",
)


def run_sh(
    script: Path,
    cwd: Path,
    disabled: bool,
    input_data: str = "",
    *,
    args: tuple[str, ...] = (),
    plugin_root: Path | None = None,
) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("PLANNING_DISABLED", None)
    if disabled:
        env["PLANNING_DISABLED"] = "1"
    if plugin_root is not None:
        env["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
    return subprocess.run(
        ["sh", str(script), *args],
        cwd=str(cwd),
        env=env,
        input=input_data,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )


# Scratch trees under the gitignored .planning/ are not shipped (#352).
_EXCLUDED_PARTS = {".planning", ".git", "node_modules", "__pycache__"}


@contextlib.contextmanager
def ignored_scratch_dir():
    """Unique directory under the gitignored .planning/; removes only what it made."""
    planning = REPO / ".planning"
    created_planning = not planning.exists()
    planning.mkdir(exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="_pwf352_", dir=planning))
    try:
        yield scratch
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        if created_planning:
            try:
                planning.rmdir()
            except OSError:
                pass


def shipped_check_complete_copies() -> list[Path]:
    """Tracked check-complete helpers; filtered walk only without git metadata.

    A stale foreign copy under ignored `.planning/` must not fail validation
    of the shipped inventory (#352), matching the session-catchup approach (#274).
    A tracked helper is always shipped, wherever it lives, so the exclusions apply
    to the walk only.
    """
    names = {"check-complete.sh", "check-complete.ps1"}
    try:
        proc = subprocess.run(
            [
                "git",
                "-c",
                "core.quotepath=off",
                "ls-files",
                "--",
                "*check-complete.sh",
                "*check-complete.ps1",
            ],
            cwd=str(REPO),
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )
    except OSError:
        proc = None
    if proc is not None and proc.returncode == 0 and proc.stdout.strip():
        candidates = [REPO / line for line in proc.stdout.splitlines() if line]
        # Optional gitignored publish staging stays validated when present.
        candidates += list((REPO / "clawhub-upload" / "scripts").glob("check-complete.*"))
        return sorted(path for path in candidates if path.is_file() and path.name in names)
    return sorted(
        path
        for name in names
        for path in REPO.rglob(name)
        if path.is_file() and not _EXCLUDED_PARTS.intersection(path.relative_to(REPO).parts)
    )


class PlanningDisabledOptOutTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self._tmp.name)
        (self.cwd / "task_plan.md").write_text(PLAN, encoding="utf-8")
        (self.cwd / "progress.md").write_text("progress line\n", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def run_claude_hook(self, event: str, *, disabled: bool) -> subprocess.CompletedProcess:
        return run_sh(
            CLAUDE_HOOK,
            self.cwd,
            disabled,
            args=(event,),
            plugin_root=REPO,
        )

    def test_claude_hook_user_prompt_has_enabled_baseline(self) -> None:
        enabled = self.run_claude_hook("user-prompt-submit", disabled=False)
        self.assertEqual(0, enabled.returncode, enabled.stderr)
        payload = json.loads(enabled.stdout)
        context = payload["hookSpecificOutput"]["additionalContext"]
        self.assertIn("ACTIVE PLAN", context)

    def test_claude_hook_events_stay_silent_when_disabled(self) -> None:
        for event in CLAUDE_EVENTS:
            with self.subTest(event=event):
                disabled = self.run_claude_hook(event, disabled=True)
                self.assertEqual(0, disabled.returncode, disabled.stderr)
                self.assertEqual("", disabled.stdout)
                self.assertEqual("", disabled.stderr)

    def test_inject_plan_stays_silent_when_disabled(self) -> None:
        baseline = run_sh(SCRIPTS / "inject-plan.sh", self.cwd, disabled=False)
        self.assertIn("ACTIVE PLAN", baseline.stdout)
        disabled = run_sh(SCRIPTS / "inject-plan.sh", self.cwd, disabled=True)
        self.assertEqual(disabled.stdout.strip(), "")

    def test_gate_stop_stays_silent_when_disabled(self) -> None:
        disabled = run_sh(SCRIPTS / "gate-stop.sh", self.cwd, disabled=True)
        self.assertEqual(disabled.stdout.strip(), "")
        self.assertEqual(disabled.returncode, 0)

    def test_check_complete_stays_silent_when_disabled(self) -> None:
        baseline = run_sh(SCRIPTS / "check-complete.sh", self.cwd, disabled=False)
        self.assertNotEqual(baseline.stdout.strip(), "")
        disabled = run_sh(SCRIPTS / "check-complete.sh", self.cwd, disabled=True)
        self.assertEqual(disabled.stdout.strip(), "")

    def test_plan_files_unchanged_after_disabled_hook_pass(self) -> None:
        for script in (
            SCRIPTS / "inject-plan.sh",
            SCRIPTS / "gate-stop.sh",
            SCRIPTS / "check-complete.sh",
        ):
            run_sh(script, self.cwd, disabled=True)
        for event in CLAUDE_EVENTS:
            self.run_claude_hook(event, disabled=True)
        self.assertEqual(PLAN, (self.cwd / "task_plan.md").read_text(encoding="utf-8"))
        self.assertEqual(
            "progress line\n", (self.cwd / "progress.md").read_text(encoding="utf-8")
        )

    def test_all_check_complete_copies_carry_the_guard(self) -> None:
        copies = shipped_check_complete_copies()
        expected = {
            REPO / "scripts" / "check-complete.sh",
            REPO / "scripts" / "check-complete.ps1",
            REPO / "skills" / "planning-with-files" / "scripts" / "check-complete.sh",
            REPO / "skills" / "planning-with-files" / "scripts" / "check-complete.ps1",
            REPO / ".agents" / "skills" / "planning-with-files" / "scripts" / "check-complete.sh",
            REPO / ".agents" / "skills" / "planning-with-files" / "scripts" / "check-complete.ps1",
        }
        self.assertLessEqual(expected, set(copies))
        for copy in copies:
            with self.subTest(copy=copy.relative_to(REPO)):
                text = copy.read_text(encoding="utf-8", errors="replace")
                self.assertIn(
                    "PLANNING_DISABLED",
                    text,
                    f"missing opt-out guard: {copy.relative_to(REPO)}",
                )

    def test_optional_clawhub_staging_stays_in_the_inventory(self) -> None:
        """Staged copies are validated on the tracked route and the no-Git walk (#352)."""
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            tracked = root / "skills" / "demo" / "scripts" / "check-complete.sh"
            staged = root / "clawhub-upload" / "scripts" / "check-complete.sh"
            scratch = root / ".planning" / "old" / "check-complete.sh"
            for path in (tracked, staged, scratch):
                path.parent.mkdir(parents=True)
                path.write_text("#!/bin/sh\n", encoding="utf-8")
            listing = subprocess.CompletedProcess(
                [], 0, stdout="skills/demo/scripts/check-complete.sh\n", stderr=""
            )
            with mock.patch(f"{__name__}.REPO", root):
                with mock.patch("subprocess.run", return_value=listing):
                    self.assertEqual(shipped_check_complete_copies(), sorted([tracked, staged]))
                with mock.patch("subprocess.run", side_effect=OSError("no git")):
                    self.assertEqual(shipped_check_complete_copies(), sorted([tracked, staged]))

    def test_tracked_helper_under_planning_stays_in_the_inventory(self) -> None:
        """Only ignored scratch is excluded; a force-tracked helper is still shipped."""
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            kept = root / ".planning" / "kept" / "check-complete.sh"
            kept.parent.mkdir(parents=True)
            kept.write_text("#!/bin/sh\n", encoding="utf-8")
            listing = subprocess.CompletedProcess(
                [], 0, stdout=".planning/kept/check-complete.sh\n", stderr=""
            )
            with mock.patch(f"{__name__}.REPO", root), mock.patch(
                "subprocess.run", return_value=listing
            ):
                self.assertEqual(shipped_check_complete_copies(), [kept])

    def test_failed_git_listing_falls_back_to_the_filtered_walk(self) -> None:
        """A source archive has git but no repository: rc 128 must not empty the list."""
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            shipped = root / ".agents" / "scripts" / "check-complete.sh"
            scratch = root / ".planning" / "old" / "check-complete.sh"
            for path in (shipped, scratch):
                path.parent.mkdir(parents=True)
                path.write_text("#!/bin/sh\n", encoding="utf-8")
            not_a_repo = subprocess.CompletedProcess([], 128, stdout="", stderr="not a repository")
            with mock.patch(f"{__name__}.REPO", root), mock.patch(
                "subprocess.run", return_value=not_a_repo
            ):
                self.assertEqual(shipped_check_complete_copies(), [shipped])

    def test_ignored_scratch_check_complete_does_not_join_shipped_inventory(self) -> None:
        with ignored_scratch_dir() as scratch:
            bad = scratch / "check-complete.sh"
            bad.write_text("#!/bin/sh\necho no guard\n", encoding="utf-8")
            copies = shipped_check_complete_copies()
            self.assertNotIn(bad.resolve(), {c.resolve() for c in copies})
            for copy in copies:
                text = copy.read_text(encoding="utf-8", errors="replace")
                self.assertIn("PLANNING_DISABLED", text)

    def test_no_git_fallback_keeps_install_surfaces_and_excludes_scratch(self) -> None:
        """Without Git metadata, the walk validates install surfaces and skips scratch."""
        from unittest import mock

        with ignored_scratch_dir() as scratch:
            bad = scratch / "check-complete.sh"
            bad.write_text("#!/bin/sh\necho no guard\n", encoding="utf-8")
            with mock.patch("subprocess.run", side_effect=OSError("no git")):
                copies = shipped_check_complete_copies()
            resolved = {c.resolve() for c in copies}
            self.assertNotIn(bad.resolve(), resolved)
            rel_roots = {c.relative_to(REPO).parts[0] for c in copies}
            self.assertLessEqual({".agents", "scripts", "skills"}, rel_roots)
            for copy in copies:
                text = copy.read_text(encoding="utf-8", errors="replace")
                self.assertIn("PLANNING_DISABLED", text)


if __name__ == "__main__":
    unittest.main()
