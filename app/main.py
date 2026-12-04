import asyncio
import hashlib
import secrets
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import autopilot, db, extras, fetch, kie, llm, pipeline, prompts, publish, render, studio
from .config import (MOTION_MODELS, FORMATS, IMAGE_MODELS, KIE_LLM_MODELS, RUBRICS, VOICE_INFO, LANGS, MEDIA_DIR, SECRET_KEYS, STYLES, VIDEO_MODELS, VOICES, WEB_DIST)


@asynccontextmanager
async def lifespan(app):
    import os
    init_pw = os.environ.get("KADRO_INIT_PASSWORD", "").strip()
    if init_pw and not db.get_setting("password"):
        db.set_setting("password", _hash(init_pw))
    if not db.get_setting("public_url") and os.environ.get("KADRO_PUBLIC_URL"):
        db.set_setting("public_url", os.environ["KADRO_PUBLIC_URL"])
    pipeline.resume_all()
    t = asyncio.create_task(autopilot.loop())
    t2 = asyncio.create_task(extras.loop())
    yield
    t.cancel()
    t2.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)


@app.exception_handler(Exception)
async def any_error(req: Request, exc: Exception):
    import traceback
    traceback.print_exc()
    return JSONResponse({"detail": str(exc)[:400] or exc.__class__.__name__}, status_code=500)
COOKIE = "kadro_s"


# ---------- auth ----------
def _hash(pw):
    return hashlib.sha256(("kadro:" + pw).encode()).hexdigest()


def authed(req: Request):
    tok = req.cookies.get(COOKIE)
    return bool(tok and db.q1("SELECT token FROM sessions WHERE token=?", (tok,)))


@app.middleware("http")
async def guard(req: Request, call_next):
    path = req.url.path
    open_paths = ("/api/state", "/api/login", "/api/setup", "/api/oauth/tiktok", "/api/hook")
    if path.startswith("/api/") and not path.startswith(open_paths) and not authed(req):
        return JSONResponse({"detail": "auth"}, status_code=401)
    resp = await call_next(req)
    if path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def _session(resp):
    tok = secrets.token_urlsafe(32)
    db.ex("INSERT INTO sessions(token,created) VALUES(?,?)", (tok, time.time()))
    resp.set_cookie(COOKIE, tok, max_age=3600 * 24 * 365, httponly=True, samesite="lax", secure=True)
    return resp


@app.get("/api/state")
async def state(req: Request):
    a = authed(req)
    return {"setup": not db.get_setting("password"), "authed": a, "mock": a and db.get_setting("mock") == "1"}


@app.post("/api/setup")
async def setup(body: dict):
    if db.get_setting("password"):
        raise HTTPException(400, "Пароль уже задан")
    pw = (body.get("password") or "").strip()
    if len(pw) < 6:
        raise HTTPException(400, "Минимум 6 символов")
    db.set_setting("password", _hash(pw))
    return _session(JSONResponse({"ok": True}))


@app.post("/api/login")
async def login(body: dict):
    await asyncio.sleep(0.4)
    if _hash((body.get("password") or "").strip()) != db.get_setting("password"):
        raise HTTPException(401, "Неверный пароль")
    return _session(JSONResponse({"ok": True}))


@app.post("/api/logout")
async def logout(req: Request):
    db.ex("DELETE FROM sessions WHERE token=?", (req.cookies.get(COOKIE, ""),))
    r = JSONResponse({"ok": True})
    r.delete_cookie(COOKIE)
    return r


# ---------- справочники ----------
@app.get("/api/meta")
async def meta():
    return {"formats": FORMATS, "styles": {k: v["label"] for k, v in STYLES.items()}, "video_models": VIDEO_MODELS,
            "image_models": IMAGE_MODELS, "kie_llm_models": KIE_LLM_MODELS, "voices": VOICES,
            "voice_info": {k: {"label": v[0], "g": v[1]} for k, v in VOICE_INFO.items()},
            "voice_preview": "https://static.aiquickdraw.com/elevenlabs/voice/{id}.mp3",
            "rubrics": {k: {kk: v[kk] for kk in ("label", "format", "style", "note")} for k, v in RUBRICS.items()},
            "langs": {"ru": "Русский", "en": "English"}, "motion_models": MOTION_MODELS}


# ---------- проекты ----------
def _card(p):
    return {
        "id": p["id"], "created": p["created"], "updated": p["updated"], "format": p["format"], "style": p["style"],
        "lang": p["lang"], "title": p["title"] or p["idea"][:60] or "Без названия", "status": p["status"], "stage": p["stage"],
        "review": p["review"], "progress": p["progress"], "error": p["error"], "cover": pipeline.media_rel(p["cover"]),
        "final": pipeline.media_rel(p["final"]), "duration": p["duration"], "credits": p["credits"], "usd": p["usd"],
        "autopilot": bool(p["autopilot"]), "video_model": p["video_model"],
        "quality": (p["opts"] or {}).get("quality", "final") if isinstance(p["opts"], dict) else "final",
    }


@app.get("/api/projects")
async def projects(status: str = ""):
    rows = db.q("SELECT * FROM projects ORDER BY id DESC LIMIT 300")
    out = []
    import json as _j
    for r in rows:
        try:
            sc = _j.loads(r["script"] or "{}")
        except Exception:
            sc = {}
        r["title"] = pipeline.nice_title(r["title"], sc, r["idea"]) if r["title"] else r["title"]
        try:
            op = _j.loads(r["opts"] or "{}")
        except Exception:
            op = {}
        r["script"], r["opts"] = {}, {"quality": op.get("quality", "final")}
        if not r["cover"]:
            fr = db.q1("SELECT path FROM assets WHERE project_id=? AND kind='frame' AND status='done' ORDER BY key LIMIT 1", (r["id"],))
            r["cover"] = fr["path"] if fr else ""
        out.append(_card(r))
    pubs = {}
    for pr in db.q("SELECT project_id, platform, status FROM publications"):
        pubs.setdefault(pr["project_id"], {})[pr["platform"]] = pr["status"]
    for c in out:
        c["pubs"] = pubs.get(c["id"], {})
    return out


def _ref_rule(a, take=None, note=""):
    return prompts.ref_rule(a, take, note)


@app.post("/api/projects")
async def create(body: dict):
    fmt = body.get("format") if body.get("format") in FORMATS else "meme"
    style = body.get("style") if body.get("style") in STYLES else "pixar"
    lang = body.get("lang") if body.get("lang") in LANGS else "ru"
    vm = body.get("video_model") if body.get("video_model") in VIDEO_MODELS else None
    opts = {k: body[k] for k in ("mat", "voice", "sub_mode", "rubric", "voices", "music", "fx") if k in body and body[k] not in (None, "")}
    if body.get("mat") == "must" and fmt == "dialog":
        opts["voices"] = "fixed"  # Veo может отклонять ролики с матом — говорим своими голосами
    if body.get("location") and str(body["location"]).isdigit():
        opts["location"] = int(body["location"])
    if fmt == "fact" and body.get("fact_mode") in ("kenburns", "veo"):
        opts["fact_mode"] = body["fact_mode"]
    if fmt == "remix":
        if not str(body.get("ref_id") or "").isdigit():
            raise HTTPException(400, "Выбери образец — ролик, который переигрываем")
        opts["ref_id"] = int(body["ref_id"])
        opts.setdefault("sub_mode", "none")
        opts.setdefault("music", "off")
        opts["fx"] = "off"
        if body.get("top_text") is not None:
            opts["top_text"] = str(body["top_text"])[:200]
        if (body.get("place") or "").strip():
            opts["place"] = str(body["place"]).strip()[:300]
        body["review_script"] = False
        body["review_frames"] = True
    if fmt == "motion":
        mv = str(body.get("motion_video") or "")
        if not mv.startswith("/media/motion/"):
            raise HTTPException(400, "Загрузи видео-образец движения")
        opts.update({"motion_video": mv, "orientation": "image" if body.get("orientation") == "image" else "video",
                     "motion_res": "1080p" if body.get("motion_res") == "1080p" else "720p",
                     "look": (body.get("look") or "").strip()[:400]})
        opts.setdefault("music", "off")
        opts.setdefault("sub_mode", "none")
    if body.get("ref_id"):
        r = db.q1("SELECT analysis FROM refs WHERE id=?", (int(body["ref_id"]),))
        if r:
            import json as _j
            a = _j.loads(r["analysis"])
            opts["ref_rule"] = _ref_rule(a, body.get("ref_take"), body.get("ref_note"))
            if "format" in set(body.get("ref_take") or ["format"]) and int(a.get("shots") or 1) <= 1 and float(a.get("duration") or 0) > 8.5:
                opts["continuous"] = True
            body["review_script"] = True  # по образцу всегда показываем текст до трат
            if "lines" in set(body.get("ref_take") or []) and a.get("dialogue"):
                opts["remake"] = True
                opts.pop("continuous", None)
                fmt = "dialog"
                opts["voices"] = "fixed"
            opts["ref_id"] = int(body["ref_id"])
            if a.get("subtitles") in ("word", "phrase", "none"):
                opts["sub_mode"] = a["subtitles"]
    opts["quality"] = body.get("quality") if body.get("quality") in ("draft", "final") else db.get_setting("default_quality")
    opts["cast"] = [int(x) for x in (body.get("cast") or []) if str(x).isdigit()][:3]
    if opts.get("location"):
        db.ex("UPDATE locations SET uses=uses+1 WHERE id=?", (opts["location"],))
    pid = pipeline.create_project(fmt, style, lang, (body.get("idea") or "").strip(), vm,
                                  review_script=bool(body.get("review_script", True)) and fmt != "motion",
                                  review_frames=bool(body.get("review_frames", False)),
                                  publish_auto=bool(body.get("publish_auto", False)), opts=opts)
    return {"id": pid}


@app.get("/api/projects/{pid}")
async def get_project(pid: int):
    p = db.project(pid)
    if not p:
        raise HTTPException(404)
    p["title"] = pipeline.nice_title(p["title"], p["script"], p["idea"]) if p["title"] else p["title"]
    card = _card(p)
    card.update({"idea": p["idea"], "script": p["script"], "opts": {k: v for k, v in p["opts"].items() if k not in ("render_sig", "variants", "chat", "pending_edit")},
                 "review_script": bool(p["review_script"]), "review_frames": bool(p["review_frames"]),
                 "publish_auto": bool(p["publish_auto"])})
    card["assets"] = [{"kind": a["kind"], "key": a["key"], "status": a["status"], "url": pipeline.media_rel(a["path"]),
                       "error": a["error"], "credits": a["credits"], "attempts": a["attempts"], "qa": a["meta"].get("qa"),
                       "duration": a["meta"].get("duration")} for a in db.assets(pid)]
    card["voice_mode"] = pipeline.voice_mode(p)
    card["fx"] = pipeline.fx_on(p)
    card["variants"] = [{"title": pipeline.nice_title(v["script"].get("title"), v["script"], ""), "top_text": v["script"].get("top_text", ""),
                         "lines": [s.get("line") for s in v["script"].get("scenes", []) if s.get("line")],
                         "score": v.get("score", 0), "why": v.get("why", "")} for v in (p["opts"].get("variants") or [])]
    card["variant"] = p["opts"].get("variant", 0)
    card["stats"] = db.q("SELECT platform, views, likes, comments, shares FROM video_stats WHERE project_id=?", (pid,))
    card["music_mode"] = pipeline.music_mode(p)
    card["music_volume"] = pipeline.music_volume(p)
    card["schedule"] = db.q("SELECT * FROM schedule WHERE project_id=? AND status='planned' ORDER BY at", (pid,))
    # цена перевода черновика в финал: только видео сцен
    n = len(p["script"].get("scenes", []))
    vm = VIDEO_MODELS.get(p["video_model"] or "veo3_fast", {"credits": 65})
    card["upgrade_usd"] = round(n * vm["credits"] * 0.005, 2)
    card["scene_prices"] = studio.scene_prices(p) if p["script"].get("scenes") else {}
    if p["status"] == "review" and p["review"] == "script" and p["script"].get("scenes"):
        card["plan"] = studio.plan(p)
    card["spend"] = studio.breakdown(pid)
    card["chat"] = p["opts"].get("chat") or []
    hv = db.q1("SELECT vote FROM humor WHERE project_id=?", (pid,))
    card["vote"] = hv["vote"] if hv else 0
    card["pending_edit"] = {k: v for k, v in (p["opts"].get("pending_edit") or {}).items() if k != "script"} or None
    card["aspects"] = {k: v for k, v in (p["opts"].get("aspects") or {}).items()
                       if v and (MEDIA_DIR / v.split("/media/", 1)[-1]).exists()}
    card["fact_mode"] = pipeline.fact_mode(p) if p["format"] == "fact" else None
    card["key_scenes"] = sorted(pipeline.key_scenes(p["script"])) if p["format"] == "fact" else []
    ser = studio.series(p["opts"].get("series"))
    card["series"] = {"id": ser["id"], "name": ser["name"], "n": len(studio.episodes(ser["id"], before=pid)) + 1} if ser else None
    loc = studio.location(p["opts"].get("location"))
    card["location"] = {"id": loc["id"], "name": loc["name"]} if loc else None
    card["events"] = db.q("SELECT ts, level, text FROM events WHERE project_id=? ORDER BY id DESC LIMIT 60", (pid,))
    card["pubs"] = publish.status(pid)
    card["running"] = pid in pipeline._running
    return card


@app.put("/api/projects/{pid}/script")
async def save_script(pid: int, body: dict):
    p = db.project(pid)
    if not p:
        raise HTTPException(404)
    if pid in pipeline._running:
        raise HTTPException(409, "Ролик сейчас генерируется — дождись паузы")
    if p["format"] == "remix":
        raise HTTPException(400, "В «Переиграть ролик» сцены задаёт оригинал — меняй подпись и героев")
    sc = pipeline._clean_script(body.get("script") or {}, p["format"], pipeline.scene_cap(p))
    db.update_project(pid, script=sc, title=sc.get("title") or p["title"])
    db.log(pid, "Сценарий изменён вручную")
    if p["status"] == "done":
        # перегенерируется только то, что поменялось
        pipeline.kick(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/rescript")
async def rescript(pid: int, body: dict):
    p = db.project(pid)
    if pid in pipeline._running:
        raise HTTPException(409, "Ролик сейчас генерируется")
    opts = p["opts"]
    opts.pop("ok_script", None)
    opts.pop("ok_frames", None)
    if body.get("idea") is not None:
        db.update_project(pid, idea=body["idea"])
    db.update_project(pid, script={}, opts=opts, review_script=1)
    pipeline.kick(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/approve")
async def approve(pid: int, body: dict):
    pipeline.approve(pid, body.get("what", "script"))
    return {"ok": True}


@app.post("/api/projects/{pid}/regen")
async def regen(pid: int, body: dict):
    pipeline.regenerate(pid, body["kind"], body["key"])
    return {"ok": True}


@app.post("/api/projects/{pid}/retry")
async def retry(pid: int):
    pipeline.retry(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/stop")
async def stop(pid: int):
    pipeline.stop(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/options")
async def options(pid: int, body: dict):
    """Правки финала без перегенерации: подпись сверху, текст поста, субтитры, автопубликация."""
    p = db.project(pid)
    sc = p["script"]
    for k in ("top_text", "caption"):
        if k in body:
            sc[k] = str(body[k])
    if "hashtags" in body:
        sc["hashtags"] = [h.strip().lstrip("#") for h in body["hashtags"] if h.strip()]
    opts = p["opts"]
    for k in ("sub_mode", "music", "voices", "fx"):
        if k in body:
            opts[k] = body[k]
    if "music_volume" in body:
        opts["music_volume"] = max(0.0, min(0.6, float(body["music_volume"])))
    if "trim" in body:
        tr = opts.get("trim") or {}
        for sid, v in (body["trim"] or {}).items():
            a, b = float(v[0] or 0), float(v[1] or 0)
            if a <= 0.01 and b <= 0.01:
                tr.pop(sid, None)
            else:
                tr[sid] = [round(max(0, a), 2), round(max(0, b), 2)]
        opts["trim"] = tr
    kw = {"script": sc, "opts": opts}
    if "publish_auto" in body:
        kw["publish_auto"] = int(bool(body["publish_auto"]))
    db.update_project(pid, **kw)
    rerender = any(k in body for k in ("top_text", "sub_mode", "music", "music_volume", "trim", "fx"))
    ready = p["status"] == "done" and p["final"] and Path(p["final"]).exists()
    if not ready or pid in pipeline._running or not (rerender or "voices" in body):
        # ролик не доделан или остановлен — только сохраняем, ничего не запускаем и не тратим
        return {"ok": True, "saved_only": not ready}
    need_music = body.get("music") == "ai" and not (db.asset(pid, "music", "bg") or {}).get("path")
    if "voices" in body or need_music:
        pipeline.kick(pid)  # нужна генерация: новый трек (≈ $0.06) или другие голоса
    else:
        pipeline.rerender(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/variant")
async def variant(pid: int, body: dict):
    if pid in pipeline._running:
        raise HTTPException(409, "Ролик сейчас генерируется")
    pipeline.choose_variant(pid, int(body.get("n", 0)))
    return {"ok": True}


@app.post("/api/diag")
async def diag_start():
    extras.start_diag()
    return extras.diag_state()


@app.get("/api/diag")
async def diag_get():
    return extras.diag_state()


@app.get("/api/trends")
async def trends(refresh: int = 0):
    if refresh or not extras.trends_list():
        await extras.fetch_trends()
    return extras.trends_list()


@app.get("/api/analytics")
async def analytics(refresh: int = 0):
    if refresh:
        await extras.fetch_stats()
    return extras.analytics()


# ---------- фоновые задачи (скачивание и разбор долгие — не держим запрос) ----------
JOBS: dict = {}


def _job(coro):
    jid = secrets.token_hex(6)
    JOBS[jid] = {"status": "working", "result": None, "error": "", "ts": time.time()}

    async def run():
        try:
            JOBS[jid].update(status="done", result=await coro)
        except HTTPException as e:
            JOBS[jid].update(status="failed", error=str(e.detail))
        except Exception as e:  # noqa
            JOBS[jid].update(status="failed", error=str(e)[:300] or e.__class__.__name__)
    asyncio.create_task(run())
    for k in [k for k, v in JOBS.items() if time.time() - v["ts"] > 3600]:
        JOBS.pop(k, None)
    return {"job": jid}


@app.get("/api/jobs/{jid}")
async def job_get(jid: str):
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "Сервер перезапустился во время загрузки — попробуй ещё раз")
    return j


@app.post("/api/refs")
async def ref_upload(file: UploadFile):
    data = await file.read()
    if len(data) > 120 * 1024 * 1024:
        raise HTTPException(400, "Видео больше 120 МБ")
    d = MEDIA_DIR / "refs"
    d.mkdir(exist_ok=True)
    raw = d / f"ref_{int(time.time())}{Path(file.filename or 'v.mp4').suffix or '.mp4'}"
    raw.write_bytes(data)
    return _job(extras.analyze_reference(raw))


@app.post("/api/refs/url")
async def ref_url(body: dict):
    async def go():
        try:
            raw, _ = await fetch.download(body.get("url"), "refs")
        except fetch.FetchError as e:
            raise HTTPException(400, str(e))
        return await extras.analyze_reference(raw)
    return _job(go())


@app.get("/api/refs")
async def refs_list():
    import json as _j
    out = []
    for r in db.q("SELECT * FROM refs ORDER BY id DESC LIMIT 12"):
        a = _j.loads(r["analysis"])
        a["id"] = r["id"]
        out.append(a)
    return out


@app.post("/api/refs/{rid}/ideas")
async def ref_ideas(rid: int, body: dict):
    import json as _j
    r = db.q1("SELECT analysis FROM refs WHERE id=?", (rid,))
    if not r:
        raise HTTPException(404, "Образец не найден")
    d = await llm.chat(prompts.ref_ideas_messages(_j.loads(r["analysis"]), body.get("lang") or "ru", body.get("take"), body.get("note") or "",
                                                  body.get("avoid") or [], body.get("mat")), None, "ideas", 1.0)
    items = [i for i in (d.get("ideas") or []) if isinstance(i, dict) and i.get("idea")]
    items.sort(key=lambda i: -float(i.get("score") or 0))
    return items


@app.get("/api/refs/{rid}/remix_price")
async def remix_price(rid: int, quality: str = "final"):
    import json as _j
    r = db.q1("SELECT path, analysis FROM refs WHERE id=?", (rid,))
    if not r:
        raise HTTPException(404)
    an = _j.loads(r["analysis"])
    dur = float(an.get("duration") or 10)
    shots = max(1, int(an.get("shots") or 1))
    img = IMAGE_MODELS.get(db.get_setting("image_model") or "nano-banana-pro", {"credits": 18})["credits"]
    res = "480p" if quality == "draft" else (db.get_setting("talk_resolution") or "720p")
    sec = {"480p": 3, "720p": 12}[res]
    credits = shots * img + dur * sec + 2
    return {"usd": round(credits * 0.005, 2), "seconds": round(dur), "shots": shots, "res": res}


@app.post("/api/refs/{rid}/reanalyze")
async def ref_reanalyze(rid: int):
    r = db.q1("SELECT path FROM refs WHERE id=?", (rid,))
    if not r or not Path(r["path"]).exists():
        raise HTTPException(400, "Файл образца не сохранился — загрузи ролик заново")
    return _job(extras.analyze_reference(Path(r["path"]), replace_id=rid))


@app.delete("/api/refs/{rid}")
async def ref_del(rid: int):
    r = db.q1("SELECT path FROM refs WHERE id=?", (rid,))
    if r:
        Path(r["path"]).unlink(missing_ok=True)
    db.ex("DELETE FROM refs WHERE id=?", (rid,))
    return {"ok": True}


@app.post("/api/projects/{pid}/upgrade")
async def upgrade(pid: int):
    pipeline.upgrade(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/translate")
async def translate(pid: int, body: dict):
    lang = body.get("lang") if body.get("lang") in LANGS else "en"
    nid = await pipeline.translate(pid, lang)
    return {"id": nid}


@app.post("/api/projects/{pid}/to_cast")
async def to_cast(pid: int, body: dict):
    cid = pipeline.add_to_cast(pid, body.get("char_id", ""))
    return {"id": cid}


@app.post("/api/projects/{pid}/schedule")
async def schedule_add(pid: int, body: dict):
    at = float(body.get("at") or 0)
    if at < time.time() - 60:
        raise HTTPException(400, "Время уже прошло")
    plats = [x for x in (body.get("platforms") or []) if x in publish.PLATFORMS]
    sid = db.ex("INSERT INTO schedule(project_id,at,platforms,status,created) VALUES(?,?,?,?,?)",
                (pid, at, ",".join(plats), "planned", time.time()))
    db.log(pid, "Публикация запланирована")
    return {"id": sid}


# ---------- календарь ----------
@app.get("/api/schedule")
async def schedule_list():
    rows = db.q("""SELECT s.*, p.title, p.cover, p.format, p.style, p.status pstatus, p.idea FROM schedule s
                   LEFT JOIN projects p ON p.id=s.project_id WHERE s.at > ? ORDER BY s.at""", (time.time() - 7 * 86400,))
    for r in rows:
        r["cover"] = pipeline.media_rel(r["cover"])
        r["title"] = pipeline.nice_title(r["title"] or "", {}, r["idea"] or "")
    return {"items": rows, "paused": db.get_setting("queue_paused") == "1"}


@app.put("/api/schedule/{sid}")
async def schedule_edit(sid: int, body: dict):
    if "at" in body:
        db.ex("UPDATE schedule SET at=?, status='planned', error='' WHERE id=?", (float(body["at"]), sid))
    if "platforms" in body:
        db.ex("UPDATE schedule SET platforms=? WHERE id=?", (",".join(body["platforms"]), sid))
    return {"ok": True}


@app.delete("/api/schedule/{sid}")
async def schedule_del(sid: int):
    db.ex("DELETE FROM schedule WHERE id=?", (sid,))
    return {"ok": True}


@app.post("/api/schedule/{sid}/now")
async def schedule_now(sid: int):
    db.ex("UPDATE schedule SET at=? WHERE id=?", (time.time() - 1, sid))
    asyncio.create_task(autopilot.run_schedule(force=True))
    return {"ok": True}


# ---------- труппа ----------
@app.get("/api/cast")
async def cast_list():
    return db.q("SELECT * FROM cast_members ORDER BY uses DESC, id DESC")


@app.post("/api/cast")
async def cast_create(body: dict):
    """Новый герой вручную: картинка генерируется (≈ $0.09)."""
    name = (body.get("name") or "").strip() or "Герой"
    look = (body.get("look") or "").strip()
    style = body.get("style") if body.get("style") in STYLES else "pixar"
    if not look:
        raise HTTPException(400, "Опиши внешность героя")
    if any("\u0400" <= ch <= "\u04FF" for ch in look):
        tr = await llm.chat([{"role": "system", "content": 'Translate to English a precise visual description for an image generator. Return ONLY JSON {"look":"..."}'},
                             {"role": "user", "content": look}], None, "cast")
        look = tr.get("look") or look
    model = db.get_setting("image_model") or "nano-banana-pro"
    tid = await kie.create_task(model, {"prompt": prompts.character_prompt(style, {"look": look}), "image_input": [],
                                        "aspect_ratio": "16:9", "output_format": "png", "resolution": "1K"})
    urls, cr = await kie.poll(tid, 600)
    d = MEDIA_DIR / "cast"
    d.mkdir(exist_ok=True)
    dst = d / f"cast_{int(time.time())}.png"
    await kie.download(urls[0], dst)
    db.add_spend(None, "kie", "cast", credits=cr)
    vid = body.get("voice_id") if body.get("voice_id") in VOICE_INFO else pipeline.default_voice(0, look)
    cid = db.ex("INSERT INTO cast_members(created,name,look,voice,voice_id,style,image) VALUES(?,?,?,?,?,?,?)",
                (time.time(), name, look, "", vid, style, pipeline.media_rel(dst)))
    return {"id": cid}


@app.put("/api/cast/{cid}")
async def cast_edit(cid: int, body: dict):
    for k in ("name", "look", "voice_id", "voice"):
        if k in body:
            db.ex(f"UPDATE cast_members SET {k}=? WHERE id=?", (str(body[k]), cid))
    return {"ok": True}


@app.delete("/api/cast/{cid}")
async def cast_del(cid: int):
    db.ex("DELETE FROM cast_members WHERE id=?", (cid,))
    return {"ok": True}


# ---------- режиссёр, правка словами, форматы ----------
@app.post("/api/projects/{pid}/director")
async def director(pid: int, body: dict):
    msg = (body.get("message") or "").strip()
    if not msg:
        raise HTTPException(400, "Напиши, что поменять")
    if pid in pipeline._running:
        raise HTTPException(409, "Ролик сейчас генерируется — дождись паузы")
    try:
        return await studio.director(pid, msg, body.get("scene") or None)
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.post("/api/projects/{pid}/director/apply")
async def director_apply(pid: int):
    try:
        return studio.apply_edit(pid)
    except RuntimeError as e:
        raise HTTPException(409, str(e))


@app.post("/api/projects/{pid}/director/cancel")
async def director_cancel(pid: int):
    studio.cancel_edit(pid)
    return {"ok": True}


@app.post("/api/projects/{pid}/director/clear")
async def director_clear(pid: int):
    p = db.project(pid)
    opts = p["opts"]
    opts.pop("chat", None)
    opts.pop("pending_edit", None)
    db.update_project(pid, opts=opts)
    return {"ok": True}


@app.post("/api/projects/{pid}/reframe")
async def reframe(pid: int, body: dict):
    ratio = body.get("ratio") if body.get("ratio") in ("16:9", "1:1") else "16:9"
    try:
        return {"url": await studio.reframe(pid, ratio)}
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.post("/api/projects/{pid}/fact_mode")
async def set_fact_mode(pid: int, body: dict):
    p = db.project(pid)
    mode = "veo" if body.get("mode") == "veo" else "kenburns"
    opts = p["opts"]
    opts["fact_mode"] = mode
    db.update_project(pid, opts=opts)
    if p["status"] == "done" and pid not in pipeline._running:
        pipeline.kick(pid)
    return {"ok": True}


@app.post("/api/motion/upload")
async def motion_upload(file: UploadFile):
    data = await file.read()
    if len(data) > 100 * 1024 * 1024:
        raise HTTPException(400, "Видео больше 100 МБ")
    d = MEDIA_DIR / "motion"
    d.mkdir(exist_ok=True)
    raw = d / f"raw_{int(time.time())}{Path(file.filename or 'v.mp4').suffix or '.mp4'}"
    raw.write_bytes(data)
    return await _motion_prepare(raw)


@app.post("/api/motion/url")
async def motion_url(body: dict):
    async def go():
        try:
            raw, _ = await fetch.download(body.get("url"), "motion")
        except fetch.FetchError as e:
            raise HTTPException(400, str(e))
        return await _motion_prepare(raw)
    return _job(go())


async def _motion_prepare(raw: Path):
    d = MEDIA_DIR / "motion"
    dur = render.duration(raw)
    if dur < 3:
        raw.unlink(missing_ok=True)
        raise HTTPException(400, "Видео короче 3 секунд")
    dst = d / f"motion_{int(time.time())}.mp4"
    try:
        await asyncio.to_thread(render.run, ["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-t", "30",
                                             "-vf", "scale='min(1080,iw)':-2,fps=30", "-c:v", "libx264", "-preset", "veryfast",
                                             "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", str(dst)])
    finally:
        raw.unlink(missing_ok=True)
    cov = dst.with_suffix(".jpg")
    render.run(["ffmpeg", "-y", "-v", "error", "-ss", "0.5", "-i", str(dst), "-frames:v", "1", "-vf", "scale=360:-2", str(cov)])
    secs = round(min(30.0, render.duration(dst)), 1)
    return {"video": pipeline.media_rel(dst), "cover": pipeline.media_rel(cov), "seconds": secs}


# ---------- мой юмор ----------
@app.post("/api/humor")
async def humor_vote(body: dict):
    text = (body.get("text") or "").strip()[:1200]
    vote = 1 if int(body.get("vote") or 0) > 0 else -1
    pid = int(body.get("project_id") or 0)
    if pid and not text:
        p = db.project(pid)
        sc = p["script"]
        names = {c["id"]: c["name"] for c in sc.get("characters", [])}
        lines = [f"{names.get(s.get('speaker'), '')}: {s['line']}" if names.get(s.get("speaker")) else s["line"]
                 for s in sc.get("scenes", []) if (s.get("line") or "").strip()]
        text = " / ".join(filter(None, [sc.get("top_text", ""), *lines]))[:1200]
    if not text:
        raise HTTPException(400, "Пусто")
    if pid:
        db.ex("DELETE FROM humor WHERE project_id=?", (pid,))
    else:
        db.ex("DELETE FROM humor WHERE text=?", (text,))
    db.ex("INSERT INTO humor(created,kind,text,vote,project_id) VALUES(?,?,?,?,?)",
          (time.time(), "video" if pid else "idea", text, vote, pid))
    return {"ok": True}


@app.get("/api/humor")
async def humor_list():
    return db.q("SELECT * FROM humor ORDER BY id DESC LIMIT 200")


@app.delete("/api/humor/{hid}")
async def humor_del(hid: int):
    db.ex("DELETE FROM humor WHERE id=?", (hid,))
    return {"ok": True}


# ---------- локации ----------
@app.get("/api/locations")
async def locations_list():
    return db.q("SELECT * FROM locations ORDER BY uses DESC, id DESC")


@app.post("/api/locations")
async def location_create(body: dict):
    desc = (body.get("description") or "").strip()
    if not desc:
        raise HTTPException(400, "Опиши место")
    style = body.get("style") if body.get("style") in STYLES else "pixar"
    return {"id": await studio.create_location((body.get("name") or "").strip(), desc, style)}


@app.post("/api/projects/{pid}/to_location")
async def to_location(pid: int, body: dict):
    try:
        return {"id": studio.location_from_project(pid, (body.get("name") or "").strip())}
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.put("/api/locations/{lid}")
async def location_edit(lid: int, body: dict):
    for k in ("name", "description"):
        if k in body:
            db.ex(f"UPDATE locations SET {k}=? WHERE id=?", (str(body[k]), lid))
    return {"ok": True}


@app.delete("/api/locations/{lid}")
async def location_del(lid: int):
    db.ex("DELETE FROM locations WHERE id=?", (lid,))
    return {"ok": True}


# ---------- сериалы ----------
@app.get("/api/series")
async def series_list():
    out = []
    for s in db.q("SELECT * FROM series ORDER BY id DESC"):
        eps = studio.episodes(s["id"])
        s["episodes"] = eps[-12:][::-1]
        s["count"] = len(eps)
        out.append(s)
    return out


@app.post("/api/series")
async def series_create(body: dict):
    name = (body.get("name") or "").strip()
    premise = (body.get("premise") or "").strip()
    if not name or not premise:
        raise HTTPException(400, "Нужны название и завязка сериала")
    style = body.get("style") if body.get("style") in STYLES else "pixar"
    lang = body.get("lang") if body.get("lang") in LANGS else "ru"
    cast = ",".join(str(int(x)) for x in (body.get("cast") or []) if str(x).isdigit())
    loc = int(body["location"]) if str(body.get("location") or "").isdigit() else 0
    sid = db.ex("INSERT INTO series(created,name,premise,style,lang,cast_ids,location_id,active) VALUES(?,?,?,?,?,?,?,1)",
                (time.time(), name, premise, style, lang, cast, loc))
    return {"id": sid}


@app.put("/api/series/{sid}")
async def series_edit(sid: int, body: dict):
    for k in ("name", "premise"):
        if k in body:
            db.ex(f"UPDATE series SET {k}=? WHERE id=?", (str(body[k]), sid))
    if "active" in body:
        db.ex("UPDATE series SET active=? WHERE id=?", (int(bool(body["active"])), sid))
    return {"ok": True}


@app.delete("/api/series/{sid}")
async def series_del(sid: int):
    db.ex("DELETE FROM series WHERE id=?", (sid,))
    return {"ok": True}


@app.post("/api/series/{sid}/next")
async def series_next(sid: int, body: dict):
    try:
        pid = studio.next_episode(sid, (body.get("idea") or "").strip(),
                                  body.get("quality") if body.get("quality") in ("draft", "final") else None,
                                  review=bool(body.get("review_script", True)))
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    return {"id": pid}


# ---------- музыка ----------
@app.get("/api/music")
async def music_list():
    rows = db.q("SELECT * FROM music ORDER BY id DESC")
    for r in rows:
        r["url"] = pipeline.media_rel(r["path"])
    return rows


@app.post("/api/music")
async def music_upload(file: UploadFile):
    data = await file.read()
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(400, "Файл больше 25 МБ")
    d = MEDIA_DIR / "music"
    d.mkdir(exist_ok=True)
    raw = d / f"up_{int(time.time())}"
    raw.write_bytes(data)
    dst = d / f"track_{int(time.time())}.mp3"
    try:
        render.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-vn", "-ac", "2", "-ar", "48000", "-b:a", "192k", str(dst)])
    finally:
        raw.unlink(missing_ok=True)
    name = (file.filename or "Трек").rsplit(".", 1)[0][:60]
    mid = db.ex("INSERT INTO music(created,name,path,duration) VALUES(?,?,?,?)", (time.time(), name, str(dst), render.duration(dst)))
    return {"id": mid}


@app.delete("/api/music/{mid}")
async def music_del(mid: int):
    r = db.q1("SELECT path FROM music WHERE id=?", (mid,))
    if r:
        Path(r["path"]).unlink(missing_ok=True)
    db.ex("DELETE FROM music WHERE id=?", (mid,))
    return {"ok": True}


@app.post("/api/hook")
async def hook():
    return {"ok": True}


@app.post("/api/projects/{pid}/publish")
async def do_publish(pid: int, body: dict):
    targets = [t for t in body.get("platforms", []) if t in publish.PLATFORMS]
    asyncio.create_task(publish.publish_all(pid, targets or None))
    return {"ok": True}


@app.delete("/api/projects/{pid}")
async def delete(pid: int):
    p = db.project(pid)
    if not p:
        return {"ok": True}
    pipeline.stop(pid)
    shutil.rmtree(MEDIA_DIR / f"{p['id']}_{p['secret']}", ignore_errors=True)
    for t in ("assets", "events", "publications"):
        db.ex(f"DELETE FROM {t} WHERE project_id=?", (pid,))
    db.ex("DELETE FROM projects WHERE id=?", (pid,))
    return {"ok": True}


@app.post("/api/ideas")
async def ideas(body: dict):
    if body.get("source") == "jokes":
        jokes = extras.jokes_list()
        if not jokes:
            jokes = await extras.fetch_jokes()
        if not jokes:
            raise HTTPException(503, "Не получилось загрузить анекдоты — попробуй «Придумать новое»")
        d = await llm.chat(prompts.joke_ideas_messages(jokes, body.get("lang") or "ru", body.get("mat"), body.get("avoid") or []), None, "ideas", 0.9)
        items = [dict(i, format="dialog") for i in (d.get("ideas") or []) if isinstance(i, dict) and i.get("lines")]
        items.sort(key=lambda i: -float(i.get("score") or 0))
        return items
    fmt = body.get("format") or ""
    tr = extras.trends_text() if body.get("trends", True) else None
    hits = []
    import json as _j
    for rid in (body.get("hits") or [])[:5]:
        r = db.q1("SELECT analysis FROM refs WHERE id=?", (int(rid),))
        if r:
            hits.append(_j.loads(r["analysis"]))
    d = await llm.chat(prompts.ideas_messages(fmt, body.get("style") or "", body.get("lang") or "ru", body.get("topic") or "", tr, hits),
                       None, "ideas", 1.0)
    items = d.get("ideas", [])
    items.sort(key=lambda i: -float(i.get("score") or 0))
    return items


# ---------- настройки ----------
@app.get("/api/settings")
async def get_settings():
    s = db.all_settings()
    out = {}
    for k, v in s.items():
        if k.startswith("ap_slot_"):
            continue
        out[k] = ("•" * 8 if v else "") if k in SECRET_KEYS else v
    return out


@app.put("/api/settings")
async def put_settings(body: dict):
    for k, v in body.items():
        if k == "password":
            if v and not str(v).startswith("•"):
                if len(str(v)) < 6:
                    raise HTTPException(400, "Пароль минимум 6 символов")
                db.set_setting("password", _hash(str(v)))
            continue
        if k in SECRET_KEYS and (str(v).startswith("•")):
            continue
        db.set_setting(k, str(v).strip() if isinstance(v, str) else v)
    return {"ok": True}


@app.post("/api/check")
async def check_keys():
    """Проверка ключей: баланс Kie и короткий ответ сценариста."""
    out = {}
    try:
        b = await kie.balance()
        out["kie"] = f"ок, баланс ${b * 0.005:.2f}"
    except Exception as e:
        out["kie"] = f"ошибка: {e}"
    try:
        t0 = time.time()
        r = await llm.chat([{"role": "system", "content": 'Return ONLY JSON: {"ok": true, "word": "<one funny Russian word>"}'},
                            {"role": "user", "content": "test"}], None, "check", json_mode=True)
        out["llm"] = f"ок ({db.get_setting('kie_llm_model') if db.get_setting('llm_provider') != 'openrouter' else db.get_setting('llm_model')}, {time.time() - t0:.0f} с): {r.get('word', r)}"
    except Exception as e:
        out["llm"] = f"ошибка: {e}"
    return out


@app.get("/api/stats")
async def stats():
    try:
        bal = await kie.balance()
    except Exception as e:
        bal = None
        err = str(e)
    else:
        err = ""
    try:
        or_bal, or_err = await llm.balance(), ""
    except Exception as e:
        or_bal, or_err = None, str(e)
    now = time.time()
    day = 86400
    def sums(since):
        r = db.q1("SELECT COALESCE(SUM(credits),0) c, COALESCE(SUM(usd),0) u FROM spend WHERE ts>=?", (since,))
        return {"credits": round(r["c"], 1), "usd": round(r["u"] + r["c"] * 0.005, 2)}
    tc, _ = autopilot.spent_today()
    series = []
    for i in range(13, -1, -1):
        a = now - (i + 1) * day
        b = now - i * day
        r = db.q1("SELECT COALESCE(SUM(credits),0) c, COALESCE(SUM(usd),0) u FROM spend WHERE ts>=? AND ts<?", (a, b))
        cnt = db.q1("SELECT COUNT(*) n FROM projects WHERE status='done' AND updated>=? AND updated<?", (a, b))["n"]
        series.append({"ts": b, "usd": round(r["u"] + r["c"] * 0.005, 2), "videos": cnt})
    counts = {r["status"]: r["n"] for r in db.q("SELECT status, COUNT(*) n FROM projects GROUP BY status")}
    avg = db.q1("SELECT AVG(credits*0.005+usd) a FROM projects WHERE status='done'")["a"] or 0
    return {"balance": bal, "balance_usd": round(bal * 0.005, 2) if isinstance(bal, (int, float)) else None,
            "balance_error": err, "or_balance": or_bal, "or_error": or_err, "today": sums(now - day), "week": sums(now - 7 * day), "month": sums(now - 30 * day),
            "today_credits_cal": round(tc, 1), "series": series, "counts": counts, "avg_video_usd": round(avg, 2) if counts.get("done") else None,
            "running": len(pipeline._running)}


# ---------- бренд ----------
@app.post("/api/brand/logo")
async def upload_logo(file: UploadFile):
    d = MEDIA_DIR / "brand"
    d.mkdir(exist_ok=True)
    data = await file.read()
    if len(data) > 8 * 1024 * 1024:
        raise HTTPException(400, "Файл больше 8 МБ")
    dst = d / f"logo_{int(time.time())}.png"
    from PIL import Image
    import io
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    im.thumbnail((800, 800))
    im.save(dst)
    db.set_setting("brand_logo", pipeline.media_rel(dst))
    return {"url": pipeline.media_rel(dst)}


@app.post("/api/brand/logo/generate")
async def gen_logo(body: dict):
    """3 варианта логотипа-значка через Kie, круглая обрезка."""
    name = (body.get("name") or db.get_setting("brand_name") or "").strip()
    hint = (body.get("hint") or "").strip()
    d = MEDIA_DIR / "brand"
    d.mkdir(exist_ok=True)
    looks = ["bold playful 3D mascot icon", "minimal flat vector emblem", "glossy cinematic film-reel style badge"]
    model = db.get_setting("image_model") or "nano-banana-pro"

    async def one(i, look):
        prompt = (f"Logo icon for a short funny AI video channel named '{name}'. {hint}. {look}, "
                  "centered single symbol on a solid flat background, high contrast, no small details, "
                  + (f"may include the word '{name}' in bold readable letters" if name and i == 2 else "no text") +
                  ", square, app-icon quality")
        tid = await kie.create_task(model, {"prompt": prompt, "image_input": [], "aspect_ratio": "1:1", "output_format": "png",
                                            "resolution": "1K"})
        urls, cr = await kie.poll(tid, 600)
        raw = d / f"gen_{int(time.time())}_{i}.png"
        await kie.download(urls[0], raw)
        db.add_spend(None, "kie", "logo", credits=cr)
        from PIL import Image, ImageDraw
        im = Image.open(raw).convert("RGBA").resize((800, 800))
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 799, 799), fill=255)
        im.putalpha(mask)
        out = d / f"cand_{int(time.time())}_{i}.png"
        im.save(out)
        raw.unlink(missing_ok=True)
        return pipeline.media_rel(out)

    res = await asyncio.gather(*[one(i, l) for i, l in enumerate(looks)], return_exceptions=True)
    ok = [r for r in res if isinstance(r, str)]
    if not ok:
        raise HTTPException(500, str(res[0]))
    return ok


@app.post("/api/brand/use")
async def use_logo(body: dict):
    db.set_setting("brand_logo", body.get("url", ""))
    return {"ok": True}


@app.post("/api/brand/preview")
async def brand_preview():
    """Кадр-пример с подписью, субтитрами и водяным знаком — бесплатно, локально."""
    d = MEDIA_DIR / "brand"
    d.mkdir(exist_ok=True)
    s = db.all_settings()
    src = None
    last = db.q1("SELECT path FROM assets WHERE kind='frame' AND status='done' ORDER BY id DESC LIMIT 1")
    if last and Path(last["path"]).exists():
        src = last["path"]

    def make():
        base = d / "pv_base.mp4"
        if src:
            render.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", src, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                        "-t", "2", "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(base)])
        else:
            render.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "gradients=s=1080x1920:c0=0x2b2140:c1=0x0e5a6b:d=2",
                        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "2", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", str(base)])
        mode = s.get("sub_mode") if s.get("sub_mode") in ("word", "phrase") else "phrase"
        ev = [("Пример", 0, 2, 0)] if mode == "word" else [("Вот", 0, 1, 0), ("так", 0.3, 1, 0), ("выглядят", 0.6, 1.5, 0), ("субтитры", 1.0, 2, 0)]
        ass = d / "pv.ass"
        render.build_ass(ass, 2, "Тот самый глава семьи", ev, mode, s.get("brand_handle", ""), s.get("watermark_pos", "bottom"),
                         float(s.get("watermark_opacity") or 0.55))
        logo = s.get("brand_logo")
        lp = (MEDIA_DIR / logo.split("/media/", 1)[1]) if logo and "/media/" in logo else None
        out = d / "pv.mp4"
        render.finalize(base, ass, out, lp, s.get("watermark_pos", "bottom"), float(s.get("watermark_opacity") or 0.55))
        jpg = d / f"preview_{int(time.time())}.jpg"
        for old in d.glob("preview_*.jpg"):
            old.unlink(missing_ok=True)
        render.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.2", "-i", str(out), "-frames:v", "1", "-vf", "scale=540:-1", str(jpg)])
        return pipeline.media_rel(jpg)

    return {"url": await asyncio.to_thread(make)}


# ---------- каналы ----------
@app.get("/api/channels")
async def channels():
    s = db.all_settings()
    return {
        "telegram": {"ok": publish.configured("telegram", s), "chats": s["tg_chat_ids"]},
        "youtube": {"ok": publish.configured("youtube", s), "has_client": bool(s["yt_client_id"] and s["yt_client_secret"]),
                    "name": db.get_setting("yt_channel_name"), "privacy": s["yt_privacy"]},
        "instagram": {"ok": publish.configured("instagram", s), "username": db.get_setting("ig_username")},
        "tiktok": {"ok": publish.configured("tiktok", s), "has_client": bool(s["tt_client_key"] and s["tt_client_secret"]),
                   "mode": s["tt_mode"], "redirect": publish.tt_redirect()},
        "targets": [t for t in s["publish_targets"].split(",") if t],
    }


@app.post("/api/channels/telegram/test")
async def tg_test():
    import httpx
    s = db.all_settings()
    res = []
    for chat in [c.strip() for c in s["tg_chat_ids"].replace("\n", ",").split(",") if c.strip()]:
        async with httpx.AsyncClient(timeout=20) as c:
            r = (await c.get(f"https://api.telegram.org/bot{s['tg_bot_token']}/getChat", params={"chat_id": chat})).json()
        res.append({"chat": chat, "ok": r.get("ok"), "title": (r.get("result") or {}).get("title") or r.get("description")})
    return res


@app.get("/api/channels/youtube/url")
async def yt_url():
    return {"url": publish.yt_auth_url()}


@app.post("/api/channels/youtube/code")
async def yt_code(body: dict):
    try:
        name = await publish.yt_exchange(body.get("url", ""))
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"name": name}


@app.post("/api/channels/instagram")
async def ig_set(body: dict):
    try:
        u = await publish.ig_check((body.get("token") or "").strip())
    except Exception as e:
        raise HTTPException(400, str(e))
    return {"username": u}


@app.post("/api/channels/{platform}/disconnect")
async def disconnect(platform: str):
    keys = {"youtube": ["yt_refresh_token", "yt_channel_name"], "instagram": ["ig_access_token", "ig_user_id", "ig_username"],
            "tiktok": ["tt_refresh_token"], "telegram": ["tg_chat_ids"]}.get(platform, [])
    for k in keys:
        db.set_setting(k, "")
    return {"ok": True}


@app.get("/api/oauth/tiktok/start")
async def tt_start(req: Request):
    if not authed(req):
        return RedirectResponse("/")
    st = secrets.token_urlsafe(16)
    db.set_setting("tt_state", st)
    return RedirectResponse(publish.tt_auth_url(st))


@app.get("/api/oauth/tiktok")
async def tt_callback(code: str = "", state: str = "", error: str = ""):
    if error or not code or state != db.get_setting("tt_state"):
        return RedirectResponse("/channels?tiktok=error")
    try:
        await publish.tt_exchange(code)
    except Exception:
        return RedirectResponse("/channels?tiktok=error")
    return RedirectResponse("/channels?tiktok=ok")


# ---------- статика ----------
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")
if (WEB_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")


@app.get("/{path:path}")
async def spa(path: str):
    f = WEB_DIST / path
    if path and f.is_file() and WEB_DIST in f.resolve().parents:
        return FileResponse(f, headers={"Cache-Control": "public, max-age=3600"})
    idx = WEB_DIST / "index.html"
    if idx.exists():
        return HTMLResponse(idx.read_text(), headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    return HTMLResponse("<h1>Kadro</h1><p>Фронтенд не собран</p>")
