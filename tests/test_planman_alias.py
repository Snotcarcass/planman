"""Planman is canonical; planning-with-files remains a packaged alias."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC_SCRIPT = REPO_ROOT / "scripts" / "sync-ide-folders.py"


def load_sync_module():
    spec = importlib.util.spec_from_file_location("planman_sync_ide_folders", SYNC_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PlanmanAliasTests(unittest.TestCase):
    def test_canonical_skill_uses_planman_name(self):
        for path in (
            REPO_ROOT / "skills/planman/SKILL.md",
            REPO_ROOT / ".agents/skills/planman/SKILL.md",
        ):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIn("\nname: planman\n", text)
                self.assertIn("# Planman\n", text)

    def test_legacy_skill_name_is_a_self_contained_alias(self):
        for path in (
            REPO_ROOT / "skills/planning-with-files/SKILL.md",
            REPO_ROOT / ".agents/skills/planning-with-files/SKILL.md",
        ):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIn("\nname: planning-with-files\n", text)
                self.assertIn("Compatibility alias for Planman", text)
                self.assertIn("New installations should use `planman`", text)
                self.assertIn("scripts/init-session.sh", text)

    def test_alias_bundles_match_the_canonical_source(self):
        sync = load_sync_module()
        for source, target in sync.LEGACY_ALIASES:
            with self.subTest(target=target):
                entries = list(sync._legacy_alias_entries(source, target))
                expected_paths = {destination for _data, destination in entries}
                for data, destination in entries:
                    self.assertTrue(destination.is_file(), str(destination))
                    self.assertFalse(destination.is_symlink(), str(destination))
                    self.assertEqual(destination.read_bytes(), data, str(destination))
                actual_paths = {
                    path
                    for path in target.rglob("*")
                    if path.is_file() or path.is_symlink()
                }
                self.assertEqual(expected_paths, actual_paths)

    def test_sync_verify_covers_canonical_mirrors_and_aliases(self):
        result = subprocess.run(
            [sys.executable, str(SYNC_SCRIPT), "--verify"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("All IDE folders are in sync.", result.stdout)


if __name__ == "__main__":
    unittest.main()
