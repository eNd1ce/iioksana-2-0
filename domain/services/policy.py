import json
from pathlib import Path
from typing import List, Dict, Any

# используем уже существующий генератор из conversation.py, чтобы не дублировать адаптеры
try:
    from domain.services.conversation import build_reply
except Exception:
    async def build_reply(chat_id: int, user_id: int, text: str, **kw) -> str:
        return '{"speak": false, "reply": "", "react": "", "why": "fallback"}'

PROMPT_PATH = Path("/mnt/d/iioksana/llm/prompts/policy_decider.txt")

def _render_transcript(msgs: List[Dict[str, Any]]) -> str:
    lines = []
    for m in msgs:
        author = m.get("author", "user")
        text   = (m.get("text") or "").replace("\n", " ").strip()
        if not text:
            text = f"[{m.get('media','media')}]"
        lines.append(f"{author}: {text}")
    return "\n".join(lines[-80:])  # короткая прокрутка

async def decide_action(chat_id: int, user_id: int, recent_messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    transcript = _render_transcript(recent_messages)
    ask = f"{prompt}\n\n--- transcript ---\n{transcript}\n\n---\nReturn ONLY JSON."

    # просим модель выдать именно JSON-ответ (через наш общий генератор)
    out = await build_reply(chat_id=chat_id, user_id=user_id, text=ask, allow_empty_history=True)
    # пробуем распарсить
    try:
        # иногда модели оборачивают в код-блоки — подчистим грубо
        s = out.strip()
        if s.startswith("```"):
            s = s.strip("` \n")
            if "\n" in s:
                s = s.split("\n", 1)[1]
        data = json.loads(s)
        if not isinstance(data, dict):
            raise ValueError("not a dict")
        # минимальная нормализация
        data.setdefault("speak", False)
        data.setdefault("reply", "")
        data.setdefault("react", "")
        data.setdefault("why", "")
        return data
    except Exception:
        # если не получилось — молчим (никаких эвристик)
        return {"speak": False, "reply": "", "react": "", "why": "parse_error"}
