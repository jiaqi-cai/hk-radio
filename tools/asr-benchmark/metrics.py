"""Quality metrics for Cantonese/English code-switched transcripts.

CER and WER are only computed when the reference transcript is marked
``"verified": true``. AI-generated or unverified drafts are never used as
ground truth.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any

try:
    from opencc import OpenCC

    _OPENCC = OpenCC("s2hk")
except Exception:  # pragma: no cover
    _OPENCC = None

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
EN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'’\-]*")
PUNCT_RE = re.compile(r"[\s\u3000，。！？、；：,.!?;:\"“”‘’'（）()\[\]{}<>《》〈〉…—\-_/\\|~`@#$%^&*+=·•]+")

# Cantonese-specific characters/words worth tracking for colloquial retention.
CANTONESE_MARKERS = list("佢哋嘅咗喺唔冇啲嗰咁咩啦喇㗎喎囉嘛嘞吖噉嚟睇吓俾畀嗌啱乜嘢")


def to_hk(text: str) -> str:
    return _OPENCC.convert(text) if (_OPENCC is not None and text) else text


def levenshtein(a: Any, b: Any) -> int:
    a = list(a)
    b = list(b)
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1]


def normalize_text(text: str, *, hk: bool = True) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    if hk:
        text = to_hk(text)
    return text.strip()


def extract_cjk(text: str, *, hk: bool = True) -> str:
    text = normalize_text(text, hk=hk)
    return "".join(CJK_RE.findall(text))


def extract_en_words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text or "").lower()
    return EN_WORD_RE.findall(text)


def extract_cantonese_markers(text: str, *, hk: bool = True) -> str:
    text = normalize_text(text, hk=hk)
    marker_set = set(CANTONESE_MARKERS)
    return "".join(ch for ch in text if ch in marker_set)


def english_token_recall(ref: str, hyp: str) -> dict[str, Any]:
    """Multiset recall of English word tokens from reference in hypothesis."""
    ref_words = extract_en_words(ref)
    hyp_words = extract_en_words(hyp)
    if not ref_words:
        return {"ref_english_tokens": 0, "recall": None}
    ref_c = Counter(ref_words)
    hyp_c = Counter(hyp_words)
    matched = sum(min(c, hyp_c.get(w, 0)) for w, c in ref_c.items())
    return {
        "ref_english_tokens": len(ref_words),
        "matched_english_tokens": matched,
        "recall": round(matched / len(ref_words), 4),
        "ref_tokens": ref_words,
        "hyp_tokens": hyp_words,
    }


def cantonese_retention(ref: str, hyp: str) -> dict[str, Any]:
    ref_m = extract_cantonese_markers(ref)
    hyp_m = extract_cantonese_markers(hyp)
    if not ref_m:
        return {"ref_markers": 0, "retention": None}
    dist = levenshtein(ref_m, hyp_m)
    # Penalise both omissions and spurious added colloquial markers.
    denom = max(len(ref_m), len(hyp_m), 1)
    return {
        "ref_markers": len(ref_m),
        "hyp_markers": len(hyp_m),
        "marker_edit_distance": dist,
        "retention": round(max(0.0, 1.0 - dist / denom), 4),
    }


def proper_noun_recall(proper_nouns: list[str], hyp: str) -> dict[str, Any]:
    if not proper_nouns:
        return {"total": 0, "recall": None}
    hyp_n = normalize_text(hyp, hk=True).replace(" ", "").lower()
    hits = [p for p in proper_nouns if normalize_text(p, hk=True).replace(" ", "").lower() in hyp_n]
    return {"total": len(proper_nouns), "matched": len(hits), "hits": hits,
            "recall": round(len(hits) / len(proper_nouns), 4)}


def evaluate(ref: dict[str, Any], hyp_raw: str) -> dict[str, Any]:
    """Compute quality metrics against a *verified* reference dict."""
    hyp = normalize_text(hyp_raw, hk=True)
    if not ref.get("verified") or not (ref.get("text") or "").strip():
        return {
            "status": "skipped_reference_not_verified",
            "note": "CER/WER require a human-verified reference transcript.",
        }
    ref_text = normalize_text(ref["text"], hk=True)
    ref_cjk = extract_cjk(ref_text, hk=False)
    hyp_cjk = extract_cjk(hyp, hk=False)
    ref_en = extract_en_words(ref_text)
    hyp_en = extract_en_words(hyp)

    cer = round(levenshtein(ref_cjk, hyp_cjk) / len(ref_cjk), 4) if ref_cjk else None
    wer = round(levenshtein(ref_en, hyp_en) / len(ref_en), 4) if ref_en else None
    return {
        "status": "ok",
        "reference_verified": True,
        "cer_cjk": cer,
        "cer_errors": levenshtein(ref_cjk, hyp_cjk) if ref_cjk else None,
        "ref_cjk_chars": len(ref_cjk),
        "wer_english": wer,
        "wer_errors": levenshtein(ref_en, hyp_en) if ref_en else None,
        "ref_english_words": len(ref_en),
        "cantonese": cantonese_retention(ref_text, hyp),
        "english": english_token_recall(ref_text, hyp),
        "proper_nouns": proper_noun_recall(ref.get("proper_nouns") or [], hyp),
        "raw_vs_hk_changed": ref_text != hyp_raw,
    }
