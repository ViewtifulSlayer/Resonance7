#!/usr/bin/env python3
"""
session_tools.py - Resonance 7 Session Management Tool

Creates session log files and manages session maintenance.
Part of the Resonance7 framework.

When using /session: prefer updating the most recent session in library/sessions/current/
if the agent has already contributed to it; create a new session only when none
exists or the user explicitly starts a new one (not solely because the local date changed).

Usage:
    python library/tools/scripts/session_tools.py
    python library/tools/scripts/session_tools.py --help
    python library/tools/scripts/session_tools.py --dry-run
    python library/tools/scripts/session_tools.py --auto --dry-run
    python library/tools/scripts/session_tools.py --check-template

Version: 1.3.0
Author: Resonance 7 Team
License: MIT
"""

import os
import re
import sys
import argparse
import shutil
import subprocess
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List, Tuple


__version__ = "1.3.0"

# =============================================================================
# PRUNING CONFIGURATION
# =============================================================================

# Configuration (will be set after function definitions)
SESSIONS_ROOT = None
CURRENT_DIR = None
ARCHIVE_DIR = None

DEFAULT_AUTHOR = "Freebuff / Buffy"
DEFAULT_MODEL = "DeepSeek V4.1 Flash Fast"
DEFAULT_PROJECT = "workspace"
DEFAULT_SLUG = "session"
CURRENT_RETENTION_DAYS = 60

# Colors for output
class Colors:
    RED = '\033[0;31m'
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    BLUE = '\033[0;34m'
    NC = '\033[0m'  # No Color

def enable_utf8_output() -> None:
    """
    Reconfigure stdout/stderr to UTF-8 so glyph output survives pipes and
    redirects on Windows.

    A Windows console is already UTF-8, but a redirected or piped stdout falls
    back to the console code page (cp1252 here), where characters such as
    U+2705 raise UnicodeEncodeError and abort the script. Decoding errors are
    mapped to the replacement character so output can never abort a run.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass

def log(message: str) -> None:
    """Print a log message with timestamp and blue color."""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"{Colors.BLUE}[{timestamp}]{Colors.NC} {message}")

def error(message: str) -> None:
    """Print an error message with red color."""
    print(f"{Colors.RED}ERROR:{Colors.NC} {message}", file=os.sys.stderr)

def success(message: str) -> None:
    """Print a success message with green color."""
    print(f"{Colors.GREEN}SUCCESS:{Colors.NC} {message}")

def warning(message: str) -> None:
    """Print a warning message with yellow color."""
    print(f"{Colors.YELLOW}WARNING:{Colors.NC} {message}")

# =============================================================================
# STEP 1: CORE UTILITIES
# =============================================================================

def get_local_timestamp():
    """
    Get current local timestamp in Resonance7 format (24-hour clock).

    Returns:
        str: Timestamp like "2025-10-14 08:30:15"
    """
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def find_workspace_root() -> Path:
    """
    Find the Resonance7 foundation repo root (contains library/agent_foundation.json).

    Searches upward from cwd and from this script's location.
    """
    starts = [Path.cwd().resolve(), Path(__file__).resolve().parent]
    seen: set[Path] = set()

    for start in starts:
        current = start
        while current != current.parent:
            if current in seen:
                break
            seen.add(current)
            marker = current / "library" / "agent_foundation.json"
            if marker.is_file():
                return current
            current = current.parent

    raise FileNotFoundError(
        "Could not find Resonance7 workspace root (library/agent_foundation.json). "
        "Run this from the foundation repo or pass a valid working directory."
    )


def find_sessions_directory() -> Path:
    """
    Find library/sessions/current/ under the workspace root.

    Returns:
        Path: Path to library/sessions/current/

    Raises:
        FileNotFoundError: If neither canonical nor legacy session dirs exist.

    Legacy: root-level sessions/current/ (pre-v3) is still accepted if present.
    """
    root = find_workspace_root()

    canonical = root / "library" / "sessions" / "current"
    if canonical.is_dir():
        return canonical

    legacy = root / "sessions" / "current"
    if legacy.is_dir():
        return legacy

    raise FileNotFoundError(
        "Could not find library/sessions/current/. "
        "Create the directory or run: python library/tools/scripts/setup.py --init-dirs"
    )


def workspace_root_from_sessions_dir(sessions_dir: Path) -> Path:
    """Resolve foundation repo root from a sessions/current/ path."""
    sessions_root = sessions_dir.parent
    # v3: library/sessions/current -> root is parent of library/
    if sessions_root.parent.name == "library":
        return sessions_root.parent.parent
    # Legacy: sessions/current at repo root
    return sessions_root.parent


def get_session_files(sessions_dir):
    """
    Get all session log files from the directory.
    
    Args:
        sessions_dir (Path): Path to sessions/current/
    
    Returns:
        list: List of Path objects for .md files, sorted by modification time
    
    Example:
        >>> files = get_session_files(Path("sessions/current"))
        >>> [f.name for f in files]
        ['20251013-01.md', '20251012-03.md', ...]
    """
    md_files = list(sessions_dir.glob("*.md"))
    # Sort by modification time, newest first
    md_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    return md_files


def parse_session_filename(filename):
    """
    Parse a session filename to extract date and number.
    
    Args:
        filename (str): Filename like "20251013-01_workspace_topic.md"
            (legacy names such as "20251013-01.md" or "20251013-01_pt2.md" also parse)
    
    Returns:
        dict or None: parsed date, number, optional legacy part, project, and slug
                      or None if filename doesn't match pattern
    """
    # Pattern: YYYYMMDD-NN.md, legacy YYYYMMDD-NN_ptN.md, or YYYYMMDD-NN_<project>_<slug>.md
    pattern = r'^(\d{8})-(\d{2})(?:_(.+))?\.md$'
    match = re.match(pattern, filename)
    if not match:
        return None

    suffix = match.group(3) or ''
    part = None
    project = None
    slug = None
    if re.fullmatch(r'pt\d+', suffix):
        part = suffix
    elif re.fullmatch(r'\d{8}_\d{6}', suffix):
        # Legacy prune-collision suffix; keep the full stem as its identity.
        pass
    elif suffix:
        if '_' in suffix:
            project, slug = suffix.split('_', 1)
        else:
            slug = suffix
    return {
        'date': match.group(1),
        'number': match.group(2),
        'part': part,
        'project': project,
        'slug': slug,
        'suffix': suffix,
    }


def sanitize_filename_part(value, fallback, max_len=40):
    """Lowercase ASCII filename component with hyphens; fall back when empty."""
    value = (value or '').strip().lower()
    value = re.sub(r'\[(.*?)\]', r'\1', value)
    value = re.sub(r'[^a-z0-9]+', '-', value)
    value = re.sub(r'-+', '-', value).strip('-')
    if len(value) > max_len:
        value = value[:max_len].rstrip('-')
    return value or fallback


def detect_project_name():
    """Infer the project directory under projects/<project> or projects/.archived/<project>.

    Legacy projects/current|recent|archived/<project> paths are also tolerated while
    older project folders are still being moved.
    """
    parts = [p.lower() for p in Path.cwd().resolve().parts]
    for index, part in enumerate(parts):
        if part != 'projects':
            continue
        next_index = index + 1
        if next_index >= len(parts):
            break
        if parts[next_index] in ('.archived', 'current', 'recent', 'archived'):
            next_index += 1
            if next_index >= len(parts):
                break
        return sanitize_filename_part(parts[next_index], DEFAULT_PROJECT, max_len=30)
    return DEFAULT_PROJECT


def slugify_title(title, fallback=DEFAULT_SLUG, max_len=40):
    """Derive a minimal lowercase slug from a session title/topic."""
    text = re.sub(r'^Session\s+\d{8}-\d{2}\s*:\s*', '', title or '', flags=re.IGNORECASE)
    words = [w for w in re.split(r'[^A-Za-z0-9]+', text) if w]
    stop = {'a', 'an', 'and', 'the', 'of', 'to', 'for', 'in', 'on', 'with', 'or', 'session'}
    words = [w for w in words if w.lower() not in stop]
    return sanitize_filename_part('-'.join(words[:5]), fallback, max_len=max_len)


def session_id_from_filename(filename):
    """Canonical session ID; legacy _ptN and collision stems stay distinct."""
    parsed = parse_session_filename(filename)
    if not parsed:
        return Path(filename).stem
    if parsed['part']:
        return f"{parsed['date']}-{parsed['number']}_{parsed['part']}"
    if re.fullmatch(r'\d{8}_\d{6}', parsed.get('suffix', '')):
        return f"{parsed['date']}-{parsed['number']}_{parsed['suffix']}"
    return f"{parsed['date']}-{parsed['number']}"


def build_session_filename(session_id, project=None, slug=None):
    """Build YYYYMMDD-NN_<project-or-workspace>_<slug>.md."""
    project_part = sanitize_filename_part(project, DEFAULT_PROJECT, max_len=30)
    slug_part = sanitize_filename_part(slug, DEFAULT_SLUG, max_len=40)
    return f"{session_id}_{project_part}_{slug_part}.md"


def calculate_next_session_number(sessions_dir):
    """
    Calculate the next available session number for today.
    
    Args:
        sessions_dir (Path): Path to sessions/current/
    
    Returns:
        str: Next session ID like "20251014-01"
    
    Logic:
        1. Get today's date in YYYYMMDD format
        2. Find all sessions with today's date
        3. Find the highest number
        4. Return next available number (01-99)
    
    Example:
        If today is 2025-10-14 and these files exist:
            20251014-01.md
            20251014-02.md
        Returns: "20251014-03"
    """
    today = datetime.now().strftime("%Y%m%d")
    
    # Get all session files
    files = get_session_files(sessions_dir)
    
    # Find sessions from today
    today_sessions = []
    for file in files:
        parsed = parse_session_filename(file.name)
        if parsed and parsed['date'] == today:
            today_sessions.append(int(parsed['number']))
    
    # Calculate next number
    if today_sessions:
        next_num = max(today_sessions) + 1
    else:
        next_num = 1
    
    # Format as YYYYMMDD-NN
    return f"{today}-{next_num:02d}"


def get_last_session_info(sessions_dir):
    """
    Get information about the most recent session.
    
    Args:
        sessions_dir (Path): Path to sessions/current/
    
    Returns:
        dict or None: {'filename': str, 'path': Path, 'date': str, 'number': str}
                      or None if no sessions exist
    
    Example:
        >>> info = get_last_session_info(Path("sessions/current"))
        >>> info['filename']
        '20251013-01.md'
    """
    files = get_session_files(sessions_dir)
    
    if not files:
        return None
    
    last_file = files[0]  # Already sorted by modification time
    parsed = parse_session_filename(last_file.name)
    
    if parsed:
        return {
            'filename': last_file.name,
            'path': last_file,
            'date': parsed['date'],
            'number': parsed['number']
        }
    
    return None


# =============================================================================
# STEP 2: YAML FRONTMATTER HANDLING
# =============================================================================

def parse_yaml_frontmatter(file_path):
    """
    Parse YAML frontmatter from a markdown file.
    
    Args:
        file_path (Path): Path to markdown file
    
    Returns:
        dict: Metadata as key-value pairs, or {} if no frontmatter
    
    Logic:
        Reads content between --- markers at start of file
        Parses simple "key: value" pairs
        No external YAML library needed
    
    Example:
        Given file content:
        ---
        title: "Session 20251013-01"
        author: "Freebuff / Buffy"
        ---
        
        Returns:
        {'title': 'Session 20251013-01', 'author': 'Freebuff / Buffy'}
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except Exception as e:
        print(f"Warning: Could not read {file_path}: {e}")
        return {}
    
    # Find YAML frontmatter between --- markers
    pattern = r'^---\s*\n(.*?)\n---\s*\n'
    match = re.match(pattern, content, re.DOTALL)
    
    if not match:
        return {}
    
    yaml_content = match.group(1)
    metadata = {}
    
    # Parse each line as "key: value"
    for line in yaml_content.split('\n'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        
        # Split on first colon
        if ':' in line:
            key, value = line.split(':', 1)
            key = key.strip()
            value = value.strip()
            
            # Remove quotes from value if present
            if value.startswith('"') and value.endswith('"'):
                value = value[1:-1]
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1]
            
            metadata[key] = value
    
    return metadata


def generate_yaml_frontmatter(metadata):
    """
    Generate YAML frontmatter from metadata dict.
    
    Args:
        metadata (dict): Metadata key-value pairs
    
    Returns:
        str: Formatted YAML frontmatter block with --- markers
    
    Example:
        Input: {'title': 'Session 20251013-01', 'author': 'Phoenix'}
        Output:
        ---
        title: "Session 20251013-01"
        author: "Phoenix"
        ---
    """
    lines = ['---']
    
    # Define field order to match session template
    field_order = [
        'title', 'author', 'model', 'created', 'last_updated',
        'status', 'description', 'chat_id', 'continues_from', 'continued_by'
    ]
    
    # Add fields in order (skip empty optional fields)
    for key in field_order:
        if key in metadata and str(metadata[key]).strip() != "":
            value = metadata[key]
            # Quote the value if it contains special characters or spaces
            if any(char in str(value) for char in [':', '#', '[', ']', '{', '}']) or ' ' in str(value):
                lines.append(f'{key}: "{value}"')
            else:
                lines.append(f'{key}: {value}')
    
    # Add any remaining fields not in the standard order
    for key, value in metadata.items():
        if key not in field_order:
            if any(char in str(value) for char in [':', '#', '[', ']', '{', '}']) or ' ' in str(value):
                lines.append(f'{key}: "{value}"')
            else:
                lines.append(f'{key}: {value}')
    
    lines.append('---')
    return '\n'.join(lines)


def update_yaml_field(file_path, field_name, new_value):
    """
    Update a specific field in a session's YAML frontmatter.
    
    Args:
        file_path (Path): Path to session file
        field_name (str): Name of field to update (e.g., 'continued_by')
        new_value (str): New value for the field
    
    Returns:
        bool: True if successful, False otherwise
    
    Logic:
        1. Read file content
        2. Parse existing frontmatter
        3. Update the field
        4. Regenerate frontmatter
        5. Write back to file
    
    Used for:
        Adding 'continued_by' when the same agent links a split session
    """
    try:
        # Read current content
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Parse frontmatter
        metadata = parse_yaml_frontmatter(file_path)
        
        if not metadata:
            print(f"Warning: No frontmatter found in {file_path}")
            return False
        
        # Update field
        metadata[field_name] = new_value
        
        # Generate new frontmatter
        new_frontmatter = generate_yaml_frontmatter(metadata)
        
        # Replace old frontmatter with new
        pattern = r'^---\s*\n.*?\n---\s*\n'
        new_content = re.sub(pattern, new_frontmatter + '\n\n', content, count=1, flags=re.DOTALL)
        
        # Write back
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(new_content)
        
        return True
        
    except Exception as e:
        print(f"Error updating {file_path}: {e}")
        return False


# =============================================================================
# STEP 3: TEMPLATE BODY GENERATION
# =============================================================================

def generate_template_body(session_id, topic):
    """
    Generate the session log template body.
    
    Args:
        session_id (str): Session ID like "20251014-01"
        topic (str): Session topic/title
    
    Returns:
        str: Complete template body with placeholders
    
    Logic:
        Hardcoded template (kept in sync with library/templates/session_template.md)
        Replaces YYYYMMDD-NN with actual session ID
        Replaces [Topic/Project] with actual topic
    
    Note:
        This is the complete template structure that agents fill in.
        Kept in sync with library/templates/session_template.md
    """
    template = f"""# Session {session_id}: {topic}

<!-- Working notes are the live memory: write them as work happens, one ## Working Notes - <task>
     section per task with ### checkpoints inside. Keep the digest sections current when closing the log. -->

## Summary
[Main accomplishments, decisions, and key insights from this session]

## Key Decisions & Rationale
- **[Decision]** - [Brief reasoning]

## Working Notes - [Task name]
[Live memory written during the session. Start a new ## Working Notes - <task> section for each
distinct task; keep checkpoints under it as ### headings.]

### Checkpoint YYYY-MM-DD HH:MM - [short topic]
- [Established: exact addresses/paths, evidence or confidence, artifact paths]
- [Superseded values, corrections, or open uncertainties]
- Next: [next question or action]

## Next Work Items
### **High Priority**
- [Task 1]

### **Medium Priority**
- [Task 1]

### **Low Priority**
- [Task 1]

## Related Sessions
- [Previous session ID] - [Brief connection]
- [Next session context] - [What to expect]

## Sources
### Web Sources
- [URL] - [Brief description of relevance]

### Local Sources
- [File path] - [Brief description of relevance]

<!-- Optional when useful: Deliverables & Metrics, Implementation Highlights, Challenges, Failures & Lessons, Context Snapshot, Session Handoff, Notes. -->
"""
    return template


def check_template_sync():
    """
    Verify generate_template_body() still matches library/templates/session_template.md.

    The template body is hardcoded in this script and must be kept in sync with the
    markdown file; this check fails (exit 1) when the two drift.

    Returns:
        int: 0 when the generated body matches the template, 1 otherwise
    """
    try:
        root = find_workspace_root()
    except FileNotFoundError as e:
        error(str(e))
        return 1

    template_path = root / "library" / "templates" / "session_template.md"
    if not template_path.is_file():
        error(f"Session template not found: {template_path}")
        return 1

    raw = template_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    match = re.match(r"^---\n.*?\n---\n+", raw, re.DOTALL)
    template_body = (raw[match.end():] if match else raw).rstrip("\n")

    generated = generate_template_body("YYYYMMDD-NN", "[Topic/Project]").rstrip("\n")
    if generated == template_body:
        success(f"generate_template_body matches {template_path.name}")
        return 0

    error("generate_template_body has drifted from library/templates/session_template.md")
    template_lines = template_body.split("\n")
    generated_lines = generated.split("\n")
    for index in range(max(len(template_lines), len(generated_lines))):
        expected = template_lines[index] if index < len(template_lines) else "<missing line>"
        actual = generated_lines[index] if index < len(generated_lines) else "<missing line>"
        if expected != actual:
            print(f"  First difference at body line {index + 1}:")
            print(f"    template:  {expected}")
            print(f"    generated: {actual}")
            break
    print("Update generate_template_body() in this script or library/templates/session_template.md so they match.")
    return 1


def create_session_file(file_path, metadata, session_id, topic):
    """
    Create a complete session log file.
    
    Args:
        file_path (Path): Where to save the file
        metadata (dict): Metadata fields for frontmatter
        session_id (str): Session ID like "20251014-01"
        topic (str): Session topic/title
    
    Returns:
        bool: True if successful, False otherwise
    
    Logic:
        1. Generate YAML frontmatter from metadata
        2. Generate template body with session ID and topic
        3. Combine: frontmatter + blank line + body
        4. Write to file
    
    File structure:
        ---
        [YAML frontmatter]
        ---
        
        # Session 20251014-01: Topic
        [Template sections...]
    """
    try:
        # Generate components
        frontmatter = generate_yaml_frontmatter(metadata)
        body = generate_template_body(session_id, topic)
        
        # Combine with blank line separator
        content = frontmatter + '\n\n' + body
        
        # Write to file
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        return True
        
    except Exception as e:
        print(f"Error creating session file: {e}")
        return False


# =============================================================================
# STEP 4: INTERACTIVE USER INTERFACE
# =============================================================================

def show_header(sessions_dir, next_session_id):
    """
    Display the Resonance7 header with context info.
    
    Args:
        sessions_dir (Path): Path to sessions/current/
        next_session_id (str): Next available session ID
    
    Displays:
        - Resonance 7 banner
        - Current local time
        - Last session info
        - Next session ID
    """
    print("=" * 64)
    print("  Resonance 7 - Session Log Creator")
    print("=" * 64)
    print()
    
    # Show current time
    current_time = get_local_timestamp()
    print(f"Current local time: {current_time}")
    
    # Show last session
    last_session = get_last_session_info(sessions_dir)
    if last_session:
        print(f"Last Session: {last_session['filename']}")
    else:
        print(f"Last Session: None")
    
    print(f"Next Session: {next_session_id}.md")
    print()


def show_session_type_menu():
    """
    Display menu for choosing session type.
    
    Returns:
        int: User's choice (1-6)
    
    Menu options:
        1. New session (interactive)
        2. Auto create (all defaults)
        3. New linked session (same chat, continues_from)
        4. Prune sessions
        5. Ingest session logs to database
        6. Cancel
    """
    print("-" * 64)
    print("  SESSION TYPE")
    print("-" * 64)
    print()
    print("What would you like to do?")
    print()
    print("1. New session (interactive)")
    print("2. Auto create (all defaults)")
    print("3. New linked session (same chat)")
    print("4. Prune sessions")
    print("5. Ingest session logs to database")
    print("6. Cancel")
    print()
    
    while True:
        choice = input("Choice [1-6]: ").strip()
        if choice in ['1', '2', '3', '4', '5', '6']:
            return int(choice)
        print("Invalid choice. Please enter 1, 2, 3, 4, 5, or 6.")


def prompt_with_default(prompt_text, default_value=None, allow_empty=False):
    """
    Prompt user for input with optional default value.
    
    Args:
        prompt_text (str): Question to ask
        default_value (str, optional): Default if user presses Enter
        allow_empty (bool): Whether empty input is acceptable
    
    Returns:
        str: User input or default value
    
    Example:
        >>> prompt_with_default("Enter name", "Phoenix")
        Enter name [Phoenix]: <user presses Enter>
        Returns: "Phoenix"
    """
    if default_value:
        prompt = f"{prompt_text} [{default_value}]: "
    else:
        prompt = f"{prompt_text}: "
    
    while True:
        user_input = input(prompt).strip()
        
        # User pressed Enter
        if not user_input:
            if default_value is not None:
                return default_value
            elif allow_empty:
                return ""
            else:
                print("This field is required. Please enter a value.")
                continue
        
        return user_input


def prompt_yes_no(prompt_text, default_yes=True):
    """
    Prompt user for yes/no response.
    
    Args:
        prompt_text (str): Question to ask
        default_yes (bool): Default to yes if True, no if False
    
    Returns:
        bool: True for yes, False for no
    
    Example:
        >>> prompt_yes_no("Continue?", default_yes=True)
        Continue? [Y/n]: <user presses Enter>
        Returns: True
    """
    if default_yes:
        prompt = f"{prompt_text} [Y/n]: "
    else:
        prompt = f"{prompt_text} [y/N]: "
    
    while True:
        response = input(prompt).strip().lower()
        
        if not response:
            return default_yes
        
        if response in ['y', 'yes']:
            return True
        elif response in ['n', 'no']:
            return False
        else:
            print("Please enter 'y' or 'n'.")


def prompt_choice(prompt_text, choices, default=None):
    """
    Prompt user to choose from a list of options.
    
    Args:
        prompt_text (str): Question to ask
        choices (list): List of valid choices
        default (str, optional): Default choice
    
    Returns:
        str: User's choice
    
    Example:
        >>> prompt_choice("Status", ["Active", "Handoff", "Completed"], "Active")
        Status [1=Active, 2=Handoff, 3=Completed] [1]: 
    """
    print()
    print(prompt_text)
    for i, choice in enumerate(choices, 1):
        default_marker = " (default)" if default and choice == default else ""
        print(f"{i}. {choice}{default_marker}")
    print()
    
    # Find default index
    default_index = None
    if default and default in choices:
        default_index = choices.index(default) + 1
    
    while True:
        if default_index:
            prompt = f"Choice [1-{len(choices)}, default={default_index}]: "
        else:
            prompt = f"Choice [1-{len(choices)}]: "
        
        user_input = input(prompt).strip()
        
        # User pressed Enter
        if not user_input and default_index:
            return default
        
        # Validate choice
        try:
            choice_num = int(user_input)
            if 1 <= choice_num <= len(choices):
                return choices[choice_num - 1]
            else:
                print(f"Please enter a number between 1 and {len(choices)}.")
        except ValueError:
            print("Please enter a valid number.")


def show_section_header(title):
    """
    Display a section header.
    
    Args:
        title (str): Section title
    
    Example output:
        -----------------------------------------------------------------
          TITLE
        -----------------------------------------------------------------
    """
    print()
    print("-" * 64)
    print(f"  {title.upper()}")
    print("-" * 64)
    print()


def prompt_filename_parts(topic, default_project=None, default_slug=None):
    """Prompt for the project and short slug used in the new filename."""
    show_section_header("Filename")
    project = prompt_with_default(
        "Project folder name (or workspace)",
        default_value=default_project or detect_project_name()
    )
    slug_default = default_slug or slugify_title(topic)
    slug = prompt_with_default(
        "Short topic/task slug",
        default_value=slug_default
    )
    return (
        sanitize_filename_part(project, DEFAULT_PROJECT, max_len=30),
        sanitize_filename_part(slug, DEFAULT_SLUG, max_len=40),
    )


def confirm_metadata(metadata, session_id, filename=None):
    """
    Display metadata for user confirmation.
    
    Args:
        metadata (dict): Metadata to display
        session_id (str): Session ID
        filename (str): Session filename to show
    
    Returns:
        bool: True if user confirms, False otherwise
    """
    show_section_header("Confirmation")
    
    print(f"Creating: sessions/current/{filename or (session_id + '.md')}")
    print()
    print("Metadata:")
    
    # Display in order
    field_order = [
        'title', 'author', 'model', 'created', 'last_updated',
        'status', 'description', 'chat_id', 'continues_from', 'continued_by'
    ]
    
    for field in field_order:
        if field in metadata:
            # Truncate long values
            value = str(metadata[field])
            if len(value) > 60:
                value = value[:57] + "..."
            print(f"  {field.replace('_', ' ').title()}: {value}")
    
    print()
    return prompt_yes_no("Proceed?", default_yes=True)


def show_success(session_path):
    """
    Display success message after session creation.
    
    Args:
        session_path (Path): Path to created session file
    """
    show_section_header("Session Created")
    
    print(f"✅ Created: {session_path}")
    print()
    print("The session file includes:")
    print("  - Complete YAML frontmatter")
    print("  - Full template structure with placeholder sections")
    print("  - Ready for agent to populate")
    print()


# =============================================================================
# STEP 5: NEW SESSION WORKFLOW
# =============================================================================

def collect_new_session_metadata(session_id, author=None, model=None, chat_id="", continues_from=""):
    """
    Interactively collect metadata for a new session.
    
    Args:
        session_id (str): Session ID like "20251014-01"
    
    Returns:
        dict: Complete metadata dictionary, or None if user cancels
    
    Workflow:
        1. Ask for title/topic
        2. Ask for author (default: Freebuff / Buffy)
        3. Ask for model (default: DeepSeek V4.1 Flash Fast)
        4. Ask for status (default: Active)
        5. Ask for description (allow placeholder)
        6. Generate local 24-hour timestamps
        7. Return complete metadata dict
    """
    metadata = {}
    
    # Session title
    show_section_header("Session Title")
    print(f"Session ID: {session_id}")
    print("Enter session topic/title:")
    print("Press Enter to use placeholder for agent to name based on context.")
    print()
    topic = input("> ").strip()
    
    if not topic:
        metadata['title'] = f"Session {session_id}: [Topic/Project]"
        print("✅ Title placeholder set for agent completion")
    else:
        metadata['title'] = f"Session {session_id}: {topic}"
    
    # Author
    show_section_header("Author")
    author = prompt_with_default(
        "Enter author name",
        default_value=author or DEFAULT_AUTHOR
    )
    metadata['author'] = author
    
    # Model
    show_section_header("Model")
    model_name = prompt_with_default(
        "Enter model name",
        default_value=model or DEFAULT_MODEL
    )
    metadata['model'] = model_name
    
    # Status
    show_section_header("Status")
    status = prompt_choice(
        "Session status:",
        ["Active", "Handoff", "Completed"],
        default="Active"
    )
    metadata['status'] = status
    
    # Description
    show_section_header("Description")
    print("Enter brief description (what this session accomplishes):")
    print("Press Enter to use placeholder for agent to fill in later.")
    print()
    description = input("> ").strip()
    
    if not description:
        metadata['description'] = "[Brief description of session focus]"
        print("✅ Description placeholder set for agent completion")
    else:
        metadata['description'] = description
    
    # Auto-generate timestamps
    timestamp = get_local_timestamp()
    metadata['created'] = timestamp
    metadata['last_updated'] = timestamp
    if chat_id:
        metadata['chat_id'] = chat_id
    if continues_from:
        metadata['continues_from'] = continues_from
    
    return metadata


def create_new_session_workflow(sessions_dir, dry_run=False, project=None, slug=None):
    """
    Complete workflow for creating a new session.
    
    Args:
        sessions_dir (Path): Path to sessions/current/
        dry_run (bool): If True, don't actually create files
    
    Returns:
        int: 0 for success, 1 for cancellation/error
    
    Workflow:
        1. Calculate next session number
        2. Collect metadata interactively
        3. Show confirmation
        4. Create session file
        5. Show success message
    """
    try:
        # Get next session ID
        session_id = calculate_next_session_number(sessions_dir)
        
        # Collect metadata
        metadata = collect_new_session_metadata(session_id)
        
        if not metadata:
            print("\n❌ Cancelled by user")
            return 1
        
        # Extract topic from title
        topic = metadata['title'].replace(f"Session {session_id}: ", "")
        project_name, slug_name = prompt_filename_parts(
            topic,
            default_project=project or detect_project_name(),
            default_slug=slug or slugify_title(topic),
        )
        filename = build_session_filename(session_id, project_name, slug_name)
        
        # Confirm
        if not confirm_metadata(metadata, session_id, filename):
            print("\n❌ Cancelled by user")
            return 1
        
        # Dry run - skip file creation
        if dry_run:
            print("\n🔍 DRY RUN MODE")
            print(f"Would create: sessions/current/{filename}")
            print("No files were created.")
            return 0
        
        # Create the file
        file_path = sessions_dir / filename
        
        success = create_session_file(file_path, metadata, session_id, topic)
        
        if success:
            show_success(file_path)
            return 0
        else:
            print(f"\n❌ Failed to create session file")
            return 1
            
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user (Ctrl+C)")
        return 1
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


def create_auto_session_workflow(sessions_dir, dry_run=False, assume_yes=False, project=None, slug=None, title=None, author=None, model=None, chat_id=None, continues_from=None):
    """
    Auto-create a session with all default/placeholder values.
    
    Args:
        sessions_dir (Path): Path to sessions/current/
        dry_run (bool): If True, don't actually create files
        assume_yes (bool): If True, skip the confirmation prompt (--auto)
    
    Returns:
        int: 0 for success, 1 for cancellation/error
    
    Workflow:
        1. Calculate next session number
        2. Generate metadata with all defaults:
           - Title: "Session {id}: [Topic/Project]"
           - Author: "Freebuff / Buffy"
           - Model: "DeepSeek V4.1 Flash Fast"
           - Status: "Active"
           - Description: "[Brief description of session focus]"
        3. Create session file immediately
        4. Show success message
    """
    try:
        # Get next session ID
        session_id = calculate_next_session_number(sessions_dir)
        
        # Generate metadata with defaults (agent may override author/model via flags)
        topic = (title or "").strip() or "[Topic/Project]"
        project_part = sanitize_filename_part(project or detect_project_name(), DEFAULT_PROJECT, max_len=30)
        slug_part = sanitize_filename_part(
            slug or (slugify_title(topic) if title else DEFAULT_SLUG),
            DEFAULT_SLUG,
            max_len=40,
        )
        filename = build_session_filename(session_id, project_part, slug_part)
        timestamp = get_local_timestamp()
        metadata = {
            'title': f"Session {session_id}: {topic}",
            'author': author or DEFAULT_AUTHOR,
            'model': model or DEFAULT_MODEL,
            'created': timestamp,
            'last_updated': timestamp,
            'status': "Active",
            'description': "[Brief description of session focus]"
        }
        if chat_id:
            metadata['chat_id'] = chat_id
        if continues_from:
            metadata['continues_from'] = continues_from
        
        # Show what we're creating
        show_section_header("Auto Create")
        print(f"Creating session with all defaults: {filename}")
        print()
        print("Complete YAML frontmatter preview:")
        print()
        
        # Generate and display the actual frontmatter
        frontmatter = generate_yaml_frontmatter(metadata)
        print(frontmatter)
        print()
        
        # Confirm
        if assume_yes:
            print("Proceeding without confirmation (--auto).")
        elif not prompt_yes_no("Proceed?", default_yes=True):
            print("\n❌ Cancelled by user")
            return 1
        
        # Dry run - skip file creation
        if dry_run:
            print("\n🔍 DRY RUN MODE")
            print(f"Would create: sessions/current/{filename}")
            print("No files were created.")
            return 0
        
        # Create the file
        file_path = sessions_dir / filename
        
        success = create_session_file(file_path, metadata, session_id, topic)
        
        if success:
            show_success(file_path)
            return 0
        else:
            print(f"\n❌ Failed to create session file")
            return 1
            
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user (Ctrl+C)")
        return 1
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


# =============================================================================
# STEP 6: CONTINUATION WORKFLOW
# =============================================================================

def select_session_to_continue(sessions_dir):
    """
    Let user select a session to continue.
    
    Args:
        sessions_dir (Path): Path to sessions/current/
    
    Returns:
        tuple: (session_path, parsed_info) or (None, None) if cancelled
    
    Shows current sessions and lets the user pick one or enter a path manually.
    """
    show_section_header("Select Session to Continue")
    
    # Get current sessions (limit to 10)
    files = get_session_files(sessions_dir)[:10]
    
    if not files:
        print("No sessions found in current/")
        return None, None
    
    print("Current sessions (newest first):")
    print()
    for i, file_path in enumerate(files, 1):
        parsed = parse_session_filename(file_path.name)
        if parsed:
            # Get title from metadata if possible
            metadata = parse_yaml_frontmatter(file_path)
            title = metadata.get('title', file_path.name)
            # Truncate long titles
            if len(title) > 50:
                title = title[:47] + "..."
            print(f"{i}. {file_path.name} - {title}")
        else:
            print(f"{i}. {file_path.name}")
    
    print()
    print(f"{len(files) + 1}. Enter filename manually")
    print(f"{len(files) + 2}. Cancel")
    print()
    
    while True:
        choice = input(f"Choice [1-{len(files) + 2}]: ").strip()
        
        try:
            choice_num = int(choice)
            
            # Selected a session from the list
            if 1 <= choice_num <= len(files):
                selected_file = files[choice_num - 1]
                parsed = parse_session_filename(selected_file.name)
                return selected_file, parsed
            
            # Manual entry
            elif choice_num == len(files) + 1:
                filename = input("Enter session filename: ").strip()
                file_path = sessions_dir / filename
                if not file_path.exists():
                    print(f"File not found: {filename}")
                    continue
                parsed = parse_session_filename(filename)
                return file_path, parsed
            
            # Cancel
            elif choice_num == len(files) + 2:
                return None, None
            
            else:
                print(f"Please enter a number between 1 and {len(files) + 2}")
                
        except ValueError:
            print("Please enter a valid number")


def collect_continuation_metadata(session_id, previous_metadata, previous_session_id):
    """Collect metadata for a same-chat split session; previous log is not renamed."""
    metadata = {}
    show_section_header("Continuation")
    print(f"Continuing from: {previous_metadata.get('title', 'Unknown')}")
    print(f"New session ID: {session_id}")
    print()
    show_section_header("New Focus Title")
    print("Original title:", previous_metadata.get('title', 'N/A'))
    print()
    print("Enter new focus/subtitle for this session:")
    print("Press Enter to keep the original title.")
    print()
    new_subtitle = input("> ").strip()
    if new_subtitle:
        metadata['title'] = f"Session {session_id}: {new_subtitle}"
    else:
        prev_title = previous_metadata.get('title', '')
        topic = prev_title.split(': ', 1)[1] if ': ' in prev_title else prev_title or 'Continuation'
        metadata['title'] = f"Session {session_id}: {topic}"

    metadata['author'] = previous_metadata.get('author') or DEFAULT_AUTHOR
    metadata['model'] = previous_metadata.get('model') or DEFAULT_MODEL
    if previous_metadata.get('chat_id'):
        metadata['chat_id'] = previous_metadata['chat_id']
    metadata['continues_from'] = previous_session_id

    show_section_header("Description")
    print("Enter brief description for this session:")
    print("Press Enter to use placeholder for agent to fill in later.")
    print()
    description = input("> ").strip()
    metadata['description'] = description or "[Brief description of session focus]"
    metadata['status'] = "Active"
    timestamp = get_local_timestamp()
    metadata['created'] = timestamp
    metadata['last_updated'] = timestamp
    return metadata


def create_continuation_workflow(sessions_dir, dry_run=False):
    """Create a new linked session for the same chat; never rename or alter the prior log."""
    try:
        session_path, parsed_info = select_session_to_continue(sessions_dir)
        if not session_path:
            print("\n❌ Cancelled by user")
            return 1
        previous_metadata = parse_yaml_frontmatter(session_path)
        if not previous_metadata:
            print(f"\n❌ Could not read metadata from {session_path.name}")
            return 1
        previous_session_id = session_id_from_filename(session_path.name)
        new_session_id = calculate_next_session_number(sessions_dir)
        new_metadata = collect_continuation_metadata(new_session_id, previous_metadata, previous_session_id)
        topic = new_metadata['title'].replace(f"Session {new_session_id}: ", "")
        default_project = parsed_info.get('project') if parsed_info else None
        default_slug = slugify_title(topic)
        project_name, slug_name = prompt_filename_parts(
            topic,
            default_project=default_project or detect_project_name(),
            default_slug=default_slug,
        )
        filename = build_session_filename(new_session_id, project_name, slug_name)
        if not confirm_metadata(new_metadata, new_session_id, filename):
            print("\n❌ Cancelled by user")
            return 1
        if dry_run:
            print("\n🔍 DRY RUN MODE")
            print(f"Would create: sessions/current/{filename}")
            print(f"  - continues_from: {previous_session_id}")
            print(f"  - chat_id: {new_metadata.get('chat_id', '')}")
            print("Previous log would remain untouched.")
            print("No files were created or modified.")
            return 0
        new_file_path = sessions_dir / filename
        success = create_session_file(new_file_path, new_metadata, new_session_id, topic)
        if success:
            show_success(new_file_path)
            print(f"🔗 Continues from: {session_path.name} ({previous_session_id})")
            print("Previous log left unchanged; add continued_by there if appropriate.")
            return 0
        print("\n❌ Failed to create continuation file")
        return 1
    except KeyboardInterrupt:
        print("\n\n❌ Cancelled by user (Ctrl+C)")
        return 1
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


# =============================================================================
# STEP 7: PRUNING FUNCTIONS
# =============================================================================

def initialize_pruning_paths():
    """Initialize the path configuration for pruning."""
    global SESSIONS_ROOT, CURRENT_DIR, ARCHIVE_DIR
    current = find_sessions_directory()
    SESSIONS_ROOT = current.parent
    CURRENT_DIR = current
    ARCHIVE_DIR = SESSIONS_ROOT / "archived"


def check_pruning_directories() -> bool:
    """Check and create the current/ and archived/ directories."""
    log("Checking directory structure...")

    if not SESSIONS_ROOT.exists():
        error(f"Sessions root directory not found: {SESSIONS_ROOT}")
        return False

    if not CURRENT_DIR.exists():
        error(f"Current sessions directory not found: {CURRENT_DIR}")
        return False

    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    success("Directory structure verified")
    return True


def extract_session_date(filename: str) -> Optional[datetime]:
    """Extract date from filename (format: YYYYMMDD-NN[_project_slug].md)."""
    match = re.match(r'^(\d{8})-(\d{2})(?:[_\.]|$)', filename)
    if match:
        date_part = match.group(1)
        year = int(date_part[:4])
        month = int(date_part[4:6])
        day = int(date_part[6:8])
        try:
            return datetime(year, month, day)
        except ValueError:
            return None
    return None


def upsert_zip_member(archive_zip_path: Path, file_path: Path, member_name: str) -> bool:
    """Add or update one member in a monthly zip archive; returns True if written."""
    archive_zip_path.parent.mkdir(parents=True, exist_ok=True)
    payload = file_path.read_bytes()
    entries = []
    if archive_zip_path.exists():
        with zipfile.ZipFile(archive_zip_path, 'r') as existing:
            for info in existing.infolist():
                data = existing.read(info.filename)
                if info.filename == member_name and data == payload:
                    return False
                if info.filename != member_name:
                    entries.append((info.filename, data))
    entries.append((member_name, payload))
    tmp_path = archive_zip_path.with_name(archive_zip_path.name + ".tmp")
    with zipfile.ZipFile(tmp_path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    os.replace(tmp_path, archive_zip_path)
    return True


def archive_file_to_monthly_zip(file_path: Path, dry_run: bool = False) -> bool:
    """Archive one current/ session into its YYYY-MM.zip."""
    session_date = extract_session_date(file_path.name)
    if not session_date:
        warning(f"Could not parse session date from {file_path.name}; skipping archive")
        return False
    archive_zip = ARCHIVE_DIR / f"{session_date.strftime('%Y-%m')}.zip"
    if dry_run:
        log(f"DRY RUN: Would add/update {file_path.name} in archived/{archive_zip.name}")
        return True
    changed = upsert_zip_member(archive_zip, file_path, file_path.name)
    if changed:
        log(f"Archived: {file_path.name} -> archived/{archive_zip.name}")
    return True


def copy_to_monthly_archives(dry_run: bool = False) -> int:
    """Archive all current/ session files into archived/YYYY-MM.zip files."""
    log("Archiving current sessions into monthly zips...")
    archived_count = 0
    for file_path in sorted(CURRENT_DIR.glob("*.md")):
        if archive_file_to_monthly_zip(file_path, dry_run):
            archived_count += 1
    if archived_count == 0:
        log("No sessions found to archive")
    elif dry_run:
        log(f"DRY RUN: Would archive {archived_count} session(s)")
    else:
        success(f"Checked/archived {archived_count} session(s)")
    return archived_count


def archive_old_sessions(dry_run: bool = False) -> int:
    """Archive and remove current/ sessions older than CURRENT_RETENTION_DAYS (60 days)."""
    log(f"Checking for sessions older than {CURRENT_RETENTION_DAYS} days...")
    cutoff_date = (datetime.now() - timedelta(days=CURRENT_RETENTION_DAYS)).date()
    old_files = []
    for file_path in CURRENT_DIR.glob("*.md"):
        session_date = extract_session_date(file_path.name)
        if session_date and session_date.date() < cutoff_date:
            old_files.append(file_path)

    if not old_files:
        log(f"No sessions older than {CURRENT_RETENTION_DAYS} days found")
        return 0

    moved_count = 0
    for file_path in sorted(old_files, key=lambda p: p.name):
        # Archiving never rewrites status: status is owned by the log's agent/user.
        if not archive_file_to_monthly_zip(file_path, dry_run):
            continue
        if dry_run:
            log(f"DRY RUN: Would remove {file_path.name} from current/")
        else:
            session_date = extract_session_date(file_path.name)
            archive_zip = ARCHIVE_DIR / f"{session_date.strftime('%Y-%m')}.zip"
            try:
                with zipfile.ZipFile(archive_zip, 'r') as archive:
                    if file_path.name not in archive.namelist():
                        error(f"Archive verification failed for {file_path.name}; keeping current copy")
                        continue
                file_path.unlink()
                log(f"Removed from current/: {file_path.name} (archived)")
            except Exception as e:
                error(f"Failed to archive/remove {file_path.name}: {e}")
                continue
        moved_count += 1

    if moved_count == 0:
        log("No sessions older than cutoff found")
    elif dry_run:
        log(f"DRY RUN: Would archive and remove {moved_count} session(s) from current/")
    else:
        success(f"Archived and removed {moved_count} session(s) from current/")
    return moved_count


def show_pruning_menu():
    """Display menu for pruning options."""
    print("-" * 64)
    print("  SESSION PRUNING")
    print("-" * 64)
    print()
    print("What would you like to do?")
    print()
    print("1. Archive current sessions to monthly zips")
    print(f"2. Archive and remove sessions older than {CURRENT_RETENTION_DAYS} days")
    print("3. Full maintenance (archive all + age prune)")
    print("4. Cancel")
    print()

    while True:
        choice = input("Choice [1-4]: ").strip()
        if choice in ['1', '2', '3', '4']:
            return int(choice)
        print("Invalid choice. Please enter 1, 2, 3, or 4.")


def prune_sessions_workflow(sessions_dir, dry_run=False):
    """Complete workflow for pruning sessions."""
    try:
        initialize_pruning_paths()
        if not check_pruning_directories():
            return 1
        choice = show_pruning_menu()
        if choice == 1:
            copy_to_monthly_archives(dry_run)
        elif choice == 2:
            archive_old_sessions(dry_run)
        elif choice == 3:
            log("Starting full session maintenance...")
            copy_to_monthly_archives(dry_run)
            archive_old_sessions(dry_run)
            success("Full maintenance completed")
        else:
            print("\nPruning cancelled")
            return 0
        return 0
    except KeyboardInterrupt:
        print("\n\nERROR: Cancelled by user (Ctrl+C)")
        return 1
    except Exception as e:
        print(f"\nERROR: {e}")
        import traceback
        traceback.print_exc()
        return 1


# =============================================================================
# STEP 8: SESSION LOG INGEST
# =============================================================================

def run_session_log_ingest(
    workspace_root: Path, no_archives: bool = False, dry_run: bool = False
) -> int:
    """
    Run the session log ingest script to update session_logs.db.
    Relays script stdout via log() and stderr via error() to match pruning format.

    Args:
        workspace_root: Workspace root (foundation repo)
        no_archives: If True, pass --no-archives to the ingest script
        dry_run: If True, pass --dry-run to the ingest script (no DB writes)

    Returns:
        int: 0 on success, 1 on failure (script missing or non-zero exit)
    """
    ingest_script = (
        workspace_root
        / "library"
        / "databases"
        / "scripts"
        / "ingest_session_logs.py"
    )
    if not ingest_script.exists():
        error(f"Ingest script not found: {ingest_script}")
        return 1
    args = [sys.executable, str(ingest_script)]
    if no_archives:
        args.append("--no-archives")
    if dry_run:
        args.append("--dry-run")
    result = subprocess.run(
        args,
        cwd=str(workspace_root),
        capture_output=True,
        text=True,
    )
    for line in (result.stdout or "").splitlines():
        line = line.strip()
        if line:
            log(line)
    for line in (result.stderr or "").splitlines():
        line = line.strip()
        if line:
            error(line)
    if result.returncode != 0:
        error("Session log ingest failed")
        return 1
    return 0


def ingest_session_logs_workflow(
    sessions_dir: Path, no_archives: bool = False, dry_run: bool = False
) -> int:
    """
    Run the session log ingest to update session_logs.db for queryable recall.
    Uses section header and log/success format to match session pruning.
    """
    show_section_header("Session Log Ingest")
    scope = "current/ (archives skipped)" if no_archives else "current/, archived/"
    if dry_run:
        log(f"DRY RUN: Would update session_logs.db from {scope}...")
    else:
        log(f"Updating session_logs.db from {scope}...")
    print()
    workspace_root = workspace_root_from_sessions_dir(sessions_dir)
    code = run_session_log_ingest(workspace_root, no_archives=no_archives, dry_run=dry_run)
    if code == 0:
        if dry_run:
            success("Session log ingest dry run completed.")
        else:
            success("Session log ingest completed.")
    return code


# =============================================================================
# STEP 9: CLI ARGUMENTS & MAIN ENTRY POINT
# =============================================================================

def parse_arguments():
    """
    Parse command-line arguments.
    
    Returns:
        argparse.Namespace: Parsed arguments
    
    Supported flags:
        --help: Show help message
        --dry-run: Preview actions without making changes
        --version: Show version number
        --prune: Go directly to pruning menu
        --ingest: Run session log ingest to update session_logs.db
        --auto: Skip the menu and auto-create with defaults, no prompts
        --check-template: Verify generate_template_body matches the template file and exit
    """
    parser = argparse.ArgumentParser(
        prog='Session Tools',
        description='Resonance 7 Session Management Tool',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Examples:
  %(prog)s                    # Interactive mode - session management menu
  %(prog)s --dry-run          # Test run without making changes
  %(prog)s --prune            # Go directly to pruning menu
  %(prog)s --ingest           # Update session_logs.db from current/ and archived/
  %(prog)s --auto --dry-run   # Unattended preview: no menu, no prompts
  %(prog)s --check-template   # Verify the hardcoded template body matches the template file
  %(prog)s --help             # Show this help message

For more information, see: library/templates/session_template.md
        '''
    )
    
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Preview what would be done without making changes'
    )
    
    parser.add_argument(
        '--prune',
        action='store_true',
        help='Go directly to session pruning menu'
    )
    
    parser.add_argument(
        '--ingest',
        action='store_true',
        help='Run session log ingest to update session_logs.db (current and archived)'
    )
    
    parser.add_argument(
        '--ingest-no-archives',
        action='store_true',
        help='With --ingest: skip archived zip files'
    )
    
    parser.add_argument(
        '--auto',
        action='store_true',
        help='Skip the interactive menu and auto-create a session with defaults; assumes yes to the confirmation prompt (combine with --dry-run for an unattended preview)'
    )

    parser.add_argument('--title', help='With --auto: session topic/title')
    parser.add_argument('--project', help='With --auto: project folder name (or workspace) for the filename')
    parser.add_argument('--slug', help='With --auto: short lowercase topic/task slug for the filename')
    parser.add_argument('--author', help='With --auto: agent identity (default: Freebuff / Buffy)')
    parser.add_argument('--model', help='With --auto: model identifier (default: DeepSeek V4.1 Flash Fast)')
    parser.add_argument('--chat-id', dest='chat_id', help='With --auto: literal chat identifier for split logs')
    parser.add_argument('--continues-from', dest='continues_from', help='With --auto: prior session ID for a same-chat split')

    parser.add_argument(
        '--check-template',
        action='store_true',
        help='Check that generate_template_body matches library/templates/session_template.md and exit'
    )

    parser.add_argument(
        '--version',
        action='version',
        version=f'%(prog)s {__version__}'
    )
    
    return parser.parse_args()


def main():
    """
    Main entry point for the session management tool.
    
    Workflow:
        1. Parse command-line arguments
        2. Find sessions directory
        3. Show header with context
        4. Handle direct pruning if --prune flag
        5. Show menu (New session / Continue / Prune / Cancel)
        6. Route to appropriate workflow
        7. Handle errors gracefully
    
    Returns:
        int: Exit code (0 for success, 1 for error/cancel)
    """
    enable_utf8_output()

    try:
        # Parse arguments
        args = parse_arguments()

        # Template sync check exits before any session work
        if args.check_template:
            return check_template_sync()
        
        # Find sessions directory
        try:
            sessions_dir = find_sessions_directory()
        except FileNotFoundError as e:
            print(f"❌ Error: {e}")
            print("\nMake sure you're running this from within the Resonance 7 workspace.")
            print("Expected structure: [workspace-root]/library/sessions/current/")
            print("Create it with: python library/tools/scripts/setup.py --init-dirs")
            return 1
        
        # Calculate next session number
        next_session_id = calculate_next_session_number(sessions_dir)
        
        # Show header
        show_header(sessions_dir, next_session_id)
        
        # Dry run notice
        if args.dry_run:
            print("DRY RUN MODE - No session files or session_logs.db will be created or modified")
            print()
        
        # Handle direct pruning
        if args.prune:
            return prune_sessions_workflow(sessions_dir, dry_run=args.dry_run)
        
        # Handle direct ingest
        if args.ingest:
            return ingest_session_logs_workflow(
                sessions_dir,
                no_archives=args.ingest_no_archives,
                dry_run=args.dry_run,
            )
        
        # Non-interactive create (skip the menu when --auto is given)
        if args.auto:
            return create_auto_session_workflow(
                sessions_dir,
                dry_run=args.dry_run,
                assume_yes=True,
                project=args.project,
                slug=args.slug,
                title=args.title,
                author=args.author,
                model=args.model,
                chat_id=args.chat_id,
                continues_from=args.continues_from,
            )

        # Show menu
        choice = show_session_type_menu()
        
        # Route to workflow
        if choice == 1:
            # New session (interactive)
            return create_new_session_workflow(sessions_dir, dry_run=args.dry_run)
            
        elif choice == 2:
            # Auto create (all defaults)
            return create_auto_session_workflow(sessions_dir, dry_run=args.dry_run)
            
        elif choice == 3:
            # Continue session
            return create_continuation_workflow(sessions_dir, dry_run=args.dry_run)
            
        elif choice == 4:
            # Prune sessions
            return prune_sessions_workflow(sessions_dir, dry_run=args.dry_run)
            
        elif choice == 5:
            # Ingest session logs to database
            return ingest_session_logs_workflow(
                sessions_dir, no_archives=False, dry_run=args.dry_run
            )
            
        else:
            # Cancel (6)
            print("\nGoodbye!")
            return 0
    
    except KeyboardInterrupt:
        print("\n\nERROR: Cancelled by user (Ctrl+C)")
        return 1
        
    except Exception as e:
        print(f"\nERROR: Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        print("\nIf this error persists, please report it to the Resonance 7 team.")
        return 1


if __name__ == "__main__":
    exit(main())

