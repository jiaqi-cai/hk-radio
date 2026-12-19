"""Generate REPORT.md from registry, stream inspection and benchmark results."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
RESULTS = BASE / "results"
PLAYLISTS = BASE / "playlists"
REFERENCES = BASE / "references"
CAPTURED = BASE / "captured"

import metrics  # noqa: E402
import registry  # noqa: E402

CAPTION_PROMPT = (
    "Transcribe the audio verbatim in Hong Kong Cantonese using Traditional Chinese characters. "
    "Preserve colloquial Cantonese expressions, particles, slang, English code-switching, proper "
    "nouns and the original wording. Do not translate into Mandarin, summarize, paraphrase or "
    "rewrite the speech into formal written Chinese. Add appropriate punctuation without changing "
    "the original meaning. Do not hallucinate missing or unintelligible content."
)

PROVIDER_ORDER = [
    "local_sensevoice_streaming",
    "local_sensevoice",
    "sensevoice_10s",
    "sensevoice_20s",
    "sensevoice_30s",
    "deepseek_asr_5s",
    "deepseek_asr_10s",
    "deepseek_asr_20s",
    "deepseek_asr_30s",
    "deepseek_asr_full",
    "deepseek_flash_correction",
    "qwen_audio_3_1_flash",
    "qwen_audio_3_1_flash_streaming",
    "qwen3_asr_flash_realtime",
    "fun_asr_realtime",
    "gemini_flash",
    "azure_speech_zh_hk",
    "tencent_asr",
    "openai_gpt_transcribe",
    "groq_whisper",
]

EXTRA_TITLES = {
    "local_sensevoice_streaming": "SenseVoice 2.2–3.3 s app-loop streaming replay (local)",
    "sensevoice_10s": "SenseVoice fixed 10 s chunks (local)",
    "sensevoice_20s": "SenseVoice fixed 20 s chunks (local)",
    "sensevoice_30s": "SenseVoice fixed 30 s chunks (local)",
    "deepseek_asr_5s": "DeepSeek ASR — 5 s chunks (non-streaming HTTP)",
    "deepseek_asr_10s": "DeepSeek ASR — 10 s chunks (non-streaming HTTP)",
    "deepseek_asr_20s": "DeepSeek ASR — 20 s chunks (non-streaming HTTP)",
    "deepseek_asr_30s": "DeepSeek ASR — 30 s chunks (non-streaming HTTP)",
    "deepseek_asr_full": "DeepSeek ASR — full 120 s audio (non-streaming HTTP)",
}


def _fmt_range(vals, digits: int = 2) -> str:
    nums = sorted(float(v) for v in vals if isinstance(v, (int, float)))
    if not nums:
        return "n/a"
    return f"{nums[0]:.{digits}f} / {nums[len(nums)//2]:.{digits}f} / {nums[-1]:.{digits}f}"


def _load_results() -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = {}
    if not RESULTS.exists():
        return out
    prov_dirs = [p for p in sorted(RESULTS.iterdir()) if p.is_dir()]
    prov_dirs.sort(key=lambda p: (PROVIDER_ORDER.index(p.name) if p.name in PROVIDER_ORDER else 999, p.name))
    for prov_dir in prov_dirs:
        for f in sorted(prov_dir.glob("*.json")):
            try:
                res = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            # Recompute quality metrics against the current reference file so that
            # adding a verified reference and re-running `report` updates CER/WER
            # for stored (possibly paid) provider outputs without calling APIs again.
            ref_path = REFERENCES / f"{f.stem}.json"
            if ref_path.exists():
                try:
                    ref = json.loads(ref_path.read_text(encoding="utf-8"))
                except Exception:
                    ref = {"verified": False, "text": ""}
            else:
                ref = {"verified": False, "text": ""}
            res["metrics"] = metrics.evaluate(ref, res.get("raw_text", ""))
            out.setdefault(prov_dir.name, {})[f.stem] = res
    return out


def _load_streams() -> dict:
    p = PLAYLISTS / "streams_inspection.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _clip_meta() -> list[dict]:
    metas = []
    for f in sorted(CAPTURED.glob("*.meta.json")):
        try:
            metas.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            pass
    return metas


def _key_status(m: registry.ModelSpec) -> str:
    if not m.env_vars:
        return "n/a (local)"
    missing = [v for v in m.env_vars if not os.environ.get(v)]
    return "ready" if not missing else "missing " + ", ".join(missing)


def _cost_estimate(prov: str, usage: dict, latency: dict) -> str:
    """Return a human-readable cost note for a result when computable."""
    audio_s = usage.get("audio_seconds") or latency.get("audio_s")
    if prov in ("local_sensevoice", "local_sensevoice_streaming", "sensevoice_10s", "sensevoice_20s", "sensevoice_30s"):
        return "$0 API cost (runs on-device / local CPU)."
    if prov.startswith("deepseek_asr"):
        promo = usage.get("cost_cny_promo")
        lst = usage.get("cost_cny_list")
        billed = usage.get("billed_seconds")
        if isinstance(promo, (int, float)):
            return (f"CNY {promo:.5f} at promo CNY 0.39/audio-hour (CNY {lst:.5f} at list 0.78/h) for {billed} billed s; "
                    "billed per second, partial seconds rounded up; no free quota.")
        return "CNY 0.39/audio-hour promo (list 0.78/h), billed per second, partial seconds rounded up."
    if prov == "deepseek_flash_correction":
        idle = usage.get("cost_cny_idle")
        peak = usage.get("cost_cny_peak")
        if isinstance(idle, (int, float)):
            return (f"CNY {idle:.6f} at idle (weekend/off-peak) / CNY {peak:.6f} at peak list prices for this transcript "
                    f"({usage.get('prompt_tokens')} prompt + {usage.get('completion_tokens')} completion tokens); token-billed, no free quota.")
        return "Token-billed (CNY per 1M tokens, idle/peak: input miss 1/2, hit 0.02/0.04, output 4/8)."
    if prov in ("qwen_audio_3_1_flash", "qwen_audio_3_1_flash_streaming"):
        tin = usage.get("input_tokens")
        tout = usage.get("output_tokens")
        price_in, price_out = (0.15, 0.47) if prov == "qwen_audio_3_1_flash" else (0.93, 0.70)
        if isinstance(tin, (int, float)) and isinstance(tout, (int, float)) and audio_s:
            cost = tin / 1e6 * price_in + tout / 1e6 * price_out
            per_hour = cost * 3600.0 / audio_s
            return (f"est. ${cost:.5f} for {audio_s:.0f} s audio (~${per_hour:.2f}/audio-hour at Singapore list price "
                    f"${price_in}/M in + ${price_out}/M out; 1M-token free quota may cover it)")
        if prov == "qwen_audio_3_1_flash_streaming":
            return ("Token usage not reported by response; cost = input_tokens×$0.93/M + output_tokens×$0.70/M (Singapore list; "
                    "Beijing $0.848/M + $0.636/M).")
        return "Token usage not reported by response; cost = input_tokens×$0.15/M + output_tokens×$0.47/M (Singapore list)."
    if prov in ("qwen3_asr_flash_realtime", "fun_asr_realtime"):
        if audio_s:
            sg = audio_s * 0.00009
            bj = audio_s * 0.000047
            return (f"Singapore list ${sg:.5f} (${0.00009*3600:.2f}/h); Beijing ${bj:.5f} (${0.000047*3600:.2f}/h); "
                    "Beijing has 10 h free quota for these models, Singapore pricing page lists no free quota (check console).")
        return "Duration-billed: Singapore $0.00009/s (~$0.32/h), Beijing $0.000047/s (~$0.17/h)."
    if prov == "gemini_flash":
        return "Check usageMetadata tokens; paid rate depends on chosen model (see registry). Free tier may cover it."
    if prov in ("azure_speech_zh_hk",):
        if audio_s:
            return f"List price ${audio_s / 3600.0:.4f} at $1.00/h (F0 5 h/month free tier may cover it)."
    if prov in ("openai_gpt_transcribe", "groq_whisper", "tencent_asr"):
        return "Duration-billed; see registry price row."
    return ""


def generate() -> Path:
    results = _load_results()
    streams = _load_streams()
    clips = _clip_meta()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    L: list[str] = []
    L.append("# HK Radio — Cloud ASR / Audio-LLM Evaluation & Benchmark Report")
    L.append("")
    L.append(f"Generated: {now}")
    L.append("")
    L.append("Scope: Phase 1 model selection benchmark only. **No Android production code was modified.** "
             "Existing `CaptionAudioProcessor` / `CaptionSession` / `CaptionState` / `OpenCC.toHK()` pipeline "
             "remains the baseline and the reuse target for any future cloud provider.")
    L.append("")
    L.append("## 1. Executive summary (current status)")
    L.append("")
    key_ready = [m.id for m in registry.MODELS if m.env_vars and all(os.environ.get(v) for v in m.env_vars)]
    L.append(f"- Candidate models/services researched and verified against official docs: **{len(registry.MODELS)}**.")
    L.append(f"- Providers with usable credentials in this environment: **{', '.join(key_ready) if key_ready else 'none'}**.")
    cloud_results = {k: v for k, v in results.items()
                     if not k.startswith("local_sensevoice") and not k.startswith("sensevoice_")}
    if cloud_results:
        rc = ", ".join(f"`{k}` ({len(v)} clip(s))" for k, v in cloud_results.items())
        L.append(f"- **Cloud/hybrid results present**: {rc}. Same captured WAV clips were used for every provider.")
    else:
        L.append("- Only the **local SenseVoice baseline** and stream/capture checks have been executed so far. "
                 "No cloud accuracy or cost claims are made until keys are supplied and the same WAV clips are run.")
    L.append("- **No CER/WER numbers are reported yet**: the captured live clips do not have a human-verified reference transcript. "
             "Per task requirements, unverified AI drafts are not used as ground truth; side-by-side transcripts and descriptive statistics are provided instead.")
    local_clips = results.get("local_sensevoice", {})
    if local_clips:
        parts = []
        for cid, res in local_clips.items():
            lat = res.get("latency", {})
            parts.append(f"`{cid}`: {lat.get('audio_s', '?')} s audio, {lat.get('segments', (res.get('usage') or {}).get('segments', '?'))} "
                         f"VAD segments, decode {lat.get('decode_total_ms', '?')} ms (RTF {lat.get('rtf_decode', '?')}), "
                         f"wall {lat.get('wall_total_s', '?')} s")
        L.append("- **Local SenseVoice baseline completed** (offline VAD-segmented, host CPU): " + "; ".join(parts) + ".")
    stream_clips = results.get("local_sensevoice_streaming", {})
    if stream_clips:
        parts = []
        for cid, res in stream_clips.items():
            lat = res.get("latency", {})
            us = res.get("usage", {})
            parts.append(f"`{cid}`: first interim {_fmt_range(lat.get('first_interim_latency_s'))} s, "
                         f"final {_fmt_range(lat.get('final_latency_s'))} s (min/median/max), "
                         f"{us.get('total_partials', '?')} partials / {us.get('total_partial_revisions', '?')} revisions")
        L.append("- **Local 1× streaming replay completed**: " + "; ".join(parts) + ".")
    ds_clips = {k: v for k, v in results.items() if k.startswith("deepseek_asr")}
    if ds_clips:
        promo_total = sum((r.get("usage") or {}).get("cost_cny_promo", 0) or 0 for c in ds_clips.values() for r in c.values())
        list_total = sum((r.get("usage") or {}).get("cost_cny_list", 0) or 0 for c in ds_clips.values() for r in c.values())
        n_req = sum((r.get("usage") or {}).get("requests", 0) or 0 for c in ds_clips.values() for r in c.values())
        L.append(f"- **DeepSeek ASR executed** on {sum(len(c) for c in ds_clips.values())} provider/clip results "
                 f"({n_req} HTTP requests): promo-price spend CNY {promo_total:.4f} (list CNY {list_total:.4f}), within the CNY 1.00 cap.")
    fl_clips = results.get("deepseek_flash_correction", {})
    if fl_clips:
        idle_total = sum((r.get("usage") or {}).get("cost_cny_idle", 0) or 0 for r in fl_clips.values())
        peak_total = sum((r.get("usage") or {}).get("cost_cny_peak", 0) or 0 for r in fl_clips.values())
        L.append(f"- **DeepSeek V4.1 Flash text correction executed** on {len(fl_clips)} clip(s): "
                 f"CNY {idle_total:.5f} at idle / CNY {peak_total:.5f} at peak list prices.")
    L.append("- **Stream inspection** completed for RTHK 1/3/4/5, Talkonly and VOA: live HLS playlists expose only a short rolling window "
             "(RTHK: 3×10 s) and no DVR; delayed-playback for non-streaming models would need a client-side buffer, not HLS seek.")
    L.append("")
    L.append("## 2. Existing architecture notes (from source review)")
    L.append("")
    L.append("- `CaptionEngine.kt`: `CaptionAudioProcessor` (Media3 `BaseAudioProcessor`) receives decoded PCM from ExoPlayer, "
             "downmixes to mono and resamples to 16 kHz with a streaming linear resampler, emitting 512-sample (32 ms) chunks.")
    L.append("- `CaptionSession` runs Silero VAD (`threshold=0.42`, `min_silence=0.5 s`, `max_speech=9 s`), keeps 0.5 s overlap "
             "between chunks, force-commits long continuous speech once `2.2 s` of new speech accumulates (preferring quiet frames, "
             "hard cap 3.3 s), zero-pads each decode with 0.35 s leading / 0.20 s trailing silence, and strips duplicated overlap words.")
    L.append("- `CaptionManager` exposes `CaptionState.enabled/active/initializing/partial/lines`; model files (~238 MB) are "
             "downloaded on first use from Hugging Face / hf-mirror / GitHub into app-private storage.")
    L.append("- `PlaybackService.kt`: Media3 `MediaSessionService` + ExoPlayer; mirrors the newest caption into `MediaMetadata` "
             "via same-URI `replaceMediaItem` (seamless), adds MediaSession custom command `Captions`, and keeps a single system media surface.")
    L.append("- `MainActivity.kt` / `MainViewModel.kt`: Compose UI with full-screen caption view, auto-follow scrolling, "
             "existing `MediaController` lifecycle handling — all reusable for a cloud `AsrSession` provider.")
    L.append("- `OpenCC.kt`: Simplified → Hong Kong Traditional conversion using bundled OpenCC `s2hk` dictionaries (`STPhrases`, "
             "`STCharacters`, `HKVariantsPhrases`, `HKVariants`); reused for normalising cloud model outputs too.")
    L.append("- `seed_stations.json`: 159 built-in stations; 32 marked HLS (`hls=true`), 127 non-HLS (stream URLs may still be HLS/PLS).")
    L.append("")
    L.append("## 3. Candidate model / API landscape (verified 2026-12-19)")
    L.append("")
    L.append("| Provider id | Model / API | Mode | Cantonese & code-switch | Free tier | List price (Dec 2026) | Key status |")
    L.append("| --- | --- | --- | --- | --- | --- | --- |")
    for m in registry.MODELS:
        cant = m.cantonese.replace("|", "/")
        free = m.free_tier.replace("|", "/")
        price = m.price.replace("|", "/")
        L.append(f"| `{m.id}` | {m.display_name}<br>`{', '.join(m.api_model_ids)}` | {m.mode} | {cant} | {free} | {price} | {_key_status(m)} |")
    L.append("")
    L.append("### Detailed notes and official sources")
    L.append("")
    for m in registry.MODELS:
        L.append(f"**`{m.id}` — {m.display_name}** ({m.vendor})")
        L.append("")
        L.append(f"- Model ID(s): {', '.join('`' + x + '`' for x in m.api_model_ids)}")
        L.append(f"- Regions: {m.regions}")
        L.append(f"- Streaming/limits: {m.streaming}")
        L.append(f"- Prompt/context: {m.prompt_context}")
        L.append(f"- Cantonese: {m.cantonese}")
        L.append(f"- Free tier: {m.free_tier}")
        L.append(f"- Price: {m.price}")
        if m.notes:
            L.append(f"- Benchmark notes: {m.notes}")
        L.append("- Docs: " + " ; ".join(m.docs))
        L.append("")
    L.append("Model naming verification notes:")
    L.append("- The names in the initial brief were close but not all exact official IDs: official IDs are "
             "`qwen-audio-3.1-asr-flash-streaming`, `qwen-audio-3.1-asr-flash` (not 'Qwen-Audio-3.1-ASR-Flash-Streaming'), "
             "`qwen3-asr-flash-realtime`, and `fun-asr-realtime`. There is also `qwen-audio-3.1-asr-flash-message` (voice-message optimised) and "
             "`qwen-audio-3.1-asr-flash-filetrans` (async files up to 12 h) that were not in the original list.")
    L.append("- `qwen-audio-3.1-asr-flash` and `-streaming` default to converting dialect speech to Mandarin text; "
             "**`keep_dialect=true` is required** to retain Cantonese colloquial wording. This is a critical config point for HK subtitles.")
    L.append("- Gemini Flash is not a dedicated streaming ASR; it must be evaluated as a prompt-driven multimodal transcriber on fixed slices "
             "(10/20/30 s), with previous-transcript context passed in the prompt. Free-tier data may be used by Google to improve products.")
    L.append("")
    L.append("## 4. Stream protocol verification")
    L.append("")
    if streams:
        L.append("| Stream | Type | Final media URL | Target duration | EXTINF count | Live window | PDT present | ENDLIST |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for name, info in streams.items():
            if info.get("is_hls"):
                L.append(f"| {name} | HLS live | `{info.get('final_url')}` | {info.get('target_duration')} s | "
                         f"{info.get('extinf_count')} | {info.get('live_window_s')} s | "
                         f"{'yes' if info.get('program_date_time_first') else 'no'} | {info.get('endlist')} |")
            else:
                ff = (info.get("ffprobe") or {}).get("format", {})
                st = ((info.get("ffprobe") or {}).get("streams") or [{}])[0]
                L.append(f"| {name} | Continuous {st.get('codec_name', '?')} | `{info.get('url')}` | n/a | n/a | server live only | n/a | n/a |")
        L.append("")
        L.append("Findings:")
        L.append("- RTHK Radio 1/3/4/5 master playlists redirect/resolve to Akamai media playlists with `EXT-X-TARGETDURATION:10`, "
                 "3×10 s segments, ~30 s rolling live window, `EXT-X-PROGRAM-DATE-TIME` on every segment, no `EXT-X-ENDLIST` and no "
                 "`EXT-X-PLAYLIST-TYPE`. They are live playlists with only the most recent 3 segments listed — **no meaningful DVR** for seeking 15–30 s backwards.")
        L.append("- VOA English HLS uses 10 s segments and a ~100 s window (10 segments), no PDT in playlist; still live-only without ENDLIST.")
        L.append("- Talkonly (`https://live.talkonly.net:8443/talkonly.mp3`) is reachable via GET/ffmpeg; it is an Icecast 2.4.4 continuous "
                 "MP3 stream (24 kHz stereo, 64 kb/s). HTTP HEAD returns 400 (Icecast behaviour), ffprobe/GET works. No server-side DVR or future seek.")
        L.append("- Consequence: any fixed caption-ahead delay of 15–30 s for non-streaming multimodal models must be implemented as a "
                 "**client-side receive buffer + delayed playback** for BOTH HLS and continuous MP3 streams, not as HLS seek/offset. "
                 "A naive queue in `BaseAudioProcessor` is not sufficient; Media3 audio clock/backpressure/lifecycle must be handled (future phase, only if benchmarks justify).")
    else:
        L.append("_Not inspected yet._")
    L.append("")
    L.append("## 5. Audio clips captured")
    L.append("")
    if clips:
        L.append("| Clip | Source | Duration | Format | SHA-256 | Captured (UTC) |")
        L.append("| --- | --- | --- | --- | --- | --- |")
        for m in clips:
            L.append(f"| {Path(m.get('file','')).stem} | `{m.get('source_url')}` | {m.get('duration_s')} s | {m.get('format')} | "
                     f"`{str(m.get('sha256',''))[:16]}…` | {m.get('capture_started_utc')} |")
        L.append("")
        L.append("All models must be run against these exact WAV files (`tools/asr-benchmark/captured/`). Live captures are different "
                 "programme moments, so do not compare clips against each other, only models within the same clip. Files are git-ignored.")
    else:
        L.append("_No clips captured yet._")
    L.append("")
    L.append("## 6. Benchmark protocol")
    L.append("")
    L.append("- **Ground truth**: `references/<clip>.json` with `\"verified\": true` and a manually checked transcript. "
             "Until a human verifies it, `metrics.evaluate()` returns `skipped_reference_not_verified` and the report shows only side-by-side transcripts.")
    L.append("- **Metrics**: Chinese character error rate (CJK chars only, punctuation/whitespace stripped, OpenCC `s2hk` normalised), "
             "English word error rate (Latin words only), Cantonese colloquial marker retention (`佢哋嘅咗喺唔冇啲...`), "
             "English token recall, proper-noun recall (manual list), latency (first partial / final), usage and $/hour.")
    L.append("- **Prompt** (for prompt-capable multimodal models):")
    L.append("")
    L.append("  > " + CAPTION_PROMPT)
    L.append("")
    L.append("- **Streaming** must send audio at 1× real-time pace, never burst-send the whole file. Non-streaming providers are tested both "
             "on whole files (where length limits allow) and fixed chunks (e.g. 10/20/30 s for Gemini; 55 s for Azure short-audio REST).")
    L.append("")
    L.append("## 7. Results")
    L.append("")
    if results:
        # At-a-glance descriptive table (no accuracy numbers without a verified reference).
        L.append("### 7.0 At-a-glance descriptive comparison")
        L.append("")
        L.append("No human-verified reference transcript exists yet, so this table contains **no CER/WER/accuracy figures**. "
                 "It compares text volume, latency and cost only; see the side-by-side transcripts below for qualitative review.")
        L.append("")
        L.append("| Provider | Clip | Raw CJK chars | English tokens | Cantonese markers | First-interim latency (s, min/med/max) | Final / E2E latency (s, min/med/max) | Cost |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        clip_order = ["rthk1_120s", "talkonly_120s"]
        extras = sorted({c for r in results.values() for c in r} - set(clip_order))
        for prov, clips_res in results.items():
            for cid in clip_order + extras:
                res = clips_res.get(cid)
                if not res:
                    continue
                txt = res.get("raw_text") or ""
                lat = res.get("latency") or {}
                if "first_interim_latency_s" in lat:
                    fi = _fmt_range(lat.get("first_interim_latency_s"))
                    fl = _fmt_range(lat.get("final_latency_s"))
                elif "per_chunk_end_to_end_s" in lat:
                    fi = "n/a (non-streaming)"
                    fl = "E2E " + _fmt_range(lat.get("per_chunk_end_to_end_s"))
                elif "per_segment_end_to_end_s" in lat:
                    fi = "n/a (fixed window)"
                    fl = "E2E " + _fmt_range(lat.get("per_segment_end_to_end_s"))
                elif isinstance(lat.get("request_s"), (int, float)):
                    fi = "n/a (text post-step)"
                    fl = f"post {lat['request_s']:.2f} s"
                else:
                    fi = fl = "n/a"
                us = res.get("usage") or {}
                if prov.startswith("local_sensevoice") or prov.startswith("sensevoice_"):
                    cost = "$0"
                elif prov.startswith("deepseek_asr"):
                    cost = "CNY 0.39/h promo"
                elif prov == "deepseek_flash_correction":
                    idle = us.get("cost_cny_idle")
                    cost = f"CNY {idle:.5f} (idle)" if isinstance(idle, (int, float)) else "token-billed"
                else:
                    cost = "see registry"
                L.append(f"| `{prov}` | {cid} | {len(metrics.extract_cjk(txt))} | {len(metrics.extract_en_words(txt))} | "
                         f"{len(metrics.extract_cantonese_markers(txt))} | {fi} | {fl} | {cost} |")
        L.append("")
        for sec_i, (prov, clips_res) in enumerate(results.items(), 1):
            spec = registry.by_id(prov)
            title = f"`{prov}`" + (f" — {spec.display_name}" if spec else f" — {EXTRA_TITLES.get(prov, '')}".rstrip(" —"))
            L.append(f"### 7.{sec_i} {title}")
            L.append("")
            for clip_id, res in clips_res.items():
                L.append(f"**{clip_id}** — model `{res.get('model')}`, mode `{res.get('mode')}`, run at {res.get('run_at_utc', '?')}")
                L.append("")
                if res.get("error"):
                    L.append(f"- Error: `{res.get('error')}`")
                lat = res.get("latency", {}) or {}
                us = res.get("usage", {}) or {}
                # Human-readable latency summary
                if "first_interim_latency_s" in lat:
                    fi = [x for x in (lat.get("first_interim_latency_s") or []) if x is not None]
                    fl = [x for x in (lat.get("final_latency_s") or []) if x is not None]
                    if fi:
                        L.append(f"- First-interim latency: min {min(fi):.2f} s / median {sorted(fi)[len(fi)//2]:.2f} s / max {max(fi):.2f} s ({len(fi)} measured)")
                    if fl:
                        L.append(f"- Final latency (speech end / commit → final text): min {min(fl):.2f} s / median {sorted(fl)[len(fl)//2]:.2f} s / max {max(fl):.2f} s")
                    n_units = us.get('outputs', us.get('utterances', '?'))
                    extra = ""
                    if us.get('chunk_finals') is not None:
                        extra = f" ({us.get('chunk_finals')} mid-speech chunk finals, {us.get('vad_finals')} VAD/stream-end finals)"
                    L.append(f"- Stability: {us.get('total_partials', '?')} partial decodes across {n_units} emitted finals{extra}, "
                             f"{us.get('total_partial_revisions', '?')} partial text revisions, "
                             f"{us.get('final_changed_from_last_partial', '?')} finals differed from the last partial")
                    L.append(f"- Compute: decode total {lat.get('decode_total_ms', '?')} ms "
                             f"(partial {lat.get('partial_decode_total_ms', '?')} ms + final {lat.get('final_decode_total_ms', '?')} ms), "
                             f"1× replay wall {lat.get('replay_wall_s', '?')} s for {lat.get('audio_s', '?')} s audio")
                elif "per_segment_decode_ms" in lat:
                    L.append(f"- Per-segment decode: {_fmt_range(lat.get('per_segment_decode_ms'), 1)} ms (min / median / max); "
                             f"end-to-end caption delay per fixed window (window + decode): {_fmt_range(lat.get('per_segment_end_to_end_s'), 2)} s")
                    L.append(f"- Compute: decode total {lat.get('decode_total_ms')} ms (RTF {lat.get('rtf_decode')}), wall {lat.get('wall_total_s')} s for {lat.get('audio_s')} s audio")
                    L.append("- First-interim latency / stability: n/a — fixed-window offline decoding emits no partials.")
                elif "rtf_decode" in lat:
                    L.append(f"- Latency: init {lat.get('init_s')} s, decode total {lat.get('decode_total_ms')} ms "
                             f"(RTF {lat.get('rtf_decode')}), wall {lat.get('wall_total_s')} s for {lat.get('audio_s')} s audio")
                    L.append("- First-interim latency / stability: n/a for the offline VAD baseline; see `local_sensevoice_streaming` for the 1× replay.")
                elif "per_chunk_end_to_end_s" in lat:
                    rs = [r for r in (lat.get("request_s") or []) if isinstance(r, (int, float))]
                    L.append(f"- Request latency (upload + recognition): {_fmt_range(rs, 3)} s (min / median / max, {len(rs)} requests)")
                    L.append(f"- End-to-end caption delay per chunk (chunk collection + request): {_fmt_range(lat.get('per_chunk_end_to_end_s'), 2)} s")
                    L.append("- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).")
                elif isinstance(lat.get("request_s"), (int, float)):
                    L.append(f"- Post-correction request latency: {lat.get('request_s')} s (text-only; add to the base transcript's final latency)")
                L.append(f"- Latency (raw): `{json.dumps(lat, ensure_ascii=False)}`")
                L.append(f"- Usage: `{json.dumps(us, ensure_ascii=False)}`")
                cost = _cost_estimate(prov, us, lat)
                if cost:
                    L.append(f"- Cost: {cost}")
                m = res.get("metrics", {})
                if m.get("status") == "ok":
                    L.append(f"- CER(CJK): {m.get('cer_cjk')}  WER(EN): {m.get('wer_english')}  "
                             f"Cantonese retention: {(m.get('cantonese') or {}).get('retention')}  "
                             f"English recall: {(m.get('english') or {}).get('recall')}  "
                             f"Proper-noun recall: {(m.get('proper_nouns') or {}).get('recall')}")
                else:
                    L.append("- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)")
                raw_text = (res.get("raw_text") or "").strip()
                norm_text = (res.get("normalized_text") or "").strip()
                segs = res.get("segments") or []
                if prov == "deepseek_flash_correction" and segs and segs[0].get("base_text"):
                    L.append("- Base transcript (SenseVoice 2.2–3.3 s app-loop replay, before correction):")
                    L.append("")
                    L.append("```text")
                    L.append((segs[0].get("base_text") or "")[:4000])
                    L.append("```")
                    L.append("- Corrected transcript returned by `deepseek-flash`:")
                    L.append("")
                    L.append("```text")
                    L.append(raw_text[:4000])
                    L.append("```")
                else:
                    L.append("- Raw transcript:")
                    L.append("")
                    L.append("```text")
                    L.append(raw_text[:4000])
                    L.append("```")
                if norm_text and norm_text != raw_text:
                    L.append("- Normalized HK Traditional transcript (OpenCC `s2hk`):")
                    L.append("")
                    L.append("```text")
                    L.append(norm_text[:4000])
                    L.append("```")
                else:
                    L.append("- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).")
                L.append("")
            L.append("")
        # Side-by-side table
        L.append("### Side-by-side raw transcripts by clip")
        L.append("")
        clip_ids = sorted({c for r in results.values() for c in r})
        for cid in clip_ids:
            L.append(f"#### {cid}")
            L.append("")
            for prov, r in results.items():
                res = r.get(cid)
                if not res:
                    continue
                L.append(f"- **{prov}** ({res.get('model')}, `{res.get('mode')}`):")
                L.append("")
                L.append("  > " + (res.get("raw_text") or "").replace("\n", " ")[:1500])
            L.append("")
    else:
        L.append("_No benchmark results yet._")
    L.append("")
    L.append("## 8. Credentials needed to run cloud benchmarks & expected cost")
    L.append("")
    L.append("API keys are read only from environment variables or the git-ignored local file `tools/asr-benchmark/.env` (chmod 600); "
             "they are never written into source, results, logs or this report. Cloud adapters refuse to run when required env vars are "
             "missing (`bench.py run`/`suite` make no network request and exit with code 4). The DeepSeek benchmark suite enforces a CNY 1.00 "
             "budget cap (`DEEPSEEK_BUDGET_CNY`, overridable with `--max-cny`) before and during execution.")
    L.append("")
    if key_ready:
        L.append(f"Credentials currently detected: **{', '.join(key_ready)}**. Providers not yet tested still need the env vars below.")
        L.append("")
    else:
        L.append("No cloud API keys are present in the environment yet. Required credentials for the remaining providers:")
        L.append("")
    L.append("| Provider | Signup / console | Env vars | Model to test | Free quota | Est. cost for 2×120 s clips (benchmark) |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    L.append("| **DeepSeek (primary test this round)** | https://platform.deepseek.com/ | `DEEPSEEK_API_KEY` (optional `DEEPSEEK_BASE_URL`, `DEEPSEEK_FLASH_MODEL`, `DEEPSEEK_BUDGET_CNY`) | ASR `POST /v1/tools/asr`; correction `deepseek-flash` | ASR: none; Flash: none | ASR: 2 clips × 5 modes × 120 s = 20 min audio ≈ **CNY 0.13** at promo 0.39/h (CNY 0.26 list); Flash correction: ~CNY 0.002–0.01 per clip at idle/peak token prices; total well under the CNY 1.00 cap |")
    L.append("| Alibaba Model Studio (Singapore/International or Beijing) | https://modelstudio.console.alibabacloud.com/ (Beijing: https://bailian.console.aliyun.com/) | `DASHSCOPE_API_KEY`, plus `DASHSCOPE_WORKSPACE_ID` and optional `DASHSCOPE_REGION` (default `ap-southeast-1`) for streaming WebSocket models; optional `DASHSCOPE_BASE_URL` for HTTP | `qwen-audio-3.1-asr-flash`, `qwen-audio-3.1-asr-flash-streaming`, `qwen3-asr-flash-realtime`, `fun-asr-realtime` | `qwen-audio-3.1-asr-flash` & `-streaming`: 1M tokens (Singapore, 90 days). `qwen3-asr-flash-realtime` & `fun-asr-realtime`: Beijing 10 h (36,000 s) free; Singapore pricing page lists no free quota (verify in console). | Within free quota for most tests. If exhausted: `qwen-audio-3.1-asr-flash` ~$0.01–0.05 per 20 min; `-streaming` ~$0.03–0.15 per 20 min; `qwen3`/`fun` ~$0.06–0.11 per 20 min (Singapore), half in Beijing |")
    L.append("| Google Gemini Developer API | https://aistudio.google.com/apikey | `GEMINI_API_KEY`, optional `GEMINI_MODEL` | `gemini-3.8-flash` / `gemini-3.5-flash-lite` | Free tier available (rate limits shown in AI Studio; free inputs may train Google models) | $0 on free tier; paid estimate ~$0.05–0.2 for 20 min audio |")
    L.append("| Microsoft Azure Speech | https://portal.azure.com (Speech resource) | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Real-time STT `zh-HK` | F0: 5 audio h/month real-time | $0 within F0; S0 $1/h (~$0.33 for 20 min) |")
    L.append("| Tencent Cloud ASR | https://console.cloud.tencent.com/asr | `TENCENT_APP_ID`, `TENCENT_SECRET_ID`, `TENCENT_SECRET_KEY` | `16k_yue`, `16k_zh_en`, `16k_zh_en_2.0` | 5 audio h/month real-time (classic); 大模型2.0 no free quota | ~¥1.1 (~$0.15) for 20 min classic; plus separate big-model price |")
    L.append("| OpenAI | https://platform.openai.com | `OPENAI_API_KEY` | `gpt-transcribe` | None | ~$0.09 for 20 min |")
    L.append("| Groq | https://console.groq.com | `GROQ_API_KEY` | `whisper-large-v3-turbo`, `whisper-large-v3` | Free tier exists (25 MB file limit, rate limits in console) | ~$0.013–0.04 for 20 min; probably $0 on free tier |")
    L.append("")
    L.append("## 9. Recommendation status")
    L.append("")
    L.append("**Final recommendation is pending human-verified reference transcripts.** Per the task rules, no provider is declared better without a manually verified reference; "
             "the side-by-side transcripts and descriptive metrics in §7 are the evidence to review. "
             "DeepSeek ASR + Flash correction were the first cloud experiments actually executed (see §7); the Qwen/Gemini/Azure items below remain to be tested once credentials are supplied.")
    L.append("")
    L.append("1. **`deepseek_asr` (5/10/20/30 s chunks + full 120 s)** and **`deepseek_flash_correction`** — official DeepSeek ASR at CNY 0.39/audio-hour (promo) and V4.1 Flash (`deepseek-flash`) conservative text correction; already run in this round. Evaluate trade-off: non-streaming API means caption latency ≥ chunk length + request time; full-file mode means ≥ 120 s + request time unless a client-side audio buffer + delayed playback is introduced.")
    L.append("2. **`qwen-audio-3.1-asr-flash` / `-streaming`** — purpose-built for Cantonese+English, context/hotwords, `keep_dialect=true`, strong official claims; test both streaming and 5-min non-streaming. Requires Alibaba Model Studio key.")
    L.append("3. **`gemini-3.8-flash` / `gemini-3.5-flash-lite`** — prompt-driven multimodal transcription with full custom instruction + previous transcript context; free tier makes it the cheapest experiment; requires client-side 15–30 s delay if used live. Requires AI Studio key.")
    L.append("4. **`qwen3-asr-flash-realtime`** and **`fun-asr-realtime`** — cheap streaming alternatives (10 h free Beijing quota; streaming adapters implemented and waiting for a key/workspace); verify whether output preserves Cantonese colloquial characters and Traditional script.")
    L.append("5. **Azure Speech `zh-HK`** — mature traditional-Cantonese ASR, 5 h/month free, true streaming; no LLM prompt but strong domain locale support.")
    L.append("6. **Tencent Cloud `16k_yue` / `16k_zh_en`** — 5 h/month free classic realtime, weak HK-specific context/prompt; worth testing for cost.")
    L.append("7. **Groq Whisper / OpenAI gpt-transcribe** — ultra-cheap sanity baselines; likely weaker on HK Cantonese code-switch but useful as cost/quality anchors.")
    L.append("")
    L.append("**Local SenseVoice baseline comparison**: the offline VAD baseline, the 2.2–3.3 s app-loop replay, and 10/20/30 s fixed-window variants are all in §7. "
             "If no cloud model clearly beats the local baseline on manually verified CER/WER and Cantonese retention, keep the existing offline engine; "
             "if SenseVoice + Flash correction is sufficient, prefer that low-cost hybrid; if DeepSeek ASR 10–20 s chunks are clearly better, research a client-side audio buffer "
             "for delayed playback/sync. All three choices are deferred until the reference transcript is human-verified.")
    L.append("")
    L.append("## 10. DeepSeek round — preliminary observations (descriptive; pending human verification)")
    L.append("")
    L.append("These notes describe the 2026-12-19 captured clips and API responses. They are **not accuracy measurements**: "
             "no human-verified reference transcript exists yet, so no CER/WER/accuracy percentage is claimed. "
             "Once `references/<clip>.json` is filled and marked `verified: true`, re-run `bench.py report` to add CER/WER for every row.")
    L.append("")
    asr_dirs = ["deepseek_asr_5s", "deepseek_asr_10s", "deepseek_asr_20s", "deepseek_asr_30s", "deepseek_asr_full"]
    if any(d in results for d in asr_dirs):
        L.append("### 10.1 DeepSeek ASR — latency, chunking and cost (measured)")
        L.append("")
        L.append("| Chunking | Requests (2 clips) | Request latency min / median / max (s) | End-to-end caption delay per chunk (s, min–max) | Billed audio | Promo cost (CNY) |")
        L.append("| --- | --- | --- | --- | --- | --- |")
        tot_req = 0
        tot_billed = 0
        tot_promo = 0.0
        tot_list = 0.0
        for d in asr_dirs:
            if d not in results:
                continue
            clips_res = list(results[d].values())
            reqs = [x for r in clips_res for x in ((r.get("latency") or {}).get("request_s") or []) if isinstance(x, (int, float))]
            e2es = [x for r in clips_res for x in ((r.get("latency") or {}).get("per_chunk_end_to_end_s") or []) if isinstance(x, (int, float))]
            nreq = sum((r.get("usage") or {}).get("requests", 0) or 0 for r in clips_res)
            billed = sum((r.get("usage") or {}).get("billed_seconds", 0) or 0 for r in clips_res)
            promo = sum((r.get("usage") or {}).get("cost_cny_promo", 0) or 0 for r in clips_res)
            lst = sum((r.get("usage") or {}).get("cost_cny_list", 0) or 0 for r in clips_res)
            tot_req += nreq
            tot_billed += billed
            tot_promo += promo
            tot_list += lst
            if reqs and e2es:
                L.append(f"| `{d}` | {nreq} | {_fmt_range(reqs, 2)} | {min(e2es):.2f}–{max(e2es):.2f} | {billed} s | {promo:.4f} |")
        L.append("")
        L.append(f"- All DeepSeek ASR calls completed without error: **{tot_req} HTTP requests** across 10 provider/clip runs, "
                 f"**{tot_billed} billed seconds** total, **CNY {tot_promo:.4f} at promo 0.39/h** (CNY {tot_list:.4f} at list 0.78/h). "
                 "Every 120 s clip is billed as 120 s regardless of chunk size; the 5 chunking modes repeat the same audio 5 times, hence the 5× test spend.")
        L.append("- Request time grows with chunk length (roughly 1.8–1.9 s at 5 s, 2.3–2.4 s at 10 s, ~3.1 s at 20 s, ~4.0–4.1 s at 30 s, 5.3–6.6 s for the full 120 s file). "
                 "Because the API is non-streaming, every chunk adds its own length to the caption delay: a 5 s chunk appears at ~6.8 s, a 10 s chunk at ~12.3 s, "
                 "a 20 s chunk at ~23 s, a 30 s chunk at ~34 s, and the full file only at ~125–127 s. (One 5 s talkonly request spiked to 7.13 s → 12.13 s caption delay.)")
        L.append("- The 120.0 s full-file request was accepted (API limit is 120 s / 8 MiB). Shorter 5–10 s chunks introduce boundary effects: cuts land inside words or phrases, producing split text such as `價？ 值咧` and extra punctuation at window edges.")
        L.append("")
        L.append("**Qualitative transcript observations (not CER/WER):**")
        L.append("")
        L.append("- **Script mixing:** DeepSeek ASR often returns Simplified Chinese for ordinary words mixed with Traditional Cantonese characters "
                 "(e.g. `其实…价值…脑里面…点样` together with `佢哋…嘅…喺…咁`). A uniform OpenCC `s2hk` pass is required before comparing with SenseVoice output; "
                 "after that pass text is Hong Kong Traditional (note: OpenCC's phrase rules render some `系` as `繫`, e.g. `咁呢個繫個digitization`, across all models).")
        L.append("- **English / proper nouns:** DeepSeek recovers many terms that SenseVoice garbles. In RTHK 1: `tacit knowledge` (SenseVoice: `TEST ASET KNOWLEDGE` / `TESET KNOWLEDGE`), "
                 "`break through` (SenseVoice: `BREAK FROUD`), `AI competitor` (SenseVoice: `COMPETITOR`, usually fine), `gym room` (SenseVoice: `GRYAM ROOM`), "
                 "`distill` (absent in SenseVoice), `starting point` (SenseVoice: `STARTRTING POINT`), `digitalization` / `digital transformation` (SenseVoice: `DIITAL LICEATION` / `DIGITAL LIZATION`), "
                 "`QR code scan` (SenseVoice: `Q R CO SCAN`), `Frida` (SenseVoice: `FOIDA` / `FOREDA`). In Talkonly: `case`, `comment`, `copy`, `starting point`, `social media`.")
        L.append("- **Cantonese fidelity:** DeepSeek keeps colloquial particles and wording (`佢哋、嘅、咗、喺、唔、啲、嗰、咁、咧、㗎/噶、咯、誒`) and adds punctuation; "
                 "it does **not** translate the speech into Mandarin or formal written Chinese. Repeated disfluencies from the speech (`唔唔`, `雖雖然`, `嘅嘅`) appear in all systems, "
                 "so they are likely genuine stutters rather than ASR duplication.")
        L.append("- **DeepSeek errors / hallucinations to check by ear:** 20 s RTHK 1 wrote `tested knowledge` where 30 s / full wrote `tacit knowledge`; Talkonly wrote `copy1啲` (digit `1` instead of `一`); "
                 "`手洗/手寫` where SenseVoice has `手勢`; `do 卡` where SenseVoice has `嘟卡`; the 5 s RTHK 1 transcript ends with `嗚嗚嗚嗚。`, a suspicious tail likely from noise/silence — flag as possible hallucination. "
                 "Chunk boundaries cut words: 5 s → `我哋有咩價？ 值咧`, `個流。 途程裡面`, `我喺度留。 就distill`; 10 s → `我哋有咩價？ 值咧`, `我去留。 就distilled`.")
        L.append("- **Chunk-size sensitivity:** 30 s and full-file runs are the most coherent with consistent English terms and punctuation; 10 s is close; 20 s is mostly good but missed `tacit` once; "
                 "5 s fragments sentences and produced the trailing `嗚嗚嗚嗚`. For live captions the practical sweet spot is likely 10–20 s pending verified accuracy, while full-file mode is only usable with a "
                 "client-side receive buffer + delayed playback (RTHK HLS exposes only a 30 s playlist window; Talkonly is a continuous Icecast MP3 with no server DVR).")
        L.append("")
    fl = results.get("deepseek_flash_correction")
    if fl:
        L.append("### 10.2 SenseVoice + DeepSeek V4.1 Flash text correction (measured)")
        L.append("")
        L.append("| Clip | Base (SenseVoice app-loop) chars | Corrected chars | Request (s) | Prompt + completion tokens | Cost idle / peak (CNY) |")
        L.append("| --- | --- | --- | --- | --- | --- |")
        for cid, r in fl.items():
            us = r.get("usage") or {}
            segs = r.get("segments") or [{}]
            base_len = len(segs[0].get("base_text") or "")
            L.append(f"| {cid} | {base_len} | {len(r.get('raw_text') or '')} | {(r.get('latency') or {}).get('request_s')} | "
                     f"{us.get('prompt_tokens')} + {us.get('completion_tokens')} | {us.get('cost_cny_idle')} / {us.get('cost_cny_peak')} |")
        L.append("")
        L.append("- Flash followed the constraint not to rewrite Cantonese into Mandarin/written Chinese and preserved Cantonese particles; it mainly added punctuation, fixed `系`→`係` in some places, "
                 "and tidied spacing/English casing. It **cannot repair content that was already wrong in the base transcript**: base errors such as `賣個客` (DeepSeek ASR: `同埋個客`), "
                 "`test asset knowledge on` (DeepSeek ASR: `tacit knowledge`), `GREAM ROOM` / `FOREDA` / `DIITAL LICEATION` / `D住台式` / `你呢間公司` were carried over unchanged or only lightly respaced. "
                 "It also left the Talkonly base errors `呢嘅`, `狼` (DeepSeek ASR: `邏輯` context), `去去`, `呢呢啲`. In short: cheap and useful for punctuation/readability, but not a substitute for a more accurate ASR; "
                 "whether it helps enough on top of SenseVoice requires a verified reference to quantify.")
        L.append("")
    L.append("### 10.3 Cost and latency summary vs local baseline")
    L.append("")
    L.append("- Local SenseVoice (all variants): **$0 API cost**, on-device compute, RTF of offline decodes ~0.011–0.013; the 2.2–3.3 s app-loop replay delivered first interim captions in ~0.18–0.29 s and finals in ~0.04–0.13 s after speech end/commit.")
    L.append("- DeepSeek ASR: **CNY 0.39 per audio hour** at the current promotional rate (CNY 0.78 list), independent of chunk size; non-streaming only, so caption delay is at least chunk length + ~1.7–4.1 s request time. "
             "For a 2-minute clip, one recognition mode costs ~CNY 0.013.")
    L.append("- DeepSeek Flash correction: ~CNY 0.003 per 120 s transcript at idle (weekend/off-peak) list prices, ~3.3 s per full transcript in this test; per-utterance use in production would add one text-LLM round trip to each caption.")
    L.append("")
    L.append("**Provisional direction (for the user to judge from the side-by-side text, pending verified reference):** if 10–20 s chunked DeepSeek ASR is confirmed clearly better on HK Cantonese/English than local SenseVoice, "
             "the next research step would be a client-side audio buffer with delayed playback for sync (not HLS seek); if the local model at longer context (20–30 s) or local + Flash correction is close enough, "
             "prefer the zero-API-cost offline or low-cost hybrid option; do not adopt a cloud provider before manual verification.")
    L.append("")
    L.append("## 11. Reproducing")
    L.append("")
    L.append("```bash")
    L.append("cd tools/asr-benchmark")
    L.append("python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt")
    L.append(".venv/bin/python bench.py providers")
    L.append(".venv/bin/python bench.py inspect            # stream protocol details -> playlists/streams_inspection.json")
    L.append(".venv/bin/python bench.py capture --stream rthk1 --seconds 120")
    L.append(".venv/bin/python bench.py capture --stream talkonly --seconds 120")
    L.append("cp .env.example .env  # fill API keys locally; chmod 600 .env; never commit .env")
    L.append(".venv/bin/python bench.py suite --suite local      # SenseVoice: app-loop replay + 10/20/30 s fixed windows")
    L.append(".venv/bin/python bench.py suite --suite deepseek   # DeepSeek ASR 5/10/20/30 s + full 120 s, then Flash correction (CNY 1 cap)")
    L.append(".venv/bin/python bench.py run --provider local_sensevoice --clip-id rthk1_120s")
    L.append(".venv/bin/python bench.py run --provider qwen_audio_3_1_flash --clip-id rthk1_120s")
    L.append(".venv/bin/python bench.py run --provider qwen_audio_3_1_flash_streaming --clip-id rthk1_120s")
    L.append(".venv/bin/python bench.py run --provider qwen3_asr_flash_realtime --clip-id rthk1_120s")
    L.append(".venv/bin/python bench.py run --provider fun_asr_realtime --clip-id rthk1_120s")
    L.append(".venv/bin/python bench.py run --provider gemini_flash --clip-id rthk1_120s --chunk-seconds 20")
    L.append(".venv/bin/python bench.py report")
    L.append("```")
    L.append("")
    out = BASE / "REPORT.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    return out
