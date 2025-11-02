from __future__ import annotations
import os, subprocess, tempfile, shutil
from pathlib import Path
from typing import Optional, Tuple

PIPER_BIN   = Path(os.getenv("PIPER_BIN", "/usr/local/bin/piper"))
PIPER_MODEL = Path(os.getenv("PIPER_MODEL", ""))  # *.onnx.json или каталог модели
TTS_FMT     = os.getenv("TTS_FMT", "wav")  # wav|ogg

def _have_piper() -> bool:
    return PIPER_BIN.exists() and os.access(PIPER_BIN, os.X_OK) and PIPER_MODEL and PIPER_MODEL.exists()

def _piper_say(text: str, out_wav: Path) -> None:
    cmd = [str(PIPER_BIN), "-m", str(PIPER_MODEL), "-f", str(out_wav)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p.stdin.write(text.encode("utf-8"))  # type: ignore
    p.stdin.close()  # type: ignore
    ret = p.wait()
    if ret != 0:
        raise RuntimeError(f"piper exited with code {ret}")

def _ffmpeg_to_ogg(src_wav: Path, dst_ogg: Path):
    cmd = ["ffmpeg", "-y", "-i", str(src_wav), "-c:a", "libopus", "-b:a", "64k", str(dst_ogg)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

async def tts(text: str, *, out_dir: str | Path) -> Path:
    """
    Синтезирует речь для текста и возвращает путь к итоговому аудиофайлу.
    По умолчанию: Piper (локально, оффлайн). Нужны PIPER_BIN и PIPER_MODEL.
    """
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp_wav = Path(td) / "out.wav"
        if _have_piper():
            _piper_say(text, tmp_wav)
        else:
            # Фолбэк: попытаться через pyttsx3 (espeak). Годится для демо.
            try:
                import pyttsx3
                engine = pyttsx3.init()
                engine.save_to_file(text, str(tmp_wav))
                engine.runAndWait()
            except Exception as e:
                raise RuntimeError("Нет доступного бэкенда TTS: настрой Piper или установи pyttsx3") from e

        if TTS_FMT == "ogg":
            out = Path(out_dir) / "speech.ogg"
            _ffmpeg_to_ogg(tmp_wav, out)
        else:
            out = Path(out_dir) / "speech.wav"
            shutil.move(str(tmp_wav), out)
        return out
