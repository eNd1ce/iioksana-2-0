from __future__ import annotations
import os, asyncio
from typing import List, Dict, Any, Optional

try:
    from llama_cpp import Llama  # pip install llama-cpp-python
except Exception:
    Llama = None  # type: ignore

from . import BaseTextAdapter, _normalize_messages

# ENV:
# LOCAL_LLM_MODEL=/mnt/d/iioksana/models/llama/your.gguf
# LOCAL_LLM_CTX=8192
# LOCAL_LLM_N_GPU_LAYERS=0
# LOCAL_LLM_THREADS=<auto>
# LOCAL_LLM_TEMPERATURE=0.7 (можно переопределять и в generate)

_SINGLETON: Optional["LlamaCppAdapter"] = None
_LLAMA: Optional[Any] = None

def _get_llama() -> Any:
    global _LLAMA
    if _LLAMA is not None:
        return _LLAMA
    if Llama is None:
        raise RuntimeError("llama-cpp-python не установлен: pip install llama-cpp-python")
    model_path = os.getenv("LOCAL_LLM_MODEL", "")
    if not model_path or not os.path.exists(model_path):
        raise RuntimeError("Укажи путь к GGUF-модели в LOCAL_LLM_MODEL")
    n_ctx = int(os.getenv("LOCAL_LLM_CTX", "8192"))
    n_gpu_layers = int(os.getenv("LOCAL_LLM_N_GPU_LAYERS", "0"))
    n_threads = int(os.getenv("LOCAL_LLM_THREADS", "0")) or None
    _LLAMA = Llama(
        model_path=model_path,
        n_ctx=n_ctx,
        n_gpu_layers=n_gpu_layers,
        n_threads=n_threads,
        verbose=False,
        logits_all=False,
    )
    return _LLAMA

class LlamaCppAdapter(BaseTextAdapter):
    name = "local-llama.cpp"

    async def generate(
        self,
        messages: List[Dict[str, Any]],
        *,
        system: Optional[str] = None,
        temperature: float = None,
        max_tokens: int = 512,
        top_p: float = 0.95,
        **kwargs
    ) -> str:
        llama = _get_llama()
        msgs = _normalize_messages(messages, system)
        temp = temperature if (temperature is not None) else float(os.getenv("LOCAL_LLM_TEMPERATURE", "0.7"))
        # llama_cpp — синхронный; уводим в thread-пул
        def _call():
            res = llama.create_chat_completion(
                messages=msgs,
                temperature=temp,
                top_p=top_p,
                max_tokens=max_tokens,
                stream=False,
            )
            # совместим с OpenAI-ответом
            try:
                return res["choices"][0]["message"]["content"]
            except Exception:
                return str(res)
        return await asyncio.to_thread(_call)

def get_adapter() -> LlamaCppAdapter:
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = LlamaCppAdapter()
    return _SINGLETON
