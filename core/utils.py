from __future__ import annotations
import os, re, shlex, subprocess, hashlib
from pathlib import Path
from typing import Iterable, Tuple, Optional

def ensure_dirs(*paths: str | Path) -> None:
    for p in paths:
        Path(p).mkdir(parents=True, exist_ok=True)

def ensure_on_drive_d(*paths: str | Path) -> Tuple[bool, list[str]]:
    bad = [str(p) for p in paths if not str(p).startswith("/mnt/d/")]
    return (len(bad) == 0, bad)

def run_cmd(cmd: list[str] | str, timeout: Optional[int] = None) -> Tuple[int, str, str]:
    """Запуск внешней команды (например, ffmpeg). Возвращает (rc, out, err)."""
    if isinstance(cmd, str):
        cmd = shlex.split(cmd)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        out, err = p.communicate()
    return p.returncode, out, err

def sha256_file(path: str | Path, chunk: int = 1<<20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b: break
            h.update(b)
    return h.hexdigest()

def safe_filename(name: str, maxlen: int = 128) -> str:
    name = re.sub(r"[^\w\-.]+", "_", name)
    return name[:maxlen]

def guess_ext_from_mime(mime: str) -> str:
    mime = (mime or "").lower()
    if "pdf" in mime: return ".pdf"
    if "zip" in mime: return ".zip"
    if "png" in mime: return ".png"
    if "jpeg" in mime or "jpg" in mime: return ".jpg"
    if "webp" in mime: return ".webp"
    if "mp4" in mime: return ".mp4"
    if "mpeg" in mime or "mp3" in mime: return ".mp3"
    if "ogg" in mime or "opus" in mime: return ".ogg"
    if "wav" in mime: return ".wav"
    if "msword" in mime or "wordprocessingml" in mime: return ".docx"
    if "spreadsheet" in mime or "excel" in mime: return ".xlsx"
    if "plain" in mime: return ".txt"
    return ".bin"
