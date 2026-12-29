# AI-Generated UI, Design Taste & Motion Choreography

Distilled from **Emil Kowalski's design engineering skills** ([github.com/emilkowalski/skills](https://github.com/emilkowalski/skills): `emil-design-eng`, `choreograph`, `review-animations`, `ui-cheatsheet`, `apple-design`, `learn-taste`). Apply these rules to every AI-generated UI showcase (`ui_stage`), metric card (`metrics_cta`), caption overlay, interactive demo, and final artifact review.

> **If any `emilkowalski/skills` skills (`emil-design-eng`, `choreograph`, `review-animations`, `apple-design`) are installed locally in `~/.agents/skills/`, load them alongside this reference when crafting complex UI beats or running Reviewer 3.**

---

## 1. Non-Negotiable UI Craft Checklist (Anti-AI-Slop)

| Detail | Exact Implementation Rule |
|---|---|
| **Numeric Counters / Metrics / Timers** | Always set `font-variant-numeric: tabular-nums` so animated counters never jitter horizontally. |
| **Display Headings & Big Stats** | Use tighter negative tracking (`letter-spacing: -0.02em` to `-0.03em`) on headings `>= 36px` and climax numbers. |
| **Readable Copy Width** | Cap explanatory UI body blocks at `max-width: 65ch`. |
| **Surface Separation** | Separate raised cards, popovers, and panels with soft layered shadows + hairline translucent borders (`rgba(255,255,255,0.08)` on dark / `rgba(15,23,42,0.08)` on light)—never harsh thick solid borders. |
| **Smooth Gradient Fades** | Use **eased multi-stop gradients** (4–6 stops following an ease curve) for vignette/DOF fades and scroll masks so there is never a harsh visible edge cutoff. |
| **Tactile Press Feedback (UI Demos)** | When the animated cursor clicks a button in a `ui_stage` beat, depress the button to `transform: scale(0.97)` over `120–160ms` with `ease-out`, paired with a subtle `-20 dB` click SFX. |
| **No Squished Avatars / Icons** | Always set `flex-shrink: 0` on avatars, badges, and icon tiles. |
| **Uniform 1:1 Crop Math** | Frame helpers (`drawDesktopFrame`, `drawPhoneFrame`, `crop`) MUST preserve aspect ratio by default (`sh = Math.round(dh * sw / dw)` or cover-crop) and emit `console.error` if `Math.abs((sw / sh) / (dw / dh) - 1) > 0.03` (so `render_cdp.mjs --audit` fails fast instead of stretching circular UI icons into ovals). |
| **No Fake Device Notches** | NEVER paint fake notches or hardcoded Dynamic Island pills on top of real captured mobile UI headers—they slice real header icons in half on dark themes. |
| **Overlay & Scrim Clearance** | Keep overlays, callouts, and scrims well clear of existing focus borders (never within `5px` of rounded highlight edges so borders are never clipped). |
| **Pluralization & Real Copy** | Never show `"1 items"` or `"Lorem ipsum"` or `"340 days ago"`. Use authentic product micro-copy and clean dates. |

---

## 2. Easing Curves & Physicality

**Never use `ease-in` on UI transitions**—it starts slow and feels sluggish during the exact moment the viewer's eye is watching. Built-in CSS easings are too weak; lock strong custom curves in every scene:

```css
:root {
  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);      /* entrances, exits, popovers, captions */
  --ease-in-out: cubic-bezier(0.77, 0, 0.175, 1);  /* on-screen repositioning, layout morphs */
  --ease-drawer: cubic-bezier(0.32, 0.72, 0, 1);   /* sheets, panels, zoomed UI stage sweeps */
}
```

- **Never start from `scale(0)`:** Nothing physical materializes from zero size. Enter cards, tooltips, and badges from `scale(0.92–0.97)` + `opacity: 0` (and optional `filter: blur(2px) → blur(0px)` during crisp state transitions to erase robotic "cardboard pop").
- **Origin-Aware Popovers:** Scale dropdowns, tooltips, and callout badges from their trigger anchor (`transform-origin`), never from the screen center (modals and full-screen cards remain centered).
- **Snappy UI Durations:** Keep simulated UI interactions fast (`125–200ms` tooltips/popovers, `150–250ms` dropdowns, `200–420ms` panels/drawers). Reserve longer `500–800ms` arcs only for explanatory isometric camera sweeps or hero reveals.
- **Restrained Springs:** When simulating spring physics in JS (`renderAtTime(t)`), use subtle bounce (`bounce: 0.12–0.22`, never cartoon rubber).

---

## 3. Motion Choreography (Cut Clutter, Run in Parallel)

Before animating any multi-element beat, cast every element into one of four roles:

| Role | What Belongs Here | Motion Treatment |
|---|---|---|
| **Lead** | The 1 element the viewer must read right now (active isometric layer, hero stat, clicked UI panel) | Moves first, travels farthest, holds contrast spotlight |
| **Support** | Context directly tied to the lead (subtitle, secondary counter, connecting arc) | Follows tightly with shorter, subtler motion |
| **Decoration** | Subtle pills, background grid lines, ambient accents | Opacity fade only—or stays completely still |
| **Static** | Outer containers, frames, chrome | Does not animate |

**Hard Choreography Rules:**
1. **One entrance per container:** If a UI window or isometric card slides into frame, its interior content is already there. Never animate a container *and* stagger every child inside it.
2. **No metronomic uniform stagger:** Never apply `delay = i * 0.1s` blindly across a list. Run related elements **together** in parallel unless sequence carries explicit narrative meaning (reading order, cause → effect, or a spoken list synced to exact word timestamps in `vo_timeline.json`).
3. **Every move serves a spoken beat:** If an animation does not clarify a spoken noun, verb, or transition, remove it.

---

## 4. Final Artifact & Taste Gate (For Reviewer 3)

Reviewer 3 audits the final rendered video, `1:1` crops, and `thumbnail.png` against Emil Kowalski's taste standard:
- **Unseen details compound:** Check for misaligned baselines, jittering numbers (`tabular-nums` missing), hard linear gradient bands, `scale(0)` pop-ins, stretched crops (`> 3%` aspect drift), fake device notches over app headers, scrims clipping rounded focus borders, sloppy border contrast, or generic AI-dashboard aesthetics.
- **1:1 Full-Res Patch Inspection Rule:** Before launching any full 1080p MP4 re-render after fixing a visual blocker, render a full-res `--thumb <t>` (plus zoomed crop if near a border/scrim) for every edited timestamp and inspect it directly with an image reader.
- **Encode user corrections as rules:** Whenever the user corrects a visual or UI detail during iteration (e.g., `"use a softer shadow, not a border"`, `"tighter headline tracking"`), write it as a concrete token/check in `contracts/design_tokens.json` so subsequent scenes and re-renders never repeat the mistake.
