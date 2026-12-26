# Visual & Isometric Motion Grammar

Every visual frame must obey four hard laws:
1. **Visual-Verbal Sync:** Every new sentence or key noun triggers a visible state change within **1.5–2.0 seconds** (pop, highlight, camera move, layer reveal, or cut).
2. **Cognitive Load Control:** Maximum **3–5 keywords** on screen per beat (excluding real UI screenshots & the caption strip). Maintain **30–40% negative space** around the focal subject.
3. **Visual Hierarchy:** High contrast (color, scale, elevation, or motion) on the **one active focal element**; dim (`opacity 0.25–0.40`) or softly blur (`backdrop-filter / blur`) inactive background context.
4. **Consistent Art Direction:** Every parallel worker reads `contracts/design_tokens.json`—locked `1 primary`, `1 accent`, `2–3 neutrals`, one display + body/mono font stack, and uniform stroke weight / light direction.

---

## The 5+1 Visual Modes (For Pattern Interrupts)

Shift mode, background polarity (light ↔ dark), or camera framing every **15–25s** in `explainer` mode and every **2–4s** in `launch` mode to reset viewer attention.

### Mode 1: Isometric 2.5D/3D Systems (`isometric`) — Signature Explainer Mode
Best for architectures, pipelines, queues, data flows, layered stacks, containers, and abstract spatial metaphors.
- **Projection:** True orthographic isometric camera in `Three.js` (`OrthographicCamera` at azimuth `45°`, elevation `35.264°` = `atan(1/sqrt(2))`) OR crisp `30°` vector isometric Canvas/SVG (`cos 30° = 0.866`, `sin 30° = 0.5`).
- **Lighting & Shading:** Lock 3-face shading (top face brightest neutral/tint, left face `-10%` luminance, right face `-22%` luminance) plus soft ground contact shadow so every block floats cleanly with tactile depth.
- **Motion Vocabulary:**
  - **Exploded layers:** Vertically separate stacked plates along $+Y$ to reveal inner mechanics.
  - **Flowing packets:** Crisp glowing pills/beads traveling along isometric grid paths or Bezier splines on spoken verbs.
  - **Spotlight isolation:** Raise the active module `+18px` along $Y$ with primary/accent rim glow while dimming sibling modules to `35%` opacity.
  - **Zero clutter:** Keep each isometric block labeled with `1–2` words max on a clean horizontal callout badge projected via `Vector3.project(camera)` (exact `0.0px` drift).

### Mode 2: Zoomed UI & Product Showcase (`ui_stage`) — Signature Launch Mode
Best for "Show, don't just tell" product demos, CLI/terminal diffs, dashboards, and web apps. Follow [references/ui-taste-and-motion.md](./ui-taste-and-motion.md) (Emil Kowalski design engineering) on every AI-generated or recreated UI beat:
- **Framing:** Never show a tiny full-screen webpage at 100% zoom. Zoom in `1.4x–2.2x` onto the exact active component inside a clean rounded device/window frame with soft layered elevation shadows + translucent hairline border and eased-gradient shallow-DOF edge vignette so actions stay legible on mobile screens.
- **Eye Guidance & Physicality:** Animated vector cursor moving on strong `ease-in-out` (`cubic-bezier(0.77, 0, 0.175, 1)`) paths, tactile button press depression (`scale(0.97)` over `140ms ease-out`) + click ripple synced with a `-20 dB` UI click SFX, origin-aware popovers (`scale(0.94 -> 1.0)` + subtle `blur(2px -> 0)`), and `tabular-nums` on every live number.
- **Real Assets First:** Prefer real captured screenshots/DOM snapshots/code diffs from the user's product rather than generic placeholder wireframes.

### Mode 3: Connected Node / Arc & Orbital Diagrams (`node_arc`)
Best for ecosystem wiring, integrations, workflows, and "putting the pieces together."
- **Grid-to-Wired Reveal:** Show a clean row/grid of uniform icon tiles (`4–6` max) on a high-contrast dark or light canvas, then draw animated glowing curved Bezier connector arcs linking them on the exact spoken verb (`"when you wire these tools together"`).
- **Hub-and-Spoke Orbit:** Central core icon surrounded by clean concentric dashed rings and orbiting tool nodes that pulse as each capability is named.

### Mode 4: Kinetic Typography & Stat Callouts (`kinetic_type`)
Best for scroll-stop hooks, rhetorical questions, transitions, and massive punchline stats (`90%`, `10x`, `$4M`).
- **Word-by-Word Beat Pop:** Appear `3–5` keywords max synced to exact word timestamps in `vo_timeline.json`; invert key nouns/numbers into high-contrast accent pills.
- **Scale & Whitespace:** Headline typography `>= 64px` (climax numbers `140–220px`) on `1080p`, centered with generous `35%+` negative space.

### Mode 5: Before / After & Split Comparison (`split_compare`)
Best for problem-solution arcs, status-quo frustration vs. improved workflow, and benchmark contrast.
- **Clean Asymmetric Split:** Left = muted/desaturated status quo (cluttered, slow, red/gray accent); Right = crisp, illuminated solution (fast, primary/accent highlight). Animate a sweeping divider or morph transition when the script pivots (`"Instead..."`).

### Mode 6: Metrics Finale & CTA Card (`metrics_cta`) — Mandatory Closing Mode
- **Animated Proof Counters:** 1–3 large metric cards counting up smoothly (`easeOutExpo`) with concise labels (`3–4 words` each) and optional thin comparison bars.
- **"Why" One-Liner + CTA:** Single bold takeaway line above one clean pill CTA (`URL / command / action`). Hold cleanly for `2.5–3.5s` at the tail.

### Optional Mode 7: Expressive Presenter / Character Silhouette (`character`)
Use only when a human story beat or persona reaction adds clarity:
- **Readable Silhouette:** Simple geometric/editorial flat-shaded character with unmistakable pose emotion (confusion, realization, confidence) readable even with audio muted.
- **Micro-Animations:** Subtle continuous idle loops (blink every `3.2–4.8s`, gentle `1.5%` breathing chest scale, natural hand gestures on stressed words) so the character never looks frozen.
- **Eye-Line:** Direct camera gaze for hooks & conclusions; angled `30°` toward the adjacent isometric diagram when explaining mechanics.

---

## Burned-In Captions & Safe Zones

- **Style:** High-contrast clean sans-serif (`>= 40px` at `1080p`, bold weight, dark translucent pill `rgba(10,12,16,0.78)` or crisp stroke shadow), max **2 lines**, **<= 38 chars/line**, active spoken word highlighted in `design_tokens.accent`.
- **Position:** Centered in the lower safe band:
  - `16:9`: `bottom: 6%–10%` (`y ≈ 920–1010px` on `1080p`).
  - `9:16` (Reels/Shorts/TikTok): `bottom: 18%–24%` (clear of native UI buttons/caption overlay), keep main visuals in middle `14%–74%` vertical safe band.
  - `1:1` / `4:5`: `bottom: 8%–12%`.
- **Never Overlap Focal Content:** Scene layouts must reserve the caption safe band as clean space—verified automatically by Reviewer 2 & Reviewer 3.

---

## Anti-Slop WebGL & Browser Capture Rules

1. **Deterministic Time Only:** Never use `Date.now()`, `performance.now()`, `requestAnimationFrame`, or `Math.random()` inside render loops. Every pixel at time `t` must be a pure function of `window.renderAtTime(t)` with seeded PRNGs.
2. **Serve via Local HTTP (`127.0.0.1`):** Handled automatically by `scripts/render_cdp.mjs` so local images/SVGs never taint `<canvas>` or break WebGL `texImage2D`.
3. **Power-of-Two WebGL Textures:** Any mipmapped WebGL texture must be POT (`512`, `1024`, `2048`) or set `generateMipmaps = false` with `LinearFilter` and `ClampToEdgeWrapping` to avoid black frames.
4. **Font & Asset Barrier:** Set `window.__ASSETS_READY = document.fonts.ready.then(...)` so Frame 0 never renders with fallback system fonts or unloaded images.
5. **No Decorative Clutter:** Ban fake sci-fi HUD corners, gratuitous lens flares, spinning wireframe globes, or bullet-list slides. Every element on screen must earn its place from a spoken noun or verb.
