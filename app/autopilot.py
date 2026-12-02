"""Автопилот: сам придумывает, делает и публикует ролики по расписанию в рамках дневного бюджета."""
import asyncio
import random
import time
import traceback
from datetime import datetime
from zoneinfo import ZoneInfo

from . import db, llm, pipeline, prompts, publish

TZ = ZoneInfo("Europe/Belgrade")


def spent_today():
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    r = db.q1("SELECT COALESCE(SUM(credits),0) c, COALESCE(SUM(usd),0) u FROM spend WHERE ts>=?", (start,))
    return r["c"], r["u"]


async def pick_idea(fmt, style, lang, topic, pid=None):
    recent = [r["title"] for r in db.q("SELECT title FROM projects WHERE title!='' ORDER BY id DESC LIMIT 30")]
    msgs = prompts.ideas_messages(fmt, style, lang, topic)
    if recent:
        msgs[1]["content"] += "\nDo NOT repeat these recent videos: " + "; ".join(recent)
    d = await llm.chat(msgs, pid, "ideas", temperature=1.0)
    ideas = [i for i in d.get("ideas", []) if i.get("format") == fmt] or d.get("ideas", [])
    ideas.sort(key=lambda i: -float(i.get("score") or 0))
    return ideas[0]["idea"] if ideas else ""


async def tick():
    s = db.all_settings()
    if s["autopilot"] != "1":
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
    fmts = [f for f in s["autopilot_formats"].split(",") if f] or ["meme"]
    styles = [x for x in s["autopilot_styles"].split(",") if x] or ["pixar"]
    langs = [x for x in s["autopilot_langs"].split(",") if x] or ["ru"]
    fmt, style, lang = random.choice(fmts), random.choice(styles), random.choice(langs)
    if fmt == "fact" and style == "cartoon2d":
        style = random.choice([x for x in styles if x != "cartoon2d"] or ["photo"])
    topics = [t.strip() for t in s["autopilot_topics"].split("\n") if t.strip()]
    topic = random.choice(topics) if topics else ""
    idea = await pick_idea(fmt, style, lang, topic)
    pipeline.create_project(fmt, style, lang, idea, review_script=False, review_frames=False,
                            publish_auto=s["autopilot_publish"] == "1", autopilot=True)


async def loop():
    last_ig = 0.0
    while True:
        try:
            await tick()
            if time.time() - last_ig > 6 * 3600:
                last_ig = time.time()
                await publish.ig_refresh()
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(60)
