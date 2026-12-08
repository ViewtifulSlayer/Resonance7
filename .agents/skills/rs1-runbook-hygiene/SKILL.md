---
name: rs1-runbook-hygiene
description: Audit the Romancing SaGa 1 baserom RUNBOOK against session logs and generated artifacts after a change. Use when work lands in projects/current/rs1-baserom, when a runbook claim may be stale, or before handing off an RS1 baserom session.
license: MIT
metadata:
  category: documentation
  topic: runbook
---

# RS1 runbook hygiene

Use after any change under `projects/current/rs1-baserom/`, or when a session log and
`RUNBOOK.md` may have diverged. The audit is read-only: report drift, do not edit.

Out of scope: ROM research and disassembly (use `ghidra-expert`), session-log lifecycle
(use the foundation's `session_logging` rules), and code changes.

## 1. Sources of truth

| Layer | Path | Role |
|---|---|---|
| Procedure | `projects/current/rs1-baserom/RUNBOOK.md` | authoritative |
| Narrative | `library/sessions/current/<latest>.md` | claims and handoffs |
| Proof | `projects/current/rs1-baserom/artifacts/*.json` | generated values |
| Data | `db-jp/`, `db-en/` | recorded tables and locators |

The artifact wins over the session log. The session log wins over memory. The runbook
must match the artifact, not the prose that announced it.

## 2. Procedure

1. Identify what changed and which runbook sections it touches. The usual set is the
   status line, section 5 (Tier 1), section 12 (open decisions) and section 13 (first
   work sessions).
2. Read those sections in full, then the latest session log entry for the work.
3. Trace each changed value to an artifact or a direct ROM read. Do not accept a number
   because it appears in a session log.
4. Recompute range arithmetic: `start + count * stride - 1 == end`. Flag any mismatch.
5. Compare status claims with `artifacts/gate-tier1.json` (status) and
   `artifacts/check.json` (`ok`, errors, warnings).
6. Report PASS or DRIFT in the format below.

## 3. Checks that have caught real drift

- Map capture: `artifacts/map-clean-state.json` records 56,889 / 57,344 pixels
  (99.21 percent) with two small sprite regions. The 57,004 / 99.41 percent figure in
  `20261207-01` is stale; do not copy it into the runbook.
- Town blocks: 65 data records plus 16 EOB records is 81 slots. Do not call 81 "blocks"
  and do not attribute the extra slots to shared blocks; the pointer walk yields exactly
  65 data records, all distinct.
- `0xC8060` file offset is `0xC0000 + pointer`, not `0xC8000 + pointer`.
- The `0xC8060` `+4` byte is already an OAM tile base. Do not decode it with
  `rs1-kana-kanji`.
- JP offsets are not valid for EN. The EN patch relocates data.
- A resolved decision left in section 12, or completed work left in section 13, is
  drift even when the numbers are right.

## 4. Read-only evidence

Use file reads and read-only git:

```bash
git -C projects/current/rs1-baserom status --short
git -C projects/current/rs1-baserom log --oneline -5
```

Do not run `npm test`, `check`, `extract`, `rebuild` or `gate tier1` during the audit;
they write artifacts and can hide a stale value. If a value is missing, ask the parent
to regenerate it.

Direct ROM checks for the two families that are easy to miscount. Run these from the
workspace root, or adjust the ROM path:

```python
import struct
rom = open('projects/current/rs1-baserom/roms/romancing-saga-jp.sfc', 'rb').read()

# 0xC8060: 16 pointers, 5-byte records, 0xFE country strings, 0xFF end.
ptrs = struct.unpack_from('<16H', rom, 0xC8060)
total = countries = 0
empty = []
for m, p in enumerate(ptrs):
    off = 0xC0000 + p
    n = 0
    while rom[off] != 0xFF:
        if rom[off] == 0xFE:
            countries += 1
        n += 1
        off += 5
    total += n
    if n == 0:
        empty.append(m)
# Expected JP v1.1: 42 records, 7 countries, 35 symbols, empty maps 2/5/6/7/10.

# 0xC8040: 16 word pointers, 16-byte blocks, 0xFF end-of-block.
ptrs = struct.unpack_from('<16H', rom, 0xC8040)
records = eob = 0
for p in ptrs:
    off = 0xC0000 + p
    while rom[off] != 0xFF:
        records += 1
        off += 16
    eob += 1
# Expected JP v1.1: 65 data records, 16 EOB, 81 slots.
```

Session recall through the `Resonance7-sqlite` MCP server, `database_path: session_logs`:

```sql
SELECT session_id, title, status, last_updated_utc
FROM sessions ORDER BY created_utc DESC LIMIT 10;
```

## 5. Report format

```text
PASS - <claim> (<file>, <section>)
```

or

```text
DRIFT
1. <runbook section>
   current: <wording>
   corrected: <wording>
   evidence: <path>
```

End with the exact runbook edits the parent should make. Do not make them yourself.

## 6. Checklist

- [ ] Changed values traced to an artifact or a ROM read.
- [ ] Range arithmetic recomputed.
- [ ] Status line matches the gate and check artifacts.
- [ ] Completed work is not still listed as remaining.
- [ ] Resolved decisions are marked resolved.
- [ ] New work has a runbook home, not only a session-log note.
- [ ] No file was edited.

## 7. Sources

- Codebuff skills: https://www.codebuff.com/docs/tips/skills
- Local procedure: `projects/current/rs1-baserom/RUNBOOK.md`
- Proof: `projects/current/rs1-baserom/artifacts/gate-tier1.json`,
  `artifacts/check.json`, `artifacts/map-clean-state.json`
