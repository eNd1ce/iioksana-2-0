from __future__ import annotations
import os
from pathlib import Path
from typing import Optional

# По умолчанию используем BLIP (легче LLaVA)
_MODEL = os.getenv("CAPTION_MODEL", "Salesforce/blip-image-captioning-base")
_DEVICE = os.getenv("CAPTION_DEVICE", "cpu")

try:
    from PIL import Image
    import torch
    from transformers import BlipProcessor, BlipForConditionalGeneration
except Exception:
    Image = None
    BlipProcessor = None  # type: ignore
    BlipForConditionalGeneration = None  # type: ignore

_processor = None
_model = None

def _ensure_model():
    global _processor, _model
    if _processor is not None and _model is not None:
        return
    if BlipProcessor is None or BlipForConditionalGeneration is None:
        raise RuntimeError("pip install 'transformers>=4.40' 'torch' 'pillow'")
    _processor = BlipProcessor.from_pretrained(_MODEL)
    _model = BlipForConditionalGeneration.from_pretrained(_MODEL).to(_DEVICE)

def _load_image(path: Path):
    if Image is None:
        raise RuntimeError("Pillow не установлен")
    return Image.open(path).convert("RGB")

def caption_image(path: str | Path, *, max_new_tokens: int = 32) -> str:
    """
    Возвращает короткий caption для изображения.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    _ensure_model()
    img = _load_image(p)
    inputs = _processor(images=img, return_tensors="pt").to(_DEVICE)
    out = _model.generate(**inputs, max_new_tokens=max_new_tokens)
    text = _processor.decode(out[0], skip_special_tokens=True)
    return text.strip()
