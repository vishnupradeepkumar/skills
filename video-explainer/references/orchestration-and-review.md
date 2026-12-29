# Divide-and-Conquer Orchestration, Model Routing & 3-Reviewer Gates

After Phase 0 research and Phase 1 VO lock, split production into isolated parallel units so each model works on what it does best, then stitch and pass through three independent reviewer gates.

---

## Live Model Resolution (Never Hardcode Stale IDs)

When Orca is available (`which orca` and `orca status --json` succeeds), resolve live models at the start of the run:
```bash
orca agent installed --json
orca agent models --agent claude --json
orca agent models --agent codex --json
```
Match by family token from `result.models[]`:
- **Creative / Narrative / Editorial / Multimodal Review tier → `claude` (`claude-opus-5-6` or newest `opus`):**
  - Spoken English scriptwriting, hooks, open loops, pacing/inflection markup, "why" pitches & metrics framing.
  - Visual art direction, `design_tokens.json`, beat micro-copy (`3–5` keywords), thumbnail direction.
  - **Reviewer 1 (Voice-to-Captions & Pacing)** and **Reviewer 3 (Visual & Editorial Direction)**.
- **Systems / Deterministic Graphics / Engineering / Regression tier → `codex` (`gpt-6.3-astra` or newest `astra`/default GPT):**
  - Isometric Three.js / WebGL / Canvas / SVG scene modules (`render(ctx, localT, state)`), responsive multi-aspect layouts.
  - Audio pipeline (`sfx_events.json`, sidechain ducking mix), stitch assembly (`scene.html`), FFmpeg render/encoding.
  - **Reviewer 2 (Visual Regression & Technical QA)**.

### Graceful Fallback When Orca Is Unavailable
If `orca status --json` fails or you are running outside Orca:
- Use your host's native parallel subagents (`invoke_subagent`) to execute the exact same parallel DAG and 3-reviewer separation, keeping scene modules in disjoint files (`scenes/ch_1.js`, `scenes/ch_2.js`, ...).
- Never merge two writers into the same file concurrently.

---

## Parallel Task DAG

```text
[Phase 0] Research + Contracts (brief.json, design_tokens.json, storyboard.json)
               │
               ▼
[Phase 1] Script + VO Synthesis + Alignment (claude-opus-5-6 + audio_pipeline.py)
          → Locks: script.md, vo_timeline.json, captions.srt
               │
       ┌───────┼───────────────┬──────────────────┐
       ▼       ▼               ▼                  ▼
  [Scene 1] [Scene 2..N]  [Audio Mix/SFX]   [Thumbnail & Copy Polish]
  (astra)     (astra)         (astra)           (claude-opus-5-6)
       └───────┴───────────────┴──────────────────┘
                               │
                               ▼
[Phase 3 & 4] Stitch (scene.html) → Contact-Sheet Audit → Full Render (out/*.mp4)
                               │
       ┌───────────────────────┼───────────────────────┐
       ▼                       ▼                       ▼
 [Reviewer 1]            [Reviewer 2]            [Reviewer 3]
 Voice-to-Captions     Visual Regression      Visual & Editorial Dir
 (claude-opus-5-6)       (gpt-6.3-astra)        (claude-opus-5-6)
       └───────────────────────┼───────────────────────┘
                               ▼
                     All PASS? → Deliver
                     Any BLOCKER? → Targeted Fix → Re-verify Failing Gate
```

### Worker Brief Contract (Mandatory in Every Dispatched Worker)
Every parallel worker receives a self-contained brief naming:
1. Exact read-only contract paths (`contracts/brief.json`, `contracts/design_tokens.json`, `contracts/storyboard.json`, `contracts/vo_timeline.json`).
2. Exact owned output file(s) (disjoint per worker—no shared edits).
3. Exact `[t0, t1]` time window, mode, visual rules, and verification command to run before reporting done.

When running via Orca orchestration:
- Load `orca skills get orchestration` first.
- Use `--worktree new-child --name <short-name>` for code-writing workers (or disjoint paths on non-git folders) and `--worktree current` for read-only reviewers.
- End your turn after launching parallel workers; do not poll in a loop.

---

## The 3-Reviewer Release Gate Rubrics

Every reviewer writes a structured JSON report into `reviews/<reviewer>.json` (`status: "PASS" | "FAIL"`, `blockers: []`, `warnings: []`, `metrics: {}`).

### Reviewer 1: Voice-to-Captions & Audio Reviewer
**Run tool first:**
```bash
python3 ~/.agents/skills/video-explainer/scripts/review_voice_captions.py \
  --video ./out/master_16x9.mp4 --srt ./out/captions.srt \
  --timeline ./contracts/vo_timeline.json --script ./contracts/script.md \
  --vo-stem ./build/audio/vo_polished.wav \
  [--forbid-terms "term1,term2"] [--whisper] \
  --mode <explainer|launch|hybrid> --out ./reviews/voice_captions.json
```
**Pass Criteria (FAIL on any violation):**
- **Caption Accuracy, Forbidden Terms & Sync:** Zero missing/extra words vs. `--script` (script markup stripped automatically); zero `--forbid-terms` hits in script or SRT; caption cues aligned within `±100ms` of `vo_timeline.json` speech starts; max `2 lines`, `<= 38 chars/line`; no lingering captions across silent transitions (`> 0.35s` past speech end).
- **WPM & Natural Delivery:** Standard beats within `140–160 WPM` (`130–150` launch); dense technical/metric beats within `120–135 WPM`. Conversational phrasing, active voice, no stiff jargon walls.
- **Pause Discipline:** Clause pauses `0.20–0.55s` (target `0.3–0.5s`); major transition / rhetorical-question pauses `0.75–1.30s` (target `0.8–1.2s`).
- **Audio Mix Compliance (enforced as automated blockers):** Integrated loudness in `-16.0` to `-13.0 LUFS`; master peak in `-6.0` to `-1.0 dBTP` (zero clipping); optional `--vo-stem` peak strictly in `-6.0` to `-3.0 dB`; SFX subtle (`-18` to `-24 dB`); bed ducked cleanly (`-28` to `-35 dB` under speech) with zero jarring pumping or dead drop-outs.

### Reviewer 2: Visual Regression & Technical QA Reviewer
**Run tool first:**
```bash
python3 ~/.agents/skills/video-explainer/scripts/review_visual_regression.py \
  --video ./out/master_16x9.mp4 --timeline ./contracts/vo_timeline.json \
  --storyboard ./contracts/storyboard.json \
  --out-dir ./reviews/visual_qa --baseline ./reviews/baseline_frames
```
**Pass Criteria (FAIL on any violation):**
- **Stream Parity:** Exact target resolution (`1920x1080`, etc.), exact FPS (`24`/`30`/`60`), video vs. audio duration drift `<= 0.05s`, valid H.264 `yuv420p` + AAC audio.
- **Zero Frame Defects:** Zero unintended all-black, all-white, or WebGL-failed blank frames; zero frozen segments longer than `2.2s` during active speech (enforcing visual-verbal sync within `1.5–2.0s`).
- **Pattern Interrupts:** Measurable visual layout/polarity/framing change every `<= 25s` (`explainer`) or `<= 5s` (`launch`).
- **Regression Diff (on re-renders):** Compare beat keyframes against `./reviews/baseline_frames`—confirm intended fixes changed only target beats without breaking previously approved chapters.
- **Artifacts Generated for Reviewer 3:** Tiled contact sheet (`reviews/visual_qa/contact_sheet.jpg`) covering every beat plus `1:1` full-res text/caption crops (`reviews/visual_qa/crop_*.png`).

### Reviewer 3: Visual & Editorial Direction Reviewer
**Inputs:** Inspect `reviews/visual_qa/contact_sheet.jpg`, `reviews/visual_qa/crop_*.png`, and `out/thumbnail.png` directly with image reading, cross-checked against `contracts/design_tokens.json`, `contracts/brief.json`, and [references/ui-taste-and-motion.md](./ui-taste-and-motion.md) (Emil Kowalski UI craft & taste bar).
**Pass Criteria (FAIL on any BLOCKER):**
- **Cognitive Load & Negative Space:** Each beat displays `<= 3–5` keywords (outside UI/captions) with roughly `30–40%` breathing room—zero cluttered slides or text walls.
- **UI Craft, Taste & Choreography:** Check `tabular-nums` on numbers, `-0.02em` tight display tracking, eased gradients (no harsh edge bands), layered soft shadows + hairline borders (not heavy boxes), snappy `ease-out` / `ease-in-out` curves (never `ease-in` or `scale(0)`), and clear Lead/Support/Static motion discipline (no double container+child entrance).
- **Hierarchy & Legibility:** Active focal point pops immediately; background context is dimmed/blurred; text and zoomed UI details are crisp and readable at mobile size; captions never overlap key visuals or graphics.
- **Isometric & Art Direction Consistency:** Uniform `30°` / orthographic angle, consistent light direction, stroke weights, and locked palette across every chapter stitched from parallel workers.
- **Story, Metrics & CTA Punch:** Hook grabs attention in the opening window; metrics finale is clear, credible, and tied to a strong "why it matters" pitch; CTA is singular and unmistakable; thumbnail communicates value before play is pressed.

---

## Mandatory Before/After Execution Telemetry

Record timing and token usage around every run using [scripts/run_telemetry.py](../scripts/run_telemetry.py):

1. **Before Phase 0:** Run `run_telemetry.py start --file ./reviews/telemetry.json --title "<Title>" --mode <mode>` (pass `--before-input-tokens` / `--before-output-tokens` / `--before-cached-tokens` if the host exposes pre-run session totals).
2. **Per Phase & Worker:** Wrap phases with `phase-start` / `phase-end` and log every parallel worker or reviewer with `record-worker --orca-dispatch <dispatch_id>` (auto-extracts duration/tokens/cost from `orca orchestration worker-show --json --full`, falling back to `dispatch-show` and `(completed_at - dispatched_at)` ISO timestamp math whenever explicit duration fields are absent, or accepts explicit flags).
3. **After Phase 5:** Run `run_telemetry.py finish --file ./reviews/telemetry.json --md ./reviews/telemetry_report.md --video ./out/master_16x9.mp4`.
4. **Honesty Rule:** Never estimate or fabricate token numbers. If a worker/host does not expose token counts, leave them `null` so the report prints `unreported` alongside exact measured wall-clock durations and parallel time saved.
5. **Final Delivery:** Include the **Before vs. After Summary** table (UTC timestamps, wall-clock duration, input/output/cached/total tokens, worker compute time saved via parallelism, and totals by model) in the final user report.
