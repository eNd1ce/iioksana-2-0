from __future__ import annotations
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image

# Настройки tesseract (бин и TESSDATA_PREFIX можно задать в .env)
TESSERACT_BIN = os.getenv("TESSERACT_BIN")
if TESSERACT_BIN:
    try:
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_BIN
    except Exception:
        pass
else:
    import pytesseract  # type: ignore

DEFAULT_LANG = os.getenv("OCR_LANG", "eng+rus+ukr")  # можно расширять
DEFAULT_PSM  = os.getenv("OCR_PSM", "3")             # 3:auto, 6:block, 11:sparse
DEFAULT_OEM  = os.getenv("OCR_OEM", "3")             # 1:LSTM only, 3:default

def _conf(lang: Optional[str]=None, psm: Optional[str]=None, oem: Optional[str]=None) -> str:
    return f'--psm {psm or DEFAULT_PSM} --oem {oem or DEFAULT_OEM} -l {lang or DEFAULT_LANG}'

def ocr_image(path: str | Path, *, lang: Optional[str]=None, psm: Optional[str]=None, oem: Optional[str]=None) -> Dict:
    """
    OCR для одного изображения. Возвращает {text, words:[{text, left, top, width, height, conf}], lang, psm, oem}
    """
    cfg = _conf(lang, psm, oem)
    im = Image.open(str(path))
    im = im.convert("RGB")
    text = pytesseract.image_to_string(im, config=cfg) or ""

    data = pytesseract.image_to_data(im, config=cfg, output_type=pytesseract.Output.DICT)
    words = []
    n = len(data.get("text", []))
    for i in range(n):
        wtxt = (data["text"][i] or "").strip()
        if not wtxt:
            continue
        words.append({
            "text": wtxt,
            "left": int(data["left"][i]),
            "top": int(data["top"][i]),
            "width": int(data["width"][i]),
            "height": int(data["height"][i]),
            "conf": float(data["conf"][i]) if str(data["conf"][i]).replace(".", "", 1).isdigit() else -1.0,
        })

    return {
        "text": text.strip(),
        "words": words,
        "lang": lang or DEFAULT_LANG,
        "psm": psm or DEFAULT_PSM,
        "oem": oem or DEFAULT_OEM
    }

def _ocr_pdf_pymupdf(pdf_path: str | Path, *, lang: Optional[str]=None, dpi: int = 200, max_pages: Optional[int]=None) -> Dict:
    import fitz  # PyMuPDF
    doc = fitz.open(str(pdf_path))
    pages = []
    text_full = []
    for i, page in enumerate(doc):
        if max_pages and i >= max_pages:
            break
        pix = page.get_pixmap(dpi=dpi)
        im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        tmp = Path(os.getenv("TMPDIR", "/tmp")) / f"ocr_pdf_{os.getpid()}_{i}.png"
        im.save(tmp, "PNG")
        res = ocr_image(tmp, lang=lang)
        pages.append({"page": i+1, "text": res["text"], "words": res["words"]})
        text_full.append(res["text"])
        try: tmp.unlink()
        except Exception: pass
    doc.close()
    return {"text": "\n\n".join(text_full).strip(), "pages": pages, "lang": lang or DEFAULT_LANG}

def _ocr_pdf_pdf2image(pdf_path: str | Path, *, lang: Optional[str]=None, dpi: int = 200, max_pages: Optional[int]=None) -> Dict:
    from pdf2image import convert_from_path
    pages_img = convert_from_path(str(pdf_path), dpi=dpi)
    pages = []
    text_full = []
    for i, im in enumerate(pages_img):
        if max_pages and i >= max_pages:
            break
        tmp = Path(os.getenv("TMPDIR", "/tmp")) / f"ocr_pdf_{os.getpid()}_{i}.png"
        im.save(tmp, "PNG")
        res = ocr_image(tmp, lang=lang)
        pages.append({"page": i+1, "text": res["text"], "words": res["words"]})
        text_full.append(res["text"])
        try: tmp.unlink()
        except Exception: pass
    return {"text": "\n\n".join(text_full).strip(), "pages": pages, "lang": lang or DEFAULT_LANG}

def ocr_any(path: str | Path, *, lang: Optional[str]=None, dpi: int = 200, max_pages: Optional[int]=None) -> Dict:
    """
    Универсальный вход: если PDF — рендерим страницы и OCR; иначе — OCR картинки.
    """
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        try:
            return _ocr_pdf_pymupdf(p, lang=lang, dpi=dpi, max_pages=max_pages)
        except Exception:
            # падение на PyMuPDF → пробуем через pdf2image
            return _ocr_pdf_pdf2image(p, lang=lang, dpi=dpi, max_pages=max_pages)
    return ocr_image(p, lang=lang)
