from __future__ import annotations
import os, sys, json, time
from pathlib import Path
from typing import List, Dict, Optional, Tuple

from media.ffmpeg_utils import extract_audio, convert_audio, has_video, temp_path, ensure_dir
from media.audio.vad import strip_silence
from media.audio.normalize import normalize_loudness, ensure_wav_mono_16k

# ENV:
# STT_BACKEND=faster|whisper (auto по умолчанию)
# STT_MODEL=medium (для faster-whisper: tiny/base/small/medium/large-v3, для whisper: small/medium/large)
# STT_DEVICE=auto|cpu|cuda
# STT_COMPUTE_TYPE=int8 (для faster-whisper: int8|int8_float16|float16|float32)
# STT_LANGUAGE=auto|ru|uk|en|...  (whisper умеет auto)
# VAD_LEVEL=2 (0..3), VAD_PAD_MS=100, VAD_MIN_SEG_MS=150
# LOUDNORM_TWO_PASS=1 (0/1)
# MODELS_DIR=/mnt/d/iioksana/models

def _env(k: str, d: str) -> str:
    return os.getenv(k, d)

def _decide_device() -> str:
    dev = _env("STT_DEVICE", "auto")
    if dev != "auto":
        return dev
    # простая эвристика: если CUDA доступна — используем cuda
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"

def _prepare_audio(src: str | Path) -> Tuple[Path, List[Tuple[float,float]]]:
    """
    1) Если видео — извлечь аудио
    2) Привести к WAV 16k mono
    3) VAD-обрезка тишины
    4) Нормализация громкости (EBU R128)
    """
    src = Path(src)
    work_wav = temp_path(".wav")
    if has_video(src):
        work_wav = extract_audio(src, work_wav, ar=16000, ac=1, codec="pcm_s16le")
    else:
        work_wav = ensure_wav_mono_16k(src, dst=work_wav)

    # VAD
    vad_level = int(_env("VAD_LEVEL", "2"))
    vad_pad   = int(_env("VAD_PAD_MS", "100"))
    vad_min   = int(_env("VAD_MIN_SEG_MS", "150"))
    trimmed_wav, intervals = strip_silence(
        work_wav,
        head_tail_pad_ms=vad_pad,
        aggressiveness=vad_level,
        min_segment_ms=vad_min
    )

    # Loudnorm
    two_pass = _env("LOUDNORM_TWO_PASS","1") == "1"
    norm_wav = temp_path(".wav")
    norm_wav = normalize_loudness(trimmed_wav, norm_wav, two_pass=two_pass)

    return norm_wav, intervals

def _transcribe_faster(path: str | Path, *, language: str, model_name: str, device: str, compute_type: str, models_dir: str) -> Dict:
    from faster_whisper import WhisperModel
    # download_root → на диск D
    model = WhisperModel(model_name, device=device, compute_type=compute_type, download_root=models_dir)
    # Если language == "auto", дадим модели самой определить (передаём None)
    lang = None if language == "auto" else language
    segments, info = model.transcribe(str(path), beam_size=5, vad_filter=False, language=lang)
    out_segments = []
    for seg in segments:
        out_segments.append({
            "start": float(seg.start),
            "end": float(seg.end),
            "text": seg.text.strip()
        })
    return {
        "language": info.language if hasattr(info, "language") else lang or "auto",
        "duration": float(info.duration) if hasattr(info, "duration") else 0.0,
        "segments": out_segments,
        "text": " ".join(s["text"] for s in out_segments).strip()
    }

def _transcribe_whisper(path: str | Path, *, language: str, model_name: str, device: str, models_dir: str) -> Dict:
    import whisper  # openai-whisper
    # openai-whisper сам тянет модели в ~/.cache, переопределим на D:
    os.environ.setdefault("XDG_CACHE_HOME", "/mnt/d/iioksana/.cache")
    mdl = whisper.load_model(model_name, device="cuda" if device=="cuda" else "cpu", download_root=models_dir)
    kwargs = {}
    if language != "auto":
        kwargs["language"] = language
    res = mdl.transcribe(str(path), **kwargs)
    segs = []
    for s in res.get("segments", []):
        segs.append({"start": float(s.get("start",0)), "end": float(s.get("end",0)), "text": (s.get("text","") or "").strip()})
    return {
        "language": (res.get("language") or language or "auto"),
        "duration": float(res.get("duration") or 0.0),
        "segments": segs,
        "text": (res.get("text") or "").strip()
    }

def transcribe(src: str | Path) -> Dict:
    """
    Основной вход: готовит аудио и гоняет STT.
    Возвращает JSON: {language, duration, segments[], text, preprocessing:{...}}
    """
    t0 = time.time()
    norm_wav, intervals = _prepare_audio(src)

    backend = _env("STT_BACKEND","auto").lower()
    model_name = _env("STT_MODEL", "medium")
    device = _decide_device()
    compute_type = _env("STT_COMPUTE_TYPE", "int8")
    language = _env("STT_LANGUAGE","auto")
    models_dir = _env("MODELS_DIR","/mnt/d/iioksana/models")

    # Если бекенд не указан — пробуем faster-whisper, иначе whisper
    result = {}
    err = None
    if backend in ("auto","faster"):
        try:
            result = _transcribe_faster(norm_wav, language=language, model_name=model_name, device=device, compute_type=compute_type, models_dir=models_dir)
        except Exception as e:
            err = e
            if backend == "faster":
                raise
            # fallback на whisper
            try:
                result = _transcribe_whisper(norm_wav, language=language, model_name=("medium" if model_name=="medium" else model_name), device=device, models_dir=models_dir)
            except Exception as e2:
                raise RuntimeError(f"STT failed: faster_whisper: {err}; whisper: {e2}") from e2
    else:
        # Только whisper
        result = _transcribe_whisper(norm_wav, language=language, model_name=model_name, device=device, models_dir=models_dir)

    dt = time.time() - t0
    return {
        **result,
        "preprocessing": {
            "intervals": intervals,
            "device": device,
            "backend": "faster" if "segments" in result else "whisper",
        },
        "elapsed_sec": round(dt, 3)
    }

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python -m domain.pipelines.stt_pipeline <path_to_audio_or_video>")
        sys.exit(1)
    src = sys.argv[1]
    out = transcribe(src)
    print(json.dumps(out, ensure_ascii=False, indent=2))
