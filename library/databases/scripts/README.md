# Database scripts

## Session log ingest

Ingests `library/sessions/current/` and `library/sessions/archived/*.zip` into `session_logs.db` for MCP queryable recall. Archives are read in place (no unzipping). `recent/` is retired; current/ is a 60-day window before archiving.

**Layout under `library/databases/`**

```
library/databases/
  schemas/session_logs.sql
  scripts/ingest_session_logs.py
  db/session_logs.db
```

### Run

From the workspace root (preferred):

```bash
python library/tools/scripts/session_tools.py --ingest
```

Or directly:

```bash
python library/databases/scripts/ingest_session_logs.py
```

Options: `--db-path`, `--sessions-root`, `--no-archives`, `--current-only`, `--dry-run`, `--check`. See script docstring and `library/databases/README.md`.

Re-run ingest only when you explicitly want the DB refreshed.
