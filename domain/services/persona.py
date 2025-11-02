from __future__ import annotations
import os, json, re, math
from typing import Optional, Dict, List, Tuple
from domain.repositories import PgRepository
from domain.models import Persona, Message

CYR   = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")
UKR   = re.compile(r"[іїєґІЇЄҐ]")
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF]")

def _detect_language(global_counts: Dict[str,int]) -> str:
    c_cyr = global_counts.get("cyr",0)
    c_ukr = global_counts.get("ukr",0)
    c_lat = global_counts.get("lat",0)
    if c_cyr + c_lat == 0:
        return "ru"
    if c_cyr >= c_lat:
        return "uk" if c_ukr > c_cyr * 0.05 else "ru"
    return "en"

def _scan_messages(messages: List[Message]) -> Dict[str, float]:
    n = 0
    chars = 0
    exclam = 0
    emoji  = 0
    cyr = ukr = lat = 0
    for m in messages:
        t = m.combined_text() or ""
        if not t: continue
        n += 1
        chars += len(t)
        exclam += t.count("!")
        emoji  += 1 if EMOJI.search(t) else 0
        for ch in t:
            o = ord(ch)
            if 0x0041 <= o <= 0x024F: lat += 1
            elif CYR.match(ch): 
                cyr += 1
                if UKR.match(ch): ukr += 1
    avg_len = (chars / n) if n else 0.0
    return {
        "n": n,
        "avg_len": avg_len,
        "exclam_rate": (exclam / n) if n else 0.0,
        "emoji_rate":  (emoji / n) if n else 0.0,
        "cyr": cyr, "ukr": ukr, "lat": lat
    }

def _ema_update(old: float, new: float, alpha: float) -> float:
    if old is None or math.isnan(old): return new
    return (1.0 - alpha) * float(old) + alpha * float(new)

def _tone_from_metrics(emoji_rate: float, exclam_rate: float, avg_len: float) -> str:
    if emoji_rate > 0.25 or exclam_rate > 0.35:
        return "дружелюбный"
    if avg_len >= 180 and emoji_rate < 0.05:
        return "формальный"
    return "нейтральный"

async def refresh_chat_persona(chat_id: int, *, window: Optional[int] = None, alpha: Optional[float] = None) -> Persona:
    alpha = alpha if alpha is not None else float(os.getenv("PERSONA_EMA_ALPHA", "0.2"))
    window = window or int(os.getenv("PERSONA_WINDOW","600"))
    pg = PgRepository()

    current = await pg.get_persona(chat_id)
    style = (current.style if current else {}) or {}
    ema   = style.get("ema", {}) or {}
    cnt   = style.get("counters", {}) or {}

    msgs = await pg.fetch_recent_messages(chat_id, limit=window)
    metrics = _scan_messages(msgs)

    ema["avg_len"]     = _ema_update(ema.get("avg_len"), metrics["avg_len"], alpha)
    ema["exclam_rate"] = _ema_update(ema.get("exclam_rate"), metrics["exclam_rate"], alpha)
    ema["emoji_rate"]  = _ema_update(ema.get("emoji_rate"), metrics["emoji_rate"], alpha)

    cnt["cyr"] = int(cnt.get("cyr",0)) + int(metrics["cyr"])
    cnt["ukr"] = int(cnt.get("ukr",0)) + int(metrics["ukr"])
    cnt["lat"] = int(cnt.get("lat",0)) + int(metrics["lat"])

    language = _detect_language(cnt)
    tone = _tone_from_metrics(ema.get("emoji_rate",0.0), ema.get("exclam_rate",0.0), ema.get("avg_len",0.0))
    short = bool(ema.get("avg_len", 0.0) < 90.0)
    emoji_pref = bool(ema.get("emoji_rate",0.0) > 0.12)

    style_out = {
        "language": language,
        "emoji": emoji_pref,
        "short": short,
        "ema": {k: float(v) for k,v in ema.items()},
        "counters": {k:int(v) for k,v in cnt.items()},
        "extra_prefs": style.get("extra_prefs", "")
    }
    p = Persona(chat_id=chat_id, tone=tone, style=style_out)
    await pg.upsert_persona(p)
    return p

async def refresh_all_personas(limit_per_chat: Optional[int] = None) -> int:
    from persistence.pg import db
    await db.ensure_pool()
    chat_ids = await db.all_chat_ids()
    n = 0
    for cid in chat_ids:
        await refresh_chat_persona(cid, window=limit_per_chat)
        n += 1
    return n
