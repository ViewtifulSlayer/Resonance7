# MCP SQLite Server Setup Guide

Quick setup instructions for configuring the SQLite MCP server for Freebuff (VS Code).

**Quick setup (recommended):** from the Resonance7 workspace root, run `python library/tools/scripts/setup_database.py`. That writes a project-level `.agents/mcp.json` with absolute paths, runs `npm install` in this folder with the same Node, then `npm audit fix`, and tells you to reload your editor. Use `--dry-run` to only print the JSON; use `--skip-audit-fix` to skip the audit step. If Node 18+ is missing, the script prints install links. A placeholder-only JSON template lives at `library/templates/mcp.json.example`. Add `--portable` to omit the Node executable and database paths; see [Portable configuration](#portable-configuration).

## Step 1: Install Dependencies

```bash
cd library/tools/mcp_sqlite_server
npm install
```

This installs:
- `@modelcontextprotocol/sdk` - MCP protocol implementation
- `better-sqlite3` - Fast SQLite3 library for Node.js

## Step 2: Configure MCP

Add the server to **`.agents/mcp.json`** at the workspace root, or let `setup_database.py` generate it:

```json
{
  "mcpServers": {
    "Resonance7-sqlite": {
      "command": "node",
      "args": [
        "${workspaceFolder}/library/tools/mcp_sqlite_server/src/server.js"
      ],
      "env": {
        "DEFAULT_DB_PATH": "${workspaceFolder}/library/databases/db/session_logs.db"
      }
    }
  }
}
```

**Important**:
- On Windows, if `node` is not on PATH for your editor, set `"command"` to the **full path** to `node.exe` (see the mcp-sqlite skill).
- Optional: set `DEFAULT_DB_PATH`, `SESSION_LOGS_DB_PATH`, or `KNOWLEDGE_BASE_DB_PATH` to override the default `library/databases/db/session_logs.db`.
- If `${workspaceFolder}` is not expanded by your editor, replace it with your workspace root using **escaped backslashes** on Windows (e.g. `C:\\Users\\you\\Resonance7\\library\\tools\\...`).

- For a portable entry, run `setup_database.py --portable` (or `setup.py --configure-mcp --portable`). It writes `"command": "node"` and no `env` block; see [Portable configuration](#portable-configuration).

Then **reload your editor** so the MCP server connects.

## Step 3: Verify Installation

After reloading your editor:

1. Open a chat with an agent
2. The agent should now have access to these tools:
   - `execute_query` - Run SQL queries
   - `get_tables` - List database tables
   - `get_table_schema` - Get table structure
   - `get_database_info` - Get database statistics

3. **Test it:**
   ```
   Use get_tables tool to list all tables in the knowledge base
   ```

## Troubleshooting

### MCP Server Not Connecting

- **Check Node.js**: Ensure Node.js 18+ is installed and in PATH
  ```bash
  node --version
  ```

- **Check Paths**: Verify all paths in the MCP config are correct and absolute
- **Check Permissions**: Ensure the database file is readable
- **Check editor MCP logs**: open the Output panel and select "MCP" to see connection logs

### "Command not found: node"

- Install Node.js from [nodejs.org](https://nodejs.org/)
- Or ensure Node.js is in your system PATH
- Reload your editor after installing Node.js

### Database Not Found

- Portable mode has no `env` block; check that `node` resolves and that `args` points at the checkout's `server.js`
- In default mode, verify `env.DEFAULT_DB_PATH` (or the other env vars above)
- Use absolute paths (full path from drive letter)
- Check that the database file exists at that location

### Native Module Build Errors

If `better-sqlite3` fails to install:

```bash
# Windows (may need Visual Studio Build Tools)
npm install --build-from-source better-sqlite3

# Or use prebuilt binaries
npm install better-sqlite3
```

## Portable configuration

`setup_database.py --portable` writes the managed entry without a pinned Node executable and without a database path:

```json
{
  "mcpServers": {
    "Resonance7-sqlite": {
      "command": "node",
      "args": ["C:\\path\\to\\Resonance7\\library\\tools\\mcp_sqlite_server\\src\\server.js"]
    }
  }
}
```

There is no `env` block. `server.js` resolves `library/databases/db/` from its own location, so the default `session_logs.db` is found without `DEFAULT_DB_PATH`.

- **Requirements**: `node` must be on `PATH` when the editor launches the server. If the editor's `PATH` differs from your shell's, the launch fails with "command not found: node".
- **Node upgrades**: the entry survives them because it does not name a Node executable.
- **Checkout moves**: it does not survive them. `args` is still an absolute path to `server.js`, so moving or renaming the checkout requires regenerating `.agents/mcp.json`.
- **Native module**: `better-sqlite3` is built during `npm install` for the Node that ran it. Keep the `PATH` Node the client launches on the same major version as the install Node, or reinstall the module.

`setup.py --configure-mcp --portable` and `setup.py --all --portable` forward the same flag.

## Next Steps

Once configured, agents can query the database directly:

```
Use execute_query tool with:
- query: SELECT title FROM pages WHERE title LIKE 'XMBML%' LIMIT 10
```

No terminal output capture needed - results come directly through MCP tools!
