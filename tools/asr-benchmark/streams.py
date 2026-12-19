"""Stream inspection and audio capture helpers for HK radio benchmark clips."""

from __future__ import annotations

import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) HKRadioBenchmark/1.0"

REPRESENTATIVE_STREAMS: dict[str, str] = {
    "rthk1": "https://rthkaudio1-lh.akamaihd.net/i/radio1_1@355864/index_56_a-p.m3u8",
    "rthk3": "https://rthkradio3-live.akamaized.net/hls/live/2040079/radio3/master.m3u8",
    "rthk4": "https://rthkradio4-live.akamaized.net/hls/live/2040080/radio4/master.m3u8",
    "rthk5": "https://rthkradio5-live.akamaized.net/hls/live/2040081/radio5/master.m3u8",
    "talkonly": "https://live.talkonly.net:8443/talkonly.mp3",
    "voa_english": "https://voa-ingest.akamaized.net/hls/live/2033874/tvmc06/playlist.m3u8",
}


def _fetch(url: str, timeout: float = 15.0, max_bytes: int = 512 * 1024) -> requests.Response:
    """GET with a hard byte cap so continuous MP3/AAC streams do not hang."""
    resp = requests.get(url, headers={"User-Agent": UA}, timeout=timeout, allow_redirects=True, stream=True)
    chunks: list[bytes] = []
    total = 0
    try:
        for chunk in resp.iter_content(8192):
            chunks.append(chunk)
            total += len(chunk)
            if total >= max_bytes:
                break
    finally:
        resp.close()
    resp._content = b"".join(chunks)
    resp._content_consumed = True
    return resp


def parse_m3u8(url: str, text: str) -> dict[str, Any]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    info: dict[str, Any] = {
        "url": url,
        "is_master": False,
        "variants": [],
        "extinf_count": 0,
        "extinf_values": [],
        "target_duration": None,
        "media_sequence": None,
        "program_date_time_first": None,
        "program_date_time_last": None,
        "playlist_type": None,
        "endlist": False,
        "segments": [],
    }
    pending_duration = None
    pending_pdt = None
    for ln in lines:
        if ln.startswith("#EXT-X-STREAM-INF"):
            info["is_master"] = True
        elif ln.startswith("#EXT-X-TARGETDURATION:"):
            info["target_duration"] = float(ln.split(":", 1)[1])
        elif ln.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            info["media_sequence"] = int(ln.split(":", 1)[1])
        elif ln.startswith("#EXT-X-PLAYLIST-TYPE:"):
            info["playlist_type"] = ln.split(":", 1)[1]
        elif ln.startswith("#EXT-X-ENDLIST"):
            info["endlist"] = True
        elif ln.startswith("#EXTINF:"):
            val = ln.split(":", 1)[1].split(",", 1)[0]
            try:
                pending_duration = float(val)
            except ValueError:
                pending_duration = 0.0
            info["extinf_count"] += 1
            info["extinf_values"].append(pending_duration)
        elif ln.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
            pending_pdt = ln.split(":", 1)[1]
            if info["program_date_time_first"] is None:
                info["program_date_time_first"] = pending_pdt
            info["program_date_time_last"] = pending_pdt
        elif not ln.startswith("#"):
            full = ln if ln.startswith("http") else urljoin(url, ln)
            if info["is_master"] and "EXT-X-STREAM-INF" in text:
                # Could be variant URI (if pending stream-inf) or media segment after master block.
                if not info["variants"] or len(info["variants"]) == info["variants"].count(ln) + 0:
                    pass
            if ln.endswith(".m3u8") or (".m3u8" in ln and info["extinf_count"] == 0):
                info["variants"].append({"uri": ln, "url": full})
            else:
                info["segments"].append({"uri": ln, "url": full, "duration": pending_duration, "pdt": pending_pdt})
            pending_duration = None
            pending_pdt = None
    return info


def resolve_hls(url: str, max_depth: int = 4) -> dict[str, Any]:
    """Follow master playlists to a media playlist and summarise its live window."""
    chain = []
    cur = url
    last_resp = None
    for _ in range(max_depth):
        resp = _fetch(cur)
        chain.append({"url": cur, "status": resp.status_code, "final_url": resp.url})
        if resp.status_code != 200:
            return {"url": url, "error": f"HTTP {resp.status_code}", "chain": chain}
        last_resp = resp
        cur = resp.url
        text = resp.text
        if "#EXT-X-STREAM-INF" in text:
            # choose last/first variant listed; follow first variant URI
            variants = parse_m3u8(cur, text)["variants"]
            if not variants:
                return {"url": url, "error": "master playlist without variant", "chain": chain}
            cur = variants[0]["url"]
            continue
        break
    info = parse_m3u8(cur, last_resp.text if last_resp is not None else "")
    durations = info["extinf_values"]
    info.update({
        "source_url": url,
        "final_url": cur,
        "chain": chain,
        "is_hls": True,
        "live_window_s": round(sum(durations), 2) if durations else None,
        "min_segment_s": min(durations) if durations else None,
        "max_segment_s": max(durations) if durations else None,
        "is_live": not info["endlist"],
        "inspection_time_utc": datetime.now(timezone.utc).isoformat(),
    })
    # Typical live playlist: segments in the Media Playlist are the available DVR window.
    info["seekable_window_note"] = (
        "Playlist lists live segments without EXT-X-ENDLIST; available window is bounded by the "
        "media playlist size and server retention (typically ~3-10 segments). Client-side delay "
        "must come from buffering received audio, not server DVR."
    )
    info.pop("segments", None)
    return info


def probe_stream(url: str, timeout_s: float = 15.0) -> dict[str, Any]:
    """Use ffprobe to check a non-HLS/continuous stream."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=format_name,bit_rate,duration:stream=codec_name,sample_rate,channels,bit_rate",
        "-of", "json", "-timeout", str(int(timeout_s * 1e6)),
        "-i", url,
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s + 10)
        data = json.loads(out.stdout or "{}")
        return {"url": url, "is_hls": False, "ffprobe": data, "stderr": out.stderr.strip()[:500],
                "inspection_time_utc": datetime.now(timezone.utc).isoformat()}
    except Exception as e:
        return {"url": url, "error": str(e)}


def inspect_stream(url: str) -> dict[str, Any]:
    try:
        r = _fetch(url, timeout=12)
    except Exception as e:
        return {"url": url, "error": str(e)}
    if r.status_code == 200 and ("#EXTM3U" in r.text[:200] or r.url.endswith(".m3u8")):
        res = resolve_hls(url)
        return res
    if r.status_code == 200 and ("#EXTM3U" in r.text[:200] or "#EXT-X-" in r.text[:2000]):
        return resolve_hls(url)
    # Not HLS (Icecast/Shoutcast often reject HEAD but GET works; ffprobe handled it above)
    info = probe_stream(url)
    info["probe_http_status"] = r.status_code
    info["continuous_live_note"] = (
        "Continuous MP3/AAC live stream (Icecast/Shoutcast): server exposes only current audio; "
        "no arbitrary seek into past/future. Fixed playback delay requires client-side buffering."
    )
    return info


def capture_to_wav(url: str, seconds: float, out_wav: Path) -> dict[str, Any]:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-user_agent", UA, "-t", str(seconds), "-i", url,
        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out_wav),
    ]
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=seconds + 90)
    meta = {
        "source_url": url,
        "file": str(out_wav),
        "requested_seconds": seconds,
        "capture_started_utc": datetime.fromtimestamp(t0, timezone.utc).isoformat(),
        "capture_wall_s": round(time.time() - t0, 2),
        "ffmpeg_exit": proc.returncode,
        "ffmpeg_stderr": proc.stderr.strip()[:500],
    }
    if proc.returncode == 0 and out_wav.exists():
        data = out_wav.read_bytes()
        meta.update({
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "format": "WAV PCM 16-bit, 16 kHz, mono",
            "note": "Live capture; different capture times have different programme content.",
        })
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(out_wav)],
            capture_output=True, text=True,
        )
        try:
            meta["duration_s"] = float(probe.stdout.strip())
        except Exception:
            pass
        out_wav.with_suffix(".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    return meta


if __name__ == "__main__":
    import sys

    urls = sys.argv[1:] or REPRESENTATIVE_STREAMS.values()
    for u in urls:
        print(json.dumps(inspect_stream(u), ensure_ascii=False, indent=2))
