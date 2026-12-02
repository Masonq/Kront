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
from .config import MEDIA_DIR, STYLES, VOICES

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
                db.update_asset(a["id"], status="done", path=str(dest), credits=a["credits"] + credits, error="")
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
    return {"char": "Персонаж", "frame": "Кадр", "clip": "Сцена", "voice": "Озвучка"}.get(kind, kind)


def _image_input(p, prompt, refs, aspect):
    model = p["image_model"] or "nano-banana-pro"
    inp = {"prompt": prompt, "image_input": refs[:8], "aspect_ratio": aspect, "output_format": "png"}
    if model == "nano-banana-pro":
        inp["resolution"] = "2K"
    else:
        inp["resolution"] = "1K"
    return model, inp


def _video_input(p, prompt, frame_url, seconds):
    m = p["video_model"] or "veo3_fast"
    if m == "kling3":
        return "kling-3.0/video", {"prompt": prompt, "image_urls": [frame_url], "duration": str(seconds),
                                   "aspect_ratio": "9:16", "mode": "std", "sound": True, "multi_shots": False}
    return "veo-3-1", {"prompt": prompt, "model": m, "generation_type": "FIRST_AND_LAST_FRAMES_2_VIDEO",
                       "image_urls": [frame_url], "aspect_ratio": "9:16",
                       "resolution": db.get_setting("resolution") or "1080p", "duration": seconds}


# ---------- этапы ----------
async def _pipeline(pid):
    p = db.project(pid)

    # 1. Сценарий
    _set_progress(pid, "script", 0.2)
    if not p["script"].get("scenes"):
        db.log(pid, "Пишу сценарий")
        extra = "Light swearing is allowed if it makes the punchline land." if p["opts"].get("mat") else "No swearing."
        try:
            sc = await llm.chat(prompts.script_messages(p["format"], p["style"], p["lang"], p["idea"] or "", extra), pid, "script")
        except Exception as e:
            db.log(pid, f"Сценарий: {str(e)[:150]} — пробую ещё раз", "warn")
            await asyncio.sleep(3)
            sc = await llm.chat(prompts.script_messages(p["format"], p["style"], p["lang"], p["idea"] or "", extra), pid, "script")
        sc = _clean_script(sc, p["format"])
        db.update_project(pid, script=sc, title=nice_title(sc.get("title"), sc, p["idea"]))
        db.log(pid, f"Сценарий готов: {sc.get('title','')}")
        p = db.project(pid)
    if p["review_script"] and not p["opts"].get("ok_script"):
        db.update_project(pid, status="review", review="script", progress=5)
        db.log(pid, "Жду проверки сценария")
        return

    sc = p["script"]
    style = p["style"]
    chars = sc.get("characters", [])
    scenes = sc.get("scenes", [])

    # 2. Персонажи (листы для единого вида во всех сценах)
    _set_progress(pid, "characters", 0)
    char_refs = {}
    need_chars = [c for c in chars if p["format"] != "meme" or len(scenes) > 1]
    if need_chars:
        async def one_char(c):
            path = await _kie_asset(p, "char", c["id"], *_image_input(p, prompts.character_prompt(style, c), [], "1:1"),
                                    ".png", _sig(style, c.get("look")))
            char_refs[c["id"]] = public_url(p, path)
        await asyncio.gather(*[one_char(c) for c in need_chars])
    _set_progress(pid, "characters", 1)

    # 3. Кадры: первая сцена задаёт локацию, остальные параллельно с ней как ориентиром
    frames = {}

    async def one_frame(i, s, env):
        refs = [char_refs[c] for c in s.get("in_shot", []) if c in char_refs]
        sig_refs = "|".join(r.rsplit("/", 1)[-1] for r in refs)  # локация-ориентир в подпись не входит: не каскадим
        if env:
            refs.append(env)
        pr = prompts.frame_prompt(style, sc, s, bool(env))
        sig = _sig(style, sc.get("setting"), s.get("shot"), s.get("camera"), s.get("in_shot"), s.get("speaker"), s.get("emotion"), sig_refs)
        path = await _kie_asset(p, "frame", s["id"], *_image_input(p, pr, refs, "9:16"), ".png", sig)
        frames[s["id"]] = path
        _set_progress(pid, "frames", len(frames) / max(1, len(scenes)))

    if scenes:
        await one_frame(0, scenes[0], None)
        env = public_url(p, frames[scenes[0]["id"]])
        await asyncio.gather(*[one_frame(i, s, env) for i, s in enumerate(scenes[1:], 1)])

    p = db.project(pid)
    if p["review_frames"] and not p["opts"].get("ok_frames"):
        db.update_project(pid, status="review", review="frames")
        db.log(pid, "Кадры готовы — жду проверки перед оживлением")
        return

    # 4. Озвучка рассказчика (факты)
    voices = {}
    if p["format"] == "fact":
        _set_progress(pid, "voice", 0)
        voice = p["opts"].get("voice") or db.get_setting("narrator_voice")

        async def one_voice(s):
            txt = (s.get("line") or "").strip()
            if not txt:
                return
            inp = {"text": txt, "voice": voice, "stability": 0.45, "similarity_boost": 0.8, "style": 0.25, "speed": 1.03}
            voices[s["id"]] = await _kie_asset(p, "voice", s["id"], "elevenlabs/text-to-speech-multilingual-v2", inp, ".mp3", _sig(voice, txt))
        await asyncio.gather(*[one_voice(s) for s in scenes])

    # 5. Оживление
    _set_progress(pid, "animate", 0)
    clips = {}

    async def one_clip(s):
        secs = prompts.scene_seconds(p["format"], s, p["video_model"])
        pr = prompts.video_prompt(p["format"], style, sc, s, p["lang"])
        url = public_url(p, frames[s["id"]])
        frame_sig = Path(frames[s["id"]]).name
        spk = next((c for c in sc.get("characters", []) if c["id"] == s.get("speaker")), {})
        clips[s["id"]] = await _kie_asset(p, "clip", s["id"], *_video_input(p, pr, url, secs), ".mp4",
                                          _sig(p["video_model"], secs, frame_sig, s.get("line"), s.get("shot"), s.get("action"),
                                               s.get("camera"), s.get("speaker"), s.get("emotion"), spk.get("voice"), spk.get("look")))
        _set_progress(pid, "animate", len(clips) / max(1, len(scenes)))

    await asyncio.gather(*[one_clip(s) for s in scenes])

    # 6. Склейка (только если что-то изменилось)
    p = db.project(pid)
    sig = "|".join(Path(clips[s["id"]]).name for s in scenes) + "|" + "|".join(Path(v).name for v in voices.values())
    sig += "|" + _brand_sig() + "|" + str(p["opts"].get("sub_mode", "")) + "|" + sc.get("top_text", "")
    if not (p["final"] and Path(p["final"]).exists() and p["opts"].get("render_sig") == sig):
        _set_progress(pid, "render", 0.1)
        db.log(pid, "Склеиваю ролик")
        final, dur, cov = await asyncio.to_thread(_render, p, sc, clips, voices)
        opts = db.project(pid)["opts"]
        opts["render_sig"] = sig
        db.update_project(pid, final=final, duration=dur, cover=cov, opts=opts)
        db.log(pid, f"Ролик готов ({dur:.0f} с)")

    db.update_project(pid, status="done", stage="done", progress=100, review="")

    # 7. Публикация
    p = db.project(pid)
    if p["publish_auto"]:
        from . import publish
        await publish.publish_all(pid)


def _brand_sig():
    s = db.all_settings()
    return f"{s['brand_handle']}|{s['brand_logo']}|{s['watermark_pos']}|{s['watermark_opacity']}|{s['sub_mode']}"


_EMOJI = __import__("re").compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\uFE0F\u200D]+")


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


def _clean_script(sc, fmt):
    sc = sc if isinstance(sc, dict) else {}
    chars = []
    for i, c in enumerate(sc.get("characters") or []):
        cid = "".join(ch for ch in str(c.get("id") or f"c{i+1}").lower() if ch.isalnum() or ch == "_") or f"c{i+1}"
        chars.append({"id": cid, "name": str(c.get("name") or cid), "look": str(c.get("look") or ""), "voice": str(c.get("voice") or "")})
    ids = {c["id"] for c in chars}
    scenes = []
    for i, s in enumerate(sc.get("scenes") or []):
        sp = str(s.get("speaker") or "")
        in_shot = [x for x in (s.get("in_shot") or []) if x in ids]
        if sp in ids and sp not in in_shot:
            in_shot.append(sp)
        scenes.append({
            "id": f"s{i+1}", "in_shot": in_shot, "shot": str(s.get("shot") or ""), "action": str(s.get("action") or ""),
            "camera": str(s.get("camera") or ""), "speaker": sp if (sp in ids or sp == "narrator") else "",
            "line": str(s.get("line") or ""), "emotion": str(s.get("emotion") or ""),
        })
    if fmt == "fact":
        for s in scenes:
            s["speaker"] = "narrator" if s["line"] else ""
    return {
        "title": str(sc.get("title") or ""), "top_text": _no_emoji(str(sc.get("top_text") or "")), "characters": chars,
        "setting": str(sc.get("setting") or ""), "scenes": scenes[:8], "caption": str(sc.get("caption") or ""),
        "hashtags": [str(h).lstrip("#") for h in (sc.get("hashtags") or [])][:10], "audio": str(sc.get("audio") or ""),
    }


def _render(p, sc, clips, voices):
    d = pdir(p)
    work = d / "render"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()
    fmt = p["format"]
    chars = [c["id"] for c in sc.get("characters", [])]
    parts, nar_parts, events = [], [], []
    t = 0.0
    for i, s in enumerate(sc["scenes"]):
        clip = clips[s["id"]]
        cd = render.duration(clip)
        part = work / f"p{i:02d}.mp4"
        line = (s.get("line") or "").strip()
        spk = chars.index(s["speaker"]) if s.get("speaker") in chars else 0
        if fmt == "fact":
            nar = voices.get(s["id"])
            if nar:
                span = render.speech_span(nar) or (0, render.duration(nar))
                L = max(2.6, span[1] + 0.45)
            else:
                span, L = None, min(cd, 4.0)
            L = render.normalize(clip, part, 0, min(cd, L), target=L)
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
            L = render.normalize(clip, part, st, en)
            if line and span:
                for w, a, b in render.word_times(line, clip, span, p["lang"]):
                    events.append((w, t + a - st, t + b - st, spk))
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
                    narration=nar, bed_volume=0.28 if nar else 1.0)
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
    if a:
        meta = a["meta"]
        meta.pop("locked", None)
        db.update_asset(a["id"], status="pending", task_id="", path="", attempts=0, error="", meta=meta, prompt="")
    if kind == "frame":
        c = db.asset(pid, "clip", key)
        if c:
            db.update_asset(c["id"], prompt="")  # клип пересоздастся от нового кадра (сигнатура кадра изменится)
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


def voices_list():
    return VOICES


def styles_list():
    return STYLES
