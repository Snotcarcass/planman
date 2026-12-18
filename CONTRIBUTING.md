# Contributing

## Project layout

The canonical skill source is:

```text
skills/planning-with-files/
```

Language variants live under directories that follow this pattern:

```text
skills/i18n/planning-with-files-<lang>/
```

Keep them one directory below `skills/`. The Claude Code plugin scan reads `skills/*/SKILL.md` and does not recurse, so a variant placed directly under `skills/` is registered for every plugin user and its description is added to every session's system prompt. `tests/test_plugin_skill_surface.py` fails if that happens.

IDE adapter variants live under these directories:

```text
.codebuddy/
.codex/
.cursor/
.dsh/
.factory/
.hermes/
.mastracode/
.opencode/
.pi/
```

The `clawhub-upload/` directory is gitignored and handled manually. Do not rely on it as the source of truth for repository changes. For a release, run `python scripts/build-clawhub-upload.py`, then run `python scripts/build-clawhub-upload.py --verify` and require the complete folder to match the canonical tracked inventory. Manually upload the entire `clawhub-upload/` folder at clawhub.io.

## Running tests

Install the repository test runner and run the main cross-platform suite:

```sh
python -m pip install pytest PyYAML
python scripts/sync-ide-folders.py
python -m pytest tests/ -q
```

The optional Linux secure-planning profile has a separate standard-library
`unittest` suite. Run it with Python 3.10 or newer as a **non-root** user:

```sh
python -I -B -m unittest discover -s secure-planning/tests -v
```

GitHub Actions runs a focused repository smoke subset on Linux, macOS and
Windows, plus the secure-planning suite on Linux; it does not claim the full
host-adapter suite. Run the full repository suite locally before submitting
changes. Some adapter-specific tests load ignored host trees directly; the
canonical sync command only updates adapter roots that already exist, so a
missing host tree must be provisioned before those tests can run. Secure-
planning sandbox/deployment checks
that require separately provisioned bubblewrap, libseccomp, UIDs or a reviewed
rootfs are operational checks and are not implied by a passing unit-test run.

## Submitting a PR

Use a focused branch name that describes the type of change:

```text
fix/short-description
feat/short-description
docs/short-description
```

Use Conventional Commits for commit messages:

```text
fix: describe the bug fix
feat: describe the new behavior
docs: describe the documentation change
```

Keep each pull request to one logical change. A documentation fix, a language variant update, and a test change should usually be separate pull requests.

When opening the pull request, include:

- What changed
- Why it changed
- How you tested it
- Any known limitations or platform-specific notes

If the pull request closes an issue, include the issue reference in the description:

```text
Closes #123
```
