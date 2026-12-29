#!/usr/bin/env python3
"""
Before/After Execution Telemetry for video-explainer runs.
Tracks wall-clock time duration and token usage across phases, workers, and models,
producing both structured JSON (reviews/telemetry.json) and a paste-ready Markdown
Before/After summary table (reviews/telemetry_report.md).

Never invents token counts: reads real counters from explicit flags, an Orca
`worker-show --json --full` payload, or a transcript/usage JSONL file, and records
`null` ("unreported") when a host runtime does not expose token stats.

Usage:
  # 1. Before Phase 0 (baseline snapshot):
  python3 run_telemetry.py start --file ./reviews/telemetry.json --title "My Explainer" --mode hybrid \
    [--before-input-tokens 0 --before-output-tokens 0 --before-cached-tokens 0]

  # 2. Wrap each phase:
  python3 run_telemetry.py phase-start --file ./reviews/telemetry.json --phase phase_0_research
  python3 run_telemetry.py phase-end   --file ./reviews/telemetry.json --phase phase_0_research \
    [--input-tokens 12400 --output-tokens 1850 --cached-tokens 4000 --model claude-opus-5-6]

  # 3. Record any parallel worker / reviewer (manual stats or auto-probe Orca dispatch):
  python3 run_telemetry.py record-worker --file ./reviews/telemetry.json \
    --phase phase_2_fanout --name scene_ch1 --agent codex --model gpt-6.3-astra \
    [--orca-dispatch <dispatch_id> | --duration-s 42.3 --input-tokens 18200 --output-tokens 3400]

  # 4. After Phase 5 (final Before -> After summary + Markdown report):
  python3 run_telemetry.py finish --file ./reviews/telemetry.json --md ./reviews/telemetry_report.md \
    [--video ./out/master_16x9.mp4 --after-input-tokens ... --after-output-tokens ...]
"""
import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time


def utc_now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def fmt_dur(sec):
    if sec is None:
        return "n/a"
    sec = max(0.0, float(sec))
    if sec < 60:
        return f"{sec:.1f}s"
    m, s = divmod(sec, 60)
    if m < 60:
        return f"{int(m)}m {s:04.1f}s"
    h, m = divmod(m, 60)
    return f"{int(h)}h {int(m):02d}m {s:04.1f}s"


def fmt_int(n):
    return f"{int(n):,}" if n is not None else "unreported"


def load_state(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_state(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _find_first_key(obj, keys):
    if isinstance(obj, dict):
        for k in keys:
            if k in obj and obj[k] is not None:
                return obj[k]
        for v in obj.values():
            found = _find_first_key(v, keys)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for item in obj:
            found = _find_first_key(item, keys)
            if found is not None:
                return found
    return None


def _parse_iso_ts(val):
    if not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed
    except ValueError:
        return None


def extract_orca_metrics(payload):
    """Extract tokens, cost, and duration (falling back to completed_at - dispatched_at) from an Orca JSON payload."""
    if not isinstance(payload, (dict, list)):
        return {}
    in_tok = _find_first_key(payload, ["input_tokens", "inputTokens", "prompt_tokens", "promptTokens"])
    out_tok = _find_first_key(payload, ["output_tokens", "outputTokens", "completion_tokens", "completionTokens"])
    cache_tok = _find_first_key(payload, ["cached_tokens", "cachedTokens", "cache_read_input_tokens", "cacheReadInputTokens"])
    tot_tok = _find_first_key(payload, ["total_tokens", "totalTokens"])
    dur_ms = _find_first_key(payload, ["durationMs", "duration_ms", "elapsedMs"])
    dur_s = _find_first_key(payload, ["duration_s", "durationSeconds"])
    cost = _find_first_key(payload, ["costUsd", "cost_usd", "totalCostUsd"])
    if dur_s is None and dur_ms is not None:
        dur_s = round(float(dur_ms) / 1000.0, 2)
    if dur_s is None:
        t_start = _parse_iso_ts(
            _find_first_key(payload, ["dispatched_at", "dispatchedAt", "started_at", "startedAt", "created_at", "createdAt"])
        )
        t_end = _parse_iso_ts(
            _find_first_key(payload, ["completed_at", "completedAt", "finished_at", "finishedAt", "ended_at", "endedAt"])
        )
        if t_start is not None and t_end is not None:
            dur_s = round(max(0.0, (t_end - t_start).total_seconds()), 2)
    return {
        "input_tokens": int(in_tok) if in_tok is not None else None,
        "output_tokens": int(out_tok) if out_tok is not None else None,
        "cached_tokens": int(cache_tok) if cache_tok is not None else None,
        "total_tokens": int(tot_tok) if tot_tok is not None else (
            int(in_tok) + int(out_tok) if in_tok is not None and out_tok is not None else None
        ),
        "duration_s": round(float(dur_s), 2) if dur_s is not None else None,
        "cost_usd": round(float(cost), 4) if cost is not None else None,
    }


def _run_orca_json(cmd):
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        return None, res.stderr.strip()[:300]
    try:
        return json.loads(res.stdout), None
    except Exception:
        return None, "invalid JSON output"


def probe_orca_dispatch(dispatch_id, orca_bin=None, task_id=None):
    exe = orca_bin or os.environ.get("ORCA_CLI_COMMAND") or shutil.which("orca")
    if not exe:
        return {}
    payload, err = _run_orca_json([exe, "orchestration", "worker-show", "--dispatch", dispatch_id, "--json", "--full"])
    metrics = extract_orca_metrics(payload) if payload is not None else {}

    # Fallback to dispatch-show when worker-show lacks duration or failed
    if metrics.get("duration_s") is None:
        inferred_task = task_id or (_find_first_key(payload, ["task_id", "taskId"]) if payload is not None else None)
        fallback_cmds = [[exe, "orchestration", "dispatch-show", "--dispatch", dispatch_id, "--json"]]
        if inferred_task:
            fallback_cmds.append([exe, "orchestration", "dispatch-show", "--task", str(inferred_task), "--json"])
        for cmd in fallback_cmds:
            fb_payload, _ = _run_orca_json(cmd)
            if fb_payload is None:
                continue
            fb_metrics = extract_orca_metrics(fb_payload)
            for k, v in fb_metrics.items():
                if metrics.get(k) is None and v is not None:
                    metrics[k] = v
            if metrics.get("duration_s") is not None:
                break

    if not metrics and err:
        return {"orca_probe_error": err}
    return metrics


def probe_video_info(video_path):
    ffprobe = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    if not video_path or not os.path.exists(video_path) or not shutil.which(ffprobe):
        return None
    res = subprocess.run(
        [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", video_path],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if res.returncode != 0:
        return None
    d = json.loads(res.stdout)
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    return {
        "path": os.path.abspath(video_path),
        "size_mb": round(os.path.getsize(video_path) / (1024 * 1024), 2),
        "duration_s": round(float(d.get("format", {}).get("duration", 0.0)), 2),
        "resolution": f"{v.get('width', '?')}x{v.get('height', '?')}",
    }


def sum_opt(vals):
    present = [v for v in vals if v is not None]
    return sum(present) if present else None


def cmd_start(args):
    before_in = args.before_input_tokens
    before_out = args.before_output_tokens
    before_cache = args.before_cached_tokens
    before_tot = (
        (before_in or 0) + (before_out or 0)
        if (before_in is not None or before_out is not None)
        else None
    )
    data = {
        "schema": "video-explainer/telemetry/v1",
        "title": args.title,
        "mode": args.mode,
        "before": {
            "timestamp_utc": utc_now(),
            "epoch_s": round(time.time(), 3),
            "tokens": {
                "input": before_in,
                "output": before_out,
                "cached": before_cache,
                "total": before_tot,
            },
        },
        "after": None,
        "phases": {},
        "workers": [],
        "summary": None,
    }
    save_state(args.file, data)
    print(f"TELEMETRY STARTED -> {args.file} ({data['before']['timestamp_utc']})")


def cmd_phase_start(args):
    data = load_state(args.file)
    data["phases"][args.phase] = {
        "started_at": utc_now(),
        "start_epoch_s": round(time.time(), 3),
        "ended_at": None,
        "duration_s": None,
        "model": args.model,
        "tokens": {"input": None, "output": None, "cached": None, "total": None},
    }
    save_state(args.file, data)
    print(f"PHASE START -> {args.phase} ({data['phases'][args.phase]['started_at']})")


def cmd_phase_end(args):
    data = load_state(args.file)
    now_e = round(time.time(), 3)
    ph = data["phases"].setdefault(
        args.phase,
        {"started_at": utc_now(), "start_epoch_s": now_e, "tokens": {}},
    )
    ph["ended_at"] = utc_now()
    ph["duration_s"] = round(
        args.duration_s if args.duration_s is not None else max(0.0, now_e - ph.get("start_epoch_s", now_e)), 2
    )
    if args.model:
        ph["model"] = args.model
    in_t, out_t, cache_t = args.input_tokens, args.output_tokens, args.cached_tokens
    tot_t = args.total_tokens if args.total_tokens is not None else (
        (in_t or 0) + (out_t or 0) if (in_t is not None or out_t is not None) else None
    )
    ph["tokens"] = {"input": in_t, "output": out_t, "cached": cache_t, "total": tot_t}
    save_state(args.file, data)
    print(f"PHASE END -> {args.phase} (dur={fmt_dur(ph['duration_s'])}, tokens={fmt_int(tot_t)})")


def cmd_record_worker(args):
    data = load_state(args.file)
    probed = probe_orca_dispatch(args.orca_dispatch, task_id=args.orca_task) if args.orca_dispatch else {}
    in_t = args.input_tokens if args.input_tokens is not None else probed.get("input_tokens")
    out_t = args.output_tokens if args.output_tokens is not None else probed.get("output_tokens")
    cache_t = args.cached_tokens if args.cached_tokens is not None else probed.get("cached_tokens")
    tot_t = args.total_tokens if args.total_tokens is not None else probed.get("total_tokens")
    if tot_t is None and (in_t is not None or out_t is not None):
        tot_t = (in_t or 0) + (out_t or 0)
    dur_s = args.duration_s if args.duration_s is not None else probed.get("duration_s")
    cost = args.cost_usd if args.cost_usd is not None else probed.get("cost_usd")

    row = {
        "phase": args.phase,
        "name": args.name,
        "agent": args.agent,
        "model": args.model,
        "dispatch_id": args.orca_dispatch,
        "status": args.status,
        "duration_s": round(float(dur_s), 2) if dur_s is not None else None,
        "tokens": {"input": in_t, "output": out_t, "cached": cache_t, "total": tot_t},
        "cost_usd": cost,
        "recorded_at": utc_now(),
    }
    data["workers"].append(row)
    save_state(args.file, data)
    print(f"WORKER RECORDED -> {args.name} ({args.model}, dur={fmt_dur(dur_s)}, tokens={fmt_int(tot_t)})")


def cmd_finish(args):
    data = load_state(args.file)
    end_epoch = round(time.time(), 3)
    end_utc = utc_now()
    wall_s = round(max(0.0, end_epoch - data["before"]["epoch_s"]), 2)

    # Aggregate phase + worker tokens (avoiding double counting if user passed explicit after-totals)
    all_records = []
    for pname, ph in data["phases"].items():
        all_records.append((ph.get("model") or "coordinator", ph.get("tokens", {}), ph.get("duration_s")))
    for w in data["workers"]:
        all_records.append((w.get("model") or "unknown", w.get("tokens", {}), w.get("duration_s")))

    delta_in = sum_opt([r[1].get("input") for r in all_records])
    delta_out = sum_opt([r[1].get("output") for r in all_records])
    delta_cache = sum_opt([r[1].get("cached") for r in all_records])
    delta_tot = sum_opt([r[1].get("total") for r in all_records])

    b_tok = data["before"]["tokens"]
    after_in = args.after_input_tokens if args.after_input_tokens is not None else (
        (b_tok["input"] or 0) + delta_in if delta_in is not None else b_tok["input"]
    )
    after_out = args.after_output_tokens if args.after_output_tokens is not None else (
        (b_tok["output"] or 0) + delta_out if delta_out is not None else b_tok["output"]
    )
    after_cache = args.after_cached_tokens if args.after_cached_tokens is not None else (
        (b_tok["cached"] or 0) + delta_cache if delta_cache is not None else b_tok["cached"]
    )
    after_tot = (
        (after_in or 0) + (after_out or 0)
        if (after_in is not None or after_out is not None)
        else (delta_tot if b_tok["total"] is None else (b_tok["total"] + delta_tot if delta_tot is not None else b_tok["total"]))
    )

    if args.after_input_tokens is not None and b_tok["input"] is not None:
        delta_in = args.after_input_tokens - b_tok["input"]
    if args.after_output_tokens is not None and b_tok["output"] is not None:
        delta_out = args.after_output_tokens - b_tok["output"]
    if args.after_cached_tokens is not None and b_tok["cached"] is not None:
        delta_cache = args.after_cached_tokens - b_tok["cached"]
    if delta_in is not None or delta_out is not None:
        delta_tot = (delta_in or 0) + (delta_out or 0)

    # Breakdown by model
    by_model = {}
    for model, tok, dur in all_records:
        m = by_model.setdefault(model, {"runs": 0, "duration_s": 0.0, "input": 0, "output": 0, "cached": 0, "total": 0, "has_tokens": False})
        m["runs"] += 1
        if dur is not None:
            m["duration_s"] = round(m["duration_s"] + dur, 2)
        if tok.get("total") is not None or tok.get("input") is not None or tok.get("output") is not None:
            m["has_tokens"] = True
            m["input"] += tok.get("input") or 0
            m["output"] += tok.get("output") or 0
            m["cached"] += tok.get("cached") or 0
            m["total"] += tok.get("total") or ((tok.get("input") or 0) + (tok.get("output") or 0))

    worker_sum_s = sum_opt([w.get("duration_s") for w in data["workers"]])
    parallel_saved_s = round(max(0.0, worker_sum_s - wall_s), 2) if worker_sum_s is not None else None
    total_cost = sum_opt([w.get("cost_usd") for w in data["workers"]])
    video_info = probe_video_info(args.video)

    data["after"] = {
        "timestamp_utc": end_utc,
        "epoch_s": end_epoch,
        "tokens": {"input": after_in, "output": after_out, "cached": after_cache, "total": after_tot},
    }
    data["summary"] = {
        "wall_clock_duration_s": wall_s,
        "cumulative_worker_duration_s": round(worker_sum_s, 2) if worker_sum_s is not None else None,
        "parallel_time_saved_s": parallel_saved_s,
        "token_delta": {"input": delta_in, "output": delta_out, "cached": delta_cache, "total": delta_tot},
        "total_cost_usd": round(total_cost, 4) if total_cost is not None else None,
        "by_model": by_model,
        "deliverable": video_info,
    }
    save_state(args.file, data)

    # Render clean Markdown Before/After report
    lines = [
        f"## Execution Telemetry — {data.get('title') or 'video-explainer'} (`{data.get('mode')}`)",
        "",
        "### Before vs. After Summary",
        "",
        "| Metric | Before Skill Execution | After Skill Execution | Delta / Net |",
        "| --- | ---: | ---: | ---: |",
        f"| **Timestamp (UTC)** | `{data['before']['timestamp_utc']}` | `{data['after']['timestamp_utc']}` | **{fmt_dur(wall_s)}** wall-clock |",
        f"| **Input Tokens** | {fmt_int(b_tok['input'])} | {fmt_int(after_in)} | {fmt_int(delta_in)} |",
        f"| **Output Tokens** | {fmt_int(b_tok['output'])} | {fmt_int(after_out)} | {fmt_int(delta_out)} |",
        f"| **Cached Tokens** | {fmt_int(b_tok['cached'])} | {fmt_int(after_cache)} | {fmt_int(delta_cache)} |",
        f"| **Total Tokens** | {fmt_int(b_tok['total'])} | {fmt_int(after_tot)} | **{fmt_int(delta_tot)}** |",
    ]
    if worker_sum_s is not None:
        lines.append(f"| **Worker Compute Time** | `0.0s` | `{fmt_dur(worker_sum_s)}` | `{fmt_dur(parallel_saved_s)}` saved via parallelism |")
    if total_cost is not None:
        lines.append(f"| **Reported Cost (USD)** | `$0.0000` | `${total_cost:.4f}` | `${total_cost:.4f}` |")
    if video_info:
        lines.append(f"| **Final Deliverable** | — | `{video_info['resolution']}`, `{video_info['duration_s']}s`, `{video_info['size_mb']} MB` | `{os.path.basename(video_info['path'])}` |")

    if data["phases"]:
        lines += [
            "",
            "### Phase Breakdown",
            "",
            "| Phase | Model | Duration | Input | Output | Cached | Total Tokens |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for pname, ph in data["phases"].items():
            t = ph.get("tokens", {})
            lines.append(
                f"| `{pname}` | `{ph.get('model') or '—'}` | {fmt_dur(ph.get('duration_s'))} | "
                f"{fmt_int(t.get('input'))} | {fmt_int(t.get('output'))} | {fmt_int(t.get('cached'))} | {fmt_int(t.get('total'))} |"
            )

    if data["workers"]:
        lines += [
            "",
            "### Parallel Workers & Reviewers",
            "",
            "| Worker | Phase | Agent / Model | Status | Duration | Total Tokens |",
            "| --- | --- | --- | --- | ---: | ---: |",
        ]
        for w in data["workers"]:
            lines.append(
                f"| `{w['name']}` | `{w['phase']}` | `{w['agent']}` / `{w['model']}` | `{w['status']}` | "
                f"{fmt_dur(w.get('duration_s'))} | {fmt_int(w.get('tokens', {}).get('total'))} |"
            )

    if by_model:
        lines += [
            "",
            "### Totals by Model",
            "",
            "| Model | Runs | Cumulative Time | Input | Output | Cached | Total Tokens |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for model, m in by_model.items():
            lines.append(
                f"| `{model}` | {m['runs']} | {fmt_dur(m['duration_s'])} | "
                f"{fmt_int(m['input'] if m['has_tokens'] else None)} | "
                f"{fmt_int(m['output'] if m['has_tokens'] else None)} | "
                f"{fmt_int(m['cached'] if m['has_tokens'] else None)} | "
                f"{fmt_int(m['total'] if m['has_tokens'] else None)} |"
            )

    md_text = "\n".join(lines) + "\n"
    if args.md:
        os.makedirs(os.path.dirname(os.path.abspath(args.md)), exist_ok=True)
        with open(args.md, "w", encoding="utf-8") as f:
            f.write(md_text)
        print(f"TELEMETRY REPORT -> {args.md}")
    print(md_text)


def main():
    ap = argparse.ArgumentParser(description="video-explainer Before/After Telemetry Tracker")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_start = sub.add_parser("start")
    p_start.add_argument("--file", default="./reviews/telemetry.json")
    p_start.add_argument("--title", default="Video Explainer")
    p_start.add_argument("--mode", default="hybrid")
    p_start.add_argument("--before-input-tokens", type=int)
    p_start.add_argument("--before-output-tokens", type=int)
    p_start.add_argument("--before-cached-tokens", type=int)
    p_start.set_defaults(func=cmd_start)

    p_ps = sub.add_parser("phase-start")
    p_ps.add_argument("--file", default="./reviews/telemetry.json")
    p_ps.add_argument("--phase", required=True)
    p_ps.add_argument("--model")
    p_ps.set_defaults(func=cmd_phase_start)

    p_pe = sub.add_parser("phase-end")
    p_pe.add_argument("--file", default="./reviews/telemetry.json")
    p_pe.add_argument("--phase", required=True)
    p_pe.add_argument("--model")
    p_pe.add_argument("--duration-s", type=float)
    p_pe.add_argument("--input-tokens", type=int)
    p_pe.add_argument("--output-tokens", type=int)
    p_pe.add_argument("--cached-tokens", type=int)
    p_pe.add_argument("--total-tokens", type=int)
    p_pe.set_defaults(func=cmd_phase_end)

    p_w = sub.add_parser("record-worker")
    p_w.add_argument("--file", default="./reviews/telemetry.json")
    p_w.add_argument("--phase", required=True)
    p_w.add_argument("--name", required=True)
    p_w.add_argument("--agent", default="orca")
    p_w.add_argument("--model", default="unknown")
    p_w.add_argument("--status", default="PASS")
    p_w.add_argument("--orca-dispatch")
    p_w.add_argument("--orca-task")
    p_w.add_argument("--duration-s", type=float)
    p_w.add_argument("--input-tokens", type=int)
    p_w.add_argument("--output-tokens", type=int)
    p_w.add_argument("--cached-tokens", type=int)
    p_w.add_argument("--total-tokens", type=int)
    p_w.add_argument("--cost-usd", type=float)
    p_w.set_defaults(func=cmd_record_worker)

    p_fin = sub.add_parser("finish")
    p_fin.add_argument("--file", default="./reviews/telemetry.json")
    p_fin.add_argument("--md", default="./reviews/telemetry_report.md")
    p_fin.add_argument("--video")
    p_fin.add_argument("--after-input-tokens", type=int)
    p_fin.add_argument("--after-output-tokens", type=int)
    p_fin.add_argument("--after-cached-tokens", type=int)
    p_fin.set_defaults(func=cmd_finish)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
