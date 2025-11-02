from __future__ import annotations
import os, json, asyncio
from typing import List, Dict, Any, Optional
import httpx

# ====== Базовый интерфейс ======
class BaseTextAdapter:
    name: str = "base"
    async def generate(
        self,
        messages: List[Dict[str, Any]],
        *,
        system: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 512,
        top_p: float = 1.0,
        **kwargs
    ) -> str:
        raise NotImplementedError

# ====== Утилита: нормализация сообщений (вплоть до OpenAI-формата) ======
def _normalize_messages(messages: List[Dict[str, Any]], system: Optional[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if system:
        out.append({"role": "system", "content": system})
    # ожидаем [{"role":"user"/"assistant","content":"..."}]
    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")
        if not isinstance(content, str):
            content = str(content)
        out.append({"role": role, "content": content})
    return out

# ====== OpenAI-совместимый REST-адаптер (работает с OpenAI/OpenRouter/Together/Groq) ======
class OpenAIStyleRESTAdapter(BaseTextAdapter):
    def __init__(self, *, base_url: str, api_key: str, model: str, extra_headers: Optional[Dict[str,str]] = None):
        self.name = "openai-style"
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.extra_headers = extra_headers or {}
        self.timeout = float(os.getenv("LLM_HTTP_TIMEOUT", "60"))

    async def generate(
        self,
        messages: List[Dict[str, Any]],
        *,
        system: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 512,
        top_p: float = 1.0,
        **kwargs
    ) -> str:
        if not self.api_key:
            raise RuntimeError(f"{self.base_url}: API key is empty")
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "messages": _normalize_messages(messages, system),
            "temperature": temperature,
            "top_p": top_p,
            "max_tokens": max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        headers.update(self.extra_headers)

        # несколько попыток на случай 429/временных ошибок
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    r = await client.post(url, headers=headers, json=payload)
                if r.status_code == 200:
                    data = r.json()
                    # совместимо с OpenAI / Together / Groq; у OpenRouter то же поле
                    text = data["choices"][0]["message"]["content"]
                    return text or ""
                if r.status_code in (429, 500, 502, 503, 504):
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                # детальная ошибка
                try:
                    err = r.json()
                except Exception:
                    err = r.text
                raise RuntimeError(f"HTTP {r.status_code}: {err}")
            except httpx.HTTPError as e:
                if attempt == 2:
                    raise
                await asyncio.sleep(1.0 * (attempt + 1))
        return ""

# ====== Фабрика адаптеров ======
# OpenAI (прямой), OpenRouter, Together, Groq + локальный llama.cpp
def _make_openai_adapter() -> BaseTextAdapter:
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    key  = os.getenv("OPENAI_API_KEY", "")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    return OpenAIStyleRESTAdapter(base_url=base, api_key=key, model=model)

def _make_openrouter_adapter() -> BaseTextAdapter:
    base = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    key  = os.getenv("OPENROUTER_API_KEY", "")
    model = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.1-70b-instruct:free")
    # OpenRouter рекомендует доп. заголовки (не обязательны)
    extra = {}
    referer = os.getenv("OPENROUTER_REFERER","")
    title   = os.getenv("OPENROUTER_TITLE","iioksana")
    if referer: extra["HTTP-Referer"] = referer
    if title:   extra["X-Title"] = title
    return OpenAIStyleRESTAdapter(base_url=base, api_key=key, model=model, extra_headers=extra)

def _make_together_adapter() -> BaseTextAdapter:
    base = os.getenv("TOGETHER_BASE_URL", "https://api.together.xyz/v1")
    key  = os.getenv("TOGETHER_API_KEY", "")
    model = os.getenv("TOGETHER_MODEL", "meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo")
    return OpenAIStyleRESTAdapter(base_url=base, api_key=key, model=model)

def _make_groq_adapter() -> BaseTextAdapter:
    base = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    key  = os.getenv("GROQ_API_KEY", "")
    model = os.getenv("GROQ_MODEL", "llama-3.1-70b-versatile")
    return OpenAIStyleRESTAdapter(base_url=base, api_key=key, model=model)

def _make_local_llamacpp_adapter() -> BaseTextAdapter:
    from .local_llama_cpp import LlamaCppAdapter
    return LlamaCppAdapter()

def get_text_adapter(name: Optional[str] = None) -> BaseTextAdapter:
    """
    Выбирает адаптер по имени (без регистра). Если name=None — читает TEXT_ADAPTER из .env.
    Доступные значения: openai, openrouter, together, groq, local
    """
    name = (name or os.getenv("TEXT_ADAPTER", "openai")).lower()
    if name in ("openai", "oai"):
        return _make_openai_adapter()
    if name in ("openrouter", "or"):
        return _make_openrouter_adapter()
    if name in ("together", "tg"):
        return _make_together_adapter()
    if name in ("groq", "gq"):
        return _make_groq_adapter()
    if name in ("local", "llama.cpp", "llamacpp", "llama"):
        return _make_local_llamacpp_adapter()
    # дефолт — openai
    return _make_openai_adapter()
from .text_gen_api_openai import OpenAIAdapter
