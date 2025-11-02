from __future__ import annotations
import os, json, shlex, subprocess, tempfile, uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

FFMPEG_BIN = os.getenv("FFMPEG_BIN", "ffmpeg")
FFPROBE_BIN = os.getenv("FFPROBE_BIN", "ffprobe")

class FFmpegError(RuntimeError):
    pass

def _run(cmd: List[str], *, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    stdout = subprocess.PIPE if capture else subprocess.DEVNULL
    stderr = subprocess.PIPE if capture else subprocess.DEVNULL
    try:
        proc = subprocess.run(cmd, stdout=stdout, stderr=stderr, check=check, text=True)
        return proc
    except subprocess.CalledProcessError as e:
        raise FFmpegError(f"Command failed: {' '.join(cmd)}\nSTDOUT:\n{e.stdout}\nSTDERR:\n{e.stderr}") from e

def have_ffmpeg() -> bool:
    try:
        _run([FFMPEG_BIN, "-version"], capture=True)
        _run([FFPROBE_BIN, "-version"], capture=True)
        return True
    except Exception:
        return False

def ffprobe_json(path: str | Path) -> Dict[str, Any]:
    p = str(path)
    proc = _run([FFPROBE_BIN, "-v", "error", "-show_format", "-show_streams", "-print_format", "json", p], capture=True)
    return json.loads(proc.stdout or "{}")

def get_duration(path: str | Path) -> float:
    """В секундах (0.0 если не удалось)."""
    try:
        info = ffprobe_json(path)
        dur = info.get("format", {}).get("duration")
        return float(dur) if dur is not None else 0.0
    except Exception:
        return 0.0

def has_audio(path: str | Path) -> bool:
    try:
        info = ffprobe_json(path)
        for s in info.get("streams", []):
            if s.get("codec_type") == "audio":
                return True
        return False
    except Exception:
        return False

def has_video(path: str | Path) -> bool:
    try:
        info = ffprobe_json(path)
        for s in info.get("streams", []):
            if s.get("codec_type") == "video":
                return True
        return False
    except Exception:
        return False

def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p

def temp_path(suffix: str = "", dir: Optional[str | Path] = None) -> Path:
    d = Path(dir) if dir else Path(tempfile.gettempdir())
    d.mkdir(parents=True, exist_ok=True)
    return d / f"ff_{uuid.uuid4().hex}{suffix}"

def extract_audio(src: str | Path, dst: str | Path, *, ar: int = 16000, ac: int = 1, codec: str = "pcm_s16le") -> Path:
    """
    Извлекает аудио в WAV/PCM 16-bit (по умолчанию) из видео/аудио.
    """
    dst = Path(dst)
    ensure_dir(dst.parent)
    cmd = [
        FFMPEG_BIN, "-y", "-i", str(src),
        "-vn", "-ac", str(ac), "-ar", str(ar), "-c:a", codec, str(dst)
    ]
    _run(cmd)
    return dst

def convert_audio(src: str | Path, dst: str | Path, *, ar: int = 16000, ac: int = 1, codec: str = "pcm_s16le") -> Path:
    """
    Преобразует аудио в нужный формат/частоту/каналы.
    """
    dst = Path(dst)
    ensure_dir(dst.parent)
    cmd = [
        FFMPEG_BIN, "-y", "-i", str(src),
        "-ac", str(ac), "-ar", str(ar), "-c:a", codec, str(dst)
    ]
    _run(cmd)
    return dst

def sample_frames(src: str | Path, out_dir: str | Path, *, fps: Optional[float] = None, every_sec: Optional[float] = None, limit: Optional[int] = None) -> List[Path]:
    """
    Сэмплирует кадры из видео:
      - fps=N   : N кадров в секунду
      - every_sec=S: один кадр каждые S секунд (fps = 1/S)
    """
    out_dir = ensure_dir(out_dir)
    if every_sec and not fps:
        fps = max(0.1, 1.0 / max(0.1, float(every_sec)))
    fps = fps or 1.0
    pattern = out_dir / "frame-%06d.jpg"
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-vf", f"fps={fps}", str(pattern)]
    _run(cmd)
    frames = sorted(out_dir.glob("frame-*.jpg"))
    if limit:
        frames = frames[:limit]
    return frames

def concat_videos(inputs: List[str | Path], dst: str | Path, *, reencode: bool = False) -> Path:
    """
    Склеивает видео. По умолчанию пытается без перекодирования (-c copy).
    Если контейнер/кодеки не совместимы, включи reencode=True.
    """
    tmp_list = temp_path(".txt", dir=Path(dst).parent)
    tmp_list.write_text("\n".join(f"file '{Path(x).as_posix()}'" for x in inputs), encoding="utf-8")
    dst = Path(dst)
    ensure_dir(dst.parent)
    if not reencode:
        cmd = [FFMPEG_BIN, "-y", "-f", "concat", "-safe", "0", "-i", str(tmp_list), "-c", "copy", str(dst)]
        try:
            _run(cmd)
            return dst
        except FFmpegError:
            pass
    # reencode
    cmd = [FFMPEG_BIN, "-y", "-f", "concat", "-safe", "0", "-i", str(tmp_list), "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart", str(dst)]
    _run(cmd)
    return dst

def cut_media(src: str | Path, dst: str | Path, start: float, end: float, *, reencode_audio: bool = False, reencode_video: bool = False) -> Path:
    """
    Вырезает фрагмент по времени (секунды). Для точных резок может понадобиться reencode_*.
    """
    dst = Path(dst); ensure_dir(dst.parent)
    dur = max(0.0, end - start)
    args = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}"]
    vcodec = "copy" if not reencode_video else "libx264"
    acodec = "copy" if not reencode_audio else "aac"
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), *args, "-c:v", vcodec, "-c:a", acodec, str(dst)]
    _run(cmd)
    return dst

def loudnorm_two_pass(src: str | Path, dst: str | Path, *, i: float = -16.0, tp: float = -1.5, lra: float = 11.0) -> Path:
    """
    Нормализация громкости EBU R128 (двухпроходная loudnorm).
    """
    # pass1
    cmd1 = [
        FFMPEG_BIN, "-hide_banner", "-nostats", "-y",
        "-i", str(src),
        "-af", f"loudnorm=I={i}:TP={tp}:LRA={lra}:print_format=json",
        "-f", "null", "-"
    ]
    proc = _run(cmd1, capture=True)
    # найдём последний объект JSON в stderr/stdout
    stream = (proc.stderr or "") + (proc.stdout or "")
    js = "{}"
    last = stream.rfind("{")
    if last >= 0:
        js = stream[last:]
    try:
        stats = json.loads(js)
    except Exception:
        # fallback: one-pass loudnorm
        return loudnorm_one_pass(src, dst, i=i, tp=tp, lra=lra)

    # pass2
    def g(k: str, default: float = 0.0):
        v = stats.get(k, default)
        try: return float(v)
        except Exception: return default

    measured_I = g("input_i", -23.0)
    measured_TP = g("input_tp", -2.0)
    measured_LRA = g("input_lra", 7.0)
    measured_thresh = g("input_thresh", -30.0)
    offset = g("target_offset", 0.0)

    af2 = (
        f"loudnorm=I={i}:TP={tp}:LRA={lra}:"
        f"measured_I={measured_I}:measured_TP={measured_TP}:"
        f"measured_LRA={measured_LRA}:measured_thresh={measured_thresh}:"
        f"offset={offset}:linear=true:print_format=summary"
    )
    dst = Path(dst); ensure_dir(dst.parent)
    cmd2 = [FFMPEG_BIN, "-y", "-i", str(src), "-af", af2, "-c:v", "copy", str(dst)]
    _run(cmd2)
    return dst

def loudnorm_one_pass(src: str | Path, dst: str | Path, *, i: float = -16.0, tp: float = -1.5, lra: float = 11.0) -> Path:
    dst = Path(dst); ensure_dir(dst.parent)
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-af", f"loudnorm=I={i}:TP={tp}:LRA={lra}", "-c:v", "copy", str(dst)]
    _run(cmd)
    return dst

def volumedetect(src: str | Path) -> Dict[str, float]:
    """
    Возвращает примерные метрики громкости из volumedetect: mean_volume, max_volume (в dB).
    """
    cmd = [FFMPEG_BIN, "-hide_banner", "-nostats", "-i", str(src), "-af", "volumedetect", "-f", "null", "-"]
    proc = _run(cmd, capture=True)
    out = (proc.stderr or "") + (proc.stdout or "")
    mean_db, max_db = None, None
    for line in out.splitlines():
        line = line.strip()
        if "mean_volume:" in line:
            try: mean_db = float(line.rsplit(":",1)[1].strip().split()[0])
            except Exception: pass
        if "max_volume:" in line:
            try: max_db = float(line.rsplit(":",1)[1].strip().split()[0])
            except Exception: pass
    return {"mean_volume": mean_db if mean_db is not None else 0.0,
            "max_volume":  max_db if max_db is not None else 0.0}
