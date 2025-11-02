from __future__ import annotations
import os, subprocess, tempfile, math
from pathlib import Path
from typing import List, Tuple, Dict, Any, Optional

from .stt_pipeline import transcribe_file
from .vision_caption import caption_image

def _ffprobe_duration(path: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)]
    out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL).decode("utf-8").strip()
    try: return float(out)
    except Exception: return 0.0

def _extract_audio(src: Path, dst: Path):
    cmd = ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(dst)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def _sample_frames(src: Path, out_dir: Path, *, every_sec: float = 3.0, limit: int = 20) -> List[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    # fps=1/every_sec
    fps = max(0.1, 1.0 / max(0.1, every_sec))
    cmd = ["ffmpeg", "-y", "-i", str(src), "-vf", f"fps={fps}", str(out_dir / "frame-%04d.jpg")]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    frames = sorted(out_dir.glob("frame-*.jpg"))[:limit]
    return frames

async def process_video(path: str | Path, *, frame_every_sec: float = 3.0, frame_limit: int = 16) -> Dict[str, Any]:
    """
    Полный пайплайн: извлекает аудио (STT) и кадры (caption), возвращает словарь:
    {
      "duration": float,
      "transcript": "....",
      "captions": [{"path": "...", "caption": "..."}]
    }
    """
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(src)

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # 1) duration
        dur = _ffprobe_duration(src)

        # 2) audio → wav → STT
        wav = td / "audio.wav"
        _extract_audio(src, wav)
        transcript, _ = await transcribe_file(wav)

        # 3) frames → captions
        fdir = td / "frames"
        frames = _sample_frames(src, fdir, every_sec=frame_every_sec, limit=frame_limit)
        caps = []
        for f in frames:
            try:
                cap = caption_image(f)
            except Exception as e:
                cap = ""
            caps.append({"path": str(f), "caption": cap})

        return {"duration": dur, "transcript": transcript, "captions": caps}
