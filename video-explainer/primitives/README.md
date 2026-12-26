# Video Explainer Capture & Visual Primitives

Instead of one rigid capture script, compose any video from orthogonal **primitives**. Every primitive writes normalized assets under `<project>/assets/<primitive>/` and appends entries to one shared `<project>/assets/manifest.json` so every scene module (`scenes/ch_<n>.js`) consumes screenshots, live recordings, terminal runs, and 3D assets identically.

| Primitive | Best For | Primary Tooling | Spec |
|---|---|---|---|
| **`browser`** | Logged-in SaaS, web apps, dashboards, DOM bounds | `ardia` CLI → `orca browser` → Chrome CDP | [browser.md](./browser.md) |
| **`terminal`** | CLI demos, installs, agent runs, git/code diffs | `orca` terminal / clean subshell → crisp HTML terminal | [terminal.md](./terminal.md) |
| **`computer-use`** | Native macOS apps & Orca's own UI in the background | `orca computer` → `ardia computer` | [computer-use.md](./computer-use.md) |
| **`screen-record`** | Continuous `60fps` scrolling, streaming, drag/drop | `screencapture -v -l <win>` / `ffmpeg avfoundation` | [screen-record.md](./screen-record.md) |
| **`media-and-3d`** | Isometric 2.5D/3D diagrams, node/arc graphs, illustrations | `Three.js` / Canvas / `image-generator` / SVGs | [media-and-3d.md](./media-and-3d.md) |

---

## Shared Asset Manifest Contract (`assets/manifest.json`)

Every primitive emits normalized entries matching this schema:

```json
{
  "assets": [
    {
      "id": "orca_worktree_step1",
      "primitive": "computer-use",
      "kind": "image",
      "path": "assets/computer-use/step1.png",
      "width": 2560,
      "height": 1600,
      "hotspots": [
        { "label": "New Worktree", "x": 184, "y": 96, "w": 168, "h": 34 }
      ]
    },
    {
      "id": "dashboard_scroll",
      "primitive": "screen-record",
      "kind": "video",
      "path": "assets/screen-record/dashboard_trim.mp4",
      "width": 1920,
      "height": 1080,
      "fps": 60,
      "duration_s": 4.8
    }
  ]
}
```

**Why this contract works:** Scene workers (`gpt-6.3-astra`) never care *how* an asset was captured—they read `manifest.json`, preload images/videos before resolving `window.__ASSETS_READY`, and drive smooth Screen-Studio zooms (`1.5x–2.2x`), Emil Kowalski `ease-in-out` cursors targeting `hotspots[]`, and click ripples synced to `vo_timeline.json`.
