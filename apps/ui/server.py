from __future__ import annotations
def _read_env():
    path = ROOT / ".env"
    d = {}
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1); d[k]=v
    return d

def _write_env(updates: dict):
    d = _read_env()
    for k, v in (updates or {}).items(): d[k]=str(v)
    (ROOT / ".env").write_text("".join(f"{k}={d[k]}\\n" for k in d), encoding="utf-8")
    return True

def _python_exe():
    venv_py = ROOT / ".venv" / "bin" / "python"
    return str(venv_py if venv_py.exists() else sys.executable)

def _proc_alive(pid:int)->bool:
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False
import os, re, json, asyncio, signal, subprocess, shlex, threading
from pathlib import Path
from typing import Dict, Any, Optional

from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape

# --- константы/пути ---
ROOT = Path("/mnt/d/iioksana")

import subprocess, sys, signal, os
BOT_PROC = None
RUN_DIR = ROOT / "run"
RUN_DIR.mkdir(parents=True, exist_ok=True)
BOT_PID_FILE = RUN_DIR / "bot.pid"

ENV_PATH = ROOT / ".env"
LOGS_DIR = ROOT / "logs"
SESS_DIR = ROOT / "sessions"
LOGS_DIR.mkdir(parents=True, exist_ok=True)
SESS_DIR.mkdir(parents=True, exist_ok=True)

BOT_PID = LOGS_DIR / "bot.pid"
WORKER_PID = LOGS_DIR / "worker.pid"

# --- FastAPI / Jinja ---
app = FastAPI(title="iioksana UI", docs_url=None, redoc_url=None)
# === download task queue (do not remove) BEGIN ===
import threading
MODEL_TASKS = globals().get("MODEL_TASKS", {})
_TASK_COUNTER = globals().get("_TASK_COUNTER", 0)
_TASK_LOCK = globals().get("_TASK_LOCK", threading.Lock())
# === download task queue (do not remove) END ===

# === core helpers (do not remove) BEGIN ===
from fastapi import Request, Form
from fastapi.responses import JSONResponse

def _read_env():
    path = ROOT / ".env"
    d = {}
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                d[k] = v
    return d

def _write_env(updates: dict):
    d = _read_env()
    for k, v in (updates or {}).items():
        d[k] = str(v)
    (ROOT / ".env").write_text("".join([f"{k}={d[k]}\\n" for k in d]), encoding="utf-8")
    return True

def _val(form: dict, env: dict, *keys, cast=None, default=None):
    """
    Берём значение по ключам сперва из form, затем из env.
    Пустые строки игнорируем. При необходимости применяем cast.
    """
    form = form or {}
    env  = env  or {}
    for k in keys:
        v = form.get(k)
        if v is not None and str(v).strip() != "":
            try:
                return cast(v) if cast else v
            except Exception:
                return v
    for k in keys:
        v = env.get(k)
        if v is not None and str(v).strip() != "":
            try:
                return cast(v) if cast else v
            except Exception:
                return v
    return default
# === core helpers (do not remove) END ===

# --- helpers & defaults injected ---
from fastapi import Request, Form
from fastapi.responses import JSONResponse

def _read_env():
    path = ROOT / ".env"
    d = {}
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if "=" in ln and not ln.strip().startswith("#"):
                k, v = ln.split("=", 1)
                d[k] = v
    return d

def _write_env(updates: dict):
    d = _read_env()
    for k, v in (updates or {}).items():
        d[k] = str(v)
    # NB: экранированный \n в f-строке
    (ROOT / ".env").write_text("".join([f"{k}={d[k]}\\n" for k in d]), encoding="utf-8")
    return True

# дефолтный пул моделей (можно редактировать)
POOL_MODELS = [
    {
        "name": "Mistral 7B Instruct v0.2 • Q4_K_M (~4GB)",
        "repo_id": "TheBloke/Mistral-7B-Instruct-v0.2-GGUF",
        "filename": "mistral-7b-instruct-v0.2.Q4_K_M.gguf",
        "notes": "Apache-2.0; хороший базовый выбор"
    },
    {
        "name": "OpenHermes 2.5 Mistral 7B • Q4_K_M (~4GB)",
        "repo_id": "TheBloke/OpenHermes-2.5-Mistral-7B-GGUF",
        "filename": "openhermes-2.5-mistral-7b.Q4_K_M.gguf",
        "notes": "инструкционная; дружественные ответы"
    },
    {
        "name": "Phi-2 • Q4_K_M (~2GB)",
        "repo_id": "TheBloke/phi-2-GGUF",
        "filename": "phi-2.Q4_K_M.gguf",
        "notes": "лёгкая; не SOTA, но быстрая"
    },
]
# --- end injected ---

app.mount("/static", StaticFiles(directory=str(ROOT / "apps/ui/static")), name="static")
jinja_env = Environment(
    loader=FileSystemLoader(str(ROOT / "apps/ui/templates")),
    autoescape=select_autoescape(["html"]),
)

# --- утилиты работы с .env ---
def load_env() -> Dict[str, str]:
    kv: Dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if not line or line.strip().startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip()
    return kv

def save_env(update: Dict[str, str]) -> None:
    cur = load_env()
    cur.update({k: v for k, v in update.items() if v is not None})
    # гарантируем нужные каталоги на D
    for d in ("blobs","sessions","models","logs",".cache"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    # normalize bools
    for k in list(cur.keys()):
        if isinstance(cur[k], bool):
            cur[k] = "1" if cur[k] else "0"
    lines = [f"{k}={cur[k]}" for k in sorted(cur.keys())]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")

def mask(s: Optional[str]) -> str:
    if not s:
        return ""
    return s[:3] + "…" + s[-3:] if len(s) > 7 else "•••"

# --- проверки окружения ---
def which(cmd: str) -> Optional[str]:
    from shutil import which as _w
    return _w(cmd)

def check_ffmpeg(env: Dict[str, str]) -> Dict[str, Any]:
    bin_ff = env.get("FFMPEG_BIN") or which("ffmpeg")
    bin_fp = env.get("FFPROBE_BIN") or which("ffprobe")
    ok_ff = False; ok_fp = False
    ver_ff = ver_fp = ""
    try:
        if bin_ff:
            ver_ff = subprocess.check_output([bin_ff, "-version"], stderr=subprocess.STDOUT, text=True, timeout=3).splitlines()[0]
            ok_ff = True
    except Exception: pass
    try:
        if bin_fp:
            ver_fp = subprocess.check_output([bin_fp, "-version"], stderr=subprocess.STDOUT, text=True, timeout=3).splitlines()[0]
            ok_fp = True
    except Exception: pass
    return {"ok_ffmpeg": ok_ff, "ok_ffprobe": ok_fp, "ffmpeg": bin_ff, "ffprobe": bin_fp, "ver_ffmpeg": ver_ff, "ver_ffprobe": ver_fp}

def check_tesseract(env: Dict[str, str]) -> Dict[str, Any]:
    bin_ts = env.get("TESSERACT_BIN") or which("tesseract")
    ok = False; ver=""
    try:
        if bin_ts:
            ver = subprocess.check_output([bin_ts, "--version"], stderr=subprocess.STDOUT, text=True, timeout=3).splitlines()[0]
            ok = True
    except Exception: pass
    return {"ok": ok, "bin": bin_ts, "ver": ver}

def check_qdrant(env: Dict[str, str]) -> Dict[str, Any]:
    import requests
    url = (env.get("QDRANT_URL") or "http://127.0.0.1:6333").rstrip("/")
    try:
        r = requests.get(url + "/readyz", timeout=2)
        return {"ok": r.status_code == 200, "url": url, "code": r.status_code}
    except Exception as e:
        return {"ok": False, "url": url, "err": str(e)}

def check_postgres(env: Dict[str, str]) -> Dict[str, Any]:
    import psycopg2, urllib.parse as up
    dsn = env.get("DATABASE_URL", "")
    if dsn.startswith("postgresql+psycopg2:"):
        dsn = dsn.replace("postgresql+psycopg2:", "postgresql:")
    try:
        conn = psycopg2.connect(dsn, connect_timeout=2)
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        _ = cur.fetchone()
        cur.close(); conn.close()
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "err": str(e)}

def pid_running(pid_path: Path) -> bool:
    try:
        if not pid_path.exists(): return False
        pid = int(pid_path.read_text().strip())
        os.kill(pid, 0)
        return True
    except Exception:
        return False

# --- управление процессами (старт/стоп) ---
def _spawn(cmd: str, pid_file: Path):
    if pid_running(pid_file):
        return
    with open(LOGS_DIR / (pid_file.stem + ".out.log"), "ab") as out, open(LOGS_DIR / (pid_file.stem + ".err.log"), "ab") as err:
        proc = subprocess.Popen(shlex.split(cmd), cwd=str(ROOT), stdout=out, stderr=err, env={**os.environ})
        pid_file.write_text(str(proc.pid))

def _stop(pid_file: Path):
    if not pid_file.exists(): return
    try:
        pid = int(pid_file.read_text().strip())
        os.kill(pid, signal.SIGTERM)
    except Exception:
        pass
    try: pid_file.unlink()
    except: pass

# --- Telegram StringSession через веб-формы ---
_TMP_SESSION = LOGS_DIR / "ui_session_tmp.json"

async def _send_code(api_id: int, api_hash: str, phone: str) -> Dict[str, Any]:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    client = TelegramClient(StringSession(), api_id, api_hash)
    await client.connect()
    sent = await client.send_code_request(phone)
    sess = client.session.save()
    await client.disconnect()
    data = {"session": sess, "phone": phone, "phone_code_hash": getattr(sent, "phone_code_hash", None)}
    _TMP_SESSION.write_text(json.dumps(data), encoding="utf-8")
    return {"phone_code_hash": data["phone_code_hash"]}
async def _confirm_code(api_id: int, api_hash: str, code: str, password: Optional[str]) -> Dict[str, Any]:
    from telethon import TelegramClient, errors
    from telethon.sessions import StringSession
    if not _TMP_SESSION.exists():
        return {"ok": False, "err": "нет активного запроса кода"}
    data = json.loads(_TMP_SESSION.read_text(encoding="utf-8"))
    phone = data.get("phone")
    sess = data.get("session")
    pch = data.get("phone_code_hash")
    client = TelegramClient(StringSession(sess), api_id, api_hash)
    await client.connect()
    try:
        # ВАЖНО: передаём phone_code_hash, иначе Telethon ругается
        await client.sign_in(phone=phone, code=code, phone_code_hash=pch)
    except errors.SessionPasswordNeededError:
        if not password:
            await client.disconnect()
            return {"ok": False, "err": "нужен пароль 2FA"}
        await client.sign_in(password=password)
    me = await client.get_me()
    final = client.session.save()
    await client.disconnect()
    _TMP_SESSION.unlink(missing_ok=True)
    return {"ok": True, "session": final, "user": getattr(me, "username", None), "user_id": getattr(me, "id", None)}

@app.get("/", response_class=HTMLResponse)
def index(req: Request):
    env = load_env()
    ff = check_ffmpeg(env)
    ts = check_tesseract(env)
    pg = check_postgres(env)
    qd = check_qdrant(env)
    ctx = {
        "env": env,
        "ff": ff,
        "ts": ts,
        "pg": pg,
        "qd": qd,
        "bot_running": pid_running(BOT_PID),
        "worker_running": pid_running(WORKER_PID),
        "mask": mask,
    }
    tpl = jinja_env.get_template("index.html")
    return tpl.render(**ctx)

@app.post("/save", response_class=RedirectResponse)
def save(
    req: Request,
    TELEGRAM_API_ID: str = Form(""),
    TELEGRAM_API_HASH: str = Form(""),
    TELEGRAM_BOT_TOKEN: str = Form(""),
    TELEGRAM_PHONE: str = Form(""),
    TG_SESSION_NAME: str = Form("iioksana"),
    DATABASE_URL: str = Form(""),
    QDRANT_URL: str = Form("http://127.0.0.1:6333"),
    USE_QDRANT: str = Form("1"),
    PHOTO_OCR: str = Form("1"),
    PHOTO_CAPTION: str = Form("1"),
    GIF_CAPTION: str = Form("1"),
    VIDEO_KEYFRAMES: str = Form("scene"),
    VIDEO_FRAMES: str = Form("6"),
    VIDEO_STT: str = Form("0"),
):
    upd = {
        "TELEGRAM_API_ID": TELEGRAM_API_ID.strip(),
        "TELEGRAM_API_HASH": TELEGRAM_API_HASH.strip(),
        "TELEGRAM_BOT_TOKEN": TELEGRAM_BOT_TOKEN.strip(),
        "TELEGRAM_PHONE": TELEGRAM_PHONE.strip(),
        "TG_SESSION_NAME": (TG_SESSION_NAME.strip() or "iioksana"),
        "DATABASE_URL": DATABASE_URL.strip() or "",
        "QDRANT_URL": QDRANT_URL.strip() or "http://127.0.0.1:6333",
        "USE_QDRANT": "1" if USE_QDRANT in ("1","true","on") else "0",
        "PHOTO_OCR": "1" if PHOTO_OCR in ("1","true","on") else "0",
        "PHOTO_CAPTION": "1" if PHOTO_CAPTION in ("1","true","on") else "0",
        "GIF_CAPTION": "1" if GIF_CAPTION in ("1","true","on") else "0",
        "VIDEO_KEYFRAMES": VIDEO_KEYFRAMES,
        "VIDEO_FRAMES": VIDEO_FRAMES,
        "VIDEO_STT": "1" if VIDEO_STT in ("1","true","on") else "0",
        # базовые пути на D:
        "ROOT_DIR": str(ROOT),
        "BLOBS_DIR": str(ROOT / "blobs"),
        "SESSIONS_DIR": str(ROOT / "sessions"),
        "MODELS_DIR": str(ROOT / "models"),
        "LOGS_DIR": str(ROOT / "logs"),
        "PIP_CACHE_DIR": str(ROOT / ".cache" / "pip"),
        "HF_HOME": str(ROOT / ".cache" / "hf"),
        "TRANSFORMERS_CACHE": str(ROOT / ".cache" / "hf"),
        "SENTENCE_TRANSFORMERS_HOME": str(ROOT / ".cache" / "sentencetransformers"),
    }
    _write_env(upd)
    return JSONResponse({"ok": True})

@app.post("/session/request")
async def session_request(request: Request):
    try:
        form = dict((await request.form()).items())
    except Exception:
        form = {}
    env = _read_env()
    api_id   = _val(form, env, "API_ID","api_id", cast=int)
    api_hash = _val(form, env, "API_HASH","api_hash")
    phone    = _val(form, env, "PHONE","phone")
    if not api_id or not api_hash or not phone:
        return JSONResponse({"ok": False, "err": "API_ID, API_HASH, PHONE required"}, status_code=400)
    res = await _send_code(api_id, api_hash, phone)
    return JSONResponse({"ok": True, **res})
@app.post("/session/confirm")
async def session_confirm(request: Request):
    # читаем поля формы (могут прийти как из верхней карточки, так и из блока "Создать StringSession")
    try:
        form = dict((await request.form()).items())
    except Exception:
        form = {}

    env = _read_env()
    api_id   = _val(form, env, "API_ID","api_id", cast=int)
    api_hash = _val(form, env, "API_HASH","api_hash")
    code     = _val(form, env, "CODE","code")
    pwd      = _val(form, env, "PASSWORD","password")

    if not api_id or not api_hash or not code:
        return JSONResponse({"ok": False, "err": "API_ID, API_HASH, CODE required"}, status_code=400)

    res = await _confirm_code(api_id, api_hash, code, pwd)

    # если успех — сохраняем сразу ВСЁ: API_ID, API_HASH и TG_STRING_SESSION
    if res.get("ok") and res.get("session"):
        env["API_ID"] = str(api_id)
        env["API_HASH"] = api_hash
        env["TG_STRING_SESSION"] = res["session"]
        _write_env(env)

    return JSONResponse(res)
@app.post("/bot/start")
def bot_start():
    # если уже запущен — вернем статус
    if BOT_PID_FILE.exists():
        try:
            pid = int(BOT_PID_FILE.read_text().strip())
            if _proc_alive(pid):
                return JSONResponse({"ok": True, "status": "running", "pid": pid})
        except Exception:
            pass

    env = os.environ.copy()
    env.update(_read_env())

    cmd = [_python_exe(), "-m", "apps.bot.bot_main"]
    proc = subprocess.Popen(cmd, cwd=str(ROOT), env=env)

    BOT_PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    return JSONResponse({"ok": True, "status": "started", "pid": proc.pid})
@app.post("/bot/stop")
def bot_stop():
    if not BOT_PID_FILE.exists():
        return JSONResponse({"ok": True, "status": "stopped"})
    try:
        pid = int(BOT_PID_FILE.read_text().strip())
        if _proc_alive(pid):
            os.kill(pid, signal.SIGTERM)
        BOT_PID_FILE.unlink(missing_ok=True)
        return JSONResponse({"ok": True, "status": "stopped"})
    except Exception as e:
        return JSONResponse({"ok": False, "err": str(e)}, status_code=500)
@app.post("/worker/start")
def worker_start():
    python = str((ROOT / ".venv" / "bin" / "python").resolve())
    cmd = f'{python} -m apps.workers.queue_worker'
    _spawn(cmd, WORKER_PID)
    return JSONResponse({"ok": True})

@app.post("/worker/stop")
def worker_stop():
    _stop(WORKER_PID)
    return JSONResponse({"ok": True})

@app.post("/llm/save")
def llm_save(
    LLM_MODE: str = Form(...),
    OPENAI_API_KEY: str = Form(""),
    OPENAI_BASE_URL: str = Form(""),
    OPENAI_MODEL: str = Form("gpt-4o-mini"),
    OLLAMA_BASE_URL: str = Form("http://127.0.0.1:11434"),
    OLLAMA_MODEL: str = Form("llama3.1:8b-instruct"),
):
    mode = (LLM_MODE or "openai").lower()
    if mode not in ("openai","llama_cpp"):
        return JSONResponse({"ok": False, "err": "LLM_MODE must be openai or llama_cpp"})
    # строгий “или/или”: при openai — чистим llama_cpp; при llama_cpp — чистим openai
    if mode == "openai":
        upd = {
            "LLM_MODE": "openai",
            "OPENAI_API_KEY": (OPENAI_API_KEY or "").strip(),
            "OPENAI_BASE_URL": (OPENAI_BASE_URL or "").strip(),
            "OPENAI_MODEL": (OPENAI_MODEL or "gpt-4o-mini").strip(),
            "OLLAMA_MODEL": "",
        }
    else:
        upd = {
            "LLM_MODE": "llama_cpp",
            "OLLAMA_BASE_URL": (OLLAMA_BASE_URL or "http://127.0.0.1:11434").strip(),
            "OLLAMA_MODEL": (OLLAMA_MODEL or "llama3.1:8b-instruct").strip(),
            "OPENAI_API_KEY": "",
        }
    _write_env(upd)
    return JSONResponse({"ok": True})

@app.get("/llm/pool/list")
def llm_pool_list():
    items = globals().get("POOL_MODELS", [])
    return JSONResponse({"ok": True, "items": items})
@app.post("/llm/pool/download")
def llm_pool_download(repo_id: str = Form(...), filename: str = Form(...)):
    from huggingface_hub import hf_hub_download
    import os
    rid = (repo_id or "").strip()
    fn  = (filename or "").strip()
    if not rid or not fn:
        return JSONResponse({"ok": False, "err": "repo_id/filename empty"}, status_code=400)

    safe = rid.replace("/", "__")
    dest = ROOT / "models" / safe
    dest.mkdir(parents=True, exist_ok=True)

    global _TASK_COUNTER, MODEL_TASKS, _TASK_LOCK
    with _TASK_LOCK:
        _TASK_COUNTER += 1
        task_id = f"t{_TASK_COUNTER}"
        MODEL_TASKS[task_id] = {"status": "queued"}

    def _job():
        MODEL_TASKS[task_id] = {"status": "downloading"}
        try:
            local_path = hf_hub_download(
                repo_id=rid,
                filename=fn,
                local_dir=str(dest),
                local_dir_use_symlinks=False,
                resume_download=True,
                token=os.getenv("HF_TOKEN") or None,
            )
            MODEL_TASKS[task_id] = {"status": "done", "path": local_path}
        except Exception as e:
            MODEL_TASKS[task_id] = {"status": "error", "err": str(e)}

    threading.Thread(target=_job, daemon=True).start()
    return JSONResponse({"ok": True, "task_id": task_id})
@app.get("/llm/pool/task")
def llm_pool_task(id: str):
    info = MODEL_TASKS.get(id)
    if not info:
        return JSONResponse({"ok": False, "err": "unknown task"}, status_code=404)
    return JSONResponse({"ok": True, **info})
@app.post("/llm/llama/apply")
def llm_llama_apply(
    model_path: str = Form(...),
    n_ctx: str = Form("4096"),
    n_threads: str = Form("0"),
    n_gpu_layers: str = Form("0"),
    chat_format: str = Form("auto"),
):
    mp = (model_path or "").strip()
    if not mp or not Path(mp).exists():
        return JSONResponse({"ok": False, "err": "model file not found"})
    upd = {
        "LLM_MODE": "llama_cpp",
        "LLAMA_CPP_MODEL_PATH": mp,
        "LLAMA_CPP_N_CTX": (n_ctx or "4096"),
        "LLAMA_CPP_N_THREADS": (n_threads or "0"),
        "LLAMA_CPP_N_GPU_LAYERS": (n_gpu_layers or "0"),
        "LLAMA_CPP_CHAT_FORMAT": (chat_format or "auto"),
        "OPENAI_API_KEY": "",  # строгий либо/либо
    }
    _write_env(upd)
    return JSONResponse({"ok": True, "applied": mp})

@app.get("/llm/llama/scan")
def llm_llama_scan():
    root = Path(os.getenv("MODELS_DIR","/mnt/d/iioksana/models"))
    found = []
    for pth in root.rglob("*.gguf"):
        try:
            found.append(str(pth))
        except Exception:
            pass
        if len(found) > 2000:
            break
    return JSONResponse({"ok": True, "items": sorted(found)})

# ---- helpers (env) -----------------------------------------------------------
def _write_env(updates: dict):
    path = ROOT / ".env"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    kv = {}
    for ln in lines:
        if "=" in ln and not ln.strip().startswith("#"):
            k,v = ln.split("=",1); kv[k]=v
    kv.update({k:str(v) for k,v in updates.items()})
    new = "".join(f"{k}={kv[k]}\n" for k in kv)
    path.write_text(new, encoding="utf-8")
    return True

@app.post("/save")
async def save_env(request: Request):
    # принимаем либо form-data, либо JSON
    try:
        try:
            form = dict((await request.form()).items())
        except Exception:
            form = await request.json()
    except Exception:
        form = {}
    _write_env(form)
    return JSONResponse({"ok": True})

@app.get("/bot/status")
def bot_status():
    if BOT_PID_FILE.exists():
        try:
            pid = int(BOT_PID_FILE.read_text().strip())
            if _proc_alive(pid):
                return JSONResponse({"ok": True, "status": "running", "pid": pid})
        except Exception:
            pass
    return JSONResponse({"ok": True, "status": "stopped"})
