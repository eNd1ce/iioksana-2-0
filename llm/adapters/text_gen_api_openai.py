from __future__ import annotations
import os, requests
from typing import List, Dict, Optional

class OpenAIAdapter:
    """
    Минимальный клиент к OpenAI совместимым API.
    По умолчанию бьём в /v1/chat/completions (совместимо с большинством прокси).
    ENV:
      OPENAI_API_KEY, OPENAI_BASE_URL (опц.), OPENAI_MODEL
    """
    def __init__(self):
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.base = (os.getenv("OPENAI_BASE_URL") or "https://api.openai.com").rstrip("/")
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is empty")
        if not self.model:
            raise RuntimeError("OPENAI_MODEL is empty")

    def generate(self, *, system: str, messages: List[Dict], max_tokens: int = 512, temperature: float = 0.7) -> str:
        url = f"{self.base}/v1/chat/completions"
        payload = {
            "model": self.model,
            "messages": [{"role":"system","content": system}] + messages,
            "temperature": float(temperature),
            "max_tokens": int(max_tokens),
            "stream": False,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type":"application/json"}
        r = requests.post(url, json=payload, headers=headers, timeout=60)
        r.raise_for_status()
        j = r.json()
        try:
            return j["choices"][0]["message"]["content"]
        except Exception:
            return str(j)
