#!/usr/bin/env python3
"""HK Radio ASR benchmark CLI (Phase 1: independent benchmark, no app changes)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

import metrics  # noqa: E402
import registry  # noqa: E402
import providers  # noqa: E402
import streams  # noqa: E402
import report as report_mod  # noqa: E402

RESULTS_DIR = BASE / "results"
REFERENCES_DIR = BASE / "references"
PLAYLISTS_DIR = BASE / "playlists"
CAPTURED_DIR = BASE / "captured"

DEFAULT_CLIPS = ["rthk1_120s", "talkonly_120s"]
LOCAL_SUITE = [
    "local_sensevoice",
    "local_sensevoice_streaming",
    "sensevoice_10s",
    "sensevoice_20s",
    "sensevoice_30s",
]
DEEPSEEK_SUITE = [
    "deepseek_asr_5s",
    "deepseek_asr_10s",
    "deepseek_asr_20s",
    "deepseek_asr_30s",
    "deepseek_asr_full",
]
DEEPSEEK_FLASH = "deepseek_flash_correction"


def load_reference(clip_id: str) -> dict:
    p = REFERENCES_DIR / f"{clip_id}.json"
    if not p.exists():
        return {"clip_id": clip_id, "verified": False, "text": "", "note": "No reference file"}
    return json.loads(p.read_text(encoding="utf-8"))


def _resolve(provider: str):
    """Resolve a provider alias to (registered ModelSpec, callable)."""
    fn = providers.PROVIDERS.get(provider)
    reg_id = providers.ALIAS_REGISTRY.get(provider, provider)
    spec = registry.by_id(reg_id)
    return spec, fn


def cmd_providers(_args) -> int:
    print(f"{'provider':28} {'implemented':12} {'key ready':10} model ids")
    for m in registry.MODELS:
        keys_ok = all(os.environ.get(k) for k in m.env_vars) if m.env_vars else True
        print(f"{m.id:28} {str(m.implemented):12} {str(keys_ok):10} {', '.join(m.api_model_ids)}")
    print("\nResult provider ids (aliases):")
    for alias in sorted(providers.PROVIDERS):
        print(f"  {alias}")
    print("\nAll prices/quotas were checked 2026-12-19; see registry.py for source URLs.")
    return 0


def cmd_inspect(args) -> int:
    urls = dict(streams.REPRESENTATIVE_STREAMS)
    if args.url:
        urls[args.name or "custom"] = args.url
    out = {}
    dest = PLAYLISTS_DIR / "streams_inspection.json"
    if dest.exists() and args.append:
        out = json.loads(dest.read_text(encoding="utf-8"))
    for name, url in urls.items():
        print(f"inspecting {name} ...", flush=True)
        out[name] = streams.inspect_stream(url)
    PLAYLISTS_DIR.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, info in out.items():
        if info.get("is_hls"):
            print(f"  {name}: HLS live={info.get('is_live')} seg={info.get('min_segment_s')}s "
                  f"window={info.get('live_window_s')}s pdt={info.get('program_date_time_first')}")
        else:
            print(f"  {name}: non-HLS {info.get('error') or 'continuous stream'}")
    print(f"wrote {dest}")
    return 0


def cmd_capture(args) -> int:
    url = streams.REPRESENTATIVE_STREAMS.get(args.stream, args.stream)
    out = Path(args.out) if args.out else CAPTURED_DIR / f"{args.stream}_{int(args.seconds)}s.wav"
    print(f"capturing {args.seconds}s from {url} -> {out}")
    meta = streams.capture_to_wav(url, args.seconds, out)
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0 if meta.get("ffmpeg_exit") == 0 else 1


def execute_provider(
    provider: str,
    clip_id: str,
    *,
    clip_path: Path | None = None,
    kwargs: dict | None = None,
    out_name: str | None = None,
) -> tuple[int, dict | None]:
    """Run one provider on one clip, write results/<provider>/<out_name>.json, return (exit_code, result)."""
    spec, fn = _resolve(provider)
    if spec is None and fn is None:
        print(f"unknown provider: {provider}", file=sys.stderr)
        return 2, None
    clip_path = clip_path or (CAPTURED_DIR / f"{clip_id}.wav")
    if not clip_path.exists():
        print(f"clip not found: {clip_path}", file=sys.stderr)
        return 2, None
    if fn is None:
        print(f"provider '{provider}' is registered but not implemented in providers.py yet.", file=sys.stderr)
        return 3, None
    missing = [v for v in (spec.env_vars if spec else []) if not os.environ.get(v)]
    if missing:
        print(
            f"Missing credential(s) for {provider}: {', '.join(missing)}. "
            "Add them to tools/asr-benchmark/.env (see .env.example). No request was made.",
            file=sys.stderr,
        )
        return 4, None
    t0 = time.time()
    try:
        res = fn(str(clip_path), clip_id, **(kwargs or {}))
    except Exception as e:  # noqa: BLE001
        default_model = spec.api_model_ids[0] if spec else provider
        res = providers._result(
            provider, default_model, clip_id, spec.mode if spec else "streaming_replay", "",
            error=f"{type(e).__name__}: {e}",
        )
    res["provider_id"] = provider
    res["registry_model_ids"] = spec.api_model_ids if spec else []
    res["run_at_utc"] = datetime.now(timezone.utc).isoformat()
    res["wall_s"] = round(time.time() - t0, 3)
    res["clip_path"] = str(clip_path)
    res["metrics"] = metrics.evaluate(load_reference(clip_id), res.get("raw_text", ""))
    out_dir = RESULTS_DIR / provider
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{out_name or clip_id}.json"
    dest.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {dest}")
    if res.get("error"):
        print("ERROR:", res["error"])
        return 1, res
    print("text:", (res.get("raw_text") or "")[:220])
    print("metrics:", res.get("metrics"))
    sys.stdout.flush()
    return 0, res


def cmd_run(args) -> int:
    kwargs: dict = {}
    if args.chunk_seconds:
        kwargs["chunk_seconds"] = args.chunk_seconds
    if args.context:
        kwargs["context"] = Path(args.context).read_text(encoding="utf-8") if Path(args.context).exists() else args.context
    if args.prompt:
        kwargs["prompt"] = args.prompt
    clip_path = Path(args.clip) if args.clip else None
    clip_id = args.clip_id or (clip_path.stem if clip_path else None)
    if not clip_id:
        print("specify --clip-id or --clip", file=sys.stderr)
        return 2
    code, _ = execute_provider(args.provider, clip_id, clip_path=clip_path, kwargs=kwargs)
    return code


def _result_cost_cny(res: dict | None) -> float:
    """Conservative CNY cost estimate for budget tracking."""
    if not res:
        return 0.0
    us = res.get("usage") or {}
    if res.get("provider_id", "").startswith("deepseek_asr"):
        # Use list price for budget tracking (never under-estimate).
        return float(us.get("cost_cny_list") or 0.0)
    if res.get("provider_id") == DEEPSEEK_FLASH:
        return float(us.get("cost_cny_peak") or us.get("cost_cny_idle") or 0.0)
    return 0.0


def _estimate_deepseek_suite_cny(clips: list[str]) -> float:
    # ASR: 5 modes x 120 s per clip at list price; Flash: worst-case 4k prompt + 2k output per clip at peak.
    asr = len(clips) * 5 * 120.0 * providers.DEEPSEEK_ASR_LIST_CNY_PER_HOUR / 3600.0
    flash = len(clips) * (4000 / 1e6 * 2.0 + 2000 / 1e6 * 8.0)
    return round(asr + flash, 4)


def cmd_suite(args) -> int:
    clips = [c.strip() for c in args.clips.split(",") if c.strip()] if args.clips else list(DEFAULT_CLIPS)
    for c in clips:
        if not (CAPTURED_DIR / f"{c}.wav").exists():
            print(f"clip not found: {CAPTURED_DIR / (c + '.wav')}", file=sys.stderr)
            return 2
    force = args.force
    run_local = args.suite in ("local", "all")
    run_deepseek = args.suite in ("deepseek", "all")
    total_cost = 0.0
    failures: list[str] = []

    if run_local:
        for prov in LOCAL_SUITE:
            for clip_id in clips:
                dest = RESULTS_DIR / prov / f"{clip_id}.json"
                if dest.exists() and not force:
                    print(f"skip existing {prov}/{clip_id} (use --force to rerun)")
                    continue
                print(f"== local suite: {prov} / {clip_id}", flush=True)
                code, _ = execute_provider(prov, clip_id)
                if code != 0:
                    failures.append(f"{prov}/{clip_id} (exit {code})")

    if run_deepseek:
        budget = float(args.max_cny if args.max_cny is not None else os.environ.get("DEEPSEEK_BUDGET_CNY", "1.0"))
        est = _estimate_deepseek_suite_cny(clips)
        print(f"DeepSeek suite: clips={clips}, worst-case estimate CNY {est:.4f}, budget CNY {budget:.2f}")
        if est > budget:
            print(f"ABORT: estimated worst-case cost CNY {est:.4f} exceeds budget CNY {budget:.2f}.", file=sys.stderr)
            return 5
        missing = [v for v in ("DEEPSEEK_API_KEY",) if not os.environ.get(v)]
        if missing:
            print(f"Missing credential(s): {', '.join(missing)}. No request was made.", file=sys.stderr)
            return 4

        for prov in DEEPSEEK_SUITE + [DEEPSEEK_FLASH]:
            for clip_id in clips:
                dest = RESULTS_DIR / prov / f"{clip_id}.json"
                if dest.exists() and not force:
                    print(f"skip existing {prov}/{clip_id} (use --force to rerun)")
                    continue
                if total_cost >= budget:
                    print(f"ABORT: spent/committed CNY {total_cost:.4f} reached budget CNY {budget:.2f}.")
                    failures.append(f"{prov}/{clip_id} (budget)")
                    break
                print(f"== deepseek suite: {prov} / {clip_id}", flush=True)
                code, res = execute_provider(prov, clip_id)
                total_cost += _result_cost_cny(res)
                if code != 0:
                    failures.append(f"{prov}/{clip_id} (exit {code})")
                print(f"   running estimated spend (list/peak): CNY {total_cost:.4f} / budget CNY {budget:.2f}")

    print(f"suite done. failures: {len(failures)}")
    for f in failures:
        print("  FAILED:", f)
    if run_deepseek:
        print(f"estimated DeepSeek spend this run (list/peak prices): CNY {total_cost:.4f}")
    return 1 if failures else 0


def cmd_report(_args) -> int:
    path = report_mod.generate()
    print(f"wrote {path}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("providers", help="list candidate models and credential status")
    p.set_defaults(func=cmd_providers)

    p = sub.add_parser("inspect", help="verify live stream protocols / HLS playback window")
    p.add_argument("--url")
    p.add_argument("--name")
    p.add_argument("--append", action="store_true")
    p.set_defaults(func=cmd_inspect)

    p = sub.add_parser("capture", help="capture a stream to 16k mono PCM WAV")
    p.add_argument("--stream", default="rthk1", help="preset name or URL")
    p.add_argument("--seconds", type=float, default=120)
    p.add_argument("--out")
    p.set_defaults(func=cmd_capture)

    p = sub.add_parser("run", help="run a provider on a captured clip")
    p.add_argument("--provider", required=True)
    p.add_argument("--clip", help="path to WAV clip (default: captured/<clip-id>.wav)")
    p.add_argument("--clip-id")
    p.add_argument("--mode", default="")
    p.add_argument("--chunk-seconds", type=float, default=None)
    p.add_argument("--context", help="previous transcript text or file path")
    p.add_argument("--prompt", default=None)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("suite", help="run the local and/or DeepSeek experiment matrix with budget controls")
    p.add_argument("--suite", choices=["local", "deepseek", "all"], required=True)
    p.add_argument("--clips", default=",".join(DEFAULT_CLIPS), help="comma-separated clip ids")
    p.add_argument("--force", action="store_true", help="re-run even if a result file already exists")
    p.add_argument("--max-cny", type=float, default=None, help="override DeepSeek budget (default env DEEPSEEK_BUDGET_CNY=1.0)")
    p.set_defaults(func=cmd_suite)

    p = sub.add_parser("report", help="regenerate REPORT.md from results/ and registry")
    p.set_defaults(func=cmd_report)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
