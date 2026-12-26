# Primitive: `computer-use`

Drive native macOS applications—including **Orca itself** (worktrees, agent panes, menus, dialogs), IDEs, and desktop tools—in the background without stealing the user's keyboard or mouse, capturing crisp step screenshots + exact accessibility element coordinates (`hotspots`).

## Tool Priority & Auto-Detection
1. **`orca computer` (`orca-computer-use` skill — Primary):** Load `orca skills get computer-use` before issuing commands. Operates on local app windows in the background via accessibility tree (`list-apps`, `list-windows`, `get-app-state`, `click`, `type-text`, `scroll`, `drag`, `hotkey`, `wait`).
2. **`ardia computer` (macOS Companion):** Available when `ardia` CLI is active alongside browser automation.

## One-Time Permission Check
If a command reports missing Accessibility or Screen Recording access, run `orca computer permissions` and pause for the user to grant access—never attempt to bypass OS permissions.

## Step-Capture Workflow (Screen-Studio Quality)
1. **Locate target window:** `orca computer list-apps --json` → `orca computer list-windows --app "<AppName>" --json` (grab exact window ID & geometry).
2. **Inspect controls before acting:** `orca computer get-app-state --app "<AppName>" --json` to read exact element IDs and bounding boxes (`x, y, w, h`) for `hotspots[]`.
3. **Capture before/after PNGs cleanly:**
   ```bash
   # Shadowless single-window PNG (zero desktop background clutter):
   screencapture -x -o -l <windowID> assets/computer-use/step_01.png
   ```
4. **Execute action in background:** `orca computer click ...` / `type-text ...` / `wait ...`, then capture `step_02.png`.
5. **Write `assets/manifest.json`:** Record each PNG + the exact target button's `hotspots[]` rectangle so `ui_stage` renders buttery `1.5x–2.2x` zooms, Emil Kowalski `ease-in-out` cursor sweeps, and `scale(0.97)` click ripples aligned to `vo_timeline.json`.

## Safety & Hygiene Rules
- **Never hijack focus unnecessarily:** Prefer background `orca computer` commands over `orca open` or foreground keystrokes.
- **Never click destructive actions** (delete repo, force-push, send real emails) during demo recording—use a dedicated demo worktree or sandbox project.
- **Mask private data:** Check every captured PNG before stitching; blur or crop out private chats, API tokens, or unrelated sidebar projects.
