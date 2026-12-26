# Sessions - Session Management and Logging

Session logs live under **`library/sessions/`** in the Resonance7 foundation repo.

## Directory Structure

```
library/sessions/
├── current/      # Active/recent sessions (60-day working window)
└── archived/     # Monthly zip archives (YYYY-MM.zip)
```

`current/` is created on demand by `session_tools.py`; `archived/` is populated by maintenance. The former `recent/` folder was retired on 2026-12-26: logs now stay in `current/` for 60 days, then are archived to monthly zips and removed from `current/`.

## Session Lifecycle

1. **Active** - Sessions start in `current/` with "Active" status
2. **Handoff** - Marked as "Handoff" when ready for the next agent
3. **Completed** - Final status when work is finished
4. **Archived** - After 60 days, archived into `archived/YYYY-MM.zip` and removed from `current/`

## Session File Format

### Naming Convention
- **Format**: `YYYYMMDD-NN_<project-or-workspace>_<slug>.md` (e.g. `20261226-01_workspace_session-logging.md`)
- **Leading identity**: `YYYYMMDD-NN` is the canonical session ID (local date + sequential number per day)
- **Project segment**: project folder name when working inside one project; `workspace` when not project-specific
- **Slug**: short lowercase ASCII topic/task slug
- **Legacy names**: older `YYYYMMDD-NN.md` files and legacy `_ptN` names remain valid; new logs should not use `_pt` suffixes
- **Same-chat splits**: start a new log with a new number and link it with `continues_from` (and optional `chat_id` / reciprocal `continued_by`); never rename or automatically close the prior log

### Structure
Sessions follow the template in `library/templates/session_template.md`:
- **YAML frontmatter**: metadata (title, author, model, timestamps, status, description, optional chat/split links)
- **Template sections**: Summary, Key Decisions & Rationale, Working Notes (with `### Checkpoint` entries), Next Work Items, Related Sessions, Sources; other digest sections are optional
- **Metadata rules**:
  - `created`: Never modify after initial creation (local 24-hour time, `YYYY-MM-DD HH:MM:SS`)
  - `last_updated`: Update only when adding sections, completing work, adding files
  - `status`: Active -> Handoff -> Completed
  - `author`: agent identity chosen by the agent (default `Freebuff / Buffy`)
  - `model`: model identifier; default `DeepSeek V4.1 Flash Fast` unless the user states otherwise
  - `category`: retired; older logs may still contain it
  - `chat_id` / `continues_from` / `continued_by`: optional same-chat split links

## Session Management

### Tools

```bash
python library/tools/scripts/session_tools.py           # interactive
python library/tools/scripts/session_tools.py --prune   # maintenance
python library/tools/scripts/session_tools.py --ingest  # refresh session_logs.db (requires user permission)
```

### Maintenance
- **Daily/working window**: logs remain in `current/` for 60 days
- **After 60 days**: archived into `archived/YYYY-MM.zip` and removed from `current/`
- **Archived logs**: ingested from monthly zips in place (no unzipping)

## Integration

- **Foundation repo**: Open the Resonance7 root (or a multi-root `.code-workspace` pairing) for shared sessions
- **MCP recall**: Ingested logs in `library/databases/db/session_logs.db` via `library/databases/scripts/ingest_session_logs.py` (or `session_tools.py --ingest`)
- **Template**: `library/templates/session_template.md`

## Purpose

Session logs support knowledge persistence, context continuity across agents, project history, and handoff documentation.

## Best Practices

- Keep session logs focused and well-structured; use the slim template and write concise checkpoints with established facts, paths, and next questions
- Update `last_updated` only when adding substantive content
- Split long sessions on a real topic change after compaction by creating a new linked log (same `author`/`model`, `continues_from`), never by renaming an old log
- Run maintenance tools periodically
- Run ingest only when the user explicitly requests it
