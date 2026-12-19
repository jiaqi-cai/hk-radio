# Reference transcripts (ground truth)

One JSON file per clip: `references/<clip-id>.json`.

```json
{
  "clip_id": "rthk1_120s",
  "verified": true,
  "text": "manual verbatim transcript ...",
  "proper_nouns": ["optional", "manually", "annotated names"],
  "notes": "who verified / date"
}
```

Rules:
- `verified` must be `true` and `text` must come from a **human** listening to the clip.
- Never use an ASR or LLM transcript as ground truth.
- Write Hong Kong Traditional Chinese (or Simplified is normalised to HK Traditional by `metrics.py`), keep colloquial Cantonese and English words verbatim.
- Punctuation and whitespace are ignored for CER/WER, but keep them for human readability.
- Until verified, the benchmark prints and stores side-by-side transcripts only and reports `skipped_reference_not_verified`.

After editing a reference file, run `.venv/bin/python bench.py report` from `tools/asr-benchmark/`. Metrics are recomputed on the fly against the current reference for every stored result, so verified CER/WER appear without re-running (paid) provider calls.
