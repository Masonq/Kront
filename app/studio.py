"""Студия: локации, сериалы, режиссёр-чат (правка словами), цены шагов и версии под другие форматы."""
import asyncio
import json
import shutil
import time
from pathlib import Path

from . import db, kie, llm, pipeline, prompts, render
from .config import IMAGE_MODELS, MEDIA_DIR, PRICES, STYLES, VIDEO_MODELS

USD = 0.005


# ---------- перевод описаний ----------
async def to_en(text, field="text"):
    if not any("Ѐ" <= ch <= "ӿ" for ch in text or ""):
        return text
    r = await llm.chat([{"role": "system", "content": 'Translate to English a precise visual description for an image generator. '
                                                      'Return ONLY JSON {"text":"..."}'},
                        {"role": "user", "content": text}], None, "translate")
    return r.get("text") or text


async def gen_image(prompt, aspect, folder, prefix, what):
    model = db.get_setting("image_model") or "nano-banana-pro"
    tid = await kie.create_task(model, {"prompt": prompt, "image_input": [], "aspect_ratio": aspect, "output_format": "png",
                                        "resolution": "1K"})
    urls, cr = await kie.poll(tid, 600)
    d = MEDIA_DIR / folder
    d.mkdir(exist_ok=True)
    dst = d / f"{prefix}_{int(time.time() * 1000)}.png"
    await kie.download(urls[0], dst)
    db.add_spend(None, "kie", what, credits=cr)
    return dst


# ---------- локации ----------
def location(lid):
    return db.q1("SELECT * FROM locations WHERE id=?", (int(lid),)) if lid else None


def location_path(loc):
    if loc and loc.get("image") and "/media/" in loc["image"]:
        f = MEDIA_DIR / loc["image"].split("/media/", 1)[1]
        if f.exists():
            return f
    return None


async def create_location(name, description, style):
    desc = await to_en(description)
    prompt = (f"{STYLES[style]['prompt']}. Empty location background plate, vertical 9:16: {desc}. "
              "No people, no characters, no animals. Clear space in the middle for characters, cinematic lighting, "
              "no text, no letters, no watermark.")
    dst = await gen_image(prompt, "9:16", "locations", "loc", "location")
    return db.ex("INSERT INTO locations(created,name,description,style,image) VALUES(?,?,?,?,?)",
                 (time.time(), name or "Локация", desc, style, pipeline.media_rel(dst)))


def location_from_project(pid, name=""):
    p = db.project(pid)
    sc = p["script"]
    first = (sc.get("scenes") or [{}])[0].get("id")
    a = db.asset(pid, "frame", first) if first else None
    if not a or not a["path"] or not Path(a["path"]).exists():
        raise RuntimeError("Нет готового кадра первой сцены")
    d = MEDIA_DIR / "locations"
    d.mkdir(exist_ok=True)
    dst = d / f"loc_{int(time.time() * 1000)}.png"
    shutil.copy(a["path"], dst)
    return db.ex("INSERT INTO locations(created,name,description,style,image) VALUES(?,?,?,?,?)",
                 (time.time(), name or p["title"] or "Локация", sc.get("setting") or "", p["style"], pipeline.media_rel(dst)))


# ---------- сериалы ----------
def series(sid):
    return db.q1("SELECT * FROM series WHERE id=?", (int(sid),)) if sid else None


def episodes(sid, before=None):
    out = []
    for r in db.q("SELECT id, title, script, opts, status, cover, created FROM projects WHERE opts LIKE '%\"series\"%' ORDER BY id"):
        try:
            o = json.loads(r["opts"] or "{}")
        except Exception:
            continue
        if o.get("series") != int(sid) or (before and r["id"] >= before):
            continue
        try:
            sc = json.loads(r["script"] or "{}")
        except Exception:
            sc = {}
        out.append({"id": r["id"], "title": r["title"], "status": r["status"], "cover": pipeline.media_rel(r["cover"]),
                    "summary": f"{r['title']}: {sc.get('top_text', '')}. {sc.get('caption', '')}".strip()})
    return out


def next_episode(sid, idea="", quality=None, publish_auto=False, autopilot=False, review=True):
    s = series(sid)
    if not s:
        raise RuntimeError("Сериал не найден")
    cast = [int(x) for x in (s["cast_ids"] or "").split(",") if x.strip().isdigit()][:3]
    opts = {"series": int(sid), "cast": cast, "quality": quality or db.get_setting("default_quality") or "final"}
    if s["location_id"]:
        opts["location"] = int(s["location_id"])
    return pipeline.create_project("dialog", s["style"], s["lang"], idea, review_script=review, review_frames=False,
                                   publish_auto=publish_auto, autopilot=autopilot, opts=opts)


# ---------- цены ----------
def prices(p):
    img = IMAGE_MODELS.get(p["image_model"] or "nano-banana-pro", {"credits": 18})["credits"]
    vm = VIDEO_MODELS.get(pipeline.video_model(p), {"credits": 65})["credits"]
    tres = "480p" if pipeline.quality(p) == "draft" else (db.get_setting("talk_resolution") or "720p")
    talk = PRICES["talk_sec"].get(tres, 12) * 3.5
    msecs = 10.0
    mv = p["opts"].get("motion_video") or ""
    if "/media/" in mv:
        f = MEDIA_DIR / mv.split("/media/", 1)[1]
        if f.exists():
            msecs = min(10.0 if p["opts"].get("orientation") == "image" else 30.0, render.duration(f) or 10.0)
    mres = "720p" if pipeline.quality(p) == "draft" else (p["opts"].get("motion_res") or "720p")
    return {"image": img, "clip": vm, "talk": talk, "voice": PRICES["voice"], "music": PRICES["music"],
            "motion": PRICES["motion_sec"].get(mres, 6) * msecs}


def scene_clip_kind(p, s, idx=None):
    fmt = p["format"]
    if fmt == "motion":
        return "motion"
    if fmt == "remix":
        return "talk"
    if fmt == "fact" and pipeline.fact_mode(p) == "kenburns" and s["id"] not in pipeline.key_scenes(p["script"]):
        return "kb"
    if fmt == "dialog" and pipeline.voice_mode(p) == "fixed" and (s.get("line") or "").strip():
        return "talk"
    return "clip"


def scene_prices(p):
    pr = prices(p)
    out = {}
    cont = bool(p["opts"].get("continuous")) and p["format"] != "fact"
    for i, s in enumerate(p["script"].get("scenes", [])):
        k = scene_clip_kind(p, s)
        out[s["id"]] = {"frame": 0 if cont and i > 0 else round(pr["image"] * USD, 2),
                        "clip": round((0 if k == "kb" else pr.get(k, pr["clip"])) * USD, 2), "kind": k}
    out["_char"] = round(pr["image"] * USD, 2)
    return out


def breakdown(pid):
    names = {"char": "Герои", "frame": "Кадры", "clip": "Видео сцен", "voice": "Озвучка", "music": "Музыка", "sfx": "Звуки"}
    acc = {}
    for r in db.q("SELECT what, credits, usd FROM spend WHERE project_id=?", (pid,)):
        k = (r["what"] or "").split(":", 1)[0]
        label = names.get(k, "Тексты и проверки ИИ")
        acc[label] = acc.get(label, 0) + (r["usd"] or 0) + (r["credits"] or 0) * USD
    order = list(names.values()) + ["Тексты и проверки ИИ"]
    return [{"label": k, "usd": round(acc[k], 3)} for k in order if acc.get(k, 0) > 0.0005]


def estimate_changes(p, new_sc, new_opts=None):
    """Что придётся переделать после правки и сколько это стоит (готовое не перегенерируется)."""
    new_opts = new_opts or {}
    pr = prices(p)
    old = p["script"]
    oc = {c["id"]: c for c in old.get("characters", [])}
    changes, cr = [], 0.0
    changed_chars = set()
    multi = p["format"] != "meme" or len(new_sc.get("scenes", [])) > 1
    for c in new_sc.get("characters", []):
        o = oc.get(c["id"])
        if (not o or o.get("look") != c.get("look")) and not c["id"].startswith("cast"):
            changed_chars.add(c["id"])
            if multi:
                cr += pr["image"]
                changes.append(f"Герой «{c['name']}»: новая картинка")
    old_s = {s["id"]: s for s in old.get("scenes", [])}
    set_changed = (old.get("setting") or "") != (new_sc.get("setting") or "")
    np_ = dict(p, script=new_sc)
    seen_vis = set()
    for i, s in enumerate(new_sc.get("scenes", []), 1):
        o = old_s.get(s["id"])
        vis = (not o or set_changed or bool(set(s.get("in_shot", [])) & changed_chars)
               or any(o.get(k) != s.get(k) for k in ("shot", "camera", "in_shot", "speaker", "emotion")))
        line = not o or (o.get("line") or "") != (s.get("line") or "")
        act = not o or (o.get("action") or "") != (s.get("action") or "")
        kind = scene_clip_kind(np_, s)
        parts = []
        vkey = (s.get("shot"), s.get("camera"), tuple(s.get("in_shot") or []), s.get("speaker"),
                "" if p["opts"].get("remake") else s.get("emotion"))
        if vis:
            if not (p["opts"].get("continuous") and i > 1) and vkey not in seen_vis:
                cr += pr["image"]
            parts.append("кадр")
        seen_vis.add(vkey)
        if line and (s.get("line") or "").strip() and (p["format"] == "fact" or kind == "talk"):
            cr += pr["voice"]
            parts.append("озвучка")
        if vis or line or act:
            if kind != "kb":
                cr += pr.get(kind, pr["clip"])
            parts.append("видео")
        if parts:
            changes.append(f"{'Новая сцена' if not o else 'Сцена ' + str(i)}: " + ", ".join(parts))
    removed = [sid for sid in old_s if sid not in {s["id"] for s in new_sc.get("scenes", [])}]
    if removed:
        changes.append(f"Удалено сцен: {len(removed)}")
    if [s["id"] for s in new_sc.get("scenes", []) if s["id"] in old_s] != [sid for sid in old_s if sid not in removed]:
        changes.append("Новый порядок сцен")
    mode = new_opts.get("music") or pipeline.music_mode(p)
    if mode == "ai" and ((old.get("music") or "") != (new_sc.get("music") or "") or pipeline.music_mode(p) != "ai"):
        cr += pr["music"]
        changes.append("Новая музыка")
    for k, label in (("top_text", "подпись сверху"), ("caption", "текст поста")):
        if (old.get(k) or "") != (new_sc.get(k) or ""):
            changes.append(f"Новая {label}")
    for k, label in (("sub_mode", "субтитры"), ("fx", "эффекты")):
        if new_opts.get(k) and new_opts.get(k) != p["opts"].get(k):
            changes.append(f"Изменены {label}")
    if new_opts.get("music") and new_opts["music"] != pipeline.music_mode(p) and new_opts["music"] != "ai":
        changes.append("Музыка выключена" if new_opts["music"] == "off" else "Другая музыка")
    if not changes:
        changes.append("Ничего не меняется")
    return {"changes": changes, "credits": round(cr, 1), "usd": round(cr * USD, 2)}


# ---------- режиссёр-чат ----------
async def director(pid, message, scene_id=None):
    p = db.project(pid)
    if not p["script"].get("scenes"):
        raise RuntimeError("Сценария ещё нет")
    opts = p["opts"]
    hist = opts.get("chat") or []
    msgs = prompts.director_messages(p["script"], {"music": pipeline.music_mode(p), "sub_mode": opts.get("sub_mode", "auto"),
                                                               "fx": "on" if pipeline.fx_on(p) else "off"}, hist, message, scene_id)
    msgs[0]["content"] += " " + pipeline.mat_rule(opts.get("mat"))
    r = await llm.chat(msgs, pid, "director", temperature=0.6, max_tokens=16000 if opts.get("remake") else 6000)
    raw = r.get("script") if isinstance(r.get("script"), dict) else p["script"]
    # сохраняем героев из труппы и id сцен
    new_sc = pipeline._clean_script(raw, p["format"], pipeline.scene_cap(p))
    if scene_id:
        # правка одной сцены: остальное остаётся как было, даже если модель что-то тронула
        old = p["script"]
        ns = next((s for s in new_sc["scenes"] if s["id"] == scene_id), None)
        if ns:
            keep = json.loads(json.dumps(old))
            keep["scenes"] = [ns if s["id"] == scene_id else s for s in keep["scenes"]]
            new_sc = pipeline._clean_script(keep, p["format"], pipeline.scene_cap(p))
    old_c = {c["id"]: c for c in p["script"].get("characters", [])}
    for c in new_sc["characters"]:
        if c["id"].startswith("cast") and c["id"] in old_c:
            c.update({k: old_c[c["id"]][k] for k in ("look", "voice_id") if k in old_c[c["id"]]})
    new_opts = {}
    for k, allowed in (("music", ("ai", "off")), ("sub_mode", ("auto", "word", "phrase", "none")), ("fx", ("on", "off"))):
        v = r.get(k)
        if v in allowed:
            new_opts[k] = v
    est = estimate_changes(p, new_sc, new_opts)
    reply = str(r.get("reply") or "Готово, вот что поменяю")[:600]
    hist = (hist + [{"role": "user", "text": message, "scene": scene_id or ""},
                    {"role": "assistant", "text": reply, "changes": est["changes"], "usd": est["usd"], "pending": True}])[-20:]
    for h in hist[:-1]:
        h.pop("pending", None)
    opts = db.project(pid)["opts"]
    opts["chat"] = hist
    opts["pending_edit"] = {"script": new_sc, "opts": new_opts, "usd": est["usd"], "changes": est["changes"]}
    db.update_project(pid, opts=opts)
    return {"reply": reply, **est}


def apply_edit(pid):
    p = db.project(pid)
    if pid in pipeline._running:
        raise RuntimeError("Ролик сейчас генерируется — дождись паузы")
    opts = p["opts"]
    pe = opts.pop("pending_edit", None)
    if not pe:
        raise RuntimeError("Нет предложенной правки")
    for k, v in (pe.get("opts") or {}).items():
        opts[k] = v
    opts["ok_script"] = True
    opts.pop("published_auto", None)
    for h in opts.get("chat") or []:
        if h.get("pending"):
            h["pending"] = False
            h["applied"] = True
    sc = pe["script"]
    db.update_project(pid, script=sc, opts=opts, review="")
    db.log(pid, "Правка режиссёра: " + "; ".join(pe.get("changes") or [])[:300])
    pipeline.kick(pid)
    return {"ok": True}


def cancel_edit(pid):
    p = db.project(pid)
    opts = p["opts"]
    opts.pop("pending_edit", None)
    for h in opts.get("chat") or []:
        h.pop("pending", None)
    db.update_project(pid, opts=opts)


# ---------- версии 16:9 / 1:1 ----------
async def reframe(pid, ratio):
    p = db.project(pid)
    if not p["final"] or not Path(p["final"]).exists():
        raise RuntimeError("Ролик ещё не готов")
    src = Path(p["final"])
    dst = src.parent / f"{src.stem}_{ratio.replace(':', 'x')}.mp4"
    if not dst.exists():
        for old in src.parent.glob(f"final_*_{ratio.replace(':', 'x')}.mp4"):
            old.unlink(missing_ok=True)
        await asyncio.to_thread(render.reframe, src, dst, ratio)
    opts = db.project(pid)["opts"]
    asp = opts.get("aspects") or {}
    asp[ratio] = pipeline.media_rel(dst)
    opts["aspects"] = asp
    db.update_project(pid, opts=opts)
    return asp[ratio]


def plan(p):
    """Перед тратами: сколько будет стоить и что может пойти не так."""
    empty = dict(p, script={"characters": [], "scenes": [], "setting": ""})
    est = estimate_changes(empty, p["script"], {})
    sc = p["script"]
    scenes = sc.get("scenes") or []
    secs = sum(prompts.scene_seconds(p["format"], s, pipeline.video_model(p)) for s in scenes)
    warn = []
    silent = [s for s in scenes if not (s.get("line") or "").strip()]
    if p["format"] in ("meme", "dialog") and len(scenes) > 3 and len(silent) == len(scenes):
        warn.append(f"{len(scenes)} сцен и ни одной реплики — ролик выйдет длинным и однообразным. Удали лишние сцены или попроси в «Правках» добавить диалог")
    if p["format"] == "dialog" and len(silent) > len(scenes) / 2:
        warn.append("В диалоге больше половины сцен без слов — проверь реплики")
    shots = [(s.get("shot") or "").strip().lower()[:60] for s in scenes]
    if len(scenes) > 2 and len(set(shots)) < len(shots) * 0.6:
        warn.append("Несколько сцен описаны почти одинаково — в ролике будет повтор одной картинки")
    if p["opts"].get("ref_id"):
        r = db.q1("SELECT analysis FROM refs WHERE id=?", (p["opts"]["ref_id"],))
        if r:
            a = json.loads(r["analysis"])
            if (a.get("speech") or "none") != "none" and len(silent) == len(scenes):
                warn.append("В образце есть речь, а в этом тексте нет ни одной реплики")
    return {"usd": est["usd"], "scenes": len(scenes), "seconds": secs, "warnings": warn}
