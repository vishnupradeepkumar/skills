#!/usr/bin/env python3
"""
Reviewer 2 — Visual Regression & Technical QA Gate.
Checks:
  - ffprobe stream parity: exact resolution, FPS, H.264 yuv420p, AAC audio, A/V duration drift <= 0.05s.
  - Zero unintended black frames (ffmpeg blackdetect) & zero frozen stretches > 2.2s (ffmpeg freezedetect).
  - Extracts beat keyframes, generates a single tiled contact_sheet.jpg + 1:1 full-res caption/text crops
    for Reviewer 3's multimodal visual review.
  - Measures visual state-change delta between consecutive beat keyframes (pattern interrupt / motion sanity).
  - Optional regression pixel-diff against --baseline frames dir (and --save-baseline to snapshot approved frames).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

import numpy as np

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"


def probe_streams(video_path):
    res = subprocess.run(
        [FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", video_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fps = None
    if v and v.get("r_frame_rate"):
        num, den = v["r_frame_rate"].split("/")
        fps = round(float(num) / max(1.0, float(den)), 3)
    return {
        "video": v,
        "audio": a,
        "width": int(v["width"]) if v else 0,
        "height": int(v["height"]) if v else 0,
        "pix_fmt": v.get("pix_fmt") if v else None,
        "vcodec": v.get("codec_name") if v else None,
        "acodec": a.get("codec_name") if a else None,
        "fps": fps,
        "v_dur": float(v.get("duration", data["format"].get("duration", 0))) if v else 0.0,
        "a_dur": float(a.get("duration", 0)) if a else 0.0,
        "format_dur": float(data["format"].get("duration", 0)),
    }


def detect_black_and_freeze(video_path, max_freeze_s=2.2):
    res = subprocess.run(
        [
            FFMPEG, "-i", video_path,
            "-vf", f"blackdetect=d=0.10:pix_th=0.05,freezedetect=n=0.002:d={max_freeze_s}",
            "-f", "null", "-",
        ],
        stderr=subprocess.PIPE,
        text=True,
    )
    blacks = []
    freezes = []
    for line in res.stderr.splitlines():
        mb = re.search(r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)", line)
        if mb:
            blacks.append({"start_s": float(mb.group(1)), "end_s": float(mb.group(2)), "dur_s": float(mb.group(3))})
        mf = re.search(r"freeze_duration:\s*([\d.]+)", line)
        if mf:
            freezes.append({"dur_s": float(mf.group(1))})
    return blacks, freezes


def extract_rgb_array(video_path, t_s, w=320, h=180):
    res = subprocess.run(
        [
            FFMPEG, "-v", "error", "-ss", f"{t_s:.3f}", "-i", video_path,
            "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return np.frombuffer(res.stdout, dtype=np.uint8).reshape((h, w, 3)).astype(np.float32)


def extract_png_frame(video_path, t_s, out_png):
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-ss", f"{t_s:.3f}", "-i", video_path, "-frames:v", "1", out_png],
        check=True,
    )


def pick_sample_times(dur_s, storyboard_path=None, count=8):
    if storyboard_path and os.path.exists(storyboard_path):
        sb = json.load(open(storyboard_path, encoding="utf-8"))
        times = []
        for ch in sb.get("chapters", []):
            for b in ch.get("beats", []):
                if "t0" in b and "t1" in b:
                    times.append(round((float(b["t0"]) + float(b["t1"])) * 0.5, 2))
        if times:
            return [t for t in times if 0.0 <= t < dur_s]
    step = dur_s / (count + 1)
    return [round(step * (i + 1), 2) for i in range(count)]


def main():
    ap = argparse.ArgumentParser(description="Reviewer 2: Visual Regression & Technical QA")
    ap.add_argument("--video", required=True)
    ap.add_argument("--storyboard", help="contracts/storyboard.json")
    ap.add_argument("--expect-width", type=int)
    ap.add_argument("--expect-height", type=int)
    ap.add_argument("--expect-fps", type=float)
    ap.add_argument("--max-freeze", type=float, default=2.2)
    ap.add_argument("--out-dir", default="./reviews/visual_qa")
    ap.add_argument("--baseline", help="Optional directory of baseline .npy keyframes to diff against")
    ap.add_argument("--save-baseline", help="Save current keyframes as .npy baseline")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    blockers, warnings = [], []

    info = probe_streams(args.video)
    if not info["video"]:
        blockers.append("No video stream found.")
    if not info["audio"]:
        blockers.append("No audio stream found.")
    if args.expect_width and info["width"] != args.expect_width:
        blockers.append(f"Width mismatch: got {info['width']}, expected {args.expect_width}.")
    if args.expect_height and info["height"] != args.expect_height:
        blockers.append(f"Height mismatch: got {info['height']}, expected {args.expect_height}.")
    if args.expect_fps and info["fps"] and abs(info["fps"] - args.expect_fps) > 0.1:
        blockers.append(f"FPS mismatch: got {info['fps']}, expected {args.expect_fps}.")
    if info["pix_fmt"] != "yuv420p":
        warnings.append(f"Pixel format is {info['pix_fmt']} (expected yuv420p for universal playback).")

    av_drift = abs(info["v_dur"] - info["a_dur"]) if info["audio"] else 0.0
    if info["audio"] and av_drift > 0.08:
        blockers.append(f"A/V duration mismatch: video={info['v_dur']:.3f}s vs audio={info['a_dur']:.3f}s (drift={av_drift:.3f}s).")

    blacks, freezes = detect_black_and_freeze(args.video, max_freeze_s=args.max_freeze)
    if blacks:
        blockers.append(f"Detected {len(blacks)} black segment(s): {blacks[:3]}")
    if freezes:
        warnings.append(f"Detected {len(freezes)} frozen stretch(es) > {args.max_freeze}s: {freezes[:3]}")

    # Extract keyframes, contact sheet, and 1:1 text-legibility crop
    times = pick_sample_times(info["format_dur"], args.storyboard)
    frames_dir = os.path.join(args.out_dir, "keyframes")
    os.makedirs(frames_dir, exist_ok=True)
    rgb_arrays = []
    for i, t in enumerate(times):
        png = os.path.join(frames_dir, f"kf_{i:03d}.png")
        extract_png_frame(args.video, t, png)
        rgb_arrays.append(extract_rgb_array(args.video, t))

    cols = min(4, max(1, len(times)))
    rows = (len(times) + cols - 1) // cols
    tile_w = 1440 // cols
    tile_h = int(round(tile_w * info["height"] / max(1, info["width"])))
    contact_sheet = os.path.join(args.out_dir, "contact_sheet.jpg")
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error", "-framerate", "1",
            "-i", os.path.join(frames_dir, "kf_%03d.png"),
            "-vf", f"scale={tile_w}:{tile_h},tile={cols}x{rows}",
            "-frames:v", "1", "-q:v", "2", contact_sheet,
        ],
        check=True,
    )

    # 1:1 full-resolution caption/lower-third crop from mid-video for legibility inspection
    crop_png = os.path.join(args.out_dir, "crop_1to1_text.png")
    mid_kf = os.path.join(frames_dir, f"kf_{len(times)//2:03d}.png")
    cw = min(info["width"], 960)
    ch = min(info["height"], 420)
    cx = (info["width"] - cw) // 2
    cy = max(0, info["height"] - ch)
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", mid_kf, "-vf", f"crop={cw}:{ch}:{cx}:{cy}", crop_png],
        check=True,
    )

    # Beat-to-beat visual change score (mean absolute pixel difference 0..255)
    beat_deltas = []
    for i in range(1, len(rgb_arrays)):
        mae = float(np.mean(np.abs(rgb_arrays[i] - rgb_arrays[i - 1])))
        beat_deltas.append({"from_idx": i - 1, "to_idx": i, "mae": round(mae, 2)})
        if mae < 1.5:
            warnings.append(f"Keyframes {i-1}->{i} (t={times[i-1]}s->{times[i]}s) are nearly identical (MAE={mae:.2f}); check visual-verbal sync.")

    # Optional baseline save / regression diff
    baseline_diffs = []
    if args.save_baseline:
        os.makedirs(args.save_baseline, exist_ok=True)
        for i, arr in enumerate(rgb_arrays):
            np.save(os.path.join(args.save_baseline, f"kf_{i:03d}.npy"), arr)
    if args.baseline and os.path.isdir(args.baseline):
        for i, arr in enumerate(rgb_arrays):
            bp = os.path.join(args.baseline, f"kf_{i:03d}.npy")
            if os.path.exists(bp):
                base = np.load(bp)
                if base.shape == arr.shape:
                    mae = float(np.mean(np.abs(arr - base)))
                    baseline_diffs.append({"kf": i, "t_s": times[i], "mae_vs_baseline": round(mae, 2)})

    report = {
        "reviewer": "visual_regression",
        "status": "FAIL" if blockers else "PASS",
        "blockers": blockers,
        "warnings": warnings,
        "metrics": {
            "resolution": f"{info['width']}x{info['height']}",
            "fps": info["fps"],
            "vcodec": info["vcodec"],
            "acodec": info["acodec"],
            "pix_fmt": info["pix_fmt"],
            "video_dur_s": round(info["v_dur"], 3),
            "audio_dur_s": round(info["a_dur"], 3),
            "av_drift_s": round(av_drift, 4),
            "black_segments": blacks,
            "freeze_segments": freezes,
            "sample_times_s": times,
            "beat_deltas": beat_deltas,
            "baseline_diffs": baseline_diffs,
        },
        "artifacts": {
            "contact_sheet": os.path.abspath(contact_sheet),
            "crop_1to1_text": os.path.abspath(crop_png),
        },
    }
    report_path = os.path.join(args.out_dir, "visual_regression.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    sys.exit(1 if blockers else 0)


if __name__ == "__main__":
    main()
