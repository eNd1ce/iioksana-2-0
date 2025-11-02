from __future__ import annotations
from pathlib import Path
from typing import List, Optional

from media.ffmpeg_utils import sample_frames, ensure_dir

def sample_uniform(src: str | Path, out_dir: str | Path, *, fps: float = 1.0, limit: Optional[int] = None) -> List[Path]:
    """
    Равномерная выборка кадров: fps кадров/сек.
    """
    return sample_frames(src, ensure_dir(out_dir), fps=fps, limit=limit)

def sample_every_sec(src: str | Path, out_dir: str | Path, *, every_sec: float = 2.0, limit: Optional[int] = None) -> List[Path]:
    """
    Один кадр каждые N секунд.
    """
    return sample_frames(src, ensure_dir(out_dir), every_sec=every_sec, limit=limit)
