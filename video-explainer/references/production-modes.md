# Production Modes, Narrative Structure & Distribution Specs

Lock exactly one mode in `contracts/brief.json` before drafting the script or scenes.

---

## Mode Matrix

| Dimension | `explainer` (Deep Explainer) | `launch` (Product Launch) | `hybrid` (Technical Launch / Pitch) |
|---|---|---|---|
| **Runtime** | `60–180s+` (modular chapters) | `45–90s` (tight completion arc) | `60–110s` |
| **Hook Window** | `0:00–0:15` (pattern interrupt, relatable problem, or bold promise) | `0:00–0:05` (scroll-stop visual, surprising stat, or immediate pain point) | `0:00–0:08` (scroll-stop hook + thesis by `0:20`) |
| **Core Thesis / Value Prop** | Clear, jargon-free "what & why" within first **30s** | What the product is & why it matters within first **15s** | Clear value prop by **15–20s** |
| **Narrative Arc** | 3–5 modular chapters ("mental buckets"), Simple → Complex progressive disclosure, open loops before transitions | Problem-Solution arc, single core message, outcome-driven (life/workflow improved, not feature dump), escalating momentum | Problem hook → Isometric mechanics (2–3 buckets) → Real UI proof → Metrics & "Why" pitch |
| **Narration WPM** | `140–160 WPM` standard; `120–135 WPM` for dense/technical definitions | `130–150 WPM` crisp, confident, energetic | `140–155 WPM` narrative; `125–135 WPM` on dense architecture/metrics |
| **Visual Cut / Change Cadence** | Visual state change within `1.5–2.0s` of every new sentence/key noun; major **pattern interrupt every 15–25s** | Hard cut or framing shift every **2–4s**; vary shot types (UI motion, isometric, kinetic type, live clips) | State change every `1.5–2.5s`; mode switch every `10–18s` |
| **Primary Visual Mix** | Isometric metaphors, node/arc diagrams, split comparisons, minimal character beats | Zoomed-in high-contrast real UI/product showcase, cursor highlights, kinetic callouts | Isometric architecture + zoomed real UI + bold metric proof cards |
| **Frame Rate** | `24fps` or `30fps` (motion graphics / character) | `60fps` for UI/screen-capture walkthroughs; `30fps` for pure motion graphics | `30fps` default (`60fps` if fast UI cursor sweeps dominate) |
| **Captions & Silent Autoplay** | Clean `.srt` always; optional burned-in captions | **Mandatory** bold burned-in captions + kinetic keywords designed for muted feeds | **Mandatory** burned-in captions + `.srt` |
| **Default Deliverables** | `16:9` (`1920x1080` or `4K`) + `thumbnail.png` + `captions.srt` | `16:9` + `9:16` (`1080x1920`) + `1:1` (`1080x1080`) or `4:5` (`1080x1350`) + `thumbnail.png` + burned-in & clean versions + `.srt` | Same adaptive omni-channel bundle as `launch` |

---

## Narrative & Storyboard Architecture

### 1. Hook & Open Loops
- **Pattern Interrupt:** Open mid-tension—never with a slow logo fade or "Welcome back, in this video we will discuss...".
- **Core Thesis:** State the "what" and "why" in plain English before diving into mechanics.
- **Open Loops:** Before crossing from Chapter $N$ to Chapter $N+1$, plant a brief curiosity hook ("And that works fine—until traffic spikes 10x.", or a subtle `"Later in the video"` preview pill showing the final outcome).

### 2. Modular Chapters & Progressive Disclosure
Break the body into **3–5 distinct mental buckets** moving strictly **Simple → Complex**:
1. **Intuitive Analogy / Status Quo Pain** (what everyone already knows or hates)
2. **Core Mechanism** (the isometric/spatial mental model—how the pieces wire together)
3. **Concrete Proof in Action** (real UI, real trace, real before/after workflow outcome)
4. **Edge Case / Scale / Why Existing Approaches Fail** (optional 4th bucket in deep explainers)

### 3. Metrics Finale & "Why It Matters" Pitch (Mandatory Closing Act)
Every video ends with an outcome-driven proof beat before the CTA—never fade out weakly:
- **Concrete Metrics Card:** 1–3 verifiable numbers (latency drop, hours saved, cost reduction, accuracy gain, throughput). Never invent metrics; if real numbers are absent, mark them `[METRIC_NEEDED]` and ask or source from the repo/benchmarks.
- **Strong "Why" Pitch:** Connect the numbers to human/business impact ("So your team ships in hours instead of waiting on a week-long review queue.").
- **One-Sentence Recap:** Compress the entire video's thesis into one quotable closing sentence.
- **Single Unmistakable CTA:** One action only (`"Try it free at ..."`, `"Run npx ..."`, `"Join the waitlist"`). Never stack 3 competing CTAs.

---

## Thumbnail & Distribution Rules

- **Strong Thumbnail (`thumbnail.png`, 16:9):** High contrast, uncluttered focal visual (isometric hero object or dramatic before/after stat), **<= 3–4 words** of massive readable text, zero tiny UI screenshots, communicates the value proposition before play is pressed.
- **Responsive Re-Framing (Not Dumb Cropping):** When exporting `9:16` (`1080x1920`) or `1:1` (`1080x1080`) / `4:5` (`1080x1350`), pass `--width`/`--height` to `render_cdp.mjs` so `scene.html` reflows camera zoom, safe zones (keep captions above bottom 18% and badges below top 12% on `9:16` for Reels/Shorts/TikTok UI chrome), and typography scales cleanly for mobile screens.
