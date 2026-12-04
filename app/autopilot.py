"""Автопилот: сам придумывает, делает и публикует ролики по расписанию в рамках дневного бюджета."""
import asyncio
import random
import time
import traceback
from datetime import datetime
from zoneinfo import ZoneInfo

from . import db, extras, llm, pipeline, prompts, publish
from .config import RUBRICS

TZ = ZoneInfo("Europe/Belgrade")


def spent_today():
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    r = db.q1("SELECT COALESCE(SUM(credits),0) c, COALESCE(SUM(usd),0) u FROM spend WHERE ts>=?", (start,))
    return r["c"], r["u"]


async def pick_idea(fmt, style, lang, topic, pid=None, trends=None, hits=None):
    recent = [r["title"] for r in db.q("SELECT title FROM projects WHERE title!='' ORDER BY id DESC LIMIT 30")]
    msgs = prompts.ideas_messages(fmt, style, lang, topic, trends, hits)
    if recent:
        msgs[1]["content"] += "\nDo NOT repeat these recent videos: " + "; ".join(recent)
    d = await llm.chat(msgs, pid, "ideas", temperature=1.0)
    ideas = [i for i in d.get("ideas", []) if i.get("format") == fmt] or d.get("ideas", [])
    ideas.sort(key=lambda i: -float(i.get("score") or 0))
    return ideas[0]["idea"] if ideas else ""


async def tick():
    s = db.all_settings()
    # упрощённый режим: только «та же озвучка, другие герои» — автопилот ничего не генерирует сам
    if s["autopilot"] != "1" or s.get("simple_mode", "1") == "1":
        return
    now = datetime.now(TZ)
    hours = sorted({int(h) for h in s["autopilot_hours"].split(",") if h.strip().isdigit()})
    if now.hour not in hours:
        return
    slot = f"ap_slot_{now:%Y%m%d}_{now.hour}"
    if db.get_setting(slot) == "1":
        return
    db.set_setting(slot, "1")
    credits, _ = spent_today()
    if credits >= float(s["daily_budget_credits"] or 0):
        db.log(None, "Автопилот: дневной бюджет исчерпан, пропускаю", "warn")
        return
    ser_ids = [r["id"] for r in db.q("SELECT id FROM series WHERE active=1")] if s.get("autopilot_series", "1") != "0" else []
    if ser_ids and random.random() < 0.5:
        from . import studio
        sid = random.choice(ser_ids)
        studio.next_episode(sid, "", "final", publish_auto=s["autopilot_publish"] == "1", autopilot=True, review=False)
        db.log(None, f"Автопилот: новая серия сериала №{sid}")
        return
    fmts = [f for f in s["autopilot_formats"].split(",") if f and f != "motion"] or ["meme"]
    styles = [x for x in s["autopilot_styles"].split(",") if x] or ["pixar"]
    langs = [x for x in s["autopilot_langs"].split(",") if x] or ["ru"]
    w = extras.learned_weights() if s.get("autopilot_learn", "1") == "1" else {}

    def wpick(group, items):
        return random.choices(items, weights=[w.get(f"{group}:{x}", 1.0) for x in items])[0]
    fmt, style, lang = wpick("format", fmts), wpick("style", styles), random.choice(langs)
    rubrics = [r for r in s.get("autopilot_rubrics", "").split(",") if r in RUBRICS and RUBRICS[r]["format"] in fmts]
    rubric = None
    if rubrics and random.random() < 0.75:
        rubric = wpick("rubric", rubrics)
        fmt = RUBRICS[rubric]["format"]
        if RUBRICS[rubric]["style"] in styles:
            style = RUBRICS[rubric]["style"]
    if fmt == "fact" and style == "cartoon2d":
        style = random.choice([x for x in styles if x != "cartoon2d"] or ["photo"])
    cast = []
    if fmt == "dialog" and s.get("autopilot_cast") == "1" and random.random() < 0.6:
        members = db.q("SELECT id FROM cast_members WHERE style=?", (style,))
        if members:
            cast = [m["id"] for m in random.sample(members, min(len(members), random.choice([1, 2])))]
    topics = [t.strip() for t in s["autopilot_topics"].split("\n") if t.strip()]
    topic = random.choice(topics) if topics else ""
    if rubric:
        topic = (topic + "; " if topic else "") + RUBRICS[rubric]["rule"]
    tr = extras.trends_text() if s.get("autopilot_trends", "1") == "1" and random.random() < 0.5 else None
    opts = {"rubric": rubric, "cast": cast, "quality": "final"}
    refs = db.q("SELECT id, analysis FROM refs ORDER BY id DESC LIMIT 12") if s.get("autopilot_refs", "1") != "0" else []
    if refs and random.random() < 0.5:
        import json as _j
        ref = random.choice(refs)
        an = _j.loads(ref["analysis"])
        fmt = an.get("format") if an.get("format") in ("meme", "dialog", "fact") else fmt
        style = an.get("style") if an.get("style") in styles else style
        opts.update({"rubric": None, "ref_id": ref["id"], "ref_rule": prompts.ref_rule(an, ["format", "humor", "caption"], "")})
        if int(an.get("shots") or 1) <= 1 and float(an.get("duration") or 0) > 8.5:
            opts["continuous"] = True
        topic = ""
        hits = [an]
    else:
        hits = None
    idea = await pick_idea(fmt, style, lang, topic, trends=tr, hits=hits)
    pipeline.create_project(fmt, style, lang, idea, review_script=False, review_frames=False,
                            publish_auto=s["autopilot_publish"] == "1", autopilot=True,
                            opts={k: v for k, v in opts.items() if v})


async def run_schedule(force=False):
    """Публикация запланированного: раз в минуту отправляет всё, у чего подошло время."""
    if db.get_setting("queue_paused") == "1" and not force:
        return
    due = db.q("SELECT * FROM schedule WHERE status='planned' AND at<=? ORDER BY at", (time.time(),))
    for it in due:
        p = db.project(it["project_id"])
        if not p:
            db.ex("UPDATE schedule SET status='failed', error='ролик удалён' WHERE id=?", (it["id"],))
            continue
        if p["status"] != "done":
            continue  # подождём, пока ролик доделается
        db.ex("UPDATE schedule SET status='working' WHERE id=?", (it["id"],))
        plats = [x for x in (it["platforms"] or "").split(",") if x]
        await publish.publish_all(p["id"], plats or None)
        st = publish.status(p["id"])
        if not st:
            db.ex("UPDATE schedule SET status='failed', error='нет подключённых каналов' WHERE id=?", (it["id"],))
            continue
        bad = [k for k, v in st.items() if (not plats or k in plats) and v["status"] == "failed"]
        db.ex("UPDATE schedule SET status=?, error=? WHERE id=?",
              ("failed" if bad else "done", ", ".join(bad), it["id"]))


async def loop():
    last_ig = 0.0
    while True:
        try:
            await run_schedule()
        except Exception:
            traceback.print_exc()
        try:
            await tick()
            if time.time() - last_ig > 6 * 3600:
                last_ig = time.time()
                await publish.ig_refresh()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(60)
