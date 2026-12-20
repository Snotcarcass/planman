"""Localized commands retain plan selection and fall back to canonical helpers."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ("ar", "de", "es", "zh", "zht")


class LocalizedRoutingTests(unittest.TestCase):
    def test_commands_preserve_selector_and_canonical_fallback(self):
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                command = (ROOT / "commands" / f"plan-{lang}.md").read_text(encoding="utf-8")
                for token in (
                    "planman:planman",
                    "planning-with-files:planning-with-files",
                    "${CLAUDE_PLUGIN_ROOT}/scripts/resolve-plan-dir.sh",
                    "${CLAUDE_PLUGIN_ROOT}/scripts/init-session.sh",
                    "${CLAUDE_PLUGIN_ROOT}/scripts/check-complete.sh --validate",
                    "scripts/check-complete.ps1 -Validate -PlanFile",
                    "### Phase N:",
                    "**Status:** complete",
                    "pending",
                    "in_progress",
                    "complete",
                ):
                    self.assertIn(token, command)
                self.assertLess(command.index("resolve-plan-dir.sh"), command.index("init-session.sh"))
                self.assertNotIn("grep -F", command)

    def test_language_guide_documents_canonical_fallback_and_existing_plans(self):
        guide = (ROOT / "docs" / "languages.md").read_text(encoding="utf-8")
        for text in (
            "falls back to the canonical skill",
            "canonical `scripts/init-session.sh`",
            "Do not rewrite an existing plan",
            "unknown or mixed",
        ):
            self.assertIn(text, guide)


if __name__ == "__main__":
    unittest.main()
