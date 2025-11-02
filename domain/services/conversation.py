from __future__ import annotations
import os
from pathlib import Path
from typing import Optional, List
from textwrap import shorten

from llm.adapters import get_text_adapter
from llm.postprocess import normalize_text
from domain.repositories import PgRepository, RetrievalRepository
SYSTEM_BASE_PATH = Path("/mnt/d/iioksana/llm/prompts/system_base.txt")
STYLE_TPL_PATH   = Path("/mnt/d/iioksana/llm/prompts/style_template.txt")
RAG_TEMPLATE_PATH = Path("/mnt/d/iioksana/llm/prompts/rag_template.txt")

def _read(path: Path, default: str) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except Exception:
        return default

async def _build_system_prompt(chat_id: int) -> str:
    base = _read(SYSTEM_BASE_PATH, "Ты — ассистент.")
    tone, language, emoji, length_hint, extra = "нейтральный", "ru", "нет", "кратко", ""
    if os.getenv("DB_ENABLED","0") == "1":
        try:
            pg = PgRepository()
            persona = await pg.get_persona(chat_id)
            if persona:
                tone = persona.tone or tone
                st = persona.style or {}
                language = st.get("language", language)
                emoji    = "да" if st.get("emoji") else "нет"
                length_hint = "кратко" if st.get("short", True) else "подробно"
                extra = st.get("extra_prefs","")
        except Exception:
            pass
    style_tpl = _read(STYLE_TPL_PATH, "Тон: {tone}; Язык: {language}; Эмодзи: {emoji}; Длина: {length_hint}; {extra_prefs}")
    base += "\n" + style_tpl.format(tone=tone, language=language, emoji=emoji, length_hint=length_hint, extra_prefs=extra)
    return base

def _format_context(hits: List[dict], max_chars: int) -> str:
    if not hits:
        return ""
    chunks, budget = [], max_chars
    for h in hits:
        sn = (h.get("snippet") or "").replace("\n", " ").strip()
        if not sn:
            continue
        cut = shorten(sn, width=min(400, budget), placeholder="…")
        if not cut:
            continue
        chunks.append(f"- {cut}")
        budget -= len(cut)
        if budget <= 0:
            break
    return "\n".join(chunks)

async def _retrieve_context(chat_id: int, query: str, topk: int) -> List[dict]:
    rr = RetrievalRepository()
    embedder_fn = None
    try:
        emb = get_embedder()
        embedder_fn = lambda s: emb.encode_query(s)
    except Exception:
        embedder_fn = None
    hits = await rr.search(chat_id=chat_id, query_text=query, embedder=embedder_fn, top_k=topk)
    return [h.to_dict() for h in hits]

async def generate_reply(chat_id: int, user_id: Optional[int], text: str) -> str:
    use_openai = os.getenv("USE_OPENAI","1") == "1" and os.getenv("OPENAI_API_KEY","")
    use_rag = os.getenv("USE_RAG","1") == "1" and os.getenv("DB_ENABLED","0") == "1"

    persona_style = {"short": True, "emoji": False, "language": "ru"}
    if os.getenv("DB_ENABLED","0") == "1":
        try:
            pg = PgRepository()
            persona = await pg.get_persona(chat_id)
            if persona and persona.style:
                persona_style.update(persona.style)
        except Exception:
            pass

    system = await _build_system_prompt(chat_id)

    context_block = ""
    if use_rag:
        try:
            topk = int(os.getenv("RAG_TOPK","8"))
            max_chars = int(os.getenv("RAG_MAX_CHARS","1600"))
            hits = await _retrieve_context(chat_id, text, topk=topk)
            ctx = _format_context(hits, max_chars=max_chars)
            if ctx:
                rag_tpl = _read(RAG_TEMPLATE_PATH, "[КОНТЕКСТ]\n{context}\n\n[ЗАПРОС]\n{query}")
                context_block = rag_tpl.format(context=ctx, query=text)
        except Exception:
            context_block = ""

    msgs = []
    if context_block:
        msgs.append({"role":"user","content": context_block})
    msgs.append({"role":"user","content": text})

    raw = ""
    try:
        if use_openai:
            adapter = get_text_adapter(os.getenv("TEXT_ADAPTER", "openai"))
            max_toks = 350 if persona_style.get("short", True) else 900
            raw = await adapter.generate(msgs, system=system, max_tokens=max_toks, temperature=0.6, top_p=0.95)
        else:
            raw = (context_block or "") + "\n" + text
    except Exception as e:
        raw = f"⚠️ LLM error: {e}"

    os.environ.setdefault("POSTPROCESS_MODE","chat")
    txt = normalize_text(raw, ensure_period=True)

    if persona_style.get("emoji"):
        if txt and txt[-1] not in "!?…":
            txt += " 🙂"

    return txt.strip()


import asyncio
from pathlib import Path
from llm.adapters import get_text_adapter

FREE_PROMPT_PATH = Path("/mnt/d/iioksana/llm/prompts/agent_free.txt")

def _load_free_prompt() -> str:
    try:
        return FREE_PROMPT_PATH.read_text(encoding="utf-8")
    except Exception:
        FREE_PROMPT_PATH.parent.mkdir(parents=True, exist_ok=True)
        FREE_PROMPT_PATH.write_text(
            "You are a human-like participant in a Telegram chat. If silence is better, return empty output. Otherwise return ONLY the message text or a compact JSON with reaction.",
            encoding="utf-8"
        )
        return FREE_PROMPT_PATH.read_text(encoding="utf-8")

async def free_reply(chat_id: int, user_id: int, transcript_text: str) -> str:
    prompt = _load_free_prompt()
    ask = f"{prompt}\n\n--- transcript ---\n{transcript_text}\n---"
    llm = get_text_adapter()
    if hasattr(llm, "agenerate"):
        out = await llm.agenerate(ask)  # type: ignore
    elif hasattr(llm, "generate"):
        out = await asyncio.to_thread(llm.generate, ask)  # type: ignore
    else:
        out = ""
    return (out or "").strip()
