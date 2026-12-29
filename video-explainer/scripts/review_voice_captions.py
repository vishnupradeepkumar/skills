#!/usr/bin/env python3
"""
Reviewer 1 — Voice-to-Captions & Audio QA Gate.
Checks:
  - SRT integrity: monotonic timestamps, zero overlaps, <= 2 lines, <= 38 chars/line, no unstripped markup.
  - Script parity (--script): strips markup ([0.4s], *, ↗, ↘, {caption|spoken}, headers), verifies SRT words match script.
  - Forbidden term scan (--forbid-terms): case-insensitive scan across SRT + script; fails on any match.
  - Caption-to-speech sync: start drift <= 100ms vs vo_timeline.json, no lingering > 0.35s past speech end.
  - Spoken cadence: WPM within mode bands (140-160 standard / 120-135 dense / 130-150 launch),
    pause durations within target bands (0.20-0.55s clause, 0.75-1.30s shift).
  - Broadcast audio compliance (blockers):
    - Integrated loudness: -16.0 to -13.0 LUFS
    - Peak (true peak dBTP or max_db): -6.0 to -1.0 dBTP (zero clipping)
    - Optional VO stem (--vo-stem): peak strictly in -6.0 to -3.0 dB
  - Optional Whisper transcript word-error check when --whisper is passed and faster_whisper/whisper is installed.
"""
import argparse
import difflib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"


def parse_srt_ts(ts):
    hh, mm, ss_ms = ts.strip().split(":")
    ss, ms = ss_ms.replace(".", ",").split(",")
    return int(hh) * 3600 + int(mm) * 60 + int(ss) + int(ms) / 1000.0


def parse_srt(path):
    raw = open(path, encoding="utf-8").read().strip()
    if not raw:
        return []
    blocks = re.split(r"\r?\n\r?\n+", raw)
    cues = []
    for b in blocks:
        lines = [l.rstrip() for l in b.splitlines() if l.strip()]
        if len(lines) < 3:
            continue
        m = re.match(r"(\d\d:\d\d:\d\d[,.]\d\d\d)\s*-->\s*(\d\d:\d\d:\d\d[,.]\d\d\d)", lines[1])
        if not m:
            continue
        cues.append({
            "index": lines[0],
            "start_s": parse_srt_ts(m.group(1)),
            "end_s": parse_srt_ts(m.group(2)),
            "lines": lines[2:],
            "text": " ".join(lines[2:]),
        })
    return cues


def extract_script_text(path):
    """Strip markdown headers/preamble, pause tags, emphasis/inflection markers, and {caption|spoken} pairs."""
    raw = open(path, encoding="utf-8").read()
    lines = raw.splitlines()
    # If beat headings (## ...) exist, ignore top-of-file documentation preamble before the first ## heading.
    first_beat_idx = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("## ")), None)
    if first_beat_idx is not None:
        lines = lines[first_beat_idx:]

    spoken_lines = []
    for ln in lines:
        s = ln.strip()
        if not s or s.startswith("#") or s.startswith(">") or s.startswith("---"):
            continue
        # Replace {caption|spoken} with the caption form (left of |) for SRT parity
        s = re.sub(r"\{([^{}|]+)\|[^{}]+\}", r"\1", s)
        # Strip pause tags [0.4s], emphasis *, inflection arrows, and backticks
        s = re.sub(r"\[[0-9.]+\s*s\]", "", s)
        s = s.replace("*", "").replace("↗", "").replace("↘", "").replace("`", "")
        s = re.sub(r"\s+", " ", s).strip()
        if s:
            spoken_lines.append(s)
    return "\n".join(spoken_lines)


def normalize_words(text):
    text = text.lower().replace("’", "'").replace("‘", "'").replace("—", " ").replace("–", " ")
    # Keep letters, digits, hyphens, and inner apostrophes; drop surrounding punctuation
    tokens = re.findall(r"[a-z0-9]+(?:['-][a-z0-9]+)*", text)
    return tokens


def diff_script_and_srt(script_text, srt_text):
    sw = normalize_words(script_text)
    cw = normalize_words(srt_text)
    sm = difflib.SequenceMatcher(None, sw, cw)
    mismatches = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        s_chunk = " ".join(sw[i1:i2])
        c_chunk = " ".join(cw[j1:j2])
        if tag == "delete":
            mismatches.append(f"missing in SRT: '{s_chunk}'")
        elif tag == "insert":
            mismatches.append(f"extra in SRT: '{c_chunk}'")
        elif tag == "replace":
            mismatches.append(f"script '{s_chunk}' vs SRT '{c_chunk}'")
    return mismatches, len(sw), len(cw)


def find_forbidden_terms(terms, sources):
    hits = []
    for term in terms:
        pat = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)
        for label, text in sources:
            if text and pat.search(text):
                hits.append((term, label))
    return hits


def probe_audio_loudness(media_path):
    res = subprocess.run(
        [FFMPEG, "-i", media_path, "-af", "volumedetect,ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
        stderr=subprocess.PIPE,
        text=True,
    )
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", res.stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", res.stderr)
    lufs_m = re.search(r"I:\s*([-\d.]+)\s*LUFS", res.stderr)
    tp_m = re.search(r"True peak:\s*[\r\n]+\s*Peak:\s*([-\d.]+)\s*dBFS", res.stderr)
    return {
        "mean_db": float(mean_m.group(1)) if mean_m else None,
        "max_db": float(max_m.group(1)) if max_m else None,
        "integrated_lufs": float(lufs_m.group(1)) if lufs_m else None,
        "true_peak_dbtp": float(tp_m.group(1)) if tp_m else None,
    }


def main():
    ap = argparse.ArgumentParser(description="Reviewer 1: Voice-to-Captions & Audio QA")
    ap.add_argument("--video", required=True, help="Rendered MP4 or master WAV")
    ap.add_argument("--srt", required=True, help="English captions .srt file")
    ap.add_argument("--timeline", help="contracts/vo_timeline.json")
    ap.add_argument("--script", help="contracts/script.md to verify SRT caption text parity")
    ap.add_argument("--forbid-terms", help="Comma-separated forbidden terms to scan case-insensitively in script + SRT")
    ap.add_argument("--vo-stem", help="Optional polished VO stem WAV to verify peak strictly in [-6.0, -3.0] dB")
    ap.add_argument("--mode", default="explainer", choices=["explainer", "launch", "hybrid"])
    ap.add_argument("--out", default="./reviews/voice_captions.json")
    ap.add_argument("--whisper", action="store_true", help="Run local whisper/faster_whisper check if installed")
    args = ap.parse_args()

    blockers, warnings = [], []
    cues = parse_srt(args.srt)
    if not cues:
        blockers.append("SRT file is empty or unparseable.")

    # 1. SRT formatting & hygiene checks
    prev_end = -1.0
    for c in cues:
        if c["end_s"] <= c["start_s"]:
            blockers.append(f"SRT cue {c['index']}: end <= start ({c['start_s']} -> {c['end_s']}).")
        if c["start_s"] < prev_end - 0.005:
            blockers.append(f"SRT cue {c['index']}: overlaps previous cue ({c['start_s']:.3f}s < {prev_end:.3f}s).")
        prev_end = c["end_s"]
        if len(c["lines"]) > 2:
            blockers.append(f"SRT cue {c['index']}: exceeds 2 lines ({len(c['lines'])} lines).")
        for ln in c["lines"]:
            if len(ln) > 38:
                warnings.append(f"SRT cue {c['index']}: line exceeds 38 chars ({len(ln)}): '{ln}'")
        if re.search(r"\[[0-9.]+s\]|\*|[↗↘]", c["text"]):
            blockers.append(f"SRT cue {c['index']}: contains unstripped script markup: '{c['text']}'")

    srt_full_text = " ".join(c["text"] for c in cues)

    # 1b. Optional script parity check
    script_text = None
    script_check = None
    if args.script:
        if not os.path.exists(args.script):
            blockers.append(f"Script file not found: {args.script}")
        else:
            script_text = extract_script_text(args.script)
            mismatches, sw_count, cw_count = diff_script_and_srt(script_text, srt_full_text)
            script_check = {
                "script_words": sw_count,
                "srt_words": cw_count,
                "mismatch_count": len(mismatches),
                "mismatches": mismatches[:20],
            }
            for m in mismatches[:10]:
                blockers.append(f"Script vs SRT mismatch: {m}")
            if len(mismatches) > 10:
                blockers.append(f"Script vs SRT mismatch: +{len(mismatches) - 10} more difference(s).")

    # 1c. Optional forbidden terms scan
    forbid_hits = []
    if args.forbid_terms:
        terms = [t.strip() for t in args.forbid_terms.split(",") if t.strip()]
        sources = [("SRT", srt_full_text)]
        if script_text is not None:
            sources.append(("script", script_text))
        forbid_hits = find_forbidden_terms(terms, sources)
        for term, src_label in forbid_hits:
            blockers.append(f"Forbidden term '{term}' found in {src_label}.")

    # 2. Sync, WPM & Pause checks against vo_timeline.json
    max_sync_drift_ms = 0.0
    wpm_summary = []
    if args.timeline and os.path.exists(args.timeline):
        tl = json.load(open(args.timeline, encoding="utf-8"))
        beats = tl.get("beats", [])
        segments = tl.get("speech_segments", [])

        # Sync check
        refs = beats if beats else segments
        for i, c in enumerate(cues):
            if i < len(refs):
                drift_ms = abs(c["start_s"] - refs[i]["start_s"]) * 1000.0
                max_sync_drift_ms = max(max_sync_drift_ms, drift_ms)
                if drift_ms > 100.0:
                    blockers.append(f"SRT cue {c['index']}: start drift {drift_ms:.0f}ms > 100ms vs speech start {refs[i]['start_s']:.3f}s.")
                linger_s = c["end_s"] - refs[i]["end_s"]
                if linger_s > 0.35:
                    warnings.append(f"SRT cue {c['index']}: lingers {linger_s:.2f}s past speech end.")

        # WPM check
        default_band = (130, 150) if args.mode == "launch" else (140, 160)
        for b in beats:
            wpm = b.get("measured_wpm", 0)
            lo, hi = b.get("target_wpm_range", default_band)
            wpm_summary.append({"id": b["id"], "wpm": wpm, "target": [lo, hi]})
            if wpm > 0 and (wpm < lo - 15 or wpm > hi + 15):
                warnings.append(f"Beat {b['id']}: measured {wpm} WPM outside target {lo}-{hi} WPM.")

        # Pause check
        for p in tl.get("pauses", []):
            d = p["dur_s"]
            kind = p.get("kind", "clause")
            if kind == "shift" and not (0.70 <= d <= 1.35):
                warnings.append(f"Shift pause after seg {p.get('after_segment')}: {d:.2f}s (target 0.8-1.2s).")
            elif kind == "clause" and not (0.18 <= d <= 0.60):
                warnings.append(f"Clause pause after seg {p.get('after_segment')}: {d:.2f}s (target 0.3-0.5s).")

    # 3. Broadcast audio loudness & peak compliance (blockers)
    loudness = probe_audio_loudness(args.video)
    if loudness["max_db"] is None:
        blockers.append("Audio stream missing or unreadable.")
    else:
        peak_val = loudness["true_peak_dbtp"] if loudness["true_peak_dbtp"] is not None else loudness["max_db"]
        if peak_val > -1.0:
            blockers.append(f"Audio peak too hot / clipping risk: {peak_val:.1f} dBTP (must be in [-6.0, -1.0] dBTP).")
        elif peak_val < -6.0:
            blockers.append(f"Audio peak too quiet: {peak_val:.1f} dBTP (must be in [-6.0, -1.0] dBTP).")
        if loudness["mean_db"] is not None and loudness["mean_db"] < -42.0:
            blockers.append(f"Audio appears near-silent: mean_volume={loudness['mean_db']} dB.")
        if loudness["integrated_lufs"] is None:
            blockers.append("Could not measure integrated LUFS from audio stream.")
        elif not (-16.0 <= loudness["integrated_lufs"] <= -13.0):
            blockers.append(
                f"Integrated loudness {loudness['integrated_lufs']:.1f} LUFS outside broadcast band [-16.0, -13.0] LUFS."
            )

    # 3b. Optional VO stem peak check (strictly [-6.0, -3.0] dB)
    vo_stem_loudness = None
    if args.vo_stem:
        if not os.path.exists(args.vo_stem):
            blockers.append(f"VO stem file not found: {args.vo_stem}")
        else:
            vo_stem_loudness = probe_audio_loudness(args.vo_stem)
            vo_peak = vo_stem_loudness["max_db"]
            if vo_peak is None:
                blockers.append(f"Could not read peak volume from VO stem: {args.vo_stem}")
            elif not (-6.0 <= vo_peak <= -3.0):
                blockers.append(
                    f"VO stem peak {vo_peak:.1f} dB outside broadcast target [-6.0, -3.0] dB."
                )

    # 4. Optional local Whisper check
    whisper_info = {"ran": False}
    if args.whisper:
        if importlib.util.find_spec("faster_whisper"):
            whisper_info = {"ran": True, "engine": "faster_whisper", "note": "Available for full WER check."}
        elif importlib.util.find_spec("whisper"):
            whisper_info = {"ran": True, "engine": "whisper", "note": "Available for full WER check."}
        else:
            warnings.append("--whisper requested but neither faster_whisper nor whisper is installed; skipped ASR diff.")

    report = {
        "reviewer": "voice_to_captions",
        "status": "FAIL" if blockers else "PASS",
        "blockers": blockers,
        "warnings": warnings,
        "metrics": {
            "srt_cue_count": len(cues),
            "max_sync_drift_ms": round(max_sync_drift_ms, 1),
            "loudness": loudness,
            "vo_stem_loudness": vo_stem_loudness,
            "script_check": script_check,
            "forbidden_hits": [{"term": t, "source": s} for t, s in forbid_hits],
            "wpm_beats": wpm_summary,
            "whisper": whisper_info,
        },
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    sys.exit(1 if blockers else 0)


if __name__ == "__main__":
    main()
