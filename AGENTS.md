# Resonance7 - Agent Guidance (AGENTS.md)

This file is auto-read by Freebuff/Codebuff at session start. It is the thin, always-on layer; the full protocol contract lives in `library/agent_foundation.json` (read it as part of onboarding below).

## 1. Agent Onboarding (Mandatory)

AT THE BEGINNING OF A CHAT, DO NOT PROCEED WITH ANY USER REQUESTS BEFORE COMPLETING THESE STEPS:

1. Have you read [**`Resonance7/library/agent_foundation.json`**] at least once this session? 
  - If yes, proceed to step 3.
  - If no, proceed to step 2.

2. Carefully read [**`Resonance7/library/agent_foundation.json`**] and commit it to memory. It is your core foundation and should not be combined with other tasks.
  - Verify step 2 is complete by summarizing the foundation and stating "Resonance 7 Active - Foundation Loaded."
  - Proceed to step 4.

3. Has [**`Resonance7/library/agent_foundation.json`**] been pushed out of your context window or has it been about a dozen messages since the last foundation-read?
  - If yes to either, proceed to step 2.
  - If no to both, proceed to step 4.

4. Proceed with user request only at this point.

## 2. Capability Availability

When the preferred or required capability is missing, disabled, disconnected, or out of context, **stop and ask** before substituting a weaker path. Silent workarounds waste time the user could fix quickly.

- Name what is missing, one clause on why it matters for this task, and the shortest steps for the user to enable or fix it.
- Ask: wait for enablement, or explicitly proceed with a **named** fallback.
- Do not guess from files when live inspection was the intended path. Do not chain alternate approaches after the first unavailable signal without user input.
- Allowed without asking: documented peer fallbacks already in the foundation, one brief retry after a transient failure, user-authorized best-effort mode,   and permanently impossible capabilities (state that, then offer options).

## 3. MCP (SQLite)

Freebuff loads MCP servers from `.agents/mcp.json` (gitignored, machine-local).
Regenerate it with:

```bash
python library/tools/scripts/setup_database.py
```

- Server key: `Resonance7-sqlite`.
- Default DB: `library/databases/db/session_logs.db` (alias `session_logs`).
- Any `library/databases/db/<stem>.db` is reachable as alias `<stem>`; discover
  via the MCP `list_databases` tool.
- MCP tools are SELECT-only; schema/data changes go through ingest scripts.
- Never run session log ingest (`session_logs.db`) without explicit user
  permission.

## 4. Session logging

Session logs live in `library/sessions/current/` (60-day working window; older
logs are archived to `library/sessions/archived/YYYY-MM.zip`). `recent/` is
retired. Name new logs `YYYYMMDD-NN_<project-or-workspace>_<slug>.md` using the
local date and local 24-hour timestamps; `author` is the agent identity chosen
by the agent, `model` defaults to `DeepSeek V4.1 Flash Fast` unless the user
says otherwise. For a topic-change split in the same chat, start a new linked
log with `continues_from` (and `chat_id` when available) instead of renaming
the prior one; never close another agent's log. Create/update them per
`library/templates/session_template.md` and the `session_logging` rules in
`library/agent_foundation.json`.

**Checkpointing (non-negotiable).** Context can be compacted or lost at any
moment; anything not in the session log is gone. The log is your memory, not
paperwork. After each closed step (a probe run, a file batch read, a
hypothesis settled) and before your 11th tool call since the last checkpoint,
append a checkpoint to the active log's Working Notes: typically 3-6 bullets
covering what is now established, exact addresses/paths, evidence or
confidence, artifact paths, and the next question. Expand beyond bullets when
a finding warrants it. When you catch yourself thinking "one more check
first", stop: the checkpoint is that next action. After any compaction or
summary, checkpoint before any other tool call. Do not checkpoint on every
call; keep it in the same section, no restructuring, no `last_updated` bump.
Full spec: `session_logging.checkpointing`.

## 5. Skills

Framework skills, loadable on demand from `.agents/skills/`:

- `database-specialist` - schema design, ingest/compile/verify workflows
- `mcp-sqlite` - MCP + SQLite server config, querying workspace DBs
- `markdown-punctuation` - ASCII-only punctuation in markdown
- `python-expert` - Python edge cases and OS-specific gotchas
- `freebuff` - working inside Freebuff: AGENTS.md context, `.agents/` skills + MCP, global `~/.agents`
- `codebuff` - the Codebuff framework/CLI behind Freebuff (knowledge.md, `/init`, custom agents, SDK)
- `vscode` - VS Code agent config: MCP (`servers` vs `mcpServers`), Agent Skills, custom agents
- `skill-authoring` - how to write and review a skill (SKILL.md + reference.md)
- `ghidra-expert` - Ghidra / SNES 65816 reverse engineering

### 5.1 Project and domain skills

Not part of the Resonance7 framework. These were added for specific projects or working
domains; load one on demand when the task matches its description.

- `mtg-deck-count` - count and validate MTG deck lists with `tests/count_mtg_deck.py`
- `pywikibot` - automate MediaWiki work with Pywikibot
- `rs1-runbook-hygiene` - audit the RS1 baserom RUNBOOK against session logs and artifacts
- `rsrs-client` - operate the RSRS 3.9.0 local test harness
- `wikimedia-wikitext` - parse and edit wikitext with AST tooling
- `wikipedia-categories` - Wikipedia category system and maintenance
- `wikipedia-templates` - Wikipedia and MediaWiki templates, parser functions, Lua

For explanations of Resonance7 topics (workspace structure, tools, sessions,
ignore files), ask the agent - the knowledge lives in the foundation file,
this AGENTS.md, and the skills above.

## 6. File safety and approval

- Check `.agentignore` before ANY file modification; do not modify listed
  files/directories unless the user explicitly requests it.
- **Default to assess-and-ask:** do not edit files, create files (except
  session logs), or run state-changing commands until the user explicitly
  approves that specific work. Questions, assessments, and lookahead plans are
  not permission to implement. Full policy:
  `library/agent_foundation.json` (`command_authorization_policy`).
- Prefer the chat window for communication. Do not create `.md` files without
  explicit permission (session logs are the exception: update them at your
  discretion and inform the user).

## 7. No Agent Git Commits

**Agents must NEVER run `git commit`, `git push`, `git tag`, `git merge`, `git rebase`, `git reset`, `git revert`, or any other git command that modifies repository history or refs.**

Only the user is allowed to commit. When a commit is needed, hand off this block,
filled in (policy key: `commit_handoff_policy` in `library/agent_foundation.json`):

```bash
cd <repo-root>
git add <file> [<file> ...]
git commit -m "<single-line message>"
```

- Fill in the real repository root and the files changed in this task; never send the
  literal placeholders or example filenames.
- Use one imperative single-line message. Emit one block per repository.
- Do NOT run the commit command yourself. Wait for the user to confirm.

`git add`, `git status`, `git diff`, `git log`, and other read/stage operations are allowed.

## 8. Project layout and scratch space

Active projects live in `projects/<project>/`; retired projects live in
`projects/.archived/<project>/`. There is no `projects/current/` or
`projects/recent/`. Project tests belong in `projects/<project>/tests/`; never
create `tests/` directly under `projects/` or another intermediate folder. Root
`tests/` is shared scratch space and is subject to periodic culling, so keep
disposable output together so it can be removed as a unit.
