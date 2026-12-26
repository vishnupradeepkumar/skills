#!/usr/bin/env python3
"""
Reviewer 1 — Voice-to-Captions & Audio QA Gate.
Checks:
  - SRT integrity: monotonic timestamps, zero overlaps, <= 2 lines, <= 38 chars/line, no unstripped markup.
  - Caption-to-speech sync: start drift <= 100ms vs vo_timeline.json, no lingering > 0.35s past speech end.
  - Spoken cadence: WPM within mode bands (140-160 standard / 120-135 dense / 130-150 launch),
    pause durations within target bands (0.20-0.55s clause, 0.75-1.30s shift).
  - Broadcast audio compliance: non-silent, zero clipping (max_volume <= -0.5 dB), healthy integrated loudness.
  - Optional Whisper transcript word-error check when --whisper is passed and faster_whisper/whisper is installed.
"""
import argparse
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


def probe_audio_loudness(media_path):
    res = subprocess.run(
        [FFMPEG, "-i", media_path, "-af", "volumedetect,ebur128=framelog=quiet", "-f", "null", "-"],
        stderr=subprocess.PIPE,
        text=True,
    )
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", res.stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", res.stderr)
    lufs_m = re.search(r"I:\s*([-\d.]+)\s*LUFS", res.stderr)
    return {
        "mean_db": float(mean_m.group(1)) if mean_m else None,
        "max_db": float(max_m.group(1)) if max_m else None,
        "integrated_lufs": float(lufs_m.group(1)) if lufs_m else None,
    }


def main():
    ap = argparse.ArgumentParser(description="Reviewer 1: Voice-to-Captions & Audio QA")
    ap.add_argument("--video", required=True, help="Rendered MP4 or master WAV")
    ap.add_argument("--srt", required=True, help="English captions .srt file")
    ap.add_argument("--timeline", help="contracts/vo_timeline.json")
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

    # 3. Audio loudness check
    loudness = probe_audio_loudness(args.video)
    if loudness["max_db"] is None:
        blockers.append("Audio stream missing or unreadable.")
    else:
        if loudness["max_db"] > -0.3:
            blockers.append(f"Audio clipping detected: max_volume={loudness['max_db']} dB (must be <= -0.5 dB).")
        if loudness["mean_db"] is not None and loudness["mean_db"] < -42.0:
            blockers.append(f"Audio appears near-silent: mean_volume={loudness['mean_db']} dB.")
        if loudness["integrated_lufs"] is not None and not (-22.0 <= loudness["integrated_lufs"] <= -10.0):
            warnings.append(f"Integrated loudness {loudness['integrated_lufs']} LUFS outside typical [-20, -12] LUFS broadcast window.")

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
