"""OpenRouter: сценарии, идеи, подписи."""
import json
import re

import httpx

from . import db


class LLMError(Exception):
    pass


async def chat(messages, pid=None, what="llm", temperature=0.9, json_mode=True, max_tokens=4000):
    if db.get_setting("mock") == "1":
        return _mock(messages)
    key = db.get_setting("openrouter_key").strip()
    if not key:
        raise LLMError("Не задан ключ OpenRouter (Настройки → Ключи)")
    model = db.get_setting("llm_model") or "anthropic/claude-sonnet-4.5"
    body = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "usage": {"include": True},
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=180) as c:
        r = await c.post("https://openrouter.ai/api/v1/chat/completions", json=body,
                         headers={"Authorization": f"Bearer {key}", "X-Title": "Kadro"})
    if r.status_code != 200:
        raise LLMError(f"OpenRouter {r.status_code}: {r.text[:300]}")
    data = r.json()
    usd = float(((data.get("usage") or {}).get("cost")) or 0)
    db.add_spend(pid, "openrouter", what, usd=usd)
    text = data["choices"][0]["message"]["content"] or ""
    if not json_mode:
        return text
    return parse_json(text)


def parse_json(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?", "", t).strip()
    t = re.sub(r"```$", "", t).strip()
    try:
        return json.loads(t)
    except Exception:
        m = re.search(r"\{.*\}", t, re.S)
        if m:
            return json.loads(m.group(0))
        raise LLMError("ИИ вернул не JSON")


def _mock(messages):
    sys = messages[0]["content"]
    if "IDEAS" in sys:
        return {"ideas": [{"idea": f"Тестовая идея {i}", "format": "dialog", "style": "pixar", "score": 9 - i, "why": "mock"} for i in range(6)]}
    if "FORMAT=meme" in sys:
        return {
            "title": "Тот самый глава семьи",
            "top_text": "Тот самый глава семьи",
            "characters": [{"id": "bear", "name": "Медвежонок", "look": "fluffy brown bear cub", "voice": ""}],
            "setting": "cozy wooden kitchen, family dinner table",
            "scenes": [{"id": "s1", "shot": "Bear cub sits at the table and slowly drinks from a small shot glass", "speaker": "", "line": "", "action": "drinks, looks satisfied", "camera": "static medium shot"}],
            "caption": "Сразу видно — глава семьи", "hashtags": ["мем", "медведь"], "audio": "ambient kitchen, soft clinking",
        }
    return {
        "title": "Пчела и фумигатор",
        "top_text": "",
        "characters": [
            {"id": "keeper", "name": "Пчеловод", "look": "tired middle-aged beekeeper in white suit and veil hat", "voice": "low tired male voice"},
            {"id": "bee", "name": "Пчела", "look": "chubby lazy bee holding a coffee mug", "voice": "raspy sarcastic male voice"},
        ],
        "setting": "inside a wooden beehive full of honeycombs, sunny day",
        "scenes": [
            {"id": "s1", "shot": "Beekeeper opens the hive and looks down at a lazy bee drinking coffee", "speaker": "keeper", "line": "Ну и что вы тут лежите?", "action": "", "camera": "low angle"},
            {"id": "s2", "shot": "Bee looks up lazily from a pillow", "speaker": "bee", "line": "Воткни сюда розеточку, секунд на десять", "action": "", "camera": "close-up"},
            {"id": "s3", "shot": "Beekeeper holds a mosquito fumigator, confused", "speaker": "keeper", "line": "Это же от комаров!", "action": "", "camera": "medium"},
        ],
        "caption": "И снова здравствуйте", "hashtags": ["анекдот", "пчелы"], "audio": "",
    }


async def balance():
    """Остаток на OpenRouter в $ (None, если ключа нет)."""
    if db.get_setting("mock") == "1":
        return 10.0
    key = db.get_setting("openrouter_key").strip()
    if not key:
        raise LLMError("ключ не задан")
    h = {"Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get("https://openrouter.ai/api/v1/credits", headers=h)
        if r.status_code == 200:
            d = r.json().get("data") or {}
            return round(float(d.get("total_credits") or 0) - float(d.get("total_usage") or 0), 2)
        r = await c.get("https://openrouter.ai/api/v1/key", headers=h)
        if r.status_code != 200:
            raise LLMError(f"OpenRouter {r.status_code}")
        d = r.json().get("data") or {}
        rem = d.get("limit_remaining")
        return round(float(rem), 2) if rem is not None else None
