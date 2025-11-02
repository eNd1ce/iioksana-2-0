from __future__ import annotations
from . import OpenAIStyleRESTAdapter
import os

def get_adapter():
    base = os.getenv("TOGETHER_BASE_URL", "https://api.together.xyz/v1")
    key  = os.getenv("TOGETHER_API_KEY", "")
    model = os.getenv("TOGETHER_MODEL", "meta-llama/Meta-Llama-3.1-70B-Instruct-Turbo")
    return OpenAIStyleRESTAdapter(base_url=base, api_key=key, model=model)
