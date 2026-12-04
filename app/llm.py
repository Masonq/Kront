"""OpenRouter: сценарии, идеи, подписи."""
import json
import re

import httpx

from . import db


class LLMError(Exception):
    pass


async def _kie_chat(messages, pid, what, json_mode, effort="high"):
    first = db.get_setting("kie_llm_model") or "gemini-3.1-pro"
    import asyncio
    errs = []
    models = [first] + [m for m in ("gemini-3.1-pro", "gemini-3-pro", "gpt-5-2", "claude-opus-4-5") if m != first]
    for attempt in range(2):
        for model in models:
            try:
                return await _kie_chat_one(model, messages, pid, what, json_mode, effort)
            except LLMError as e:
                errs.append(str(e))
                if "ключ" in str(e) or " 401" in str(e) or "credit" in str(e).lower() or "balance" in str(e).lower():
                    raise LLMError(str(e))
        await asyncio.sleep(4)
    raise LLMError(human(errs))


def human(errs):
    t = " ".join(errs).lower()
    if "internal error" in t or "server exception" in t or " 50" in t or "timeout" in t:
        return "ИИ-сервис Kie сейчас сбоит (ошибка на их стороне). Попробуй через пару минут — деньги за это не списались"
    return " | ".join(errs)[:400]


async def _kie_chat_one(model, messages, pid, what, json_mode, effort):
    key = db.get_setting("kie_key").strip()
    if not key:
        raise LLMError("Не задан ключ Kie.ai (Настройки → Ключи)")
    msgs = [{"role": m["role"], "content": m["content"] if isinstance(m["content"], list) else [{"type": "text", "text": m["content"]}]}
            for m in messages]
    body = {"messages": msgs, "stream": False, "include_thoughts": False, "reasoning_effort": effort}
    h = {"Authorization": f"Bearer {key}"}
    urls = [f"https://api.kie.ai/{model}/v1/chat/completions", f"https://api.kie.ai/api/v1/{model}/v1/chat/completions"]
    last = ""
    async with httpx.AsyncClient(timeout=300) as c:
        for u in urls:
            try:
                r = await c.post(u, json=body, headers=h)
            except httpx.HTTPError as e:
                raise LLMError(f"Kie {model}: timeout/сеть {e.__class__.__name__}")
            if r.status_code == 404:
                last = f"Kie {model}: 404"
                continue
            text = r.text
            if r.status_code != 200:
                raise LLMError(f"Kie {model} {r.status_code}: {text[:300]}")
            if "text/event-stream" in r.headers.get("content-type", "") or text.lstrip().startswith("data:"):
                out = []
                for line in text.splitlines():
                    line = line.strip()
                    if not line.startswith("data:") or line.endswith("[DONE]"):
                        continue
                    try:
                        ch = json.loads(line[5:].strip())["choices"][0]
                        out.append((ch.get("delta") or ch.get("message") or {}).get("content") or "")
                    except Exception:
                        pass
                content = "".join(out)
            else:
                d = r.json()
                if isinstance(d, dict) and d.get("code") not in (None, 200) and "choices" not in d:
                    raise LLMError(f"Kie: {d.get('msg') or d}")
                content = d["choices"][0]["message"]["content"]
                if isinstance(content, list):
                    content = "".join(x.get("text", "") for x in content if isinstance(x, dict))
            db.add_spend(pid, "kie", what, credits=0)
            return parse_json(content) if json_mode else content
    raise LLMError(last or "Kie: чат недоступен")


async def chat(messages, pid=None, what="llm", temperature=0.9, json_mode=True, max_tokens=4000):
    if db.get_setting("mock") == "1":
        return _mock(messages)
    if (db.get_setting("llm_provider") or "kie") == "kie":
        return await _kie_chat(messages, pid, what, json_mode, "low" if what == "ideas" else "high")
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
    sys = messages[0]["content"] if isinstance(messages[0]["content"], str) else "QA"
    if "QA" in sys[:40] or "QUALITY" in sys:
        return {"ok": True, "text": False, "issues": []}
    if "TRANSLATE" in sys:
        import json as _j
        data = _j.loads(messages[1]["content"])
        for s in data.get("scenes", []):
            if s.get("line"):
                s["line"] = "EN: " + s["line"]
        data["top_text"] = ("EN: " + data["top_text"]) if data.get("top_text") else ""
        return data
    if "director of a short comedy video" in sys:
        import json as _j
        last = messages[-1]["content"]
        st = _j.loads(last.split("CURRENT STATE: ", 1)[1].split("\nREQUEST: ", 1)[0])
        sc = st["script"]
        req = last.split("\nREQUEST: ", 1)[1]
        for s in sc.get("scenes", [])[:1]:
            s["line"] = (s.get("line") or "") + " (правка)"
        if "фон" in req or "место" in req:
            sc["scenes"][0]["shot"] = sc["scenes"][0].get("shot", "") + ", at night"
        return {"reply": "Сделаю реплику смешнее в первой сцене", "script": sc, "music": None, "sub_mode": None, "fx": None}
    if "repeats a trending dance" in sys:
        return {"title": "Танцует как может", "top_text": "Когда включили твой трек", "caption": "Повторил тренд",
                "hashtags": ["тренд", "танец"], "setting": "cozy living room with sofa"}
    if "IDEAS" in sys and "viral meme channel" in sys:
        return {"ideas": [{"caption": f"Мужик, который {w}, приходит домой", "idea": f"Тестовая идея {i}: герой гордо показывает {w}", "score": 9 - i, "why": "контраст", "lines": [{"who": "Мужик", "text": "Смотри, что я выиграл!"}, {"who": "Жена", "text": "Это что, гречка?"}]}
                          for i, w in enumerate(["выиграл гречку", "починил кран", "сходил на ёлку", "купил ёлку за 9 тысяч", "отстоял очередь", "нашёл носок"])]}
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
            {"id": "s3", "shot": "Beekeeper holds a mosquito fumigator, confused", "speaker": "keeper", "line": "Это же от комаров!", "action": "", "camera": "medium", "punch": True, "sfx": "boom"},
        ],
        "caption": "И снова здравствуйте", "hashtags": ["анекдот", "пчелы"], "audio": "",
    }


async def balance():
    """Остаток на OpenRouter в $ (None, если ключа нет)."""
    if (db.get_setting("llm_provider") or "kie") == "kie":
        raise LLMError("kie")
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
