"""Диагностика моделей, тренды, статистика просмотров, разбор образца."""
import asyncio
import html
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import httpx

from . import db, kie, llm, prompts, render
from .config import MEDIA_DIR

# ---------- общий хелпер ----------


def media_url(path):
    base = (db.get_setting("public_url") or os.environ.get("KADRO_PUBLIC_URL", "")).rstrip("/")
    rel = Path(path).resolve().relative_to(MEDIA_DIR.resolve())
    return f"{base}/media/{rel.as_posix()}"


def media_rel(path):
    try:
        return "/media/" + Path(path).resolve().relative_to(MEDIA_DIR.resolve()).as_posix()
    except Exception:
        return ""


# ---------- диагностика ----------
DIAG_STEPS = [
    ("balance", "Ключ и баланс Kie", ""),
    ("llm", "Сценарист (текст)", ""),
    ("image", "Картинки (Nano Banana)", "img"),
    ("vision", "ИИ-проверка кадров (зрение)", ""),
    ("tts", "Озвучка (ElevenLabs)", "audio"),
    ("talk", "Липсинк говорящих сцен (InfiniteTalk)", "video"),
    ("video", "Оживление (Veo 3.1 Lite)", "video"),
    ("music", "Музыка (Suno)", "audio"),
    ("sfx", "Звуковые эффекты", "audio"),
]
_diag_task = None


def diag_state():
    try:
        return json.loads(db.get_setting("diag") or "{}")
    except Exception:
        return {}


def _diag_save(st):
    db.set_setting("diag", json.dumps(st, ensure_ascii=False))


def start_diag():
    global _diag_task
    if _diag_task and not _diag_task.done():
        return
    st = {"started": time.time(), "running": True,
          "steps": [{"id": k, "name": n, "kind": kind, "status": "pending", "msg": "", "url": "", "sec": 0} for k, n, kind in DIAG_STEPS]}
    _diag_save(st)
    _diag_task = asyncio.get_event_loop().create_task(_diag_run(st))


async def _diag_run(st):
    d = MEDIA_DIR / "diag"
    d.mkdir(exist_ok=True)
    ctx = {}

    def step(i):
        return st["steps"][i]

    async def run(i, coro):
        s = step(i)
        s["status"] = "running"
        _diag_save(st)
        t0 = time.time()
        try:
            msg, url = await coro()
            s.update(status="ok", msg=msg, url=url or "")
        except Exception as e:
            s.update(status="fail", msg=str(e)[:300])
        s["sec"] = round(time.time() - t0, 1)
        _diag_save(st)
        return s["status"] == "ok"

    async def gen(model, inp, dest, timeout=900):
        tid = await kie.create_task(model, inp)
        urls, cr = await kie.poll(tid, timeout)
        await kie.download(urls[0], dest)
        db.add_spend(None, "kie", f"diag:{model}", credits=cr)
        return dest

    async def t_balance():
        b = await kie.balance()
        return f"баланс ${float(b) * 0.005:.2f}", ""

    async def t_llm():
        r = await llm.chat([{"role": "system", "content": 'Return ONLY JSON {"joke":"one very short funny line in Russian"}'},
                            {"role": "user", "content": "test"}], None, "diag", json_mode=True)
        return "ответ: " + str(r.get("joke") or r)[:120], ""

    async def t_image():
        dest = d / f"img_{int(time.time())}.png"
        await gen("nano-banana-2", {"prompt": "3D Pixar style cute orange cat character waving at camera, plain background, no text",
                                    "image_input": [], "aspect_ratio": "9:16", "output_format": "png", "resolution": "1K"}, dest, 400)
        ctx["img"] = dest
        return "картинка готова", media_rel(dest)

    async def t_vision():
        if "img" not in ctx:
            raise RuntimeError("нет картинки из прошлого шага")
        r = await llm.chat(prompts.qa_frame_messages(media_url(ctx["img"]), {"shot": "cute cat waving"},
                                                     [{"name": "Cat", "look": "orange cartoon cat"}]), None, "diag", json_mode=True)
        return f"видит картинку: ok={r.get('ok')}, проблемы: {', '.join(r.get('issues') or []) or 'нет'}", ""

    async def t_tts():
        dest = d / f"tts_{int(time.time())}.mp3"
        await gen("elevenlabs/text-to-speech-multilingual-v2", {"text": "Привет! Это проверка голоса для роликов.",
                                                               "voice": "nPczCjzI2devNBz1zQrb"}, dest, 300)
        ctx["tts"] = dest
        return "голос готов", media_rel(dest)

    async def t_talk():
        if "img" not in ctx or "tts" not in ctx:
            raise RuntimeError("нужны картинка и голос из прошлых шагов")
        dest = d / f"talk_{int(time.time())}.mp4"
        await gen("infinitalk/from-audio", {"image_url": media_url(ctx["img"]), "audio_url": media_url(ctx["tts"]),
                                            "prompt": "the cat talks happily", "resolution": "480p"}, dest)
        return "говорящая сцена готова", media_rel(dest)

    async def t_video():
        if "img" not in ctx:
            raise RuntimeError("нет картинки из прошлого шага")
        dest = d / f"veo_{int(time.time())}.mp4"
        await gen("veo-3-1", {"prompt": "The cat waves and smiles, gentle camera push-in. No text on screen.", "model": "veo3_lite",
                              "generation_type": "FIRST_AND_LAST_FRAMES_2_VIDEO", "image_urls": [media_url(ctx["img"])],
                              "aspect_ratio": "9:16", "resolution": "720p", "duration": 4}, dest)
        return "видео готово", media_rel(dest)

    async def t_music():
        base = (db.get_setting("public_url") or os.environ.get("KADRO_PUBLIC_URL", "")).rstrip("/")
        dest = d / f"music_{int(time.time())}.mp3"
        await gen("suno", {"prompt": "short playful pizzicato comedy background, instrumental", "customMode": False,
                           "instrumental": True, "model": "V4_5", "callBackUrl": f"{base}/api/hook"}, dest, 600)
        return "трек готов", media_rel(dest)

    async def t_sfx():
        from . import pipeline
        f = await pipeline.sfx_file("boom")
        if not f:
            raise RuntimeError("эффект не сгенерировался")
        return "эффект готов (сохранён в библиотеку)", media_rel(f)

    fns = [t_balance, t_llm, t_image, t_vision, t_tts, t_talk, t_video, t_music, t_sfx]
    if not await run(0, fns[0]):
        for s in st["steps"][1:]:
            s.update(status="skip", msg="пропущено: нет доступа к Kie")
    else:
        await run(1, fns[1])
        await run(2, fns[2])
        await asyncio.gather(run(3, fns[3]), run(4, fns[4]), run(7, fns[7]), run(8, fns[8]))
        await asyncio.gather(run(5, fns[5]), run(6, fns[6]))
    st["running"] = False
    st["finished"] = time.time()
    _diag_save(st)


# ---------- тренды ----------
_POLITICS = re.compile(r"(путин|президент|госдум|выбор|войн|сво\b|украин|санкц|капитализм|политик|трамп|байден|депутат|митинг|теракт|погиб|убий|суд\b|арест|чубайс|набиуллин|коррупц|кремл|правительств|министр|зеленск|евре|чеченц|негр|гей)", re.I)


async def fetch_trends():
    """Что сейчас смешит людей: популярное на Пикабу, свежие мемы мира, праздники и «в этот день»."""
    items = []
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 Kadro"}) as c:
        try:
            r = await c.get("https://pikabu.ru/xmlfeeds.php?cmd=popular")
            txt = r.content.decode("cp1251", errors="ignore")
            for t in re.findall(r"<item>\s*<title><!\[CDATA\[(.*?)\]\]></title>", txt, re.S)[:40]:
                t = html.unescape(t.strip())
                if t and not _POLITICS.search(t):
                    items.append({"src": "Пикабу", "text": t[:120]})
                if sum(1 for i in items if i["src"] == "Пикабу") >= 14:
                    break
        except Exception:
            pass
        try:
            r = await c.get("https://knowyourmeme.com/newsfeed.rss")
            for t in re.findall(r"<item>.*?<title>(.*?)</title>", r.text, re.S)[:10]:
                t = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t)).strip()
                if t and not _POLITICS.search(t):
                    items.append({"src": "Мемы мира", "text": t[:140]})
        except Exception:
            pass
        try:
            now = datetime.now()
            r = await c.get(f"https://api.wikimedia.org/feed/v1/wikipedia/ru/onthisday/all/{now:%m}/{now:%d}")
            data = r.json()
            for h in (data.get("holidays") or [])[:6]:
                items.append({"src": "Праздник", "text": h.get("text", "")[:140]})
            for ev in (data.get("selected") or data.get("events") or [])[:8]:
                items.append({"src": f"В этот день, {ev.get('year')}", "text": ev.get("text", "")[:160]})
        except Exception:
            pass
    if items:
        db.set_setting("trends", json.dumps({"ts": time.time(), "items": items}, ensure_ascii=False))
    await fetch_jokes()
    return items


async def fetch_jokes():
    """Лучшие анекдоты дня (anekdot.ru) — проверенный людьми юмор для сценок."""
    jokes = []
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 Kadro"}) as c:
        for feed in ("export_j.xml", "export_top.xml", "export_bestday.xml"):
            try:
                r = await c.get(f"https://www.anekdot.ru/rss/{feed}")
                for d in re.findall(r"<item>.*?<description>(.*?)</description>", r.text, re.S):
                    d = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", d))
                    d = re.sub(r"<br\s*/?>", "\n", d)
                    d = re.sub(r"<[^>]+>", "", d).strip()
                    if 40 <= len(d) <= 700 and not _POLITICS.search(d) and d not in jokes:
                        jokes.append(d)
            except Exception:
                pass
    # диалоги (с репликами через тире) — вперёд, их проще всего сыграть
    jokes.sort(key=lambda j: -(j.count("\n-") + j.count("\n—") + j.startswith(("-", "—"))))
    if jokes:
        db.set_setting("jokes", json.dumps({"ts": time.time(), "items": jokes[:60]}, ensure_ascii=False))
    return jokes


def jokes_list():
    try:
        return json.loads(db.get_setting("jokes") or "{}").get("items") or []
    except Exception:
        return []


def trends_list():
    try:
        items = json.loads(db.get_setting("trends") or "{}").get("items") or []
        return [i for i in items if not str(i.get("src", "")).startswith("Google")]
    except Exception:
        return []


def trends_text():
    return [f"{i['src']}: {i['text']}" for i in trends_list()]


# ---------- статистика ----------
async def fetch_stats():
    """Просмотры/лайки с YouTube и Instagram за последние 60 дней."""
    from . import publish
    since = time.time() - 60 * 86400
    rows = db.q("SELECT * FROM publications WHERE status='done' AND ts>=? AND ext_id!=''", (since,))
    yt = [r for r in rows if r["platform"] == "youtube"]
    ig = [r for r in rows if r["platform"] == "instagram"]
    now = time.time()
    if yt and publish.configured("youtube"):
        try:
            tok = await publish._yt_token()
            async with httpx.AsyncClient(timeout=30) as c:
                for i in range(0, len(yt), 50):
                    chunk = yt[i:i + 50]
                    r = await c.get("https://www.googleapis.com/youtube/v3/videos",
                                    params={"part": "statistics", "id": ",".join(x["ext_id"] for x in chunk)},
                                    headers={"Authorization": f"Bearer {tok}"})
                    by = {it["id"]: it.get("statistics", {}) for it in r.json().get("items", [])}
                    for x in chunk:
                        s = by.get(x["ext_id"])
                        if s:
                            _save_stat(x["project_id"], "youtube", int(s.get("viewCount", 0)), int(s.get("likeCount", 0)),
                                       int(s.get("commentCount", 0)), 0, now)
        except Exception as e:
            db.log(None, f"Статистика YouTube: {e}", "warn")
    if ig and publish.configured("instagram"):
        tok = db.get_setting("ig_access_token")
        async with httpx.AsyncClient(timeout=30) as c:
            for x in ig:
                try:
                    f = (await c.get(f"{publish.IG}/{x['ext_id']}", params={"fields": "like_count,comments_count", "access_token": tok})).json()
                    views = 0
                    ins = (await c.get(f"{publish.IG}/{x['ext_id']}/insights", params={"metric": "views,shares", "access_token": tok})).json()
                    shares = 0
                    for m in ins.get("data", []):
                        val = (m.get("values") or [{}])[0].get("value", 0)
                        if m.get("name") == "views":
                            views = int(val or 0)
                        if m.get("name") == "shares":
                            shares = int(val or 0)
                    _save_stat(x["project_id"], "instagram", views, int(f.get("like_count", 0)), int(f.get("comments_count", 0)), shares, now)
                except Exception:
                    pass
    db.set_setting("stats_updated", str(now))


def _save_stat(pid, plat, views, likes, comments, shares, ts):
    db.ex("""INSERT INTO video_stats(project_id,platform,views,likes,comments,shares,updated) VALUES(?,?,?,?,?,?,?)
             ON CONFLICT(project_id,platform) DO UPDATE SET views=excluded.views,likes=excluded.likes,comments=excluded.comments,
             shares=excluded.shares,updated=excluded.updated""", (pid, plat, views, likes, comments, shares, ts))


def analytics():
    rows = db.q("""SELECT p.id, p.title, p.idea, p.cover, p.format, p.style, p.lang, p.opts, p.created,
                          COALESCE(SUM(v.views),0) views, COALESCE(SUM(v.likes),0) likes, COALESCE(SUM(v.comments),0) comments,
                          COALESCE(SUM(v.shares),0) shares, COUNT(v.platform) n
                   FROM projects p JOIN video_stats v ON v.project_id=p.id GROUP BY p.id ORDER BY views DESC""")
    plats = db.q("SELECT platform, SUM(views) views, SUM(likes) likes, COUNT(*) videos FROM video_stats GROUP BY platform")
    groups = {"rubric": {}, "style": {}, "format": {}}
    out = []
    for r in rows:
        try:
            o = json.loads(r["opts"] or "{}")
        except Exception:
            o = {}
        r["rubric"] = o.get("rubric") or ""
        r.pop("opts", None)
        r["cover"] = media_rel(r["cover"]) if r["cover"] else ""
        out.append(r)
        for g in ("rubric", "style", "format"):
            k = r[g] or "—"
            a = groups[g].setdefault(k, {"views": 0, "n": 0, "likes": 0})
            a["views"] += r["views"]
            a["likes"] += r["likes"]
            a["n"] += 1
    for g in groups.values():
        for a in g.values():
            a["avg"] = round(a["views"] / max(1, a["n"]))
    return {"videos": out, "platforms": plats, "groups": groups, "updated": float(db.get_setting("stats_updated") or 0)}


def learned_weights():
    """Веса для автопилота: что набирает больше просмотров (нужно хотя бы 3 ролика в группе)."""
    a = analytics()
    allv = [v["views"] for v in a["videos"]]
    if len(allv) < 5:
        return {}
    mean = max(1, sum(allv) / len(allv))
    w = {}
    for g, items in a["groups"].items():
        for k, v in items.items():
            if v["n"] >= 3:
                w[f"{g}:{k}"] = max(0.4, min(2.5, v["avg"] / mean))
    return w


# ---------- образец ----------
async def analyze_reference(path, replace_id=None):
    d = MEDIA_DIR / "refs"
    d.mkdir(exist_ok=True)
    dur = render.duration(path) or 10
    stamp = int(time.time() * 1000)
    n = 9
    times = [round(dur * (0.04 + 0.92 * j / (n - 1)), 2) for j in range(n)]
    shots = []
    for j, t in enumerate(times):
        sp = d / f"f_{stamp}_{j}.jpg"
        render.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{min(t, max(0, dur - 0.1)):.2f}", "-i", str(path),
                    "-frames:v", "1", "-vf", "scale=300:-2", str(sp)])
        shots.append(sp)
    sheet = d / f"sheet_{stamp}.jpg"
    render.run(["ffmpeg", "-y", "-v", "error", *sum([["-i", str(x)] for x in shots], []), "-filter_complex",
                "[0][1][2]hstack=3[a];[3][4][5]hstack=3[b];[6][7][8]hstack=3[c];[a][b][c]vstack=3", str(sheet)])
    for x in shots:
        x.unlink(missing_ok=True)
    cuts = await asyncio.to_thread(_count_cuts, path)
    transcript = ""
    m = render._whisper_model()
    if m and render.has_audio(path):
        try:
            segs = await asyncio.to_thread(lambda: list(m.transcribe(render.audio16k(path), vad_filter=True)[0]))
            transcript = " ".join(f"[{s.start:.1f}-{s.end:.1f}s] {s.text.strip()}" for s in segs)[:1800]
        except Exception:
            transcript = ""
    loud = False
    if not transcript and render.has_audio(path):
        loud = not render.is_silent(path)
    facts = {"duration": round(dur, 1), "cuts": cuts, "frame_times": times}
    if loud:
        transcript = ("(automatic transcript unavailable, but the video HAS sound — judge speech from on-screen captions, "
                      "open mouths and context)")
    try:
        res = await llm.chat(prompts.reference_messages(media_url(sheet), transcript, facts), None, "reference", json_mode=True)
    except Exception as err:
        # видео уже скачано и кадры сняты — сохраняем образец, чтобы потом «Разобрать заново» без повторного скачивания
        res = {"summary": "Не разобран: " + str(err)[:160], "failed": True, "format": "dialog", "style": "pixar"}
        res.update({"transcript": transcript, "sheet": media_rel(sheet), "duration": round(dur, 1), "v": 0})
        if replace_id:
            db.ex("UPDATE refs SET analysis=? WHERE id=?", (json.dumps(res, ensure_ascii=False), replace_id))
            res["id"] = replace_id
        else:
            res["id"] = db.ex("INSERT INTO refs(created,path,analysis) VALUES(?,?,?)", (time.time(), str(path), json.dumps(res, ensure_ascii=False)))
        return res
    res["transcript"] = transcript
    res["sheet"] = media_rel(sheet)
    res["duration"] = round(dur, 1)
    res["v"] = 3
    res["shots"] = int(res.get("shots") or cuts + 1)
    if res.get("format") not in ("meme", "dialog", "fact"):
        res["format"] = "dialog"
    if res.get("style") not in ("photo", "pixar", "cartoon2d"):
        res["style"] = "pixar"
    if replace_id:
        db.ex("UPDATE refs SET analysis=? WHERE id=?", (json.dumps(res, ensure_ascii=False), replace_id))
        rid = replace_id
    else:
        rid = db.ex("INSERT INTO refs(created,path,analysis) VALUES(?,?,?)", (time.time(), str(path), json.dumps(res, ensure_ascii=False)))
    res["id"] = rid
    return res


def cut_times(path):
    """Моменты монтажных склеек (секунды)."""
    import subprocess
    try:
        r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-vf", "scale=320:-2,select='gt(scene,0.32)',showinfo",
                            "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=180)
        return [round(float(x), 2) for x in re.findall(r"pts_time:([\d.]+)", r.stderr)]
    except Exception:
        return []


def _count_cuts(path):
    return len(cut_times(path))


# ---------- фоновые задачи ----------
async def loop():
    last_tr, last_st = 0.0, 0.0
    await asyncio.sleep(20)
    while True:
        try:
            if time.time() - last_tr > 6 * 3600:
                last_tr = time.time()
                await fetch_trends()
        except Exception:
            pass
        try:
            if time.time() - last_st > 3 * 3600:
                last_st = time.time()
                await fetch_stats()
        except Exception:
            pass
        await asyncio.sleep(300)
