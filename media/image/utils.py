from __future__ import annotations
import base64, hashlib, io, os
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image, ImageOps, UnidentifiedImageError

from media.ffmpeg_utils import temp_path, ensure_dir

def is_image_file(path: str | Path) -> bool:
    p = Path(path)
    if not p.exists() or not p.is_file():
        return False
    try:
        with Image.open(p) as im:
            im.verify()
        return True
    except Exception:
        return False

def open_image(path: str | Path) -> Image.Image:
    # корректируем EXIF-ориентацию
    im = Image.open(str(path))
    im = ImageOps.exif_transpose(im)
    return im.convert("RGB")

def save_temp_jpeg(img: Image.Image, *, max_side: int = 1600, quality: int = 85, dir: Optional[str | Path] = None) -> Path:
    w, h = img.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    out = temp_path(".jpg", dir=dir)
    ensure_dir(out.parent)
    img.save(out, "JPEG", quality=int(quality), optimize=True)
    return out

def ensure_jpeg(path: str | Path, *, max_side: int = 1600, quality: int = 85) -> Path:
    try:
        im = open_image(path)
        return save_temp_jpeg(im, max_side=max_side, quality=quality)
    except UnidentifiedImageError as e:
        raise RuntimeError(f"Не удалось открыть изображение: {path}") from e

def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def jpeg_to_base64(path: str | Path, *, max_side: int = 1600, quality: int = 85) -> str:
    im = open_image(path)
    w, h = im.size
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=int(quality), optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")
