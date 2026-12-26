# Primitive: `browser`

Capture real web apps, SaaS dashboards, documentation, and authenticated browser workflows as high-res PNG keyframes + exact DOM element bounding boxes (`hotspots`).

## Tool Priority & Auto-Detection

Probe in order and use the first available backend:

```bash
command -v ardia || true   # 1. Ardia CLI (preferred: live logins, clean chrome, uBlock Origin)
command -v orca  || true   # 2. Orca embedded browser (`orca browser` via orca-cli)
                           # 3. Headless Chrome CDP (fallback for public/local dev servers)
```

### 1. Primary: `ardia` CLI (`ardia.dev`)
Best whenever the demo needs **real authenticated sessions**, cookies, clean Arc-style chrome, or split-view layouts.
- **One-time enablement (if `ardia` is not on PATH yet):** Open Ardia → **Settings › Plugins** → install & toggle on **Command Line** (links `~/.local/bin/ardia`; optional `ardia skills install --auto`).
- **Core commands:**
  - `ardia tabs` — inspect open spaces, tabs, and windows.
  - `ardia browse screenshot --full --out assets/browser/step1.png` — capture crisp viewport/full-page PNGs.
  - `ardia browse script --close -e "..."` — navigate, click, fill forms, and query `el.getBoundingClientRect()` to record exact `hotspots[]` coordinates into `assets/manifest.json`.
  - `ardia call windows --json` / `ardia methods` — script split views, clean window sizes (`1440x900` or `1920x1080` at 2x Retina), and zero-clutter workspaces.

### 2. Fallback A: `orca browser` (`orca-cli`)
Use when demonstrating a local dev server (`localhost:*`) or public page inside Orca without needing external browser logins. Load `orca skills get orca-cli` first for exact browser commands.

### 3. Fallback B: Local Headless Chrome CDP
Use for deterministic static/local web builds when no authenticated session is required.

## Capture Hygiene Rules
- **Lock viewport aspect & DPR:** Capture at `1440x900` or `1920x1080` (`deviceScaleFactor: 2` when possible) so zoomed `1.6x–2.2x` `ui_stage` beats stay razor-sharp on mobile and 4K.
- **Scrub secrets & clutter:** Hide personal bookmarks, notification badges, API keys, or unrelated emails before capturing.
- **Record `hotspots[]` on every interactive step:** Exporting `{ label, x, y, w, h }` lets `ui_stage` glide a synthetic vector cursor straight to the button, depress it (`scale(0.97)`), and zoom in smoothly—no shaky live mouse paths.
