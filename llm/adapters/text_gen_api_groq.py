from __future__ import annotations
from . import OpenAIStyleRESTAdapter
import os

def get_adapter():
    base = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    key  = os.getenv("GROQ_API_KEY", "")
    model = os.getenv("GROQ_MODEL", "llama-3.1-70b-versatile")
    return OpenAIStyleRESTAdapter(base_url=base, api_key=key, model=model)
