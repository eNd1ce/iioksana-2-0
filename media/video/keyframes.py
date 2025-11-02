from __future__ import annotations
import json, subprocess, os
from pathlib import Path
from typing import List, Optional

from media.ffmpeg_utils import FFMPEG_BIN, FFPROBE_BIN, ensure_dir, temp_path

class KeyframeError(RuntimeError): ...

def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def i_frame_timestamps(path: str | Path) -> List[float]:
    """
    Возвращает список таймштампов I-кадров (секунды) через ffprobe.
    """
    cmd = [FFPROBE_BIN, "-select_streams", "v", "-skip_frame", "nokey", "-show_frames",
           "-show_entries", "frame=pkt_pts_time", "-of", "json", str(path)]
    p = _run(cmd)
    data = json.loads(p.stdout or "{}")
    out = []
    for fr in data.get("frames", []):
        t = fr.get("pkt_pts_time")
        if t is None: continue
        try: out.append(float(t))
        except Exception: pass
    return out

def extract_i_frames(src: str | Path, out_dir: str | Path, *, limit: Optional[int] = None) -> List[Path]:
    """
    Вырезает I-кадры: для каждого ts делает отдельный кадр (быстро при малом количестве ключей).
    """
    out_dir = ensure_dir(out_dir)
    ts = i_frame_timestamps(src)
    if limit:
        ts = ts[:limit]
    out = []
    for i, t in enumerate(ts, 1):
        dst = out_dir / f"key_i_{i:04d}.jpg"
        cmd = [FFMPEG_BIN, "-y", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(dst)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out.append(dst)
    return out

def extract_scene_changes(src: str | Path, out_dir: str | Path, *, scene_th: float = 0.3, limit: Optional[int] = None) -> List[Path]:
    """
    Scene-detect: сохраняет кадры при резких изменениях сцены (select=gt(scene,th)).
    """
    out_dir = ensure_dir(out_dir)
    pattern = out_dir / "key_scene_%04d.jpg"
    vf = f"select=gt(scene\\,{scene_th}),showinfo"
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-vf", vf, "-vsync", "vfr", "-q:v", "2", str(pattern)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    frames = sorted(out_dir.glob("key_scene_*.jpg"))
    if limit:
        frames = frames[:limit]
    return frames

def extract_keyframes(src: str | Path, out_dir: str | Path, *, mode: str = "scene", scene_th: float = 0.3, limit: Optional[int] = None) -> List[Path]:
    """
    mode: 'scene' (по умолчанию) или 'i'
    """
    if mode == "i":
        return extract_i_frames(src, out_dir, limit=limit)
    return extract_scene_changes(src, out_dir, scene_th=scene_th, limit=limit)
