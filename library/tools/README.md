# Tools

Universal Python and Node tooling for the Resonance7 foundation workspace. Run commands from the **repository root**.

## Python scripts (`scripts/`)

| Script | Purpose |
|--------|---------|
| [**`scripts/setup.py`**](scripts/setup.py) | First-run setup/doctor: report prerequisites, create runtime dirs, configure MCP, install missing items |
| [**`scripts/setup_database.py`**](scripts/setup_database.py) | Write/merge `.agents/mcp.json` (framework SQLite entry), run `npm install` in `mcp_sqlite_server/` |
| [**`scripts/session_tools.py`**](scripts/session_tools.py) | Create and maintain session logs under **`library/sessions/`** |

Quick help:

```bash
python library/tools/scripts/setup.py --help
python library/tools/scripts/setup_database.py --help
python library/tools/scripts/session_tools.py --help
```

## MCP SQLite server (Node)

[**`mcp_sqlite_server/`**](mcp_sqlite_server/) implements the MCP server for SQLite (including **`session_logs.db`**). Freebuff starts it per **`.agents/mcp.json`**.

- [**`mcp_sqlite_server/README.md`**](mcp_sqlite_server/README.md) - Behavior, env vars, database aliases
- [**`mcp_sqlite_server/SETUP.md`**](mcp_sqlite_server/SETUP.md) - Install and troubleshooting

After clone or when Node paths change:

```bash
python library/tools/scripts/setup_database.py
```

That default writes absolute paths for the Node executable and the default database. For a portable entry instead:

```bash
python library/tools/scripts/setup_database.py --portable
```

`--portable` writes `"command": "node"` with no `DEFAULT_DB_PATH`. `server.js` resolves `library/databases/db/` from its own location, so the entry holds no Node or database path and survives a Node upgrade. Its `args` entry still points at `server.js` by absolute path, so moving the checkout requires regenerating the file. It requires `node` on `PATH` when the client launches the server. `setup.py --configure-mcp --portable` and `setup.py --all --portable` forward the same flag.

Hand-configure from **`library/templates/mcp.json.example`**.

## Mesen2 MCP debugger

[**`mesen_mcp/`**](mesen_mcp/) contains a Python MCP server for Mesen2 debugger access. See its [README](mesen_mcp/README.md) for an overview, [USAGE.md](mesen_mcp/USAGE.md) for workflows, and [TROUBLESHOOTING.md](mesen_mcp/TROUBLESHOOTING.md) for diagnostics. The local Resonance7 setup note is [SETUP-Resonance7.md](mesen_mcp/SETUP-Resonance7.md); check its editor and emulator paths against the current setup before using it.

## RGBDS

[**`rgbds/`**](rgbds/) contains the RGBDS Game Boy development toolchain: prebuilt Windows binaries in [`bin/`](rgbds/bin/) and source in [`src/`](rgbds/src/). See [`bin/README.md`](rgbds/bin/README.md) for the bundled binaries and [`src/README.md`](rgbds/src/README.md) for upstream source/build documentation.

## Ghidra 11.4.2 + GhidraBoy

[**`ghidra/`**](ghidra/) is the machine-local Ghidra pair for FFL reverse engineering. Ghidra 11.4.2 is pinned because the archived GhidraBoy `20250830` extension supports it and not the Ghidra 12 loader API. Use the extracted tree at `ghidra/11.4.2`; do not open its projects with the `C:` Ghidra 12.x install.

| Asset | SHA-256 |
|---|---|
| `ghidra/downloads/ghidra_11.4.2_PUBLIC_20250826.zip` | `795a02076af16257bd6f3f4736c4fc152ce9ff1f95df35cd47e2adc086e037a6` |
| `ghidra/downloads/ghidra_11.4.2_PUBLIC_20250830_GhidraBoy.zip` | `170bbc70b9ce4554dae7d306c1a6414d2d09fc7e3f990dd8fdbc0a260c3641fe` |

Projects live in `ghidra/projects/`; the FFL label pipeline is documented in the project runbook, section 13. The exporter and import/verify scripts are in [`projects/fflegend/tools/ghidra/`](../../projects/fflegend/tools/ghidra/).

- `-loader GameBoyLoader` (simple class name) and `-processor SM83:LE:16:default`.
- GhidraBoy creates `rom0` plus overlay blocks `rom1`-`rom7`; each overlay is a separate address space, so bank labels do not collide. It also creates `wram` and `hram`; the FFL pass labels their verified save, party, battle-slot, stack-pointer, and HRAM state.
- Import labels with analysis off, then run auto-analysis with the labels as seeds. `AnnotateFflBankCalls.java` adds cross-bank references for the static `$4000-$7FFF` calls, and `AddFflRamLabels.java` writes the human-readable RAM CSV plus the non-overlapping Mesen `.mlb`.

## vgmstream

[**`vgmstream/`**](vgmstream/) contains the extracted Windows vgmstream audio decoder (`vgmstream-cli.exe`, DLLs, README, USAGE.md, COPYING). It decodes game audio formats and is used by the Echoes audio export scripts under `tests/`. Upstream source: https://github.com/vgmstream/vgmstream/.

## Il2CppDumper

[**`il2cppdumper/`**](il2cppdumper/) contains the Il2CppDumper Windows executables, config, and Ghidra/IDA helper scripts. Run it from this directory against a Unity IL2CPP binary plus `global-metadata.dat`; generated dumps are project scratch and should stay outside `library/tools/`. The Echoes scripts under `tests/` that read `dump.cs` or `script.json` point here after regeneration.

## See also

- **[Library overview](../README.md)**
- **[Root README](../../README.md)** - Quick start and prerequisites
