from __future__ import annotations
import subprocess
from pathlib import Path
from telethon import events
from telethon.tl.types import Message
from apps.bot.middlewares.rate_limit import should_process
from core.telemetry import messages_total, media_saved_total
from core.events import publish, Event
from persistence.pg import db

try:
    import PyPDF2; _PDF_OK = True
except Exception:
    _PDF_OK = False
try:
    import docx; _DOCX_OK = True
except Exception:
    _DOCX_OK = False
try:
    import openpyxl; _XLSX_OK = True
except Exception:
    _XLSX_OK = False

def _doc_path(blob_dir: Path, chat_id: int, msg_id: int, ext: str) -> Path:
    return blob_dir / f"doc_chat{chat_id}_msg{msg_id}{ext}"

def _sidecar(path: Path) -> Path: return path.with_suffix(path.suffix + ".txt")

def _pdf_to_text(pdf_path: Path) -> str:
    try:
        tmp_txt = pdf_path.with_suffix(".plain.txt")
        subprocess.run(["pdftotext",str(pdf_path),str(tmp_txt)], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if tmp_txt.exists(): return tmp_txt.read_text(encoding="utf-8", errors="ignore")
    except Exception: pass
    if _PDF_OK:
        try:
            out=[]; reader = PyPDF2.PdfReader(str(pdf_path))
            for page in reader.pages: out.append(page.extract_text() or "")
            return "\n".join(out)
        except Exception: return ""
    return ""

def _docx_to_text(path: Path) -> str:
    if not _DOCX_OK: return ""
    try:
        d = docx.Document(str(path))
        return "\n".join(p.text for p in d.paragraphs if p.text)
    except Exception: return ""

def _xlsx_to_text(path: Path, limit_rows: int = 50) -> str:
    if not _XLSX_OK: return ""
    try:
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        out=[]
        for sheet in wb.sheetnames[:5]:
            ws = wb[sheet]; out.append(f"# Sheet: {sheet}")
            for r, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if r>limit_rows: out.append("... (truncated)"); break
                out.append(" | ".join("" if v is None else str(v) for v in row))
        return "\n".join(out)
    except Exception: return ""

def register(client, blob_dir: Path, **_):
    @client.on(events.NewMessage(incoming=True))
    async def _doc(event: events.NewMessage.Event):
        if not await should_process(event): return
        m: Message = event.message
        if not m or not m.document: return
        mt = str(getattr(m.document,"mime_type","") or "")
        if mt.startswith(("image/","video/","audio/")): return

        messages_total.labels("document").inc()
        ext = ".bin"
        if "pdf" in mt: ext=".pdf"
        elif "msword" in mt or "wordprocessingml" in mt: ext=".docx"
        elif "spreadsheet" in mt or "excel" in mt: ext=".xlsx"
        elif "text/plain" in mt: ext=".txt"

        path = _doc_path(blob_dir, event.chat_id, m.id, ext)
        await m.download_media(file=path)
        await db.update_message_media(chat_id=event.chat_id, msg_id=m.id, media_type="document", media_path=str(path))
        media_saved_total.labels("docs").inc()
        await publish("iioksana:media", Event(type="doc_saved", chat_id=event.chat_id, msg_id=m.id))

        extracted = ""
        if ext==".pdf": extracted=_pdf_to_text(path)
        elif ext==".docx": extracted=_docx_to_text(path)
        elif ext==".xlsx": extracted=_xlsx_to_text(path)
        elif ext==".txt":
            try: extracted=path.read_text(encoding="utf-8", errors="ignore")
            except Exception: extracted=""
        if extracted:
            _sidecar(path).write_text(extracted, encoding="utf-8")
            await db.update_message_text(chat_id=event.chat_id, msg_id=m.id, ocr_text=extracted)
            await event.reply(f"📄 документ сохранён, извлечено символов: {len(extracted)}")
        else:
            await event.reply("📄 документ сохранён, текст вытащить не удалось.")
