#!/usr/bin/env python3
"""
Ingest session logs (current/ and archived/*.zip) into session_logs.db for queryable recall.

Enables agents to search past sessions via MCP (Trill-like memory): full-text over
title, description, and section content (Summary, Key Decisions, Next Work Items, etc.),
plus structured checkpoint rows and normalized section kinds.
Reads archives in place (no unzipping required).

Usage:
    python library/databases/scripts/ingest_session_logs.py [--db-path PATH] [--sessions-root PATH] [--no-archives] [--current-only] [--dry-run] [--check]
    Run from workspace root. Default db-path: library/databases/db/session_logs.db
    Default sessions-root: library/sessions/
    --current-only: only ingest library/sessions/current/ (skip archives).
    --check: read-only freshness report; lists files missing from the DB or newer than their ingested_at and exits 1 when drift exists.
"""

import argparse
import re
import sqlite3
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def get_workspace_root() -> Path:
    """Workspace root: 4 parents from script (library/databases/scripts/)."""
    return Path(__file__).resolve().parent.parent.parent.parent


def get_utc_timestamp() -> str:
    """Operational timestamp for ingested_at (always UTC)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _normalize_newlines(text: str) -> str:
    return text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def parse_frontmatter(content: str) -> tuple[dict, str]:
    """Extract YAML frontmatter and return (fields dict, body after second ---)."""
    text = _normalize_newlines(content)
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.DOTALL)
    if not match:
        return {}, text
    yaml_block = match.group(1)
    body = match.group(2)
    fields = {}
    for line in yaml_block.splitlines():
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            continue
        key = m.group(1).strip()
        val = m.group(2).strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        fields[key] = val
    return fields, body


def first_line_title(body: str) -> str:
    """Fallback title for legacy logs without frontmatter: first non-empty line."""
    for line in body.splitlines():
        stripped = line.strip()
        if stripped:
            return re.sub(r"^#+\s*", "", stripped).strip()
    return ""


def _fence_open(line: str):
    """Return (char, length) when line opens a Markdown code fence."""
    m = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
    if not m:
        return None
    marker, rest = m.group(1), m.group(2)
    if marker[0] == "`" and "`" in rest:
        return None
    return marker[0], len(marker)


def _fence_closes(line: str, fence_char: str, fence_len: int) -> bool:
    return bool(
        re.match(r"^ {0,3}" + re.escape(fence_char) + "{" + str(fence_len) + r",}\s*$", line)
    )


def parse_sections(body: str) -> list[tuple[str, str]]:
    """Split body into (section_name, content) by fence-aware ## headers."""
    sections: list[tuple[str, str]] = []
    current_name: str | None = None
    current_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0

    for line in _normalize_newlines(body).split("\n"):
        if fence_char is not None:
            current_lines.append(line)
            if _fence_closes(line, fence_char, fence_len):
                fence_char = None
                fence_len = 0
            continue

        marker = _fence_open(line)
        if marker is not None:
            fence_char, fence_len = marker
            if current_name is not None:
                current_lines.append(line)
            continue

        heading = re.match(r"^##\s+(.*?)\s*$", line)
        if heading:
            if current_name is not None:
                sections.append((current_name, "\n".join(current_lines).strip()))
            current_name = heading.group(1).strip()
            current_lines = []
            continue

        if current_name is not None:
            current_lines.append(line)

    if current_name is not None:
        sections.append((current_name, "\n".join(current_lines).strip()))
    return sections


CHECKPOINT_RE = re.compile(
    r"^###\s+Checkpoint\s+"
    r"(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?(?:\s*(?:UTC|[+-]\d{2}:?\d{2}))?)"
    r"\s*(?:[-\u2013\u2014]\s*(.*?))?\s*$",
    re.IGNORECASE,
)


def parse_checkpoints(section_content: str) -> list[dict]:
    """Extract H3 Checkpoint blocks from one section, respecting code fences."""
    checkpoints: list[dict] = []
    current: dict | None = None
    current_lines: list[str] = []
    fence_char: str | None = None
    fence_len = 0

    def flush() -> None:
        nonlocal current, current_lines
        if current is not None:
            current["content"] = "\n".join(current_lines).strip()
            checkpoints.append(current)
        current = None
        current_lines = []

    for line in _normalize_newlines(section_content).split("\n"):
        if fence_char is not None:
            if current is not None:
                current_lines.append(line)
            if _fence_closes(line, fence_char, fence_len):
                fence_char = None
                fence_len = 0
            continue

        marker = _fence_open(line)
        if marker is not None:
            fence_char, fence_len = marker
            if current is not None:
                current_lines.append(line)
            continue

        if re.match(r"^#{2,3}\s+", line):
            flush()
            match = CHECKPOINT_RE.match(line)
            if match:
                current = {
                    "checkpoint_at": match.group(1).strip(),
                    "topic": (match.group(2) or "").strip(),
                }
                current_lines = []
            continue

        if current is not None:
            current_lines.append(line)

    flush()
    return checkpoints


SECTION_KIND_MAP = {
    "summary": "Summary",
    "key decisions": "Key Decisions & Rationale",
    "key decisions & rationale": "Key Decisions & Rationale",
    "key decisions and rationale": "Key Decisions & Rationale",
    "deliverables & metrics": "Deliverables & Metrics",
    "deliverables and metrics": "Deliverables & Metrics",
    "implementation highlights": "Implementation Highlights",
    "challenges, failures & lessons": "Challenges, Failures & Lessons",
    "challenges, failures and lessons": "Challenges, Failures & Lessons",
    "challenges failures & lessons": "Challenges, Failures & Lessons",
    "next work items": "Next Work Items",
    "next work": "Next Work Items",
    "context snapshot": "Context Snapshot",
    "session handoff": "Session Handoff",
    "handoff": "Session Handoff",
    "handoff packet": "Session Handoff",
    "sources": "Sources",
    "related sessions": "Related Sessions",
    "notes": "Notes",
}


def normalize_section_name(section_name: str) -> tuple[str, str]:
    """Return (section_kind, task_name) while keeping the original name separately."""
    cleaned = re.sub(r"^\*+|\*+$", "", section_name.strip()).strip()
    dash_normalized = cleaned.replace("\u2013", "-").replace("\u2014", "-")
    working = re.match(r"^Working Notes\s*(?:[-:]\s*(.*))?$", dash_normalized, re.IGNORECASE)
    if working:
        task = (working.group(1) or "").strip()
        return "Working Notes", task
    key = " ".join(dash_normalized.lower().split())
    return SECTION_KIND_MAP.get(key, cleaned), ""


def normalize_status(raw_status: str) -> str:
    """Normalize legacy status variants to Active / Handoff / Completed."""
    value = (raw_status or "").strip().strip('"').strip("'").strip().lower()
    if value.startswith("completed") or value in ("complete", "done", "finished"):
        return "Completed"
    if value in ("active", "in progress", "wip"):
        return "Active"
    if value in ("handoff", "hand off", "pending review", "pending", "review"):
        return "Handoff"
    return "Handoff"


def session_id_from_filename(filename: str) -> str:
    """Resolve session_id: leading YYYYMMDD-NN, preserving legacy collision stems."""
    name = Path(filename).name
    stem = Path(name).stem
    match = re.match(r"^(\d{8})-(\d{2})(?:_(.+))?$", stem)
    if not match:
        return stem
    date_part, number, suffix = match.group(1), match.group(2), match.group(3)
    if suffix and (re.fullmatch(r"pt\d+", suffix) or re.fullmatch(r"\d{8}_\d{6}", suffix)):
        return f"{date_part}-{number}_{suffix}"
    return f"{date_part}-{number}"


def new_session_filename_identity(filename: str) -> dict:
    """Parse session filename details for tools/tests."""
    name = Path(filename).name
    stem = Path(name).stem
    match = re.match(r"^(\d{8})-(\d{2})(?:_(.+))?$", stem)
    if not match:
        return {"session_id": stem, "date": "", "number": "", "suffix": ""}
    suffix = match.group(3) or ""
    return {
        "session_id": session_id_from_filename(name),
        "date": match.group(1),
        "number": match.group(2),
        "suffix": suffix,
    }


def migrate_schema(conn: sqlite3.Connection, schema_sql: str) -> None:
    """Create missing tables and add new columns to an older session_logs DB."""
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }

    def ensure_columns(table: str, columns: dict[str, str]) -> None:
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, decl in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")

    if "sessions" in tables:
        ensure_columns(
            "sessions",
            {
                "author": "TEXT",
                "model": "TEXT",
                "status_raw": "TEXT",
                "chat_id": "TEXT",
                "continues_from": "TEXT",
                "continued_by": "TEXT",
            },
        )
    if "session_sections" in tables:
        ensure_columns(
            "session_sections",
            {
                "section_kind": "TEXT",
                "task_name": "TEXT",
            },
        )

    # Recreate the view so an existing DB picks up the new author/model columns.
    conn.execute("DROP VIEW IF EXISTS session_summaries")
    conn.executescript(schema_sql)
    conn.commit()


def collect_session_files(sessions_root: Path, current_only: bool = False) -> list[tuple[Path, str]]:
    """Return [(path, location)] for current/ (recent/ is retired), excluding README.md."""
    out: list[tuple[Path, str]] = []
    dir_path = sessions_root / "current"
    if not dir_path.is_dir():
        return out
    for path in sorted(dir_path.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        out.append((path, "current"))
    return out


def collect_archived_sessions(sessions_root: Path) -> list[tuple[Path, str]]:
    """Return [(zip_path, entry_name)] for each .md inside each .zip in sessions/archived/."""
    out: list[tuple[Path, str]] = []
    archived_dir = sessions_root / "archived"
    if not archived_dir.is_dir():
        return out
    for zip_path in sorted(archived_dir.glob("*.zip")):
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                for name in zf.namelist():
                    if name.endswith(".md") and not name.lower().endswith("readme.md"):
                        out.append((zip_path, name))
        except zipfile.BadZipFile:
            continue
    return out


def _local_mtime_string(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")


def _disk_mtime_utc(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0)


def _zip_mtime_utc(info: zipfile.ZipInfo) -> datetime:
    epoch = time.mktime((*info.date_time, 0, 0, -1))
    return datetime.fromtimestamp(epoch, timezone.utc)


def _parse_ingested_at(value: str) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def ingest_content(
    conn: sqlite3.Connection,
    session_id: str,
    file_path: str,
    location: str,
    raw: str,
    fallback_created: str = "",
) -> None:
    """Parse raw markdown and upsert sessions, sections, checkpoints and FTS rows."""
    fields, body = parse_frontmatter(raw)
    sections = parse_sections(body)

    title = fields.get("title", "").strip() or first_line_title(body) or session_id
    description = fields.get("description", "")
    author = fields.get("author", "")
    model = fields.get("model", "")
    created_utc = fields.get("created", "") or fallback_created
    last_updated_utc = fields.get("last_updated", "") or created_utc
    status_raw = fields.get("status", "")
    status = normalize_status(status_raw)
    chat_id = fields.get("chat_id", "")
    continues_from = fields.get("continues_from", "") or fields.get("previous_part", "")
    continued_by = fields.get("continued_by", "") or fields.get("next_part", "")
    ingested_at = get_utc_timestamp()

    cur = conn.cursor()
    cur.execute(
        """INSERT INTO sessions
           (session_id, file_path, location, title, description, author, model,
            created_utc, last_updated_utc, status, status_raw, chat_id,
            continues_from, continued_by, ingested_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(session_id) DO UPDATE SET
             file_path=excluded.file_path,
             location=excluded.location,
             title=excluded.title,
             description=excluded.description,
             author=excluded.author,
             model=excluded.model,
             created_utc=excluded.created_utc,
             last_updated_utc=excluded.last_updated_utc,
             status=excluded.status,
             status_raw=excluded.status_raw,
             chat_id=excluded.chat_id,
             continues_from=excluded.continues_from,
             continued_by=excluded.continued_by,
             ingested_at=excluded.ingested_at""",
        (
            session_id,
            file_path,
            location,
            title,
            description,
            author,
            model,
            created_utc,
            last_updated_utc,
            status,
            status_raw,
            chat_id,
            continues_from,
            continued_by,
            ingested_at,
        ),
    )
    cur.execute("DELETE FROM session_sections WHERE session_id = ?", (session_id,))
    cur.execute("DELETE FROM session_checkpoints WHERE session_id = ?", (session_id,))
    # Normal FTS5 tables support DELETE like any other table (contentless tables need the special 'delete' INSERT)
    cur.execute("DELETE FROM session_fts WHERE session_id = ?", (session_id,))

    checkpoint_order = 0
    for order, (section_name, content) in enumerate(sections):
        section_kind, task_name = normalize_section_name(section_name)
        cur.execute(
            """INSERT INTO session_sections
               (session_id, section_name, section_kind, task_name, content, sort_order)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (session_id, section_name, section_kind, task_name, content, order),
        )
        cur.execute(
            """INSERT INTO session_fts (session_id, title, description, section_name, content)
               VALUES (?, ?, ?, ?, ?)""",
            (session_id, title or "", description or "", section_name, content),
        )
        for checkpoint in parse_checkpoints(content):
            cur.execute(
                """INSERT INTO session_checkpoints
                   (session_id, section_name, sort_order, checkpoint_at, topic, content)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    section_name,
                    checkpoint_order,
                    checkpoint["checkpoint_at"],
                    checkpoint["topic"],
                    checkpoint["content"],
                ),
            )
            checkpoint_order += 1
            checkpoint_label = (
                f"Checkpoint - {checkpoint['topic']}" if checkpoint["topic"] else "Checkpoint"
            )
            cur.execute(
                """INSERT INTO session_fts (session_id, title, description, section_name, content)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    session_id,
                    title or "",
                    description or "",
                    checkpoint_label,
                    checkpoint["content"],
                ),
            )
    conn.commit()


def ingest_file(conn: sqlite3.Connection, path: Path, location: str, sessions_root: Path) -> None:
    """Read session file from disk and ingest."""
    session_id = session_id_from_filename(path.name)
    raw = path.read_text(encoding="utf-8", errors="replace")
    file_path = path.relative_to(sessions_root).as_posix()
    fallback_created = _local_mtime_string(path.stat().st_mtime)
    ingest_content(conn, session_id, file_path, location, raw, fallback_created=fallback_created)


def ingest_zip_entry(
    conn: sqlite3.Connection,
    zip_path: Path,
    entry_name: str,
    sessions_root: Path,
) -> None:
    with zipfile.ZipFile(zip_path, "r") as zf:
        info = zf.getinfo(entry_name)
        raw = zf.read(entry_name).decode("utf-8", errors="replace")
    session_id = session_id_from_filename(Path(entry_name).name)
    file_path = f"archived/{zip_path.name}/{entry_name}"
    fallback_created = datetime(*info.date_time).strftime("%Y-%m-%d %H:%M:%S")
    ingest_content(conn, session_id, file_path, "archived", raw, fallback_created=fallback_created)


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    uri = db_path.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def check_freshness(args: argparse.Namespace) -> int:
    """Read-only check: report files missing from DB or newer than ingested_at."""
    rows: dict[str, str] = {}
    if args.db_path.exists():
        conn = _connect_readonly(args.db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            if "sessions" in tables:
                rows = {
                    row[0]: row[1] or ""
                    for row in conn.execute("SELECT session_id, ingested_at FROM sessions")
                }
        finally:
            conn.close()

    missing: list[str] = []
    outdated: list[str] = []

    def consider(session_id: str, label: str, mtime_utc: datetime) -> None:
        if session_id not in rows:
            missing.append(f"MISSING {session_id}: {label}")
            return
        ingested = _parse_ingested_at(rows[session_id])
        if ingested is None or mtime_utc > ingested:
            outdated.append(
                f"OUTDATED {session_id}: {label} (file mtime {mtime_utc.strftime('%Y-%m-%d %H:%M:%S UTC')}, ingested_at {rows[session_id] or 'unknown'})"
            )

    if not args.no_archives and not args.current_only:
        for zip_path, entry_name in collect_archived_sessions(args.sessions_root):
            with zipfile.ZipFile(zip_path, "r") as zf:
                info = zf.getinfo(entry_name)
            consider(
                session_id_from_filename(Path(entry_name).name),
                f"archived/{zip_path.name}/{entry_name}",
                _zip_mtime_utc(info),
            )
    for path, location in collect_session_files(args.sessions_root, current_only=args.current_only):
        consider(
            session_id_from_filename(path.name),
            path.relative_to(args.sessions_root).as_posix(),
            _disk_mtime_utc(path),
        )

    for line in missing + outdated:
        print(line)
    print(
        f"Check complete: {len(missing)} missing, {len(outdated)} outdated "
        f"(DB: {args.db_path})"
    )
    return 1 if (missing or outdated) else 0


def main() -> int:
    root = get_workspace_root()
    default_db = root / "library" / "databases" / "db" / "session_logs.db"
    default_sessions = root / "library" / "sessions"

    ap = argparse.ArgumentParser(description="Ingest session logs into session_logs.db for queryable recall.")
    ap.add_argument("--db-path", type=Path, default=default_db, help="Output SQLite DB path")
    ap.add_argument("--sessions-root", type=Path, default=default_sessions, help="library/sessions/ directory (current + archived)")
    ap.add_argument("--no-archives", action="store_true", help="Skip reading archived/*.zip")
    ap.add_argument("--current-only", action="store_true", help="Only ingest sessions/current/ (skip archives)")
    ap.add_argument("--dry-run", action="store_true", help="List files that would be ingested without writing session_logs.db")
    ap.add_argument("--check", action="store_true", help="Read-only freshness check; lists missing/outdated sessions and exits 1 on drift")
    args = ap.parse_args()

    if args.check:
        return check_freshness(args)

    if args.dry_run:
        count = 0
        if not args.no_archives and not args.current_only:
            for zip_path, entry_name in collect_archived_sessions(args.sessions_root):
                print(f"Would ingest: archived/{zip_path.name}/{entry_name}")
                count += 1
        for path, location in collect_session_files(args.sessions_root, current_only=args.current_only):
            print(f"Would ingest: {path.relative_to(args.sessions_root).as_posix()}")
            count += 1
        print(f"Dry run complete. Would ingest {count} session(s) into {args.db_path}")
        return 0

    args.db_path.parent.mkdir(parents=True, exist_ok=True)
    databases_dir = Path(__file__).resolve().parent.parent
    schema_path = databases_dir / "schemas" / "session_logs.sql"
    if not schema_path.exists():
        raise SystemExit(f"Schema not found: {schema_path}")
    schema_sql = schema_path.read_text(encoding="utf-8")

    conn = sqlite3.connect(str(args.db_path))
    migrate_schema(conn, schema_sql)

    # Ingest order: archived first, then current. Later rows replace same session_id so current wins.
    if not args.no_archives and not args.current_only:
        for zip_path, entry_name in collect_archived_sessions(args.sessions_root):
            try:
                ingest_zip_entry(conn, zip_path, entry_name, args.sessions_root)
                print(f"Ingested: archived/{zip_path.name}/{entry_name}")
            except Exception as e:
                print(f"Skip {zip_path.name}/{entry_name}: {e}")

    for path, location in collect_session_files(args.sessions_root, current_only=args.current_only):
        try:
            ingest_file(conn, path, location, args.sessions_root)
            print(f"Ingested: {path.relative_to(args.sessions_root).as_posix()}")
        except Exception as e:
            print(f"Skip {path.name}: {e}")
    conn.close()

    print(f"Done. Session log DB: {args.db_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
