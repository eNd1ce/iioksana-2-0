
from __future__ import annotations
import os
from pathlib import Path
from typing import List, Dict, Optional

# адаптеры
from llm.adapters import OpenAIAdapter, OllamaAdapter

ROOT = Path("/mnt/d/iioksana")
PROMPTS = ROOT / "llm" / "prompts"

def _read(path: Path, default: str = "") -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return default

def build_system_prompt(persona_style: str = "") -> str:
    base = _read(PROMPTS / "system_base.txt", "You are a helpful assistant.")
    style_tpl = _read(PROMPTS / "style_template.txt", "")
    style = style_tpl.replace("{{persona_style}}", persona_style or "").strip()
    sys = base.strip()
    if style:
        sys += "\n\n" + style
    return sys

def build_user_messages(history: List[Dict[str,str]], user_text: str, rag_context: Optional[str] = None) -> List[Dict]:
    msgs: List[Dict] = []
    # history: [{"role":"user"|"assistant", "content":"..."}]
    for m in history[-20:]:
        if "role" in m and "content" in m:
            msgs.append({"role": m["role"], "content": m["content"]})
    if rag_context:
        msgs.append({"role":"system","content": f"Context:\n{rag_context}"})
    msgs.append({"role":"user","content": user_text})
    return msgs

def generate_reply(*, persona_style: str, history: List[Dict[str,str]], user_text: str,
                   rag_context: Optional[str] = None, temperature: float = 0.7,
                   max_tokens: int = 512) -> str:
    """
    Главная точка входа: возвращает готовый ответ модели.
    Режим выбирается переменной LLM_MODE: 'openai' или 'ollama' (любой другой — ошибка).
    """
    mode = (os.getenv("LLM_MODE") or "openai").lower()
    system = build_system_prompt(persona_style)
    messages = build_user_messages(history, user_text, rag_context)

    if mode == "openai":
        model = OpenAIAdapter()
        return model.generate(system=system, messages=messages, max_tokens=max_tokens, temperature=temperature)
    elif mode == "ollama":
        model = OllamaAdapter()
        return model.generate(system=system, messages=messages, max_tokens=max_tokens, temperature=temperature)
    else:
        raise RuntimeError(f"Unsupported LLM_MODE: {mode} (use 'openai' or 'ollama')")
