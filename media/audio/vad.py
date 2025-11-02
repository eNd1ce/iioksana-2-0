from __future__ import annotations
import os, wave, collections, contextlib, tempfile, subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Generator, Iterable, List, Tuple, Optional

from media.ffmpeg_utils import FFMPEG_BIN, ensure_dir, temp_path

try:
    import webrtcvad  # pip install webrtcvad
except Exception as e:
    webrtcvad = None  # type: ignore

@dataclass
class Frame:
    bytes: bytes
    timestamp: float
    duration: float

def _read_wave(path: str | Path) -> Tuple[bytes, int, float]:
    """Возвращает (pcm16_bytes, sample_rate, duration_sec)."""
    with contextlib.closing(wave.open(str(path), 'rb')) as wf:
        num_channels = wf.getnchannels()
        assert num_channels == 1
        sample_width = wf.getsampwidth()
        assert sample_width == 2
        sample_rate = wf.getframerate()
        assert sample_rate in (8000, 16000, 32000, 48000)
        pcm = wf.readframes(wf.getnframes())
        dur = wf.getnframes() / float(sample_rate)
        return pcm, sample_rate, dur

def _frame_generator(frame_duration_ms: int, audio: bytes, sample_rate: int) -> Generator[Frame, None, None]:
    n = int(sample_rate * (frame_duration_ms / 1000.0) * 2)  # 2 bytes per sample (16-bit)
    offset = 0
    timestamp = 0.0
    duration = (float(n) / sample_rate) / 2.0 * 2  # exact frame length in sec
    while offset + n <= len(audio):
        yield Frame(audio[offset:offset + n], timestamp, duration)
        timestamp += (frame_duration_ms / 1000.0)
        offset += n

def _vad_collector(sample_rate: int, frame_duration_ms: int, padding_ms: int, vad: "webrtcvad.Vad", frames: Iterable[Frame],
                   min_segment_ms: int = 150) -> Generator[Tuple[float, float], None, None]:
    """
    Возвращает интервалы voiced [(start_sec, end_sec), ...]
    Алгоритм из примера WebRTC VAD с кольцевым буфером.
    """
    num_padding_frames = int(padding_ms / frame_duration_ms)
    ring_buffer = collections.deque(maxlen=num_padding_frames)
    triggered = False

    voiced_frames: List[Frame] = []
    start_time: Optional[float] = None

    for frame in frames:
        is_speech = vad.is_speech(frame.bytes, sample_rate)
        if not triggered:
            ring_buffer.append((frame, is_speech))
            num_voiced = len([f for f, speech in ring_buffer if speech])
            if num_voiced > 0.9 * ring_buffer.maxlen:
                # start of speech
                triggered = True
                start_time = ring_buffer[0][0].timestamp
                voiced_frames.extend([f for f, s in ring_buffer])
                ring_buffer.clear()
        else:
            voiced_frames.append(frame)
            ring_buffer.append((frame, is_speech))
            num_unvoiced = len([f for f, speech in ring_buffer if not speech])
            if num_unvoiced > 0.9 * ring_buffer.maxlen:
                # end of speech
                end_time = frame.timestamp + frame.duration
                if start_time is not None:
                    # минимальная длина сегмента
                    if (end_time - start_time) * 1000 >= min_segment_ms:
                        yield (max(0.0, start_time), max(end_time, start_time))
                triggered = False
                ring_buffer.clear()
                voiced_frames = []
    if triggered and voiced_frames:
        start_time = voiced_frames[0].timestamp if voiced_frames else 0.0
        end_time = voiced_frames[-1].timestamp + voiced_frames[-1].duration
        if (end_time - start_time) * 1000 >= min_segment_ms:
            yield (max(0.0, start_time), max(end_time, start_time))

def _ensure_pcm16_mono_16k(src: str | Path) -> Path:
    """
    Конвертирует в WAV PCM16 mono 16k через ffmpeg (подходит для webrtcvad).
    """
    tmp = temp_path(".wav")
    cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(tmp)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return tmp

def detect_voiced_intervals(src: str | Path, *, aggressiveness: int = 2, frame_ms: int = 30, padding_ms: int = 300, min_segment_ms: int = 150) -> List[Tuple[float,float]]:
    """
    Возвращает интервалы речи (секунды) [(start, end), ...]
    """
    if webrtcvad is None:
        raise RuntimeError("webrtcvad не установлен: pip install webrtcvad")
    if aggressiveness < 0 or aggressiveness > 3:
        aggressiveness = 2
    wav = _ensure_pcm16_mono_16k(src)
    try:
        pcm, sr, dur = _read_wave(wav)
        vad = webrtcvad.Vad(aggressiveness)
        frames = list(_frame_generator(frame_ms, pcm, sr))
        intervals = list(_vad_collector(sr, frame_ms, padding_ms, vad, frames, min_segment_ms=min_segment_ms))
        # сливаем близкие интервалы (<100ms)
        merged: List[Tuple[float,float]] = []
        for s,e in intervals:
            if not merged:
                merged.append((s,e)); continue
            ps, pe = merged[-1]
            if s - pe < 0.1:
                merged[-1] = (ps, max(pe, e))
            else:
                merged.append((s,e))
        return merged
    finally:
        try: Path(wav).unlink(missing_ok=True)
        except Exception: pass

def save_segments(src: str | Path, out_dir: str | Path, intervals: List[Tuple[float,float]], *, fmt: str = "wav") -> List[Path]:
    """
    Режет исходный файл по интервалам, сохраняет сегменты.
    """
    out_dir = ensure_dir(out_dir)
    out: List[Path] = []
    for i, (start, end) in enumerate(intervals, 1):
        dst = out_dir / f"seg_{i:03d}.{fmt}"
        dur = max(0.0, end - start)
        cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-ss", f"{start:.3f}", "-t", f"{dur:.3f}"]
        if fmt.lower() == "wav":
            cmd += ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)]
        else:
            cmd += [str(dst)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        out.append(dst)
    return out

def strip_silence(src: str | Path, dst: Optional[str | Path] = None, *, head_tail_pad_ms: int = 100, **vad_kwargs) -> Tuple[Path, List[Tuple[float,float]]]:
    """
    Вырезает тишину: склеивает только voice-интервалы в новый WAV 16k.
    Возвращает (путь_к_новому_файлу, интервалы).
    """
    intervals = detect_voiced_intervals(src, **vad_kwargs)
    if not intervals:
        # нет речи — вернём конвертированный WAV
        wav = _ensure_pcm16_mono_16k(src)
        if dst: Path(wav).replace(dst); return Path(dst), []
        return wav, []

    # добавим небольшой паддинг к каждому интервалу
    pad = max(0, int(head_tail_pad_ms)) / 1000.0
    padded = []
    for s,e in intervals:
        s = max(0.0, s - pad)
        e = max(s, e + pad)
        padded.append((s,e))

    # нарежем временные отрезки и склеим
    tmp_dir = ensure_dir(tempfile.gettempdir())
    parts = []
    for i,(s,e) in enumerate(padded, 1):
        part = temp_path(f"_{i:03d}.wav", dir=tmp_dir)
        dur = max(0.0, e - s)
        cmd = [FFMPEG_BIN, "-y", "-i", str(src), "-ss", f"{s:.3f}", "-t", f"{dur:.3f}", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(part)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        parts.append(part)

    cat_list = temp_path(".txt", dir=tmp_dir)
    cat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in parts), encoding="utf-8")
    out = Path(dst) if dst else temp_path(".wav")
    cmd = [FFMPEG_BIN, "-y", "-f", "concat", "-safe", "0", "-i", str(cat_list), "-c", "copy", str(out)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # cleanup
    for p in parts:
        try: p.unlink(missing_ok=True)
        except Exception: pass
    try: cat_list.unlink(missing_ok=True)
    except Exception: pass

    return out, intervals
