from __future__ import annotations
from statistics import mean
from typing import Iterable, Tuple, Dict, Any
import re
from langdetect import detect, DetectorFactory, lang_detect_exception

DetectorFactory.seed = 42  # стабильность

_EMOJI_RE = re.compile(r"[\U00010000-\U0010ffff]", flags=re.UNICODE)
PUNCT_EXC = re.compile(r"!+")
PUNCT_Q   = re.compile(r"\?+")
URL_RE    = re.compile(r"https?://\S+")
UPPER_RE  = re.compile(r"[A-ZА-ЯЁ]{2,}")

def _lang(text: str) -> str:
    try:
        return detect(text)  # 'ru','uk','en',...
    except lang_detect_exception.LangDetectException:
        return "unknown"

def _metrics(msgs: Iterable[str]) -> dict:
    msgs = [m.strip() for m in msgs if m and m.strip()]
    if not msgs: return dict(avg_len=0, emoji_rate=0, exc_rate=0, q_rate=0, upper_rate=0, url_rate=0)
    lengths = [len(m) for m in msgs]
    emojis = [len(_EMOJI_RE.findall(m)) for m in msgs]
    excs   = [1 if PUNCT_EXC.search(m) else 0 for m in msgs]
    qs     = [1 if PUNCT_Q.search(m) else 0 for m in msgs]
    uppers = [1 if UPPER_RE.search(m) else 0 for m in msgs]
    urls   = [1 if URL_RE.search(m) else 0 for m in msgs]
    total_chars = sum(lengths) or 1
    return dict(
        avg_len = mean(lengths),
        emoji_rate = sum(emojis) / total_chars,
        exc_rate = mean(excs),
        q_rate = mean(qs),
        upper_rate = mean(uppers),
        url_rate = mean(urls),
        n = len(msgs),
    )

def infer_persona_from_messages(rows: list[dict]) -> Tuple[str, Dict[str, Any]]:
    """
    rows: [{'text','stt_text','ocr_text','caption', ...}]
    Возвращает (tone, style_dict).
    """
    corpus = []
    for r in rows:
        for k in ("text","stt_text","ocr_text","caption"):
            t = (r.get(k) or "").strip()
            if t: corpus.append(t)
    langs = {}
    for t in corpus[:1000]:
        l = _lang(t)
        langs[l] = langs.get(l,0) + 1
    main_lang = max(langs, key=langs.get) if langs else "unknown"

    mx = _metrics(corpus)
    # простые эвристики
    tone_bits = []
    if mx["emoji_rate"] > 0.015: tone_bits.append("эмоциональный")
    if mx["avg_len"] < 40: tone_bits.append("лаконичный")
    if mx["avg_len"] > 160: tone_bits.append("подробный")
    if mx["exc_rate"] > 0.12: tone_bits.append("энергичный")
    if mx["q_rate"]  > 0.18: tone_bits.append("диалоговый")
    if not tone_bits: tone = "нейтральный"
    else: tone = ", ".join(tone_bits)

    style = {
        "language": main_lang,
        "emoji": mx["emoji_rate"] > 0.008,
        "short": mx["avg_len"] < 80,
        "caps_ok": mx["upper_rate"] > 0.1,
        "links_often": mx["url_rate"] > 0.1,
        "metrics": mx,
    }
    return tone, style
