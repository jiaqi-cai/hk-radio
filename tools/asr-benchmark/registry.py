"""Model/service registry for the HK Radio ASR benchmark.

All prices and quotas were checked against official vendor pages on 2026-12-19
(UTC+8). Prices change frequently (several Gemini models double on 2027-01-01,
Alibaba promotions vary by region/console) - always re-check before spending.
"""

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class ModelSpec:
    id: str
    display_name: str
    vendor: str
    api_model_ids: list[str]
    mode: str                      # streaming | non_streaming | multimodal | segmented | local
    cantonese: str
    regions: str
    streaming: str
    prompt_context: str
    free_tier: str
    price: str
    docs: list[str]
    env_vars: list[str] = field(default_factory=list)
    implemented: bool = False
    notes: str = ""


MODELS: list[ModelSpec] = [
    ModelSpec(
        id="local_sensevoice",
        display_name="SenseVoice-Small (Cantonese fine-tuned INT8) + Silero VAD",
        vendor="Local (sherpa-onnx)",
        api_model_ids=["sensevoice-small-yue-int8 (2025-09-09)"],
        mode="local",
        cantonese="Cantonese fine-tuned on WenetSpeech-Yue (21.8k h); output converted Simplified->HK Traditional via OpenCC s2hk",
        regions="On device (no network)",
        streaming="Simulated streaming: VAD + 2.6-2.8 s chunked decode with 0.5 s overlap",
        prompt_context="No prompt/hotwords; context limited to current chunk",
        free_tier="Free / offline",
        price="$0 API cost; device CPU/battery",
        docs=["https://github.com/k2-fsa/sherpa-onnx",
              "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09"],
        implemented=True,
    ),
    ModelSpec(
        id="deepseek_asr",
        display_name="DeepSeek ASR",
        vendor="DeepSeek",
        api_model_ids=["deepseek-asr (POST https://api.deepseek.com/v1/tools/asr)"],
        mode="non_streaming",
        cantonese="Cantonese (yue) and English natively supported among 22 languages; language auto-detected, no language parameter; no prompt parameter documented.",
        regions="Global DeepSeek API (api.deepseek.com)",
        streaming="HTTP multipart/form-data, field `file`; 16-bit PCM WAV (8/16/22.05/24/32/44.1/48 kHz) or Ogg Opus; <= 120 s and <= 8 MiB per request; upload within 10 min; no streaming ASR (one full-file result per request).",
        prompt_context="None documented: no prompt, no hotwords, no previous-transcript context parameter.",
        free_tier="No free quota listed; uses existing DeepSeek account balance.",
        price="CNY 0.39/hour audio (limited-time 50% off; list CNY 0.78/hour), billed per second with partial seconds rounded up.",
        docs=["https://api-docs.deepseek.com/zh-cn/guides/asr/",
              "https://api-docs.deepseek.com/zh-cn/quick_start/pricing"],
        env_vars=["DEEPSEEK_API_KEY"],
        implemented=True,
        notes="Implemented against the official /v1/tools/asr endpoint (multipart `file`). Tested on 2026-12-19 with 5/10/20/30 s chunks and the full 120 s clip; results in `results/deepseek_asr_*`.",
    ),
    ModelSpec(
        id="deepseek_flash_correction",
        display_name="DeepSeek V4.1 Flash text post-correction (hybrid)",
        vendor="DeepSeek",
        api_model_ids=["deepseek-flash"],
        mode="hybrid",
        cantonese="Text-only LLM correction of SenseVoice output; strict prompt limits edits to obvious homophones/typos/segmentation/punctuation and forbids translating Cantonese into Mandarin/written Chinese or adding content.",
        regions="Global DeepSeek API (api.deepseek.com, OpenAI-compatible Chat Completions)",
        streaming="Not ASR; runs after text exists. Chat Completions with thinking mode disabled; 1M context, 384K max output.",
        prompt_context="System + user prompt with the full base transcript; can be run per utterance or per full transcript.",
        free_tier="No free quota; token-billed from DeepSeek balance.",
        price="CNY per 1M tokens (idle / peak): input cache miss 1 / 2, cache hit 0.02 / 0.04, output 4 / 8. Idle = weekends + weekdays outside 09-12 and 14-18 Beijing time.",
        docs=["https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/",
              "https://api-docs.deepseek.com/zh-cn/quick_start/pricing"],
        env_vars=["DEEPSEEK_API_KEY"],
        implemented=True,
        notes="Implemented with `thinking.type=disabled`, temperature 0. Base transcript = SenseVoice app-loop streaming replay output. Results in `results/deepseek_flash_correction`.",
    ),
    ModelSpec(
        id="qwen_audio_3_1_flash",
        display_name="Qwen-Audio-3.1-ASR-Flash",
        vendor="Alibaba Cloud Model Studio (DashScope)",
        api_model_ids=["qwen-audio-3.1-asr-flash"],
        mode="non_streaming",
        cantonese="Cantonese listed among supported Chinese dialects; default dialect output is standard Mandarin text, set keep_dialect=true to retain Cantonese expressions. Chinese/English code-switching supported.",
        regions="Singapore (International), China (Beijing); separate API keys/endpoints per region",
        streaming="HTTP sync (optional SSE output); audio <= 5 min, <= 2 GB per request",
        prompt_context="Context messages + instant/precompiled hotwords; controllable dialect ASR; native text polishing (can be disabled)",
        free_tier="Official English pricing page (2026-12): 1,000,000 input tokens free quota in Singapore, 90 days from activation/model release. Console/region promotions vary.",
        price="Singapore: $0.15/M input tokens, $0.47/M output tokens. Beijing: $0.113/M input, $0.382/M output.",
        docs=["https://www.alibabacloud.com/help/en/model-studio/qwen-audio-3-1-asr-flash",
              "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
              "https://www.alibabacloud.com/help/en/model-studio/qwen-speech-recognition",
              "https://www.alibabacloud.com/help/en/model-studio/improve-asr-accuracy"],
        env_vars=["DASHSCOPE_API_KEY"],
        implemented=True,
    ),
    ModelSpec(
        id="qwen_audio_3_1_flash_streaming",
        display_name="Qwen-Audio-3.1-ASR-Flash-Streaming",
        vendor="Alibaba Cloud Model Studio (DashScope)",
        api_model_ids=["qwen-audio-3.1-asr-flash-streaming"],
        mode="streaming",
        cantonese="Cantonese listed among supported dialects; keep_dialect parameter controls whether dialect expressions are retained. Chinese/English seamless switching.",
        regions="Singapore (International), China (Beijing)",
        streaming="WebSocket binary audio stream; intermediate and final results; no duration cap",
        prompt_context="Context enhancement + hotwords; partial + final results",
        free_tier="Official English pricing page (2026-12): 1,000,000 tokens free quota in Singapore, 90 days.",
        price="Singapore: $0.93/M input tokens, $0.70/M output tokens. Beijing: $0.848/M input, $0.636/M output.",
        docs=["https://www.alibabacloud.com/help/en/model-studio/qwen-audio-3-1-asr-flash-streaming",
              "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
              "https://www.alibabacloud.com/help/en/model-studio/real-time-speech-recognition-user-guide"],
        env_vars=["DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"],
        implemented=True,
        notes="WebSocket client implemented (run-task + binary PCM16 at 1× real-time + finish-task). Requires a Model Studio workspace ID and region for the wss://{workspace}.{region}.maas.aliyuncs.com endpoint. Send-path is untested until a key is supplied.",
    ),
    ModelSpec(
        id="qwen3_asr_flash_realtime",
        display_name="Qwen3-ASR-Flash-Realtime",
        vendor="Alibaba Cloud Model Studio (DashScope)",
        api_model_ids=["qwen3-asr-flash-realtime", "qwen3-asr-flash-realtime-2026-02-10"],
        mode="streaming",
        cantonese="Multilingual auto language detection; language='yue' explicitly supported; server VAD or manual commit mode; no word/sentence timestamps.",
        regions="Singapore (International), China (Beijing)",
        streaming="WebSocket realtime (PCM/Opus, 16 kHz recommended); free switching; long connections",
        prompt_context="Limited: language hint and VAD parameters; no hotwords/context, no timestamps",
        free_tier="Beijing: 36,000 s (10 h) free quota, 90 days. Singapore: no free quota listed on pricing page.",
        price="Beijing: $0.000047/s (~$0.17/h). Singapore: $0.000090/s (~$0.32/h).",
        docs=["https://www.alibabacloud.com/help/en/model-studio/qwen3-asr-flash-realtime",
              "https://help.aliyun.com/zh/model-studio/qwen-asr-realtime-interaction-process",
              "https://help.aliyun.com/zh/model-studio/realtime-websocket-python-sdk-qwen-asr-realtime"],
        env_vars=["DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"],
        implemented=True,
        notes="WebSocket client implemented (session.update + base64 append + session.finish, server VAD, language=yue by default). Requires workspace ID. Send-path is untested until a key is supplied.",
    ),
    ModelSpec(
        id="fun_asr_realtime",
        display_name="Fun-ASR-Realtime",
        vendor="Alibaba Cloud Model Studio (DashScope)",
        api_model_ids=["fun-asr-realtime", "fun-asr-realtime-2026-02-28"],
        mode="streaming",
        cantonese="Cantonese listed among 16 dialects / 30 languages (2026-07 upgrade); Chinese-English switching; punctuation/ITN fixed on; VAD fixed on.",
        regions="Singapore (International), China (Beijing; snapshot versions Beijing-only)",
        streaming="WebSocket/SDK realtime; PCM/WAV/MP3/Opus etc.; unlimited duration",
        prompt_context="No hotwords per feature table; VAD/ITN/punctuation built in",
        free_tier="Beijing pricing page: 36,000 s (10 h) free quota for fun-asr-realtime, 90 days. Singapore: no free quota listed.",
        price="Beijing: $0.000047/s (~$0.17/h). Singapore: $0.000090/s (~$0.32/h).",
        docs=["https://www.alibabacloud.com/help/en/model-studio/fun-asr-realtime",
              "https://www.alibabacloud.com/help/en/model-studio/model-pricing",
              "https://www.alibabacloud.com/help/en/model-studio/real-time-speech-recognition-user-guide"],
        env_vars=["DASHSCOPE_API_KEY", "DASHSCOPE_WORKSPACE_ID"],
        implemented=True,
        notes="WebSocket client implemented (run-task + binary PCM16 at 1× real-time + finish-task). Requires workspace ID. Send-path is untested until a key is supplied.",
    ),
    ModelSpec(
        id="gemini_flash",
        display_name="Gemini Flash (native audio multimodal)",
        vendor="Google (Gemini Developer API / AI Studio)",
        api_model_ids=["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
        mode="multimodal",
        cantonese="General audio understanding, supports transcription with prompt instructions; Cantonese accuracy must be benchmarked. Prompt can enforce verbatim HK Cantonese / Traditional Chinese.",
        regions="Global Gemini Developer API (AI Studio key)",
        streaming="Not a streaming ASR API: upload/send audio segments (10/20/30 s etc.) per request; max ~9.5 h audio per prompt, inline <= 20 MB",
        prompt_context="Full prompt instructions + previous transcript can be passed at zero extra design cost; thinking tokens billed as output",
        free_tier="Free tier available for Gemini 3.8 Flash / 3.6 Flash / 3.5 Flash-Lite / 3.1 Flash-Lite; inputs/outputs on free tier may be used to improve Google products; exact RPM/TPM/RPD shown only in AI Studio",
        price="Gemini 3.8 Flash Standard paid: $0.75/M input + $3.75/M output through 2026-12-31, then $1.50/M + $7.50/M from 2027-01-01 (intro pricing). Audio tokenised ~32 tokens/s (≈1,920 tokens/min) per audio docs (newer docs note 25 tokens/s for Gemini 4 family).",
        docs=["https://ai.google.dev/gemini-api/docs/pricing",
              "https://ai.google.dev/gemini-api/docs/audio",
              "https://aistudio.google.com/docs/rate-limits"],
        env_vars=["GEMINI_API_KEY"],
        implemented=True,
        notes="REST generateContent implementation; model id configurable via env GEMINI_MODEL.",
    ),
    ModelSpec(
        id="azure_speech_zh_hk",
        display_name="Azure AI Speech - Real-time Speech to Text (zh-HK)",
        vendor="Microsoft Azure",
        api_model_ids=["Speech SDK realtime zh-HK", "Short-audio REST zh-HK"],
        mode="streaming",
        cantonese="zh-HK (Cantonese, Traditional) explicitly supported for real-time transcription, custom speech/phrase lists, post-stream refinement; yue-CN simplified locale also exists.",
        regions="Azure Speech resource region (e.g. eastasia, southeastasia)",
        streaming="Speech SDK continuous streaming (WebSocket); short-audio REST <= 60 s per request for quick benchmarks",
        prompt_context="Phrase list / custom speech; no free-form LLM prompt",
        free_tier="F0 free tier: 5 audio hours/month real-time transcription (shared standard+custom), 1 concurrent request; batch not included in F0.",
        price="S0 pay-as-you-go: $1.00/hour real-time standard transcription, billed per second; custom $1.20/hour.",
        docs=["https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support?tabs=stt",
              "https://azure.microsoft.com/en-us/pricing/details/speech/",
              "https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-speech-to-text-short"],
        env_vars=["AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"],
        implemented=True,
        notes="Implemented via short-audio REST in <= 55 s chunks; use Speech SDK for true streaming in production.",
    ),
    ModelSpec(
        id="tencent_asr",
        display_name="Tencent Cloud ASR - Real-time WebSocket (粤语/中英)",
        vendor="Tencent Cloud",
        api_model_ids=["16k_yue", "16k_zh_en", "16k_zh_en_2.0", "Hy-ASR-3.0-preview"],
        mode="streaming",
        cantonese="Cantonese engines: 16k_yue (Cantonese), 16k_zh_en / 16k_zh_en_2.0 (Mandarin+English+31 dialects incl. Cantonese), Hy-ASR-3.0-preview / Hy-ASR; hotwords & context supported on newer engines.",
        regions="Tencent Cloud ASR (mainland China; cross-border endpoints separate)",
        streaming="WebSocket wss://asr.cloud.tencent.com/asr/v2/<appid>; send 40-200 ms PCM packets at 1:1 real-time rate",
        prompt_context="Hotword lists/context available on partial engines; 16k_yue is classic engine",
        free_tier="Monthly free quota: real-time speech recognition 5 audio hours/month (new-user packages also 5 h); 大模型2.0 engines have no free quota per pricing overview.",
        price="Classic real-time ASR pay-as-you-go ¥3.20/hour (0-299 h/day tier); prepaid 30 h ¥90. Big-model 2.0 family priced separately (no free hours).",
        docs=["https://cloud.tencent.com/document/product/1093/48982",
              "https://cloud.tencent.com/document/product/1093/35686",
              "https://cloud.tencent.com/document/product/1093/35682"],
        env_vars=["TENCENT_APP_ID", "TENCENT_SECRET_ID", "TENCENT_SECRET_KEY"],
        implemented=False,
        notes="WebSocket signing provider pending; registry entry verified from official docs.",
    ),
    ModelSpec(
        id="openai_gpt_transcribe",
        display_name="OpenAI gpt-transcribe / gpt-live-transcribe",
        vendor="OpenAI",
        api_model_ids=["gpt-transcribe", "gpt-live-transcribe", "gpt-realtime-whisper"],
        mode="non_streaming",
        cantonese="gpt-transcribe accepts language codes including yue and zh-hk; accuracy for HK Cantonese/code-switch must be benchmarked.",
        regions="Global OpenAI API",
        streaming="gpt-transcribe file transcription <= 25 MB; gpt-live-transcribe / gpt-realtime-whisper for realtime streaming",
        prompt_context="gpt-transcribe supports language hints; prompt capability limited/varies",
        free_tier="No free audio quota listed on pricing page.",
        price="gpt-transcribe $0.0045/min (~$0.27/h); gpt-live-transcribe & gpt-realtime-whisper $0.017/min (~$1.02/h). Legacy whisper-1 / gpt-4o-transcribe models retire 2027-02-26.",
        docs=["https://developers.openai.com/api/docs/pricing",
              "https://developers.openai.com/api/docs/guides/speech-to-text"],
        env_vars=["OPENAI_API_KEY"],
        implemented=True,
        notes="Implemented against /v1/audio/transcriptions (gpt-transcribe); chunked <= 25 MB for file mode.",
    ),
    ModelSpec(
        id="groq_whisper",
        display_name="Groq Whisper Large v3 / Large v3 Turbo",
        vendor="Groq",
        api_model_ids=["whisper-large-v3-turbo", "whisper-large-v3"],
        mode="non_streaming",
        cantonese="Whisper multilingual; Cantonese supported but no HK-specific tuning; outputs may mix Simplified/Traditional and hallucinate on long audio.",
        regions="Global Groq API",
        streaming="Batch/OpenAI-compatible transcriptions endpoint (no native streaming listed)",
        prompt_context="Optional prompt <= 224 tokens, language hint ISO-639-1; chunking needed for long audio",
        free_tier="Free tier with 25 MB file limit (rate limits per Groq console).",
        price="whisper-large-v3-turbo $0.04/hour; whisper-large-v3 $0.111/hour.",
        docs=["https://console.groq.com/docs/speech-to-text"],
        env_vars=["GROQ_API_KEY"],
        implemented=True,
        notes="Implemented via OpenAI-compatible /audio/transcriptions; very cheap baseline.",
    ),
]


def by_id(model_id: str) -> Optional[ModelSpec]:
    for m in MODELS:
        if m.id == model_id:
            return m
    return None


def as_dicts():
    return [asdict(m) for m in MODELS]
