# Voice, Speaking Style, Script Markup & TTS Adapter

Write every script **for the ear, not the eye**. Read every line aloud in rhythm before locking it.

---

## Attributes of a Good English Speaker (Applied to Scriptwriting)

### Core Fundamentals
- **Clarity & intelligibility over speed:** Choose crisp consonant-friendly phrasing and natural word stress over racing through syllables.
- **Functional fluency:** Smooth spoken transitions (`"Here's the catch."`, `"Now watch what happens when..."`, `"Think about it:"`) that link thoughts effortlessly.
- **Appropriate everyday vocabulary:** Exact, concrete words over stiff academic or corporate jargon (`"wastes 90% of what it can do"` instead of `"results in substantial underutilization of platform capabilities"`).
- **Grammatical reliability:** Clean, effortless syntax listeners can parse on the first pass—no nested subordinate clauses.
- **Empathy & audience-first framing:** Anticipate the viewer's skepticism ("Sounds complicated, right? It's actually three steps.") and speak *with* them, never lecture *at* them.
- **Confidence & composure:** Grounded, calm authority—zero YouTube hype, zero exclamation-mark shouting.

### Speaking Style Rules
- **Conversational cadence:** Average **10–15 words per sentence**. Mix punchy 4–7 word anchors with 14–18 word explanations. Use natural contractions (`it's`, `you'll`, `don't`, `here's`).
- **Active voice:** Subject-verb-object (`"The engine compresses fuel"` — never `"Fuel is compressed by the engine"`).
- **Dynamic pacing:**
  - `140–160 WPM` for standard explainer narration (`130–150 WPM` for product launch).
  - `120–135 WPM` when introducing dense technical definitions, architecture terms, or headline metrics.
- **Intentional silence & pauses:**
  - `0.3s–0.5s` between related clauses or list items (tight `0.20–0.35s` breath pauses keep launch momentum crisp while the subtle ambient bed bridges the gap).
  - `0.8s–1.2s` after a rhetorical question, dramatic reveal, or major chapter transition.
- **Vocal inflection:**
  - `↗` Upward inflection on curiosity hooks, questions, and list setups.
  - `↘` Grounded downward inflection on conclusions, metrics, and authoritative takeaways.
- **Story-driven:** Anchor abstract mechanics with a 1-sentence concrete analogy or before/after contrast.

---

## Spoken Script Markup Format (`script.md`)

Write `script.md` in beat blocks mapped 1:1 to `storyboard.json` beat IDs. Use inline cues that get converted cleanly to TTS controls (or stripped before display captions):

```markdown
## [CH1-B1] Hook | mode=kinetic_type | target_wpm=150 | tone=curious
Most teams spend six hours debugging a failure... [0.4s] *they could have caught* in ten seconds. ↘ [0.9s]

## [CH1-B2] Core Thesis | mode=isometric | target_wpm=130 | tone=grounded
Here's why. [0.35s] Every request crosses *four* isolated layers—[0.3s] and right now, none of them share state. ↘ [0.8s]
```

**Markup Legend:**
- `*word*` — Primary vocal stress (also signals the visual worker to pop/highlight that noun within `0.1s`).
- `[0.4s]` / `[1.0s]` — Explicit pause target (`0.3–0.5s` clause, `0.8–1.2s` conceptual shift).
- `↗` / `↘` — Intended pitch contour (curiosity vs. authority).
- `target_wpm` — Per-beat speed target (`120–135` dense, `140–160` standard).

> **Clean Display Text Rule:** Strip `[0.4s]`, `↗`, `↘`, and `*` asterisks when generating `captions.srt` and burned-in captions.

---

## Configurable TTS Adapter Workflow

Select the highest-quality voice source available in the user's environment (never fail silently):

1. **User-supplied VO (`--vo path/to/audio.wav|mp3`):** Always honored first—skip synthesis and jump straight to EQ/loudnorm + forced alignment.
2. **ElevenLabs API (`ELEVENLABS_API_KEY` set):**
   - Preferred for expressive, realistic narration (`eleven_v4` or `eleven_multilingual_v2`).
   - Convert `[0.4s]` pauses to `<break time="0.4s" />` (where supported) or split per beat and stitch with exact measured silence gaps in `audio_pipeline.py` so pause durations are deterministic!
   - Moderate stability (`0.45–0.60`), similarity (`0.75`), slight style (`0.15–0.30`) for natural stress without theatrical exaggeration.
3. **OpenAI Audio TTS (`OPENAI_API_KEY` set):**
   - `gpt-4o-mini-tts` with explicit `instructions` parameter passing the beat's `tone`, `target_wpm`, and inflection notes; render per beat and stitch with exact `[pause]` gaps.
4. **Gemini TTS (`GEMINI_API_KEY` set):**
   - Use Gemini native audio generation with natural conversational direction; render per beat and stitch with exact pauses.
5. **Local / Zero-API Fallback (no API keys present):**
   - Prefer **`kokoro`** (`kokoro-onnx` / `kokoro` Python) or **`edge-tts`** (neural voices like `en-US-AndrewMultilingualNeural` or `en-US-BrianNeural`) if installed; install or fall back to macOS `say` (e.g. enhanced Siri/Ava/Daniel voices) only for draft scratch tracks and explicitly flag to the user if a draft voice was used.

### Per-Beat Synthesis + Exact Pause Stitching (Pro Tip)
Synthesizing by **beat/clause** and concatenating in `audio_pipeline.py` with the exact scripted silence (`0.35s`, `0.9s`, etc.) solves two classic TTS failures at once:
1. Guarantees exact `0.3–0.5s` / `0.8–1.2s` intentional pauses regardless of TTS engine quirks.
2. Yields exact beat-start and beat-end timestamps (`vo_timeline.json`) immediately, which can then be further refined to word-level via `whisper` / `faster-whisper` or syllable-weighted `silencedetect`.

---

## Audio Mixing & Loudness Targets

Enforced automatically by [scripts/audio_pipeline.py](../scripts/audio_pipeline.py) and audited by Reviewer 1:

| Stem | Target Level | Processing |
|---|---|---|
| **Voiceover (VO)** | **-6 dB to -3 dB peak** (`~-15 LUFS` integrated) | `highpass=75Hz`, subtle `+2 dB` presence boost around `3.0–3.5 kHz`, gentle `2.5:1` compression, de-ess/soft-limit |
| **Tactile SFX** | **-18 dB to -24 dB** (soft swooshes, pops, UI clicks, subtle risers) | Triggered strictly on visual state changes / cuts from `sfx_events.json` |
| **Music Bed** | **-28 dB to -35 dB** under speech (non-lyrical, low-energy ambient or warm rhythmic pulse) | **Sidechain ducked** (`sidechaincompress`) against the VO track so it breathes up slightly during `0.8–1.2s` pauses and drops cleanly under speech |
| **Master Bus** | True Peak `<= -1.0 dBTP`, zero clipping, zero `NaN`/silence gaps | `alimiter=limit=0.95`, `44.1kHz` or `48kHz` stereo AAC `192k` |
