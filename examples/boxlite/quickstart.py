"""
Planman + BoxLite quickstart

Runs Claude Code with the Planman skill inside a BoxLite micro-VM.
The skill is injected into the VM filesystem via ClaudeBox's Skill API; a
legacy `planning-with-files` installation is also accepted.

Requirements:
    pip install claudebox
    export CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-...

Usage:
    python quickstart.py
"""

import asyncio
from pathlib import Path

from claudebox import ClaudeBox, Skill


def load_skill() -> Skill:
    """
    Build a ClaudeBox Skill from the canonical Planman SKILL.md.

    Reads the canonical skill first and falls back to the full legacy alias
    from your local Claude Code skills directory.
    """
    skills_dir = Path.home() / ".claude" / "skills"
    candidates = (
        ("planman", skills_dir / "planman"),
        ("planning-with-files", skills_dir / "planning-with-files"),
    )
    skill_name, skill_base = next(
        ((name, path) for name, path in candidates if (path / "SKILL.md").is_file()),
        ("planman", candidates[0][1]),
    )
    skill_md_path = skill_base / "SKILL.md"
    check_complete_path = skill_base / "scripts" / "check-complete.sh"
    vm_skill_dir = f"/root/.claude/skills/{skill_name}"

    if not skill_md_path.is_file():
        raise FileNotFoundError(
            "Planman is not installed locally. Install the canonical skill with:\n"
            "  npx skills add Snotcarcass/planman --skill planman -g\n"
            "For an existing legacy setup, use --skill planning-with-files instead."
        )

    files = {
        f"{vm_skill_dir}/SKILL.md": skill_md_path.read_text(),
    }

    # Include the stop hook script if available
    if check_complete_path.is_file():
        files[f"{vm_skill_dir}/scripts/check-complete.sh"] = check_complete_path.read_text()

    return Skill(
        name=skill_name,
        description=(
            "Planman provides Manus-style file-based planning. It creates "
            "task_plan.md, findings.md, and progress.md. Use for complex "
            "multi-step tasks requiring more than five tool calls."
        ),
        files=files,
    )


async def main():
    skill = load_skill()

    print("Starting BoxLite VM with Planman skill...")

    async with ClaudeBox(
        session_id="planning-demo",
        skills=[skill],
    ) as box:
        print("VM running. Invoking planning session...\n")

        result = await box.code(
            f"/{skill.name}:plan\n\n"
            "Task: Build a REST API endpoint for user authentication with JWT tokens. "
            "Plan the implementation phases, identify the key files to create, "
            "and list the dependencies needed."
        )

        print("=== Claude Code Output ===")
        print(result.response)
        print("==========================")

        # Show what planning files were created inside the VM
        files_result = await box.code(
            "ls -la task_plan.md findings.md progress.md 2>/dev/null && "
            "echo '---' && head -20 task_plan.md 2>/dev/null"
        )
        print("\n=== Planning Files in VM ===")
        print(files_result.response)

    print("\nSession complete. Workspace persists at ~/.claudebox/sessions/planning-demo")
    print("Reconnect later with: ClaudeBox.reconnect('planning-demo')")


async def persistent_session_example():
    """
    Example of a multi-session workflow.
    Session 1 creates the plan. Session 2 continues from it.
    """
    skill = load_skill()

    # Session 1
    async with ClaudeBox(session_id="multi-session-demo", skills=[skill]) as box:
        await box.code(
            f"/{skill.name}:plan\n\n"
            "Task: Refactor the user service to support multi-tenancy."
        )
        print("Session 1 complete. Plan created inside VM.")

    # Session 2 — same workspace, plan files intact
    async with ClaudeBox.reconnect("multi-session-demo") as box:
        result = await box.code(
            "Read task_plan.md and continue with the next incomplete phase."
        )
        print("Session 2:", result.response[:200])

    # Clean up
    await ClaudeBox.cleanup_session("multi-session-demo", remove_workspace=True)
    print("Workspace cleaned up.")


if __name__ == "__main__":
    asyncio.run(main())
