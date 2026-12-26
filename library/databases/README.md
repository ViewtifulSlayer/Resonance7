# Databases

Canonical location for MCP-queryable SQLite databases in the Resonance7 framework.

## Directory layout (initial clone)

```
library/databases/
  README.md              <- You are here
  schemas/               <- SQL schemas (e.g. session_logs.sql)
  scripts/               <- Ingest and maintenance scripts (e.g. ingest_session_logs.py)
  tests/                 <- Local regression tests for ingest and maintenance scripts
  db/                    <- Local SQLite files (gitignored; created on demand)
    session_logs.db      <- Optional: from session_tools.py --ingest (MCP default)
  workspace_mcp_servers.md      <- local copy from library/templates/ (gitignored)
```

After workspace setup, `sources/` may also appear (see root `README.md`).

## Git, indexing, and agents

| What | Git | Editor index | Agent edit |
|------|-----|--------------|------------|
| `README.md`, schema, ingest script | Tracked (allow-list) | Indexed | Allowed (schema/ingest); docs via normal rules |
| `workspace_mcp_servers.md` | Ignored (local) | Indexed when present | Local MCP notes; copy from `library/templates/workspace_mcp_servers.md` when needed |
| `db/session_logs.db` | Ignored (local) | Excluded (binary); path in this README | Protected; create via `session_tools.py --ingest` |
| `db/*.db` (all) | Ignored | Excluded | Protected |
| `sources/**` | Ignored | Excluded | Allowed |

Agents should use this README and `workspace_mcp_servers.md` for DB paths and MCP aliases, not assume absence from the index means missing.

## Default MCP database

- **File**: `library/databases/db/session_logs.db`
- **MCP alias**: `session_logs`
- **When to use**: Past session recall, FTS search over ingested session markdown.

If `database_path` is omitted, the SQLite MCP server defaults to `session_logs`. Prefer passing `database_path: "session_logs"` for clarity.

Other databases under `library/databases/db/` use the filename stem as alias (e.g. `ffl_disassembly`). Use MCP tool `list_databases` to discover aliases after adding files.

Optional env overrides (in `.agents/mcp.json`): `DEFAULT_DB_PATH`, `SESSION_LOGS_DB_PATH`, or legacy `KNOWLEDGE_BASE_DB_PATH`.

## Setup

1. Run `python library/tools/scripts/setup_database.py` from the workspace root (writes `.agents/mcp.json`, installs npm deps). The `db/` folder is created on demand when a database is added.
2. Reload your editor.
3. Optional: run `python library/tools/scripts/session_tools.py --ingest` to create or refresh `session_logs.db`.
4. Query via MCP tools (`execute_query`, `get_tables`, etc.) with `database_path: "session_logs"`.

See `library/tools/mcp_sqlite_server/README.md` and `library/databases/workspace_mcp_servers.md` for details.

## Tests

Run the database ingest regression tests from the workspace root:

```bash
python -m unittest discover -s library/databases/tests -p "test_ingest_*.py"
```

## Adding more databases

1. Place the `.db` file in `library/databases/db/<name>.db`.
2. Reload your editor (restarts the MCP server). The alias is the filename **stem** (e.g. `ffl_disassembly.db` -> `ffl_disassembly`).
3. Call MCP tool `list_databases` to see all aliases and paths, or pass `database_path: "<stem>"` on other tools.
4. Document purpose in `library/docs/` or your local `workspace_mcp_servers.md` when you add a DB agents should know about (not in tracked `README.md`).

No per-database edits to `.agents/mcp.json` or `server.js` are required for standard drops under `db/`. Absolute paths still work.
