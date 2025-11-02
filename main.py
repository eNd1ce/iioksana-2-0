# main.py — GUI + Telethon в одном процессе. Пишет .env и запускает бота.
import os, signal, threading, asyncio
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

# дефолты (всё на D:)
DEFAULTS = {
    "PROJECT_ROOT": "/mnt/d/iioksana",
    "API_ID": "",
    "API_HASH": "",
    "TG_BOT_TOKEN": "",
    "DATA_ROOT": "/mnt/d/iioksana-data",
    "SESSION_PATH": "/mnt/d/iioksana-data/sessions/bot.session",
    "BLOB_DIR": "/mnt/d/iioksana-data/blobs",
    "LLAMA_MODEL_PATH": "/mnt/d/iioksana-data/models/llama.gguf",
    "WHISPER_MODEL": "medium",
    "WHISPER_DEVICE": "auto",
    "TESS_LANG": "rus+ukr+eng",
    "USE_WORKERS": "1",
    "REDIS_URL": "redis://127.0.0.1:6379/0",
    "QUEUE_NAMES": "iioksana,default",
    "WORKER_NAME": "iioksana-worker",
    "RQ_BURST": "0",
    "SCHED_TZ": "Europe/Kyiv",
    "SCHED_QUEUE": "iioksana",
    "LOG_LEVEL": "INFO",
    "METRICS_ADDR": "127.0.0.1",
    "METRICS_PORT": "9108",
    "DB_ENABLED": "0",
    "USE_OPENAI": "1",
    "OPENAI_BASE_URL": "https://api.openai.com/v1",
    "OPENAI_MODEL": "gpt-4o-mini",
    "OPENAI_API_KEY": "",
}

def require_on_d(p: str) -> bool: return str(p).startswith("/mnt/d/")

def write_env_file(env: dict, path: Path):
    lines = []
    for k, v in env.items():
        if v is None: v = ""
        lines.append(f'{k}={v}')
    path.write_text("\n".join(lines)+"\n", encoding="utf-8")

class BotRunner:
    def __init__(self, log_sink):
        self._thread = None
        self._stop_evt = threading.Event()
        self._running = False
        self._log = log_sink

    def start(self, env: dict):
        if self._running:
            self._log("[runner] уже запущен"); return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._thread_main, args=(env,), daemon=True)
        self._thread.start(); self._running = True

    def stop(self):
        if not self._running:
            self._log("[runner] не запущен"); return
        self._log("[runner] запрошена остановка…")
        self._stop_evt.set()
        if self._thread: self._thread.join(timeout=10)
        self._running = False; self._log("[runner] остановлен")

    def _thread_main(self, env: dict):
        try:
            asyncio.run(self._async_main(env))
        except Exception as e:
            self._log(f"[runner] ошибка: {e!r}")

    async def _async_main(self, env: dict):
        # 1) прокинем env и .env (для core.*)
        for k, v in env.items(): os.environ[k] = v
        pr = Path(env["PROJECT_ROOT"]); pr.mkdir(parents=True, exist_ok=True)
        dot_env = pr / ".env"
        write_env_file(env, dot_env)

        # 2) логи/метрики
        from core.logging import setup_logging, get_logger
        from core.telemetry import start_metrics_server
        from core.config import settings
        setup_logging(); start_metrics_server()
        log = get_logger("bot")
        settings.ensure_dirs()

        # 3) Telethon + handlers
        from telethon import TelegramClient
        try:
            from apps.bot import register_all_handlers
        except Exception:
            from apps.bot.handlers import register_all_handlers

        api_id = int(env["API_ID"]); api_hash = env["API_HASH"]; bot_token = env["TG_BOT_TOKEN"]
        session_path = Path(env["SESSION_PATH"]); blob_dir = Path(env["BLOB_DIR"]); data_root = Path(env["DATA_ROOT"])
        for p in [session_path.parent, blob_dir]: p.mkdir(parents=True, exist_ok=True)

        client = TelegramClient(str(session_path), api_id, api_hash)
        await client.start(bot_token=bot_token)
        me = await client.get_me()
        self._log(f"[bot] iioksana @{getattr(me,'username',None)} (id={me.id}), session={session_path}")
        log.info("bot_started", username=getattr(me,'username',None), user_id=me.id)

        register_all_handlers(client=client, blob_dir=blob_dir, data_root=data_root)

        async def _watch_stop():
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._stop_evt.wait)
            try: await client.disconnect()
            except Exception: pass

        await asyncio.wait(
            [asyncio.create_task(client.run_until_disconnected()),
             asyncio.create_task(_watch_stop())],
            return_when=asyncio.FIRST_COMPLETED
        )

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("iioksana — Telethon GUI")
        self.geometry("980x720")
        self.env = DEFAULTS.copy()
        self.runner = BotRunner(self._log)
        nb = ttk.Notebook(self); nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        self.tab_main = ttk.Frame(nb); nb.add(self.tab_main, text="Настройки")
        self._build_main_tab()
        ctrl = ttk.Frame(self); ctrl.pack(fill=tk.X, padx=8)
        ttk.Button(ctrl, text="Старт (бот)", command=self.on_start).pack(side=tk.LEFT, padx=4)
        ttk.Button(ctrl, text="Стоп", command=self.on_stop).pack(side=tk.LEFT, padx=4)
        ttk.Button(ctrl, text="Выход", command=self.on_exit).pack(side=tk.RIGHT, padx=4)
        self.log = scrolledtext.ScrolledText(self, height=22, state=tk.DISABLED, font=("Consolas", 10))
        self.log.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0,8))
        self.protocol("WM_DELETE_WINDOW", self.on_exit)

    def _add_entry(self, parent, label, var, show=None, browse=None, width=22):
        row = ttk.Frame(parent); row.pack(fill=tk.X, pady=4)
        ttk.Label(row, text=label, width=width).pack(side=tk.LEFT)
        e = ttk.Entry(row, textvariable=var, show=show); e.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)
        if browse: ttk.Button(row, text="…", command=browse).pack(side=tk.LEFT)

    def _build_main_tab(self):
        self.v = {k: tk.StringVar(value=v) for k,v in self.env.items()}
        def pick_dir(key, title): 
            d = filedialog.askdirectory(title=title, initialdir="/mnt/d"); 
            if d: self.v[key].set(d)
        def pick_file(key, title, ext):
            f = filedialog.asksaveasfilename(title=title, initialdir="/mnt/d", defaultextension=ext)
            if f: self.v[key].set(f)
        for k in ("PROJECT_ROOT","DATA_ROOT","SESSION_PATH","BLOB_DIR","LLAMA_MODEL_PATH"):
            self._add_entry(self.tab_main, k, self.v[k], browse=(lambda kk=k: pick_dir(kk, kk)) if "PATH" not in k and "DIR" in k else (lambda kk=k: pick_file(kk, kk, ".session")) if k=="SESSION_PATH" else (lambda kk=k: pick_dir(kk, kk)))
        for k in ("API_ID","API_HASH","TG_BOT_TOKEN","WHISPER_MODEL","WHISPER_DEVICE","TESS_LANG",
                  "USE_WORKERS","REDIS_URL","QUEUE_NAMES","WORKER_NAME","RQ_BURST",
                  "SCHED_TZ","SCHED_QUEUE","LOG_LEVEL","METRICS_ADDR","METRICS_PORT",
                  "OPENAI_API_KEY","OPENAI_MODEL","OPENAI_BASE_URL","USE_OPENAI","DB_ENABLED"):
            self._add_entry(self.tab_main, k, self.v[k])

    def _collect_env(self) -> dict: return {k:v.get().strip() for k,v in self.v.items()}

    def _validate_on_d(self, env: dict) -> bool:
        check = [env["PROJECT_ROOT"], env["DATA_ROOT"], env["SESSION_PATH"], env["BLOB_DIR"], env["LLAMA_MODEL_PATH"]]
        bad = [p for p in check if p and not require_on_d(p)]
        if bad:
            messagebox.showerror("Paths must be on D:", "\n".join(bad)); return False
        return True

    def _log(self, text: str):
        self.log.configure(state=tk.NORMAL); self.log.insert(tk.END, text+"\n"); self.log.see(tk.END); self.log.configure(state=tk.DISABLED)

    def on_start(self):
        env = self._collect_env()
        for k in ("PROJECT_ROOT","API_ID","API_HASH","TG_BOT_TOKEN"):
            if not env[k]:
                messagebox.showerror("Ошибка", f"Заполни {k}"); return
        if not self._validate_on_d(env): return
        Path(env["PROJECT_ROOT"]).mkdir(parents=True, exist_ok=True)
        Path(env["DATA_ROOT"]).mkdir(parents=True, exist_ok=True)
        Path(env["BLOB_DIR"]).mkdir(parents=True, exist_ok=True)
        Path(env["SESSION_PATH"]).parent.mkdir(parents=True, exist_ok=True)
        # сохраним .env (для headless и core.settings)
        write_env_file(env, Path(env["PROJECT_ROOT"])/".env")
        self.runner.start(env)

    def on_stop(self): self.runner.stop()
    def on_exit(self):
        try: self.runner.stop()
        except Exception: pass
        self.destroy()

def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    App().mainloop()

if __name__ == "__main__":
    main()
