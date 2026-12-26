# Shared Production Contract Schemas

Freeze these three files in `<project>/contracts/` before fanning out parallel workers so every scene, caption, and audio cue aligns to the millisecond and shares one visual identity.

---

## 1. `contracts/brief.json`

```json
{
  "title": "How X Cuts Cold Starts by 84%",
  "mode": "hybrid",
  "target_audience": "Staff engineers and technical founders",
  "core_thesis": "State in one plain-English sentence delivered within the first 20-30s.",
  "metrics": [
    { "label": "Cold start p95", "before": "1.8s", "after": "280ms", "delta": "-84%" },
    { "label": "Monthly compute", "before": "$4.2k", "after": "$1.4k", "delta": "-67%" }
  ],
  "why_pitch": "Teams ship real-time features without paying for idle warm pools.",
  "takeaway_one_liner": "Snapshot memory once, resume anywhere in under 300 milliseconds.",
  "cta": "Try it free at example.dev",
  "deliverables": {
    "master": { "aspect": "16:9", "width": 1920, "height": 1080, "fps": 30 },
    "extra_aspects": [
      { "aspect": "9:16", "width": 1080, "height": 1920, "fps": 30 },
      { "aspect": "1:1", "width": 1080, "height": 1080, "fps": 30 }
    ],
    "burned_in_captions": true,
    "thumbnail": true
  }
}
```

---

## 2. `contracts/design_tokens.json`

Lock `1 primary`, `1 accent`, and `2–3 neutrals` across all parallel scene workers.

```json
{
  "palette": {
    "primary": "#2563EB",
    "accent": "#F97316",
    "bg_dark": "#0B0F17",
    "bg_light": "#F6F5F0",
    "surface_dark": "#151C28",
    "surface_light": "#FFFFFF",
    "text_on_dark": "#F8FAFC",
    "text_on_light": "#0F172A",
    "muted": "#64748B"
  },
  "typography": {
    "display": "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
    "body": "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
    "mono": "JetBrains Mono, SF Mono, Menlo, monospace",
    "headline_px_1080p": 72,
    "keyword_px_1080p": 48,
    "caption_px_1080p": 42
  },
  "isometric": {
    "angle_deg": 30,
    "ortho_elevation_deg": 35.264,
    "stroke_px": 2,
    "top_shade": 1.0,
    "left_shade": 0.90,
    "right_shade": 0.78,
    "negative_space_min": 0.35
  },
  "safe_margins": {
    "16:9": { "top": 0.06, "bottom": 0.14, "left": 0.06, "right": 0.06 },
    "9:16": { "top": 0.14, "bottom": 0.24, "left": 0.07, "right": 0.07 },
    "1:1":  { "top": 0.07, "bottom": 0.15, "left": 0.07, "right": 0.07 }
  }
}
```

---

## 3. `contracts/storyboard.json`

```json
{
  "chapters": [
    {
      "id": "ch_1",
      "title": "Hook & Status Quo",
      "open_loop": "Later: 280ms resume in production",
      "beats": [
        {
          "id": "ch_1_b1",
          "mode": "kinetic_type",
          "theme": "dark",
          "target_wpm": 148,
          "keywords": ["6 hours", "10 seconds"],
          "visual_action": "Pop stat pill on 'ten seconds'; subtle zoom 1.0->1.04",
          "sfx": [{ "offset_s": 0.0, "type": "whoosh" }, { "offset_s": 2.4, "type": "pop" }],
          "t0": 0.18,
          "t1": 4.40
        },
        {
          "id": "ch_1_b2",
          "mode": "isometric",
          "theme": "light",
          "target_wpm": 130,
          "keywords": ["4 isolated layers"],
          "visual_action": "Explode 4 stacked isometric plates along Y; highlight gap in accent orange",
          "sfx": [{ "offset_s": 0.0, "type": "click" }],
          "t0": 4.40,
          "t1": 10.20
        }
      ]
    }
  ]
}
```

---

## 4. `contracts/vo_timeline.json`

Generated/updated by `scripts/audio_pipeline.py --analyze --timeline ...` (and optionally refined with Whisper word timestamps):

```json
{
  "sample_rate": 44100,
  "intro_delay_s": 0.18,
  "duration_s": 62.40,
  "speech_segments": [
    { "id": 1, "start_s": 0.18, "end_s": 4.02, "dur_s": 3.84 },
    { "id": 2, "start_s": 4.86, "end_s": 9.90, "dur_s": 5.04 }
  ],
  "pauses": [
    { "after_segment": 1, "start_s": 4.02, "end_s": 4.86, "dur_s": 0.84, "kind": "shift" }
  ],
  "beats": [
    {
      "id": "ch_1_b1",
      "start_s": 0.18,
      "end_s": 4.02,
      "text": "Most teams spend six hours debugging a failure they could have caught in ten seconds.",
      "word_count": 15,
      "measured_wpm": 148.4,
      "target_wpm_range": [140, 160],
      "pause_after_s": 0.84,
      "pause_kind": "shift"
    }
  ]
}
```
