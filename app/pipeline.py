"""Конвейер: сценарий -> персонажи -> кадры -> (озвучка) -> оживление -> склейка -> публикация.
Каждый шаг идемпотентен: готовое не заказывается повторно, начатые задачи Kie дожидаются после перезапуска."""
import asyncio
import json
import os
import secrets
import shutil
import time
import traceback
from pathlib import Path

from . import db, kie, llm, prompts, render
from .config import MEDIA_DIR, STYLES, VOICE_INFO, VOICES

PROJECT_SLOTS = asyncio.Semaphore(2)
KIE_SLOTS = asyncio.Semaphore(4)
_running: set[int] = set()

WEIGHTS = [("script", 5), ("characters", 10), ("frames", 22), ("voice", 4), ("animate", 49), ("render", 10)]


# ---------- пути и ссылки ----------
def pdir(p):
    d = MEDIA_DIR / f"{p['id']}_{p['secret']}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def public_url(p, path):
    base = (db.get_setting("public_url") or os.environ.get("KADRO_PUBLIC_URL", "")).rstrip("/")
    rel = Path(path).resolve().relative_to(MEDIA_DIR.resolve())
    return f"{base}/media/{rel.as_posix()}"


def media_rel(path):
    if not path:
        return ""
    try:
        return "/media/" + Path(path).resolve().relative_to(MEDIA_DIR.resolve()).as_posix()
    except Exception:
        return ""


# ---------- создание ----------
def create_project(fmt, style, lang, idea, video_model=None, review_script=True, review_frames=False,
                   publish_auto=False, autopilot=False, opts=None):
    now = time.time()
    pid = db.ex(
        """INSERT INTO projects(created,updated,format,style,lang,idea,video_model,image_model,status,stage,review,
           secret,autopilot,review_script,review_frames,publish_auto,opts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (now, now, fmt, style, lang, idea, video_model or db.get_setting("video_model"), db.get_setting("image_model"),
         "queued", "script", "", secrets.token_hex(8), int(autopilot), int(review_script), int(review_frames),
         int(publish_auto), __import__("json").dumps(opts or {}, ensure_ascii=False)))
    db.log(pid, "Ролик создан")
    kick(pid)
    return pid


_tasks: set = set()


def kick(pid):
    if pid in _running:
        return
    db.update_project(pid, status="queued")
    t = asyncio.get_event_loop().create_task(_run(pid))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


def _set_progress(pid, stage, frac):
    done = 0
    for name, w in WEIGHTS:
        if name == stage:
            done += w * max(0.0, min(1.0, frac))
            break
        done += w
    db.update_project(pid, stage=stage, progress=round(min(99.0, done), 1))


async def _run(pid):
    if pid in _running:
        return
    _running.add(pid)
    try:
        async with PROJECT_SLOTS:
            p = db.project(pid)
            if not p or p["status"] in ("stopped",):
                return
            db.update_project(pid, status="running", error="")
            try:
                await _pipeline(pid)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa
                db.update_project(pid, status="failed", error=str(e)[:500])
                db.log(pid, f"Ошибка: {e}", "error")
                traceback.print_exc()
    finally:
        _running.discard(pid)


def stopped(pid):
    p = db.project(pid)
    return not p or p["status"] == "stopped"


# ---------- генерация через Kie с защитой от повторных трат ----------
async def _kie_asset(p, kind, key, model, inp, ext, prompt_sig):
    pid = p["id"]
    a = db.ensure_asset(pid, kind, key, prompt_sig)
    if a["meta"].get("kb"):
        meta = a["meta"]
        old = meta.pop("veo_path", "")
        sig_old = meta.pop("veo_sig", "")
        meta.pop("kb", None)
        if old and sig_old == prompt_sig and Path(old).exists():
            db.update_asset(a["id"], status="done", path=old, prompt=prompt_sig, meta=meta)
            return old
        db.update_asset(a["id"], status="pending", task_id="", path="", prompt=prompt_sig, attempts=0, error="", meta=meta)
        a = db.asset(pid, kind, key)
    # старые записи (до v2) просто переподписываем — без новой генерации
    if a["status"] == "done" and not a["prompt"].startswith("v2:") and a["prompt"] != "":
        db.update_asset(a["id"], prompt=prompt_sig)
        a = db.asset(pid, kind, key)
    # сцена изменилась (правка сценария) — переделываем только этот элемент
    if a["status"] == "done" and a["prompt"] != prompt_sig and not a["meta"].get("locked"):
        db.update_asset(a["id"], status="pending", task_id="", path="", prompt=prompt_sig, attempts=0, error="")
        a = db.asset(pid, kind, key)
    if a["status"] == "done" and a["path"] and Path(a["path"]).exists():
        return a["path"]
    if a["prompt"] != prompt_sig:
        db.update_asset(a["id"], prompt=prompt_sig)
    dest = pdir(p) / f"{kind}_{key}_{int(time.time())}{ext}"
    attempts = a["attempts"]
    last_err = ""
    while attempts < 3:
        if stopped(pid):
            raise RuntimeError("Остановлено")
        async with KIE_SLOTS:
            try:
                tid = a["task_id"]
                if not tid:
                    tid = await kie.create_task(model, inp)
                    db.update_asset(a["id"], task_id=tid, status="working", error="")
                    db.log(pid, f"{_kind_ru(kind)} {key}: задача отправлена")
                urls, credits = await kie.poll(tid, timeout=1800 if kind == "clip" else 600)
                await kie.download(urls[0], dest)
                meta = (db.asset(pid, kind, key) or {}).get("meta") or {}
                if ext in (".mp4", ".mp3"):
                    meta["duration"] = round(render.duration(dest), 2)
                db.update_asset(a["id"], status="done", path=str(dest), credits=a["credits"] + credits, error="", meta=meta)
                db.add_spend(pid, "kie", f"{kind}:{key}", credits=credits)
                return str(dest)
            except Exception as e:
                attempts += 1
                last_err = str(e)
                # Задачу сбрасываем только если Kie её отклонил (за отклонённые не платим).
                # Если упало скачивание или ожидание — оставляем ту же задачу, чтобы не платить второй раз.
                keep = "" if isinstance(e, kie.TaskFailed) else (db.asset(pid, kind, key) or {}).get("task_id", "")
                db.update_asset(a["id"], task_id=keep, status="failed" if attempts >= 3 else "pending",
                                attempts=attempts, error=last_err[:300])
                db.log(pid, f"{_kind_ru(kind)} {key}: {last_err[:200]} (попытка {attempts}/3)", "warn")
                a = db.asset(pid, kind, key)
                if "ключ" in last_err or "credit" in last_err.lower() or "balance" in last_err.lower():
                    break
                await asyncio.sleep(3)
    raise RuntimeError(f"{_kind_ru(kind)} {key}: {last_err}")


def _sig(*parts):
    """Подпись элемента по содержанию сцены (не по тексту промпта), чтобы улучшения промптов не вызывали перегенерацию."""
    import hashlib
    raw = json.dumps(parts, ensure_ascii=False, default=str)
    return "v2:" + hashlib.sha1(raw.encode()).hexdigest()


def _kind_ru(kind):
    return {"char": "Персонаж", "frame": "Кадр", "clip": "Сцена", "voice": "Озвучка", "music": "Музыка"}.get(kind, kind)


def _image_input(p, prompt, refs, aspect):
    model = p["image_model"] or "nano-banana-pro"
    inp = {"prompt": prompt, "image_input": refs[:8], "aspect_ratio": aspect, "output_format": "png"}
    inp["resolution"] = "2K" if model == "nano-banana-pro" else "1K"
    return model, inp


def quality(p):
    return p["opts"].get("quality") or "final"


def video_model(p):
    return "veo3_lite" if quality(p) == "draft" else (p["video_model"] or "veo3_fast")


def _video_input(p, prompt, frame_url, seconds):
    m = video_model(p)
    res = "720p" if quality(p) == "draft" else (db.get_setting("resolution") or "1080p")
    if m == "kling3":
        return "kling-3.0/video", {"prompt": prompt, "image_urls": [frame_url], "duration": str(seconds),
                                   "aspect_ratio": "9:16", "mode": "std", "sound": True, "multi_shots": False}
    return "veo-3-1", {"prompt": prompt, "model": m, "generation_type": "FIRST_AND_LAST_FRAMES_2_VIDEO",
                       "image_urls": [frame_url], "aspect_ratio": "9:16", "resolution": res, "duration": seconds}


def _talk_input(p, prompt, frame_url, audio_url):
    res = "480p" if quality(p) == "draft" else (db.get_setting("talk_resolution") or "720p")
    return "infinitalk/from-audio", {"image_url": frame_url, "audio_url": audio_url, "prompt": prompt, "resolution": res}


def _tts_input(text, voice):
    return "elevenlabs/text-to-speech-multilingual-v2", {
        "text": text, "voice": voice, "stability": 0.45, "similarity_boost": 0.8, "style": 0.3, "speed": 1.04}


def voice_mode(p):
    if p["format"] != "dialog":
        return "veo"
    return p["opts"].get("voices") or db.get_setting("dialog_voices") or "fixed"


def default_voice(i, look=""):
    lk = (look or "").lower()
    fem = any(w in lk for w in ("woman", "girl", "female", "lady", "grandma", "mother", "queen", "she "))
    pool = [k for k, v in VOICE_INFO.items() if v[1] == ("f" if fem else "m")]
    return pool[i % len(pool)]


# ---------- ИИ-проверка ----------
async def _qa(p, kind, key, path, msgs_fn):
    """Проверка кадра/клипа зрением ИИ. Результат кешируется по файлу — повторно не платим."""
    if db.get_setting("auto_qa") != "1":
        return {"ok": True}
    a = db.asset(p["id"], kind, key)
    meta = a["meta"]
    if meta.get("qa_path") == Path(path).name:
        return meta.get("qa") or {"ok": True}
    try:
        if kind == "clip":
            sheet = pdir(p) / f"qa_{key}.jpg"
            dur = render.duration(path) or 4
            shots = []
            for j, f in enumerate((0.15, 0.5, 0.85)):
                sp = pdir(p) / f"qa_{key}_{j}.jpg"
                render.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{dur * f:.2f}", "-i", str(path), "-frames:v", "1",
                            "-vf", "scale=360:-2", str(sp)])
                shots.append(sp)
            render.run(["ffmpeg", "-y", "-v", "error", *sum([["-i", str(x)] for x in shots], []),
                        "-filter_complex", "hstack=inputs=3", str(sheet)])
            for x in shots:
                x.unlink(missing_ok=True)
            url = public_url(p, sheet)
            msgs = prompts.qa_clip_messages(url)
        else:
            msgs = msgs_fn(public_url(p, path))
        res = await llm.chat(msgs, p["id"], "qa", json_mode=True)
        res = {"ok": bool(res.get("ok", True)), "text": bool(res.get("text")), "issues": [str(x) for x in (res.get("issues") or [])][:3]}
    except Exception as e:
        res = {"ok": True, "skipped": str(e)[:120]}
    meta = db.asset(p["id"], kind, key)["meta"]
    meta["qa"] = res
    meta["qa_path"] = Path(path).name
    db.update_asset(a["id"], meta=meta)
    return res


async def _with_qa(p, kind, key, make, msgs_fn=None):
    """Сгенерировать, проверить; при браке — переделать один раз автоматически."""
    path = await make()
    res = await _qa(p, kind, key, path, msgs_fn)
    if res.get("ok", True):
        return path
    a = db.asset(p["id"], kind, key)
    meta = a["meta"]
    issues = ", ".join(res.get("issues") or []) or ("текст в кадре" if res.get("text") else "брак")
    if meta.get("qa_regen"):
        db.log(p["id"], f"{_kind_ru(kind)} {key}: ИИ снова видит проблему ({issues}) — проверь вручную", "warn")
        return path
    db.log(p["id"], f"{_kind_ru(kind)} {key}: ИИ-проверка нашла брак ({issues}) — переделываю", "warn")
    meta["qa_regen"] = 1
    db.update_asset(a["id"], status="pending", task_id="", attempts=0, meta=meta)
    path = await make()
    await _qa(p, kind, key, path, msgs_fn)
    return path


def mat_rule(mat):
    if mat == "must":
        return ("SWEARING IS REQUIRED: characters speak like real people in a Russian street comedy sketch — natural Russian mat "
                "(бля, блядь, нахуй, пиздец, охуеть, хули, ёб твою мать etc.) in most lines, placed where a real person would say it, "
                "especially in the punchline. Mat adds flavor but the joke itself must still be genuinely funny. "
                "No insults about ethnicity, religion, disability or sexuality. In English videos use equivalent strong profanity.")
    if mat:
        return "Light swearing is allowed if it makes the punchline land."
    return "No swearing."


# ---------- этапы ----------
def _cast_payload(ids):
    out = []
    for cid in ids or []:
        c = db.q1("SELECT * FROM cast_members WHERE id=?", (cid,))
        if c:
            out.append({"id": f"cast{c['id']}", "name": c["name"], "look": c["look"], "voice": c["voice"], "voice_id": c["voice_id"]})
    return out


def _apply_cast(p, sc):
    """Герои из труппы: внешность, голос и готовая картинка — без новой генерации."""
    for cid in p["opts"].get("cast") or []:
        c = db.q1("SELECT * FROM cast_members WHERE id=?", (cid,))
        if not c:
            continue
        key = f"cast{c['id']}"
        ch = next((x for x in sc["characters"] if x["id"] == key), None)
        if not ch:
            continue
        ch.update({"name": c["name"], "look": c["look"], "voice": c["voice"], "voice_id": c["voice_id"] or ch.get("voice_id", "")})
        src = MEDIA_DIR / c["image"].split("/media/", 1)[1] if c["image"] and "/media/" in c["image"] else None
        if src and src.exists():
            a = db.ensure_asset(p["id"], "char", key)
            if a["status"] != "done":
                dst = pdir(p) / f"char_{key}_{int(time.time())}.png"
                shutil.copy(src, dst)
                db.update_asset(a["id"], status="done", path=str(dst), prompt=_sig(p["style"], c["look"]))
        db.ex("UPDATE cast_members SET uses=uses+1 WHERE id=?", (cid,))
    return sc


async def _write_script(p):
    """Комната сценаристов: 3 варианта с разных углов, редактор оценивает, лучший — основной."""
    extra = mat_rule(p["opts"].get("mat"))
    if p["opts"].get("ref_rule"):
        extra += "\nREFERENCE FORMAT (follow it closely, but new joke and new characters): " + p["opts"]["ref_rule"]
    cast = _cast_payload(p["opts"].get("cast"))
    from . import studio
    loc = studio.location(p["opts"].get("location"))
    if loc:
        extra += f"\nSETTING IS FIXED (use exactly this as 'setting', all scenes happen here): {loc['description']}"
    ser = studio.series(p["opts"].get("series"))
    if ser:
        prev = [e["summary"] for e in studio.episodes(ser["id"], before=p["id"])]
        extra += "\nSERIES: " + prompts.series_rule(dict(ser), prev) + " Make 6-8 scenes, about 30-40 seconds in total."

    async def one(angle):
        msgs = prompts.script_messages(p["format"], p["style"], p["lang"], p["idea"] or "", extra + "\n" + angle,
                                       p["opts"].get("rubric"), cast)
        try:
            big = p["opts"].get("remake")
            sc = _apply_cast(p, _clean_script(await llm.chat(msgs, p["id"], "script", max_tokens=16000 if big else 6000),
                                              p["format"], scene_cap(p)))
            if loc:
                sc["setting"] = loc["description"]
            return sc
        except Exception as e:
            db.log(p["id"], f"Вариант сценария не вышел: {str(e)[:120]}", "warn")
            return None

    variants = [v for v in await asyncio.gather(*[one(a) for a in prompts.ANGLES]) if v and v.get("scenes")]
    if not variants:
        await asyncio.sleep(3)
        v = await one(prompts.ANGLES[0])
        if not v:
            raise RuntimeError("Сценарист не ответил — проверь ключ и баланс Kie")
        variants = [v]
    scores, why, best = [0] * len(variants), [""] * len(variants), 0
    if len(variants) > 1:
        try:
            r = await llm.chat(prompts.critic_messages(variants, p["lang"]), p["id"], "critic")
            scores = [float(x) for x in (r.get("scores") or [])][:len(variants)] + [0] * len(variants)
            scores = scores[:len(variants)]
            why = [str(x) for x in (r.get("why") or [])][:len(variants)] + [""] * len(variants)
            why = why[:len(variants)]
            best = max(range(len(variants)), key=lambda i: scores[i])
        except Exception as e:
            db.log(p["id"], f"Редактор не оценил варианты ({str(e)[:80]}) — беру первый", "warn")
    # доводка шуток: отдельный «панчап»-автор делает реплики смешнее (не в режиме «тот же диалог»)
    if not p["opts"].get("remake") and p["format"] in ("dialog", "meme"):
        try:
            pu = await llm.chat(prompts.punchup_messages(variants[best], p["lang"], p["opts"].get("mat")), p["id"], "punchup", temperature=0.8)
            pu = _clean_script(pu, p["format"])
            if len(pu.get("scenes", [])) == len(variants[best]["scenes"]):
                for s_new, s_old in zip(pu["scenes"], variants[best]["scenes"]):
                    for k in ("in_shot", "shot", "action", "camera", "speaker", "emotion", "seconds", "punch", "sfx", "id"):
                        s_new[k] = s_old.get(k, s_new.get(k))
                pu["characters"] = variants[best]["characters"]
                pu["setting"] = variants[best]["setting"]
                variants[best] = _apply_cast(p, pu)
                if loc:
                    variants[best]["setting"] = loc["description"]
        except Exception as e:
            db.log(p["id"], f"Доводка шуток не вышла ({str(e)[:80]}) — оставляю как есть", "warn")
    opts = db.project(p["id"])["opts"]
    opts["variants"] = [{"script": v, "score": scores[i], "why": why[i]} for i, v in enumerate(variants)]
    opts["variant"] = best
    db.update_project(p["id"], opts=opts)
    db.log(p["id"], f"Комната сценаристов: {len(variants)} варианта, лучший — №{best + 1}" + (f" ({scores[best]:.0f}/10)" if scores[best] else ""))
    return variants[best]


def choose_variant(pid, n):
    p = db.project(pid)
    vs = p["opts"].get("variants") or []
    if not (0 <= n < len(vs)):
        raise RuntimeError("Нет такого варианта")
    sc = vs[n]["script"]
    opts = p["opts"]
    opts["variant"] = n
    db.update_project(pid, script=sc, title=nice_title(sc.get("title"), sc, p["idea"]), opts=opts)
    db.log(pid, f"Выбран вариант сценария №{n + 1}")


async def _pipeline(pid):
    p = db.project(pid)
    if p["format"] == "remix":
        return await _remix(pid)

    # 1. Сценарий
    _set_progress(pid, "script", 0.2)
    if not p["script"].get("scenes"):
        db.log(pid, "Пишу сценарий")
        sc = await (_motion_script(p) if p["format"] == "motion" else _write_script(p))
        db.update_project(pid, script=sc, title=nice_title(sc.get("title"), sc, p["idea"]))
        db.log(pid, f"Сценарий готов: {nice_title(sc.get('title'), sc, p['idea'])}")
        p = db.project(pid)
    if p["review_script"] and not p["opts"].get("ok_script"):
        db.update_project(pid, status="review", review="script", progress=5)
        db.log(pid, "Жду проверки сценария")
        return

    sc = p["script"]
    style = p["style"]
    chars = sc.get("characters", [])
    scenes = sc.get("scenes", [])
    fmt = p["format"]
    vmode = voice_mode(p)

    # 2. Персонажи
    _set_progress(pid, "characters", 0)
    char_refs = {}
    need_chars = [c for c in chars if fmt != "meme" or len(scenes) > 1]

    async def one_char(c):
        async def make():
            return await _kie_asset(p, "char", c["id"], *_image_input(p, prompts.character_prompt(style, c), [], "16:9"),
                                    ".png", _sig(style, c.get("look")))
        path = await make()
        char_refs[c["id"]] = public_url(p, path)
    if need_chars:
        await asyncio.gather(*[one_char(c) for c in need_chars])
    _set_progress(pid, "characters", 1)

    # 3. Кадры (+ ИИ-проверка до дорогого оживления)
    frames = {}
    frame_by_sig = {}
    from . import studio
    loc = studio.location(p["opts"].get("location"))
    loc_file = studio.location_path(loc)
    loc_url = public_url(p, loc_file) if loc_file else None

    async def one_frame(s, env):
        if p["opts"].get("remake"):
            s = dict(s, emotion="")  # в ремейке эмоцию даёт голос — картинки одинаковых планов переиспользуются
        refs = [char_refs[c] for c in s.get("in_shot", []) if c in char_refs]
        sig_refs = "|".join(r.rsplit("/", 1)[-1] for r in refs)
        if env:
            refs.append(env)
        pr = prompts.frame_prompt(style, sc, s, bool(env))
        parts = [style, sc.get("setting"), s.get("shot"), s.get("camera"), s.get("in_shot"), s.get("speaker"), s.get("emotion"), sig_refs]
        if loc_file:
            parts.append(loc_file.name)
        sig = _sig(*parts)
        in_shot = [c for c in chars if c["id"] in s.get("in_shot", [])]

        async def make():
            return await _kie_asset(p, "frame", s["id"], *_image_input(p, pr, refs, "9:16"), ".png", sig)
        # такой же план уже рисуется для другой сцены — берём ту же картинку, второй раз не платим
        if sig in frame_by_sig:
            src = await frame_by_sig[sig]
            a = db.ensure_asset(p["id"], "frame", s["id"], sig)
            if a["status"] != "done" or a["path"] != src:
                db.update_asset(a["id"], status="done", path=src, prompt=sig, task_id="", error="")
            frames[s["id"]] = src
        else:
            fut = asyncio.get_event_loop().create_future()
            frame_by_sig[sig] = fut
            try:
                frames[s["id"]] = await _with_qa(p, "frame", s["id"], make, lambda url: prompts.qa_frame_messages(url, s, in_shot))
                fut.set_result(frames[s["id"]])
            except Exception as e:
                fut.set_exception(e)
                raise
        _set_progress(pid, "frames", len(frames) / max(1, len(scenes)))

    cont = bool(p["opts"].get("continuous")) and fmt != "fact" and len(scenes) > 1
    if scenes and cont:
        # один непрерывный план: рисуем только первый кадр, следующие сцены начинаются с последнего кадра предыдущей
        await one_frame(scenes[0], loc_url)
    elif scenes and loc_url:
        await asyncio.gather(*[one_frame(s, loc_url) for s in scenes])
    elif scenes:
        await one_frame(scenes[0], None)
        env = public_url(p, frames[scenes[0]["id"]])
        await asyncio.gather(*[one_frame(s, env) for s in scenes[1:]])

    p = db.project(pid)
    if p["review_frames"] and not p["opts"].get("ok_frames"):
        db.update_project(pid, status="review", review="frames")
        db.log(pid, "Кадры готовы — жду проверки перед оживлением")
        return

    # 4. Озвучка: рассказчик (факты) или постоянные голоса героев (диалоги)
    voices = {}
    _set_progress(pid, "voice", 0)

    async def one_voice(s, voice):
        txt = (s.get("line") or "").strip()
        if not txt or not voice:
            return
        voices[s["id"]] = await _kie_asset(p, "voice", s["id"], *_tts_input(txt, voice), ".mp3", _sig(voice, txt))

    if fmt == "fact":
        nv = p["opts"].get("voice") or db.get_setting("narrator_voice")
        await asyncio.gather(*[one_voice(s, nv) for s in scenes])
    elif vmode == "fixed":
        vid = {c["id"]: (c.get("voice_id") or default_voice(i, c.get("look"))) for i, c in enumerate(chars)}
        await asyncio.gather(*[one_voice(s, vid.get(s.get("speaker"))) for s in scenes if s.get("speaker") in vid])

    # 5. Оживление + музыка параллельно
    _set_progress(pid, "animate", 0)
    clips = {}

    keys = key_scenes(sc)
    kb = fmt == "fact" and fact_mode(p) == "kenburns"

    async def one_clip(s):
        url = public_url(p, frames[s["id"]])
        frame_sig = Path(frames[s["id"]]).name
        if kb and s["id"] not in keys:
            clips[s["id"]] = await asyncio.to_thread(_kb_clip, p, s, frames[s["id"]], voices.get(s["id"]), scenes.index(s))
            _set_progress(pid, "animate", len(clips) / max(1, len(scenes)))
            return
        if fmt == "motion":
            mv = p["opts"].get("motion_video") or ""
            mfile = MEDIA_DIR / mv.split("/media/", 1)[1] if "/media/" in mv else None
            if not mfile or not mfile.exists():
                raise RuntimeError("Нет видео-образца движения")
            if (p["opts"].get("orientation") or "video") == "image" and render.duration(mfile) > 10.2:
                short = mfile.with_name(mfile.stem + "_10s.mp4")
                if not short.exists():
                    await asyncio.to_thread(render.run, ["ffmpeg", "-y", "-v", "error", "-i", str(mfile), "-t", "10",
                                                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", str(short)])
                mfile = short
            model = db.get_setting("motion_model") or "kling-2.6/motion-control"
            res = "720p" if quality(p) == "draft" else (p["opts"].get("motion_res") or "720p")
            inp = (model, {"prompt": prompts.motion_prompt(style, sc), "input_urls": [url], "video_urls": [public_url(p, mfile)],
                           "mode": res, "character_orientation": p["opts"].get("orientation") or "video"})
            sig = _sig("motion", model, res, frame_sig, mfile.name, p["opts"].get("orientation"))

            async def make_m():
                return await _kie_asset(p, "clip", s["id"], *inp, ".mp4", sig)
            clips[s["id"]] = await make_m()
            _set_progress(pid, "animate", 1)
            return
        spk = next((c for c in chars if c["id"] == s.get("speaker")), {})
        talk = fmt == "dialog" and vmode == "fixed" and s["id"] in voices
        if talk:
            pr = prompts.talk_prompt(style, s, chars)
            sig = _sig("talk", quality(p), frame_sig, Path(voices[s["id"]]).name, s.get("action"), s.get("emotion"))
            inp = _talk_input(p, pr, url, public_url(p, voices[s["id"]]))
        else:
            secs = prompts.scene_seconds(fmt, s, video_model(p))
            pr = prompts.video_prompt(fmt, style, sc, s, p["lang"])
            # в режиме постоянных голосов немые сцены — без речи
            if fmt == "dialog" and vmode == "fixed":
                s2 = dict(s, line="", speaker="")
                pr = prompts.video_prompt("meme", style, sc, s2, p["lang"])
            sig = _sig(video_model(p), quality(p), secs, frame_sig, s.get("line"), s.get("shot"), s.get("action"),
                       s.get("camera"), s.get("speaker"), s.get("emotion"), spk.get("voice"), spk.get("look"), vmode)
            inp = _video_input(p, pr, url, secs)

        async def make():
            return await _kie_asset(p, "clip", s["id"], *inp, ".mp4", sig)
        clips[s["id"]] = await _with_qa(p, "clip", s["id"], make)
        _set_progress(pid, "animate", len(clips) / max(1, len(scenes)))

    music_task = asyncio.create_task(_music(p, sc))
    if cont:
        for i, s in enumerate(scenes):
            if i > 0:
                frames[s["id"]] = await asyncio.to_thread(_cont_frame, p, s, clips[scenes[i - 1]["id"]])
            await one_clip(s)
    else:
        await asyncio.gather(*[one_clip(s) for s in scenes])
    music = await music_task
    sfx_files = {}
    if fx_on(p):
        for name in {s.get("sfx") for s in scenes if s.get("sfx")}:
            f = await sfx_file(name, p["id"])
            if f:
                sfx_files[name] = f

    # 6. Склейка (только если что-то изменилось)
    p = db.project(pid)
    o = p["opts"]
    sig = "|".join(Path(clips[s["id"]]).name for s in scenes) + "|" + "|".join(Path(v).name for v in voices.values())
    sig += "|" + _brand_sig() + "|" + str(o.get("sub_mode", "")) + "|" + sc.get("top_text", "")
    sig += "|" + json.dumps([music and Path(music).name, music_volume(p), o.get("trim", {}), fx_on(p), sorted(sfx_files),
                             [(s.get("punch"), s.get("sfx")) for s in scenes]], default=str)
    if not (p["final"] and Path(p["final"]).exists() and o.get("render_sig") == sig):
        _set_progress(pid, "render", 0.1)
        db.log(pid, "Склеиваю ролик")
        final, dur, cov = await asyncio.to_thread(_render, p, sc, clips, voices, music, sfx_files)
        opts = db.project(pid)["opts"]
        opts["render_sig"] = sig
        db.update_project(pid, final=final, duration=dur, cover=cov, opts=opts)
        db.log(pid, f"Ролик готов ({dur:.0f} с)")

    db.update_project(pid, status="done", stage="done", progress=100, review="")

    # 7. Публикация
    p = db.project(pid)
    if p["publish_auto"] and not p["opts"].get("published_auto"):
        from . import publish
        opts = p["opts"]
        opts["published_auto"] = True
        db.update_project(pid, opts=opts)
        await publish.publish_all(pid)


# ---------- дешёвые факты и повтор движения ----------
def fact_mode(p):
    return p["opts"].get("fact_mode") or db.get_setting("fact_mode") or "kenburns"


def key_scenes(sc):
    """Сцены, которые оживляются настоящим видео в дешёвом режиме: первая (зацепка) и одна ударная."""
    scenes = sc.get("scenes") or []
    if not scenes:
        return set()
    keys = [scenes[0]["id"]]
    punch = next((s["id"] for s in scenes[1:] if s.get("punch")), None)
    if punch:
        keys.append(punch)
    return set(keys)


def _kb_clip(p, s, frame, voice, idx):
    secs = round(max(3.0, (render.duration(voice) if voice else 3.5) + 0.8), 1)
    a = db.ensure_asset(p["id"], "clip", s["id"])
    meta = a["meta"]
    var = (idx + int(meta.get("kb_var") or 0)) % 5
    dst = pdir(p) / f"kb_{s['id']}_{Path(frame).stem[-10:]}_{secs}_{var}.mp4"
    if not dst.exists():
        for old in pdir(p).glob(f"kb_{s['id']}_*.mp4"):
            old.unlink(missing_ok=True)
        render.kenburns(frame, dst, secs, var)
    # готовое видео Veo не выбрасываем — при возврате в режим «всё видео» вернём его бесплатно
    if not meta.get("kb") and a["status"] == "done" and a["path"] and Path(a["path"]).exists() and a["prompt"].startswith("v2:"):
        meta["veo_path"], meta["veo_sig"] = a["path"], a["prompt"]
    meta.update({"kb": 1, "duration": secs})
    db.update_asset(a["id"], status="done", path=str(dst), prompt="kb:" + dst.name, task_id="", error="", meta=meta)
    return str(dst)


def _cont_frame(p, s, prev_clip):
    """Стартовый кадр сцены = последний кадр предыдущего клипа (бесплатно, без генерации)."""
    dst = pdir(p) / f"cont_{s['id']}_{Path(prev_clip).stem[-12:]}.png"
    if not dst.exists():
        for old in pdir(p).glob(f"cont_{s['id']}_*.png"):
            old.unlink(missing_ok=True)
        dur = render.duration(prev_clip) or 4
        render.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{max(0, dur - 0.08):.2f}", "-i", str(prev_clip), "-frames:v", "1", str(dst)])
    a = db.ensure_asset(p["id"], "frame", s["id"])
    db.update_asset(a["id"], status="done", path=str(dst), prompt="cont:" + dst.name, task_id="", error="")
    return str(dst)


async def _motion_script(p):
    o = p["opts"]
    r = await llm.chat(prompts.motion_caption_messages(p["idea"], p["lang"]), p["id"], "script")
    from . import studio
    loc = studio.location(o.get("location"))
    cast = _cast_payload(o.get("cast"))
    if cast:
        ch = cast[0]
    else:
        look = await studio.to_en(o.get("look") or p["idea"] or "funny cartoon character")
        ch = {"id": "c1", "name": "Герой", "look": look, "voice": "", "voice_id": ""}
    sc = {"title": r.get("title") or p["idea"], "top_text": r.get("top_text") or "", "caption": r.get("caption") or "",
          "hashtags": r.get("hashtags") or [], "characters": [ch],
          "setting": loc["description"] if loc else (r.get("setting") or "simple bright room, plain wall"),
          "scenes": [{"id": "s1", "in_shot": [ch["id"]], "speaker": "", "line": "",
                      "shot": "the character stands in the middle of the location facing the camera, whole body visible from head to knees, "
                              "arms relaxed, neutral pose, centered, eye-level medium-wide shot",
                      "camera": "static", "action": "repeats the reference motion"}]}
    return _apply_cast(p, _clean_script(sc, "motion"))


# ---------- эффекты ----------
def fx_on(p):
    return (p["opts"].get("fx") or db.get_setting("fx_default") or "on") == "on"


_sfx_lock = asyncio.Lock()


async def sfx_file(name, pid=None):
    """Звуковой эффект: генерируется один раз на весь сервис и дальше берётся из библиотеки."""
    d = MEDIA_DIR / "sfx"
    d.mkdir(exist_ok=True)
    dst = d / f"{name}.mp3"
    if dst.exists():
        return str(dst)
    async with _sfx_lock:
        if dst.exists():
            return str(dst)
        try:
            dur = {"laugh": 3.0, "crickets": 2.5, "fail": 2.5, "dramatic": 2.5}.get(name, 1.4)
            tid = await kie.create_task("elevenlabs/sound-effect-v2", {"text": prompts.SFX[name], "duration_seconds": dur,
                                                                         "prompt_influence": 0.6, "output_format": "mp3_44100_128"})
            urls, cr = await kie.poll(tid, 300)
            await kie.download(urls[0], dst)
            db.add_spend(pid, "kie", f"sfx:{name}", credits=cr)
            return str(dst)
        except Exception as e:
            if pid:
                db.log(pid, f"Звук «{name}» не получился: {str(e)[:100]}", "warn")
            return None


# ---------- музыка ----------
def music_mode(p):
    return p["opts"].get("music") or db.get_setting("music_default") or "off"


def music_volume(p):
    try:
        return float(p["opts"].get("music_volume") or db.get_setting("music_volume") or 0.14)
    except Exception:
        return 0.14


async def _music(p, sc):
    mode = music_mode(p)
    if mode == "off":
        return None
    if mode.startswith("lib:"):
        r = db.q1("SELECT path FROM music WHERE id=?", (int(mode[4:]),))
        return r["path"] if r and Path(r["path"]).exists() else None
    prompt = (sc.get("music") or sc.get("audio") or "light playful comedy background music").strip()[:380]
    base = (db.get_setting("public_url") or os.environ.get("KADRO_PUBLIC_URL", "")).rstrip("/")
    inp = {"prompt": prompt + ", instrumental, no vocals, loopable background", "customMode": False, "instrumental": True,
           "model": "V4_5", "callBackUrl": f"{base}/api/hook"}
    try:
        return await _kie_asset(p, "music", "bg", "suno", inp, ".mp3", _sig(prompt))
    except Exception as e:
        db.log(p["id"], f"Музыка не получилась ({str(e)[:100]}) — ролик будет без неё", "warn")
        return None


def _brand_sig():
    s = db.all_settings()
    return f"{s['brand_handle']}|{s['brand_logo']}|{s['watermark_pos']}|{s['watermark_opacity']}|{s['sub_mode']}"


_EMOJI = __import__("re").compile("[\U0001F000-\U0001FAFF☀-➿⌀-⏿️‍]+")


def _no_emoji(t):
    return _EMOJI.sub("", t or "").strip()


def nice_title(title, sc=None, idea=""):
    """Человеческое название: без слагов вида midnight_shawarma."""
    import re
    t = _no_emoji(title or "")
    sc = sc or {}
    if not t or re.fullmatch(r"[a-z0-9_\-]+", t):
        alt = _no_emoji(sc.get("top_text") or "") or _no_emoji(sc.get("caption") or "") or (idea or "")
        if alt:
            t = alt
        else:
            t = t.replace("_", " ").replace("-", " ").strip().capitalize()
    t = t.rstrip(":").strip()
    return t[:80]


def scene_cap(p):
    return 30 if (p.get("opts") or {}).get("remake") else 10


def _clean_script(sc, fmt, cap=10):
    """Нормализация сценария. id сцен сохраняются — перестановка и удаление не ломают готовые кадры."""
    import re
    sc = sc if isinstance(sc, dict) else {}
    chars = []
    seen_c = set()
    for i, c in enumerate(sc.get("characters") or []):
        cid = "".join(ch for ch in str(c.get("id") or f"c{i+1}").lower() if ch.isalnum() or ch == "_") or f"c{i+1}"
        while cid in seen_c:
            cid += "x"
        seen_c.add(cid)
        vid = str(c.get("voice_id") or "")
        if vid not in VOICE_INFO:
            vid = default_voice(i, c.get("look"))
        chars.append({"id": cid, "name": str(c.get("name") or cid), "look": str(c.get("look") or ""),
                      "voice": str(c.get("voice") or ""), "voice_id": vid})
    ids = {c["id"] for c in chars}
    raw = sc.get("scenes") or []
    used = set()
    for s in raw:
        sid = str(s.get("id") or "")
        if re.fullmatch(r"s\d+", sid) and sid not in used:
            used.add(sid)
    nxt = 1
    scenes = []
    seen = set()
    for s in raw[:cap]:
        sid = str(s.get("id") or "")
        if not re.fullmatch(r"s\d+", sid) or sid in seen:
            while f"s{nxt}" in used or f"s{nxt}" in seen:
                nxt += 1
            sid = f"s{nxt}"
        seen.add(sid)
        sp = str(s.get("speaker") or "")
        in_shot = [x for x in (s.get("in_shot") or []) if x in ids]
        if sp in ids and sp not in in_shot:
            in_shot.append(sp)
        scenes.append({
            "id": sid, "in_shot": in_shot, "shot": str(s.get("shot") or ""), "action": str(s.get("action") or ""),
            "camera": str(s.get("camera") or ""), "speaker": sp if (sp in ids or sp == "narrator") else "",
            "line": str(s.get("line") or ""), "emotion": str(s.get("emotion") or ""),
            "seconds": int(s["seconds"]) if str(s.get("seconds") or "").isdigit() and 2 <= int(s["seconds"]) <= 10 else 0,
            "punch": bool(s.get("punch")), "sfx": str(s.get("sfx") or "") if str(s.get("sfx") or "") in prompts.SFX else "",
        })
    if fmt == "fact":
        for s in scenes:
            s["speaker"] = "narrator" if s["line"] else ""
    return {
        "title": str(sc.get("title") or ""), "top_text": _no_emoji(str(sc.get("top_text") or "")), "characters": chars,
        "setting": str(sc.get("setting") or ""), "scenes": scenes, "caption": str(sc.get("caption") or ""),
        "hashtags": [str(h).lstrip("#") for h in (sc.get("hashtags") or [])][:10], "audio": str(sc.get("audio") or ""),
        "music": str(sc.get("music") or ""),
    }


def _stray_speech(p, sid, clip):
    """Есть ли в немой сцене чужая речь. Результат запоминается по файлу клипа."""
    a = db.asset(p["id"], "clip", sid)
    if not a or a["meta"].get("kb"):
        return False
    meta = a["meta"]
    name = Path(clip).name
    if meta.get("speech_file") != name:
        meta["speech_words"] = render.speech_words(clip)
        meta["speech_file"] = name
        db.update_asset(a["id"], meta=meta)
        if meta["speech_words"] >= 2:
            db.log(p["id"], f"Сцена {sid}: ИИ-видео добавило лишнюю речь — убрал звук этой сцены, музыка и эффекты остались", "warn")
    return meta.get("speech_words", 0) >= 2


def _render(p, sc, clips, voices, music=None, sfx_files=None):
    d = pdir(p)
    work = d / "render"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()
    fmt = p["format"]
    trim = p["opts"].get("trim") or {}
    chars = [c["id"] for c in sc.get("characters", [])]
    parts, nar_parts, events = [], [], []
    fx = fx_on(p)
    sfx_files = sfx_files or {}
    sfx_track = []
    t = 0.0
    vmode = voice_mode(p)
    for i, s in enumerate(sc["scenes"]):
        clip = clips[s["id"]]
        cd = render.duration(clip)
        # сцена должна быть без голоса, а ИИ-видео придумало речь (часто на английском) — убираем звук клипа
        silent = fmt in ("fact", "motion") or not (s.get("line") or "").strip() or (fmt == "dialog" and vmode == "fixed" and s["id"] not in voices)
        mute = False
        if silent and fmt != "motion" and _stray_speech(p, s["id"], clip):
            mute = True
        part = work / f"p{i:02d}.mp4"
        line = (s.get("line") or "").strip()
        spk = chars.index(s["speaker"]) if s.get("speaker") in chars else 0
        tr = trim.get(s["id"]) or [0, 0]
        cut_a, cut_b = max(0.0, float(tr[0] or 0)), max(0.0, float(tr[1] or 0))
        if fmt == "fact":
            nar = voices.get(s["id"])
            if nar:
                span = render.speech_span(nar) or (0, render.duration(nar))
                L = max(2.6, span[1] + 0.45)
            else:
                span, L = None, min(cd, 4.0)
            st = min(cut_a, max(0.0, cd - 1.0))
            L = render.normalize(clip, part, st, min(cd, st + L), target=L, zoom="push" if fx and s.get("punch") else None, mute=mute)
            nar_parts.append((nar, L))
            if nar and line:
                for w, a, b in render.word_times(line, nar, span, p["lang"]):
                    events.append((w, t + a, t + b, 0))
        else:
            span = render.speech_span(clip) if line else None
            if fmt == "dialog" and span:
                st = max(0.0, span[0] - 0.2)
                en = min(cd, span[1] + 0.45)
                if en - st < 1.4:
                    en = min(cd, st + 1.4)
            else:
                st, en = 0.0, cd
            st = min(st + cut_a, en - 0.6)
            en = max(st + 0.6, en - cut_b)
            zoom = None
            if fx and s.get("punch"):
                zoom = "push"
            elif fx and fmt == "dialog" and i % 2 == 1:
                zoom = "tight"
            L = render.normalize(clip, part, st, en, zoom=zoom, mute=mute)
            if line and span:
                for w, a, b in render.word_times(line, clip, span, p["lang"]):
                    if t + b - st > t and a - st < L:
                        events.append((w, t + max(0, a - st), t + min(L, b - st), spk))
        name = s.get("sfx")
        if fx and name in sfx_files:
            early = name in ("whoosh", "pop", "ding")
            sfx_track.append((sfx_files[name], t + (0.05 if early else max(0.0, L - 0.45))))
        parts.append(part)
        t += L
    base = work / "base.mp4"
    render.concat(parts, base)
    total = render.duration(base) or t
    s = db.all_settings()
    mode = p["opts"].get("sub_mode") or s.get("sub_mode") or "auto"
    if mode == "auto":
        mode = "word" if p["style"] == "pixar" and fmt == "dialog" else "phrase"
    ass = work / "subs.ass"
    render.build_ass(ass, total, sc.get("top_text", ""), events, mode, s.get("brand_handle", ""),
                     s.get("watermark_pos", "bottom"), float(s.get("watermark_opacity") or 0.55))
    nar = None
    if nar_parts:
        nar = work / "narration.wav"
        render.concat_audio(nar_parts, nar)
    logo = s.get("brand_logo")
    logo_path = (MEDIA_DIR / logo.split("/media/", 1)[1]) if logo and "/media/" in logo else None
    final = d / f"final_{int(time.time())}.mp4"
    render.finalize(base, ass, final, logo_path, s.get("watermark_pos", "bottom"), float(s.get("watermark_opacity") or 0.55),
                    narration=nar, bed_volume=0.28 if nar else 1.0, music=music, music_volume=music_volume(p), sfx=sfx_track)
    cov = d / f"cover_{int(time.time())}.jpg"
    first = sc["scenes"][0]["id"] if sc.get("scenes") else None
    fr = db.asset(p["id"], "frame", first) if first else None
    if fr and fr.get("path") and Path(fr["path"]).exists():
        render.run(["ffmpeg", "-y", "-v", "error", "-i", fr["path"], "-vf", "scale=540:-1", "-q:v", "4", str(cov)])
    else:
        render.cover(final, cov, min(1.0, total / 3))
    for old in d.glob("final_*.mp4"):
        if old != final:
            old.unlink(missing_ok=True)
    for old in d.glob("cover_*.jpg"):
        if old != cov:
            old.unlink(missing_ok=True)
    return str(final), total, str(cov)


# ---------- «Переиграть ролик»: та же озвучка, другие герои ----------
def _ref(p):
    r = db.q1("SELECT * FROM refs WHERE id=?", (int(p["opts"].get("ref_id") or 0),))
    if not r or not Path(r["path"]).exists():
        raise RuntimeError("Файл образца не найден — загрузи ролик заново")
    return r, json.loads(r["analysis"])


def _remix_plan(p, src, an):
    """Планы по склейкам оригинала; длинные планы режутся на куски до 14 с (ограничение модели губ)."""
    from . import extras
    dur = render.duration(src) or 10
    cuts = [t for t in extras.cut_times(src) if 0.6 < t < dur - 0.6]
    bounds = [0.0] + cuts + [dur]
    shots = []
    for i in range(len(bounds) - 1):
        a, b = bounds[i], bounds[i + 1]
        if b - a < 0.5 and shots:
            shots[-1]["b"] = b
            continue
        shots.append({"a": a, "b": b, "shot": len(shots)})
    scenes = []
    for sh in shots:
        n = max(1, int(-(-(sh["b"] - sh["a"]) // 14)))
        step = (sh["b"] - sh["a"]) / n
        for k in range(n):
            scenes.append({"id": f"s{len(scenes) + 1}", "a": round(sh["a"] + k * step, 2), "b": round(sh["a"] + (k + 1) * step, 2),
                           "shot_n": sh["shot"], "part": k})
    return scenes[:40]


async def _remix(pid):
    p = db.project(pid)
    r, an = _ref(p)
    src = Path(r["path"])
    o = p["opts"]
    style = p["style"]
    d = pdir(p)
    # 1. План
    _set_progress(pid, "script", 0.3)
    if not p["script"].get("scenes"):
        scenes = await asyncio.to_thread(_remix_plan, p, src, an)
        sc = {"title": o.get("title") or (an.get("caption_text") or an.get("summary") or "Ремейк")[:60],
              "top_text": o.get("top_text") if o.get("top_text") is not None else (an.get("caption_text") or ""),
              "characters": [], "setting": "", "caption": an.get("caption_text") or "", "hashtags": [],
              "scenes": [{"id": s["id"], "in_shot": [], "speaker": "", "line": "", "emotion": "", "camera": "",
                          "shot": f"План {s['shot_n'] + 1}" + (f", часть {s['part'] + 1}" if s["part"] else ""), "action": "",
                          "seconds": 0, "a": s["a"], "b": s["b"], "shot_n": s["shot_n"], "part": s["part"]} for s in scenes]}
        db.update_project(pid, script=sc, title=nice_title(sc["title"], sc, p["idea"]))
        db.log(pid, f"Разбил оригинал на {len(scenes)} частей по планам — озвучка остаётся оригинальной")
        p = db.project(pid)
    sc = p["script"]
    scenes = sc["scenes"]
    # звук оригинала целиком и по кускам
    full_audio = d / "orig_audio.wav"
    if not full_audio.exists():
        await asyncio.to_thread(render.run, ["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "2", "-ar", "48000", str(full_audio)])
    who = (p["idea"] or o.get("look") or "funny animals acting like people").strip()
    who_en = who
    try:
        from . import studio
        who_en = await studio.to_en(who)
    except Exception:
        pass
    cast_refs = []
    for cid in o.get("cast") or []:
        c = db.q1("SELECT * FROM cast_members WHERE id=?", (cid,))
        if c and c["image"] and "/media/" in c["image"]:
            f = MEDIA_DIR / c["image"].split("/media/", 1)[1]
            if f.exists():
                cast_refs.append(public_url(p, f))
                who_en += f"; {c['name']}: {c['look']}"
    # 2. Кадры: один на план (куски одного плана берут ту же картинку)
    _set_progress(pid, "frames", 0)
    frames = {}
    shots_done = {}
    for s in scenes:
        if s["shot_n"] in shots_done:
            frames[s["id"]] = shots_done[s["shot_n"]]
            continue
        mid = (s["a"] + s["b"]) / 2
        orig = d / f"orig_{s['shot_n']}.jpg"
        if not orig.exists():
            await asyncio.to_thread(render.run, ["ffmpeg", "-y", "-v", "error", "-ss", f"{mid:.2f}", "-i", str(src), "-frames:v", "1",
                                                 "-vf", "scale=1080:-2", "-q:v", "3", str(orig)])
        place = (o.get("place") or "").strip()
        place_en = place
        if place:
            try:
                from . import studio
                place_en = await studio.to_en(place)
            except Exception:
                pass
        pr = prompts.remix_frame_prompt(style, who_en, place=place_en)
        sig = _sig("remix", style, who_en, orig.name, len(cast_refs), place_en)

        async def make(s=s, pr=pr, sig=sig, orig=orig):
            return await _kie_asset(p, "frame", s["id"], *_image_input(p, pr, [public_url(p, orig)] + cast_refs, "9:16"), ".png", sig)
        path = await _with_qa(p, "frame", s["id"], make, lambda url: prompts.qa_frame_messages(url, {"shot": "remake", "in_shot": []}, []))
        frames[s["id"]] = path
        shots_done[s["shot_n"]] = path
        _set_progress(pid, "frames", len(frames) / len(scenes))
    for s in scenes:
        if s["id"] not in frames:
            continue
        a = db.ensure_asset(pid, "frame", s["id"])
        if a["status"] != "done" or a["path"] != frames[s["id"]]:
            db.update_asset(a["id"], status="done", path=frames[s["id"]], prompt="same-shot", error="")
    p = db.project(pid)
    if p["review_frames"] and not p["opts"].get("ok_frames"):
        db.update_project(pid, status="review", review="frames")
        db.log(pid, "Кадры с новыми героями готовы — проверь перед оживлением")
        return
    # 3. Оживление под оригинальный голос
    _set_progress(pid, "animate", 0)
    clips = {}
    prev_clip = {}
    for i, s in enumerate(scenes):
        seg = d / f"orig_{s['id']}.mp3"
        if not seg.exists():
            await asyncio.to_thread(render.run, ["ffmpeg", "-y", "-v", "error", "-ss", f"{s['a']:.2f}", "-t", f"{s['b'] - s['a']:.2f}",
                                                 "-i", str(full_audio), "-ac", "1", "-b:a", "128k", str(seg)])
        start_img = frames[s["id"]]
        if s.get("part") and s["shot_n"] in prev_clip:
            start_img = await asyncio.to_thread(_cont_frame, p, s, prev_clip[s["shot_n"]])
        prompt = (f"{STYLES[style]['label']} style. The characters act exactly like in a live-action comedy sketch: natural gestures, "
                  "the one who speaks moves the mouth in sync with the voice, the listener reacts. Keep the exact look of the image. No text.")
        inp = _talk_input(p, prompt, public_url(p, start_img), public_url(p, seg))
        sig = _sig("remix-talk", quality(p), Path(start_img).name, seg.name)

        async def mk(s=s, inp=inp, sig=sig):
            return await _kie_asset(p, "clip", s["id"], *inp, ".mp4", sig)
        clips[s["id"]] = await mk()
        prev_clip[s["shot_n"]] = clips[s["id"]]
        _set_progress(pid, "animate", (i + 1) / len(scenes))
    # 4. Склейка: картинка новая, звук — оригинал целиком
    _set_progress(pid, "render", 0.2)
    final, dur, cov = await asyncio.to_thread(_render_remix, p, sc, clips, full_audio)
    db.update_project(pid, final=final, duration=dur, cover=cov, status="done", stage="done", progress=100, review="")
    db.log(pid, f"Ролик готов ({dur:.0f} с)")
    p = db.project(pid)
    if p["publish_auto"] and not p["opts"].get("published_auto"):
        from . import publish
        opts = p["opts"]
        opts["published_auto"] = True
        db.update_project(pid, opts=opts)
        await publish.publish_all(pid)


def _render_remix(p, sc, clips, full_audio):
    d = pdir(p)
    work = d / "render"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()
    parts = []
    for i, s in enumerate(sc["scenes"]):
        L = max(0.3, s["b"] - s["a"])
        part = work / f"p{i:02d}.mp4"
        cd = render.duration(clips[s["id"]]) or L
        render.normalize(clips[s["id"]], part, 0, min(cd, L), target=L, mute=True)
        parts.append(part)
    base = work / "base.mp4"
    render.concat(parts, base)
    total = render.duration(base)
    st = db.all_settings()
    mode = p["opts"].get("sub_mode") or "none"
    events = []
    if mode in ("word", "phrase"):
        events = [(w, a, b, 0) for w, a, b in render.transcribe_words(full_audio, p["lang"]) if a < total]
    ass = work / "subs.ass"
    render.build_ass(ass, total, sc.get("top_text", ""), events, mode if events else "none", st.get("brand_handle", ""),
                     st.get("watermark_pos", "bottom"), float(st.get("watermark_opacity") or 0.55))
    logo = st.get("brand_logo")
    logo_path = (MEDIA_DIR / logo.split("/media/", 1)[1]) if logo and "/media/" in logo else None
    final = d / f"final_{int(time.time())}.mp4"
    render.finalize(base, ass, final, logo_path, st.get("watermark_pos", "bottom"), float(st.get("watermark_opacity") or 0.55),
                    narration=full_audio, bed_volume=0.0)
    cov = d / f"cover_{int(time.time())}.jpg"
    first = db.asset(p["id"], "frame", sc["scenes"][0]["id"]) if sc.get("scenes") else None
    if first and first.get("path") and Path(first["path"]).exists():
        render.run(["ffmpeg", "-y", "-v", "error", "-i", first["path"], "-vf", "scale=540:-1", "-q:v", "4", str(cov)])
    else:
        render.cover(final, cov, 0.5)
    for old in d.glob("final_*.mp4"):
        if old != final:
            old.unlink(missing_ok=True)
    return str(final), total, str(cov)


# ---------- пересборка без генерации ----------
def rerender(pid):
    """Пересобрать готовый ролик из уже готовых частей: ничего не заказывается и не оплачивается."""
    if pid in _running:
        return False
    t = asyncio.get_event_loop().create_task(_rerender(pid))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return True


async def _rerender(pid):
    if pid in _running:
        return
    _running.add(pid)
    try:
        p = db.project(pid)
        sc = p["script"]
        scenes = sc.get("scenes") or []
        if p["format"] == "remix":
            clips = {s["id"]: (db.asset(pid, "clip", s["id"]) or {}).get("path") for s in scenes}
            fa = pdir(p) / "orig_audio.wav"
            if not all(c and Path(c).exists() for c in clips.values()) or not fa.exists():
                db.log(pid, "Пересборка пропущена: не все части готовы (ничего не заказывал)", "warn")
                return
            db.update_project(pid, status="running", stage="render", progress=95)
            final, dur, cov = await asyncio.to_thread(_render_remix, p, sc, clips, fa)
            db.update_project(pid, final=final, duration=dur, cover=cov, status="done", stage="done", progress=100)
            db.log(pid, f"Пересобрано без генерации ({dur:.0f} с)")
            return
        done = {(a["kind"], a["key"]): a["path"] for a in db.assets(pid)
                if a["status"] == "done" and a["path"] and Path(a["path"]).exists()}
        clips = {s["id"]: done.get(("clip", s["id"])) for s in scenes}
        if not scenes or not all(clips.values()):
            db.log(pid, "Пересборка пропущена: не все сцены готовы (ничего не заказывал)", "warn")
            return
        voices = {s["id"]: done[("voice", s["id"])] for s in scenes if ("voice", s["id"]) in done}
        mode = music_mode(p)
        music = None
        if mode.startswith("lib:"):
            r = db.q1("SELECT path FROM music WHERE id=?", (int(mode[4:]),))
            music = r["path"] if r and Path(r["path"]).exists() else None
        elif mode == "ai":
            music = done.get(("music", "bg"))
        sfx_files = {}
        if fx_on(p):
            for name in {s.get("sfx") for s in scenes if s.get("sfx")}:
                f = MEDIA_DIR / "sfx" / f"{name}.mp3"
                if f.exists():
                    sfx_files[name] = str(f)
        db.update_project(pid, status="running", stage="render", progress=95)
        final, dur, cov = await asyncio.to_thread(_render, p, sc, clips, voices, music, sfx_files)
        opts = db.project(pid)["opts"]
        opts.pop("render_sig", None)
        db.update_project(pid, final=final, duration=dur, cover=cov, opts=opts, status="done", stage="done", progress=100)
        db.log(pid, f"Пересобрано без генерации ({dur:.0f} с)")
    except Exception as e:  # noqa
        db.update_project(pid, status="done")
        db.log(pid, f"Пересборка не удалась: {str(e)[:200]}", "error")
    finally:
        _running.discard(pid)


# ---------- действия из панели ----------
def approve(pid, what):
    p = db.project(pid)
    opts = p["opts"]
    opts["ok_" + what] = True
    db.update_project(pid, opts=opts, review="")
    kick(pid)


def regenerate(pid, kind, key, prompt_extra=None):
    """Переделать один элемент. Остальное не трогаем — деньги не тратятся повторно."""
    a = db.asset(pid, kind, key)
    if a and kind == "clip" and a["meta"].get("kb"):
        # «картинка с движением»: бесплатно, просто другой вариант движения
        Path(a["path"] or "/nonexistent").unlink(missing_ok=True)
        meta = a["meta"]
        meta["kb_var"] = int(meta.get("kb_var") or 0) + 1
        db.update_asset(a["id"], status="pending", path="", prompt="", meta=meta)
        if db.project(pid)["status"] != "running":
            kick(pid)
        return
    if a:
        meta = a["meta"]
        for k in ("locked", "qa", "qa_path", "qa_regen"):
            meta.pop(k, None)
        db.update_asset(a["id"], status="pending", task_id="", path="", attempts=0, error="", meta=meta, prompt="")
    if kind == "frame":
        c = db.asset(pid, "clip", key)
        if c:
            db.update_asset(c["id"], prompt="")
    p = db.project(pid)
    if p["status"] != "running":
        kick(pid)


def retry(pid):
    for a in db.assets(pid):
        if a["status"] == "failed":
            db.update_asset(a["id"], status="pending", attempts=0, error="")
    kick(pid)


def stop(pid):
    db.update_project(pid, status="stopped")
    db.log(pid, "Остановлено вручную", "warn")


def resume_all():
    for r in db.q("SELECT id FROM projects WHERE status IN ('queued','running')"):
        kick(r["id"])


def upgrade(pid):
    """Черновик -> финальное качество: переделываются только видео сцен, кадры и герои остаются."""
    p = db.project(pid)
    opts = p["opts"]
    opts["quality"] = "final"
    opts.pop("published_auto", None)
    db.update_project(pid, opts=opts)
    db.log(pid, "Перевожу в хорошее качество — переделаю только видео сцен")
    kick(pid)


async def translate(pid, lang):
    """Версия на другом языке: герои и кадры копируются, заново — только озвучка и видео."""
    p = db.project(pid)
    sc = p["script"]
    tr = await llm.chat(prompts.translate_messages(sc, lang), pid, "translate")
    new_sc = _clean_script(tr if isinstance(tr, dict) else sc, p["format"], scene_cap(p))
    # визуальные поля и id — строго из оригинала
    by_id = {s["id"]: s for s in sc.get("scenes", [])}
    for s in new_sc["scenes"]:
        o = by_id.get(s["id"])
        if o:
            for k in ("in_shot", "shot", "action", "camera", "speaker", "emotion"):
                s[k] = o[k]
    oc = {c["id"]: c for c in sc.get("characters", [])}
    for c in new_sc["characters"]:
        if c["id"] in oc:
            c["look"] = oc[c["id"]]["look"]
            c["voice_id"] = oc[c["id"]].get("voice_id", c["voice_id"])
            c["voice"] = oc[c["id"]].get("voice", "")
    new_sc["setting"], new_sc["music"], new_sc["audio"] = sc.get("setting", ""), sc.get("music", ""), sc.get("audio", "")
    opts = {k: v for k, v in p["opts"].items() if k not in ("render_sig", "ok_frames", "published_auto", "trim", "series",
                                                             "chat", "pending_edit", "aspects", "variants")}
    opts["ok_script"] = True
    opts["source"] = pid
    now = time.time()
    nid = db.ex(
        """INSERT INTO projects(created,updated,format,style,lang,idea,video_model,image_model,status,stage,review,
           secret,autopilot,review_script,review_frames,publish_auto,opts,script,title) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (now, now, p["format"], p["style"], lang, p["idea"], p["video_model"], p["image_model"], "queued", "characters", "",
         secrets.token_hex(8), 0, 0, 0, 0, json.dumps(opts, ensure_ascii=False), json.dumps(new_sc, ensure_ascii=False),
         nice_title(new_sc.get("title"), new_sc, p["idea"])))
    np_ = db.project(nid)
    for a in db.assets(pid):
        if a["kind"] in ("char", "frame", "music") and a["status"] == "done" and a["path"] and Path(a["path"]).exists():
            dst = pdir(np_) / Path(a["path"]).name
            shutil.copy(a["path"], dst)
            db.ex("""INSERT OR REPLACE INTO assets(project_id,kind,key,status,task_id,prompt,path,credits,error,attempts,meta,updated)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (nid, a["kind"], a["key"], "done", "", a["prompt"], str(dst), 0, "", 0, json.dumps(a["meta"], ensure_ascii=False), now))
    db.log(nid, f"Версия ролика №{pid} на {'английском' if lang == 'en' else 'русском'}: герои и кадры взяты готовые")
    kick(nid)
    return nid


def add_to_cast(pid, char_id):
    p = db.project(pid)
    ch = next((c for c in p["script"].get("characters", []) if c["id"] == char_id), None)
    a = db.asset(pid, "char", char_id)
    if not ch or not a or not a["path"] or not Path(a["path"]).exists():
        raise RuntimeError("У героя ещё нет картинки")
    d = MEDIA_DIR / "cast"
    d.mkdir(exist_ok=True)
    dst = d / f"cast_{int(time.time())}_{char_id}.png"
    shutil.copy(a["path"], dst)
    return db.ex("INSERT INTO cast_members(created,name,look,voice,voice_id,style,image) VALUES(?,?,?,?,?,?,?)",
                 (time.time(), ch["name"], ch["look"], ch.get("voice", ""), ch.get("voice_id", ""), p["style"], media_rel(dst)))


def voices_list():
    return VOICES


def styles_list():
    return STYLES
