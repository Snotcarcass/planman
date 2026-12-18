# Read-only presentation for Arena Agent Mode

The optional briefing server presents one selected plan as a calm research workspace. The overview shows the recorded goal, next step, current phase and native phase list. Plan, Progress and Findings show the source documents; Artifacts contains those files and other immediate Markdown files in a named plan directory. The report never changes plan files, runs their commands or decides whether a finding is true.

## Start in Arena

Set `PWF_SKILL_DIR` to the absolute path of the installed `planning-with-files` skill. From the project root, select the intended plan using the existing `PLAN_ID` or `PWF_PLAN_ROOT` rules. Ask the agent to start the following with Arena's background-process tool, not a blocking shell call:

```sh
python3 "$PWF_SKILL_DIR/scripts/presentation.py" --host 0.0.0.0 --port 8765
```

Open the live preview. Access keys are off by default. To require one, add `--access-key` to the command and enter the key printed in the process log; the key changes on every start. Stop the background process when finished. This requires Python 3.9+ and `sh` for the existing resolver. No Python packages or network access are required.

The server defaults to `127.0.0.1` for local use; `0.0.0.0` is needed for Arena's preview proxy and exposes the server to the sandbox network. **Without a key, anyone who can reach the server can read and export the selected content.** Arena preview access controls are provided by the host and are not verified by this server; do not assume they protect other hosts or networks. For sensitive material, use `--access-key` and a trusted preview/network. With a key, anyone who has both the key and network/preview access can read the content. Do not publish the key or include secrets in planning files. The key is a capability, not a substitute for a secure network or host authentication. The server provides no write API. It does not upload content to an external service.

## What is included

- Always: `task_plan.md`, `progress.md`, and `findings.md` in the resolved plan directory. A missing or unreadable plan stops startup; missing companions are reported.
- Named plans: up to 40 other immediate, non-hidden `.md` files, sorted by filename. No recursive search. Symbolic links, non-regular files, invalid UTF-8 and files over 256 KiB are excluded or reported.
- Legacy root plans: only the core three files. Other repository Markdown is not automatically exposed.
- To include a specific project document, add `--artifact docs/notes.md` to the server command; the option may be repeated up to ten times. Paths must be project-relative non-hidden Markdown paths, without traversal or symbolic links. Explicitly selected files appear in Artifacts and are included in exports.

Only the first 1,000 directory entries are inspected when discovering named-plan artifacts; the report warns when that limit or the 40-artifact limit is reached.

Selection uses the skill's shell resolver, including the ambiguity probe. An invalid explicit `PLAN_ID` or invalid root pin fails closed; a named selection never falls back to the root plan. A server is bound to its selected directory at startup; restart it to select another plan. The shared active pointer does not bind an Arena conversation to a task.

Native English `### Phase N: ...` headings and status lines are summarized conservatively. A phase marked complete with an unchecked item is shown as in progress; missing or repeated statuses are unknown. Other formats remain visible in the original document, not interpreted as completion. Markdown task-list items appear as read-only checkboxes; changing a checkbox is not supported. The renderer deliberately supports a small Markdown subset and renders raw HTML as text; it never loads remote images. Links are limited to HTTP(S) and open separately. This is a presentation, not a Markdown editor, validator, independent test result or approval gate.

## Live state and snapshot

The browser refreshes the files approximately every five seconds. The header shows the last successful read, not proof that the underlying notes are current. If a later read fails, the last successful view remains visible and is marked as such. Each file is read separately, so a refresh can observe files at different instants while another process writes them. Overview notices can be dismissed by clicking them and are dismissed when leaving Overview. Dismissal lasts until the page is reloaded; new or changed notices can still appear on Overview.

The Progress view includes a vertical connected timeline above the original text journal. Entries alternate around a single wire on wide screens and use one column on narrow screens; their numbers and top-to-bottom position indicate file order. It groups recognized English `## Session: ...` and `### Phase N: ...` headings and their bullet entries. It also recognizes `## Planning session` with `### Actions Taken`, presenting each top-level action as a separate entry. Entries remain in file order; dates, elapsed time and completion are not inferred. **Open journal entry** opens the complete recorded entry in a modal; Close or Escape dismisses it and returns focus to the timeline. **Show in Progress** closes the modal, scrolls to the corresponding source entry and highlights it; use **Clear highlight** to remove the highlight. Up to 100 groups and eight short entries per group appear in the timeline; the complete journal remains below it. Unrecognized formats are not converted into a timeline. The timeline is also included in snapshot exports and uses a single-column layout when printed.

The Plan view starts with a compact, source-based goal, current-work and recorded-phase overview, followed by the full plan. Plan, Progress and Findings offer a collapsed Contents list linking to rendered source headings; it lists up to 100 headings, while the full documents remain available. Goal, current-work and phase headings link to their rendered source headings when an unambiguous source anchor is available. Phase statuses retain the conservative interpretation described above.

The overview shows excerpts from `## Research Findings` when available, or falls back to `## Existing work and evidence`. It labels their source section and does not treat the excerpts as independently verified. Recorded current work and the next step lead the overview. Long next steps and goals begin as excerpts; expand them for the full text and its limitations. Progress and findings excerpts and the recorded phase list are collapsed initially; open them to read their full extracted entries. These are excerpts, not agent-authored summaries, and the full source documents remain available. Other headings remain accessible in the full Findings view.

The Dark mode button toggles light and dark themes. Dark mode is the default; a manual choice is saved locally when browser storage is available and takes precedence on later visits. A snapshot uses its own browser's stored choice when available, otherwise dark mode. Print output uses a light theme.

The overview lays out current work and next steps side by side when space allows, with the agent-authored briefing across the available width and recorded progress and findings below it. Briefing items wrap to fit and stack on narrow screens.

An optional agent-authored `presentation-summary.json` can provide labeled observations, limitations, failures, hypotheses, decisions, next actions, explicitly identified conflicting evidence and short timeline labels, each with exact source passages and whole-file hashes. The viewer labels these as agent-authored, provides source links, and withholds stale, unavailable or invalid summaries and lists the validation state of each affected source. Source matches do not verify the interpretation or resolve contradictions. Creating and reviewing this separate artifact is an agent task, not a server operation; see the [summary format](../skills/planning-with-files/presentation-links.md#agent-authored-summaries-optional). Summaries and evidence are included in snapshots.

The agent presenting the report also analyzes the core documents for meaningful references and can write a separate `presentation-links.json` map in the selected plan directory, following the installed [agent link guide](../skills/planning-with-files/presentation-links.md). The server validates exact source lines and target headings and displays surviving agent suggestions with dotted underlines and a warning; it does not verify their meaning. Invalid or stale suggestions are omitted. The AI agent must review and update its map when the files change; the server itself does not run a model or modify the Markdown. A snapshot contains the validated suggestions at export time.

Independently, Progress and Findings automatically link literal references to unambiguous headings or core filenames in the other core documents. Native phase headings can also be referenced as `Phase 1`, when that is unambiguous. Links navigate to the corresponding document and heading, including in exported snapshots. The matching is local and deterministic; it does not use an AI model, infer semantic relationships, or verify claims. Ambiguous headings, missing files, generic or unsupported headings, fenced code, and arbitrary project artifacts do not get inferred destinations. Existing external Markdown links are preserved, and inline code is left alone except for exact core filenames. The underlying files are not modified.

**Export snapshot** downloads a self-contained HTML copy of the current server read. It contains the full included file contents, not just the overview. Review that scope before sharing. The timestamp identifies the read; the export does not update. It works without the server and can be printed or saved as PDF by the browser. The export itself is sensitive if the included documents are sensitive.

For other hosts, run the same script locally without `--host` and open `http://127.0.0.1:8765/`. This optional tool currently uses the POSIX resolver and its overview parser understands the English native plan format; translated and nonstandard files are still readable but are not automatically interpreted.
