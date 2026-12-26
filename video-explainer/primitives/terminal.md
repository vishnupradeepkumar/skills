# Primitive: `terminal`

Capture real CLI workflows, build outputs, agent runs, and code/git diffs cleanly—without ugly low-DPI screen grabs, leaked personal shell prompts, or dead waiting gaps.

## Tool Priority
1. **`orca` managed terminal (`orca-cli`):** When demonstrating an Orca worktree, spawned agent, or long-running dev server (load `orca skills get orca-cli` first).
2. **Clean isolated subshell (`env -i` / sanitized `PS1`):** For fast deterministic CLI demos (`git diff`, `npm`, `python`, `curl`, `orca status`), run the real command, capture exact stdout/stderr + step timing JSON, and verify real exit codes.

## Preferred Output: Structured Terminal Trace (`kind: "terminal_trace"`)
Instead of recording a blurry terminal window, save the verified real output as JSON in `assets/terminal/<id>.json` and render it natively inside `scene.html` using `design_tokens.json` (`typography.mono`, crisp `2x` Retina font rendering, syntax-highlighted diffs, Emil Kowalski `tabular-nums` for timing/progress):

```json
{
  "id": "cli_install",
  "primitive": "terminal",
  "kind": "terminal_trace",
  "cwd": "~/app",
  "steps": [
    { "cmd": "orca orchestration task-list --ready", "type_dur_s": 0.65, "lines": [
      { "text": "TASK-01  ready  Build isometric scene", "tone": "accent" },
      { "text": "TASK-02  ready  Mix broadcast audio", "tone": "ok" }
    ]}
  ]
}
```

## Capture Hygiene Rules
- **Real output only:** Run the actual command first; never fabricate output or fake passing test logs.
- **Sanitize paths & secrets:** Strip `/Users/<name>/`, tokens, emails, and noisy shell startup banners; replace with clean `~/project` prompt.
- **Trim dead wait time:** Compress 12-second package downloads into a snappy `0.8s` progress sweep synced to the spoken beat (`vo_timeline.json`).
- **Legibility floor:** Render terminal text at `>= 24–28px` (on `1080p`) with `<= 65` columns per focused line so code/diffs remain readable on phones.
