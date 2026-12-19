# HK Radio — Cloud ASR / Audio-LLM Evaluation & Benchmark Report

Generated: 2026-12-19 07:48 UTC

Scope: Phase 1 model selection benchmark only. **No Android production code was modified.** Existing `CaptionAudioProcessor` / `CaptionSession` / `CaptionState` / `OpenCC.toHK()` pipeline remains the baseline and the reuse target for any future cloud provider.

## 1. Executive summary (current status)

- Candidate models/services researched and verified against official docs: **12**.
- Providers with usable credentials in this environment: **deepseek_asr, deepseek_flash_correction**.
- **Cloud/hybrid results present**: `deepseek_asr_5s` (2 clip(s)), `deepseek_asr_10s` (2 clip(s)), `deepseek_asr_20s` (2 clip(s)), `deepseek_asr_30s` (2 clip(s)), `deepseek_asr_full` (2 clip(s)), `deepseek_flash_correction` (2 clip(s)). Same captured WAV clips were used for every provider.
- **No CER/WER numbers are reported yet**: the captured live clips do not have a human-verified reference transcript. Per task requirements, unverified AI drafts are not used as ground truth; side-by-side transcripts and descriptive statistics are provided instead.
- **Local SenseVoice baseline completed** (offline VAD-segmented, host CPU): `rthk1_120s`: 120.0 s audio, 10 VAD segments, decode 1271.5 ms (RTF 0.0106), wall 1.89 s; `talkonly_120s`: 120.0 s audio, 15 VAD segments, decode 1362.3 ms (RTF 0.0114), wall 1.98 s.
- **Local 1× streaming replay completed**: `rthk1_120s`: first interim 0.19 / 0.25 / 0.29 s, final 0.04 / 0.06 / 0.12 s (min/median/max), 462 partials / 352 revisions; `talkonly_120s`: first interim 0.18 / 0.26 / 0.28 s, final 0.05 / 0.07 / 0.13 s (min/median/max), 465 partials / 338 revisions.
- **DeepSeek ASR executed** on 10 provider/clip results (94 HTTP requests): promo-price spend CNY 0.1300 (list CNY 0.2600), within the CNY 1.00 cap.
- **DeepSeek V4.1 Flash text correction executed** on 2 clip(s): CNY 0.00626 at idle / CNY 0.01252 at peak list prices.
- **Stream inspection** completed for RTHK 1/3/4/5, Talkonly and VOA: live HLS playlists expose only a short rolling window (RTHK: 3×10 s) and no DVR; delayed-playback for non-streaming models would need a client-side buffer, not HLS seek.

## 2. Existing architecture notes (from source review)

- `CaptionEngine.kt`: `CaptionAudioProcessor` (Media3 `BaseAudioProcessor`) receives decoded PCM from ExoPlayer, downmixes to mono and resamples to 16 kHz with a streaming linear resampler, emitting 512-sample (32 ms) chunks.
- `CaptionSession` runs Silero VAD (`threshold=0.42`, `min_silence=0.5 s`, `max_speech=9 s`), keeps 0.5 s overlap between chunks, force-commits long continuous speech once `2.2 s` of new speech accumulates (preferring quiet frames, hard cap 3.3 s), zero-pads each decode with 0.35 s leading / 0.20 s trailing silence, and strips duplicated overlap words.
- `CaptionManager` exposes `CaptionState.enabled/active/initializing/partial/lines`; model files (~238 MB) are downloaded on first use from Hugging Face / hf-mirror / GitHub into app-private storage.
- `PlaybackService.kt`: Media3 `MediaSessionService` + ExoPlayer; mirrors the newest caption into `MediaMetadata` via same-URI `replaceMediaItem` (seamless), adds MediaSession custom command `Captions`, and keeps a single system media surface.
- `MainActivity.kt` / `MainViewModel.kt`: Compose UI with full-screen caption view, auto-follow scrolling, existing `MediaController` lifecycle handling — all reusable for a cloud `AsrSession` provider.
- `OpenCC.kt`: Simplified → Hong Kong Traditional conversion using bundled OpenCC `s2hk` dictionaries (`STPhrases`, `STCharacters`, `HKVariantsPhrases`, `HKVariants`); reused for normalising cloud model outputs too.
- `seed_stations.json`: 159 built-in stations; 32 marked HLS (`hls=true`), 127 non-HLS (stream URLs may still be HLS/PLS).

## 3. Candidate model / API landscape (verified 2026-12-19)

| Provider id | Model / API | Mode | Cantonese & code-switch | Free tier | List price (Dec 2026) | Key status |
| --- | --- | --- | --- | --- | --- | --- |
| `local_sensevoice` | SenseVoice-Small (Cantonese fine-tuned INT8) + Silero VAD<br>`sensevoice-small-yue-int8 (2025-09-09)` | local | Cantonese fine-tuned on WenetSpeech-Yue (21.8k h); output converted Simplified->HK Traditional via OpenCC s2hk | Free / offline | $0 API cost; device CPU/battery | n/a (local) |
| `deepseek_asr` | DeepSeek ASR<br>`deepseek-asr (POST https://api.deepseek.com/v1/tools/asr)` | non_streaming | Cantonese (yue) and English natively supported among 22 languages; language auto-detected, no language parameter; no prompt parameter documented. | No free quota listed; uses existing DeepSeek account balance. | CNY 0.39/hour audio (limited-time 50% off; list CNY 0.78/hour), billed per second with partial seconds rounded up. | ready |
| `deepseek_flash_correction` | DeepSeek V4.1 Flash text post-correction (hybrid)<br>`deepseek-flash` | hybrid | Text-only LLM correction of SenseVoice output; strict prompt limits edits to obvious homophones/typos/segmentation/punctuation and forbids translating Cantonese into Mandarin/written Chinese or adding content. | No free quota; token-billed from DeepSeek balance. | CNY per 1M tokens (idle / peak): input cache miss 1 / 2, cache hit 0.02 / 0.04, output 4 / 8. Idle = weekends + weekdays outside 09-12 and 14-18 Beijing time. | ready |
| `qwen_audio_3_1_flash` | Qwen-Audio-3.1-ASR-Flash<br>`qwen-audio-3.1-asr-flash` | non_streaming | Cantonese listed among supported Chinese dialects; default dialect output is standard Mandarin text, set keep_dialect=true to retain Cantonese expressions. Chinese/English code-switching supported. | Official English pricing page (2026-12): 1,000,000 input tokens free quota in Singapore, 90 days from activation/model release. Console/region promotions vary. | Singapore: $0.15/M input tokens, $0.47/M output tokens. Beijing: $0.113/M input, $0.382/M output. | missing DASHSCOPE_API_KEY |
| `qwen_audio_3_1_flash_streaming` | Qwen-Audio-3.1-ASR-Flash-Streaming<br>`qwen-audio-3.1-asr-flash-streaming` | streaming | Cantonese listed among supported dialects; keep_dialect parameter controls whether dialect expressions are retained. Chinese/English seamless switching. | Official English pricing page (2026-12): 1,000,000 tokens free quota in Singapore, 90 days. | Singapore: $0.93/M input tokens, $0.70/M output tokens. Beijing: $0.848/M input, $0.636/M output. | missing DASHSCOPE_API_KEY, DASHSCOPE_WORKSPACE_ID |
| `qwen3_asr_flash_realtime` | Qwen3-ASR-Flash-Realtime<br>`qwen3-asr-flash-realtime, qwen3-asr-flash-realtime-2026-02-10` | streaming | Multilingual auto language detection; language='yue' explicitly supported; server VAD or manual commit mode; no word/sentence timestamps. | Beijing: 36,000 s (10 h) free quota, 90 days. Singapore: no free quota listed on pricing page. | Beijing: $0.000047/s (~$0.17/h). Singapore: $0.000090/s (~$0.32/h). | missing DASHSCOPE_API_KEY, DASHSCOPE_WORKSPACE_ID |
| `fun_asr_realtime` | Fun-ASR-Realtime<br>`fun-asr-realtime, fun-asr-realtime-2026-02-28` | streaming | Cantonese listed among 16 dialects / 30 languages (2026-07 upgrade); Chinese-English switching; punctuation/ITN fixed on; VAD fixed on. | Beijing pricing page: 36,000 s (10 h) free quota for fun-asr-realtime, 90 days. Singapore: no free quota listed. | Beijing: $0.000047/s (~$0.17/h). Singapore: $0.000090/s (~$0.32/h). | missing DASHSCOPE_API_KEY, DASHSCOPE_WORKSPACE_ID |
| `gemini_flash` | Gemini Flash (native audio multimodal)<br>`gemini-3.8-flash, gemini-3.6-flash, gemini-3.5-flash-lite, gemini-3.1-flash-lite` | multimodal | General audio understanding, supports transcription with prompt instructions; Cantonese accuracy must be benchmarked. Prompt can enforce verbatim HK Cantonese / Traditional Chinese. | Free tier available for Gemini 3.8 Flash / 3.6 Flash / 3.5 Flash-Lite / 3.1 Flash-Lite; inputs/outputs on free tier may be used to improve Google products; exact RPM/TPM/RPD shown only in AI Studio | Gemini 3.8 Flash Standard paid: $0.75/M input + $3.75/M output through 2026-12-31, then $1.50/M + $7.50/M from 2027-01-01 (intro pricing). Audio tokenised ~32 tokens/s (≈1,920 tokens/min) per audio docs (newer docs note 25 tokens/s for Gemini 4 family). | missing GEMINI_API_KEY |
| `azure_speech_zh_hk` | Azure AI Speech - Real-time Speech to Text (zh-HK)<br>`Speech SDK realtime zh-HK, Short-audio REST zh-HK` | streaming | zh-HK (Cantonese, Traditional) explicitly supported for real-time transcription, custom speech/phrase lists, post-stream refinement; yue-CN simplified locale also exists. | F0 free tier: 5 audio hours/month real-time transcription (shared standard+custom), 1 concurrent request; batch not included in F0. | S0 pay-as-you-go: $1.00/hour real-time standard transcription, billed per second; custom $1.20/hour. | missing AZURE_SPEECH_KEY, AZURE_SPEECH_REGION |
| `tencent_asr` | Tencent Cloud ASR - Real-time WebSocket (粤语/中英)<br>`16k_yue, 16k_zh_en, 16k_zh_en_2.0, Hy-ASR-3.0-preview` | streaming | Cantonese engines: 16k_yue (Cantonese), 16k_zh_en / 16k_zh_en_2.0 (Mandarin+English+31 dialects incl. Cantonese), Hy-ASR-3.0-preview / Hy-ASR; hotwords & context supported on newer engines. | Monthly free quota: real-time speech recognition 5 audio hours/month (new-user packages also 5 h); 大模型2.0 engines have no free quota per pricing overview. | Classic real-time ASR pay-as-you-go ¥3.20/hour (0-299 h/day tier); prepaid 30 h ¥90. Big-model 2.0 family priced separately (no free hours). | missing TENCENT_APP_ID, TENCENT_SECRET_ID, TENCENT_SECRET_KEY |
| `openai_gpt_transcribe` | OpenAI gpt-transcribe / gpt-live-transcribe<br>`gpt-transcribe, gpt-live-transcribe, gpt-realtime-whisper` | non_streaming | gpt-transcribe accepts language codes including yue and zh-hk; accuracy for HK Cantonese/code-switch must be benchmarked. | No free audio quota listed on pricing page. | gpt-transcribe $0.0045/min (~$0.27/h); gpt-live-transcribe & gpt-realtime-whisper $0.017/min (~$1.02/h). Legacy whisper-1 / gpt-4o-transcribe models retire 2027-02-26. | missing OPENAI_API_KEY |
| `groq_whisper` | Groq Whisper Large v3 / Large v3 Turbo<br>`whisper-large-v3-turbo, whisper-large-v3` | non_streaming | Whisper multilingual; Cantonese supported but no HK-specific tuning; outputs may mix Simplified/Traditional and hallucinate on long audio. | Free tier with 25 MB file limit (rate limits per Groq console). | whisper-large-v3-turbo $0.04/hour; whisper-large-v3 $0.111/hour. | missing GROQ_API_KEY |

### Detailed notes and official sources

**`local_sensevoice` — SenseVoice-Small (Cantonese fine-tuned INT8) + Silero VAD** (Local (sherpa-onnx))

- Model ID(s): `sensevoice-small-yue-int8 (2025-09-09)`
- Regions: On device (no network)
- Streaming/limits: Simulated streaming: VAD + 2.6-2.8 s chunked decode with 0.5 s overlap
- Prompt/context: No prompt/hotwords; context limited to current chunk
- Cantonese: Cantonese fine-tuned on WenetSpeech-Yue (21.8k h); output converted Simplified->HK Traditional via OpenCC s2hk
- Free tier: Free / offline
- Price: $0 API cost; device CPU/battery
- Docs: https://github.com/k2-fsa/sherpa-onnx ; https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09

**`deepseek_asr` — DeepSeek ASR** (DeepSeek)

- Model ID(s): `deepseek-asr (POST https://api.deepseek.com/v1/tools/asr)`
- Regions: Global DeepSeek API (api.deepseek.com)
- Streaming/limits: HTTP multipart/form-data, field `file`; 16-bit PCM WAV (8/16/22.05/24/32/44.1/48 kHz) or Ogg Opus; <= 120 s and <= 8 MiB per request; upload within 10 min; no streaming ASR (one full-file result per request).
- Prompt/context: None documented: no prompt, no hotwords, no previous-transcript context parameter.
- Cantonese: Cantonese (yue) and English natively supported among 22 languages; language auto-detected, no language parameter; no prompt parameter documented.
- Free tier: No free quota listed; uses existing DeepSeek account balance.
- Price: CNY 0.39/hour audio (limited-time 50% off; list CNY 0.78/hour), billed per second with partial seconds rounded up.
- Benchmark notes: Implemented against the official /v1/tools/asr endpoint (multipart `file`). Tested on 2026-12-19 with 5/10/20/30 s chunks and the full 120 s clip; results in `results/deepseek_asr_*`.
- Docs: https://api-docs.deepseek.com/zh-cn/guides/asr/ ; https://api-docs.deepseek.com/zh-cn/quick_start/pricing

**`deepseek_flash_correction` — DeepSeek V4.1 Flash text post-correction (hybrid)** (DeepSeek)

- Model ID(s): `deepseek-flash`
- Regions: Global DeepSeek API (api.deepseek.com, OpenAI-compatible Chat Completions)
- Streaming/limits: Not ASR; runs after text exists. Chat Completions with thinking mode disabled; 1M context, 384K max output.
- Prompt/context: System + user prompt with the full base transcript; can be run per utterance or per full transcript.
- Cantonese: Text-only LLM correction of SenseVoice output; strict prompt limits edits to obvious homophones/typos/segmentation/punctuation and forbids translating Cantonese into Mandarin/written Chinese or adding content.
- Free tier: No free quota; token-billed from DeepSeek balance.
- Price: CNY per 1M tokens (idle / peak): input cache miss 1 / 2, cache hit 0.02 / 0.04, output 4 / 8. Idle = weekends + weekdays outside 09-12 and 14-18 Beijing time.
- Benchmark notes: Implemented with `thinking.type=disabled`, temperature 0. Base transcript = SenseVoice app-loop streaming replay output. Results in `results/deepseek_flash_correction`.
- Docs: https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/ ; https://api-docs.deepseek.com/zh-cn/quick_start/pricing

**`qwen_audio_3_1_flash` — Qwen-Audio-3.1-ASR-Flash** (Alibaba Cloud Model Studio (DashScope))

- Model ID(s): `qwen-audio-3.1-asr-flash`
- Regions: Singapore (International), China (Beijing); separate API keys/endpoints per region
- Streaming/limits: HTTP sync (optional SSE output); audio <= 5 min, <= 2 GB per request
- Prompt/context: Context messages + instant/precompiled hotwords; controllable dialect ASR; native text polishing (can be disabled)
- Cantonese: Cantonese listed among supported Chinese dialects; default dialect output is standard Mandarin text, set keep_dialect=true to retain Cantonese expressions. Chinese/English code-switching supported.
- Free tier: Official English pricing page (2026-12): 1,000,000 input tokens free quota in Singapore, 90 days from activation/model release. Console/region promotions vary.
- Price: Singapore: $0.15/M input tokens, $0.47/M output tokens. Beijing: $0.113/M input, $0.382/M output.
- Docs: https://www.alibabacloud.com/help/en/model-studio/qwen-audio-3-1-asr-flash ; https://www.alibabacloud.com/help/en/model-studio/model-pricing ; https://www.alibabacloud.com/help/en/model-studio/qwen-speech-recognition ; https://www.alibabacloud.com/help/en/model-studio/improve-asr-accuracy

**`qwen_audio_3_1_flash_streaming` — Qwen-Audio-3.1-ASR-Flash-Streaming** (Alibaba Cloud Model Studio (DashScope))

- Model ID(s): `qwen-audio-3.1-asr-flash-streaming`
- Regions: Singapore (International), China (Beijing)
- Streaming/limits: WebSocket binary audio stream; intermediate and final results; no duration cap
- Prompt/context: Context enhancement + hotwords; partial + final results
- Cantonese: Cantonese listed among supported dialects; keep_dialect parameter controls whether dialect expressions are retained. Chinese/English seamless switching.
- Free tier: Official English pricing page (2026-12): 1,000,000 tokens free quota in Singapore, 90 days.
- Price: Singapore: $0.93/M input tokens, $0.70/M output tokens. Beijing: $0.848/M input, $0.636/M output.
- Benchmark notes: WebSocket client implemented (run-task + binary PCM16 at 1× real-time + finish-task). Requires a Model Studio workspace ID and region for the wss://{workspace}.{region}.maas.aliyuncs.com endpoint. Send-path is untested until a key is supplied.
- Docs: https://www.alibabacloud.com/help/en/model-studio/qwen-audio-3-1-asr-flash-streaming ; https://www.alibabacloud.com/help/en/model-studio/model-pricing ; https://www.alibabacloud.com/help/en/model-studio/real-time-speech-recognition-user-guide

**`qwen3_asr_flash_realtime` — Qwen3-ASR-Flash-Realtime** (Alibaba Cloud Model Studio (DashScope))

- Model ID(s): `qwen3-asr-flash-realtime`, `qwen3-asr-flash-realtime-2026-02-10`
- Regions: Singapore (International), China (Beijing)
- Streaming/limits: WebSocket realtime (PCM/Opus, 16 kHz recommended); free switching; long connections
- Prompt/context: Limited: language hint and VAD parameters; no hotwords/context, no timestamps
- Cantonese: Multilingual auto language detection; language='yue' explicitly supported; server VAD or manual commit mode; no word/sentence timestamps.
- Free tier: Beijing: 36,000 s (10 h) free quota, 90 days. Singapore: no free quota listed on pricing page.
- Price: Beijing: $0.000047/s (~$0.17/h). Singapore: $0.000090/s (~$0.32/h).
- Benchmark notes: WebSocket client implemented (session.update + base64 append + session.finish, server VAD, language=yue by default). Requires workspace ID. Send-path is untested until a key is supplied.
- Docs: https://www.alibabacloud.com/help/en/model-studio/qwen3-asr-flash-realtime ; https://help.aliyun.com/zh/model-studio/qwen-asr-realtime-interaction-process ; https://help.aliyun.com/zh/model-studio/realtime-websocket-python-sdk-qwen-asr-realtime

**`fun_asr_realtime` — Fun-ASR-Realtime** (Alibaba Cloud Model Studio (DashScope))

- Model ID(s): `fun-asr-realtime`, `fun-asr-realtime-2026-02-28`
- Regions: Singapore (International), China (Beijing; snapshot versions Beijing-only)
- Streaming/limits: WebSocket/SDK realtime; PCM/WAV/MP3/Opus etc.; unlimited duration
- Prompt/context: No hotwords per feature table; VAD/ITN/punctuation built in
- Cantonese: Cantonese listed among 16 dialects / 30 languages (2026-07 upgrade); Chinese-English switching; punctuation/ITN fixed on; VAD fixed on.
- Free tier: Beijing pricing page: 36,000 s (10 h) free quota for fun-asr-realtime, 90 days. Singapore: no free quota listed.
- Price: Beijing: $0.000047/s (~$0.17/h). Singapore: $0.000090/s (~$0.32/h).
- Benchmark notes: WebSocket client implemented (run-task + binary PCM16 at 1× real-time + finish-task). Requires workspace ID. Send-path is untested until a key is supplied.
- Docs: https://www.alibabacloud.com/help/en/model-studio/fun-asr-realtime ; https://www.alibabacloud.com/help/en/model-studio/model-pricing ; https://www.alibabacloud.com/help/en/model-studio/real-time-speech-recognition-user-guide

**`gemini_flash` — Gemini Flash (native audio multimodal)** (Google (Gemini Developer API / AI Studio))

- Model ID(s): `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`
- Regions: Global Gemini Developer API (AI Studio key)
- Streaming/limits: Not a streaming ASR API: upload/send audio segments (10/20/30 s etc.) per request; max ~9.5 h audio per prompt, inline <= 20 MB
- Prompt/context: Full prompt instructions + previous transcript can be passed at zero extra design cost; thinking tokens billed as output
- Cantonese: General audio understanding, supports transcription with prompt instructions; Cantonese accuracy must be benchmarked. Prompt can enforce verbatim HK Cantonese / Traditional Chinese.
- Free tier: Free tier available for Gemini 3.8 Flash / 3.6 Flash / 3.5 Flash-Lite / 3.1 Flash-Lite; inputs/outputs on free tier may be used to improve Google products; exact RPM/TPM/RPD shown only in AI Studio
- Price: Gemini 3.8 Flash Standard paid: $0.75/M input + $3.75/M output through 2026-12-31, then $1.50/M + $7.50/M from 2027-01-01 (intro pricing). Audio tokenised ~32 tokens/s (≈1,920 tokens/min) per audio docs (newer docs note 25 tokens/s for Gemini 4 family).
- Benchmark notes: REST generateContent implementation; model id configurable via env GEMINI_MODEL.
- Docs: https://ai.google.dev/gemini-api/docs/pricing ; https://ai.google.dev/gemini-api/docs/audio ; https://aistudio.google.com/docs/rate-limits

**`azure_speech_zh_hk` — Azure AI Speech - Real-time Speech to Text (zh-HK)** (Microsoft Azure)

- Model ID(s): `Speech SDK realtime zh-HK`, `Short-audio REST zh-HK`
- Regions: Azure Speech resource region (e.g. eastasia, southeastasia)
- Streaming/limits: Speech SDK continuous streaming (WebSocket); short-audio REST <= 60 s per request for quick benchmarks
- Prompt/context: Phrase list / custom speech; no free-form LLM prompt
- Cantonese: zh-HK (Cantonese, Traditional) explicitly supported for real-time transcription, custom speech/phrase lists, post-stream refinement; yue-CN simplified locale also exists.
- Free tier: F0 free tier: 5 audio hours/month real-time transcription (shared standard+custom), 1 concurrent request; batch not included in F0.
- Price: S0 pay-as-you-go: $1.00/hour real-time standard transcription, billed per second; custom $1.20/hour.
- Benchmark notes: Implemented via short-audio REST in <= 55 s chunks; use Speech SDK for true streaming in production.
- Docs: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=stt ; https://azure.microsoft.com/en-us/pricing/details/speech/ ; https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-speech-to-text-short

**`tencent_asr` — Tencent Cloud ASR - Real-time WebSocket (粤语/中英)** (Tencent Cloud)

- Model ID(s): `16k_yue`, `16k_zh_en`, `16k_zh_en_2.0`, `Hy-ASR-3.0-preview`
- Regions: Tencent Cloud ASR (mainland China; cross-border endpoints separate)
- Streaming/limits: WebSocket wss://asr.cloud.tencent.com/asr/v2/<appid>; send 40-200 ms PCM packets at 1:1 real-time rate
- Prompt/context: Hotword lists/context available on partial engines; 16k_yue is classic engine
- Cantonese: Cantonese engines: 16k_yue (Cantonese), 16k_zh_en / 16k_zh_en_2.0 (Mandarin+English+31 dialects incl. Cantonese), Hy-ASR-3.0-preview / Hy-ASR; hotwords & context supported on newer engines.
- Free tier: Monthly free quota: real-time speech recognition 5 audio hours/month (new-user packages also 5 h); 大模型2.0 engines have no free quota per pricing overview.
- Price: Classic real-time ASR pay-as-you-go ¥3.20/hour (0-299 h/day tier); prepaid 30 h ¥90. Big-model 2.0 family priced separately (no free hours).
- Benchmark notes: WebSocket signing provider pending; registry entry verified from official docs.
- Docs: https://cloud.tencent.com/document/product/1093/48982 ; https://cloud.tencent.com/document/product/1093/35686 ; https://cloud.tencent.com/document/product/1093/35682

**`openai_gpt_transcribe` — OpenAI gpt-transcribe / gpt-live-transcribe** (OpenAI)

- Model ID(s): `gpt-transcribe`, `gpt-live-transcribe`, `gpt-realtime-whisper`
- Regions: Global OpenAI API
- Streaming/limits: gpt-transcribe file transcription <= 25 MB; gpt-live-transcribe / gpt-realtime-whisper for realtime streaming
- Prompt/context: gpt-transcribe supports language hints; prompt capability limited/varies
- Cantonese: gpt-transcribe accepts language codes including yue and zh-hk; accuracy for HK Cantonese/code-switch must be benchmarked.
- Free tier: No free audio quota listed on pricing page.
- Price: gpt-transcribe $0.0045/min (~$0.27/h); gpt-live-transcribe & gpt-realtime-whisper $0.017/min (~$1.02/h). Legacy whisper-1 / gpt-4o-transcribe models retire 2027-02-26.
- Benchmark notes: Implemented against /v1/audio/transcriptions (gpt-transcribe); chunked <= 25 MB for file mode.
- Docs: https://developers.openai.com/api/docs/pricing ; https://developers.openai.com/api/docs/guides/speech-to-text

**`groq_whisper` — Groq Whisper Large v3 / Large v3 Turbo** (Groq)

- Model ID(s): `whisper-large-v3-turbo`, `whisper-large-v3`
- Regions: Global Groq API
- Streaming/limits: Batch/OpenAI-compatible transcriptions endpoint (no native streaming listed)
- Prompt/context: Optional prompt <= 224 tokens, language hint ISO-639-1; chunking needed for long audio
- Cantonese: Whisper multilingual; Cantonese supported but no HK-specific tuning; outputs may mix Simplified/Traditional and hallucinate on long audio.
- Free tier: Free tier with 25 MB file limit (rate limits per Groq console).
- Price: whisper-large-v3-turbo $0.04/hour; whisper-large-v3 $0.111/hour.
- Benchmark notes: Implemented via OpenAI-compatible /audio/transcriptions; very cheap baseline.
- Docs: https://console.groq.com/docs/speech-to-text

Model naming verification notes:
- The names in the initial brief were close but not all exact official IDs: official IDs are `qwen-audio-3.1-asr-flash-streaming`, `qwen-audio-3.1-asr-flash` (not 'Qwen-Audio-3.1-ASR-Flash-Streaming'), `qwen3-asr-flash-realtime`, and `fun-asr-realtime`. There is also `qwen-audio-3.1-asr-flash-message` (voice-message optimised) and `qwen-audio-3.1-asr-flash-filetrans` (async files up to 12 h) that were not in the original list.
- `qwen-audio-3.1-asr-flash` and `-streaming` default to converting dialect speech to Mandarin text; **`keep_dialect=true` is required** to retain Cantonese colloquial wording. This is a critical config point for HK subtitles.
- Gemini Flash is not a dedicated streaming ASR; it must be evaluated as a prompt-driven multimodal transcriber on fixed slices (10/20/30 s), with previous-transcript context passed in the prompt. Free-tier data may be used by Google to improve products.

## 4. Stream protocol verification

| Stream | Type | Final media URL | Target duration | EXTINF count | Live window | PDT present | ENDLIST |
| --- | --- | --- | --- | --- | --- | --- | --- |
| rthk1 | HLS live | `https://rthkradio1-live.akamaized.net/hls/live/2035313/radio1/index_64_a.m3u8` | 10.0 s | 3 | 30.0 s | yes | False |
| rthk3 | HLS live | `https://rthkradio3-live.akamaized.net/hls/live/2040079/radio3/index_64_a.m3u8` | 10.0 s | 3 | 30.0 s | yes | False |
| rthk4 | HLS live | `https://rthkradio4-live.akamaized.net/hls/live/2040080/radio4/index_64_a.m3u8` | 10.0 s | 3 | 30.0 s | yes | False |
| rthk5 | HLS live | `https://rthkradio5-live.akamaized.net/hls/live/2040081/radio5/index_64_a.m3u8` | 10.0 s | 3 | 30.0 s | yes | False |
| talkonly | Continuous mp3 | `https://live.talkonly.net:8443/talkonly.mp3` | n/a | n/a | server live only | n/a | n/a |
| voa_english | HLS live | `https://voa-ingest.akamaized.net/hls/live/2033874/tvmc06/playlist_1080.m3u8` | 10.0 s | 10 | 100.0 s | no | False |

Findings:
- RTHK Radio 1/3/4/5 master playlists redirect/resolve to Akamai media playlists with `EXT-X-TARGETDURATION:10`, 3×10 s segments, ~30 s rolling live window, `EXT-X-PROGRAM-DATE-TIME` on every segment, no `EXT-X-ENDLIST` and no `EXT-X-PLAYLIST-TYPE`. They are live playlists with only the most recent 3 segments listed — **no meaningful DVR** for seeking 15–30 s backwards.
- VOA English HLS uses 10 s segments and a ~100 s window (10 segments), no PDT in playlist; still live-only without ENDLIST.
- Talkonly (`https://live.talkonly.net:8443/talkonly.mp3`) is reachable via GET/ffmpeg; it is an Icecast 2.4.4 continuous MP3 stream (24 kHz stereo, 64 kb/s). HTTP HEAD returns 400 (Icecast behaviour), ffprobe/GET works. No server-side DVR or future seek.
- Consequence: any fixed caption-ahead delay of 15–30 s for non-streaming multimodal models must be implemented as a **client-side receive buffer + delayed playback** for BOTH HLS and continuous MP3 streams, not as HLS seek/offset. A naive queue in `BaseAudioProcessor` is not sufficient; Media3 audio clock/backpressure/lifecycle must be handled (future phase, only if benchmarks justify).

## 5. Audio clips captured

| Clip | Source | Duration | Format | SHA-256 | Captured (UTC) |
| --- | --- | --- | --- | --- | --- |
| rthk1_120s | `https://rthkaudio1-lh.akamaihd.net/i/radio1_1@355864/index_56_a-p.m3u8` | 120.0 s | WAV PCM 16-bit, 16 kHz, mono | `aec9835e39da28be…` | None |
| talkonly_120s | `https://live.talkonly.net:8443/talkonly.mp3` | 120.0 s | WAV PCM 16-bit, 16 kHz, mono | `e91959f4e547cad1…` | None |

All models must be run against these exact WAV files (`tools/asr-benchmark/captured/`). Live captures are different programme moments, so do not compare clips against each other, only models within the same clip. Files are git-ignored.

## 6. Benchmark protocol

- **Ground truth**: `references/<clip>.json` with `"verified": true` and a manually checked transcript. Until a human verifies it, `metrics.evaluate()` returns `skipped_reference_not_verified` and the report shows only side-by-side transcripts.
- **Metrics**: Chinese character error rate (CJK chars only, punctuation/whitespace stripped, OpenCC `s2hk` normalised), English word error rate (Latin words only), Cantonese colloquial marker retention (`佢哋嘅咗喺唔冇啲...`), English token recall, proper-noun recall (manual list), latency (first partial / final), usage and $/hour.
- **Prompt** (for prompt-capable multimodal models):

  > Transcribe the audio verbatim in Hong Kong Cantonese using Traditional Chinese characters. Preserve colloquial Cantonese expressions, particles, slang, English code-switching, proper nouns and the original wording. Do not translate into Mandarin, summarize, paraphrase or rewrite the speech into formal written Chinese. Add appropriate punctuation without changing the original meaning. Do not hallucinate missing or unintelligible content.

- **Streaming** must send audio at 1× real-time pace, never burst-send the whole file. Non-streaming providers are tested both on whole files (where length limits allow) and fixed chunks (e.g. 10/20/30 s for Gemini; 55 s for Azure short-audio REST).

## 7. Results

### 7.0 At-a-glance descriptive comparison

No human-verified reference transcript exists yet, so this table contains **no CER/WER/accuracy figures**. It compares text volume, latency and cost only; see the side-by-side transcripts below for qualitative review.

| Provider | Clip | Raw CJK chars | English tokens | Cantonese markers | First-interim latency (s, min/med/max) | Final / E2E latency (s, min/med/max) | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `local_sensevoice_streaming` | rthk1_120s | 507 | 49 | 70 | 0.19 / 0.25 / 0.29 | 0.04 / 0.06 / 0.12 | $0 |
| `local_sensevoice_streaming` | talkonly_120s | 571 | 6 | 93 | 0.18 / 0.26 / 0.28 | 0.05 / 0.07 / 0.13 | $0 |
| `local_sensevoice` | rthk1_120s | 474 | 43 | 62 | n/a | n/a | $0 |
| `local_sensevoice` | talkonly_120s | 527 | 6 | 91 | n/a | n/a | $0 |
| `sensevoice_10s` | rthk1_120s | 477 | 42 | 64 | n/a (fixed window) | E2E 10.11 / 10.12 / 10.13 | $0 |
| `sensevoice_10s` | talkonly_120s | 529 | 6 | 90 | n/a (fixed window) | E2E 10.11 / 10.12 / 10.12 | $0 |
| `sensevoice_20s` | rthk1_120s | 475 | 45 | 63 | n/a (fixed window) | E2E 20.23 / 20.23 / 20.23 | $0 |
| `sensevoice_20s` | talkonly_120s | 529 | 7 | 91 | n/a (fixed window) | E2E 20.23 / 20.23 / 20.25 | $0 |
| `sensevoice_30s` | rthk1_120s | 473 | 44 | 66 | n/a (fixed window) | E2E 30.38 / 30.41 / 30.41 | $0 |
| `sensevoice_30s` | talkonly_120s | 527 | 6 | 89 | n/a (fixed window) | E2E 30.35 / 30.38 / 30.38 | $0 |
| `deepseek_asr_5s` | rthk1_120s | 477 | 37 | 65 | n/a (non-streaming) | E2E 6.62 / 6.87 / 7.87 | CNY 0.39/h promo |
| `deepseek_asr_5s` | talkonly_120s | 535 | 5 | 94 | n/a (non-streaming) | E2E 6.67 / 6.84 / 12.13 | CNY 0.39/h promo |
| `deepseek_asr_10s` | rthk1_120s | 469 | 37 | 64 | n/a (non-streaming) | E2E 11.95 / 12.35 / 13.46 | CNY 0.39/h promo |
| `deepseek_asr_10s` | talkonly_120s | 533 | 5 | 93 | n/a (non-streaming) | E2E 12.10 / 12.26 / 12.46 | CNY 0.39/h promo |
| `deepseek_asr_20s` | rthk1_120s | 466 | 38 | 64 | n/a (non-streaming) | E2E 22.66 / 23.11 / 23.36 | CNY 0.39/h promo |
| `deepseek_asr_20s` | talkonly_120s | 532 | 5 | 93 | n/a (non-streaming) | E2E 22.86 / 23.07 / 23.28 | CNY 0.39/h promo |
| `deepseek_asr_30s` | rthk1_120s | 472 | 38 | 64 | n/a (non-streaming) | E2E 33.52 / 34.08 / 34.10 | CNY 0.39/h promo |
| `deepseek_asr_30s` | talkonly_120s | 530 | 5 | 93 | n/a (non-streaming) | E2E 33.62 / 34.01 / 34.14 | CNY 0.39/h promo |
| `deepseek_asr_full` | rthk1_120s | 471 | 38 | 63 | n/a (non-streaming) | E2E 126.63 / 126.63 / 126.63 | CNY 0.39/h promo |
| `deepseek_asr_full` | talkonly_120s | 534 | 5 | 93 | n/a (non-streaming) | E2E 125.34 / 125.34 / 125.34 | CNY 0.39/h promo |
| `deepseek_flash_correction` | rthk1_120s | 508 | 45 | 69 | n/a (text post-step) | post 3.31 s | CNY 0.00314 (idle) |
| `deepseek_flash_correction` | talkonly_120s | 571 | 6 | 94 | n/a (text post-step) | post 3.24 s | CNY 0.00312 (idle) |

### 7.1 `local_sensevoice_streaming` — SenseVoice 2.2–3.3 s app-loop streaming replay (local)

**rthk1_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `streaming_replay_1x_app_loop`, run at 2026-12-19T07:39:42.650260+00:00

- First-interim latency: min 0.19 s / median 0.25 s / max 0.29 s (47 measured)
- Final latency (speech end / commit → final text): min 0.04 s / median 0.06 s / max 0.12 s
- Stability: 462 partial decodes across 48 emitted finals (39 mid-speech chunk finals, 9 VAD/stream-end finals), 352 partial text revisions, 18 finals differed from the last partial
- Compute: decode total 30028.0 ms (partial 27575.2 ms + final 2452.8 ms), 1× replay wall 119.97 s for 120.0 s audio
- Latency (raw): `{"init_s": 0.34, "replay_wall_s": 119.97, "audio_s": 120.0, "rtf_wall": 0.9997, "decode_total_ms": 30028.0, "partial_decode_total_ms": 27575.2, "final_decode_total_ms": 2452.8, "first_interim_latency_s": [0.209, 0.245, 0.291, 0.28, 0.201, 0.263, 0.25, 0.259, 0.262, 0.285, 0.198, 0.249, 0.268, 0.255, 0.282, 0.187, 0.253, 0.247, 0.252, 0.201, 0.257, 0.251, 0.253, 0.242, 0.206, 0.277, 0.251, 0.273, 0.202, 0.288, 0.249, 0.271, 0.206, 0.247, 0.269, 0.258, 0.211, 0.25, 0.251, 0.241, 0.259, 0.247, 0.281, 0.255, 0.258, 0.206, 0.277], "final_latency_s": [0.053, 0.054, 0.057, 0.092, 0.047, 0.117, 0.048, 0.112, 0.122, 0.085, 0.045, 0.062, 0.051, 0.059, 0.082, 0.053, 0.054, 0.049, 0.079, 0.113, 0.051, 0.051, 0.089, 0.075, 0.064, 0.052, 0.123, 0.077, 0.088, 0.056, 0.065, 0.05, 0.054, 0.064, 0.049, 0.052, 0.05, 0.114, 0.048, 0.046, 0.046, 0.052, 0.122, 0.048, 0.061, 0.092, 0.058, 0.098], "queue_wait_max_s": 0.093, "note": "App-loop replay: partials every >=200 ms, force-commit at 2.2 s quiet / 3.3 s hard cap with 0.5 s overlap, finals also at VAD end (0.5 s silence). Latency measured against 1x real-time chunk arrival."}`
- Usage: `{"audio_seconds": 120.0, "outputs": 48, "chunk_finals": 39, "vad_finals": 9, "total_partials": 462, "total_partial_revisions": 352, "final_changed_from_last_partial": 18}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其實可以令到佢哋做得更好更快同埋 賣個客又能夠用 A I COMPETITOR OR 又能夠用 A I 咁我哋 哋點解仲要收你錢 我哋有咩價值咧咁其實我哋嘅價值就喺我哋每一 個員工嘅腦裏面點樣喺 咁樣喺個流程裏面去將我哋叫 TEST ASET KNOWLEDGE OND呢啲 IN YOUR HEAD嘅 KNOWLEDGE 嘅NWLEDGE 我喺要留低咁丟咗佢哋啲 KNOWLEDGE 喺度 呢個而家我覺得系 大部分嘅公司仲未 BREAK FROOD D嗯 FIDA 嘅分向咧令到我諗 嗱如果有一間公司 去請 FOREDA 啦就係咦 以一個首席數碼官啦 佢令我諗起咧我間 GREAM ROOM 我去過唔同年代 GYM 初初咧就係你手勢可能要入去啦 跟住就進化到嘟卡啦最近呢系 間呢系人面識別嘅 嗯咁如果一個首席數碼官系咪就係 由個嘟卡變人面識別入 去去推動呢件事就希望呢 咧LLECT 到個客嘅 DATA 即首席數碼官就係 話觀就係當中嘅推動呢個改變嘅樣嘢啊 你頭先描述樣嘢呢系我哋 成個 DIGITAL TRANSFORMATION 嘅 人嘅一個部分佢可能系一個表面俾人 接觸到部分我應該講三樣嘢啦 D住台式就係由紙仔 變成數詞系呢個系第一 步第二步咧我哋叫做你絕 DIITAL LICEATION 咧譬如話你而家 又 SOCIAL MEDIA 啦你成個社會 誒會大家連阿媽啊或者啊 阿婆啊都會識得去用個 Q R CO SCAN 嘅咁呢個繫個 DIGITIZATION EATION 但系 TRANSFORMATION 咧就係究竟你間 你呢間公司點樣做生意先嗯 嗯哦其實繫個 BUSINESS MODL MODEL 要改變系要用 DIGITAL嘅 住圖嘅方法去做生意即系做咗呢啲 做呢啲嘅行為之後會產生到個商業價值咧 R 個 R O I 咧呢個就係你所做緊嘅嘢系 系咦轉頭翻嚟咧我哋就會請 FRIDA 公開 究竟做咗呢啲嘢之後 點樣產生商業價值佢嘅成功案例系點呢 啦轉頭翻嚟繼續職場發揮
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).

**talkonly_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `streaming_replay_1x_app_loop`, run at 2026-12-19T07:41:43.210838+00:00

- First-interim latency: min 0.18 s / median 0.26 s / max 0.28 s (50 measured)
- Final latency (speech end / commit → final text): min 0.05 s / median 0.07 s / max 0.13 s
- Stability: 465 partial decodes across 49 emitted finals (37 mid-speech chunk finals, 12 VAD/stream-end finals), 338 partial text revisions, 16 finals differed from the last partial
- Compute: decode total 30093.9 ms (partial 27459.3 ms + final 2634.6 ms), 1× replay wall 120.03 s for 120.0 s audio
- Latency (raw): `{"init_s": 0.35, "replay_wall_s": 120.03, "audio_s": 120.0, "rtf_wall": 1.0002, "decode_total_ms": 30093.9, "partial_decode_total_ms": 27459.3, "final_decode_total_ms": 2634.6, "first_interim_latency_s": [0.205, 0.263, 0.257, 0.253, 0.27, 0.256, 0.209, 0.204, 0.251, 0.249, 0.26, 0.201, 0.281, 0.281, 0.283, 0.207, 0.25, 0.271, 0.273, 0.209, 0.275, 0.269, 0.209, 0.209, 0.205, 0.269, 0.26, 0.244, 0.205, 0.277, 0.271, 0.204, 0.249, 0.281, 0.247, 0.193, 0.252, 0.267, 0.209, 0.253, 0.28, 0.269, 0.18, 0.265, 0.261, 0.248, 0.21, 0.277, 0.256, 0.265], "final_latency_s": [0.106, 0.046, 0.054, 0.055, 0.115, 0.081, 0.06, 0.113, 0.055, 0.048, 0.05, 0.057, 0.053, 0.054, 0.064, 0.08, 0.052, 0.064, 0.065, 0.065, 0.065, 0.046, 0.08, 0.087, 0.077, 0.125, 0.047, 0.12, 0.123, 0.099, 0.127, 0.117, 0.057, 0.054, 0.113, 0.049, 0.059, 0.054, 0.061, 0.102, 0.085, 0.091, 0.124, 0.077, 0.073, 0.057, 0.086, 0.074, 0.056], "queue_wait_max_s": 0.095, "note": "App-loop replay: partials every >=200 ms, force-commit at 2.2 s quiet / 3.3 s hard cap with 0.5 s overlap, finals also at VAD end (0.5 s silence). Latency measured against 1x real-time chunk arrival."}`
- Usage: `{"audio_seconds": 120.0, "outputs": 49, "chunk_finals": 37, "vad_finals": 12, "total_partials": 465, "total_partial_revisions": 338, "final_changed_from_last_partial": 16}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
咩可能都有啲道理又去翻去 去諗下咁又有自己嘅 呢嘅有自己嘅判斷咯咁佢 唔唔需要因為呢個系嚟自某一 其至某一個人咧要掰曬佢嘢嘅咁可能裏邊有啲狼 裏面有啲邏輯系啱有啲邏輯你都覺得唔 啊 呢個冇問題噶咁同埋我諗 我諗誒每一件事咧 是咧其實每一個人睇嘅角度咧 做呢分享咧繫有益處嘅 去 因為一定唔同啊冇人會諗嘢一模一樣所以雖然你 最後可能你的決定都系一樣嘅 但系你原來個思路系咁樣唔同 嘅 誒我諗我做網台都希望系即系多啲呢啲啊 呢呢啲嘢發揮出嚟因為如果你話主流咧其實 頭咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛 但系原來其實每一個既定嘅決定後 邊嘅嘅諗法會有唔 同嘅咁呢個系需要時間嘅 嘅嗯 但需要有人肯 即系撩出嚟講嘅 即系你冇冇話當話題先啦即系起碼 最起碼你誒一個 STARTRTING POINT 去 按去睇件事嗯即繫有件事先至得睇噶嘛 咁同埋你我又我如果阿希望有個 CASE 咧我就唔我我求誒 誒誒節目開場啊方長問我我都話我就唔 能夠 COMMENT 佢關係啲嘢因為 其實佢嘅資料我我唔我唔覺得 多到我可以多嘴啊 不過咧我喺度想講就係 佢已經證明咗一樣嘢就係如果你有個 報過誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會 個社會架構底下咧你結婚生仔 可能系作為對譬如誒親人嘅一啲 交代或者你要 可能你甚至乎系掩飾身份咁就 家庭而家而家出現咗一個矛 盾啦咁但系咧如果我哋輪轉要有個開 一個開放呢個社會 即系大家對呢啲嘢唔系咁緊張冇咁多 再系冇咁多偏見或者唔會俾人指手 指手畫腳系誒好似 俾 WE 咁講點該標籤一啲
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).


### 7.2 `local_sensevoice` — SenseVoice-Small (Cantonese fine-tuned INT8) + Silero VAD

**rthk1_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `vad_segmented_offline`, run at 2026-12-19T07:33:36.303503+00:00

- Latency: init 0.34 s, decode total 1271.5 ms (RTF 0.0106), wall 1.89 s for 120.0 s audio
- First-interim latency / stability: n/a for the offline VAD baseline; see `local_sensevoice_streaming` for the 1× replay.
- Latency (raw): `{"init_s": 0.34, "decode_total_ms": 1271.5, "wall_total_s": 1.89, "rtf_decode": 0.0106, "audio_s": 120.0}`
- Usage: `{"audio_seconds": 120.0, "segments": 10}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETITOR 又能夠用 A I 咁我哋點解仲要收你錢 我哋有咩價值咧咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESET KNOWLEDGE 呢啲 IN YOUR HEAD嘅 KNWLEDGE 我去要留低咁丟咗佢哋啲 KNOWLEDGE 喺度呢個而家我覺得系 大部分嘅公司仲未 BREAK FROUD 嗯 FOIDA 嘅分向咧令到我諗嗱如果有一間公司去請 FRIDA 啦就係以一個首席數碼官啦 佢令我諗起咧我間 GRYAM ROOM 我去過唔同年代嘅 GRYAM 初初咧就係你手勢可能要入去啦跟住就進化到嘟卡T 啦最近呢系人面識別嘅 嗯咁如果一個首席數碼官系咪就係由個 DOT 卡變人面識別入去去推動呢件事就希望咧 COLLECT 到個客嘅 DATA 即系首席數碼官就係當中嘅推動呢個改變嘅人啊 你頭先描述樣嘢呢系我哋成個 DIGITAL TRANSFORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢咧 DIGITE 咧就係由紙仔變成數字詞系呢個系第一步第二步咧我哋叫做 DIGITAL LIZATION 咧譬如話你而家 有 SOCIAL MEDIA 啦你成個社會大家連阿媽啊或者阿婆啊都會識得去用個 Q R CO SCAN 嘅咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即系做咗呢啲嘅行為之後會產生到個商業價值啦其 R O I 咧呢個就係你所做緊嘢嘢嗨咦轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後 點樣產生商業價值佢嘅成功案例系點呢轉頭翻嚟繼續職場發揮
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).

**talkonly_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `vad_segmented_offline`, run at 2026-12-19T07:33:39.736396+00:00

- Latency: init 0.34 s, decode total 1362.3 ms (RTF 0.0114), wall 1.98 s for 120.0 s audio
- First-interim latency / stability: n/a for the offline VAD baseline; see `local_sensevoice_streaming` for the 1× replay.
- Latency (raw): `{"init_s": 0.34, "decode_total_ms": 1362.3, "wall_total_s": 1.98, "rtf_decode": 0.0114, "audio_s": 120.0}`
- Usage: `{"audio_seconds": 120.0, "segments": 15}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
咩可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人你要掰曬佢嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔 啊 呢個冇問題嘅咁同埋我諗我諗誒每一件事咧其實每一個人睇嘅角度咧分享咧繫有益處嘅 因為一定唔同啊冇人會諗嘢一模一樣所以雖然你最後可能你的決定都系一樣嘅但系你原來個思路系咁樣唔同嘅 誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流呢其實都系不停 COPY 一啲好好既定嘅嘢啫嘛 但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁呢個系需要時間嘅嗯 但需要有人肯 即系撩出嚟講嘅 即系你冇冇話當話題先啦即系起碼你誒一個 STARTRTING POINT 去睇件事嗯即繫有件事先要去睇噶嘛 咁同埋你我又我如果咁阿姨望有個 CASE 咧我就唔我我求誒誒節目開場啊方長問我我都話我就唔 能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得多到我可以多嘴啊不過咧我喺度想講就係 佢已經證明咗一樣嘢就係如果你有個誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會架構底下咧你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要 可能你甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋轉有一個開放啲嘅社會 即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾 R 咁講點該標籤一啲
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).


### 7.3 `sensevoice_10s` — SenseVoice fixed 10 s chunks (local)

**rthk1_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `fixed_chunk_10s`, run at 2026-12-19T07:41:23.580217+00:00

- Per-segment decode: 108.5 / 122.8 / 130.4 ms (min / median / max); end-to-end caption delay per fixed window (window + decode): 10.11 / 10.12 / 10.13 s
- Compute: decode total 1417.6 ms (RTF 0.0118), wall 1.87 s for 120.0 s audio
- First-interim latency / stability: n/a — fixed-window offline decoding emits no partials.
- Latency (raw): `{"init_s": 0.45, "decode_total_ms": 1417.6, "wall_total_s": 1.87, "rtf_decode": 0.0118, "audio_s": 120.0, "per_segment_decode_ms": [130.4, 126.4, 115.6, 122.8, 108.8, 123.3, 108.6, 125.3, 130.4, 108.6, 108.5, 108.9], "per_segment_end_to_end_s": [10.13, 10.126, 10.116, 10.123, 10.109, 10.123, 10.109, 10.125, 10.13, 10.109, 10.109, 10.109], "end_to_end_note": "Fixed window: latency from window start = window length + decode time."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 12, "segment_seconds": 10.0}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETITOR 又能夠用 A I 咁我哋點解仲要收你錢我哋有咩價 價值咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESET KNOWLEDGE 呢啲 IN YOUR HEAD嘅 KNWLEDGE 我可要留低 系咁丟咗佢哋啲 KNOWLEDGE 喺度呢個而家我覺得系大部分嘅公司仲未 BREAK FHRUD 到嗯 FEDA 嘅分享咧令到我諗嗱如果 有一間公司去請 FOEDA 啦就係以一個首席數碼官啦佢令我諗起咧我間 GRYAM ROOM 我去過唔同年代嘅 GYM 初初咧就係你手細可能要有 去啦跟住就進化到嘟卡 啦最近呢系人面識別嘅嗯咁如果一個首席數碼官系咪就係由個嘟卡 變人面識別入去去推動 呢件事就希望咧E COLLECT 到個客嘅 DATA 即系首席數碼觀就係當中嘅推動呢個改變嘅嘢你頭先描述樣嘢咧系我哋成個 DIGITAL TRANSFORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢啦 D住題式就係由紙仔變成數 系呢個系第一步第二步咧我哋叫做 D住套 LIZATION 啦譬如話你而家有 SOCIAL MEDIA 啦你成個社會大家連 阿媽啊或者阿婆啊都會識得去用個 Q R CO SCAN 嘅咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司 點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即做咗呢啲嘅行為之後會產 新到個商業價值咧其實 R O I 咧呢個就係你所做緊嘅嘢咦轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後點樣產生商業 價值佢嘅成功案例系點呢轉頭翻嚟繼續職場發揮
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).

**talkonly_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `fixed_chunk_10s`, run at 2026-12-19T07:41:25.513740+00:00

- Per-segment decode: 108.7 / 116.5 / 123.4 ms (min / median / max); end-to-end caption delay per fixed window (window + decode): 10.11 / 10.12 / 10.12 s
- Compute: decode total 1386.6 ms (RTF 0.0116), wall 1.76 s for 120.0 s audio
- First-interim latency / stability: n/a — fixed-window offline decoding emits no partials.
- Latency (raw): `{"init_s": 0.37, "decode_total_ms": 1386.6, "wall_total_s": 1.76, "rtf_decode": 0.0116, "audio_s": 120.0, "per_segment_decode_ms": [120.9, 108.9, 118.3, 108.7, 121.5, 110.3, 117.8, 109.1, 116.3, 116.5, 123.4, 114.7], "per_segment_end_to_end_s": [10.121, 10.109, 10.118, 10.109, 10.121, 10.11, 10.118, 10.109, 10.116, 10.117, 10.123, 10.115], "end_to_end_note": "Fixed window: latency from window start = window length + decode time."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 12, "segment_seconds": 10.0}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人 咁你要掰UY曬個嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔妥嘅誒呢個冇問題噶咁同埋我諗我諗誒 每一件事呢其實每一個人睇嘅角度呢分享呢繫有益處嘅因為一定唔同冇人會諗嘢一模一樣所以雖然你最後啊 可能你的決定都系一樣嘅但系你原來個思路系咁樣唔同嘅誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流 咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁 呢個系需要時間嘅嗯系需要有人肯即系撩出嚟講嘅即系你冇冇話當話題先啦即系起碼你 誒一個 STARTING POINT 去睇件事嗯即繫有件事先有得睇噶嘛系咁同埋你我又我如果阿以望有個 CASE 我就唔 我我求誒誒節目開場啊方長問我我都話我就唔能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得 多到我可以多嘴啊不過呢我喺度想講就係佢已經證明咗一樣嘢就係如果你有個誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會架構底下呢你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要 可能啲甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋轉有一個開放啲嘅社會 即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾歪咁講點該標籤一啲
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).


### 7.4 `sensevoice_20s` — SenseVoice fixed 20 s chunks (local)

**rthk1_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `fixed_chunk_20s`, run at 2026-12-19T07:41:27.428409+00:00

- Per-segment decode: 226.4 / 228.7 / 230.5 ms (min / median / max); end-to-end caption delay per fixed window (window + decode): 20.23 / 20.23 / 20.23 s
- Compute: decode total 1371.8 ms (RTF 0.0114), wall 1.76 s for 120.0 s audio
- First-interim latency / stability: n/a — fixed-window offline decoding emits no partials.
- Latency (raw): `{"init_s": 0.38, "decode_total_ms": 1371.8, "wall_total_s": 1.76, "rtf_decode": 0.0114, "audio_s": 120.0, "per_segment_decode_ms": [227.1, 226.4, 228.7, 228.7, 230.4, 230.5], "per_segment_end_to_end_s": [20.227, 20.226, 20.229, 20.229, 20.23, 20.231], "end_to_end_note": "Fixed window: latency from window start = window length + decode time."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 6, "segment_seconds": 20.0}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETITOR 又能夠用 A I 咁我哋點解仲要收你錢我哋有咩價值呢咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESTET KNOWLEDGE 呢啲 IN YOUR HEAD KNOWLEDGE 都要留低 系咁丟咗佢哋啲 LNOWLEGE 喺度呢個而家我覺得系大部分嘅公司仲未 BREAK FHRUD 到嗯 FREIDA 嘅分向咧令到我諗嗱如果有一間公司去請 FRIDA 啦就係呢一個首席數碼官啦佢令我諗起咧我間 GYAM ROOM 我去過唔同年代嘅 GRYAM 初初咧就係你手勢可能要有 去啦跟住就進化到嘟卡T 啦最近呢系人面識別嘅嗯咁如果一個首席數碼官系咪就係由個 DO CA卡R 變人面識別入去去推動呢件事就希望呢 COLLECT 到個客嘅 DATA 即系首席數碼官就係當中嘅推動呢個改變嘅嘢你頭先描述樣嘢呢系我哋成個 DIGITAL TRANSORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢啦 DIGIT 台 咧就係由紙仔變成數字詞系呢個系第一步第二步咧我哋叫做 DIGITAL LIZATION 啦譬如話你而家由 SOCIAL MEDIA 啦你成個社會大家連 阿媽啊或者阿婆啊都會識得去用個 Q R Q SCAN 嘅咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即系做咗呢啲嘅行為之後會產生 新到個商業價值咧其實 R O I 咧呢個就係你所做緊嘅嘢咦轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後點樣產生商業價值佢嘅成功案例系點呢轉頭翻嚟繼續即場發揮
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).

**talkonly_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `fixed_chunk_20s`, run at 2026-12-19T07:41:29.374215+00:00

- Per-segment decode: 228.4 / 234.9 / 252.9 ms (min / median / max); end-to-end caption delay per fixed window (window + decode): 20.23 / 20.23 / 20.25 s
- Compute: decode total 1413.2 ms (RTF 0.0118), wall 1.79 s for 120.0 s audio
- First-interim latency / stability: n/a — fixed-window offline decoding emits no partials.
- Latency (raw): `{"init_s": 0.38, "decode_total_ms": 1413.2, "wall_total_s": 1.79, "rtf_decode": 0.0118, "audio_s": 120.0, "per_segment_decode_ms": [237.4, 234.9, 252.9, 228.4, 229.7, 229.9], "per_segment_end_to_end_s": [20.237, 20.235, 20.253, 20.228, 20.23, 20.23], "end_to_end_note": "Fixed window: latency from window start = window length + decode time."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 6, "segment_seconds": 20.0}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人你要掰Y 曬個嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔妥嘅啊呢個冇問題嘅咁同埋我諗我諗誒 每一件事呢其實每一個人睇嘅角度呢分享呢繫有益處嘅因為一定唔同啊冇人會諗嘢一模一樣所以雖然你最後可能你的決定都系一樣嘅但系你原來個思路系咁樣唔同嘅誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流 咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁呢個系需要時間嘅嗯系需要有人肯即系撩出嚟講嘅即系你冇冇話當話題先啦即系起碼你 誒一個 STAING POINT 去睇件事嗯即繫有件事先有得睇噶嘛系咁同埋你我又我如果唔系阿希望有個 CASE 咧我就唔我我求誒誒節目開場啊方長文我我都話我就唔能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得 多到我可以多嘴啊不過呢我喺度想講就係佢已經證明咗一樣嘢就係如果你有個誒另外一個性取向你可能都逼於無奈喺呢個而家嘅社會架構底下呢你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要 可能啲甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋玩轉有一個開放啲嘅社會即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾 R咁講誒標籤一啲
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).


### 7.5 `sensevoice_30s` — SenseVoice fixed 30 s chunks (local)

**rthk1_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `fixed_chunk_30s`, run at 2026-12-19T07:41:31.496425+00:00

- Per-segment decode: 374.6 / 410.0 / 412.3 ms (min / median / max); end-to-end caption delay per fixed window (window + decode): 30.38 / 30.41 / 30.41 s
- Compute: decode total 1575.9 ms (RTF 0.0131), wall 1.97 s for 120.0 s audio
- First-interim latency / stability: n/a — fixed-window offline decoding emits no partials.
- Latency (raw): `{"init_s": 0.39, "decode_total_ms": 1575.9, "wall_total_s": 1.97, "rtf_decode": 0.0131, "audio_s": 120.0, "per_segment_decode_ms": [412.3, 379.0, 374.6, 410.0], "per_segment_end_to_end_s": [30.412, 30.379, 30.375, 30.41], "end_to_end_note": "Fixed window: latency from window start = window length + decode time."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 4, "segment_seconds": 30.0}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETOR 又能夠用 A I 咁我哋點解仲要收你錢我哋有咩價值咧咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESET KNOWLEGE 呢啲 IN YOUR HEAD嘅 KNOWLEDGE 去要留低咁丟咗佢哋啲 KNOWLEDGE 喺度呢個而家我覺得系大部分嘅公司仲未 BREAK FHROUD 到嗯 FDA 嘅分向咧令到我諗嗱如果 有一間公司去請 FOEDA 啦就係以一個首席數碼官啦佢令我諗起咧我間 GRYAM ROOM 我去過唔同年代嘅 GYM 初初咧就係你手細可能要入去啦跟住就進化到嘟 CAR 啦最近呢系人面識別嘅嗯咁如果一個首席數碼官系咪就係由個 D卡R 變人面識別入去去推動呢件事就希望呢 COLLECT 到個客嘅 DATA 即系首席數碼官就係當中嘅推動呢個改變嘅嘢你頭先描述樣嘢呢系我哋成個 DIGITAL TRASORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢啦 DIGITIZE 就係由紙仔變成數字詞系呢個系第一步第二步咧我哋叫做 DIGITAL LIZATION 咧譬如話你而家有 SOCIAL MEDIA 啦你成個社會大家連阿媽啊或者阿婆啊都會識得去用個 Q R CO SCAN 嘅嘢咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司 點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即系做咗呢啲嘅行為之後會產生到個商業價值呢就咗 R O I 呢呢個就係你所做嘅嘅嘢系咦轉頭翻嚟咧我哋就會請 FIDA 公開究竟做咗呢啲嘢之後點樣產生商業價值佢嘅成功案例系點呢轉頭翻嚟繼續職場發揮
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).

**talkonly_120s** — model `sensevoice-small-yue-int8-2025-09-09`, mode `fixed_chunk_30s`, run at 2026-12-19T07:41:33.548523+00:00

- Per-segment decode: 347.9 / 380.7 / 382.2 ms (min / median / max); end-to-end caption delay per fixed window (window + decode): 30.35 / 30.38 / 30.38 s
- Compute: decode total 1475.8 ms (RTF 0.0123), wall 1.89 s for 120.0 s audio
- First-interim latency / stability: n/a — fixed-window offline decoding emits no partials.
- Latency (raw): `{"init_s": 0.41, "decode_total_ms": 1475.8, "wall_total_s": 1.89, "rtf_decode": 0.0123, "audio_s": 120.0, "per_segment_decode_ms": [382.2, 380.7, 365.0, 347.9], "per_segment_end_to_end_s": [30.382, 30.381, 30.365, 30.348], "end_to_end_note": "Fixed window: latency from window start = window length + decode time."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 4, "segment_seconds": 30.0}`
- Cost: $0 API cost (runs on-device / local CPU).
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人你要掰Y 曬個嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔妥嘅啊呢個冇問題嘅咁同埋我諗我諗誒每一件事呢其實每一個人睇嘅角度呢分享呢繫有益處嘅因為一定同冇人會諗嘢一模一樣所以雖然你最後啊 可能你啲決定都系一樣嘅但系你原來個思路系咁樣唔同嘅誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁呢個系需要時間嘅嗯系需要有人肯即系撩出嚟講嘅即系你冇冇話當話題先啦即系起碼你 誒一個 STARTING POINT 去睇件事嗯即繫有件事先至得睇噶嘛系咁同埋我我如果因阿以望有個 CASE 咧我就唔我我求誒誒節目開場啊方長文我我都話我就唔能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得多到我可以多嘴啊不過咧我喺度想講就係佢已經證明咗一樣嘢就係如果你有個誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會架構底下呢你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要可能你甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋玩轉有一個開放啲嘅社會即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾彎咁講誒標籤一啲
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).


### 7.6 `deepseek_asr_5s` — DeepSeek ASR — 5 s chunks (non-streaming HTTP)

**rthk1_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk5s`, run at 2026-12-19T07:44:30.034057+00:00

- Request latency (upload + recognition): 1.617 / 1.865 / 2.867 s (min / median / max, 24 requests)
- End-to-end caption delay per chunk (chunk collection + request): 6.62 / 6.87 / 7.87 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [1.905, 1.943, 2.251, 1.945, 1.78, 1.805, 2.867, 1.865, 1.921, 1.793, 1.845, 1.891, 1.841, 1.716, 1.662, 1.741, 1.946, 1.74, 1.741, 2.283, 1.915, 1.944, 1.659, 1.617], "total_s": 45.628, "audio_s": 120.0, "per_chunk_end_to_end_s": [6.905, 6.943, 7.251, 6.945, 6.78, 6.805, 7.867, 6.865, 6.921, 6.793, 6.845, 6.891, 6.841, 6.716, 6.662, 6.741, 6.946, 6.74, 6.741, 7.283, 6.915, 6.944, 6.659, 6.617], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 24, "requests": 24, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其实可以令到佢哋做得更好更快，同埋个客又能够用AI comp。 又能夠用A.I.咁，我哋點解仲要收你錢？我哋有咩價？ 值咧，咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流。 途程裡面去將我哋叫tacit knowledge呢啲in your head嘅knowledge，我喺度留。 就distill咗佢哋啲knowledge喺度，呢個而家我覺得係大部分嘅公司。 仲未break through到，Frida嘅分享咧令到我谂嗱，如果。 有一间公司去请Freida啦，就系依一个首席数码官啦。 佢令我谂起咧，我间gym room，我去过唔同年代嘅gym。初初咧就系你手洗可能要。 去啦，跟住就进化到do卡啦。最近咧系人面识别嘅，咁如果一？ 个首席数码官系咪就系由个嘟卡变人面识别入去，去推动？ 呢件事就希望咧collect到个客嘅data，即系首席数码官就系当中嘅推动呢个。 改变嘅人嚟噶，你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应。 讲三样嘢啦，的住台色就系由纸仔变成数字。 系呢个系第一步，第二步咧，我哋叫做digitalisation咧，譬如话。 你而家有social media啦，你成个社会大家连。 阿媽啊，或者阿婆啊，都會識得去用個QR code scan嘅。咁呢個係個～ digitisation，但係transformation咧就係究竟你依間公司？ 点样做生意先？嗯，哦，其实系个business model要改变。 系要用digital嘅方法去做生意，即做咗呢啲嘅行为之后会。 生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘅嘢。系咦砖头？ 翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后，点样产生相异？ 价值佢嘅成功案例系点咧？转头翻嚟继续职场发挥。 呜呜呜呜。
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
其實可以令到佢哋做得更好更快，同埋個客又能夠用AI comp。 又能夠用A.I.咁，我哋點解仲要收你錢？我哋有咩價？ 值咧，咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面，點樣喺個流。 途程裡面去將我哋叫tacit knowledge呢啲in your head嘅knowledge，我喺度留。 就distill咗佢哋啲knowledge喺度，呢個而家我覺得係大部分嘅公司。 仲未break through到，Frida嘅分享咧令到我諗嗱，如果。 有一間公司去請Freida啦，就係依一個首席數碼官啦。 佢令我諗起咧，我間gym room，我去過唔同年代嘅gym。初初咧就係你手洗可能要。 去啦，跟住就進化到do卡啦。最近咧系人面識別嘅，咁如果一？ 個首席數碼官系咪就係由個嘟卡變人面識別入去，去推動？ 呢件事就希望咧collect到個客嘅data，即系首席數碼官就係當中嘅推動呢個。 改變嘅人嚟噶，你頭先描述嗰樣嘢咧，系我哋成個digital。 Transformation嘅一個部分，佢可能系一個表面俾人接觸到嘅部分。我應。 講三樣嘢啦，的住台色就係由紙仔變成數字。 系呢個系第一步，第二步咧，我哋叫做digitalisation咧，譬如話。 你而家有social media啦，你成個社會大家連。 阿媽啊，或者阿婆啊，都會識得去用個QR code scan嘅。咁呢個係個～ digitisation，但係transformation咧就係究竟你依間公司？ 點樣做生意先？嗯，哦，其實繫個business model要改變。 系要用digital嘅方法去做生意，即做咗呢啲嘅行為之後會。 生到個商業價值咧，有咗ROI咧，呢個就係你所做緊嘅嘢。系咦磚頭？ 翻嚟咧，我哋就會請Frida公開究竟做咗呢啲嘢之後，點樣產生相異？ 價值佢嘅成功案例系點咧？轉頭翻嚟繼續職場發揮。 嗚嗚嗚嗚。
```

**talkonly_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk5s`, run at 2026-12-19T07:45:25.741573+00:00

- Request latency (upload + recognition): 1.669 / 1.844 / 7.132 s (min / median / max, 24 requests)
- End-to-end caption delay per chunk (chunk collection + request): 6.67 / 6.84 / 12.13 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [1.724, 1.844, 1.96, 1.761, 7.132, 1.842, 1.843, 1.945, 3.997, 1.947, 1.734, 1.844, 1.74, 1.741, 1.844, 1.943, 1.843, 1.742, 1.842, 1.669, 1.914, 3.836, 4.149, 1.843], "total_s": 55.692, "audio_s": 120.0, "per_chunk_end_to_end_s": [6.724, 6.844, 6.96, 6.761, 12.132, 6.842, 6.843, 6.945, 8.997, 6.947, 6.734, 6.844, 6.74, 6.741, 6.844, 6.943, 6.843, 6.742, 6.842, 6.669, 6.914, 8.836, 9.149, 6.843], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 24, "requests": 24, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅。 有自己嘅判斷咯，咁佢唔唔需要因為呢個係嚟自某一個。 咁你要掰晒佢嘢嘅，咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅。系啊。 诶，呢个冇问题噶。咁同埋，我谂我谂诶。 每一件事咧，其实每一个人睇嘅角度咧，分享咧。 系有益处嘅，因为一定唔同啊！冇人会谂嘢一模一样，虽虽然你最后。 可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。 誒，我諗我做網台都希望係即係多啲呢啲嘢發揮出嚟，因為如果你話主流。 咧其实都系不停copy1啲好好既定嘅嘢啫嘛，但系原来。 其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁。 呢个系需要时间嘅，系需要有人肯即系料出嚟。 讲嘅，即系你冇冇话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。 系咯，同埋你我我如果咁咪阿姨望有嗰个case咧，我就唔。 我我求诶诶节目开场啊，方卓文我我都话我就唔能够。 comment佢關係嗰啲嘢，因為其實佢嘅資料我我唔多，我唔覺得。 多到我可以多嘴啊！不过咧，我喺度想讲就系佢已经。 證明咗一樣嘢，就係如果你有個誒另外一個性取向。 你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生。 可能系作为对譬如诶亲人嘅一啲交代，或者你要。 可能啲甚至乎系掩饰身份，咁就家庭角色岗位而家出现就系一个。 矛盾啦，咁但系咧，如果我哋玩转住一个开放啲嘅社会。 即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人。 指手指手画脚，系诶，好似俾蛙卵咁讲。诶，标签啊！
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
嘅嘢可能都有啲道理，又去翻去去諗下咁，又有自己嘅。 有自己嘅判斷咯，咁佢唔唔需要因為呢個係嚟自某一個。 咁你要掰曬佢嘢嘅，咁可能裏邊有啲邏輯系啱，有啲邏輯你都覺得唔妥嘅。系啊。 誒，呢個冇問題噶。咁同埋，我諗我諗誒。 每一件事咧，其實每一個人睇嘅角度咧，分享咧。 繫有益處嘅，因為一定唔同啊！冇人會諗嘢一模一樣，雖雖然你最後。 可能你啲決定都系一樣嘅，但系你原來個思路系咁樣唔同嘅。 誒，我諗我做網台都希望係即係多啲呢啲嘢發揮出嚟，因為如果你話主流。 咧其實都系不停copy1啲好好既定嘅嘢啫嘛，但系原來。 其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅，咁。 呢個系需要時間嘅，系需要有人肯即系料出嚟。 講嘅，即系你冇冇話當話題先啦，即系起碼你。 誒，一個starting point去睇件事，嗯，即繫有件事先有得睇噶嘛。 系咯，同埋你我我如果咁咪阿姨望有嗰個case咧，我就唔。 我我求誒誒節目開場啊，方卓文我我都話我就唔能夠。 comment佢關係嗰啲嘢，因為其實佢嘅資料我我唔多，我唔覺得。 多到我可以多嘴啊！不過咧，我喺度想講就係佢已經。 證明咗一樣嘢，就係如果你有個誒另外一個性取向。 你可能都迫於無奈喺呢個而家嘅社會架構底下咧，你結婚生。 可能系作為對譬如誒親人嘅一啲交代，或者你要。 可能啲甚至乎系掩飾身份，咁就家庭角色崗位而家出現就係一個。 矛盾啦，咁但系咧，如果我哋玩轉住一個開放啲嘅社會。 即系大家對呢啲嘢唔系咁緊張，冇咁多偏見或者唔會俾人。 指手指手畫腳，系誒，好似俾蛙卵咁講。誒，標籤啊！
```


### 7.7 `deepseek_asr_10s` — DeepSeek ASR — 10 s chunks (non-streaming HTTP)

**rthk1_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk10s`, run at 2026-12-19T07:45:53.901740+00:00

- Request latency (upload + recognition): 1.946 / 2.354 / 3.456 s (min / median / max, 12 requests)
- End-to-end caption delay per chunk (chunk collection + request): 11.95 / 12.35 / 13.46 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [2.234, 2.354, 2.355, 2.354, 2.354, 2.261, 2.14, 2.15, 2.382, 2.147, 3.456, 1.946], "total_s": 28.142, "audio_s": 120.0, "per_chunk_end_to_end_s": [12.234, 12.354, 12.355, 12.354, 12.354, 12.261, 12.14, 12.15, 12.382, 12.147, 13.456, 11.946], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 12, "requests": 12, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其实可以令到佢哋做得更好更快，同埋个客又能够用AI competitor又能够用AI咁，我哋点解仲要收你钱？我哋有咩价？ 值咧，咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫tacit knowledge呢啲in your head嘅knowledge我去留。 就distilled咗佢哋啲knowledge喺度。呢个而家我觉得系大部分嘅公司仲未breakthrough到。Freida嘅分享咧，令到我谂嗱，如果 有一间公司去请Frida啦，就系依一个首席数码官啦。佢令我谂起咧，我间gym room，我去过唔同年代嘅gym，初初咧就系你手写可能要。 去啦，跟住就进化到do卡啦。最近咧系人面识别嘅，咁如果一个首席数码官系咪就系由个do卡变人面识别入去，去推动？ 呢件事就希望咧，collect到个客嘅data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟啊！你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢啦。Digitise咧就系由纸仔变成数字。 系呢个系第一步，第二步咧，我哋叫做digitalisation咧。譬如话你而家有social media啦，你成个社会大家连。 阿媽啊，或者阿婆啊，都會識得去用個QR code scan嘅。咁呢個係個digitisation，但係transformation咧就係究竟你依間公司。 点样做生意先？嗯，哦，其实系个business model要改变，系要用digital嘅方法去做生意。即系做咗呢啲嘅行为之后会。 生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘅嘢。系咦？转头翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后点样产生商业。 价值，佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
其實可以令到佢哋做得更好更快，同埋個客又能夠用AI competitor又能夠用AI咁，我哋點解仲要收你錢？我哋有咩價？ 值咧，咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面，點樣喺個流程裏面去將我哋叫tacit knowledge呢啲in your head嘅knowledge我去留。 就distilled咗佢哋啲knowledge喺度。呢個而家我覺得系大部分嘅公司仲未breakthrough到。Freida嘅分享咧，令到我諗嗱，如果 有一間公司去請Frida啦，就係依一個首席數碼官啦。佢令我諗起咧，我間gym room，我去過唔同年代嘅gym，初初咧就係你手寫可能要。 去啦，跟住就進化到do卡啦。最近咧系人面識別嘅，咁如果一個首席數碼官系咪就係由個do卡變人面識別入去，去推動？ 呢件事就希望咧，collect到個客嘅data，即系首席數碼官就係當中嘅推動呢個改變嘅人嚟啊！你頭先描述嗰樣嘢咧，系我哋成個digital。 Transformation嘅一個部分，佢可能系一個表面俾人接觸到嘅部分。我應該講三樣嘢啦。Digitise咧就係由紙仔變成數字。 系呢個系第一步，第二步咧，我哋叫做digitalisation咧。譬如話你而家有social media啦，你成個社會大家連。 阿媽啊，或者阿婆啊，都會識得去用個QR code scan嘅。咁呢個係個digitisation，但係transformation咧就係究竟你依間公司。 點樣做生意先？嗯，哦，其實繫個business model要改變，系要用digital嘅方法去做生意。即系做咗呢啲嘅行為之後會。 生到個商業價值咧，有咗ROI咧，呢個就係你所做緊嘅嘢。系咦？轉頭翻嚟咧，我哋就會請Frida公開究竟做咗呢啲嘢之後點樣產生商業。 價值，佢嘅成功案例系點咧？轉頭翻嚟繼續職場發揮。
```

**talkonly_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk10s`, run at 2026-12-19T07:46:21.342758+00:00

- Request latency (upload + recognition): 2.104 / 2.262 / 2.459 s (min / median / max, 12 requests)
- End-to-end caption delay per chunk (chunk collection + request): 12.10 / 12.26 / 12.46 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [2.44, 2.459, 2.148, 2.457, 2.257, 2.351, 2.139, 2.364, 2.262, 2.104, 2.208, 2.23], "total_s": 27.427, "audio_s": 120.0, "per_chunk_end_to_end_s": [12.44, 12.459, 12.148, 12.457, 12.257, 12.351, 12.139, 12.364, 12.262, 12.104, 12.208, 12.23], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 12, "requests": 12, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个。 咁你要掰晒佢嘢嘅，咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅。诶，呢个冇问题噶。咁同埋我谂，我谂诶。 每一件事咧，其实每一个人睇嘅角度咧，分享咧系有益处嘅，因为一定唔同啊！冇人会谂嘢一模一样，虽虽然你最后。 可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流。 咧其实都系不停copy1啲好好既定嘅嘢啫嘛，但系原来其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅咁。 呢个系需要时间嘅，系需要有人肯即系聊出嚟讲嘅，即系你冇唔好话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有个case咧，我就唔。 我我求诶诶节目开场啊，方卓文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔多，我唔觉得。 多到我可以多嘴啊！不过咧，我呢度想讲就系佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向。 你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔，可能系作为对譬如诶亲人嘅一啲交代，或者你要。 可能啲甚至乎系掩饰身份，咁就家庭角色岗位而家出现就一个矛盾啦。咁但系咧，如果我哋攞翻转做一个开放啲嘅社会。 即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人指手指手画脚。系诶，好似俾话捻咁讲诶标签啊！
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
嘅嘢可能都有啲道理，又去翻去去諗下咁，又有自己嘅有自己嘅判斷咯。咁佢唔唔需要因為呢個系嚟自某一個。 咁你要掰曬佢嘢嘅，咁可能裏邊有啲邏輯系啱，有啲邏輯你都覺得唔妥嘅。誒，呢個冇問題噶。咁同埋我諗，我諗誒。 每一件事咧，其實每一個人睇嘅角度咧，分享咧繫有益處嘅，因為一定唔同啊！冇人會諗嘢一模一樣，雖雖然你最後。 可能你啲決定都系一樣嘅，但系你原來個思路系咁樣唔同嘅。誒，我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟，因為如果你話主流。 咧其實都系不停copy1啲好好既定嘅嘢啫嘛，但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁。 呢個系需要時間嘅，系需要有人肯即系聊出嚟講嘅，即系你冇唔好話當話題先啦，即系起碼你。 誒，一個starting point去睇件事，嗯，即繫有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有個case咧，我就唔。 我我求誒誒節目開場啊，方卓文我我都話我就唔能夠comment佢關係嗰啲嘢，因為其實佢嘅資料我我唔多，我唔覺得。 多到我可以多嘴啊！不過咧，我呢度想講就係佢已經證明咗一樣嘢，就係如果你有個誒另外一個性取向。 你可能都迫於無奈喺呢個而家嘅社會架構底下咧，你結婚生仔，可能系作為對譬如誒親人嘅一啲交代，或者你要。 可能啲甚至乎系掩飾身份，咁就家庭角色崗位而家出現就一個矛盾啦。咁但系咧，如果我哋攞翻轉做一個開放啲嘅社會。 即系大家對呢啲嘢唔系咁緊張，冇咁多偏見或者唔會俾人指手指手畫腳。系誒，好似俾話捻咁講誒標籤啊！
```


### 7.8 `deepseek_asr_20s` — DeepSeek ASR — 20 s chunks (non-streaming HTTP)

**rthk1_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk20s`, run at 2026-12-19T07:46:39.574271+00:00

- Request latency (upload + recognition): 2.661 / 3.111 / 3.363 s (min / median / max, 6 requests)
- End-to-end caption delay per chunk (chunk collection + request): 22.66 / 23.11 / 23.36 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [3.363, 3.135, 3.111, 2.661, 2.968, 2.969], "total_s": 18.214, "audio_s": 120.0, "per_chunk_end_to_end_s": [23.363, 23.135, 23.111, 22.661, 22.968, 22.969], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 6, "requests": 6, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其实可以令到佢哋做得更好更快，同埋个客又能够用AI competitor，又能够用AI。咁我哋点解仲要收你钱？我哋有咩价值咧？咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫tested knowledge呢啲in your head嘅knowledge去留。 就distilled咗佢哋啲knowledge喺度。呢个而家我觉得系大部分嘅公司仲未break through到。Frida嘅分享咧令到我谂，嗱如果有一间公司去请Frida啦，就系依一个首席数码官啦。佢令我谂起咧，我间gym room，我去过唔同年代嘅gym，初初咧就系你手写可能要。 去啦，跟住就进化到do卡啦。最近咧系人面识别嘅，咁如果一个首席数码官系咪就系由个do卡变人面识别入去去推动呢件事？就希望咧collect到个客嘅data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟啊！你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢啦。Digitization就系由纸仔变成数字，系呢个系第一步。第二步咧，我哋叫做digitalisation咧。譬如话你而家有social media啦，你成个社会大家连。 阿妈啊或者阿婆啊都会识得去用个QR code scan嘅，咁呢个系个digitization。但系transformation咧就系究竟你依间公司点样做生意先？嗯哦，其实系个business model要改变，系要用digital嘅方法去做生意。即做咗呢啲嘅行为之后会。 生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘅嘢。系咦？转头翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后点样产生商业价值？佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
其實可以令到佢哋做得更好更快，同埋個客又能夠用AI competitor，又能夠用AI。咁我哋點解仲要收你錢？我哋有咩價值咧？咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面，點樣喺個流程裏面去將我哋叫tested knowledge呢啲in your head嘅knowledge去留。 就distilled咗佢哋啲knowledge喺度。呢個而家我覺得系大部分嘅公司仲未break through到。Frida嘅分享咧令到我諗，嗱如果有一間公司去請Frida啦，就係依一個首席數碼官啦。佢令我諗起咧，我間gym room，我去過唔同年代嘅gym，初初咧就係你手寫可能要。 去啦，跟住就進化到do卡啦。最近咧系人面識別嘅，咁如果一個首席數碼官系咪就係由個do卡變人面識別入去去推動呢件事？就希望咧collect到個客嘅data，即系首席數碼官就係當中嘅推動呢個改變嘅人嚟啊！你頭先描述嗰樣嘢咧，系我哋成個digital。 Transformation嘅一個部分，佢可能系一個表面俾人接觸到嘅部分。我應該講三樣嘢啦。Digitization就係由紙仔變成數字，系呢個系第一步。第二步咧，我哋叫做digitalisation咧。譬如話你而家有social media啦，你成個社會大家連。 阿媽啊或者阿婆啊都會識得去用個QR code scan嘅，咁呢個繫個digitization。但系transformation咧就係究竟你依間公司點樣做生意先？嗯哦，其實繫個business model要改變，系要用digital嘅方法去做生意。即做咗呢啲嘅行為之後會。 生到個商業價值咧，有咗ROI咧，呢個就係你所做緊嘅嘢。系咦？轉頭翻嚟咧，我哋就會請Frida公開究竟做咗呢啲嘢之後點樣產生商業價值？佢嘅成功案例系點咧？轉頭翻嚟繼續職場發揮。
```

**talkonly_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk20s`, run at 2026-12-19T07:46:57.902376+00:00

- Request latency (upload + recognition): 2.863 / 3.071 / 3.276 s (min / median / max, 6 requests)
- End-to-end caption delay per chunk (chunk collection + request): 22.86 / 23.07 / 23.28 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [3.093, 3.043, 2.863, 2.957, 3.276, 3.071], "total_s": 18.311, "audio_s": 120.0, "per_chunk_end_to_end_s": [23.093, 23.043, 22.863, 22.957, 23.276, 23.071], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 6, "requests": 6, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个人你要掰晒佢嘢嘅。咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅啊？呢个冇问题噶。咁同埋我谂我谂诶。 每一件事咧，其实每一个人睇嘅角度呢分享咧系有益处嘅，因为一定唔同嘅，冇人会谂嘢一模一样。虽虽然你最后可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流。 咧其实都系不停copy1啲好好既定嘅嘢啫嘛，但系原来其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁呢个系需要时间嘅，系需要有人肯即系聊出嚟讲嘅，即系你冇冇话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有个case咧，我就唔我我求诶诶节目开场啊方卓文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔我唔觉得。 多到我可以多嘴啊！不过咧，我呢度想讲就系佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向，你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔可能系作为对譬如诶亲人嘅一啲交代，或者你要。 可能啲甚至乎系掩饰身份，咁就家庭角色岗位而家出现就一个矛盾啦。咁但系咧，如果我哋攞翻转，如果一个开放啲嘅社会，即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人指手指手画脚，系诶好似俾蛙卵咁讲诶标签啊！
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
嘅嘢可能都有啲道理，又去翻去去諗下咁，又有自己嘅有自己嘅判斷咯。咁佢唔唔需要因為呢個系嚟自某一個人你要掰曬佢嘢嘅。咁可能裏邊有啲邏輯系啱，有啲邏輯你都覺得唔妥嘅啊？呢個冇問題噶。咁同埋我諗我諗誒。 每一件事咧，其實每一個人睇嘅角度呢分享咧繫有益處嘅，因為一定唔同嘅，冇人會諗嘢一模一樣。雖雖然你最後可能你啲決定都系一樣嘅，但系你原來個思路系咁樣唔同嘅。誒，我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟，因為如果你話主流。 咧其實都系不停copy1啲好好既定嘅嘢啫嘛，但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅，咁呢個系需要時間嘅，系需要有人肯即系聊出嚟講嘅，即系你冇冇話當話題先啦，即系起碼你。 誒，一個starting point去睇件事，嗯，即繫有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有個case咧，我就唔我我求誒誒節目開場啊方卓文我我都話我就唔能夠comment佢關係嗰啲嘢，因為其實佢嘅資料我我唔我唔覺得。 多到我可以多嘴啊！不過咧，我呢度想講就係佢已經證明咗一樣嘢，就係如果你有個誒另外一個性取向，你可能都迫於無奈喺呢個而家嘅社會架構底下咧，你結婚生仔可能系作為對譬如誒親人嘅一啲交代，或者你要。 可能啲甚至乎系掩飾身份，咁就家庭角色崗位而家出現就一個矛盾啦。咁但系咧，如果我哋攞翻轉，如果一個開放啲嘅社會，即系大家對呢啲嘢唔系咁緊張，冇咁多偏見或者唔會俾人指手指手畫腳，系誒好似俾蛙卵咁講誒標籤啊！
```


### 7.9 `deepseek_asr_30s` — DeepSeek ASR — 30 s chunks (non-streaming HTTP)

**rthk1_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk30s`, run at 2026-12-19T07:47:13.204400+00:00

- Request latency (upload + recognition): 3.521 / 4.078 / 4.097 s (min / median / max, 4 requests)
- End-to-end caption delay per chunk (chunk collection + request): 33.52 / 34.08 / 34.10 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [4.078, 4.097, 3.521, 3.58], "total_s": 15.284, "audio_s": 120.0, "per_chunk_end_to_end_s": [34.078, 34.097, 33.521, 33.58], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 4, "requests": 4, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其实可以令到佢哋做得更好更快，同埋个客又能够用 AI competitor 又能够用 AI，咁我哋点解仲要收你钱？我哋有咩价值咧？咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫 tacit knowledge 呢啲 in your head 嘅 knowledge 去留低。咁 distill 咗佢哋啲 knowledge 喺度呢个而家我觉得系大部分嘅公司仲未 break through 到。嗯，Frida 嘅分享咧令到我谂嗱如果。 有一间公司去请Frida啦，就系依一个首席数码官啦。佢令我谂起咧，我间Gym Room，我去过唔同年代嘅Gym，初初咧就系你手写可能要入去啦，跟住就进化到do卡啦。最近咧系人面识别嘅。嗯，咁如果一个首席数码官系咪就系由个do卡变人面识别入去去推动呢件事？就希望咧collect到个客嘅data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟噶。会你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢啦。Digitization就系由纸仔变成数字，系呢个系第一步。第二步咧，我哋叫做digitalisation咧。譬如话你而家有social media啦，你成个社会大家连阿妈啊或者阿婆啊都会识得去用个QR code scan嘢，咁呢个系个digitization。但系transformation咧就系究竟你依间公司。 点样做生意先？嗯，哦，其实系个 business model 要改变，系要用 digital 嘅方法去做生意。即系做咗呢啲嘅行为之后，会产生到个商业价值咧，有咗 ROI 咧，呢个就系你所做紧嘢。系咦，转头翻嚟咧，我哋就会请 Frida 公开究竟做咗呢啲嘢之后，点样产生商业价值？佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
其實可以令到佢哋做得更好更快，同埋個客又能夠用 AI competitor 又能夠用 AI，咁我哋點解仲要收你錢？我哋有咩價值咧？咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面，點樣喺個流程裏面去將我哋叫 tacit knowledge 呢啲 in your head 嘅 knowledge 去留低。咁 distill 咗佢哋啲 knowledge 喺度呢個而家我覺得系大部分嘅公司仲未 break through 到。嗯，Frida 嘅分享咧令到我諗嗱如果。 有一間公司去請Frida啦，就係依一個首席數碼官啦。佢令我諗起咧，我間Gym Room，我去過唔同年代嘅Gym，初初咧就係你手寫可能要入去啦，跟住就進化到do卡啦。最近咧系人面識別嘅。嗯，咁如果一個首席數碼官系咪就係由個do卡變人面識別入去去推動呢件事？就希望咧collect到個客嘅data，即系首席數碼官就係當中嘅推動呢個改變嘅人嚟噶。會你頭先描述嗰樣嘢咧，系我哋成個digital。 Transformation嘅一個部分，佢可能系一個表面俾人接觸到嘅部分。我應該講三樣嘢啦。Digitization就係由紙仔變成數字，系呢個系第一步。第二步咧，我哋叫做digitalisation咧。譬如話你而家有social media啦，你成個社會大家連阿媽啊或者阿婆啊都會識得去用個QR code scan嘢，咁呢個繫個digitization。但系transformation咧就係究竟你依間公司。 點樣做生意先？嗯，哦，其實繫個 business model 要改變，系要用 digital 嘅方法去做生意。即系做咗呢啲嘅行為之後，會產生到個商業價值咧，有咗 ROI 咧，呢個就係你所做緊嘢。系咦，轉頭翻嚟咧，我哋就會請 Frida 公開究竟做咗呢啲嘢之後，點樣產生商業價值？佢嘅成功案例系點咧？轉頭翻嚟繼續職場發揮。
```

**talkonly_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_chunk30s`, run at 2026-12-19T07:47:28.822179+00:00

- Request latency (upload + recognition): 3.617 / 4.011 / 4.136 s (min / median / max, 4 requests)
- End-to-end caption delay per chunk (chunk collection + request): 33.62 / 34.01 / 34.14 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [4.011, 4.136, 3.617, 3.827], "total_s": 15.599, "audio_s": 120.0, "per_chunk_end_to_end_s": [34.011, 34.136, 33.617, 33.827], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 4, "requests": 4, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个人，你要掰晒佢嘢嘅。咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅啊？呢个冇问题噶。咁同埋我谂我谂诶，每一件事咧，其实每一个人睇嘅角度咧分享咧系有益处嘅，因为一定唔同啊！冇人会谂嘢一模一样。虽虽然你最后。 可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流咧，其实都系不停copy1啲好好既定嘅嘢啫嘛。但系原来其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁呢个系需要时间嘅，系需要有人肯即系聊出嚟讲嘅，即系你冇冇话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有个case咧，我就唔我我求诶诶节目开场啊，方长文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔我唔觉得多到我可以多嘴啊。不过咧，我喺度想讲就系，佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向。 你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔，可能系作为对譬如诶亲人嘅一啲交代，或者你要可能啲甚至乎系掩饰身份咁就家庭角色岗位。而家出现就一个矛盾啦。咁但系咧，如果我哋玩转住一个开放啲嘅社会，即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人指手指手画脚。系诶好似俾弯捻咁讲。诶标签啊！
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
嘅嘢可能都有啲道理，又去翻去去諗下咁，又有自己嘅有自己嘅判斷咯。咁佢唔唔需要因為呢個系嚟自某一個人，你要掰曬佢嘢嘅。咁可能裏邊有啲邏輯系啱，有啲邏輯你都覺得唔妥嘅啊？呢個冇問題噶。咁同埋我諗我諗誒，每一件事咧，其實每一個人睇嘅角度咧分享咧繫有益處嘅，因為一定唔同啊！冇人會諗嘢一模一樣。雖雖然你最後。 可能你啲決定都系一樣嘅，但系你原來個思路系咁樣唔同嘅。誒，我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟，因為如果你話主流咧，其實都系不停copy1啲好好既定嘅嘢啫嘛。但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅，咁呢個系需要時間嘅，系需要有人肯即系聊出嚟講嘅，即系你冇冇話當話題先啦，即系起碼你。 誒，一個starting point去睇件事，嗯，即繫有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有個case咧，我就唔我我求誒誒節目開場啊，方長文我我都話我就唔能夠comment佢關係嗰啲嘢，因為其實佢嘅資料我我唔我唔覺得多到我可以多嘴啊。不過咧，我喺度想講就係，佢已經證明咗一樣嘢，就係如果你有個誒另外一個性取向。 你可能都迫於無奈喺呢個而家嘅社會架構底下咧，你結婚生仔，可能系作為對譬如誒親人嘅一啲交代，或者你要可能啲甚至乎系掩飾身份咁就家庭角色崗位。而家出現就一個矛盾啦。咁但系咧，如果我哋玩轉住一個開放啲嘅社會，即系大家對呢啲嘢唔系咁緊張，冇咁多偏見或者唔會俾人指手指手畫腳。系誒好似俾彎捻咁講。誒標籤啊！
```


### 7.10 `deepseek_asr_full` — DeepSeek ASR — full 120 s audio (non-streaming HTTP)

**rthk1_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_full`, run at 2026-12-19T07:47:35.476778+00:00

- Request latency (upload + recognition): 6.632 / 6.632 / 6.632 s (min / median / max, 1 requests)
- End-to-end caption delay per chunk (chunk collection + request): 126.63 / 126.63 / 126.63 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [6.632], "total_s": 6.637, "audio_s": 120.0, "per_chunk_end_to_end_s": [126.632], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 1, "requests": 1, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
其实可以令到佢哋做得更好更快，同埋个客又能够用 AI competitor 又能够用 AI，咁我哋点解仲要收你钱？我哋有咩价值咧？咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫 tacit knowledge 呢啲 in your head 嘅 knowledge 去留低。咁 distill 咗佢哋啲 knowledge 喺度。呢个而家我觉得系大部分嘅公司仲未 break through 到。嗯，Frida 嘅分享咧令到我谂嗱，如果有一间公司去请 Frida 啦，就系依一个首席数码官啦。佢令我谂起咧，我间 gym room 我去过唔同年代嘅 gym，初初咧就系你手写可能要入去啦，跟住就进化到 do 卡啦，最近咧系人面识别嘅。嗯，咁如果一个首席数码官系咪就系由个 do 卡变人面识别入去去推动呢件事？就希望咧 collect 到个客嘅 data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟啊！你头先描述嗰样嘢咧，系我哋成个 digital transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢咧。digitalize就系由纸仔变成数字，系呢个系第一步。第二步咧，我哋叫做digitalization咧。譬如话你而家有social media啦，你成个社会大家连阿妈啊或者阿婆啊都会识得去用个QR code scan嘢咁呢个系个digitalization，但系transformation咧就系究竟你依间公司点样做生意先嗯？哦，其实系个business model要改变，系要用digital嘅方法去做生意。即系做咗呢啲嘅行为之后，会产生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘢。系咦？转头翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后点样产生商业价值，佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
其實可以令到佢哋做得更好更快，同埋個客又能夠用 AI competitor 又能夠用 AI，咁我哋點解仲要收你錢？我哋有咩價值咧？咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面，點樣喺個流程裏面去將我哋叫 tacit knowledge 呢啲 in your head 嘅 knowledge 去留低。咁 distill 咗佢哋啲 knowledge 喺度。呢個而家我覺得系大部分嘅公司仲未 break through 到。嗯，Frida 嘅分享咧令到我諗嗱，如果有一間公司去請 Frida 啦，就係依一個首席數碼官啦。佢令我諗起咧，我間 gym room 我去過唔同年代嘅 gym，初初咧就係你手寫可能要入去啦，跟住就進化到 do 卡啦，最近咧系人面識別嘅。嗯，咁如果一個首席數碼官系咪就係由個 do 卡變人面識別入去去推動呢件事？就希望咧 collect 到個客嘅 data，即系首席數碼官就係當中嘅推動呢個改變嘅人嚟啊！你頭先描述嗰樣嘢咧，系我哋成個 digital transformation嘅一個部分，佢可能系一個表面俾人接觸到嘅部分。我應該講三樣嘢咧。digitalize就係由紙仔變成數字，系呢個系第一步。第二步咧，我哋叫做digitalization咧。譬如話你而家有social media啦，你成個社會大家連阿媽啊或者阿婆啊都會識得去用個QR code scan嘢咁呢個繫個digitalization，但系transformation咧就係究竟你依間公司點樣做生意先嗯？哦，其實繫個business model要改變，系要用digital嘅方法去做生意。即系做咗呢啲嘅行為之後，會產生到個商業價值咧，有咗ROI咧，呢個就係你所做緊嘢。系咦？轉頭翻嚟咧，我哋就會請Frida公開究竟做咗呢啲嘢之後點樣產生商業價值，佢嘅成功案例系點咧？轉頭翻嚟繼續職場發揮。
```

**talkonly_120s** — model `deepseek-asr (/v1/tools/asr)`, mode `deepseek_http_full`, run at 2026-12-19T07:47:40.839624+00:00

- Request latency (upload + recognition): 5.342 / 5.342 / 5.342 s (min / median / max, 1 requests)
- End-to-end caption delay per chunk (chunk collection + request): 125.34 / 125.34 / 125.34 s
- First-interim latency / stability: n/a — DeepSeek ASR is non-streaming (no partial results).
- Latency (raw): `{"request_s": [5.342], "total_s": 5.348, "audio_s": 120.0, "per_chunk_end_to_end_s": [125.342], "note": "Non-streaming: each request returns only after the full chunk is uploaded. End-to-end latency for a live chunk = chunk collection time + request time. No first-interim latency or partial revisions (API has no streaming)."}`
- Usage: `{"audio_seconds": 120.0, "chunks": 1, "requests": 1, "api_duration_ms_total": 120000, "billed_seconds": 120, "cost_cny_promo": 0.013, "cost_cny_list": 0.026, "price_promo_cny_per_hour": 0.39, "price_list_cny_per_hour": 0.78, "cost_per_hour_cny_promo": 0.39}`
- Cost: CNY 0.01300 at promo CNY 0.39/audio-hour (CNY 0.02600 at list 0.78/h) for 120 billed s; billed per second, partial seconds rounded up; no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Raw transcript:

```text
嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个人你要掰晒佢嘢嘅。咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅啊？呢个冇问题噶。咁同埋我谂，我谂诶每一件事咧，其实每一个人睇嘅角度咧分享咧系有益处嘅，因为一定唔同嘅，冇人会谂嘢一模一样。虽虽然你最后可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流咧，其实即系不停copy1啲好好既定嘅嘢啫嘛。但系原来。其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁呢个系需要时间嘅。嗯，系需要有人肯即系聊出嚟讲嘅。嗯，即系你冇冇话当话题先啦，即系起码你诶一个starting point去睇件事。嗯，即系有件事先有得睇噶嘛。系咯，同埋你我我如果咁咪阿依望有个case，我就唔我我求诶诶节目开场啊方卓文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔多，我唔觉得多到我可以多嘴啊。不过咧我喺度想讲就系佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向。你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔可能系作为对譬如诶亲人嘅一啲交代，或者你要可能啲甚至乎系掩饰身份咁就家庭角色岗位。而家出现就一个矛盾啦。咁但系咧，如果我调玩转住一个开放啲嘅社会，即系大家对呢啲嘢唔系咁紧张，冇咁多偏见，或者唔会俾人指手指手画脚。系诶好似俾弯捻咁讲。诶标签一啲。
```
- Normalized HK Traditional transcript (OpenCC `s2hk`):

```text
嘅嘢可能都有啲道理，又去翻去去諗下咁，又有自己嘅有自己嘅判斷咯。咁佢唔唔需要因為呢個系嚟自某一個人你要掰曬佢嘢嘅。咁可能裏邊有啲邏輯系啱，有啲邏輯你都覺得唔妥嘅啊？呢個冇問題噶。咁同埋我諗，我諗誒每一件事咧，其實每一個人睇嘅角度咧分享咧繫有益處嘅，因為一定唔同嘅，冇人會諗嘢一模一樣。雖雖然你最後可能你啲決定都系一樣嘅，但系你原來個思路系咁樣唔同嘅。誒，我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟，因為如果你話主流咧，其實即系不停copy1啲好好既定嘅嘢啫嘛。但系原來。其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅，咁呢個系需要時間嘅。嗯，系需要有人肯即系聊出嚟講嘅。嗯，即系你冇冇話當話題先啦，即系起碼你誒一個starting point去睇件事。嗯，即繫有件事先有得睇噶嘛。系咯，同埋你我我如果咁咪阿依望有個case，我就唔我我求誒誒節目開場啊方卓文我我都話我就唔能夠comment佢關係嗰啲嘢，因為其實佢嘅資料我我唔多，我唔覺得多到我可以多嘴啊。不過咧我喺度想講就係佢已經證明咗一樣嘢，就係如果你有個誒另外一個性取向。你可能都迫於無奈喺呢個而家嘅社會架構底下咧，你結婚生仔可能系作為對譬如誒親人嘅一啲交代，或者你要可能啲甚至乎系掩飾身份咁就家庭角色崗位。而家出現就一個矛盾啦。咁但系咧，如果我調玩轉住一個開放啲嘅社會，即系大家對呢啲嘢唔系咁緊張，冇咁多偏見，或者唔會俾人指手指手畫腳。系誒好似俾彎捻咁講。誒標籤一啲。
```


### 7.11 `deepseek_flash_correction` — DeepSeek V4.1 Flash text post-correction (hybrid)

**rthk1_120s** — model `deepseek-flash`, mode `flash_text_correction_on_local_sensevoice_streaming`, run at 2026-12-19T07:47:44.164286+00:00

- Post-correction request latency: 3.314 s (text-only; add to the base transcript's final latency)
- Latency (raw): `{"request_s": 3.314, "note": "Text-only post-correction: applied after the SenseVoice transcript exists. Add this request time to the base transcript's final latency for end-to-end delay. In this test the whole 120 s transcript is corrected in one call, so live use would be per-utterance."}`
- Usage: `{"audio_seconds": 120.0, "base_provider": "local_sensevoice_streaming", "prompt_tokens": 781, "completion_tokens": 590, "total_tokens": 1371, "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 781, "cost_cny_idle": 0.003141, "cost_cny_peak": 0.006282, "per_hour_note": "Token-billed per transcript, not per audio hour."}`
- Cost: CNY 0.003141 at idle (weekend/off-peak) / CNY 0.006282 at peak list prices for this transcript (781 prompt + 590 completion tokens); token-billed, no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Base transcript (SenseVoice 2.2–3.3 s app-loop replay, before correction):

```text
其實可以令到佢哋做得更好更快同埋 賣個客又能夠用 A I COMPETITOR OR 又能夠用 A I 咁我哋 哋點解仲要收你錢 我哋有咩價值咧咁其實我哋嘅價值就喺我哋每一 個員工嘅腦裏面點樣喺 咁樣喺個流程裏面去將我哋叫 TEST ASET KNOWLEDGE OND呢啲 IN YOUR HEAD嘅 KNOWLEDGE 嘅NWLEDGE 我喺要留低咁丟咗佢哋啲 KNOWLEDGE 喺度 呢個而家我覺得系 大部分嘅公司仲未 BREAK FROOD D嗯 FIDA 嘅分向咧令到我諗 嗱如果有一間公司 去請 FOREDA 啦就係咦 以一個首席數碼官啦 佢令我諗起咧我間 GREAM ROOM 我去過唔同年代 GYM 初初咧就係你手勢可能要入去啦 跟住就進化到嘟卡啦最近呢系 間呢系人面識別嘅 嗯咁如果一個首席數碼官系咪就係 由個嘟卡變人面識別入 去去推動呢件事就希望呢 咧LLECT 到個客嘅 DATA 即首席數碼官就係 話觀就係當中嘅推動呢個改變嘅樣嘢啊 你頭先描述樣嘢呢系我哋 成個 DIGITAL TRANSFORMATION 嘅 人嘅一個部分佢可能系一個表面俾人 接觸到部分我應該講三樣嘢啦 D住台式就係由紙仔 變成數詞系呢個系第一 步第二步咧我哋叫做你絕 DIITAL LICEATION 咧譬如話你而家 又 SOCIAL MEDIA 啦你成個社會 誒會大家連阿媽啊或者啊 阿婆啊都會識得去用個 Q R CO SCAN 嘅咁呢個繫個 DIGITIZATION EATION 但系 TRANSFORMATION 咧就係究竟你間 你呢間公司點樣做生意先嗯 嗯哦其實繫個 BUSINESS MODL MODEL 要改變系要用 DIGITAL嘅 住圖嘅方法去做生意即系做咗呢啲 做呢啲嘅行為之後會產生到個商業價值咧 R 個 R O I 咧呢個就係你所做緊嘅嘢系 系咦轉頭翻嚟咧我哋就會請 FRIDA 公開 究竟做咗呢啲嘢之後 點樣產生商業價值佢嘅成功案例系點呢 啦轉頭翻嚟繼續職場發揮
```
- Corrected transcript returned by `deepseek-flash`:

```text
其實可以令到佢哋做得更好、更快，同埋賣個客又能夠用 AI competitor，或者又能夠用 AI，咁我哋點解仲要收你錢？我哋有咩價值咧？咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面，點樣喺咁樣喺個流程裏面去將我哋叫 test asset knowledge on 呢啲 in your head 嘅 knowledge 嘅 knowledge，我喺要留低，咁丟咗佢哋啲 knowledge 喺度，呢個而家我覺得係大部分嘅公司仲未 break frood d 嗯 FIDA 嘅分向咧，令到我諗，嗱，如果有一間公司去請 FOREDA 啦，就係咦，以一個首席數碼官啦，佢令我諗起咧我間 GREAM ROOM，我去過唔同年代 GYM，初初咧就係你手勢可能要入去啦，跟住就進化到嘟卡啦，最近呢係間呢係人面識別嘅，嗯，咁如果一個首席數碼官係咪就係由個嘟卡變人面識別入去，去推動呢件事，就希望呢咧 collect 到個客嘅 data，即首席數碼官就係話觀就係當中嘅推動呢個改變嘅樣嘢啊。你頭先描述樣嘢呢係我哋成個 digital transformation 嘅人嘅一個部分，佢可能係一個表面俾人接觸到部分，我應該講三樣嘢啦，D 住台式就係由紙仔變成數詞，係呢個係第一步；第二步咧我哋叫做你絕 DIITAL LICEATION 咧，譬如話你而家又 social media 啦，你成個社會誒會大家連阿媽啊或者啊阿婆啊都會識得去用個 QR CO SCAN 嘅，咁呢個係個 digitization eation，但係 transformation 咧就係究竟你間、你呢間公司點樣做生意先，嗯，嗯哦其實係個 business modl model 要改變，係要用 digital 嘅住圖嘅方法去做生意，即係做咗呢啲、做呢啲嘅行為之後會產生到個商業價值咧，R 個 R O I 咧，呢個就係你所做緊嘅嘢係、係咦，轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後點樣產生商業價值，佢嘅成功案例係點呢？啦，轉頭翻嚟繼續職場發揮。
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).

**talkonly_120s** — model `deepseek-flash`, mode `flash_text_correction_on_local_sensevoice_streaming`, run at 2026-12-19T07:47:47.415065+00:00

- Post-correction request latency: 3.238 s (text-only; add to the base transcript's final latency)
- Latency (raw): `{"request_s": 3.238, "note": "Text-only post-correction: applied after the SenseVoice transcript exists. Add this request time to the base transcript's final latency for end-to-end delay. In this test the whole 120 s transcript is corrected in one call, so live use would be per-utterance."}`
- Usage: `{"audio_seconds": 120.0, "base_provider": "local_sensevoice_streaming", "prompt_tokens": 755, "completion_tokens": 591, "total_tokens": 1346, "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 755, "cost_cny_idle": 0.003119, "cost_cny_peak": 0.006238, "per_hour_note": "Token-billed per transcript, not per audio hour."}`
- Cost: CNY 0.003119 at idle (weekend/off-peak) / CNY 0.006238 at peak list prices for this transcript (755 prompt + 591 completion tokens); token-billed, no free quota.
- Accuracy: `skipped_reference_not_verified` (needs manual ground truth; no CER/WER computed)
- Base transcript (SenseVoice 2.2–3.3 s app-loop replay, before correction):

```text
咩可能都有啲道理又去翻去 去諗下咁又有自己嘅 呢嘅有自己嘅判斷咯咁佢 唔唔需要因為呢個系嚟自某一 其至某一個人咧要掰曬佢嘢嘅咁可能裏邊有啲狼 裏面有啲邏輯系啱有啲邏輯你都覺得唔 啊 呢個冇問題噶咁同埋我諗 我諗誒每一件事咧 是咧其實每一個人睇嘅角度咧 做呢分享咧繫有益處嘅 去 因為一定唔同啊冇人會諗嘢一模一樣所以雖然你 最後可能你的決定都系一樣嘅 但系你原來個思路系咁樣唔同 嘅 誒我諗我做網台都希望系即系多啲呢啲啊 呢呢啲嘢發揮出嚟因為如果你話主流咧其實 頭咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛 但系原來其實每一個既定嘅決定後 邊嘅嘅諗法會有唔 同嘅咁呢個系需要時間嘅 嘅嗯 但需要有人肯 即系撩出嚟講嘅 即系你冇冇話當話題先啦即系起碼 最起碼你誒一個 STARTRTING POINT 去 按去睇件事嗯即繫有件事先至得睇噶嘛 咁同埋你我又我如果阿希望有個 CASE 咧我就唔我我求誒 誒誒節目開場啊方長問我我都話我就唔 能夠 COMMENT 佢關係啲嘢因為 其實佢嘅資料我我唔我唔覺得 多到我可以多嘴啊 不過咧我喺度想講就係 佢已經證明咗一樣嘢就係如果你有個 報過誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會 個社會架構底下咧你結婚生仔 可能系作為對譬如誒親人嘅一啲 交代或者你要 可能你甚至乎系掩飾身份咁就 家庭而家而家出現咗一個矛 盾啦咁但系咧如果我哋輪轉要有個開 一個開放呢個社會 即系大家對呢啲嘢唔系咁緊張冇咁多 再系冇咁多偏見或者唔會俾人指手 指手畫腳系誒好似 俾 WE 咁講點該標籤一啲
```
- Corrected transcript returned by `deepseek-flash`:

```text
咩可能都有啲道理，又去翻去、去諗下，咁又有自己嘅……呢嘅有自己嘅判斷咯。咁佢唔唔需要因為呢個係嚟自某一，甚至某一個人咧，要掰曬佢嘢嘅，咁可能裏邊有啲狼，裏面有啲邏輯係啱，有啲邏輯你都覺得唔……啊，呢個冇問題噶。咁同埋我諗，我諗誒，每一件事咧，是咧，其實每一個人睇嘅角度咧，做呢分享咧，係有益處嘅，去，因為一定唔同啊，冇人會諗嘢一模一樣。所以雖然你最後可能你嘅決定都係一樣嘅，但係你原來個思路係咁樣唔同嘅。誒，我諗我做網台都希望係即係多啲呢啲啊，呢呢啲嘢發揮出嚟，因為如果你話主流咧，其實頭咧其實都係不停 COPY 一啲好好既定嘅嘢啫嘛，但係原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅，咁呢個係需要時間嘅，嘅嗯，但需要有人肯，即係撩出嚟講嘅，即係你冇冇話當話題先啦，即係起碼，最起碼你誒一個 STARTING POINT 去，按去睇件事嗯，即係有件事先至得睇噶嘛。咁同埋你我又我如果阿希望有個 CASE 咧，我就唔我我求誒，誒誒節目開場啊方長問我，我都話我就唔能夠 COMMENT 佢關係啲嘢，因為其實佢嘅資料我我唔我唔覺得多到我可以多嘴啊。不過咧我喺度想講就係，佢已經證明咗一樣嘢就係如果你有個報過誒另外一個取性取向，你可能都逼於無奈喺呢個而家嘅社會，個社會架構底下咧你結婚生仔，可能係作為對譬如誒親人嘅一啲交代，或者你要，可能你甚至乎係掩飾身份咁就家庭。而家而家出現咗一個矛盾啦，咁但係咧如果我哋輪轉要有個開，一個開放呢個社會，即係大家對呢啲嘢唔係咁緊張，冇咁多，再係冇咁多偏見，或者唔會俾人指手，指手畫腳，係誒好似俾 WE 咁講點該標籤一啲
```
- Normalized HK Traditional transcript: unchanged after OpenCC `s2hk` (already HK Traditional or no convertible characters).


### Side-by-side raw transcripts by clip

#### rthk1_120s

- **local_sensevoice_streaming** (sensevoice-small-yue-int8-2025-09-09, `streaming_replay_1x_app_loop`):

  > 其實可以令到佢哋做得更好更快同埋 賣個客又能夠用 A I COMPETITOR OR 又能夠用 A I 咁我哋 哋點解仲要收你錢 我哋有咩價值咧咁其實我哋嘅價值就喺我哋每一 個員工嘅腦裏面點樣喺 咁樣喺個流程裏面去將我哋叫 TEST ASET KNOWLEDGE OND呢啲 IN YOUR HEAD嘅 KNOWLEDGE 嘅NWLEDGE 我喺要留低咁丟咗佢哋啲 KNOWLEDGE 喺度 呢個而家我覺得系 大部分嘅公司仲未 BREAK FROOD D嗯 FIDA 嘅分向咧令到我諗 嗱如果有一間公司 去請 FOREDA 啦就係咦 以一個首席數碼官啦 佢令我諗起咧我間 GREAM ROOM 我去過唔同年代 GYM 初初咧就係你手勢可能要入去啦 跟住就進化到嘟卡啦最近呢系 間呢系人面識別嘅 嗯咁如果一個首席數碼官系咪就係 由個嘟卡變人面識別入 去去推動呢件事就希望呢 咧LLECT 到個客嘅 DATA 即首席數碼官就係 話觀就係當中嘅推動呢個改變嘅樣嘢啊 你頭先描述樣嘢呢系我哋 成個 DIGITAL TRANSFORMATION 嘅 人嘅一個部分佢可能系一個表面俾人 接觸到部分我應該講三樣嘢啦 D住台式就係由紙仔 變成數詞系呢個系第一 步第二步咧我哋叫做你絕 DIITAL LICEATION 咧譬如話你而家 又 SOCIAL MEDIA 啦你成個社會 誒會大家連阿媽啊或者啊 阿婆啊都會識得去用個 Q R CO SCAN 嘅咁呢個繫個 DIGITIZATION EATION 但系 TRANSFORMATION 咧就係究竟你間 你呢間公司點樣做生意先嗯 嗯哦其實繫個 BUSINESS MODL MODEL 要改變系要用 DIGITAL嘅 住圖嘅方法去做生意即系做咗呢啲 做呢啲嘅行為之後會產生到個商業價值咧 R 個 R O I 咧呢個就係你所做緊嘅嘢系 系咦轉頭翻嚟咧我哋就會請 FRIDA 公開 究竟做咗呢啲嘢之後 點樣產生商業價值佢嘅成功案例系點呢 啦轉頭翻嚟繼續職場發揮
- **local_sensevoice** (sensevoice-small-yue-int8-2025-09-09, `vad_segmented_offline`):

  > 其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETITOR 又能夠用 A I 咁我哋點解仲要收你錢 我哋有咩價值咧咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESET KNOWLEDGE 呢啲 IN YOUR HEAD嘅 KNWLEDGE 我去要留低咁丟咗佢哋啲 KNOWLEDGE 喺度呢個而家我覺得系 大部分嘅公司仲未 BREAK FROUD 嗯 FOIDA 嘅分向咧令到我諗嗱如果有一間公司去請 FRIDA 啦就係以一個首席數碼官啦 佢令我諗起咧我間 GRYAM ROOM 我去過唔同年代嘅 GRYAM 初初咧就係你手勢可能要入去啦跟住就進化到嘟卡T 啦最近呢系人面識別嘅 嗯咁如果一個首席數碼官系咪就係由個 DOT 卡變人面識別入去去推動呢件事就希望咧 COLLECT 到個客嘅 DATA 即系首席數碼官就係當中嘅推動呢個改變嘅人啊 你頭先描述樣嘢呢系我哋成個 DIGITAL TRANSFORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢咧 DIGITE 咧就係由紙仔變成數字詞系呢個系第一步第二步咧我哋叫做 DIGITAL LIZATION 咧譬如話你而家 有 SOCIAL MEDIA 啦你成個社會大家連阿媽啊或者阿婆啊都會識得去用個 Q R CO SCAN 嘅咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即系做咗呢啲嘅行為之後會產生到個商業價值啦其 R O I 咧呢個就係你所做緊嘢嘢嗨咦轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後 點樣產生商業價值佢嘅成功案例系點呢轉頭翻嚟繼續職場發揮
- **sensevoice_10s** (sensevoice-small-yue-int8-2025-09-09, `fixed_chunk_10s`):

  > 其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETITOR 又能夠用 A I 咁我哋點解仲要收你錢我哋有咩價 價值咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESET KNOWLEDGE 呢啲 IN YOUR HEAD嘅 KNWLEDGE 我可要留低 系咁丟咗佢哋啲 KNOWLEDGE 喺度呢個而家我覺得系大部分嘅公司仲未 BREAK FHRUD 到嗯 FEDA 嘅分享咧令到我諗嗱如果 有一間公司去請 FOEDA 啦就係以一個首席數碼官啦佢令我諗起咧我間 GRYAM ROOM 我去過唔同年代嘅 GYM 初初咧就係你手細可能要有 去啦跟住就進化到嘟卡 啦最近呢系人面識別嘅嗯咁如果一個首席數碼官系咪就係由個嘟卡 變人面識別入去去推動 呢件事就希望咧E COLLECT 到個客嘅 DATA 即系首席數碼觀就係當中嘅推動呢個改變嘅嘢你頭先描述樣嘢咧系我哋成個 DIGITAL TRANSFORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢啦 D住題式就係由紙仔變成數 系呢個系第一步第二步咧我哋叫做 D住套 LIZATION 啦譬如話你而家有 SOCIAL MEDIA 啦你成個社會大家連 阿媽啊或者阿婆啊都會識得去用個 Q R CO SCAN 嘅咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司 點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即做咗呢啲嘅行為之後會產 新到個商業價值咧其實 R O I 咧呢個就係你所做緊嘅嘢咦轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後點樣產生商業 價值佢嘅成功案例系點呢轉頭翻嚟繼續職場發揮
- **sensevoice_20s** (sensevoice-small-yue-int8-2025-09-09, `fixed_chunk_20s`):

  > 其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETITOR 又能夠用 A I 咁我哋點解仲要收你錢我哋有咩價值呢咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESTET KNOWLEDGE 呢啲 IN YOUR HEAD KNOWLEDGE 都要留低 系咁丟咗佢哋啲 LNOWLEGE 喺度呢個而家我覺得系大部分嘅公司仲未 BREAK FHRUD 到嗯 FREIDA 嘅分向咧令到我諗嗱如果有一間公司去請 FRIDA 啦就係呢一個首席數碼官啦佢令我諗起咧我間 GYAM ROOM 我去過唔同年代嘅 GRYAM 初初咧就係你手勢可能要有 去啦跟住就進化到嘟卡T 啦最近呢系人面識別嘅嗯咁如果一個首席數碼官系咪就係由個 DO CA卡R 變人面識別入去去推動呢件事就希望呢 COLLECT 到個客嘅 DATA 即系首席數碼官就係當中嘅推動呢個改變嘅嘢你頭先描述樣嘢呢系我哋成個 DIGITAL TRANSORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢啦 DIGIT 台 咧就係由紙仔變成數字詞系呢個系第一步第二步咧我哋叫做 DIGITAL LIZATION 啦譬如話你而家由 SOCIAL MEDIA 啦你成個社會大家連 阿媽啊或者阿婆啊都會識得去用個 Q R Q SCAN 嘅咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即系做咗呢啲嘅行為之後會產生 新到個商業價值咧其實 R O I 咧呢個就係你所做緊嘅嘢咦轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後點樣產生商業價值佢嘅成功案例系點呢轉頭翻嚟繼續即場發揮
- **sensevoice_30s** (sensevoice-small-yue-int8-2025-09-09, `fixed_chunk_30s`):

  > 其實可以令到佢哋做得更好更快同埋個客又能夠用 A I COMPETOR 又能夠用 A I 咁我哋點解仲要收你錢我哋有咩價值咧咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面點樣喺個流程裏面去將我哋叫 TESET KNOWLEGE 呢啲 IN YOUR HEAD嘅 KNOWLEDGE 去要留低咁丟咗佢哋啲 KNOWLEDGE 喺度呢個而家我覺得系大部分嘅公司仲未 BREAK FHROUD 到嗯 FDA 嘅分向咧令到我諗嗱如果 有一間公司去請 FOEDA 啦就係以一個首席數碼官啦佢令我諗起咧我間 GRYAM ROOM 我去過唔同年代嘅 GYM 初初咧就係你手細可能要入去啦跟住就進化到嘟 CAR 啦最近呢系人面識別嘅嗯咁如果一個首席數碼官系咪就係由個 D卡R 變人面識別入去去推動呢件事就希望呢 COLLECT 到個客嘅 DATA 即系首席數碼官就係當中嘅推動呢個改變嘅嘢你頭先描述樣嘢呢系我哋成個 DIGITAL TRASORMATION 嘅一個部分佢可能系一個表面俾人接觸到嘅部分我應該講三樣嘢啦 DIGITIZE 就係由紙仔變成數字詞系呢個系第一步第二步咧我哋叫做 DIGITAL LIZATION 咧譬如話你而家有 SOCIAL MEDIA 啦你成個社會大家連阿媽啊或者阿婆啊都會識得去用個 Q R CO SCAN 嘅嘢咁呢個繫個 DIGITIZATION 但系 TRANSFORMATION 咧就係究竟你呢間公司 點樣做生意先嗯哦其實繫個 BUSINESS MODEL 要改變系要用 DIGITAL 嘅方法去做生意即系做咗呢啲嘅行為之後會產生到個商業價值呢就咗 R O I 呢呢個就係你所做嘅嘅嘢系咦轉頭翻嚟咧我哋就會請 FIDA 公開究竟做咗呢啲嘢之後點樣產生商業價值佢嘅成功案例系點呢轉頭翻嚟繼續職場發揮
- **deepseek_asr_5s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk5s`):

  > 其实可以令到佢哋做得更好更快，同埋个客又能够用AI comp。 又能夠用A.I.咁，我哋點解仲要收你錢？我哋有咩價？ 值咧，咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流。 途程裡面去將我哋叫tacit knowledge呢啲in your head嘅knowledge，我喺度留。 就distill咗佢哋啲knowledge喺度，呢個而家我覺得係大部分嘅公司。 仲未break through到，Frida嘅分享咧令到我谂嗱，如果。 有一间公司去请Freida啦，就系依一个首席数码官啦。 佢令我谂起咧，我间gym room，我去过唔同年代嘅gym。初初咧就系你手洗可能要。 去啦，跟住就进化到do卡啦。最近咧系人面识别嘅，咁如果一？ 个首席数码官系咪就系由个嘟卡变人面识别入去，去推动？ 呢件事就希望咧collect到个客嘅data，即系首席数码官就系当中嘅推动呢个。 改变嘅人嚟噶，你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应。 讲三样嘢啦，的住台色就系由纸仔变成数字。 系呢个系第一步，第二步咧，我哋叫做digitalisation咧，譬如话。 你而家有social media啦，你成个社会大家连。 阿媽啊，或者阿婆啊，都會識得去用個QR code scan嘅。咁呢個係個～ digitisation，但係transformation咧就係究竟你依間公司？ 点样做生意先？嗯，哦，其实系个business model要改变。 系要用digital嘅方法去做生意，即做咗呢啲嘅行为之后会。 生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘅嘢。系咦砖头？ 翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后，点样产生相异？ 价值佢嘅成功案例系点咧？转头翻嚟继续职场发挥。 呜呜呜呜。
- **deepseek_asr_10s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk10s`):

  > 其实可以令到佢哋做得更好更快，同埋个客又能够用AI competitor又能够用AI咁，我哋点解仲要收你钱？我哋有咩价？ 值咧，咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫tacit knowledge呢啲in your head嘅knowledge我去留。 就distilled咗佢哋啲knowledge喺度。呢个而家我觉得系大部分嘅公司仲未breakthrough到。Freida嘅分享咧，令到我谂嗱，如果 有一间公司去请Frida啦，就系依一个首席数码官啦。佢令我谂起咧，我间gym room，我去过唔同年代嘅gym，初初咧就系你手写可能要。 去啦，跟住就进化到do卡啦。最近咧系人面识别嘅，咁如果一个首席数码官系咪就系由个do卡变人面识别入去，去推动？ 呢件事就希望咧，collect到个客嘅data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟啊！你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢啦。Digitise咧就系由纸仔变成数字。 系呢个系第一步，第二步咧，我哋叫做digitalisation咧。譬如话你而家有social media啦，你成个社会大家连。 阿媽啊，或者阿婆啊，都會識得去用個QR code scan嘅。咁呢個係個digitisation，但係transformation咧就係究竟你依間公司。 点样做生意先？嗯，哦，其实系个business model要改变，系要用digital嘅方法去做生意。即系做咗呢啲嘅行为之后会。 生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘅嘢。系咦？转头翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后点样产生商业。 价值，佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
- **deepseek_asr_20s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk20s`):

  > 其实可以令到佢哋做得更好更快，同埋个客又能够用AI competitor，又能够用AI。咁我哋点解仲要收你钱？我哋有咩价值咧？咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫tested knowledge呢啲in your head嘅knowledge去留。 就distilled咗佢哋啲knowledge喺度。呢个而家我觉得系大部分嘅公司仲未break through到。Frida嘅分享咧令到我谂，嗱如果有一间公司去请Frida啦，就系依一个首席数码官啦。佢令我谂起咧，我间gym room，我去过唔同年代嘅gym，初初咧就系你手写可能要。 去啦，跟住就进化到do卡啦。最近咧系人面识别嘅，咁如果一个首席数码官系咪就系由个do卡变人面识别入去去推动呢件事？就希望咧collect到个客嘅data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟啊！你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢啦。Digitization就系由纸仔变成数字，系呢个系第一步。第二步咧，我哋叫做digitalisation咧。譬如话你而家有social media啦，你成个社会大家连。 阿妈啊或者阿婆啊都会识得去用个QR code scan嘅，咁呢个系个digitization。但系transformation咧就系究竟你依间公司点样做生意先？嗯哦，其实系个business model要改变，系要用digital嘅方法去做生意。即做咗呢啲嘅行为之后会。 生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘅嘢。系咦？转头翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后点样产生商业价值？佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
- **deepseek_asr_30s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk30s`):

  > 其实可以令到佢哋做得更好更快，同埋个客又能够用 AI competitor 又能够用 AI，咁我哋点解仲要收你钱？我哋有咩价值咧？咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫 tacit knowledge 呢啲 in your head 嘅 knowledge 去留低。咁 distill 咗佢哋啲 knowledge 喺度呢个而家我觉得系大部分嘅公司仲未 break through 到。嗯，Frida 嘅分享咧令到我谂嗱如果。 有一间公司去请Frida啦，就系依一个首席数码官啦。佢令我谂起咧，我间Gym Room，我去过唔同年代嘅Gym，初初咧就系你手写可能要入去啦，跟住就进化到do卡啦。最近咧系人面识别嘅。嗯，咁如果一个首席数码官系咪就系由个do卡变人面识别入去去推动呢件事？就希望咧collect到个客嘅data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟噶。会你头先描述嗰样嘢咧，系我哋成个digital。 Transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢啦。Digitization就系由纸仔变成数字，系呢个系第一步。第二步咧，我哋叫做digitalisation咧。譬如话你而家有social media啦，你成个社会大家连阿妈啊或者阿婆啊都会识得去用个QR code scan嘢，咁呢个系个digitization。但系transformation咧就系究竟你依间公司。 点样做生意先？嗯，哦，其实系个 business model 要改变，系要用 digital 嘅方法去做生意。即系做咗呢啲嘅行为之后，会产生到个商业价值咧，有咗 ROI 咧，呢个就系你所做紧嘢。系咦，转头翻嚟咧，我哋就会请 Frida 公开究竟做咗呢啲嘢之后，点样产生商业价值？佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
- **deepseek_asr_full** (deepseek-asr (/v1/tools/asr), `deepseek_http_full`):

  > 其实可以令到佢哋做得更好更快，同埋个客又能够用 AI competitor 又能够用 AI，咁我哋点解仲要收你钱？我哋有咩价值咧？咁其实我哋嘅价值就喺我哋每一个员工嘅脑里面，点样喺个流程里面去将我哋叫 tacit knowledge 呢啲 in your head 嘅 knowledge 去留低。咁 distill 咗佢哋啲 knowledge 喺度。呢个而家我觉得系大部分嘅公司仲未 break through 到。嗯，Frida 嘅分享咧令到我谂嗱，如果有一间公司去请 Frida 啦，就系依一个首席数码官啦。佢令我谂起咧，我间 gym room 我去过唔同年代嘅 gym，初初咧就系你手写可能要入去啦，跟住就进化到 do 卡啦，最近咧系人面识别嘅。嗯，咁如果一个首席数码官系咪就系由个 do 卡变人面识别入去去推动呢件事？就希望咧 collect 到个客嘅 data，即系首席数码官就系当中嘅推动呢个改变嘅人嚟啊！你头先描述嗰样嘢咧，系我哋成个 digital transformation嘅一个部分，佢可能系一个表面俾人接触到嘅部分。我应该讲三样嘢咧。digitalize就系由纸仔变成数字，系呢个系第一步。第二步咧，我哋叫做digitalization咧。譬如话你而家有social media啦，你成个社会大家连阿妈啊或者阿婆啊都会识得去用个QR code scan嘢咁呢个系个digitalization，但系transformation咧就系究竟你依间公司点样做生意先嗯？哦，其实系个business model要改变，系要用digital嘅方法去做生意。即系做咗呢啲嘅行为之后，会产生到个商业价值咧，有咗ROI咧，呢个就系你所做紧嘢。系咦？转头翻嚟咧，我哋就会请Frida公开究竟做咗呢啲嘢之后点样产生商业价值，佢嘅成功案例系点咧？转头翻嚟继续职场发挥。
- **deepseek_flash_correction** (deepseek-flash, `flash_text_correction_on_local_sensevoice_streaming`):

  > 其實可以令到佢哋做得更好、更快，同埋賣個客又能夠用 AI competitor，或者又能夠用 AI，咁我哋點解仲要收你錢？我哋有咩價值咧？咁其實我哋嘅價值就喺我哋每一個員工嘅腦裏面，點樣喺咁樣喺個流程裏面去將我哋叫 test asset knowledge on 呢啲 in your head 嘅 knowledge 嘅 knowledge，我喺要留低，咁丟咗佢哋啲 knowledge 喺度，呢個而家我覺得係大部分嘅公司仲未 break frood d 嗯 FIDA 嘅分向咧，令到我諗，嗱，如果有一間公司去請 FOREDA 啦，就係咦，以一個首席數碼官啦，佢令我諗起咧我間 GREAM ROOM，我去過唔同年代 GYM，初初咧就係你手勢可能要入去啦，跟住就進化到嘟卡啦，最近呢係間呢係人面識別嘅，嗯，咁如果一個首席數碼官係咪就係由個嘟卡變人面識別入去，去推動呢件事，就希望呢咧 collect 到個客嘅 data，即首席數碼官就係話觀就係當中嘅推動呢個改變嘅樣嘢啊。你頭先描述樣嘢呢係我哋成個 digital transformation 嘅人嘅一個部分，佢可能係一個表面俾人接觸到部分，我應該講三樣嘢啦，D 住台式就係由紙仔變成數詞，係呢個係第一步；第二步咧我哋叫做你絕 DIITAL LICEATION 咧，譬如話你而家又 social media 啦，你成個社會誒會大家連阿媽啊或者啊阿婆啊都會識得去用個 QR CO SCAN 嘅，咁呢個係個 digitization eation，但係 transformation 咧就係究竟你間、你呢間公司點樣做生意先，嗯，嗯哦其實係個 business modl model 要改變，係要用 digital 嘅住圖嘅方法去做生意，即係做咗呢啲、做呢啲嘅行為之後會產生到個商業價值咧，R 個 R O I 咧，呢個就係你所做緊嘅嘢係、係咦，轉頭翻嚟咧我哋就會請 FRIDA 公開究竟做咗呢啲嘢之後點樣產生商業價值，佢嘅成功案例係點呢？啦，轉頭翻嚟繼續職場發揮。

#### talkonly_120s

- **local_sensevoice_streaming** (sensevoice-small-yue-int8-2025-09-09, `streaming_replay_1x_app_loop`):

  > 咩可能都有啲道理又去翻去 去諗下咁又有自己嘅 呢嘅有自己嘅判斷咯咁佢 唔唔需要因為呢個系嚟自某一 其至某一個人咧要掰曬佢嘢嘅咁可能裏邊有啲狼 裏面有啲邏輯系啱有啲邏輯你都覺得唔 啊 呢個冇問題噶咁同埋我諗 我諗誒每一件事咧 是咧其實每一個人睇嘅角度咧 做呢分享咧繫有益處嘅 去 因為一定唔同啊冇人會諗嘢一模一樣所以雖然你 最後可能你的決定都系一樣嘅 但系你原來個思路系咁樣唔同 嘅 誒我諗我做網台都希望系即系多啲呢啲啊 呢呢啲嘢發揮出嚟因為如果你話主流咧其實 頭咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛 但系原來其實每一個既定嘅決定後 邊嘅嘅諗法會有唔 同嘅咁呢個系需要時間嘅 嘅嗯 但需要有人肯 即系撩出嚟講嘅 即系你冇冇話當話題先啦即系起碼 最起碼你誒一個 STARTRTING POINT 去 按去睇件事嗯即繫有件事先至得睇噶嘛 咁同埋你我又我如果阿希望有個 CASE 咧我就唔我我求誒 誒誒節目開場啊方長問我我都話我就唔 能夠 COMMENT 佢關係啲嘢因為 其實佢嘅資料我我唔我唔覺得 多到我可以多嘴啊 不過咧我喺度想講就係 佢已經證明咗一樣嘢就係如果你有個 報過誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會 個社會架構底下咧你結婚生仔 可能系作為對譬如誒親人嘅一啲 交代或者你要 可能你甚至乎系掩飾身份咁就 家庭而家而家出現咗一個矛 盾啦咁但系咧如果我哋輪轉要有個開 一個開放呢個社會 即系大家對呢啲嘢唔系咁緊張冇咁多 再系冇咁多偏見或者唔會俾人指手 指手畫腳系誒好似 俾 WE 咁講點該標籤一啲
- **local_sensevoice** (sensevoice-small-yue-int8-2025-09-09, `vad_segmented_offline`):

  > 咩可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人你要掰曬佢嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔 啊 呢個冇問題嘅咁同埋我諗我諗誒每一件事咧其實每一個人睇嘅角度咧分享咧繫有益處嘅 因為一定唔同啊冇人會諗嘢一模一樣所以雖然你最後可能你的決定都系一樣嘅但系你原來個思路系咁樣唔同嘅 誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流呢其實都系不停 COPY 一啲好好既定嘅嘢啫嘛 但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁呢個系需要時間嘅嗯 但需要有人肯 即系撩出嚟講嘅 即系你冇冇話當話題先啦即系起碼你誒一個 STARTRTING POINT 去睇件事嗯即繫有件事先要去睇噶嘛 咁同埋你我又我如果咁阿姨望有個 CASE 咧我就唔我我求誒誒節目開場啊方長問我我都話我就唔 能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得多到我可以多嘴啊不過咧我喺度想講就係 佢已經證明咗一樣嘢就係如果你有個誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會架構底下咧你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要 可能你甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋轉有一個開放啲嘅社會 即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾 R 咁講點該標籤一啲
- **sensevoice_10s** (sensevoice-small-yue-int8-2025-09-09, `fixed_chunk_10s`):

  > 可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人 咁你要掰UY曬個嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔妥嘅誒呢個冇問題噶咁同埋我諗我諗誒 每一件事呢其實每一個人睇嘅角度呢分享呢繫有益處嘅因為一定唔同冇人會諗嘢一模一樣所以雖然你最後啊 可能你的決定都系一樣嘅但系你原來個思路系咁樣唔同嘅誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流 咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁 呢個系需要時間嘅嗯系需要有人肯即系撩出嚟講嘅即系你冇冇話當話題先啦即系起碼你 誒一個 STARTING POINT 去睇件事嗯即繫有件事先有得睇噶嘛系咁同埋你我又我如果阿以望有個 CASE 我就唔 我我求誒誒節目開場啊方長問我我都話我就唔能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得 多到我可以多嘴啊不過呢我喺度想講就係佢已經證明咗一樣嘢就係如果你有個誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會架構底下呢你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要 可能啲甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋轉有一個開放啲嘅社會 即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾歪咁講點該標籤一啲
- **sensevoice_20s** (sensevoice-small-yue-int8-2025-09-09, `fixed_chunk_20s`):

  > 可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人你要掰Y 曬個嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔妥嘅啊呢個冇問題嘅咁同埋我諗我諗誒 每一件事呢其實每一個人睇嘅角度呢分享呢繫有益處嘅因為一定唔同啊冇人會諗嘢一模一樣所以雖然你最後可能你的決定都系一樣嘅但系你原來個思路系咁樣唔同嘅誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流 咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁呢個系需要時間嘅嗯系需要有人肯即系撩出嚟講嘅即系你冇冇話當話題先啦即系起碼你 誒一個 STAING POINT 去睇件事嗯即繫有件事先有得睇噶嘛系咁同埋你我又我如果唔系阿希望有個 CASE 咧我就唔我我求誒誒節目開場啊方長文我我都話我就唔能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得 多到我可以多嘴啊不過呢我喺度想講就係佢已經證明咗一樣嘢就係如果你有個誒另外一個性取向你可能都逼於無奈喺呢個而家嘅社會架構底下呢你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要 可能啲甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋玩轉有一個開放啲嘅社會即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾 R咁講誒標籤一啲
- **sensevoice_30s** (sensevoice-small-yue-int8-2025-09-09, `fixed_chunk_30s`):

  > 可能都有啲道理又去翻去去諗下咁又有自己嘅有自己嘅判斷咯咁佢唔唔需要因為呢個系嚟自某一個人你要掰Y 曬個嘢嘅咁可能裏邊有啲邏輯系啱有啲邏輯你都覺得唔妥嘅啊呢個冇問題嘅咁同埋我諗我諗誒每一件事呢其實每一個人睇嘅角度呢分享呢繫有益處嘅因為一定同冇人會諗嘢一模一樣所以雖然你最後啊 可能你啲決定都系一樣嘅但系你原來個思路系咁樣唔同嘅誒我諗我做網台都希望系即系多啲呢啲嘢發揮出嚟因為如果你話主流咧其實都系不停 COPY 一啲好好既定嘅嘢啫嘛但系原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅咁呢個系需要時間嘅嗯系需要有人肯即系撩出嚟講嘅即系你冇冇話當話題先啦即系起碼你 誒一個 STARTING POINT 去睇件事嗯即繫有件事先至得睇噶嘛系咁同埋我我如果因阿以望有個 CASE 咧我就唔我我求誒誒節目開場啊方長文我我都話我就唔能夠 COMMENT 佢關係啲嘢因為其實佢嘅資料我我唔我唔覺得多到我可以多嘴啊不過咧我喺度想講就係佢已經證明咗一樣嘢就係如果你有個誒另外一個取性取向 你可能都逼於無奈喺呢個而家嘅社會架構底下呢你結婚生仔可能系作為對譬如誒親人嘅一啲交代或者你要可能你甚至乎系掩飾身份咁就家庭而家而家出現咗一個矛盾啦咁但系咧如果我哋玩轉有一個開放啲嘅社會即系大家對呢啲嘢唔系咁緊張冇咁多偏見或者唔會俾人指手指手畫腳系誒好似俾彎咁講誒標籤一啲
- **deepseek_asr_5s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk5s`):

  > 嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅。 有自己嘅判斷咯，咁佢唔唔需要因為呢個係嚟自某一個。 咁你要掰晒佢嘢嘅，咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅。系啊。 诶，呢个冇问题噶。咁同埋，我谂我谂诶。 每一件事咧，其实每一个人睇嘅角度咧，分享咧。 系有益处嘅，因为一定唔同啊！冇人会谂嘢一模一样，虽虽然你最后。 可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。 誒，我諗我做網台都希望係即係多啲呢啲嘢發揮出嚟，因為如果你話主流。 咧其实都系不停copy1啲好好既定嘅嘢啫嘛，但系原来。 其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁。 呢个系需要时间嘅，系需要有人肯即系料出嚟。 讲嘅，即系你冇冇话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。 系咯，同埋你我我如果咁咪阿姨望有嗰个case咧，我就唔。 我我求诶诶节目开场啊，方卓文我我都话我就唔能够。 comment佢關係嗰啲嘢，因為其實佢嘅資料我我唔多，我唔覺得。 多到我可以多嘴啊！不过咧，我喺度想讲就系佢已经。 證明咗一樣嘢，就係如果你有個誒另外一個性取向。 你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生。 可能系作为对譬如诶亲人嘅一啲交代，或者你要。 可能啲甚至乎系掩饰身份，咁就家庭角色岗位而家出现就系一个。 矛盾啦，咁但系咧，如果我哋玩转住一个开放啲嘅社会。 即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人。 指手指手画脚，系诶，好似俾蛙卵咁讲。诶，标签啊！
- **deepseek_asr_10s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk10s`):

  > 嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个。 咁你要掰晒佢嘢嘅，咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅。诶，呢个冇问题噶。咁同埋我谂，我谂诶。 每一件事咧，其实每一个人睇嘅角度咧，分享咧系有益处嘅，因为一定唔同啊！冇人会谂嘢一模一样，虽虽然你最后。 可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流。 咧其实都系不停copy1啲好好既定嘅嘢啫嘛，但系原来其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅咁。 呢个系需要时间嘅，系需要有人肯即系聊出嚟讲嘅，即系你冇唔好话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有个case咧，我就唔。 我我求诶诶节目开场啊，方卓文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔多，我唔觉得。 多到我可以多嘴啊！不过咧，我呢度想讲就系佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向。 你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔，可能系作为对譬如诶亲人嘅一啲交代，或者你要。 可能啲甚至乎系掩饰身份，咁就家庭角色岗位而家出现就一个矛盾啦。咁但系咧，如果我哋攞翻转做一个开放啲嘅社会。 即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人指手指手画脚。系诶，好似俾话捻咁讲诶标签啊！
- **deepseek_asr_20s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk20s`):

  > 嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个人你要掰晒佢嘢嘅。咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅啊？呢个冇问题噶。咁同埋我谂我谂诶。 每一件事咧，其实每一个人睇嘅角度呢分享咧系有益处嘅，因为一定唔同嘅，冇人会谂嘢一模一样。虽虽然你最后可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流。 咧其实都系不停copy1啲好好既定嘅嘢啫嘛，但系原来其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁呢个系需要时间嘅，系需要有人肯即系聊出嚟讲嘅，即系你冇冇话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有个case咧，我就唔我我求诶诶节目开场啊方卓文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔我唔觉得。 多到我可以多嘴啊！不过咧，我呢度想讲就系佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向，你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔可能系作为对譬如诶亲人嘅一啲交代，或者你要。 可能啲甚至乎系掩饰身份，咁就家庭角色岗位而家出现就一个矛盾啦。咁但系咧，如果我哋攞翻转，如果一个开放啲嘅社会，即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人指手指手画脚，系诶好似俾蛙卵咁讲诶标签啊！
- **deepseek_asr_30s** (deepseek-asr (/v1/tools/asr), `deepseek_http_chunk30s`):

  > 嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个人，你要掰晒佢嘢嘅。咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅啊？呢个冇问题噶。咁同埋我谂我谂诶，每一件事咧，其实每一个人睇嘅角度咧分享咧系有益处嘅，因为一定唔同啊！冇人会谂嘢一模一样。虽虽然你最后。 可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流咧，其实都系不停copy1啲好好既定嘅嘢啫嘛。但系原来其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁呢个系需要时间嘅，系需要有人肯即系聊出嚟讲嘅，即系你冇冇话当话题先啦，即系起码你。 诶，一个starting point去睇件事，嗯，即系有件事先有得睇噶嘛。咁同埋你，我我如果唔系啊，以往有个case咧，我就唔我我求诶诶节目开场啊，方长文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔我唔觉得多到我可以多嘴啊。不过咧，我喺度想讲就系，佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向。 你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔，可能系作为对譬如诶亲人嘅一啲交代，或者你要可能啲甚至乎系掩饰身份咁就家庭角色岗位。而家出现就一个矛盾啦。咁但系咧，如果我哋玩转住一个开放啲嘅社会，即系大家对呢啲嘢唔系咁紧张，冇咁多偏见或者唔会俾人指手指手画脚。系诶好似俾弯捻咁讲。诶标签啊！
- **deepseek_asr_full** (deepseek-asr (/v1/tools/asr), `deepseek_http_full`):

  > 嘅嘢可能都有啲道理，又去翻去去谂下咁，又有自己嘅有自己嘅判断咯。咁佢唔唔需要因为呢个系嚟自某一个人你要掰晒佢嘢嘅。咁可能里边有啲逻辑系啱，有啲逻辑你都觉得唔妥嘅啊？呢个冇问题噶。咁同埋我谂，我谂诶每一件事咧，其实每一个人睇嘅角度咧分享咧系有益处嘅，因为一定唔同嘅，冇人会谂嘢一模一样。虽虽然你最后可能你啲决定都系一样嘅，但系你原来个思路系咁样唔同嘅。诶，我谂我做网台都希望系即系多啲呢啲嘢发挥出嚟，因为如果你话主流咧，其实即系不停copy1啲好好既定嘅嘢啫嘛。但系原来。其实每一个既定嘅决定后边嘅嘅谂法会有唔同嘅，咁呢个系需要时间嘅。嗯，系需要有人肯即系聊出嚟讲嘅。嗯，即系你冇冇话当话题先啦，即系起码你诶一个starting point去睇件事。嗯，即系有件事先有得睇噶嘛。系咯，同埋你我我如果咁咪阿依望有个case，我就唔我我求诶诶节目开场啊方卓文我我都话我就唔能够comment佢关系嗰啲嘢，因为其实佢嘅资料我我唔多，我唔觉得多到我可以多嘴啊。不过咧我喺度想讲就系佢已经证明咗一样嘢，就系如果你有个诶另外一个性取向。你可能都迫于无奈喺呢个而家嘅社会架构底下咧，你结婚生仔可能系作为对譬如诶亲人嘅一啲交代，或者你要可能啲甚至乎系掩饰身份咁就家庭角色岗位。而家出现就一个矛盾啦。咁但系咧，如果我调玩转住一个开放啲嘅社会，即系大家对呢啲嘢唔系咁紧张，冇咁多偏见，或者唔会俾人指手指手画脚。系诶好似俾弯捻咁讲。诶标签一啲。
- **deepseek_flash_correction** (deepseek-flash, `flash_text_correction_on_local_sensevoice_streaming`):

  > 咩可能都有啲道理，又去翻去、去諗下，咁又有自己嘅……呢嘅有自己嘅判斷咯。咁佢唔唔需要因為呢個係嚟自某一，甚至某一個人咧，要掰曬佢嘢嘅，咁可能裏邊有啲狼，裏面有啲邏輯係啱，有啲邏輯你都覺得唔……啊，呢個冇問題噶。咁同埋我諗，我諗誒，每一件事咧，是咧，其實每一個人睇嘅角度咧，做呢分享咧，係有益處嘅，去，因為一定唔同啊，冇人會諗嘢一模一樣。所以雖然你最後可能你嘅決定都係一樣嘅，但係你原來個思路係咁樣唔同嘅。誒，我諗我做網台都希望係即係多啲呢啲啊，呢呢啲嘢發揮出嚟，因為如果你話主流咧，其實頭咧其實都係不停 COPY 一啲好好既定嘅嘢啫嘛，但係原來其實每一個既定嘅決定後邊嘅嘅諗法會有唔同嘅，咁呢個係需要時間嘅，嘅嗯，但需要有人肯，即係撩出嚟講嘅，即係你冇冇話當話題先啦，即係起碼，最起碼你誒一個 STARTING POINT 去，按去睇件事嗯，即係有件事先至得睇噶嘛。咁同埋你我又我如果阿希望有個 CASE 咧，我就唔我我求誒，誒誒節目開場啊方長問我，我都話我就唔能夠 COMMENT 佢關係啲嘢，因為其實佢嘅資料我我唔我唔覺得多到我可以多嘴啊。不過咧我喺度想講就係，佢已經證明咗一樣嘢就係如果你有個報過誒另外一個取性取向，你可能都逼於無奈喺呢個而家嘅社會，個社會架構底下咧你結婚生仔，可能係作為對譬如誒親人嘅一啲交代，或者你要，可能你甚至乎係掩飾身份咁就家庭。而家而家出現咗一個矛盾啦，咁但係咧如果我哋輪轉要有個開，一個開放呢個社會，即係大家對呢啲嘢唔係咁緊張，冇咁多，再係冇咁多偏見，或者唔會俾人指手，指手畫腳，係誒好似俾 WE 咁講點該標籤一啲


## 8. Credentials needed to run cloud benchmarks & expected cost

API keys are read only from environment variables or the git-ignored local file `tools/asr-benchmark/.env` (chmod 600); they are never written into source, results, logs or this report. Cloud adapters refuse to run when required env vars are missing (`bench.py run`/`suite` make no network request and exit with code 4). The DeepSeek benchmark suite enforces a CNY 1.00 budget cap (`DEEPSEEK_BUDGET_CNY`, overridable with `--max-cny`) before and during execution.

Credentials currently detected: **deepseek_asr, deepseek_flash_correction**. Providers not yet tested still need the env vars below.

| Provider | Signup / console | Env vars | Model to test | Free quota | Est. cost for 2×120 s clips (benchmark) |
| --- | --- | --- | --- | --- | --- |
| **DeepSeek (primary test this round)** | https://platform.deepseek.com/ | `DEEPSEEK_API_KEY` (optional `DEEPSEEK_BASE_URL`, `DEEPSEEK_FLASH_MODEL`, `DEEPSEEK_BUDGET_CNY`) | ASR `POST /v1/tools/asr`; correction `deepseek-flash` | ASR: none; Flash: none | ASR: 2 clips × 5 modes × 120 s = 20 min audio ≈ **CNY 0.13** at promo 0.39/h (CNY 0.26 list); Flash correction: ~CNY 0.002–0.01 per clip at idle/peak token prices; total well under the CNY 1.00 cap |
| Alibaba Model Studio (Singapore/International or Beijing) | https://modelstudio.console.alibabacloud.com/ (Beijing: https://bailian.console.aliyun.com/) | `DASHSCOPE_API_KEY`, plus `DASHSCOPE_WORKSPACE_ID` and optional `DASHSCOPE_REGION` (default `ap-southeast-1`) for streaming WebSocket models; optional `DASHSCOPE_BASE_URL` for HTTP | `qwen-audio-3.1-asr-flash`, `qwen-audio-3.1-asr-flash-streaming`, `qwen3-asr-flash-realtime`, `fun-asr-realtime` | `qwen-audio-3.1-asr-flash` & `-streaming`: 1M tokens (Singapore, 90 days). `qwen3-asr-flash-realtime` & `fun-asr-realtime`: Beijing 10 h (36,000 s) free; Singapore pricing page lists no free quota (verify in console). | Within free quota for most tests. If exhausted: `qwen-audio-3.1-asr-flash` ~$0.01–0.05 per 20 min; `-streaming` ~$0.03–0.15 per 20 min; `qwen3`/`fun` ~$0.06–0.11 per 20 min (Singapore), half in Beijing |
| Google Gemini Developer API | https://aistudio.google.com/apikey | `GEMINI_API_KEY`, optional `GEMINI_MODEL` | `gemini-3.8-flash` / `gemini-3.5-flash-lite` | Free tier available (rate limits shown in AI Studio; free inputs may train Google models) | $0 on free tier; paid estimate ~$0.05–0.2 for 20 min audio |
| Microsoft Azure Speech | https://portal.azure.com (Speech resource) | `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Real-time STT `zh-HK` | F0: 5 audio h/month real-time | $0 within F0; S0 $1/h (~$0.33 for 20 min) |
| Tencent Cloud ASR | https://console.cloud.tencent.com/asr | `TENCENT_APP_ID`, `TENCENT_SECRET_ID`, `TENCENT_SECRET_KEY` | `16k_yue`, `16k_zh_en`, `16k_zh_en_2.0` | 5 audio h/month real-time (classic); 大模型2.0 no free quota | ~¥1.1 (~$0.15) for 20 min classic; plus separate big-model price |
| OpenAI | https://platform.openai.com | `OPENAI_API_KEY` | `gpt-transcribe` | None | ~$0.09 for 20 min |
| Groq | https://console.groq.com | `GROQ_API_KEY` | `whisper-large-v3-turbo`, `whisper-large-v3` | Free tier exists (25 MB file limit, rate limits in console) | ~$0.013–0.04 for 20 min; probably $0 on free tier |

## 9. Recommendation status

**Final recommendation is pending human-verified reference transcripts.** Per the task rules, no provider is declared better without a manually verified reference; the side-by-side transcripts and descriptive metrics in §7 are the evidence to review. DeepSeek ASR + Flash correction were the first cloud experiments actually executed (see §7); the Qwen/Gemini/Azure items below remain to be tested once credentials are supplied.

1. **`deepseek_asr` (5/10/20/30 s chunks + full 120 s)** and **`deepseek_flash_correction`** — official DeepSeek ASR at CNY 0.39/audio-hour (promo) and V4.1 Flash (`deepseek-flash`) conservative text correction; already run in this round. Evaluate trade-off: non-streaming API means caption latency ≥ chunk length + request time; full-file mode means ≥ 120 s + request time unless a client-side audio buffer + delayed playback is introduced.
2. **`qwen-audio-3.1-asr-flash` / `-streaming`** — purpose-built for Cantonese+English, context/hotwords, `keep_dialect=true`, strong official claims; test both streaming and 5-min non-streaming. Requires Alibaba Model Studio key.
3. **`gemini-3.8-flash` / `gemini-3.5-flash-lite`** — prompt-driven multimodal transcription with full custom instruction + previous transcript context; free tier makes it the cheapest experiment; requires client-side 15–30 s delay if used live. Requires AI Studio key.
4. **`qwen3-asr-flash-realtime`** and **`fun-asr-realtime`** — cheap streaming alternatives (10 h free Beijing quota; streaming adapters implemented and waiting for a key/workspace); verify whether output preserves Cantonese colloquial characters and Traditional script.
5. **Azure Speech `zh-HK`** — mature traditional-Cantonese ASR, 5 h/month free, true streaming; no LLM prompt but strong domain locale support.
6. **Tencent Cloud `16k_yue` / `16k_zh_en`** — 5 h/month free classic realtime, weak HK-specific context/prompt; worth testing for cost.
7. **Groq Whisper / OpenAI gpt-transcribe** — ultra-cheap sanity baselines; likely weaker on HK Cantonese code-switch but useful as cost/quality anchors.

**Local SenseVoice baseline comparison**: the offline VAD baseline, the 2.2–3.3 s app-loop replay, and 10/20/30 s fixed-window variants are all in §7. If no cloud model clearly beats the local baseline on manually verified CER/WER and Cantonese retention, keep the existing offline engine; if SenseVoice + Flash correction is sufficient, prefer that low-cost hybrid; if DeepSeek ASR 10–20 s chunks are clearly better, research a client-side audio buffer for delayed playback/sync. All three choices are deferred until the reference transcript is human-verified.

## 10. DeepSeek round — preliminary observations (descriptive; pending human verification)

These notes describe the 2026-12-19 captured clips and API responses. They are **not accuracy measurements**: no human-verified reference transcript exists yet, so no CER/WER/accuracy percentage is claimed. Once `references/<clip>.json` is filled and marked `verified: true`, re-run `bench.py report` to add CER/WER for every row.

### 10.1 DeepSeek ASR — latency, chunking and cost (measured)

| Chunking | Requests (2 clips) | Request latency min / median / max (s) | End-to-end caption delay per chunk (s, min–max) | Billed audio | Promo cost (CNY) |
| --- | --- | --- | --- | --- | --- |
| `deepseek_asr_5s` | 48 | 1.62 / 1.84 / 7.13 | 6.62–12.13 | 240 s | 0.0260 |
| `deepseek_asr_10s` | 24 | 1.95 / 2.26 / 3.46 | 11.95–13.46 | 240 s | 0.0260 |
| `deepseek_asr_20s` | 12 | 2.66 / 3.07 / 3.36 | 22.66–23.36 | 240 s | 0.0260 |
| `deepseek_asr_30s` | 8 | 3.52 / 4.01 / 4.14 | 33.52–34.14 | 240 s | 0.0260 |
| `deepseek_asr_full` | 2 | 5.34 / 6.63 / 6.63 | 125.34–126.63 | 240 s | 0.0260 |

- All DeepSeek ASR calls completed without error: **94 HTTP requests** across 10 provider/clip runs, **1200 billed seconds** total, **CNY 0.1300 at promo 0.39/h** (CNY 0.2600 at list 0.78/h). Every 120 s clip is billed as 120 s regardless of chunk size; the 5 chunking modes repeat the same audio 5 times, hence the 5× test spend.
- Request time grows with chunk length (roughly 1.8–1.9 s at 5 s, 2.3–2.4 s at 10 s, ~3.1 s at 20 s, ~4.0–4.1 s at 30 s, 5.3–6.6 s for the full 120 s file). Because the API is non-streaming, every chunk adds its own length to the caption delay: a 5 s chunk appears at ~6.8 s, a 10 s chunk at ~12.3 s, a 20 s chunk at ~23 s, a 30 s chunk at ~34 s, and the full file only at ~125–127 s. (One 5 s talkonly request spiked to 7.13 s → 12.13 s caption delay.)
- The 120.0 s full-file request was accepted (API limit is 120 s / 8 MiB). Shorter 5–10 s chunks introduce boundary effects: cuts land inside words or phrases, producing split text such as `價？ 值咧` and extra punctuation at window edges.

**Qualitative transcript observations (not CER/WER):**

- **Script mixing:** DeepSeek ASR often returns Simplified Chinese for ordinary words mixed with Traditional Cantonese characters (e.g. `其实…价值…脑里面…点样` together with `佢哋…嘅…喺…咁`). A uniform OpenCC `s2hk` pass is required before comparing with SenseVoice output; after that pass text is Hong Kong Traditional (note: OpenCC's phrase rules render some `系` as `繫`, e.g. `咁呢個繫個digitization`, across all models).
- **English / proper nouns:** DeepSeek recovers many terms that SenseVoice garbles. In RTHK 1: `tacit knowledge` (SenseVoice: `TEST ASET KNOWLEDGE` / `TESET KNOWLEDGE`), `break through` (SenseVoice: `BREAK FROUD`), `AI competitor` (SenseVoice: `COMPETITOR`, usually fine), `gym room` (SenseVoice: `GRYAM ROOM`), `distill` (absent in SenseVoice), `starting point` (SenseVoice: `STARTRTING POINT`), `digitalization` / `digital transformation` (SenseVoice: `DIITAL LICEATION` / `DIGITAL LIZATION`), `QR code scan` (SenseVoice: `Q R CO SCAN`), `Frida` (SenseVoice: `FOIDA` / `FOREDA`). In Talkonly: `case`, `comment`, `copy`, `starting point`, `social media`.
- **Cantonese fidelity:** DeepSeek keeps colloquial particles and wording (`佢哋、嘅、咗、喺、唔、啲、嗰、咁、咧、㗎/噶、咯、誒`) and adds punctuation; it does **not** translate the speech into Mandarin or formal written Chinese. Repeated disfluencies from the speech (`唔唔`, `雖雖然`, `嘅嘅`) appear in all systems, so they are likely genuine stutters rather than ASR duplication.
- **DeepSeek errors / hallucinations to check by ear:** 20 s RTHK 1 wrote `tested knowledge` where 30 s / full wrote `tacit knowledge`; Talkonly wrote `copy1啲` (digit `1` instead of `一`); `手洗/手寫` where SenseVoice has `手勢`; `do 卡` where SenseVoice has `嘟卡`; the 5 s RTHK 1 transcript ends with `嗚嗚嗚嗚。`, a suspicious tail likely from noise/silence — flag as possible hallucination. Chunk boundaries cut words: 5 s → `我哋有咩價？ 值咧`, `個流。 途程裡面`, `我喺度留。 就distill`; 10 s → `我哋有咩價？ 值咧`, `我去留。 就distilled`.
- **Chunk-size sensitivity:** 30 s and full-file runs are the most coherent with consistent English terms and punctuation; 10 s is close; 20 s is mostly good but missed `tacit` once; 5 s fragments sentences and produced the trailing `嗚嗚嗚嗚`. For live captions the practical sweet spot is likely 10–20 s pending verified accuracy, while full-file mode is only usable with a client-side receive buffer + delayed playback (RTHK HLS exposes only a 30 s playlist window; Talkonly is a continuous Icecast MP3 with no server DVR).

### 10.2 SenseVoice + DeepSeek V4.1 Flash text correction (measured)

| Clip | Base (SenseVoice app-loop) chars | Corrected chars | Request (s) | Prompt + completion tokens | Cost idle / peak (CNY) |
| --- | --- | --- | --- | --- | --- |
| rthk1_120s | 844 | 855 | 3.314 | 781 + 590 | 0.003141 / 0.006282 |
| talkonly_120s | 661 | 674 | 3.238 | 755 + 591 | 0.003119 / 0.006238 |

- Flash followed the constraint not to rewrite Cantonese into Mandarin/written Chinese and preserved Cantonese particles; it mainly added punctuation, fixed `系`→`係` in some places, and tidied spacing/English casing. It **cannot repair content that was already wrong in the base transcript**: base errors such as `賣個客` (DeepSeek ASR: `同埋個客`), `test asset knowledge on` (DeepSeek ASR: `tacit knowledge`), `GREAM ROOM` / `FOREDA` / `DIITAL LICEATION` / `D住台式` / `你呢間公司` were carried over unchanged or only lightly respaced. It also left the Talkonly base errors `呢嘅`, `狼` (DeepSeek ASR: `邏輯` context), `去去`, `呢呢啲`. In short: cheap and useful for punctuation/readability, but not a substitute for a more accurate ASR; whether it helps enough on top of SenseVoice requires a verified reference to quantify.

### 10.3 Cost and latency summary vs local baseline

- Local SenseVoice (all variants): **$0 API cost**, on-device compute, RTF of offline decodes ~0.011–0.013; the 2.2–3.3 s app-loop replay delivered first interim captions in ~0.18–0.29 s and finals in ~0.04–0.13 s after speech end/commit.
- DeepSeek ASR: **CNY 0.39 per audio hour** at the current promotional rate (CNY 0.78 list), independent of chunk size; non-streaming only, so caption delay is at least chunk length + ~1.7–4.1 s request time. For a 2-minute clip, one recognition mode costs ~CNY 0.013.
- DeepSeek Flash correction: ~CNY 0.003 per 120 s transcript at idle (weekend/off-peak) list prices, ~3.3 s per full transcript in this test; per-utterance use in production would add one text-LLM round trip to each caption.

**Provisional direction (for the user to judge from the side-by-side text, pending verified reference):** if 10–20 s chunked DeepSeek ASR is confirmed clearly better on HK Cantonese/English than local SenseVoice, the next research step would be a client-side audio buffer with delayed playback for sync (not HLS seek); if the local model at longer context (20–30 s) or local + Flash correction is close enough, prefer the zero-API-cost offline or low-cost hybrid option; do not adopt a cloud provider before manual verification.

## 11. Reproducing

```bash
cd tools/asr-benchmark
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python bench.py providers
.venv/bin/python bench.py inspect            # stream protocol details -> playlists/streams_inspection.json
.venv/bin/python bench.py capture --stream rthk1 --seconds 120
.venv/bin/python bench.py capture --stream talkonly --seconds 120
cp .env.example .env  # fill API keys locally; chmod 600 .env; never commit .env
.venv/bin/python bench.py suite --suite local      # SenseVoice: app-loop replay + 10/20/30 s fixed windows
.venv/bin/python bench.py suite --suite deepseek   # DeepSeek ASR 5/10/20/30 s + full 120 s, then Flash correction (CNY 1 cap)
.venv/bin/python bench.py run --provider local_sensevoice --clip-id rthk1_120s
.venv/bin/python bench.py run --provider qwen_audio_3_1_flash --clip-id rthk1_120s
.venv/bin/python bench.py run --provider qwen_audio_3_1_flash_streaming --clip-id rthk1_120s
.venv/bin/python bench.py run --provider qwen3_asr_flash_realtime --clip-id rthk1_120s
.venv/bin/python bench.py run --provider fun_asr_realtime --clip-id rthk1_120s
.venv/bin/python bench.py run --provider gemini_flash --clip-id rthk1_120s --chunk-seconds 20
.venv/bin/python bench.py report
```

