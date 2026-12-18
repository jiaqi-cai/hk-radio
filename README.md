# HK Radio

A minimal, ad-free, tracker-free Android client for Hong Kong radio, with fully **offline** live captions for Cantonese/English code-switched speech. Built for personal use and shared as a reference project.

## Features

- **Hong Kong stations**: starts with a built-in fallback list of Hong Kong stations and refreshes from the [Radio Browser](https://www.radio-browser.info/) public API (multiple mirror fallback, local cache)
- **Global search**: live search across Radio Browser's worldwide directory (at least 2 characters)
- **Featured / Favorites / Custom streams**: save any station as a favorite, or add your own public stream URL (MP3 / AAC / HLS)
- **Background playback**: Media3 ExoPlayer + MediaSessionService with notification and lock-screen media controls, audio focus handling, and pause on headphone unplug
- **System integration** (single system media surface, no duplicate notifications)
  - One Media3 `MediaSessionService` + media notification drives the system media controls, lock screen, control center media card and ROM media capsules (e.g. Honor MagicOS capsule)
  - Live captions are mirrored into the current item's `MediaMetadata` (seamless same-URI `replaceMediaItem`, no playback interruption), so the media controls / capsule show the current caption line under the station name
  - Custom **Captions** action exposed as a MediaSession custom command, shown in system media controls
  - **Quick Settings tile** ("HK Radio"): shows playback state; tap to play/pause or open the app
  - **Home screen widget** (4×1): shows the current station and state, with play/pause and tap-to-open
- **Sleep timer**: 15 / 30 / 60 / 90 minutes; full-screen captions keep the screen awake
- **Offline live captions** (Cantonese + English mixed speech)
  - Engine: sherpa-onnx + SenseVoice-Small (Cantonese fine-tuned, int8) + Silero VAD
  - Traditional Chinese (Hong Kong) output via OpenCC `s2hk` dictionaries; keeps Cantonese colloquial characters and English words as spoken; no translation to Simplified Chinese
  - Captures PCM directly from the in-app player pipeline (no microphone needed, works with headphones/Bluetooth)
  - Chunked streaming decode (long utterances are split into short chunks with overlap dedup) to keep latency low and bound per-decode cost
  - Full-screen captions: large auto-scrolling transcript, history scroll-back with auto-follow paused while reading history, jump-to-latest button

## Download

- Grab the latest APK from [Releases](../../releases) (`HK-Radio-*-arm64.apk`).
- **arm64-v8a only**, Android 7.0 (API 24) or newer.
- Release APKs are debug-signed for easy sideloading. Use your own release keystore if you plan to distribute through an app store.

## Caption models: why they are not bundled

The caption models total roughly **238 MB** (SenseVoice-Small Cantonese fine-tuned int8 ≈ 226 MB, plus tokens and Silero VAD ≈ 0.6 MB). They are third-party weights under their own licenses, and are too large to be a good fit for a Git repository or APK. Therefore:

- Neither this repository nor the release APK contains any model weights.
- The first time captions are enabled, the app asks for confirmation and downloads the models directly from their upstream publishers into app-private storage (Hugging Face / hf-mirror / GitHub fallback, with resume support).
- Upstream sources:
  - `https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09` (`model.int8.onnx`, `tokens.txt`)
  - `https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx`
- After downloading, captions run fully offline. Audio is never uploaded or stored.

Third-party licenses (SenseVoice / FunASR Model License, WSYue-ASR Apache-2.0, Silero VAD MIT, sherpa-onnx Apache-2.0, OpenCC Apache-2.0, etc.) are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Check the upstream model licenses before redistributing the weights or using them commercially.

## Build

Requirements: JDK 17+ (verified with Android Studio's JBR 21), Android SDK Platform 36, Build-Tools 35+.

```bash
# Put sdk.dir=/path/to/Android/sdk in local.properties
./gradlew assembleDebug
# Output: app/build/outputs/apk/debug/app-debug.apk
```

Main dependencies: Jetpack Compose (BOM 2024.12.01), Media3 1.5.1, Coil 2.7.0, sherpa-onnx `v2.0.4` (JitPack), Guava. Native libs are restricted to `arm64-v8a` via `abiFilters`.

## Project layout

```
app/src/main/
├── java/dev/jiaqi/hkradio/
│   ├── MainActivity.kt        # Compose UI: station list, player sheet, full-screen captions
│   ├── MainViewModel.kt       # State management, MediaController connection
│   ├── PlaybackService.kt     # MediaSessionService + ExoPlayer + notification/captions/system metadata
│   ├── CaptionEngine.kt       # VAD + SenseVoice chunked streaming ASR, model downloader
│   ├── OpenCC.kt              # Simplified -> Traditional Chinese (HK) conversion
│   ├── RadioRepository.kt     # Radio Browser client and local cache
│   ├── RadioTileService.kt    # Quick Settings tile
│   └── RadioWidgetProvider.kt # Home screen widget
├── assets/opencc/             # OpenCC dictionaries (Apache-2.0)
├── assets/seed_stations.json  # Built-in fallback station list
└── res/                       # Theme, icons, widget layout
```

## Known limitations

- Simulated streaming (offline model + VAD/chunking): captions trail speech by roughly 0.4–0.8s; an occasional character may deviate at chunk boundaries during long continuous speech
- Accuracy drops with strong accents, loud background music, or overlapping speakers; captions currently have no punctuation
- arm64-v8a only (to avoid bundling ~40 MB of native libs for other ABIs)
- Streams are provided by broadcasters; some stations may be offline or HTTP-only
- System capsule / lock-screen presentation is controlled by the OS from the standard MediaSession + media notification; some ROMs may collapse or hide the secondary caption line

## Disclaimer

Personal learning project, not affiliated with any broadcaster. Station streams, logos and programme content belong to their respective owners. This app does not host, record or proxy any audio.

## License

[MIT](LICENSE) © 2026 jiaqi-cai
