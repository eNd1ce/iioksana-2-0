from __future__ import annotations
import os, tempfile, subprocess
from pathlib import Path
from typing import Optional, List

try:
    import pytesseract
    from PIL import Image
except Exception:
    pytesseract = None  # type: ignore
    Image = None        # type: ignore

_LANG = os.getenv("TESS_LANG", "rus+eng+ukr")  # установи языки в системе

def _tesseract_ok() -> bool:
    try:
        subprocess.run(["tesseract", "--version"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return pytesseract is not None and Image is not None
    except Exception:
        return False

def _ocr_image(img_path: Path) -> str:
    if not _tesseract_ok():
        raise RuntimeError("Tesseract/Pillow не установлены. Установи: sudo apt install tesseract-ocr && pip install pillow pytesseract")
    img = Image.open(img_path)
    txt = pytesseract.image_to_string(img, lang=_LANG)
    return (txt or "").strip()

def _pdf_pages_to_images(pdf_path: Path) -> List[Path]:
    # Нужен poppler-utils: pdfimages/pdftoppm
    out_dir = pdf_path.parent / f"{pdf_path.stem}_images"
    out_dir.mkdir(exist_ok=True)
    # pdftoppm: рендер страниц в PNG
    cmd = ["pdftoppm", "-png", str(pdf_path), str(out_dir / "page")]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return sorted(out_dir.glob("page-*.png")) or sorted(out_dir.glob("page*.png"))

async def ocr_any(path: str | Path) -> str:
    """
    Универсальный OCR: принимает изображение или PDF, возвращает текст.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(p)
    suf = p.suffix.lower()
    if suf in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}:
        return _ocr_image(p)
    if suf == ".pdf":
        pages = _pdf_pages_to_images(p)
        chunks = []
        for im in pages[:50]:  # защита от слишком больших pdf
            chunks.append(_ocr_image(im))
        return "\n\n".join([c for c in chunks if c]).strip()
    # не узнали — попробуем как картинку
    return _ocr_image(p)
