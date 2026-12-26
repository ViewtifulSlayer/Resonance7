-- Session logs database: ingest of library/sessions/current and library/sessions/archived/*.zip
-- Enables agents to search and retrieve past session content (Trill-like memory)
-- Source: library/databases/scripts/ingest_session_logs.py

PRAGMA foreign_keys = ON;

-- One row per session file.
-- session_id is the canonical leading YYYYMMDD-NN token. Legacy filename variants
-- with a _ptN or timestamp collision suffix keep their full legacy stem so they
-- cannot collide with the canonical session.
-- created_utc / last_updated_utc keep their legacy names for compatibility; they
-- store the authored timestamp string as written in frontmatter (old logs UTC,
-- new logs local 24-hour time).
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL UNIQUE,
    file_path TEXT NOT NULL,
    location TEXT NOT NULL CHECK (location IN ('current', 'archived')),
    title TEXT,
    description TEXT,
    author TEXT,
    model TEXT,
    created_utc TEXT,
    last_updated_utc TEXT,
    status TEXT,
    status_raw TEXT,
    chat_id TEXT,
    continues_from TEXT,
    continued_by TEXT,
    ingested_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_sessions_location ON sessions(location);
CREATE INDEX IF NOT EXISTS idx_sessions_created ON sessions(created_utc);
CREATE INDEX IF NOT EXISTS idx_sessions_status ON sessions(status);

-- One row per H2 section (Summary, Key Decisions, Next Work Items, etc.)
-- section_name is kept verbatim; section_kind is the normalized kind and
-- task_name holds the "Working Notes - <task>" suffix when present.
CREATE TABLE IF NOT EXISTS session_sections (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    section_name TEXT NOT NULL,
    section_kind TEXT,
    task_name TEXT,
    content TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_sections_session ON session_sections(session_id);
CREATE INDEX IF NOT EXISTS idx_sections_name ON session_sections(section_name);
CREATE INDEX IF NOT EXISTS idx_sections_kind ON session_sections(section_kind);

-- One row per H3 checkpoint inside a Working Notes section.
-- checkpoint_at is the authored timestamp string (legacy UTC or local 24-hour time).
CREATE TABLE IF NOT EXISTS session_checkpoints (
    id INTEGER PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    section_name TEXT,
    sort_order INTEGER NOT NULL DEFAULT 0,
    checkpoint_at TEXT,
    topic TEXT,
    content TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_checkpoints_session ON session_checkpoints(session_id);
CREATE INDEX IF NOT EXISTS idx_checkpoints_at ON session_checkpoints(checkpoint_at);

-- Full-text search: one row per section (and one row per checkpoint), with
-- session title/description for context.
-- Agents can run: SELECT * FROM session_fts WHERE session_fts MATCH 'MCP database'
CREATE VIRTUAL TABLE IF NOT EXISTS session_fts USING fts5(
    session_id,
    title,
    description,
    section_name,
    content,
    tokenize='porter unicode61'
);

-- View: sessions with first line of Summary for quick scan
CREATE VIEW IF NOT EXISTS session_summaries AS
SELECT
    s.session_id,
    s.file_path,
    s.location,
    s.title,
    s.author,
    s.model,
    s.created_utc,
    s.status,
    (SELECT content FROM session_sections ss WHERE ss.session_id = s.session_id AND ss.section_name = 'Summary' LIMIT 1) AS summary_preview
FROM sessions s
ORDER BY s.created_utc DESC;
