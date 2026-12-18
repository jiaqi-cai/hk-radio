# Third-party notices

This project's own source code is licensed under the MIT License (see `LICENSE`).
It depends on the following third-party components, data and models. Their
licenses remain with their respective authors.

## Bundled in the repository / APK

| Component | Use | License | Link |
| --- | --- | --- | --- |
| sherpa-onnx | On-device ASR runtime (AAR via JitPack, includes ONNX Runtime) | Apache-2.0 (ONNX Runtime: MIT) | https://github.com/k2-fsa/sherpa-onnx |
| OpenCC dictionaries (`STCharacters.txt`, `STPhrases.txt`, `HKVariants.txt`, `HKVariantsPhrases.txt`) | Simplified to Traditional Chinese (HK) conversion | Apache-2.0 | https://github.com/BYVoid/OpenCC |
| AndroidX / Jetpack Compose / Media3 ExoPlayer / Material Components | UI and playback | Apache-2.0 | https://developer.android.com/jetpack |
| Coil | Image loading | Apache-2.0 | https://github.com/coil-kt/coil |
| Guava | ListenableFuture used by Media3 | Apache-2.0 | https://github.com/google/guava |
| Radio Browser | Station directory API used for Hong Kong stations and worldwide search | Public community service; see site terms | https://www.radio-browser.info/ |

## Downloaded on device at runtime (not included in this repo or APK)

The on-device caption models are **not** redistributed in this repository or in
the release APK. The app downloads them directly from their upstream publishers
the first time the user enables captions, and stores them in the app's private
storage. Upstream licenses:

| Model | Source | License |
| --- | --- | --- |
| SenseVoice-Small (Cantonese fine-tuned, int8 ONNX) `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09` | Converted from `ASLP-lab/WSYue-ASR` (`sensevoice_small_yue`) by k2-fsa/sherpa-onnx; hosted at `csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09` on Hugging Face | WSYue-ASR model card: Apache-2.0; base SenseVoiceSmall: FunASR Model Open Source License v1.1 (FunAudioLLM/SenseVoice) |
| Silero VAD (`silero_vad.onnx`) | https://github.com/snakers4/silero-vad (released by k2-fsa/sherpa-onnx) | MIT |

Please review the upstream model licenses before redistributing the model files
or using them commercially.

## Content

Radio streams, station names, logos and programme audio belong to their
respective broadcasters. This app only links to publicly available stream URLs
and does not host, record or proxy any audio.
