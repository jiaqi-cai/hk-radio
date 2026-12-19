# HK Radio ASR Benchmark

Independent model-selection benchmark for evaluating cloud Cantonese/English ASR and native-audio multimodal models against the app's on-device SenseVoice-Small baseline. **Does not modify or depend on the Android app's production code.**

See [`REPORT.md`](REPORT.md) for findings, model registry with official pricing/quota links, stream protocol checks and benchmark results.

## Setup

```bash
cd tools/asr-benchmark
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill API keys locally; .env is git-ignored
```

The local baseline reads the model files already present in the repo's `models-cache/` directory (set `SENSEVOICE_MODEL_DIR` to override).

## Usage

```bash
.venv/bin/python bench.py providers                 # registry + key status
.venv/bin/python bench.py inspect                   # verify HLS / Icecast streams
.venv/bin/python bench.py capture --stream rthk1 --seconds 120
.venv/bin/python bench.py capture --stream talkonly --seconds 120

# full local matrix: offline VAD baseline, 2.2-3.3 s app-loop replay, fixed 10/20/30 s chunks
.venv/bin/python bench.py suite --suite local

# DeepSeek matrix (requires DEEPSEEK_API_KEY; CNY 1 budget cap enforced):
#   ASR 5/10/20/30 s chunks + full 120 s, then DeepSeek V4.1 Flash text correction on the local replay transcript
.venv/bin/python bench.py suite --suite deepseek

# single runs
.venv/bin/python bench.py run --provider local_sensevoice --clip-id rthk1_120s
.venv/bin/python bench.py run --provider deepseek_asr_full --clip-id rthk1_120s
.venv/bin/python bench.py run --provider deepseek_asr_10s --clip-id rthk1_120s
.venv/bin/python bench.py run --provider deepseek_flash_correction --clip-id rthk1_120s

# local 1x real-time streaming replay (app loop: VAD + 200 ms partials + 2.2-3.3 s chunk commits; ~2 min per 120 s clip)
.venv/bin/python bench.py run --provider local_sensevoice_streaming --clip-id rthk1_120s
.venv/bin/python bench.py run --provider local_sensevoice_streaming --clip-id talkonly_120s

# cloud providers (only run when key is present; costs apply per provider quota)
.venv/bin/python bench.py run --provider qwen_audio_3_1_flash --clip-id rthk1_120s
.venv/bin/python bench.py run --provider qwen_audio_3_1_flash_streaming --clip-id rthk1_120s   # WebSocket, 1x pace
.venv/bin/python bench.py run --provider qwen3_asr_flash_realtime --clip-id rthk1_120s      # WebSocket, 1x pace, language=yue
.venv/bin/python bench.py run --provider fun_asr_realtime --clip-id rthk1_120s              # WebSocket, 1x pace
.venv/bin/python bench.py run --provider gemini_flash --clip-id rthk1_120s --chunk-seconds 20
.venv/bin/python bench.py run --provider azure_speech_zh_hk --clip-id rthk1_120s
.venv/bin/python bench.py run --provider groq_whisper --clip-id rthk1_120s
.venv/bin/python bench.py run --provider openai_gpt_transcribe --clip-id rthk1_120s

.venv/bin/python bench.py report                    # regenerate REPORT.md

# offline unit tests (metrics, playlist parser, registry, missing-key handling)
.venv/bin/python -m unittest discover -s tests -v
```

### Layout

- `registry.py`: candidate models with verified model IDs, regions, Cantonese support, free quota, pricing and official doc URLs.
- `providers.py`: local SenseVoice baseline (offline VAD, 1× streaming app-loop replay, fixed 10/20/30 s chunks) + DeepSeek adapters (`POST /v1/tools/asr` non-streaming per-second-billed ASR; `deepseek-flash` conservative text post-correction with thinking disabled) + HTTP adapters (DashScope Qwen-Audio-3.1-ASR-Flash, Gemini Flash, Azure zh-HK short-audio REST, OpenAI/Groq transcription) + 1× real-time WebSocket adapters for DashScope streaming models (`qwen-audio-3.1-asr-flash-streaming`, `qwen3-asr-flash-realtime`, `fun-asr-realtime`; untested until credentials are provided). Tencent Cloud WebSocket signing is listed in the registry but not implemented yet.
- `bench.py suite --suite deepseek` runs the DeepSeek experiment matrix with a hard CNY budget cap (default 1.00, env `DEEPSEEK_BUDGET_CNY` or `--max-cny`): worst-case estimate is checked before any call, and running spend (at list/peak prices) is tracked after each call.
- `streams.py`: HLS playlist parser, Icecast/continuous stream prober, ffmpeg 16 kHz mono PCM capture.
- `metrics.py`: HK-Traditional normalisation, Chinese CER, English WER, Cantonese colloquial retention, English token recall, proper-noun recall. **CER/WER are only computed when the reference is human-verified.**
- `references/`: human ground truth (currently unverified placeholders → no CER/WER yet).
- `captured/`: test WAVs (git-ignored).
- `results/`: raw provider outputs, latency, usage and evaluated metrics JSON. `results/local_sensevoice/` holds the offline VAD baseline; `results/local_sensevoice_streaming/` holds the 1× real-time replay (first-interim latency, final latency, partial revisions). The replay mirrors `CaptionEngine.kt`'s loop: VAD endpointing, 200 ms partial cadence, 2.2 s quiet / 3.3 s hard-cap force-commit with a 0.5 s overlap tail, and suffix/prefix overlap-word stripping (synchronous host-CPU decoding, ≤~3.8 s per decode).
- `playlists/`: saved stream inspection results.

### Cost controls

- No paid call is made by `inspect` / `capture` / `local_sensevoice` / `report`.
- Cloud adapters require the matching environment variables in `.env` (chmod 600, git-ignored); if absent they fail with a clear missing-key error and make no request.
- DeepSeek keys are never written to source, results or the report. The DeepSeek suite budget defaults to CNY 1.00 and aborts before exceeding it.
- Prefer free tiers first: Gemini Flash free tier, Qwen-Audio-3.1 1M token quota (Singapore, 90 days), Azure F0 5 h/month, Tencent 5 h/month, Groq free tier. Re-check current pricing before running anything beyond benchmark clips.
