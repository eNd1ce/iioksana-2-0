from __future__ import annotations
import os, subprocess
from pathlib import Path
from typing import Dict, Optional, Tuple

from media.ffmpeg_utils import (
    FFMPEG_BIN, loudnorm_two_pass, loudnorm_one_pass, volumedetect,
    convert_audio, extract_audio, ensure_dir
)

def ensure_wav_mono_16k(src: str | Path, dst: Optional[str | Path] = None) -> Path:
    """
    Гарантирует WAV/PCM16 mono 16k. Если dst не указан — создаёт файл рядом с исходным.
    """
    if dst is None:
        dst = Path(src).with_suffix(".wav")
    return convert_audio(src, dst, ar=16000, ac=1, codec="pcm_s16le")

def normalize_loudness(src: str | Path, dst: str | Path, *, target_i: float = -16.0, target_tp: float = -1.5, target_lra: float = 11.0, two_pass: bool = True) -> Path:
    """
    Нормализует громкость EBU R128. По умолчанию — двухпроходный loudnorm.
    """
    dst = Path(dst); ensure_dir(dst.parent)
    if two_pass:
        try:
            return loudnorm_two_pass(src, dst, i=target_i, tp=target_tp, lra=target_lra)
        except Exception:
            pass
    return loudnorm_one_pass(src, dst, i=target_i, tp=target_tp, lra=target_lra)

def quick_gain_to_mean(src: str | Path, dst: str | Path, *, target_mean_db: float = -18.0) -> Path:
    """
    Быстрая нормализация: подгоняем среднюю громкость к target_mean_db по volumedetect.
    Менее качественно, чем loudnorm, но очень быстро.
    """
    metrics = volumedetect(src)
    mean_db = metrics.get("mean_volume", 0.0)
    # нужно поднять/опустить на delta (дБ)
    delta = target_mean_db - mean_db
    dst = Path(dst); ensure_dir(dst.parent)
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-af", f"volume={delta:.2f}dB", "-c:v", "copy", str(dst)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dst

def trim_head_tail_silence(src: str | Path, dst: str | Path, *, threshold_db: float = -35.0, duration_sec: float = 0.3) -> Path:
    """
    Подрезает тишину в начале/конце аудио за счёт silenceremove.
    """
    dst = Path(dst); ensure_dir(dst.parent)
    thr = f"{threshold_db}dB"
    d = f"{duration_sec}"
    af = f"silenceremove=start_periods=1:start_duration={d}:start_threshold={thr},silenceremove=stop_periods=1:stop_duration={d}:stop_threshold={thr}"
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-af", af, "-c:a", "pcm_s16le", "-ac", "1", "-ar", "16000", str(dst)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dst
