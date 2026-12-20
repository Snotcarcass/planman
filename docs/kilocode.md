# Kilo Code Support

Planman (formerly Planning with Files) is fully supported on Kilo Code through native skills.

## Quick Start

1. Open your project in Kilo Code
2. Skills load automatically from global (`~/.kilocode/skills/`) or project (`.kilocode/skills/`) directories
3. Start a complex task — Kilo Code will automatically create planning files

## Installation

### Quick Install (Project-Level)

Clone or copy the skill to your project's `.kilocode/skills/` directory:

The repository keeps the former `planning-with-files` skill as a full compatibility
alias. Use `planman/skills/planning-with-files` instead of
`planman/skills/planman` only when you specifically need the old skill ID.

**Unix/Linux/macOS:**
```bash
# Option A: Clone the repository
git clone https://github.com/Snotcarcass/planman.git

# Copy the skill to Kilo Code's skills directory
mkdir -p .kilocode/skills
cp -r planman/skills/planman .kilocode/skills/
```

**Windows (PowerShell):**
```powershell
# Option A: Clone the repository
git clone https://github.com/Snotcarcass/planman.git

# Copy the skill to Kilo Code's skills directory
New-Item -ItemType Directory -Force -Path .kilocode\skills
Copy-Item -Recurse -Force planman\skills\planman .kilocode\skills\
```

### Manual Installation (Project-Level)

Copy the skill directory to your project:

**Unix/Linux/macOS:**
```bash
# From the cloned repository
mkdir -p .kilocode/skills
cp -r planman/skills/planman .kilocode/skills/
```

**Windows (PowerShell):**
```powershell
# From the cloned repository
New-Item -ItemType Directory -Force -Path .kilocode\skills
Copy-Item -Recurse -Force planman\skills\planman .kilocode\skills\
```

### Global Installation (User-Level)

To make the skill available across all projects:

**Unix/Linux/macOS:**
```bash
# Copy to global skills directory
mkdir -p ~/.kilocode/skills
cp -r planman/skills/planman ~/.kilocode/skills/
```

**Windows (PowerShell):**
```powershell
# Copy to global skills directory (replace YourUsername with your actual username)
New-Item -ItemType Directory -Force -Path C:\Users\YourUsername\.kilocode\skills
Copy-Item -Recurse -Force planman\skills\planman C:\Users\YourUsername\.kilocode\skills\
```

### Verifying Installation

After installation, verify the skill is loaded:

1. **Restart Kilo Code** (if needed)
2. Ask the agent: "Do you have access to the Planman skill?"
3. The agent should confirm the skill is loaded

**Testing PowerShell Scripts (Windows):**

After installation, you can test the PowerShell scripts:

```powershell
# Test init-session.ps1
.\.kilocode\skills\planman\scripts\init-session.ps1

# Test check-complete.ps1
.\.kilocode\skills\planman\scripts\check-complete.ps1
```

The scripts should create `task_plan.md`, `findings.md`, and `progress.md` files in your project root.

### File Structure

```
~/.kilocode/skills/planman/          (Global)
OR
.kilocode/skills/planman/             (Project)
├── SKILL.md              # Skill definition
├── examples.md           # Real-world examples
├── reference.md          # Advanced reference
├── templates/            # Planning file templates
│   ├── task_plan.md
│   ├── findings.md
│   └── progress.md
└── scripts/              # Utility scripts
    ├── init-session.sh    # Unix/Linux/macOS
    ├── check-complete.sh  # Unix/Linux/macOS
    ├── init-session.ps1  # Windows (PowerShell)
    └── check-complete.ps1 # Windows (PowerShell)
```

**Important**: The `name` field in `SKILL.md` must match the directory name (`planman`).

## File Locations

| Type | Global Location | Project Location |
|------|-----------------|------------------|
| **Skill** | `~/.kilocode/skills/planman/SKILL.md` | `.kilocode/skills/planman/SKILL.md` |
| **Templates** | `~/.kilocode/skills/planman/templates/` | `.kilocode/skills/planman/templates/` |
| **Scripts (Unix/Linux/macOS)** | `~/.kilocode/skills/planman/scripts/*.sh` | `.kilocode/skills/planman/scripts/*.sh` |
| **Scripts (Windows PowerShell)** | `~/.kilocode/skills/planman/scripts/*.ps1` | `.kilocode/skills/planman/scripts/*.ps1` |
| **Your Files** | `task_plan.md`, `findings.md`, `progress.md` in project root |

## Quick Commands

**For Global Installation:**

**Unix/Linux/macOS:**
```bash
# Initialize planning files
~/.kilocode/skills/planman/scripts/init-session.sh

# Verify task completion
~/.kilocode/skills/planman/scripts/check-complete.sh
```

**Windows (PowerShell):**
```powershell
# Initialize planning files
$env:USERPROFILE\.kilocode\skills\planman\scripts\init-session.ps1

# Verify task completion
$env:USERPROFILE\.kilocode\skills\planman\scripts\check-complete.ps1
```

**For Project Installation:**

**Unix/Linux/macOS:**
```bash
# Initialize planning files
./.kilocode/skills/planman/scripts/init-session.sh

# Verify task completion
./.kilocode/skills/planman/scripts/check-complete.sh
```

**Windows (PowerShell):**
```powershell
# Initialize planning files
.\.kilocode\skills\planman\scripts\init-session.ps1

# Verify task completion
.\.kilocode\skills\planman\scripts\check-complete.ps1
```

## Migrating from Cursor/Windsurf (Windsurf became Devin Desktop in June 2026)

Planning files are fully compatible. Simply copy your `task_plan.md`, `findings.md`, and `progress.md` files to your new project.

## Additional Resources

**For Global Installation:** (installed at `~/.kilocode/skills/planman/`)
- [Examples](../skills/planman/examples.md) - Real-world examples
- [Reference](../skills/planman/reference.md) - Advanced reference documentation
- [PowerShell Scripts](../skills/planman/scripts/) - Utility scripts for Windows

**For Project Installation:** (installed at `.kilocode/skills/planman/`)
- [Examples](../skills/planman/examples.md) - Real-world examples
- [Reference](../skills/planman/reference.md) - Advanced reference documentation
- [PowerShell Scripts](../skills/planman/scripts/) - Utility scripts for Windows
