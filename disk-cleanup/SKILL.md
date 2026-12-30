---
name: disk-cleanup
description: >-
  Audit macOS disk usage with `dust` and `kondo`, categorize reclaimable space
  into risk tiers, and present safe cleanup recommendations while persisting
  browser caches and active runtimes. Strictly read-only until the user
  explicitly confirms what to delete. Use when the user reports low disk space,
  asks for storage saving opportunities, or wants a disk cleanup audit.
---

# Disk Cleanup (`dust` + `kondo`)

Fast, read-only disk analysis and safe, user-confirmed cleanup on macOS using `dust` and `kondo`.

## Hard Safety & Persistence Rules

1. **NEVER delete anything without explicit user confirmation.**
   - Audits are 100% read-only. Never run `rm`, `unlink`, `kondo -a`, `uv cache clean`, `npm cache clean`, `brew cleanup` (without `--dry-run`), or empty Trash during an audit.
   - Always present the categorized findings with exact paths and sizes first, then **stop and wait** for the user to explicitly name or approve the exact items or tiers to clean.
   - Treat silence, ambiguous replies, or a request to "check disk space" as **no permission to delete**.
   - Only delete the exact paths the user approved — never expand scope silently.
2. **Persist by default (do not recommend deleting unless explicitly requested):**
   - **Browser caches and profiles** — Chrome (`~/Library/Caches/Google`, `~/Library/Application Support/Google/Chrome`), Arc, Safari, Firefox, Brave, Edge, Dia, etc. Omit browser caches from cleanup recommendations.
   - **Active runtime caches** — Before cleaning `~/.cache/uv`, check `pgrep -afl uv` and keep any `archive-v0/<hash>` directories referenced by running processes (e.g., MCP servers).
   - **Active sessions & dirty worktrees** — Never delete active agent session directories or dirty/unmerged git worktrees.
   - **Personal archives & media** — Classify only as *Offload / Archive*, never as safe deletion.
3. **Never bypass permissions.** Delete only paths writable by the current user/group. For `root:wheel` or other-user paths, provide one exact `sudo rm -rf` command with size and blast radius for the user to run themselves.

## Prerequisites

Verify `dust` and `kondo` are installed (`which dust kondo`). If missing, ask before installing them with `brew install dust kondo`.

## Step 1: Run the Read-Only Audit

Run the bundled read-only audit script ([scripts/audit.sh](./scripts/audit.sh)):

```bash
bash ~/.agents/skills/disk-cleanup/scripts/audit.sh
```

Or pass custom project roots (defaults to `~/projects`):

```bash
bash ~/.agents/skills/disk-cleanup/scripts/audit.sh ~/projects /Users/*/projects
```

To drill into any unexpectedly large folder spotted by the audit:

```bash
dust -P -c -b -d 2 -n 15 "<path>"
```

## Step 2: Categorize Findings into 3 Tiers

Report current free space (`df -h /`) and top-level usage first, then group saving opportunities into three tables (excluding persisted items such as browser caches):

### Tier 1 — Safe Quick Wins (Zero Data Loss, Rebuildable)
- **`kondo` build caches:** Rust `target/`, stale `node_modules/` (show last-modified age, e.g. `>7d`), `.venv/`, `.next/`, `__pycache__/`, Gradle/Maven/Swift build dirs.
- **Package & tool caches:** `~/.cache/uv` (excluding active `pgrep` runtimes), `~/.npm`, `brew cleanup --dry-run`, `pnpm`, `go-build`, `node-gyp`, `pip`, `pre-commit`, `ms-playwright`.
- **Desktop app updaters:** `~/Library/Caches/*-updater*`.
- **Temp & Trash:** Stale `/private/tmp` artifacts and `~/.Trash`.
- **Merged worktrees:** Run any repo-provided worktree dry-run cleanup if present.

### Tier 2 — Unused Apps & Orphaned System Libraries (Review First)
- Large `/Applications/*.app` bundles that appear unused.
- Orphaned `/Library/Application Support/Logic`, `/Library/Application Support/GarageBand`, or `/Library/Audio/Apple Loops` when Logic Pro or GarageBand is unused or uninstalled.

### Tier 3 — Heavy Media, Local Models & Tool History (Explicit Approval / Offload)
- Screen recordings (e.g., `~/Library/Application Support/so.cap.desktop/recordings`), render workdirs, local ML weights (`local-models`, `~/.cache/huggingface`).
- Large agent session/scratch histories (e.g., `~/Library/Application Support/orca/chat-scratch`, `agy-sessions`).
- Personal archive folders — recommend offloading to external or cloud storage rather than deleting.

**Stop here and ask the user which exact items or tiers they want cleaned.**

## Step 3: Execute Confirmed Cleanup Safely

Run cleanup **only after explicit user confirmation**, strictly scoped to confirmed items:

1. **Before cleaning `~/.cache/uv`:** Run `pgrep -afl uv`, identify any active `~/.cache/uv/archive-v0/<id>` directories, preserve them, and remove only inactive cache entries.
2. **Before cleaning app media/recordings:** Check `lsof` for open file handles in the target directory. If a running app holds deleted files open (for example, a screen recorder holding `.mp4` handles), tell the user to restart that app so macOS releases the disk blocks.
3. **For `kondo` targets:** Clean only confirmed projects (targeted `rm -rf <project>/<artifact>` or `kondo -a -o <age> <confirmed-dir>`).
4. **For privileged paths (`root` or another user):** Output one exact `sudo rm -rf` command listing each confirmed path, its size, and its blast radius.

## Step 4: Verify Space Reclaimed

After cleanup completes:
1. Run `df -h /` and confirm target paths are removed or reduced.
2. Report exact **Before → After** free space and total space reclaimed.
3. List any remaining manual actions (restarting an app holding open file descriptors or running a `sudo` command).
