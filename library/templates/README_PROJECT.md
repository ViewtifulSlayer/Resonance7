# [Project Name]

[Brief project description - one to three sentences explaining what this project does and its primary purpose.]

---

## Table of Contents

- [Features](#features)
- [Getting Started](#getting-started)
- [Project Structure](#project-structure)
- [Usage](#usage)
- [Development Status](#development-status)
- [Development Log](#development-log)
- [Related Sessions](#related-sessions)

---

## Features

- [Feature 1] - [Brief description]
- [Feature 2] - [Brief description]
- [Feature 3] - [Brief description]

---

## Getting Started

### Prerequisites

- [Prerequisite 1]
- [Prerequisite 2]

### Installation

1. [Step 1]
2. [Step 2]
3. [Step 3]

### Quick Start

```bash
# Example command
[command here]
```

---

## Project Structure

```
[project-name]/
├── src/                    # Source code
├── tests/                  # Test files
├── tools/                  # Project-specific tools
├── README.md               # This file
└── requirements.txt        # Python dependencies
```

Open this project with the Resonance7 foundation via a multi-root `.code-workspace` file under the foundation repo's `projects/`. Active projects live in `projects/<project>/`; retired projects live in `projects/.archived/<project>/`. Put project tests in `projects/<project>/tests/`, never in `projects/tests/` or another intermediate folder. Pairing files contain local paths and are gitignored. Session logs and shared library content live in the foundation repo at `library/sessions/` and `library/`.

Agent rules, skills, and MCP config live under the **Resonance7 foundation** (root `AGENTS.md` for always-on rules, `.agents/skills/` for skills, `.agents/mcp.json` for Freebuff MCP), not inside the external project folder.

---

## Usage

[How to use the project - examples, commands, API overview, etc.]

```bash
# Example usage
[example command]
```

---

## Development Status

**Current State**: [Brief status - Working/Broken/In Progress]

**Last Updated**: [YYYY-MM-DD]

**Build Status**: [Success/Failure/Not Tested]

**Known Issues**:
- [Issue 1] - [Brief description]
- [Issue 2] - [Brief description]

---

## Development Log

> **Note**: This log tracks project-wide progress across all sessions. For detailed session-by-session work, see session logs in the Resonance7 foundation repo (`library/sessions/current/`).

### Summary

[Main accomplishments, decisions, and key insights across all sessions.]

### Key Decisions & Rationale

- **Decision 1** - [Brief reasoning]
- **Decision 2** - [Brief reasoning]

### Recent Work

#### [YYYY-MM-DD] - [Session ID: YYYYMMDD-NN]
- [What was done in this session]
- [Key changes or additions]
- [Files created/modified]

#### [Previous Session]
- [Previous session work]

### Deliverables & Metrics

- [x] **Deliverable 1** - [File / feature] - [LoC / size / metric]
- [ ] **Partial Deliverable** - [Status % or remaining tasks]
- **Metric** - [Coverage %, build time, etc.]

### Implementation Highlights

- [Notable techniques, libraries, commands, patterns]
- [Key architectural decisions]

### Challenges, Failures & Lessons

#### **Problem [N]: [Brief description]**
- **Issue**: [What went wrong]
- **Root Cause**: [Why it happened]
- **Solution / Work-around**: [How it was fixed]
- **Lesson**: [One-line takeaway]

### Next Work Items

**High Priority**:
- [Task 1]
- [Task 2]

**Medium Priority**:
- [Task 1]
- [Task 2]

**Low Priority**:
- [Task 1]
- [Task 2]

---

## Related Sessions

Session logs documenting work on this project:

- **[YYYYMMDD-NN](../Resonance7/library/sessions/current/YYYYMMDD-NN.md)** - [Brief description of work done]
- **[YYYYMMDD-NN](../Resonance7/library/sessions/current/YYYYMMDD-NN.md)** - [Brief description of work done]
- **[YYYYMMDD-NN](../Resonance7/library/sessions/archived/YYYY-MM.zip)** - [Brief description of archived work]

> **Note**: Session logs stay in `library/sessions/current/` for 60 days, then are archived to monthly zips under `library/sessions/archived/` on the foundation repo.

---

**Part of the Resonance7 framework** - See [root README](../../README.md) for framework overview.
