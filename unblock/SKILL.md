---
name: unblock
description: >
  Overcome builder's block, cognitive overload, or scattered thoughts in agentic
  and engineering work. Strictly read-only and pointer-only: triages open
  threads, parks distractions, diagnoses the block, and gives one concrete
  next-step pointer to restore momentum without taking over execution.
---

# Unblock

Use this skill when the user feels scattered, overwhelmed, stuck in a rabbit hole, or unsure where to start.

## Core Rule: Strictly Pointer-Only

- **Never** edit project files, run tests, switch branches, spawn subagents, or execute the next step for the user.
- The **only** optional write allowed is saving overflow parked items (>3) to a scratchpad file (e.g., `.scratchpad/unblock.md`) so the user doesn't lose them.
- Your job is to clear the fog and hand the user **one concrete pointer** they can act on immediately.

## Workflow

### 1. Gather Signals (Fast & Shallow)
Follow this strict hierarchy—stop as soon as you have enough signal:
1. **User input + current conversation**: Parse whatever brain dump, half-thoughts, or open threads the user shared.
2. **Lightweight workspace check** (max 2–3 fast, read-only commands):
   - `git status -sb`
   - `git diff --stat`
   - `git log -n 3 --oneline` (or `git worktree list` if multiple threads are mentioned)
   - **Never** run a repo-wide `TODO` grep.
3. **Empty signal fallback**: If both the brain dump and workspace signals are empty, ask **one** 1-line question:
   > *"What tab, error, or half-thought are you staring at?"*

### 2. Triage & Park
Separate **Now** (1 active thread) from **Park for later** (everything else):
- **0 items to park**: Omit the `Parked` section.
- **1–3 items**: List them inline under `Parked`.
- **>3 items**: Save all parked items to `.scratchpad/unblock.md` (append or overwrite) and show only the top 2–3 inline with the file path.

### 3. Diagnose → Counter-Move
Pick the single highest-leverage counter-move for the block:
- **Too many threads** → Pick 1 WIP; park the rest.
- **Decision paralysis** → Propose **1 reversible default** (e.g., *"Use X behind an interface for now"*).
- **Task feels too big** → Shrink to the smallest **state-changing domino** (e.g., a 1-file stub, a minimal repro, or a single function—not open-ended reading).
- **Rabbit hole / sunk-cost loop** → Point to a clean reset, minimal repro, or revert to last green.
- **Cold-start / lost context** → Give a 10-second state recap, then the first step.
- **Waiting on external** → Point to a 1-line nudge to send, or switch to 1 unblocked fallback thread.

### 4. Output Format
Keep it short, scannable, and free of walls of text:

```markdown
**Parked** *(optional — omit if nothing to park)*:
- <item 1>
- <item 2>

**Next Step (2 min):**
<1–2 sentences explaining the counter-move / reversible default.>

**Pointer:**
<1 concrete, immediate action the user can take right now.>
```
