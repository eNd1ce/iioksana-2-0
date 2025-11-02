from __future__ import annotations
import base64, json, os
from pathlib import Path
from typing import Optional, Dict, Any

from PIL import Image
from media.image.utils import open_image
from media.ffmpeg_utils import temp_path

def _b64_jpeg(path: str | Path, max_side: int = 1280, quality: int = 85) -> str:
    im = open_image(path)
    w, h = im.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    import io
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")

# -------- OpenAI Vision ----------
def _caption_openai(image_b64: str, prompt: str, model: str) -> str:
    try:
        # новый клиент
        from openai import OpenAI
        client = OpenAI(
            api_key=os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("OPENAI_BASE_URL") or None
        )
        msgs = [{
            "role":"user",
            "content":[
                {"type":"text","text": prompt},
                {"type":"image_url","image_url":{"url": f"data:image/jpeg;base64,{image_b64}"}}
            ],
        }]
        resp = client.chat.completions.create(model=model, messages=msgs, max_tokens=int(os.getenv("VISION_MAX_TOKENS","256")))
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        raise RuntimeError(f"OpenAI vision failed: {e}")

# ---------- Ollama (llava) ----------
def _caption_ollama(image_b64: str, prompt: str, model: str, base_url: str) -> str:
    import requests
    url = base_url.rstrip("/") + "/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "images": [image_b64],
        "stream": False,
        "options": {"temperature": 0.2}
    }
    r = requests.post(url, json=payload, timeout=120)
    r.raise_for_status()
    data = r.json()
    return (data.get("response") or "").strip()

# ---------- Transformers (локально, если установлены) ----------
def _caption_transformers(path: str | Path, prompt: str, model_name: str) -> str:
    """
    Локальная LLaVA через transformers. Нужны весы, много VRAM/ОЗУ.
    Пример модели: "llava-hf/llava-1.5-7b-hf"
    """
    try:
        from transformers import AutoProcessor, AutoModelForVision2Seq
        import torch
    except Exception as e:
        raise RuntimeError("Transformers LLaVA не установлены") from e

    processor = AutoProcessor.from_pretrained(model_name)
    model = AutoModelForVision2Seq.from_pretrained(model_name, torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32, low_cpu_mem_usage=True)
    if torch.cuda.is_available():
        model = model.to("cuda")

    raw_image = open_image(path)
    inputs = processor(images=raw_image, text=prompt, return_tensors="pt").to(model.device)
    out = model.generate(**inputs, max_new_tokens=int(os.getenv("VISION_MAX_TOKENS","128")))
    text = processor.batch_decode(out, skip_special_tokens=True)[0]
    return text.strip()

def caption_image(path: str | Path, *, prompt: Optional[str] = None, backend: Optional[str] = None, model: Optional[str] = None) -> Dict[str, Any]:
    """
    Генерация подписи/QA для изображения.
    backend: openai|ollama|transformers (auto по умолчанию)
    """
    prompt = prompt or os.getenv("VISION_PROMPT","Опиши изображение кратко и по делу.")
    backend = (backend or os.getenv("VISION_BACKEND","auto")).lower()

    # авто-выбор
    if backend == "auto":
        if os.getenv("OPENAI_API_KEY"):
            backend = "openai"
        elif os.getenv("OLLAMA_BASE_URL","http://127.0.0.1:11434"):
            backend = "ollama"
        else:
            backend = "transformers"

    if backend == "openai":
        model = model or os.getenv("OPENAI_VISION_MODEL","gpt-4o-mini")
        b64 = _b64_jpeg(path)
        text = _caption_openai(b64, prompt, model)
        return {"backend":"openai", "model":model, "text": text}
    elif backend == "ollama":
        model = model or os.getenv("OLLAMA_VISION_MODEL","llava:latest")
        base_url = os.getenv("OLLAMA_BASE_URL","http://127.0.0.1:11434")
        b64 = _b64_jpeg(path)
        text = _caption_ollama(b64, prompt, model, base_url)
        return {"backend":"ollama", "model":model, "text": text}
    elif backend == "transformers":
        model = model or os.getenv("TRANSFORMERS_VISION_MODEL","llava-hf/llava-1.5-7b-hf")
        text = _caption_transformers(path, prompt, model)
        return {"backend":"transformers", "model":model, "text": text}
    else:
        raise ValueError(f"Unknown vision backend: {backend}")
