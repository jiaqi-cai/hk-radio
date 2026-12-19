"""Offline unit tests for the HK Radio ASR benchmark tooling.

Run with:  .venv/bin/python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

import metrics  # noqa: E402
import providers  # noqa: E402
import registry  # noqa: E402
import streams  # noqa: E402


class MetricsTests(unittest.TestCase):
    def test_unverified_reference_is_skipped(self) -> None:
        res = metrics.evaluate({"verified": False, "text": "任何文字"}, "任何文字")
        self.assertEqual(res["status"], "skipped_reference_not_verified")
        self.assertNotIn("cer_cjk", res)

    def test_verified_reference_metrics(self) -> None:
        ref = {
            "verified": True,
            "text": "佢哋今日去咗中環嘅 IFC 開會。",
            "proper_nouns": ["IFC", "中環"],
        }
        hyp = "佢地今日去左中環既 IFC 開會"
        res = metrics.evaluate(ref, hyp)
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["reference_verified"])
        # CJK-only CER: 哋/地, 咗/左, 嘅/既 => 3 substitutions over 11 CJK chars.
        self.assertEqual(res["ref_cjk_chars"], 11)
        self.assertEqual(res["cer_errors"], 3)
        self.assertAlmostEqual(res["cer_cjk"], round(3 / 11, 4))
        # English tokens identical.
        self.assertEqual(res["wer_english"], 0.0)
        self.assertEqual(res["proper_nouns"]["matched"], 2)
        self.assertEqual(res["proper_nouns"]["recall"], 1.0)
        # Three of the four Cantonese markers (哋, 咗, 嘅) are missing/altered.
        self.assertEqual(res["cantonese"]["ref_markers"], 4)
        self.assertLess(res["cantonese"]["retention"], 1.0)

    def test_simplified_output_normalised_to_hk_traditional(self) -> None:
        self.assertEqual(metrics.normalize_text("这个里面"), "這個裏面")

    def test_cantonese_retention_penalises_spurious_markers(self) -> None:
        clean = metrics.cantonese_retention("今日去中環", "今日去中環")
        self.assertIsNone(clean["retention"])
        polluted = metrics.cantonese_retention("佢哋今日去中環", "佢哋嘅咗今日去中環")
        self.assertLess(polluted["retention"], 1.0)


class RegistryTests(unittest.TestCase):
    def test_ids_unique_and_core_models_present(self) -> None:
        ids = [m.id for m in registry.MODELS]
        self.assertEqual(len(ids), len(set(ids)))
        for needed in (
            "local_sensevoice",
            "qwen_audio_3_1_flash",
            "qwen_audio_3_1_flash_streaming",
            "qwen3_asr_flash_realtime",
            "fun_asr_realtime",
            "gemini_flash",
            "azure_speech_zh_hk",
            "tencent_asr",
        ):
            self.assertIsNotNone(registry.by_id(needed), needed)

    def test_provider_registry_entries_are_implemented_or_documented(self) -> None:
        for m in registry.MODELS:
            if m.id == "local_sensevoice":
                self.assertIn(m.id, providers.PROVIDERS)
            elif m.implemented:
                self.assertIn(m.id, providers.PROVIDERS)


class StreamParserTests(unittest.TestCase):
    def test_parse_live_media_playlist(self) -> None:
        text = "\n".join([
            "#EXTM3U",
            "#EXT-X-VERSION:2",
            "#EXT-X-TARGETDURATION:10",
            "#EXT-X-MEDIA-SEQUENCE:123",
            "#EXTINF:10.0,",
            "#EXT-X-PROGRAM-DATE-TIME:2026-12-19T15:30:24.933+0800",
            "seg123.ts",
            "#EXTINF:10.0,",
            "#EXT-X-PROGRAM-DATE-TIME:2026-12-19T15:30:34.933+0800",
            "seg124.ts",
            "#EXTINF:10.0,",
            "seg125.ts",
        ])
        info = streams.parse_m3u8("https://example.test/hls/index.m3u8", text)
        self.assertEqual(info["target_duration"], 10.0)
        self.assertEqual(info["media_sequence"], 123)
        self.assertEqual(info["extinf_count"], 3)
        self.assertFalse(info["endlist"])
        self.assertEqual(info["segments"][0]["duration"], 10.0)
        self.assertEqual(info["program_date_time_first"], "2026-12-19T15:30:24.933+0800")
        self.assertTrue(info["segments"][0]["url"].endswith("seg123.ts"))

    def test_parse_master_playlist_variants(self) -> None:
        text = "\n".join([
            "#EXTM3U",
            "#EXT-X-STREAM-INF:BANDWIDTH=64000",
            "index_64_a.m3u8",
            "#EXT-X-STREAM-INF:BANDWIDTH=128000",
            "index_128_a.m3u8",
        ])
        info = streams.parse_m3u8("https://example.test/radio/master.m3u8", text)
        self.assertTrue(info["is_master"])
        self.assertEqual(len(info["variants"]), 2)
        self.assertEqual(info["variants"][0]["url"], "https://example.test/radio/index_64_a.m3u8")


class ProviderTests(unittest.TestCase):
    def test_cloud_provider_requires_env(self) -> None:
        saved = os.environ.pop("GEMINI_API_KEY", None)
        try:
            with self.assertRaises(RuntimeError) as ctx:
                providers.run_gemini("nonexistent.wav", "clip")
            self.assertIn("GEMINI_API_KEY", str(ctx.exception))
        finally:
            if saved is not None:
                os.environ["GEMINI_API_KEY"] = saved

    def test_result_shape_and_hk_normalisation(self) -> None:
        res = providers._result("p", "m", "c", "mode", "这个测试")
        self.assertEqual(res["normalized_text"], "這個測試")
        self.assertIsNone(res["error"])
        self.assertEqual(res["segments"], [])

    def test_dashscope_ws_url(self) -> None:
        saved = {k: os.environ.pop(k, None) for k in ("DASHSCOPE_WORKSPACE_ID", "DASHSCOPE_REGION")}
        try:
            with self.assertRaises(RuntimeError):
                providers._dashscope_ws_url("inference", "qwen-audio-3.1-asr-flash-streaming")
            os.environ["DASHSCOPE_WORKSPACE_ID"] = "ws-test"
            self.assertEqual(
                providers._dashscope_ws_url("inference", "qwen-audio-3.1-asr-flash-streaming"),
                "wss://ws-test.ap-southeast-1.maas.aliyuncs.com/api-ws/v1/inference",
            )
            self.assertEqual(
                providers._dashscope_ws_url("realtime", "qwen3-asr-flash-realtime"),
                "wss://ws-test.ap-southeast-1.maas.aliyuncs.com/api-ws/v1/realtime?model=qwen3-asr-flash-realtime",
            )
            os.environ["DASHSCOPE_REGION"] = "cn-beijing"
            self.assertIn("ws-test.cn-beijing.", providers._dashscope_ws_url("inference", "fun-asr-realtime"))
        finally:
            for k in ("DASHSCOPE_WORKSPACE_ID", "DASHSCOPE_REGION"):
                os.environ.pop(k, None)
                if saved.get(k) is not None:
                    os.environ[k] = saved[k]


if __name__ == "__main__":
    unittest.main()


class DeepSeekAdapterTests(unittest.TestCase):
    """Offline tests with mocked HTTP so no network/paid calls are made."""

    class _FakeResponse:
        def __init__(self, payload, status=200):
            self._payload = payload
            self.status_code = status
            self.ok = 200 <= status < 300
            self.text = json.dumps(payload, ensure_ascii=False)

        def json(self):
            return self._payload

    def test_deepseek_asr_full_and_chunked_billing(self) -> None:
        import json
        from unittest import mock

        clip = BASE / "captured" / "rthk1_120s.wav"
        if not clip.exists():
            self.skipTest("captured clip not present (git-ignored)")
        saved = os.environ.get("DEEPSEEK_API_KEY")
        os.environ["DEEPSEEK_API_KEY"] = "test-key-not-real"

        def fake_post(url, headers=None, files=None, timeout=None):
            self.assertTrue(url.endswith("/v1/tools/asr"))
            self.assertEqual(headers["Authorization"], "Bearer test-key-not-real")
            self.assertIn("file", files)
            wav = files["file"][1]
            # 120 s full clip ~3.84 MB; 30 s chunk ~0.96 MB
            dur_ms = 120000 if len(wav) > 3_000_000 else 30000
            return self._FakeResponse({"request_id": "req-1", "text": "你哋好", "duration_ms": dur_ms})

        try:
            with mock.patch.object(providers.requests, "post", side_effect=fake_post):
                full = providers.run_deepseek_asr(clip, "rthk1_120s", chunk_seconds=None, provider_id="deepseek_asr_full")
                self.assertIsNone(full["error"])
                self.assertEqual(full["raw_text"], "你哋好")
                self.assertEqual(full["usage"]["billed_seconds"], 120)
                self.assertAlmostEqual(full["usage"]["cost_cny_promo"], round(120 * 0.39 / 3600, 5), places=5)

                chunked = providers.run_deepseek_asr(clip, "rthk1_120s", chunk_seconds=30.0, provider_id="deepseek_asr_30s")
                self.assertIsNone(chunked["error"])
                self.assertEqual(len(chunked["segments"]), 4)
                self.assertEqual(chunked["usage"]["billed_seconds"], 120)
                self.assertEqual(chunked["segments"][0]["request_s"] >= 0, True)
                self.assertIn("end_to_end_latency_s", chunked["segments"][0])

                with mock.patch.object(providers.requests, "post",
                                       return_value=self._FakeResponse({"error": {"message": "bad audio"}}, status=400)):
                    bad = providers.run_deepseek_asr(clip, "rthk1_120s", chunk_seconds=30.0)
                self.assertIn("HTTP 400", bad["error"])
                self.assertEqual(bad["segments"], [])
        finally:
            if saved is None:
                os.environ.pop("DEEPSEEK_API_KEY", None)
            else:
                os.environ["DEEPSEEK_API_KEY"] = saved

    def test_deepseek_flash_correction_payload_and_cost(self) -> None:
        import json
        from unittest import mock

        saved = os.environ.get("DEEPSEEK_API_KEY")
        os.environ["DEEPSEEK_API_KEY"] = "test-key-not-real"
        captured_payload = {}

        def fake_post(url, headers=None, data=None, timeout=None):
            self.assertTrue(url.endswith("/chat/completions"))
            captured_payload.update(json.loads(data))
            return self._FakeResponse({
                "choices": [{"message": {"content": "佢哋今日去咗中環。"}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120,
                          "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 100},
            })

        try:
            with mock.patch.object(providers.requests, "post", side_effect=fake_post):
                res = providers.run_deepseek_flash_correction(
                    "captured/rthk1_120s.wav", "rthk1_120s", base_text="佢地今日去左中環")
            self.assertIsNone(res["error"])
            self.assertEqual(res["raw_text"], "佢哋今日去咗中環。")
            self.assertEqual(captured_payload["model"], "deepseek-flash")
            self.assertEqual(captured_payload["thinking"], {"type": "disabled"})
            self.assertEqual(captured_payload["temperature"], 0.0)
            self.assertIn("不得把粵語口語改寫成普通話", captured_payload["messages"][0]["content"])
            self.assertIn("佢地今日去左中環", captured_payload["messages"][1]["content"])
            # 100 miss tokens * 1 CNY/M + 20 output * 4 CNY/M = 0.00018 CNY idle
            self.assertAlmostEqual(res["usage"]["cost_cny_idle"], 0.00018, places=6)
        finally:
            if saved is None:
                os.environ.pop("DEEPSEEK_API_KEY", None)
            else:
                os.environ["DEEPSEEK_API_KEY"] = saved
