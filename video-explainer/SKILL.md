---
name: video-explainer
description: >-
  Create broadcast-grade explainer and product launch videos (1080p/4K MP4 with
  synced natural English voiceover, burned-in/SRT captions, isometric 2.5D/3D
  and zoomed-UI motion graphics, SFX, ducked music bed, closing metrics/why
  pitch, and thumbnail). Uses a voiceover-first, divide-and-conquer multi-agent
  pipeline routed by model strength (Claude Opus 5.6 for script/story/art
  direction; GPT-6.3-Astra for deterministic WebGL/Canvas rendering & FFmpeg
  engineering) and gated by 3 specialized reviewers (Voice-to-Captions, Visual
  Regression, and Visual Direction). Use whenever asked to create an explainer
  video, product launch video, technical demo video, storyboard-to-video
  production, or isometric motion explainer.
---

# Video Explainer Studio (`video-explainer`)

Produce tight, studio-grade **explainer** and **product launch** videos from a topic, repo, product URL, or brief using deterministic browser rendering (`Three.js` / WebGL / SVG / Canvas → headless Chrome CDP → `FFmpeg`), realistic natural-English voiceover, and parallel multi-agent execution.

Load only the reference files needed for the active phase:
- Mode specs, pacing, metrics & closing pitches → [references/production-modes.md](./references/production-modes.md)
- Natural English speaking style, script markup & TTS adapter → [references/voice-and-script.md](./references/voice-and-script.md)
- Isometric & 5+1 visual modes, cognitive load & art direction → [references/visual-isometric-grammar.md](./references/visual-isometric-grammar.md)
- AI UI craft, Emil Kowalski design taste & motion choreography → [references/ui-taste-and-motion.md](./references/ui-taste-and-motion.md)
- Divide-and-conquer DAG, live Orca model routing & 3 reviewer rubrics → [references/orchestration-and-review.md](./references/orchestration-and-review.md)
- Shared JSON contract schemas → [references/contracts-schema.md](./references/contracts-schema.md)
- Composable capture & visual primitives (`browser`, `terminal`, `computer-use`, `screen-record`, `media-and-3d`) → [primitives/README.md](./primitives/README.md)

---

## Core Non-Negotiables

1. **Lock the mode before writing a word:** Pick `explainer` (60–180s+, 3–5 chapters, progressive disclosure), `launch` (45–90s, 3–5s scroll-stop hook, 2–4s cuts, real product UI), or `hybrid` (launch hook → isometric mechanics → metrics/"why" pitch → CTA).
2. **Voiceover-first timing:** Never guess animation timestamps. Generate or ingest VO first, run forced alignment / silence detection to produce `vo_timeline.json`, and drive every visual beat (state change within `1.5–2.0s` of every new sentence or key noun) and caption from measured timestamps.
3. **Cognitive load ceiling:** Max **3–5 keywords** on screen per beat, **30–40% negative space**, high contrast on the active focal element with dimmed/blurred inactive context, locked palette (`1 primary`, `1 accent`, `2–3 neutrals`), uniform line weight and lighting across every worker.
4. **Broadcast audio targets:** VO sits at **-6 dB to -3 dB peak** with presence EQ; tactile SFX (whooshes, clicks, pops, risers) at **-18 dB to -24 dB**; non-lyrical ambient/rhythmic bed sidechain-ducked to **-28 dB to -35 dB** under speech.
5. **Metrics & "Why" Finale:** Every video closes with concrete proof metrics, a crisp "why this matters" pitch, a 1-sentence core takeaway, and one unmistakable CTA.
6. **Three-Reviewer Release Gate:** No video ships until **Voice-to-Captions**, **Visual Regression**, and **Visual Direction** reviewers all pass.
7. **Before/After Execution Telemetry:** Always capture a **before** snapshot (`scripts/run_telemetry.py start`) before Phase 0 and an **after** snapshot (`scripts/run_telemetry.py finish`) after Phase 5, and include the Before/After **time duration** and **token stats** table (wall-clock, per-phase, per-worker, and per-model; never invent missing counters—report `unreported` if a runtime does not expose tokens) in the final delivery report.

---

## 6-Phase Divide-and-Conquer Pipeline

### Phase 0 — Research, Capture Primitives & Creative Contract
First, start the **before-execution telemetry baseline** (wall-clock + initial token counters if available):
```bash
python3 ~/.agents/skills/video-explainer/scripts/run_telemetry.py start \
  --file ./reviews/telemetry.json --title "<Title>" --mode <explainer|launch|hybrid>
```
Then research the subject (codebase, product, docs, proof metrics), capture real product assets using only the needed composable primitives in [primitives/README.md](./primitives/README.md) (`browser` via `ardia` CLI / `orca browser`, `terminal`, `computer-use` via `orca computer`, `screen-record` via `screencapture`/`ffmpeg`, `media-and-3d`) into `assets/manifest.json`, and lock three shared contract files in `<project>/contracts/` before fanning out (see [references/contracts-schema.md](./references/contracts-schema.md)):
- `brief.json` — mode (`explainer` | `launch` | `hybrid`), audience, core thesis (under 30s), proof metrics, "why" pitch, single CTA, target deliverables (`16:9` master + thumbnail + `.srt` always; add `9:16`, `1:1`/`4:5`, and burned-in silent-autoplay captions for `launch`/`hybrid` or when requested).
- `design_tokens.json` — locked palette (`primary`, `accent`, `neutrals[2..3]`, `bg_light`, `bg_dark`), font stack, stroke width, isometric camera angle (`30°` / `35.264°` true ortho), safe margins per aspect ratio.
- `storyboard.json` — ordered chapters (3–5 mental buckets), story beats, visual mode per beat (`isometric` | `ui_stage` | `node_arc` | `kinetic_type` | `split_compare` | `metrics_cta` | `character`), pattern-interrupt cadence, and open loops.

### Phase 1 — Spoken Script, Story Beats & Voiceover Lock
**Lead model: `claude-opus-5-6`** (resolved live via Orca; see [references/orchestration-and-review.md](./references/orchestration-and-review.md)).
1. Draft `script.md` using the Good English Speaker rules and Spoken Script Markup in [references/voice-and-script.md](./references/voice-and-script.md):
   - Short conversational sentences (`10–15 words` avg), active voice, natural contractions, plain everyday words over stiff jargon.
   - Explicit pace zones (`140–160 WPM` standard; `120–135 WPM` for dense/technical definitions; `130–150 WPM` in launch mode), explicit pauses (`[0.3s–0.5s]` clause breaks, `[0.8s–1.2s]` after rhetorical questions or conceptual shifts), `*emphasis*` markers, and inflection cues (`↗` curiosity, `↘` authority/conclusion).
2. Generate VO through the configured TTS adapter (ElevenLabs / OpenAI / Gemini TTS when keyed, Kokoro / Edge-TTS local fallback, or user-supplied VO).
3. Polish VO and extract exact timing with [scripts/audio_pipeline.py](./scripts/audio_pipeline.py):
   ```bash
   python3 ~/.agents/skills/video-explainer/scripts/audio_pipeline.py \
     --vo raw_vo.wav --out ./build/audio --analyze --timeline ./contracts/vo_timeline.json
   ```
4. Align `storyboard.json` beats and English captions (`captions.srt`) to `vo_timeline.json` so every cut, highlight, and noun pop lands within `±0.05s` of the spoken word.

### Phase 2 — Parallel Fan-Out (Divide & Conquer)
Once `contracts/` (`design_tokens.json`, `storyboard.json`, `vo_timeline.json`) are frozen, dispatch independent workers in parallel (Orca workers across isolated worktrees when Orca is available; native subagents otherwise):

| Track | Primary Model Strength | Deliverable |
|---|---|---|
| **Scene Modules (1 worker per chapter/act)** | `gpt-6.3-astra` (WebGL/Three.js isometric math, SVG/Canvas choreography, Emil Kowalski UI easing/taste, deterministic `renderAtTime(t)`) | `scenes/ch_<n>.js` implementing `render(ctx, localT, state)` strictly within its `[t0, t1]` slice, `design_tokens.json`, and `ui-taste-and-motion.md` |
| **Editorial Copy & Micro-Layout Pass** | `claude-opus-5-6` (visual storytelling, 3–5 keyword punch, hook/metrics/CTA framing, caption line breaks) | Beat copy polish, thumbnail composition, burned-in caption styling |
| **Audio Mix & Sound Design** | `gpt-6.3-astra` (`audio_pipeline.py` SFX cue list + ducked bed mix) | `build/audio/master_mix.wav` + `sfx_events.json` |
| **Thumbnail & Multi-Aspect Layout** | `claude-opus-5-6` + `gpt-6.3-astra` | High-contrast uncluttered `thumbnail.png` + responsive layout rules for `9:16` / `1:1` when in Launch/Hybrid mode |

### Phase 3 — Stitch & Fast Pre-Render Audit
1. Assemble `scene.html` importing `design_tokens.json`, `vo_timeline.json`, `captions.srt`, and all `scenes/ch_<n>.js` behind a single deterministic `window.renderAtTime(t)` entry point (`window.__ASSETS_READY` resolves when fonts/textures/images finish loading).
   - **`?thumb=1` contract:** `scene.html` MUST read `new URLSearchParams(location.search).get("thumb") === "1"` and hide the top video progress bar and any canvas-drawn captions when active (`render_cdp.mjs --thumb <t>` appends `?thumb=1` automatically).
   - **Uniform 1:1 crop & no fake notches:** Frame helpers (`drawDesktopFrame`, `drawPhoneFrame`, `crop`) MUST preserve source-to-destination aspect ratio (`sh = Math.round(dh * sw / dw)` or cover-crop), emit `console.error` if `Math.abs((sw / sh) / (dw / dh) - 1) > 0.03`, and NEVER paint fake notches / Dynamic Islands over real captured mobile UI headers.
2. Run an instant multi-beat **contact-sheet audit + caption-safe band gate** (~3s) before full rendering using [scripts/render_cdp.mjs](./scripts/render_cdp.mjs):
   ```bash
   node ~/.agents/skills/video-explainer/scripts/render_cdp.mjs \
     --html ./scene.html --audit 1.5,8.0,16.0,25.0,35.0,45.0,55.0,62.0 \
     --check-safe-y 854 --out ./build/audit_sheet.jpg
   ```
   `render_cdp.mjs` fails fast on any `console.error` / `pageerror` or non-backdrop foreground pixels colliding with the caption band (`y >= 854` at 1080p).
3. Visually inspect `audit_sheet.jpg` for clipping, isometric camera seams, contrast, or overflow; fix before burning full render time.

### Phase 4 — Full Deterministic Render & Adaptive Exports
1. Render the master `16:9` (`1920x1080`, `30fps` motion graphics or `60fps` UI walkthrough; `3840x2160` if requested) using the exact integer-second duration printed by `audio_pipeline.py --mix` (which pads tail silence to an exact integer second by default for `0.000s` A/V drift; pass `--no-polish-vo` if mixing an already-polished VO stem):
   ```bash
   node ~/.agents/skills/video-explainer/scripts/render_cdp.mjs \
     --html ./scene.html --audio ./build/audio/master_mix.wav \
     --duration <exact_sec> --fps <30|60> --width 1920 --height 1080 \
     --out ./out/master_16x9.mp4
   ```
2. Render high-contrast `out/thumbnail.png` with `--thumb <t_sec>` (`render_cdp.mjs` automatically loads `scene.html?thumb=1` so the progress bar and captions are omitted).
3. **1:1 Full-Res Patch Inspection Rule:** Before launching any full 1080p MP4 re-render after fixing a visual blocker, render a full-res `--thumb <t>` (plus zoomed crop if near a border/scrim) for every edited timestamp and inspect it directly with an image reader.
4. For **Launch / Hybrid** modes (or on request), also render:
   - Burned-in silent-autoplay caption version (`out/master_16x9_captioned.mp4`) and platform aspect ratios (`9:16` `1080x1920`, `1:1` `1080x1080` or `4:5` `1080x1350`) using responsive scene layouts (re-framed, never naive center-cropped text).

### Phase 5 — Three-Reviewer Parallel Release Gate
Launch all three reviewers in parallel against `./out/` (use cross-model review: a different model family than the primary author wherever possible; see full rubrics in [references/orchestration-and-review.md](./references/orchestration-and-review.md)):

1. **Voice-to-Captions & Audio Reviewer** (`claude-opus-5-6` + `scripts/review_voice_captions.py`):
   - Verifies `.srt` & burned-in English captions against audio/transcript (`±100ms` sync, zero typos/missing words, clean line breaks).
   - Verifies WPM bands (`140–160` / `120–135`), intentional pauses (`0.3–0.5s` / `0.8–1.2s`), natural cadence, and mix levels (VO `-6/-3dB` peak, SFX `-18/-24dB`, bed `-28/-35dB`, zero clipping).
2. **Visual Regression Reviewer** (`gpt-6.3-astra` + `scripts/review_visual_regression.py`):
   - Runs `ffprobe` for exact resolution, FPS, A/V duration parity (`<= 0.05s` drift), black/blank/frozen frame detection, state-change cadence (beat change every `<= 2.0s` / pattern interrupt every `15–25s`), and pixel-diff regression check against baseline keyframes on re-renders.
   - Generates a final tiled contact sheet + 1:1 text-legibility crops.
3. **Visual & Editorial Direction Reviewer** (`claude-opus-5-6` inspecting the contact sheet, 1:1 crops, and thumbnail against [references/ui-taste-and-motion.md](./references/ui-taste-and-motion.md)):
   - Grades visual hierarchy, `30–40%` negative space, `<= 3–5` keywords/beat, Emil Kowalski UI craft & taste (tabular-nums, tight display tracking, soft shadows/eased gradients, no `scale(0)` or sluggish `ease-in`, Lead/Support/Static choreography), isometric legibility on mobile, palette/line-weight consistency, hook stop-power, metrics clarity, "why" pitch persuasion, and CTA clarity.

If any reviewer flags a `BLOCKER`, route the targeted fix to the owning worker, re-render only what changed, and re-run the failing reviewer(s) until all three return `PASS`.

Once all three reviewers pass, record the **after-execution telemetry** and include the generated Before/After duration & token summary table in your final reply:
```bash
python3 ~/.agents/skills/video-explainer/scripts/run_telemetry.py finish \
  --file ./reviews/telemetry.json --md ./reviews/telemetry_report.md \
  --video ./out/master_16x9.mp4
```

---

## Bundled Scripts (Zero-Dependency on macOS/Linux)
All scripts run on Node 22+/26+ and Python 3 + `ffmpeg`/`ffprobe` + Chrome (no `npm install` or `puppeteer` required):
- [scripts/render_cdp.mjs](./scripts/render_cdp.mjs) — Local HTTP server + Chrome DevTools Protocol WebGL/Canvas capture → `FFmpeg` (supports `--audit`, `--thumb` with automatic `?thumb=1`, `--check-safe-y`, console/pageerror fail-fast, custom `--width`/`--height`/`--fps`, and `--burn-srt`).
- [scripts/audio_pipeline.py](./scripts/audio_pipeline.py) — VO EQ/compression/loudnorm (or `--no-polish-vo`), `silencedetect` pause & WPM timeline builder, procedural tactile SFX + sidechain-ducked ambient bed mixer with exact integer-second / `--pad-to-fps` alignment, and loudness/peak verification.
- [scripts/review_voice_captions.py](./scripts/review_voice_captions.py) — Automated Voice-to-Captions & Audio QA checker (SRT validation, `--script` parity diff, `--forbid-terms` scan, WPM/pause compliance, broadcast loudness/peak & `--vo-stem` blockers, optional Whisper check).
- [scripts/review_visual_regression.py](./scripts/review_visual_regression.py) — Automated Visual Regression QA checker (A/V parity, black/frozen frames, motion cadence, contact sheet + 1:1 crops, baseline keyframe diff).
- [scripts/run_telemetry.py](./scripts/run_telemetry.py) — Before/After wall-clock duration and token-usage tracker across phases, Orca workers (`--orca-dispatch` with `completed_at - dispatched_at` fallback), and models; emits `reviews/telemetry.json` and `reviews/telemetry_report.md`.
