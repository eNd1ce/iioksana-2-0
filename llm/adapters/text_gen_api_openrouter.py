from __future__ import annotations
from . import OpenAIStyleRESTAdapter
import os

def get_adapter():
    base = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    key  = os.getenv("OPENROUTER_API_KEY", "")
    model = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.1-70b-instruct:free")
    extra = {}
    referer = os.getenv("OPENROUTER_REFERER","")
    title   = os.getenv("OPENROUTER_TITLE","iioksana")
    if referer: extra["HTTP-Referer"] = referer
    if title:   extra["X-Title"] = title
    return OpenAIStyleRESTAdapter(base_url=base, api_key=key, model=model, extra_headers=extra)
