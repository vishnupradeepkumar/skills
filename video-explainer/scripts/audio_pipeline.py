#!/usr/bin/env python3
"""
Video Explainer Broadcast Audio Pipeline (zero external Python deps beyond stdlib + numpy + ffmpeg):
  1. Polish VO: highpass 75Hz, +2.2dB presence EQ @ 3.2kHz, gentle compression, -15 LUFS & -4.5 dB peak
     (cleanly inside -6dB to -3dB peak target).
  2. Optional per-beat TTS stitcher (--concat-beats) inserting exact scripted pauses (0.3-0.5s / 0.8-1.2s)
     and emitting exact vo_timeline.json + captions.srt.
  3. Silence & pause analyzer (--analyze --timeline) producing contracts/vo_timeline.json.
  4. Procedural tactile SFX (-18dB to -24dB: whoosh, pop, click, riser, boom) + low-energy non-lyrical
     ambient bed sidechain-ducked to -28dB..-35dB under speech (--mix).

Usage:
  python3 audio_pipeline.py --vo raw_vo.wav --out ./build/audio --analyze --timeline ./contracts/vo_timeline.json
  python3 audio_pipeline.py --vo raw_vo.wav --out ./build/audio --events ./contracts/sfx_events.json --mix
  python3 audio_pipeline.py --concat-beats ./beats_manifest.json --out ./build/audio --timeline ./contracts/vo_timeline.json --srt ./out/captions.srt --mix
"""
import argparse
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import wave

import numpy as np

FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
SR = 44100


def run_cmd(cmd, capture=False):
    res = subprocess.run(cmd, stdout=subprocess.PIPE if capture else None, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {' '.join(cmd)}\n{res.stderr[-1200:]}")
    return res


def probe_duration(path):
    res = run_cmd([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path], capture=True)
    return float(res.stdout.strip())


def probe_loudness(path):
    """Return volumedetect + EBU R128 integrated LUFS and true peak (dBTP)."""
    res = subprocess.run(
        [FFMPEG, "-i", path, "-af", "volumedetect,ebur128=peak=true:framelog=quiet", "-f", "null", "-"],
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


def detect_volume(path):
    res = subprocess.run([FFMPEG, "-i", path, "-af", "volumedetect", "-f", "null", "-"], stderr=subprocess.PIPE, text=True)
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", res.stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", res.stderr)
    return {
        "mean_db": float(mean_m.group(1)) if mean_m else None,
        "max_db": float(max_m.group(1)) if max_m else None,
    }


def polish_vo(src, dst, tempo=1.0, target_peak_db=-4.2):
    """EQ + compression + loudnorm, then trim peak cleanly into [-6 dB, -3 dB]."""
    tmp = dst + ".tmp.wav"
    af_parts = []
    if abs(tempo - 1.0) > 1e-3:
        af_parts.append(f"atempo={tempo:.3f}")
    af_parts += [
        "highpass=f=75",
        "equalizer=f=3200:t=q:w=1.2:g=2.2",
        "acompressor=threshold=-18dB:ratio=2.5:attack=10:release=120",
        "loudnorm=I=-15:TP=-3.5:LRA=8",
    ]
    run_cmd([FFMPEG, "-y", "-v", "error", "-i", src, "-af", ",".join(af_parts), "-ar", str(SR), "-ac", "1", tmp])
    vol = detect_volume(tmp)
    max_db = vol["max_db"] if vol["max_db"] is not None else -3.5
    gain_db = target_peak_db - max_db
    gain_db = max(-6.0, min(6.0, gain_db))
    run_cmd([FFMPEG, "-y", "-v", "error", "-i", tmp, "-af", f"volume={gain_db:.2f}dB,alimiter=limit=0.72", "-ar", str(SR), "-ac", "1", dst])
    os.remove(tmp)
    return probe_duration(dst), detect_volume(dst)


def fmt_srt_time(s):
    ms = int(round(max(0.0, s) * 1000))
    hh, rem = divmod(ms, 3600000)
    mm, rem = divmod(rem, 60000)
    ss, ms = divmod(rem, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def clean_caption_text(text):
    text = re.sub(r"\[[0-9.]+\s*s\]", "", text)
    text = text.replace("*", "").replace("↗", "").replace("↘", "")
    return re.sub(r"\s+", " ", text).strip()


def wrap_caption(text, max_chars=36):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    if len(lines) <= 2:
        return "\n".join(lines)
    mid = len(words) // 2
    return " ".join(words[:mid]) + "\n" + " ".join(words[mid:])


def concat_beats(manifest_path, out_dir, intro_delay_s=0.18, tempo=1.0):
    """
    Concatenate per-beat audio files with exact pause_after_s silence gaps.
    Manifest format:
      [{ "id": "ch_1_b1", "audio": "beat1.wav", "text": "...", "pause_after_s": 0.85, "pause_kind": "shift", "target_wpm_range": [140,160] }]
    """
    beats = json.load(open(manifest_path))
    parts = [np.zeros(int(round(intro_delay_s * SR)), dtype=np.float32)]
    cursor = intro_delay_s
    beat_rows = []
    pauses = []
    speech_segments = []

    for idx, b in enumerate(beats, 1):
        polished = os.path.join(out_dir, f"_beat_{idx}.wav")
        dur, _ = polish_vo(b["audio"], polished, tempo=tempo)
        with wave.open(polished, "rb") as w:
            raw = w.readframes(w.getnframes())
            arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        os.remove(polished)
        parts.append(arr)
        t0, t1 = cursor, cursor + len(arr) / SR
        cursor = t1
        clean_txt = clean_caption_text(b.get("text", ""))
        wc = len(clean_txt.split())
        wpm = round((wc / max(0.2, (t1 - t0))) * 60.0, 1) if wc else 0.0
        pause_s = float(b.get("pause_after_s", 0.35))
        pause_kind = b.get("pause_kind", "shift" if pause_s >= 0.7 else "clause")
        speech_segments.append({"id": idx, "start_s": round(t0, 3), "end_s": round(t1, 3), "dur_s": round(t1 - t0, 3)})
        beat_rows.append({
            "id": b.get("id", f"beat_{idx}"),
            "start_s": round(t0, 3),
            "end_s": round(t1, 3),
            "text": clean_txt,
            "word_count": wc,
            "measured_wpm": wpm,
            "target_wpm_range": b.get("target_wpm_range", [140, 160]),
            "pause_after_s": round(pause_s, 3),
            "pause_kind": pause_kind,
        })
        if pause_s > 0:
            parts.append(np.zeros(int(round(pause_s * SR)), dtype=np.float32))
            pauses.append({"after_segment": idx, "start_s": round(t1, 3), "end_s": round(t1 + pause_s, 3), "dur_s": round(pause_s, 3), "kind": pause_kind})
            cursor += pause_s

    full = np.concatenate(parts)
    vo_out = os.path.join(out_dir, "vo_polished.wav")
    write_wav_mono(vo_out, full)
    timeline = {
        "sample_rate": SR,
        "intro_delay_s": intro_delay_s,
        "duration_s": round(len(full) / SR, 3),
        "speech_segments": speech_segments,
        "pauses": pauses,
        "beats": beat_rows,
    }
    return vo_out, timeline


def analyze_vo_silences(vo_wav, intro_delay_s=0.18, noise_db=-34, min_sil=0.18):
    dur = probe_duration(vo_wav)
    delay_ms = int(round(intro_delay_s * 1000))
    res = subprocess.run(
        [FFMPEG, "-i", vo_wav, "-af", f"adelay={delay_ms}|{delay_ms},silencedetect=n={noise_db}dB:d={min_sil}", "-f", "null", "-"],
        stderr=subprocess.PIPE,
        text=True,
    )
    silences = []
    cur_start = None
    for line in res.stderr.splitlines():
        m_s = re.search(r"silence_start:\s*([\d.]+)", line)
        m_e = re.search(r"silence_end:\s*([\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)", line)
        if m_s:
            cur_start = float(m_s.group(1))
        elif m_e:
            end_t = float(m_e.group(1))
            d = float(m_e.group(2))
            start_t = cur_start if cur_start is not None else max(0.0, end_t - d)
            silences.append((start_t, end_t, d))
            cur_start = None

    total_dur = dur + intro_delay_s
    segments = []
    pauses = []
    t_cur = intro_delay_s
    for s0, s1, d in silences:
        if s1 <= intro_delay_s + 0.02:
            continue
        if s0 > t_cur + 0.08:
            segments.append({"id": len(segments) + 1, "start_s": round(t_cur, 3), "end_s": round(s0, 3), "dur_s": round(s0 - t_cur, 3)})
            pauses.append({
                "after_segment": len(segments),
                "start_s": round(s0, 3),
                "end_s": round(s1, 3),
                "dur_s": round(d, 3),
                "kind": "shift" if d >= 0.72 else "clause",
            })
        t_cur = max(t_cur, s1)
    if total_dur > t_cur + 0.08:
        segments.append({"id": len(segments) + 1, "start_s": round(t_cur, 3), "end_s": round(total_dur, 3), "dur_s": round(total_dur - t_cur, 3)})

    return {
        "sample_rate": SR,
        "intro_delay_s": intro_delay_s,
        "duration_s": round(total_dur, 3),
        "speech_segments": segments,
        "pauses": pauses,
        "beats": [],
    }


def write_srt(beats, srt_path):
    os.makedirs(os.path.dirname(os.path.abspath(srt_path)), exist_ok=True)
    blocks = []
    for i, b in enumerate(beats, 1):
        txt = clean_caption_text(b.get("text", ""))
        if not txt:
            continue
        blocks.append(f"{i}\n{fmt_srt_time(b['start_s'])} --> {fmt_srt_time(b['end_s'])}\n{wrap_caption(txt)}\n")
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(blocks))


def write_wav_mono(path, samples):
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def synth_sfx_track(duration_s, events):
    """Synthesize crisp tactile SFX calibrated to -18dB..-24dB peak (amplitude ~0.063..0.125)."""
    n = int(round(duration_s * SR))
    buf = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(42)

    def put(t0, sig):
        i0 = int(round(t0 * SR))
        if i0 >= n or i0 + len(sig) <= 0:
            return
        src0 = max(0, -i0)
        dst0 = max(0, i0)
        ln = min(len(sig) - src0, n - dst0)
        buf[dst0 : dst0 + ln] += sig[src0 : src0 + ln]

    for ev in events:
        kind = ev.get("type", "pop")
        t0 = float(ev.get("t", 0.0))
        if kind == "whoosh":
            dur = float(ev.get("dur", 0.28))
            t = np.linspace(0, dur, int(dur * SR), endpoint=False)
            noise = rng.uniform(-1, 1, len(t)).astype(np.float32)
            # Simple gentle low-pass + sine sweep envelope
            sig = np.convolve(noise, np.ones(18) / 18.0, mode="same")
            env = np.sin(np.pi * (t / dur)) ** 1.6
            put(t0, sig * env * 0.10)
        elif kind == "click":
            dur = 0.028
            t = np.linspace(0, dur, int(dur * SR), endpoint=False)
            sig = (np.sin(2 * np.pi * 1950 * t) * 0.6 + rng.uniform(-1, 1, len(t)) * 0.4) * np.exp(-t * 140)
            put(t0, sig.astype(np.float32) * 0.095)
        elif kind == "pop":
            dur = 0.065
            t = np.linspace(0, dur, int(dur * SR), endpoint=False)
            f = 420.0 + 520.0 * (1.0 - t / dur)
            ph = 2 * np.pi * np.cumsum(f) / SR
            sig = np.sin(ph) * np.exp(-t * 55)
            put(t0, sig.astype(np.float32) * 0.10)
        elif kind == "riser":
            dur = float(ev.get("dur", 0.75))
            t = np.linspace(0, dur, int(dur * SR), endpoint=False)
            f = 180.0 + 460.0 * (t / dur) ** 1.8
            ph = 2 * np.pi * np.cumsum(f) / SR
            env = (t / dur) ** 2.0 * (1.0 - 0.15 * (t / dur))
            put(t0, (np.sin(ph) * env).astype(np.float32) * 0.085)
        elif kind == "boom":
            dur = float(ev.get("dur", 1.1))
            t = np.linspace(0, dur, int(dur * SR), endpoint=False)
            f = 92.0 - 54.0 * (t / dur)
            ph = 2 * np.pi * np.cumsum(f) / SR
            env = np.minimum(1.0, t / 0.012) * ((1.0 - t / dur) ** 2.2)
            put(t0, (np.sin(ph) * env).astype(np.float32) * 0.115)
    return buf


def synth_ambient_bed(duration_s, bpm=104.0):
    """Low-energy non-lyrical warm editorial pulse bed (normalized around -24dB before sidechain ducking)."""
    n = int(round(duration_s * SR))
    buf = np.zeros(n, dtype=np.float32)
    step = 60.0 / bpm
    chords = [
        [146.83, 220.00, 261.63, 329.63],  # Dm9 feel
        [116.54, 174.61, 220.00, 293.66],  # Bbmaj7
        [130.81, 196.00, 261.63, 329.63],  # C6
        [110.00, 164.81, 220.00, 261.63],  # Am7
    ]
    b = 0
    while b * step < duration_s:
        t0 = b * step
        ch = chords[(b // 4) % len(chords)]
        if b % 4 == 0:
            dur = min(step * 4.1, duration_s - t0)
            if dur > 0.05:
                t = np.linspace(0, dur, int(dur * SR), endpoint=False)
                env = np.minimum(1.0, t / 0.12) * np.exp(-t * 0.85)
                pad = sum(np.sin(2 * np.pi * f * t) for f in ch) * 0.014
                sub = np.sin(2 * np.pi * (ch[0] * 0.5) * t) * 0.026
                sig = ((pad + sub) * env).astype(np.float32)
                i0 = int(t0 * SR)
                ln = min(len(sig), n - i0)
                buf[i0 : i0 + ln] += sig[:ln]
        if b % 2 == 1:
            dur = min(0.16, duration_s - t0)
            if dur > 0.02:
                t = np.linspace(0, dur, int(dur * SR), endpoint=False)
                note = ch[(b % 3) + 1] * 2.0
                sig = (np.sin(2 * np.pi * note * t) * np.exp(-t * 18.0) * 0.012).astype(np.float32)
                i0 = int(t0 * SR)
                ln = min(len(sig), n - i0)
                buf[i0 : i0 + ln] += sig[:ln]
        b += 1

    # Smooth fade in/out
    t_all = np.linspace(0, duration_s, n, endpoint=False)
    fade = np.minimum(1.0, t_all / 0.6) * np.minimum(1.0, (duration_s - t_all) / 1.2)
    return buf * fade.astype(np.float32)


def mix_stems(vo_wav, out_dir, duration_s, events, intro_delay_s=0.18, custom_bed=None, already_delayed=False):
    sfx_wav = os.path.join(out_dir, "sfx_stem.wav")
    bed_wav = os.path.join(out_dir, "bed_stem.wav")
    bed_duck_wav = os.path.join(out_dir, "_bed_ducked_tmp.wav")
    master_wav = os.path.join(out_dir, "master_mix.wav")

    write_wav_mono(sfx_wav, synth_sfx_track(duration_s, events))
    if custom_bed:
        run_cmd([
            FFMPEG, "-y", "-v", "error", "-stream_loop", "-1", "-i", custom_bed,
            "-t", f"{duration_s:.6f}", "-af", "highpass=f=45,lowpass=f=6500,volume=-24dB",
            "-ar", str(SR), "-ac", "1", bed_wav,
        ])
    else:
        write_wav_mono(bed_wav, synth_ambient_bed(duration_s))

    delay_ms = 0 if already_delayed else int(round(intro_delay_s * 1000))
    vo_chain = f"adelay={delay_ms}|{delay_ms},apad=whole_dur={duration_s:.6f}" if delay_ms > 0 else f"apad=whole_dur={duration_s:.6f}"

    # Sidechain-duck the ambient bed cleanly under speech (-28dB to -35dB under speech)
    fc = (
        f"[0:a]{vo_chain},asplit=2[vo][vo_sc];"
        f"[1:a]volume=0.85,apad=whole_dur={duration_s:.6f}[bed_pre];"
        f"[bed_pre][vo_sc]sidechaincompress=threshold=0.03:ratio=5:attack=20:release=320:makeup=1,asplit=2[bed_duck][bed_mon];"
        f"[2:a]apad=whole_dur={duration_s:.6f}[sfx];"
        f"[vo][bed_duck][sfx]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.92[out]"
    )
    run_cmd([
        FFMPEG, "-y", "-v", "error",
        "-i", vo_wav, "-i", bed_wav, "-i", sfx_wav,
        "-filter_complex", fc,
        "-map", "[out]", "-ar", str(SR), "-ac", "2", "-t", f"{duration_s:.6f}", master_wav,
        "-map", "[bed_mon]", "-ar", str(SR), "-ac", "1", "-t", f"{duration_s:.6f}", bed_duck_wav,
    ])
    vo_vol = detect_volume(vo_wav)
    sfx_vol = detect_volume(sfx_wav)
    bed_vol = detect_volume(bed_wav)
    ducked_vol = detect_volume(bed_duck_wav)
    if os.path.exists(bed_duck_wav):
        os.remove(bed_duck_wav)
    master_loud = probe_loudness(master_wav)
    measured_dur = probe_duration(master_wav)
    return master_wav, {
        "duration_s": round(measured_dur, 6),
        "integrated_lufs": master_loud["integrated_lufs"],
        "true_peak_dbtp": master_loud["true_peak_dbtp"],
        "vo_peak_db": vo_vol["max_db"],
        "sfx_peak_db": sfx_vol["max_db"],
        "ducked_bed_db": ducked_vol["mean_db"],
        "vo_stem": vo_vol,
        "sfx_stem": sfx_vol,
        "bed_stem": bed_vol,
        "bed_ducked": ducked_vol,
        "master": master_loud,
    }


def main():
    ap = argparse.ArgumentParser(description="Video Explainer Audio Pipeline")
    ap.add_argument("--vo", help="Input voiceover file (.wav/.mp3/.m4a)")
    ap.add_argument("--no-polish-vo", action="store_true", help="Skip VO EQ/compression/loudnorm (use an already-polished VO stem as-is)")
    ap.add_argument("--concat-beats", help="JSON manifest of per-beat VO clips + exact pause_after_s")
    ap.add_argument("--out", default="./build/audio", help="Output directory")
    ap.add_argument("--pace", type=float, default=1.0, help="VO tempo multiplier (default 1.0)")
    ap.add_argument("--intro-delay", type=float, default=0.18, help="Intro silence before speech (default 0.18s)")
    ap.add_argument("--tail-pad", type=float, default=1.2, help="Tail hold padding after VO ends (default 1.2s)")
    ap.add_argument("--pad-to-fps", type=float, default=30.0, help="Align final mix duration to exact frame boundary for this FPS when --no-pad-to-int-sec is used (default 30)")
    ap.add_argument("--pad-to-int-sec", action=argparse.BooleanOptionalAction, default=True, help="Pad master_mix.wav tail silence to an exact integer second (default on for --mix)")
    ap.add_argument("--analyze", action="store_true", help="Run silencedetect & emit timeline JSON")
    ap.add_argument("--timeline", help="Path to write vo_timeline.json")
    ap.add_argument("--srt", help="Path to write captions.srt (when --concat-beats is used)")
    ap.add_argument("--events", help="JSON array of SFX events [{type, t, dur}]")
    ap.add_argument("--bed", help="Optional custom non-lyrical music bed audio file")
    ap.add_argument("--mix", action="store_true", help="Mix VO + SFX + sidechain-ducked ambient bed")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    already_delayed = False
    timeline = None

    if args.concat_beats:
        vo_polished, timeline = concat_beats(args.concat_beats, args.out, intro_delay_s=args.intro_delay, tempo=args.pace)
        already_delayed = True
        vo_dur = timeline["duration_s"]
        if args.srt:
            write_srt(timeline["beats"], args.srt)
            print(f"SRT -> {args.srt}")
    elif args.vo:
        vo_polished = os.path.join(args.out, "vo_polished.wav")
        if args.no_polish_vo:
            if os.path.abspath(args.vo) != os.path.abspath(vo_polished):
                if args.vo.lower().endswith(".wav"):
                    shutil.copyfile(args.vo, vo_polished)
                else:
                    run_cmd([FFMPEG, "-y", "-v", "error", "-i", args.vo, "-ar", str(SR), "-ac", "1", vo_polished])
            vo_dur = probe_duration(vo_polished)
            vo_vol = detect_volume(vo_polished)
            print(f"VO PASSTHROUGH (--no-polish-vo) -> {vo_polished} (dur={vo_dur:.3f}s, peak={vo_vol['max_db']} dB, mean={vo_vol['mean_db']} dB)")
        else:
            vo_dur, vo_vol = polish_vo(args.vo, vo_polished, tempo=args.pace)
            print(f"VO POLISHED -> {vo_polished} (dur={vo_dur:.3f}s, peak={vo_vol['max_db']} dB, mean={vo_vol['mean_db']} dB)")
        if args.analyze or args.timeline:
            timeline = analyze_vo_silences(vo_polished, intro_delay_s=args.intro_delay)
    else:
        ap.error("Provide --vo or --concat-beats")

    if timeline and args.timeline:
        os.makedirs(os.path.dirname(os.path.abspath(args.timeline)), exist_ok=True)
        with open(args.timeline, "w", encoding="utf-8") as f:
            json.dump(timeline, f, indent=2)
        print(f"TIMELINE -> {args.timeline} ({len(timeline['speech_segments'])} segments, {len(timeline['pauses'])} pauses)")

    if args.mix or args.events:
        events = json.load(open(args.events)) if args.events else []
        raw_dur = (vo_dur if already_delayed else vo_dur + args.intro_delay) + args.tail_pad
        if args.pad_to_int_sec:
            total_dur = float(math.ceil(raw_dur))
        elif args.pad_to_fps and args.pad_to_fps > 0:
            total_dur = math.ceil(raw_dur * args.pad_to_fps) / args.pad_to_fps
        else:
            total_dur = raw_dur
        master_wav, levels = mix_stems(
            vo_polished, args.out, total_dur, events,
            intro_delay_s=args.intro_delay, custom_bed=args.bed, already_delayed=already_delayed,
        )
        print(f"MASTER MIX -> {master_wav} (dur={levels['duration_s']:.6f}s)")
        print(
            f"MIX SUMMARY: duration_s={levels['duration_s']:.6f}, "
            f"integrated_lufs={levels['integrated_lufs']}, "
            f"true_peak_dbtp={levels['true_peak_dbtp']}, "
            f"vo_peak_db={levels['vo_peak_db']}, "
            f"sfx_peak_db={levels['sfx_peak_db']}, "
            f"ducked_bed_db={levels['ducked_bed_db']}"
        )
        print("LEVELS:", json.dumps(levels))


if __name__ == "__main__":
    main()
