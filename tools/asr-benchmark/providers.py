"""ASR provider adapters for the HK Radio benchmark.

Every adapter returns a dict with the same shape and stores the raw response so
results can be audited. Cloud adapters are only executed when the required API
key environment variables are present; nothing here spends money by itself.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
import wave
from collections import deque
from pathlib import Path
from typing import Any, Callable

import numpy as np
import requests

try:  # opencc-python-reimplemented
    from opencc import OpenCC

    _OPENCC = OpenCC("s2hk")
except Exception:  # pragma: no cover
    _OPENCC = None

TRANSCRIBE_PROMPT = (
    "Transcribe the audio verbatim in Hong Kong Cantonese using Traditional Chinese "
    "characters. Preserve colloquial Cantonese expressions, particles, slang, English "
    "code-switching, proper nouns and the original wording. Do not translate into "
    "Mandarin, summarize, paraphrase or rewrite the speech into formal written Chinese. "
    "Add appropriate punctuation without changing the original meaning. Do not "
    "hallucinate missing or unintelligible content."
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOCAL_MODEL_DIR = REPO_ROOT / "models-cache"


# --------------------------------------------------------------------------- utils
def to_hk_traditional(text: str) -> str:
    if not text:
        return ""
    return _OPENCC.convert(text) if _OPENCC is not None else text


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError(f"{path}: expected 16-bit mono PCM WAV")
        sr = w.getframerate()
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    return pcm.astype(np.float32) / 32768.0, sr


def wav_bytes_from_samples(samples: np.ndarray, sr: int = 16000) -> bytes:
    import io

    pcm = np.clip(samples * 32768.0, -32768, 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def split_segments(samples: np.ndarray, sr: int, seconds: float) -> list[np.ndarray]:
    step = int(seconds * sr)
    return [samples[i : i + step] for i in range(0, len(samples), step) if len(samples[i : i + step]) > 0]


def _require_env(names: list[str]) -> dict[str, str]:
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise RuntimeError(
            "Missing environment variable(s): " + ", ".join(missing) +
            ". Add them to tools/asr-benchmark/.env (see .env.example)."
        )
    return {n: os.environ[n] for n in names}


def _result(
    provider: str,
    model: str,
    clip: str,
    mode: str,
    text: str,
    *,
    segments: list[dict[str, Any]] | None = None,
    latency: dict[str, Any] | None = None,
    usage: dict[str, Any] | None = None,
    raw: Any = None,
    error: str | None = None,
) -> dict[str, Any]:
    return {
        "provider": provider,
        "model": model,
        "clip": clip,
        "mode": mode,
        "raw_text": text,
        "normalized_text": to_hk_traditional(text),
        "segments": segments or [],
        "latency": latency or {},
        "usage": usage or {},
        "raw_response": raw,
        "error": error,
    }


# ---------------------------------------------------------------- local baseline
def run_local_sensevoice(clip_path: str | Path, clip_id: str, model_dir: Path | None = None) -> dict[str, Any]:
    """Offline VAD-segmented SenseVoice-Small baseline (same model as the app)."""
    import sherpa_onnx

    model_dir = Path(os.environ.get("SENSEVOICE_MODEL_DIR", model_dir or DEFAULT_LOCAL_MODEL_DIR))
    model_path = model_dir / "model.int8.onnx"
    tokens_path = model_dir / "tokens.txt"
    vad_path = model_dir / "silero_vad.onnx"
    for p in (model_path, tokens_path, vad_path):
        if not p.exists():
            raise FileNotFoundError(f"Local model file not found: {p}")

    samples, sr = read_wav(clip_path)
    if sr != 16000:
        raise ValueError("Local baseline expects 16 kHz mono WAV")

    t0 = time.perf_counter()
    vad = sherpa_onnx.VoiceActivityDetector(
        sherpa_onnx.VadModelConfig(
            silero_vad=sherpa_onnx.SileroVadModelConfig(
                model=str(vad_path),
                threshold=0.42,
                min_silence_duration=0.5,
                min_speech_duration=0.18,
                window_size=512,
                max_speech_duration=9.0,
            ),
            sample_rate=16000,
            num_threads=1,
            provider="cpu",
            debug=False,
        ),
        buffer_size_in_seconds=max(120, int(len(samples) / sr) + 30),
    )
    recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(model_path),
        tokens=str(tokens_path),
        num_threads=4,
        language="auto",
        use_itn=False,
        debug=False,
        provider="cpu",
    )
    init_s = time.perf_counter() - t0

    # VAD endpointing mirrors CaptionEngine.kt: feed 512-sample chunks, keep a
    # pre-roll of recent chunks at speech onset, and flush the live buffer when
    # the VAD finalises an utterance (0.5 s silence / 9 s max duration).
    raw_segments: list[tuple[float, float, np.ndarray]] = []
    window = 512
    pre_roll_chunks = 8
    recent: deque[np.ndarray] = deque(maxlen=16)
    live: list[np.ndarray] = []
    speech_samples = 0
    was_speech = False
    for i in range(0, len(samples), window):
        chunk = samples[i : i + window]
        if len(chunk) < window:
            chunk = np.pad(chunk, (0, window - len(chunk)))
        vad.accept_waveform(chunk)
        speech = vad.is_speech_detected()
        if speech and not was_speech:
            live = []
            speech_samples = 0
            for c in list(recent)[-pre_roll_chunks:]:
                live.append(c)
        if speech:
            live.append(chunk)
            speech_samples += len(chunk)
        recent.append(chunk)
        while not vad.empty():
            seg = vad.front
            vad.pop()
            snap = np.concatenate(live) if live else np.zeros(0, dtype=np.float32)
            had_new = speech_samples > 0
            live = []
            speech_samples = 0
            if had_new and len(snap) >= 1600:
                end = (i + window) / sr
                raw_segments.append((max(0.0, end - len(snap) / sr), end, snap))
        was_speech = vad.is_speech_detected()

    # Flush trailing speech that never reached the 0.5 s end-silence threshold.
    if speech_samples > 0 and live:
        snap = np.concatenate(live)
        if len(snap) >= 1600:
            end = len(samples) / sr
            raw_segments.append((max(0.0, end - len(snap) / sr), end, snap))

    # decode
    pad_start = 5600
    pad_end = 3200
    segments_out = []
    texts = []
    decode_s = 0.0
    for idx, (start, end, seg_samples) in enumerate(raw_segments):
        if len(seg_samples) < 1600:
            continue
        padded = np.concatenate([
            np.zeros(pad_start, dtype=np.float32),
            seg_samples,
            np.zeros(pad_end, dtype=np.float32),
        ])
        t1 = time.perf_counter()
        stream = recognizer.create_stream()
        stream.accept_waveform(16000, padded)
        recognizer.decode_stream(stream)
        text = to_hk_traditional(stream.result.text.strip())
        took = time.perf_counter() - t1
        decode_s += took
        if not text:
            continue
        texts.append(text)
        segments_out.append({
            "index": idx,
            "start_s": round(float(start), 2),
            "end_s": round(float(end), 2),
            "audio_s": round(len(seg_samples) / sr, 2),
            "decode_ms": round(took * 1000, 1),
            "text": text,
        })

    total_wall = time.perf_counter() - t0
    audio_s = len(samples) / sr
    final_text = " ".join(texts)
    return _result(
        "local_sensevoice",
        "sensevoice-small-yue-int8-2025-09-09",
        clip_id,
        "vad_segmented_offline",
        final_text,
        segments=segments_out,
        latency={
            "init_s": round(init_s, 2),
            "decode_total_ms": round(decode_s * 1000, 1),
            "wall_total_s": round(total_wall, 2),
            "rtf_decode": round(decode_s / audio_s, 4) if audio_s else None,
            "audio_s": round(audio_s, 2),
        },
        usage={"audio_seconds": audio_s, "segments": len(segments_out)},
        raw={"host_cpu": os.uname().machine if hasattr(os, "uname") else "unknown",
             "note": "Host-side reference; Android app runs the same model on device."},
    )


def run_local_sensevoice_stream(
    clip_path: str | Path,
    clip_id: str,
    model_dir: Path | None = None,
    *,
    speed: float = 1.0,
) -> dict[str, Any]:
    """1x real-time replay of the local VAD + SenseVoice pipeline.

    A producer thread releases 512-sample (32 ms) chunks at 1x wall-clock pace,
    the cadence of ExoPlayer's CaptionAudioProcessor. The consumer mirrors
    CaptionEngine.kt's runLoop: Silero VAD (0.42 / 0.5 s silence / 9 s max),
    8-chunk pre-roll at speech onset, partial decode every >=200 ms once 180 ms
    of speech is buffered, force-commit of long continuous speech at 2.2 s
    (preferring a quiet frame) or 3.3 s hard cap with a 0.5 s overlap tail, and
    suffix/prefix overlap-word stripping. Decoding is synchronous in the
    consumer; because every decode is <= ~3.8 s of audio this keeps up with 1x
    audio on the benchmark host (queue wait is reported).
    """
    import queue as queue_mod
    import threading

    import sherpa_onnx

    model_dir = Path(os.environ.get("SENSEVOICE_MODEL_DIR", model_dir or DEFAULT_LOCAL_MODEL_DIR))
    model_path = model_dir / "model.int8.onnx"
    tokens_path = model_dir / "tokens.txt"
    vad_path = model_dir / "silero_vad.onnx"
    for p in (model_path, tokens_path, vad_path):
        if not p.exists():
            raise FileNotFoundError(f"Local model file not found: {p}")

    samples, sr = read_wav(clip_path)
    if sr != 16000:
        raise ValueError("Local baseline expects 16 kHz mono WAV")
    audio_s = len(samples) / sr

    t_init = time.perf_counter()
    vad = sherpa_onnx.VoiceActivityDetector(
        sherpa_onnx.VadModelConfig(
            silero_vad=sherpa_onnx.SileroVadModelConfig(
                model=str(vad_path),
                threshold=0.42,
                min_silence_duration=0.5,
                min_speech_duration=0.18,
                window_size=512,
                max_speech_duration=9.0,
            ),
            sample_rate=16000,
            num_threads=1,
            provider="cpu",
            debug=False,
        ),
        buffer_size_in_seconds=max(120, int(audio_s) + 30),
    )
    recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(model_path),
        tokens=str(tokens_path),
        num_threads=4,
        language="auto",
        use_itn=False,
        debug=False,
        provider="cpu",
    )
    init_s = time.perf_counter() - t_init
    pad_head = np.zeros(5600, dtype=np.float32)
    pad_tail = np.zeros(3200, dtype=np.float32)

    def decode(samples_in: np.ndarray) -> tuple[str, float]:
        t1 = time.perf_counter()
        padded = np.concatenate([pad_head, samples_in, pad_tail])
        st = recognizer.create_stream()
        st.accept_waveform(16000, padded)
        recognizer.decode_stream(st)
        return to_hk_traditional(st.result.text.strip()), time.perf_counter() - t1

    def strip_overlap(prev: str, nxt: str) -> str:
        """Mirror CaptionEngine.stripOverlap: drop shared words at chunk start."""
        a = "".join(prev.split())
        b = "".join(nxt.split())
        if not a or not b:
            return nxt.strip()
        tail = a[-16:]
        max_check = min(8, len(b))
        best = 0
        for l in range(max_check, 1, -1):
            if b[:l] in tail:
                best = l
                break
        if best == 0:
            return nxt.strip()
        removed = 0
        i = 0
        while i < len(nxt) and removed < best:
            if not nxt[i].isspace():
                removed += 1
            i += 1
        return nxt[i:].strip()

    feed_q: "queue_mod.Queue[tuple[float, np.ndarray] | None]" = queue_mod.Queue()
    window = 512
    padded_len = ((len(samples) + window - 1) // window) * window
    padded_audio = np.zeros(padded_len, dtype=np.float32)
    padded_audio[: len(samples)] = samples

    def producer() -> None:
        t0 = time.perf_counter()
        for i in range(0, padded_len, window):
            target = t0 + (i / sr) / speed
            wait = target - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            feed_q.put((time.perf_counter(), padded_audio[i : i + window].copy()))
        feed_q.put(None)

    th = threading.Thread(target=producer, daemon=True)
    th.start()

    max_live = 16000 * 10
    overlap_samples = 8000          # 0.5 s overlap kept between chunks
    chunk_new_limit = 16000 * 22 // 10   # commit after 2.2 s of new speech
    hard_cap = 16000 * 33 // 10          # force cut at 3.3 s
    pre_roll_chunks = 8
    recent: deque[np.ndarray] = deque(maxlen=16)
    live: list[np.ndarray] = []
    speech_samples = 0
    was_speech = False
    chunk_has_overlap = False
    last_raw_chunk = ""
    last_partial_at = 0.0
    chunk_start_arr: float | None = None
    partial_texts: list[str] = []
    outputs: list[dict[str, Any]] = []
    first_interim: list[float] = []

    def live_array() -> np.ndarray:
        return np.concatenate(live) if live else np.zeros(0, dtype=np.float32)

    def append_live(src: np.ndarray) -> None:
        nonlocal live, speech_samples
        live.append(src)
        total = sum(len(c) for c in live)
        while total > max_live and live:
            excess = total - max_live
            if excess >= len(live[0]):
                total -= len(live[0])
                live.pop(0)
            else:
                live[0] = live[0][excess:]
                total -= excess

    def record_partial(now: float, arr: float) -> None:
        nonlocal last_partial_at
        last_partial_at = now
        snap = live_array()
        raw_text, dec_s = decode(snap)
        text = raw_text
        if chunk_has_overlap and last_raw_chunk and raw_text:
            text = strip_overlap(last_raw_chunk, raw_text)
        partial_texts.append(text)
        if len(partial_texts) == 1 and chunk_start_arr is not None:
            first_interim.append(time.perf_counter() - chunk_start_arr)
        return dec_s

    def emit_final(kind: str, chunk_final: bool, end_arr: float, decode_end_silence: bool) -> None:
        nonlocal live, speech_samples, chunk_has_overlap, last_raw_chunk
        nonlocal last_partial_at, chunk_start_arr, partial_texts
        if not live or speech_samples <= 0:
            return
        snap = live_array()
        raw_text, dec_s = decode(snap)
        result_at = time.perf_counter()
        text = raw_text
        if chunk_has_overlap and last_raw_chunk and raw_text:
            text = strip_overlap(last_raw_chunk, raw_text)
        last_raw_chunk = (raw_text or last_raw_chunk) if chunk_final else ""
        n_partials = len(partial_texts)
        revisions = sum(1 for a, b in zip(partial_texts, partial_texts[1:]) if a != b)
        final_differs = (n_partials == 0) or (partial_texts[-1] != text)
        if text:
            outputs.append({
                "index": len(outputs),
                "kind": kind,  # chunk_final (mid-speech) | vignette_final (VAD end)
                "audio_s": round(len(snap) / sr, 2),
                "decode_ms": round(dec_s * 1000, 1),
                "final_latency_s": round(max(0.0, result_at - end_arr), 3),
                "partial_count": n_partials,
                "partial_revisions": revisions,
                "final_differs_from_last_partial": final_differs,
                "last_partial": partial_texts[-1] if partial_texts else None,
                "text": text,
            })
        if chunk_final:
            # Keep the trailing 0.5 s as overlap for the next chunk.
            keep = min(overlap_samples, len(snap))
            tail = snap[-keep:] if keep else np.zeros(0, dtype=np.float32)
            live = [tail] if keep else []
            speech_samples = 0
            chunk_has_overlap = True
            last_partial_at = result_at
            chunk_start_arr = result_at
            partial_texts = []
        else:
            live = []
            speech_samples = 0
            chunk_has_overlap = False
            last_partial_at = 0.0
            chunk_start_arr = None
            partial_texts = []

    queue_wait_max = 0.0
    decode_total_s = 0.0
    partial_decode_s = 0.0
    final_decode_s = 0.0
    t_loop0 = time.perf_counter()
    last_speech_arr = 0.0
    while True:
        item = feed_q.get()
        if item is None:
            break
        arr, chunk = item
        pop_now = time.perf_counter()
        queue_wait_max = max(queue_wait_max, pop_now - arr)

        vad.accept_waveform(chunk)
        speech = vad.is_speech_detected()
        if speech and not was_speech:
            live = []
            speech_samples = 0
            chunk_has_overlap = False
            partial_texts = []
            chunk_start_arr = arr
            for c in list(recent)[-pre_roll_chunks:]:
                append_live(c)
        if speech:
            append_live(chunk)
            speech_samples += len(chunk)
            last_speech_arr = arr
            now = time.perf_counter()
            if speech_samples >= 16000 * 18 // 100 and (now - last_partial_at) >= 0.2:
                t_p = time.perf_counter()
                record_partial(now, arr)
                took = time.perf_counter() - t_p
                partial_decode_s += took
                decode_total_s += took
            if speech_samples >= chunk_new_limit:
                can_cut = speech_samples >= hard_cap
                if not can_cut:
                    rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2)))
                    if rms < 0.02:
                        can_cut = True
                if can_cut:
                    t_f = time.perf_counter()
                    emit_final("chunk_final", True, arr, False)
                    took = time.perf_counter() - t_f
                    final_decode_s += took
                    decode_total_s += took
        recent.append(chunk)
        while not vad.empty():
            seg = vad.front
            vad.pop()
            if live and speech_samples > 0:
                t_f = time.perf_counter()
                emit_final("vad_final", False, last_speech_arr, True)
                took = time.perf_counter() - t_f
                final_decode_s += took
                decode_total_s += took
            else:
                # VAD closed the utterance after a chunk-final already committed
                # (or with only pre-roll left): drop the overlap tail like the app.
                live = []
                speech_samples = 0
                chunk_has_overlap = False
                last_raw_chunk = ""
                last_partial_at = 0.0
                chunk_start_arr = None
                partial_texts = []
        was_speech = vad.is_speech_detected()

    # Flush trailing speech that never reached the 0.5 s end-silence threshold.
    if live and speech_samples > 0:
        t_f = time.perf_counter()
        emit_final("stream_end_final", False, last_speech_arr, True)
        took = time.perf_counter() - t_f
        final_decode_s += took
        decode_total_s += took

    wall_s = time.perf_counter() - t_loop0
    total_partials = sum(o["partial_count"] for o in outputs)
    total_revisions = sum(o["partial_revisions"] for o in outputs)
    finals_changed = sum(1 for o in outputs if o["final_differs_from_last_partial"])
    return _result(
        "local_sensevoice_streaming",
        "sensevoice-small-yue-int8-2025-09-09",
        clip_id,
        "streaming_replay_1x_app_loop",
        " ".join(o["text"] for o in outputs if o["text"]),
        segments=outputs,
        latency={
            "init_s": round(init_s, 2),
            "replay_wall_s": round(wall_s, 2),
            "audio_s": round(audio_s, 2),
            "rtf_wall": round(wall_s / audio_s, 4) if audio_s else None,
            "decode_total_ms": round(decode_total_s * 1000, 1),
            "partial_decode_total_ms": round(partial_decode_s * 1000, 1),
            "final_decode_total_ms": round(final_decode_s * 1000, 1),
            "first_interim_latency_s": [round(x, 3) for x in first_interim],
            "final_latency_s": [o["final_latency_s"] for o in outputs],
            "queue_wait_max_s": round(queue_wait_max, 3),
            "note": ("App-loop replay: partials every >=200 ms, force-commit at 2.2 s quiet / 3.3 s hard cap with 0.5 s overlap, "
                     "finals also at VAD end (0.5 s silence). Latency measured against 1x real-time chunk arrival."),
        },
        usage={
            "audio_seconds": audio_s,
            "outputs": len(outputs),
            "chunk_finals": sum(1 for o in outputs if o["kind"] == "chunk_final"),
            "vad_finals": sum(1 for o in outputs if o["kind"] != "chunk_final"),
            "total_partials": total_partials,
            "total_partial_revisions": total_revisions,
            "final_changed_from_last_partial": finals_changed,
        },
        raw={
            "host_cpu": os.uname().machine if hasattr(os, "uname") else "unknown",
            "note": "1x replay of CaptionEngine.kt runLoop (synchronous host-CPU decoding).",
        },
    )


def run_local_sensevoice_fixed(
    clip_path: str | Path,
    clip_id: str,
    segment_seconds: float,
    *,
    provider_id: str | None = None,
    model_dir: Path | None = None,
) -> dict[str, Any]:
    """Decode a clip in fixed, non-overlapping chunks with local SenseVoice-Small.

    Chunks are 16 kHz mono PCM slices of exactly ``segment_seconds`` (the last
    one may be shorter), each zero-padded 0.35 s leading / 0.20 s trailing like
    the app, decoded independently, and concatenated in order.
    """
    import math

    import sherpa_onnx

    model_dir = Path(os.environ.get("SENSEVOICE_MODEL_DIR", model_dir or DEFAULT_LOCAL_MODEL_DIR))
    model_path = model_dir / "model.int8.onnx"
    tokens_path = model_dir / "tokens.txt"
    for p in (model_path, tokens_path):
        if not p.exists():
            raise FileNotFoundError(f"Local model file not found: {p}")
    samples, sr = read_wav(clip_path)
    if sr != 16000:
        raise ValueError("Local baseline expects 16 kHz mono WAV")
    audio_s = len(samples) / sr

    t_init = time.perf_counter()
    recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(model_path),
        tokens=str(tokens_path),
        num_threads=4,
        language="auto",
        use_itn=False,
        debug=False,
        provider="cpu",
    )
    init_s = time.perf_counter() - t_init
    pad_head = np.zeros(5600, dtype=np.float32)
    pad_tail = np.zeros(3200, dtype=np.float32)
    chunks = split_segments(samples, sr, segment_seconds)
    segments: list[dict[str, Any]] = []
    texts: list[str] = []
    decode_total = 0.0
    t_all = time.perf_counter()
    for idx, chunk in enumerate(chunks):
        start_s = idx * segment_seconds
        padded = np.concatenate([pad_head, chunk.astype(np.float32), pad_tail])
        t1 = time.perf_counter()
        stream = recognizer.create_stream()
        stream.accept_waveform(16000, padded)
        recognizer.decode_stream(stream)
        raw = stream.result.text.strip()
        took = time.perf_counter() - t1
        decode_total += took
        text = to_hk_traditional(raw)
        if text:
            texts.append(text)
        segments.append({
            "index": idx,
            "start_s": round(start_s, 2),
            "end_s": round(start_s + len(chunk) / sr, 2),
            "audio_s": round(len(chunk) / sr, 2),
            "decode_ms": round(took * 1000, 1),
            # Fixed-window caption timing: whole window must arrive, then decode.
            "final_latency_after_window_end_s": round(took, 3),
            "end_to_end_latency_s": round(len(chunk) / sr + took, 3),
            "text": text,
        })
    wall_s = time.perf_counter() - t_all
    pid = provider_id or f"sensevoice_{int(segment_seconds)}s"
    return _result(
        pid,
        "sensevoice-small-yue-int8-2025-09-09",
        clip_id,
        f"fixed_chunk_{segment_seconds:g}s",
        " ".join(texts),
        segments=segments,
        latency={
            "init_s": round(init_s, 2),
            "decode_total_ms": round(decode_total * 1000, 1),
            "wall_total_s": round(wall_s + init_s, 2),
            "rtf_decode": round(decode_total / audio_s, 4) if audio_s else None,
            "audio_s": round(audio_s, 2),
            "per_segment_decode_ms": [s["decode_ms"] for s in segments],
            "per_segment_end_to_end_s": [s["end_to_end_latency_s"] for s in segments],
            "end_to_end_note": "Fixed window: latency from window start = window length + decode time.",
        },
        usage={"audio_seconds": round(audio_s, 2), "chunks": len(chunks), "segment_seconds": segment_seconds},
        raw={"host_cpu": os.uname().machine if hasattr(os, "uname") else "unknown",
             "note": "Offline fixed-window decoding; no VAD. Fixed window adds the full window length to caption delay."},
    )


# ------------------------------------------------------------- DeepSeek ASR API
DEEPSEEK_ASR_PROMO_CNY_PER_HOUR = 0.39
DEEPSEEK_ASR_LIST_CNY_PER_HOUR = 0.78


def _deepseek_url(path: str) -> str:
    base = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip().rstrip("/")
    if base.endswith(path):
        return base
    if base.endswith("/v1") and path.startswith("/v1/"):
        return base + path[len("/v1"):]
    return base + path


def run_deepseek_asr(
    clip_path: str | Path,
    clip_id: str,
    *,
    chunk_seconds: float | None = None,
    provider_id: str | None = None,
) -> dict[str, Any]:
    """DeepSeek official ASR: POST /v1/tools/asr (multipart field ``file``).

    No streaming, no prompt/language parameter; 16-bit PCM WAV / Ogg Opus,
    <= 120 s and <= 8 MiB per request. Docs:
    https://api-docs.deepseek.com/zh-cn/guides/asr/
    """
    import math

    env = _require_env(["DEEPSEEK_API_KEY"])
    url = _deepseek_url("/v1/tools/asr")
    samples, sr = read_wav(clip_path)
    if sr != 16000:
        raise ValueError("DeepSeek ASR adapter expects 16 kHz mono WAV")
    chunks = split_segments(samples, sr, chunk_seconds) if chunk_seconds else [samples]
    pid = provider_id or "deepseek_asr"
    mode = "deepseek_http_full" if not chunk_seconds else f"deepseek_http_chunk{chunk_seconds:g}s"

    segments: list[dict[str, Any]] = []
    raw_all: list[dict[str, Any]] = []
    texts: list[str] = []
    request_latencies: list[float] = []
    t_all = time.perf_counter()
    error: str | None = None
    for idx, chunk in enumerate(chunks):
        audio_len_s = len(chunk) / sr
        start_s = idx * (chunk_seconds or audio_len_s)
        wav = wav_bytes_from_samples(chunk, sr)
        if len(wav) > 8 * 1024 * 1024:
            error = f"chunk {idx} exceeds 8 MiB ({len(wav)} bytes)"
            break
        if audio_len_s > 120.0 + 1e-6:
            error = f"chunk {idx} exceeds 120 s ({audio_len_s:.2f} s)"
            break
        t0 = time.perf_counter()
        try:
            resp = requests.post(
                url,
                headers={"Authorization": f"Bearer {env['DEEPSEEK_API_KEY']}"},
                files={"file": ("audio.wav", wav, "audio/wav")},
                timeout=300,
            )
        except Exception as e:  # noqa: BLE001
            error = f"request error on chunk {idx}: {type(e).__name__}: {e}"
            break
        took = time.perf_counter() - t0
        request_latencies.append(round(took, 3))
        try:
            raw = resp.json()
        except Exception:
            raw = {"text": resp.text}
        raw_all.append({"status": resp.status_code, "body": raw, "request_s": round(took, 3)})
        if not resp.ok:
            detail = raw.get("error") if isinstance(raw, dict) else None
            error = f"HTTP {resp.status_code} on chunk {idx}: {json.dumps(detail or raw, ensure_ascii=False)[:400]}"
            break
        text = (raw.get("text") if isinstance(raw, dict) else "") or ""
        text = text.strip()
        dur_ms = raw.get("duration_ms") if isinstance(raw, dict) else None
        req_id = raw.get("request_id") if isinstance(raw, dict) else None
        if text:
            texts.append(text)
        seg = {
            "index": idx,
            "start_s": round(start_s, 2),
            "end_s": round(start_s + audio_len_s, 2),
            "audio_s": round(audio_len_s, 2),
            "request_s": round(took, 3),
            # Caption for a live chunk is available after the chunk is collected + request round trip.
            "end_to_end_latency_s": round(audio_len_s + took, 3),
            "request_id": req_id,
            "duration_ms": dur_ms,
            "text": text,
        }
        segments.append(seg)

    audio_sent_s = sum(len(c) / sr for c in chunks)
    api_duration_ms_total = sum((s.get("duration_ms") or 0) for s in segments)
    # Billing: per audio second, any partial second rounds up.
    if api_duration_ms_total > 0:
        billed_seconds = sum(int(math.ceil((s.get("duration_ms") or 0) / 1000.0)) for s in segments)
    else:
        billed_seconds = sum(int(math.ceil(len(c) / sr)) for c in chunks[: len(segments)])
    cost_promo = billed_seconds * DEEPSEEK_ASR_PROMO_CNY_PER_HOUR / 3600.0
    cost_list = billed_seconds * DEEPSEEK_ASR_LIST_CNY_PER_HOUR / 3600.0

    return _result(
        pid,
        "deepseek-asr (/v1/tools/asr)",
        clip_id,
        mode,
        " ".join(texts),
        segments=segments,
        latency={
            "request_s": request_latencies,
            "total_s": round(time.perf_counter() - t_all, 3),
            "audio_s": round(audio_sent_s, 2),
            "per_chunk_end_to_end_s": [s["end_to_end_latency_s"] for s in segments],
            "note": ("Non-streaming: each request returns only after the full chunk is uploaded. "
                     "End-to-end latency for a live chunk = chunk collection time + request time. "
                     "No first-interim latency or partial revisions (API has no streaming)."),
        },
        usage={
            "audio_seconds": round(audio_sent_s, 2),
            "chunks": len(chunks),
            "requests": len(segments),
            "api_duration_ms_total": api_duration_ms_total,
            "billed_seconds": billed_seconds,
            "cost_cny_promo": round(cost_promo, 5),
            "cost_cny_list": round(cost_list, 5),
            "price_promo_cny_per_hour": DEEPSEEK_ASR_PROMO_CNY_PER_HOUR,
            "price_list_cny_per_hour": DEEPSEEK_ASR_LIST_CNY_PER_HOUR,
            "cost_per_hour_cny_promo": DEEPSEEK_ASR_PROMO_CNY_PER_HOUR,
        },
        raw=raw_all,
        error=error,
    )


# ------------------------------------------- DeepSeek Flash text post-correction
CORRECTION_SYSTEM_PROMPT = (
    "你是一個只做文字校正的助手。用戶給出的是香港電台節目的粵語語音識別原始稿，可能含有錯別字、同音字、英文拼寫錯誤、斷句及標點缺失。"
    "請只修正明顯的錯別字、同音字、英文詞拼寫、斷句和標點；必須保留原本的香港粵語口語用字、語氣詞、俚語、粵英夾雜和專有名詞。"
    "不得把粵語口語改寫成普通話或書面中文，不得翻譯、刪減、概括、改寫或補充原文沒有出現的內容；不確定的地方寧可保留原樣。"
    "只輸出校正後全文，不要解釋，不要加標題或引號。"
)


def run_deepseek_flash_correction(
    clip_path: str | Path,
    clip_id: str,
    *,
    base_text: str | None = None,
    base_provider: str = "local_sensevoice_streaming",
    model: str | None = None,
) -> dict[str, Any]:
    """Use DeepSeek V4.1 Flash (`deepseek-flash`) to lightly correct a local transcript.

    Thinking mode is disabled (`thinking.type=disabled`) and temperature is 0 so
    the model only performs conservative text correction. Cost is computed from
    the reported token usage at the official list prices (idle vs peak).
    """
    env = _require_env(["DEEPSEEK_API_KEY"])
    model = model or os.environ.get("DEEPSEEK_FLASH_MODEL", "deepseek-flash")
    if not base_text:
        # Prefer the app-loop streaming replay output; fall back to offline baseline.
        candidates = [
            REPO_ROOT / "tools" / "asr-benchmark" / "results" / base_provider / f"{clip_id}.json",
            REPO_ROOT / "tools" / "asr-benchmark" / "results" / "local_sensevoice" / f"{clip_id}.json",
        ]
        for p in candidates:
            if p.exists():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                    base_text = (data.get("raw_text") or "").strip()
                except Exception:
                    base_text = None
                if base_text:
                    base_provider = p.parent.name
                    break
    if not base_text:
        raise RuntimeError(
            f"No base transcript for {clip_id}. Run local_sensevoice_streaming first or pass --context."
        )
    url = _deepseek_url("/chat/completions")
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": CORRECTION_SYSTEM_PROMPT},
            {"role": "user", "content": "以下是原始稿：\n\n" + base_text},
        ],
        "thinking": {"type": "disabled"},
        "temperature": 0.0,
        "max_tokens": 4096,
        "stream": False,
    }
    t0 = time.perf_counter()
    resp = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {env['DEEPSEEK_API_KEY']}",
            "Content-Type": "application/json",
        },
        data=json.dumps(payload, ensure_ascii=False),
        timeout=300,
    )
    took = time.perf_counter() - t0
    try:
        raw = resp.json()
    except Exception:
        raw = {"text": resp.text}
    error = None
    text = ""
    usage_raw: dict[str, Any] = {}
    if resp.ok and isinstance(raw, dict):
        try:
            text = (raw["choices"][0]["message"]["content"] or "").strip()
        except Exception:
            text = ""
        usage_raw = raw.get("usage") or {}
        if not text:
            error = "empty correction content in response"
    else:
        detail = raw.get("error") if isinstance(raw, dict) else raw
        error = f"HTTP {resp.status_code}: {json.dumps(detail, ensure_ascii=False)[:400]}"

    pt = int(usage_raw.get("prompt_tokens") or 0)
    ct = int(usage_raw.get("completion_tokens") or 0)
    hit = int(usage_raw.get("prompt_cache_hit_tokens") or 0)
    miss = int(usage_raw.get("prompt_cache_miss_tokens") or max(0, pt - hit))
    # Official list prices (CNY per 1M tokens): idle (off-peak) vs peak.
    cost_idle = hit / 1e6 * 0.02 + miss / 1e6 * 1.0 + ct / 1e6 * 4.0
    cost_peak = hit / 1e6 * 0.04 + miss / 1e6 * 2.0 + ct / 1e6 * 8.0
    audio_s = 0.0
    try:
        from wave import open as _wav_open

        with _wav_open(str(clip_path), "rb") as w:
            audio_s = w.getnframes() / float(w.getframerate())
    except Exception:
        pass
    if error and not text:
        text = ""
    return _result(
        "deepseek_flash_correction",
        model,
        clip_id,
        f"flash_text_correction_on_{base_provider}",
        text,
        segments=[{
            "index": 0,
            "kind": "post_correction",
            "request_s": round(took, 3),
            "base_provider": base_provider,
            "base_text": base_text,
            "text": text,
        }],
        latency={
            "request_s": round(took, 3),
            "note": ("Text-only post-correction: applied after the SenseVoice transcript exists. "
                     "Add this request time to the base transcript's final latency for end-to-end delay. "
                     "In this test the whole 120 s transcript is corrected in one call, so live use would be per-utterance."),
        },
        usage={
            "audio_seconds": round(audio_s, 2),
            "base_provider": base_provider,
            "prompt_tokens": pt,
            "completion_tokens": ct,
            "total_tokens": int(usage_raw.get("total_tokens") or (pt + ct)),
            "prompt_cache_hit_tokens": hit,
            "prompt_cache_miss_tokens": miss,
            "cost_cny_idle": round(cost_idle, 6),
            "cost_cny_peak": round(cost_peak, 6),
            "per_hour_note": "Token-billed per transcript, not per audio hour.",
        },
        raw={
            "status": resp.status_code,
            "response": raw,
            "base_text": base_text,
            "model": model,
            "thinking": "disabled",
        },
        error=error,
    )


# ------------------------------------------------------------ DashScope Qwen API
def run_qwen_audio_flash(
    clip_path: str | Path,
    clip_id: str,
    *,
    model: str = "qwen-audio-3.1-asr-flash",
    context: str | None = None,
    prompt: str | None = None,
    keep_dialect: bool = True,
) -> dict[str, Any]:
    env = _require_env(["DASHSCOPE_API_KEY"])
    api_key = env["DASHSCOPE_API_KEY"]
    base = os.environ.get("DASHSCOPE_BASE_URL", "").strip()
    if not base:
        base = "https://dashscope-intl.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    elif not base.endswith("/generation"):
        base = base.rstrip("/") + "/api/v1/services/aigc/multimodal-generation/generation"

    wav_bytes = Path(clip_path).read_bytes()
    data_uri = "data:audio/wav;base64," + base64.b64encode(wav_bytes).decode("ascii")
    messages: list[dict[str, Any]] = []
    if context:
        messages.append({
            "role": "user",
            "content": [{"type": "input_text", "text": context}],
        })
    if prompt:
        # Context enhancement accepts free text as background; models without
        # instruction support may ignore it, which is itself a useful finding.
        messages.append({
            "role": "user",
            "content": [{"type": "input_text", "text": prompt}],
        })
    messages.append({
        "role": "user",
        "content": [{"type": "input_audio", "input_audio": {"data": data_uri}}],
    })
    payload = {
        "model": model,
        "input": {"messages": messages},
        "parameters": {
            "format": "wav",
            "sample_rate": "16000",
            "keep_dialect": keep_dialect,
            "language_hints": ["zh", "en"],
        },
    }
    t0 = time.perf_counter()
    resp = requests.post(
        base,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-DashScope-SSE": "disable",
        },
        data=json.dumps(payload),
        timeout=300,
    )
    took = time.perf_counter() - t0

    raw: Any
    try:
        raw = resp.json()
    except Exception:
        raw = {"text": resp.text}

    text = ""
    if resp.ok:
        out = raw.get("output", {}) if isinstance(raw, dict) else {}
        if isinstance(out.get("text"), str):
            text = out["text"]
        elif isinstance(out.get("sentences"), list):
            text = " ".join(s.get("text", "") for s in out["sentences"] if isinstance(s, dict)).strip()
        elif isinstance(out.get("choices"), list):
            # Some OpenAI-style wrappers
            try:
                text = out["choices"][0]["message"]["content"]
            except Exception:
                text = ""
    usage = raw.get("usage", {}) if isinstance(raw, dict) else {}
    return _result(
        "qwen_audio_3_1_flash",
        model,
        clip_id,
        "non_streaming_http",
        text,
        latency={"request_s": round(took, 3)},
        usage=usage,
        raw={"status": resp.status_code, "body": raw},
        error=None if resp.ok else f"HTTP {resp.status_code}: {resp.text[:400]}",
    )


# ------------------------------------------------------------------- Gemini API
def run_gemini(
    clip_path: str | Path,
    clip_id: str,
    *,
    model: str | None = None,
    prompt: str = TRANSCRIBE_PROMPT,
    context: str | None = None,
    chunk_seconds: float | None = None,
) -> dict[str, Any]:
    env = _require_env(["GEMINI_API_KEY"])
    api_key = env["GEMINI_API_KEY"]
    model = model or os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")

    samples, sr = read_wav(clip_path)
    chunks = split_segments(samples, sr, chunk_seconds) if chunk_seconds else [samples]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    texts = []
    segments = []
    latencies = []
    usage_total: dict[str, Any] = {}
    raw_all = []
    t_all = time.perf_counter()
    prev_text = context or ""
    for idx, chunk in enumerate(chunks):
        parts: list[dict[str, Any]] = [{"text": prompt}]
        if prev_text:
            parts.append({"text": "Previous transcript context (do not repeat it):\n" + prev_text[-1500:]})
        parts.append({
            "inline_data": {
                "mime_type": "audio/wav",
                "data": base64.b64encode(wav_bytes_from_samples(chunk, sr)).decode("ascii"),
            }
        })
        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0},
        }
        t0 = time.perf_counter()
        resp = requests.post(
            url,
            params={"key": api_key},
            headers={"Content-Type": "application/json"},
            data=json.dumps(payload),
            timeout=300,
        )
        took = time.perf_counter() - t0
        latencies.append(round(took, 3))
        try:
            raw = resp.json()
        except Exception:
            raw = {"text": resp.text}
        raw_all.append(raw)
        if not resp.ok:
            return _result("gemini_flash", model, clip_id, "multimodal_http", "\n".join(texts),
                           segments=segments, latency={"request_s": latencies},
                           usage=usage_total, raw=raw_all,
                           error=f"HTTP {resp.status_code}: {resp.text[:400]}")
        text = ""
        try:
            cand = raw["candidates"][0]
            parts_out = cand.get("content", {}).get("parts", [])
            # Skip "thought" summary parts so only the final transcript is kept.
            text = "".join(p.get("text", "") for p in parts_out if not p.get("thought")).strip()
        except Exception:
            text = ""
        if chunk_seconds:
            start = idx * chunk_seconds
            segments.append({"index": idx, "start_s": start, "end_s": start + len(chunk) / sr, "text": to_hk_traditional(text)})
            texts.append(text)
            prev_text = text
        else:
            texts = [text]
        um = raw.get("usageMetadata", {}) if isinstance(raw, dict) else {}
        for k, v in um.items():
            if isinstance(v, (int, float)):
                usage_total[k] = usage_total.get(k, 0) + v
    return _result(
        "gemini_flash",
        model,
        clip_id,
        "multimodal_http" + (f"_chunk{chunk_seconds:g}s" if chunk_seconds else ""),
        "\n".join(texts),
        segments=segments,
        latency={"request_s": latencies, "total_s": round(time.perf_counter() - t_all, 3)},
        usage=usage_total,
        raw=raw_all,
    )


# ----------------------------------------------------------------- Azure Speech
def run_azure_speech(clip_path: str | Path, clip_id: str, *, language: str | None = None) -> dict[str, Any]:
    env = _require_env(["AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"])
    key, region = env["AZURE_SPEECH_KEY"], env["AZURE_SPEECH_REGION"]
    language = language or os.environ.get("AZURE_SPEECH_LANGUAGE", "zh-HK")
    samples, sr = read_wav(clip_path)
    chunks = split_segments(samples, sr, 55.0)
    texts, segments, latencies, raw_all = [], [], [], []
    t_all = time.perf_counter()
    endpoint = f"https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1"
    for idx, chunk in enumerate(chunks):
        wav = wav_bytes_from_samples(chunk, sr)
        t0 = time.perf_counter()
        resp = requests.post(
            endpoint,
            params={"language": language, "format": "simple"},
            headers={
                "Ocp-Apim-Subscription-Key": key,
                "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000",
                "Accept": "application/json",
            },
            data=wav,
            timeout=120,
        )
        took = time.perf_counter() - t0
        latencies.append(round(took, 3))
        try:
            raw = resp.json()
        except Exception:
            raw = {"text": resp.text}
        raw_all.append(raw)
        if not resp.ok:
            return _result("azure_speech_zh_hk", f"SpeechSDK/{language}", clip_id, "short_audio_rest_chunked",
                           "\n".join(texts), segments=segments, latency={"request_s": latencies},
                           usage={"audio_seconds": len(samples) / sr}, raw=raw_all,
                           error=f"HTTP {resp.status_code}: {resp.text[:400]}")
        text = (raw.get("DisplayText") or raw.get("Text") or "").strip()
        texts.append(text)
        start = idx * 55.0
        segments.append({"index": idx, "start_s": start, "end_s": start + len(chunk) / sr, "text": to_hk_traditional(text)})
    return _result(
        "azure_speech_zh_hk",
        f"SpeechSDK/{language}",
        clip_id,
        "short_audio_rest_chunked",
        " ".join(t for t in texts if t),
        segments=segments,
        latency={"request_s": latencies, "total_s": round(time.perf_counter() - t_all, 3)},
        usage={"audio_seconds": len(samples) / sr, "chunks": len(chunks)},
        raw=raw_all,
        error=None,
    )


# ------------------------------------------- OpenAI-compatible transcription API
def run_openai_compatible(
    provider: str,
    base_url: str,
    api_key: str,
    clip_path: str | Path,
    clip_id: str,
    *,
    model: str,
    prompt: str | None = None,
    language: str | None = None,
) -> dict[str, Any]:
    samples, sr = read_wav(clip_path)
    # Upload in <= 20 MB chunks (~10 min of 16 kHz mono 16-bit WAV); benchmark clips are shorter.
    chunks = split_segments(samples, sr, 600.0)
    texts, latencies, raw_all = [], [], []
    t_all = time.perf_counter()
    url = base_url.rstrip("/") + "/audio/transcriptions"
    for chunk in chunks:
        wav = wav_bytes_from_samples(chunk, sr)
        data: dict[str, Any] = {"model": model}
        if prompt:
            data["prompt"] = prompt
        if language:
            data["language"] = language
        t0 = time.perf_counter()
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": ("audio.wav", wav, "audio/wav")},
            data=data,
            timeout=300,
        )
        took = time.perf_counter() - t0
        latencies.append(round(took, 3))
        try:
            raw = resp.json()
        except Exception:
            raw = {"text": resp.text}
        raw_all.append(raw)
        if not resp.ok:
            return _result(provider, model, clip_id, "file_transcription", "\n".join(texts),
                           latency={"request_s": latencies}, usage={"audio_seconds": len(samples) / sr},
                           raw=raw_all, error=f"HTTP {resp.status_code}: {resp.text[:400]}")
        texts.append((raw.get("text") or "").strip())
    return _result(
        provider, model, clip_id, "file_transcription", "\n".join(t for t in texts if t),
        latency={"request_s": latencies, "total_s": round(time.perf_counter() - t_all, 3)},
        usage={"audio_seconds": len(samples) / sr, "chunks": len(chunks)},
        raw=raw_all,
    )


def run_openai_gpt_transcribe(clip_path: str | Path, clip_id: str, *, model: str | None = None) -> dict[str, Any]:
    env = _require_env(["OPENAI_API_KEY"])
    model = model or os.environ.get("OPENAI_TRANSCRIBE_MODEL", "gpt-transcribe")
    lang = os.environ.get("OPENAI_TRANSCRIBE_LANGUAGE", "zh")
    return run_openai_compatible("openai_gpt_transcribe", "https://api.openai.com/v1", env["OPENAI_API_KEY"],
                                 clip_path, clip_id, model=model, language=lang)


def run_groq_whisper(clip_path: str | Path, clip_id: str, *, model: str | None = None) -> dict[str, Any]:
    env = _require_env(["GROQ_API_KEY"])
    model = model or os.environ.get("GROQ_MODEL", "whisper-large-v3-turbo")
    lang = os.environ.get("GROQ_LANGUAGE", "zh")
    prompt = os.environ.get("GROQ_PROMPT", "香港粵語廣播，請用香港繁體字保留粵語口語及英文原詞。")
    return run_openai_compatible("groq_whisper", "https://api.groq.com/openai/v1", env["GROQ_API_KEY"],
                                 clip_path, clip_id, model=model, language=lang, prompt=prompt)


# ------------------------------------------------ DashScope streaming WebSockets
def _dashscope_ws_url(protocol: str, model: str) -> str:
    workspace = os.environ.get("DASHSCOPE_WORKSPACE_ID", "").strip()
    region = os.environ.get("DASHSCOPE_REGION", "ap-southeast-1").strip() or "ap-southeast-1"
    if not workspace:
        raise RuntimeError(
            "Missing environment variable: DASHSCOPE_WORKSPACE_ID. WebSocket endpoints require your "
            "Model Studio workspace ID (console -> Settings -> Workspace)."
        )
    base = f"wss://{workspace}.{region}.maas.aliyuncs.com/api-ws/v1"
    if protocol == "realtime":
        return f"{base}/realtime?model={model}"
    return f"{base}/inference"


def run_dashscope_stream(
    clip_path: str | Path,
    clip_id: str,
    *,
    provider_id: str,
    model: str,
    protocol: str = "inference",
    keep_dialect: bool = True,
    language: str | None = None,
    context: str | None = None,
    speed: float = 1.0,
) -> dict[str, Any]:
    """Stream a WAV clip to a DashScope realtime ASR model at 1x real-time pace.

    protocol="inference": run-task / binary PCM frames / finish-task
        (qwen-audio-3.1-asr-flash-streaming, fun-asr-realtime).
    protocol="realtime": session.update / base64 append / session.finish
        (qwen3-asr-flash-realtime).

    Endpoints and event names follow the official docs (checked 2026-12-19):
    - https://www.alibabacloud.com/help/en/model-studio/qwen-audio-asr-streaming-websocket-api
    - https://www.alibabacloud.com/help/en/model-studio/qwen-asr-realtime-interaction-process
    - https://www.alibabacloud.com/help/en/model-studio/fun-asr-realtime-websocket-api
    """
    import asyncio
    import uuid

    import websockets

    env = _require_env(["DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"])
    samples, sr = read_wav(clip_path)
    if sr != 16000:
        raise ValueError("DashScope stream adapter expects 16 kHz mono WAV")
    audio_s = len(samples) / sr
    pcm = np.clip(samples * 32768.0, -32768, 32767).astype("<i2").tobytes()
    url = _dashscope_ws_url(protocol, model)
    headers = {"Authorization": f"Bearer {env['DASHSCOPE_API_KEY']}"}
    if protocol == "inference":
        headers["X-DashScope-WorkSpace"] = env["DASHSCOPE_WORKSPACE_ID"]
    else:
        headers["OpenAI-Beta"] = "realtime=v1"

    state: dict[str, Any] = {
        "events": [],
        "sentences": {},
        "order": [],
        "usage": {},
        "error": None,
        "completed": [],
        "partial_events": [],
        "speech_events": [],
        "audio_start_rel": None,
        "service_ms": None,
    }

    async def _run() -> None:
        loop = asyncio.get_running_loop()
        t0 = time.perf_counter()

        def rel() -> float:
            return time.perf_counter() - t0

        started = asyncio.Event()
        done = asyncio.Event()
        sentences: dict[int, dict[str, Any]] = state["sentences"]
        order: list[int] = state["order"]
        events: list[dict[str, Any]] = state["events"]
        usage: dict[str, Any] = state["usage"]

        async with websockets.connect(
            url, additional_headers=headers, max_size=None, open_timeout=20,
            ping_interval=20, ping_timeout=20,
        ) as ws:
            state["connected_s"] = round(rel(), 3)

            async def receiver() -> None:
                try:
                    async for raw in ws:
                        t = rel()
                        try:
                            msg = json.loads(raw)
                        except Exception:
                            continue
                        if protocol == "inference":
                            hdr = msg.get("header") or {}
                            ev = hdr.get("event")
                            payload = msg.get("payload") or {}
                            if ev == "task-started":
                                events.append({"t": round(t, 3), "event": ev})
                                started.set()
                            elif ev == "result-generated":
                                out = payload.get("output") or {}
                                sent = out.get("sentence") or {}
                                if sent.get("heartbeat"):
                                    continue
                                sid = int(sent.get("sentence_id") or 0)
                                text = (sent.get("text") or "").strip()
                                is_end = bool(sent.get("sentence_end"))
                                rec = sentences.get(sid)
                                if rec is None:
                                    rec = {
                                        "sentence_id": sid,
                                        "begin_ms": sent.get("begin_time"),
                                        "end_ms": sent.get("end_time"),
                                        "texts": [],
                                        "first_t": None,
                                        "final_t": None,
                                        "final_text": "",
                                    }
                                    sentences[sid] = rec
                                    order.append(sid)
                                events.append({
                                    "t": round(t, 3), "event": ev, "sentence_id": sid,
                                    "text": text, "sentence_end": is_end,
                                    "begin_ms": sent.get("begin_time"), "end_ms": sent.get("end_time"),
                                })
                                if text:
                                    if rec["first_t"] is None:
                                        rec["first_t"] = t
                                    if not rec["texts"] or rec["texts"][-1] != text:
                                        rec["texts"].append(text)
                                if is_end:
                                    rec["final_text"] = text
                                    rec["final_t"] = t
                                    if sent.get("end_time") is not None:
                                        rec["end_ms"] = sent.get("end_time")
                                u = payload.get("usage")
                                if isinstance(u, dict):
                                    usage.clear()
                                    usage.update(u)
                            elif ev in ("task-finished", "task-failed"):
                                u = payload.get("usage")
                                if isinstance(u, dict):
                                    usage.clear()
                                    usage.update(u)
                                if ev == "task-failed":
                                    state["error"] = (
                                        f"task-failed {hdr.get('error_code')}: {hdr.get('error_message')}"
                                    )
                                events.append({"t": round(t, 3), "event": ev})
                                done.set()
                        else:
                            typ = msg.get("type")
                            if typ in ("input_audio_buffer.speech_started", "input_audio_buffer.speech_stopped"):
                                state["speech_events"].append({"t": round(t, 3), "type": typ})
                                events.append({"t": round(t, 3), "type": typ})
                            elif typ == "conversation.item.input_audio_transcription.text":
                                txt = msg.get("text")
                                if not isinstance(txt, str):
                                    txt = msg.get("transcript") or msg.get("stash") or ""
                                txt = txt.strip() if isinstance(txt, str) else ""
                                item = {"t": round(t, 3), "type": typ, "text": txt}
                                state["partial_events"].append(item)
                                events.append(item)
                            elif typ == "conversation.item.input_audio_transcription.completed":
                                tr = (msg.get("transcript") or msg.get("text") or "").strip()
                                item = {"t": round(t, 3), "type": typ, "transcript": tr}
                                state["completed"].append(item)
                                events.append(item)
                            elif typ == "session.finished":
                                events.append({"t": round(t, 3), "type": typ})
                                done.set()
                            elif typ == "error":
                                state["error"] = f"error event: {msg.get('error') or msg.get('message') or msg}"
                                events.append({"t": round(t, 3), "type": typ, "message": str(state["error"])[:300]})
                                done.set()
                            elif typ == "session.updated":
                                state["session_ready_s"] = round(rel(), 3)
                                events.append({"t": round(t, 3), "type": typ})
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001
                    if not state["error"]:
                        state["error"] = f"receiver: {type(e).__name__}: {e}"
                    done.set()

            recv_task = asyncio.create_task(receiver())
            try:
                if protocol == "inference":
                    task_id = uuid.uuid4().hex
                    params: dict[str, Any] = {"format": "pcm", "sample_rate": 16000}
                    inp: dict[str, Any] = {}
                    if provider_id != "fun_asr_realtime":
                        if keep_dialect:
                            params["keep_dialect"] = True
                        params["language_hints"] = ["zh", "en"]
                        params["max_sentence_silence"] = int(
                            os.environ.get("DASHSCOPE_MAX_SENTENCE_SILENCE_MS", "400")
                        )
                    if context:
                        inp["context"] = [{
                            "role": "user",
                            "content": [{"type": "input_text", "text": context[:2000]}],
                        }]
                    run_msg = {
                        "header": {"action": "run-task", "task_id": task_id, "streaming": "duplex"},
                        "payload": {
                            "task_group": "audio", "task": "asr", "function": "recognition",
                            "model": model, "parameters": params, "input": inp,
                        },
                    }
                    await ws.send(json.dumps(run_msg))
                    await asyncio.wait_for(started.wait(), timeout=15)
                    state["task_started_s"] = round(rel(), 3)
                else:
                    lang = language or os.environ.get("DASHSCOPE_LANGUAGE", "yue")
                    sess: dict[str, Any] = {
                        "modalities": ["text"],
                        "input_audio_format": "pcm",
                        "sample_rate": 16000,
                        "input_audio_transcription": {"language": lang},
                        "turn_detection": {
                            "type": "server_vad",
                            "threshold": float(os.environ.get("DASHSCOPE_VAD_THRESHOLD", "0.2")),
                            "silence_duration_ms": int(os.environ.get("DASHSCOPE_SILENCE_MS", "400")),
                        },
                    }
                    if context:
                        sess["input_audio_transcription"]["corpus"] = {"text": context[:8000]}
                    await ws.send(json.dumps({
                        "event_id": f"event_{int(time.time() * 1000)}",
                        "type": "session.update",
                        "session": sess,
                    }))
                    # Give the server a moment to apply session.update before audio arrives.
                    await asyncio.sleep(0.5)

                audio_t0 = time.perf_counter()
                state["audio_start_rel"] = audio_t0 - t0
                chunk_bytes = 3200  # 100 ms of 16 kHz mono PCM16
                for i in range(0, len(pcm), chunk_bytes):
                    target = audio_t0 + (i / 32000.0) / speed
                    wait = target - time.perf_counter()
                    if wait > 0:
                        await asyncio.sleep(wait)
                    chunk = pcm[i : i + chunk_bytes]
                    if protocol == "inference":
                        await ws.send(chunk)
                    else:
                        await ws.send(json.dumps({
                            "event_id": f"event_{int(time.time() * 1000)}_{i}",
                            "type": "input_audio_buffer.append",
                            "audio": base64.b64encode(chunk).decode("ascii"),
                        }))
                state["audio_sent_rel"] = round(rel(), 3)
                if protocol == "inference":
                    await ws.send(json.dumps({
                        "header": {"action": "finish-task", "task_id": task_id, "streaming": "duplex"},
                        "payload": {"input": {}},
                    }))
                else:
                    await ws.send(json.dumps({
                        "event_id": f"event_{int(time.time() * 1000)}_finish",
                        "type": "session.finish",
                    }))
                state["finish_sent_rel"] = round(rel(), 3)
                try:
                    await asyncio.wait_for(done.wait(), timeout=30)
                except asyncio.TimeoutError:
                    if not state["error"]:
                        state["error"] = "timeout waiting for task-finished/session.finished after finish event"
                state["done_rel"] = round(rel(), 3)
            except Exception as e:  # noqa: BLE001
                if not state["error"]:
                    state["error"] = f"{type(e).__name__}: {e}"
            finally:
                try:
                    await ws.close()
                except Exception:
                    pass
                recv_task.cancel()
                try:
                    await recv_task
                except Exception:
                    pass
                state["total_wall_s"] = round(rel(), 3)

    try:
        asyncio.run(_run())
    except Exception as e:  # noqa: BLE001
        state["error"] = state["error"] or f"{type(e).__name__}: {e}"

    audio_start_rel = state.get("audio_start_rel")
    segments: list[dict[str, Any]] = []
    total_partials = 0
    total_revisions = 0
    finals_changed = 0
    first_latencies: list[float] = []
    final_latencies: list[float] = []

    if protocol == "inference":
        final_texts: list[str] = []
        for idx, sid in enumerate(state["order"]):
            rec = state["sentences"][sid]
            texts: list[str] = rec["texts"]
            final_text = rec["final_text"] or (texts[-1] if texts else "")
            if not final_text and not texts:
                continue
            partial_count = max(0, len(texts) - 1) if rec["final_text"] else len(texts)
            revisions = sum(1 for a, b in zip(texts, texts[1:]) if a != b)
            last_partial = texts[-1] if texts else ""
            first_lat = None
            if rec["first_t"] is not None and audio_start_rel is not None and rec["begin_ms"] is not None:
                first_lat = max(0.0, rec["first_t"] - audio_start_rel - rec["begin_ms"] / 1000.0)
            fin_lat = None
            if rec["final_t"] is not None and audio_start_rel is not None and rec["end_ms"] is not None:
                fin_lat = max(0.0, rec["final_t"] - audio_start_rel - rec["end_ms"] / 1000.0)
            final_differs = bool(texts) and last_partial != final_text
            total_partials += partial_count
            total_revisions += revisions
            finals_changed += 1 if final_differs else 0
            if first_lat is not None:
                first_latencies.append(round(first_lat, 3))
            if fin_lat is not None:
                final_latencies.append(round(fin_lat, 3))
            if first_lat is not None:
                rec_first = round(first_lat, 3)
            else:
                rec_first = None
            segments.append({
                "index": idx,
                "sentence_id": sid,
                "begin_s": round((rec["begin_ms"] or 0) / 1000.0, 2),
                "end_s": round((rec["end_ms"] or 0) / 1000.0, 2) if rec["end_ms"] is not None else None,
                "first_partial_latency_s": rec_first,
                "final_latency_s": round(fin_lat, 3) if fin_lat is not None else None,
                "partial_count": partial_count,
                "partial_revisions": revisions,
                "final_differs_from_last_partial": final_differs,
                "last_partial": last_partial or None,
                "text": final_text,
            })
            if final_text:
                final_texts.append(final_text)
        raw_text = " ".join(t.strip() for t in final_texts if t.strip())
    else:
        comps: list[dict[str, Any]] = state["completed"]
        partials: list[dict[str, Any]] = state["partial_events"]
        speech_started = [e["t"] for e in state["speech_events"] if e["type"].endswith("speech_started")]
        speech_stopped = [e["t"] for e in state["speech_events"] if e["type"].endswith("speech_stopped")]
        prev_t = -1.0
        final_texts = []
        for idx, comp in enumerate(comps):
            tr = comp.get("transcript") or ""
            window = [p["text"] for p in partials if prev_t < p["t"] <= comp["t"] and p["text"]]
            # collapse consecutive duplicates
            collapsed: list[str] = []
            for w in window:
                if not collapsed or collapsed[-1] != w:
                    collapsed.append(w)
            partial_count = len(collapsed)
            revisions = sum(1 for a, b in zip(collapsed, collapsed[1:]) if a != b)
            final_differs = bool(collapsed) and collapsed[-1] != tr
            first_lat = None
            if collapsed:
                fs = [t for t in speech_started if prev_t < t <= comp["t"]]
                if fs:
                    first_lat = max(0.0, window_t(collapsed, partials, prev_t, comp["t"]) - fs[-1])
            fin_lat = None
            ss = [t for t in speech_stopped if prev_t < t <= comp["t"]]
            if ss:
                fin_lat = max(0.0, comp["t"] - ss[-1])
            total_partials += partial_count
            total_revisions += revisions
            finals_changed += 1 if final_differs else 0
            if first_lat is not None:
                first_latencies.append(round(first_lat, 3))
            if fin_lat is not None:
                final_latencies.append(round(fin_lat, 3))
            segments.append({
                "index": idx,
                "first_partial_latency_s": round(first_lat, 3) if first_lat is not None else None,
                "final_latency_s": round(fin_lat, 3) if fin_lat is not None else None,
                "partial_count": partial_count,
                "partial_revisions": revisions,
                "final_differs_from_last_partial": final_differs,
                "last_partial": collapsed[-1] if collapsed else None,
                "text": tr,
            })
            if tr:
                final_texts.append(tr)
            prev_t = comp["t"]
        raw_text = " ".join(t.strip() for t in final_texts if t.strip())

    data_s = (state.get("audio_sent_rel") or 0) - (audio_start_rel or 0)
    finish_tail_s = None
    if state.get("done_rel") is not None and state.get("audio_sent_rel") is not None:
        finish_tail_s = round(state["done_rel"] - state["audio_sent_rel"], 3)

    usage_out: dict[str, Any] = {
        "audio_seconds": round(audio_s, 2),
        "utterances": len(segments),
        "total_partials": total_partials,
        "total_partial_revisions": total_revisions,
        "final_changed_from_last_partial": finals_changed,
        "connection": {
            "connected_s": state.get("connected_s"),
            "audio_feed_s": round(data_s, 2) if data_s else None,
            "finish_to_done_s": finish_tail_s,
        },
    }
    for k in ("duration", "input_tokens", "output_tokens", "total_tokens"):
        if k in state["usage"]:
            usage_out[k] = state["usage"][k]

    latency_out: dict[str, Any] = {
        "first_interim_latency_s": first_latencies,
        "final_latency_s": final_latencies,
        "audio_sent_after_s": state.get("audio_sent_rel"),
        "finish_to_done_s": finish_tail_s,
        "total_wall_s": state.get("total_wall_s"),
        "note": (
            "Timestamps are server event arrival times measured on the benchmark host. "
            "First-interim latency = result arrival − sentence/utterance audio start; "
            "final latency = result arrival − sentence/utterance audio end (or server speech_stopped). "
            "Includes network latency."
        ),
    }
    return _result(
        provider_id,
        model,
        clip_id,
        f"streaming_ws_{protocol}_1x",
        raw_text,
        segments=segments,
        latency=latency_out,
        usage=usage_out,
        raw={
            "endpoint": url,
            "event_count": len(state["events"]),
            "events_tail": state["events"][-25:],
            "error": state["error"],
        },
        error=state["error"],
    )


def window_t(collapsed: list[str], partials: list[dict[str, Any]], prev_t: float, comp_t: float) -> float:
    """Return the arrival time of the first partial text in the collapsed window."""
    first_text = collapsed[0]
    for p in partials:
        if prev_t < p["t"] <= comp_t and p["text"] == first_text:
            return float(p["t"])
    return comp_t


ALIAS_REGISTRY: dict[str, str] = {
    "local_sensevoice": "local_sensevoice",
    "local_sensevoice_streaming": "local_sensevoice",
    "sensevoice_10s": "local_sensevoice",
    "sensevoice_20s": "local_sensevoice",
    "sensevoice_30s": "local_sensevoice",
    "deepseek_asr_5s": "deepseek_asr",
    "deepseek_asr_10s": "deepseek_asr",
    "deepseek_asr_20s": "deepseek_asr",
    "deepseek_asr_30s": "deepseek_asr",
    "deepseek_asr_full": "deepseek_asr",
    "deepseek_flash_correction": "deepseek_flash_correction",
}

PROVIDERS: dict[str, Callable[..., dict[str, Any]]] = {
    "local_sensevoice": lambda clip_path, clip_id, **kw: run_local_sensevoice(clip_path, clip_id),
    "local_sensevoice_streaming": lambda clip_path, clip_id, **kw: run_local_sensevoice_stream(clip_path, clip_id),
    "sensevoice_10s": lambda clip_path, clip_id, **kw: run_local_sensevoice_fixed(
        clip_path, clip_id, 10.0, provider_id="sensevoice_10s"),
    "sensevoice_20s": lambda clip_path, clip_id, **kw: run_local_sensevoice_fixed(
        clip_path, clip_id, 20.0, provider_id="sensevoice_20s"),
    "sensevoice_30s": lambda clip_path, clip_id, **kw: run_local_sensevoice_fixed(
        clip_path, clip_id, 30.0, provider_id="sensevoice_30s"),
    "deepseek_asr": lambda clip_path, clip_id, **kw: run_deepseek_asr(
        clip_path, clip_id, chunk_seconds=kw.get("chunk_seconds"), provider_id="deepseek_asr"),
    "deepseek_asr_5s": lambda clip_path, clip_id, **kw: run_deepseek_asr(
        clip_path, clip_id, chunk_seconds=5.0, provider_id="deepseek_asr_5s"),
    "deepseek_asr_10s": lambda clip_path, clip_id, **kw: run_deepseek_asr(
        clip_path, clip_id, chunk_seconds=10.0, provider_id="deepseek_asr_10s"),
    "deepseek_asr_20s": lambda clip_path, clip_id, **kw: run_deepseek_asr(
        clip_path, clip_id, chunk_seconds=20.0, provider_id="deepseek_asr_20s"),
    "deepseek_asr_30s": lambda clip_path, clip_id, **kw: run_deepseek_asr(
        clip_path, clip_id, chunk_seconds=30.0, provider_id="deepseek_asr_30s"),
    "deepseek_asr_full": lambda clip_path, clip_id, **kw: run_deepseek_asr(
        clip_path, clip_id, chunk_seconds=None, provider_id="deepseek_asr_full"),
    "deepseek_flash_correction": lambda clip_path, clip_id, **kw: run_deepseek_flash_correction(
        clip_path, clip_id, base_text=kw.get("context")),
    "qwen_audio_3_1_flash_streaming": lambda clip_path, clip_id, **kw: run_dashscope_stream(
        clip_path, clip_id, provider_id="qwen_audio_3_1_flash_streaming",
        model=kw.get("model") or "qwen-audio-3.1-asr-flash-streaming", protocol="inference",
        keep_dialect=kw.get("keep_dialect", True), context=kw.get("context")),
    "qwen3_asr_flash_realtime": lambda clip_path, clip_id, **kw: run_dashscope_stream(
        clip_path, clip_id, provider_id="qwen3_asr_flash_realtime",
        model=kw.get("model") or "qwen3-asr-flash-realtime", protocol="realtime",
        language=kw.get("language"), context=kw.get("context")),
    "fun_asr_realtime": lambda clip_path, clip_id, **kw: run_dashscope_stream(
        clip_path, clip_id, provider_id="fun_asr_realtime",
        model=kw.get("model") or "fun-asr-realtime", protocol="inference",
        keep_dialect=False, context=kw.get("context")),
    "qwen_audio_3_1_flash": lambda clip_path, clip_id, **kw: run_qwen_audio_flash(
        clip_path, clip_id, context=kw.get("context"), prompt=kw.get("prompt")),
    "gemini_flash": lambda clip_path, clip_id, **kw: run_gemini(
        clip_path, clip_id, model=kw.get("model"), chunk_seconds=kw.get("chunk_seconds"),
        context=kw.get("context")),
    "azure_speech_zh_hk": lambda clip_path, clip_id, **kw: run_azure_speech(clip_path, clip_id),
    "openai_gpt_transcribe": lambda clip_path, clip_id, **kw: run_openai_gpt_transcribe(clip_path, clip_id),
    "groq_whisper": lambda clip_path, clip_id, **kw: run_groq_whisper(clip_path, clip_id),
}
