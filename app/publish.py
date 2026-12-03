"""Автопостинг: Telegram, YouTube Shorts, Instagram Reels, TikTok."""
import asyncio
import time
import urllib.parse
from pathlib import Path

import httpx

from . import db
from .pipeline import public_url

PLATFORMS = ["telegram", "youtube", "instagram", "tiktok"]
NAMES = {"telegram": "Telegram", "youtube": "YouTube", "instagram": "Instagram", "tiktok": "TikTok"}


def _caption(p, limit=2000, tags=True, hash_join=" "):
    sc = p["script"]
    cap = (sc.get("caption") or sc.get("title") or "").strip()
    hs = [h for h in sc.get("hashtags", []) if h]
    if tags and hs:
        cap += "\n\n" + hash_join.join("#" + h.replace(" ", "") for h in hs)
    return cap[:limit]


def configured(platform, s=None):
    s = s or db.all_settings()
    if platform == "telegram":
        return bool(s["tg_bot_token"] and s["tg_chat_ids"])
    if platform == "youtube":
        return bool(s["yt_client_id"] and s["yt_client_secret"] and s["yt_refresh_token"])
    if platform == "instagram":
        return bool(s["ig_access_token"] and s["ig_user_id"])
    if platform == "tiktok":
        return bool(s["tt_client_key"] and s["tt_client_secret"] and s["tt_refresh_token"])
    return False


def _mark(pid, platform, status, url="", error="", ext_id=""):
    db.ex("""INSERT INTO publications(project_id,platform,status,url,error,ts,ext_id) VALUES(?,?,?,?,?,?,?)
             ON CONFLICT(project_id,platform) DO UPDATE SET status=excluded.status,url=excluded.url,error=excluded.error,
             ts=excluded.ts,ext_id=CASE WHEN excluded.ext_id!='' THEN excluded.ext_id ELSE publications.ext_id END""",
          (pid, platform, status, url, error[:400], time.time(), ext_id))


async def publish_all(pid, only=None):
    s = db.all_settings()
    targets = only or [t for t in s["publish_targets"].split(",") if t]
    tasks = []
    for t in targets:
        if t in PLATFORMS and configured(t, s):
            done = db.q1("SELECT status FROM publications WHERE project_id=? AND platform=?", (pid, t))
            if done and done["status"] in ("done", "working") and not only:
                continue
            tasks.append(publish_one(pid, t))
    if tasks:
        await asyncio.gather(*tasks)


async def publish_one(pid, platform):
    p = db.project(pid)
    if not p or not p["final"] or not Path(p["final"]).exists():
        _mark(pid, platform, "failed", error="Ролик ещё не готов")
        return
    _mark(pid, platform, "working")
    try:
        fn = {"telegram": _telegram, "youtube": _youtube, "instagram": _instagram, "tiktok": _tiktok}[platform]
        res = await fn(p)
        url, ext = (res if isinstance(res, tuple) else (res, ""))
        _mark(pid, platform, "done", url or "", ext_id=str(ext or ""))
        db.log(pid, f"Опубликовано: {NAMES[platform]}")
    except Exception as e:
        _mark(pid, platform, "failed", error=str(e))
        db.log(pid, f"{NAMES[platform]}: {e}", "error")


# ---------- Telegram ----------
async def _telegram(p):
    s = db.all_settings()
    token = s["tg_bot_token"].strip()
    links = []
    for chat in [c.strip() for c in s["tg_chat_ids"].replace("\n", ",").split(",") if c.strip()]:
        with open(p["final"], "rb") as f:
            async with httpx.AsyncClient(timeout=300) as c:
                r = await c.post(f"https://api.telegram.org/bot{token}/sendVideo",
                                 data={"chat_id": chat, "caption": _caption(p, 1000), "supports_streaming": "true",
                                       "width": "1080", "height": "1920", "duration": str(int(p["duration"] or 0))},
                                 files={"video": ("video.mp4", f, "video/mp4")})
        d = r.json()
        if not d.get("ok"):
            raise RuntimeError(f"Telegram {chat}: {d.get('description')}")
        ch = d["result"].get("chat", {})
        if ch.get("username"):
            links.append(f"https://t.me/{ch['username']}/{d['result']['message_id']}")
    return links[0] if links else ""


# ---------- YouTube ----------
YT_SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
YT_REDIRECT = "http://localhost"


def yt_auth_url():
    s = db.all_settings()
    q = {"client_id": s["yt_client_id"], "redirect_uri": YT_REDIRECT, "response_type": "code", "scope": YT_SCOPE,
         "access_type": "offline", "prompt": "consent"}
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)


async def yt_exchange(pasted):
    s = db.all_settings()
    code = pasted.strip()
    if "code=" in code:
        code = urllib.parse.parse_qs(urllib.parse.urlparse(code).query).get("code", [""])[0]
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post("https://oauth2.googleapis.com/token", data={
            "code": code, "client_id": s["yt_client_id"], "client_secret": s["yt_client_secret"],
            "redirect_uri": YT_REDIRECT, "grant_type": "authorization_code"})
    d = r.json()
    if "refresh_token" not in d:
        raise RuntimeError(d.get("error_description") or d.get("error") or "Google не выдал refresh_token")
    db.set_setting("yt_refresh_token", d["refresh_token"])
    return await yt_channel()


async def _yt_token():
    s = db.all_settings()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post("https://oauth2.googleapis.com/token", data={
            "client_id": s["yt_client_id"], "client_secret": s["yt_client_secret"],
            "refresh_token": s["yt_refresh_token"], "grant_type": "refresh_token"})
    d = r.json()
    if "access_token" not in d:
        raise RuntimeError("YouTube: " + (d.get("error_description") or d.get("error") or "нет доступа"))
    return d["access_token"]


async def yt_channel():
    tok = await _yt_token()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                        headers={"Authorization": f"Bearer {tok}"})
    items = r.json().get("items") or []
    name = items[0]["snippet"]["title"] if items else ""
    db.set_setting("yt_channel_name", name)
    return name


async def _youtube(p):
    s = db.all_settings()
    tok = await _yt_token()
    sc = p["script"]
    title = (sc.get("top_text") or sc.get("title") or "Short").strip()
    title = (title[:90] + " #shorts").strip()
    meta = {
        "snippet": {"title": title, "description": _caption(p, 4500), "tags": sc.get("hashtags", [])[:12],
                    "categoryId": "27" if p["format"] == "fact" else "23", "defaultLanguage": p["lang"],
                    "defaultAudioLanguage": p["lang"]},
        "status": {"privacyStatus": s["yt_privacy"] or "public", "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    size = Path(p["final"]).stat().st_size
    async with httpx.AsyncClient(timeout=600) as c:
        r = await c.post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                         json=meta, headers={"Authorization": f"Bearer {tok}", "X-Upload-Content-Type": "video/mp4",
                                             "X-Upload-Content-Length": str(size)})
        if r.status_code != 200:
            raise RuntimeError(f"YouTube {r.status_code}: {r.text[:300]}")
        up = r.headers["Location"]
        r = await c.put(up, content=Path(p["final"]).read_bytes(), headers={"Content-Type": "video/mp4"})
        if r.status_code not in (200, 201):
            raise RuntimeError(f"YouTube {r.status_code}: {r.text[:300]}")
        vid = r.json().get("id")
    return f"https://youtube.com/shorts/{vid}", vid


# ---------- Instagram (Instagram API с входом через Instagram) ----------
IG = "https://graph.instagram.com/v21.0"


async def ig_check(token):
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(f"{IG}/me", params={"fields": "user_id,username", "access_token": token})
    d = r.json()
    if "error" in d:
        raise RuntimeError("Instagram: " + d["error"].get("message", "ошибка токена"))
    db.set_setting("ig_access_token", token)
    db.set_setting("ig_user_id", str(d.get("user_id") or d.get("id")))
    db.set_setting("ig_username", d.get("username", ""))
    db.set_setting("ig_refreshed", str(time.time()))
    return d.get("username", "")


async def ig_refresh():
    s = db.all_settings()
    if not s["ig_access_token"]:
        return
    if time.time() - float(db.get_setting("ig_refreshed") or 0) < 5 * 86400:
        return
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get("https://graph.instagram.com/refresh_access_token",
                        params={"grant_type": "ig_refresh_token", "access_token": s["ig_access_token"]})
    d = r.json()
    if d.get("access_token"):
        db.set_setting("ig_access_token", d["access_token"])
        db.set_setting("ig_refreshed", str(time.time()))


async def _instagram(p):
    s = db.all_settings()
    tok, uid = s["ig_access_token"], s["ig_user_id"]
    video_url = public_url(p, p["final"])
    cover_url = public_url(p, p["cover"]) if p.get("cover") else None
    async with httpx.AsyncClient(timeout=60) as c:
        data = {"media_type": "REELS", "video_url": video_url, "caption": _caption(p, 2200), "share_to_feed": "true",
                "access_token": tok}
        if cover_url:
            data["thumb_offset"] = "500"
        r = await c.post(f"{IG}/{uid}/media", data=data)
        d = r.json()
        if "id" not in d:
            raise RuntimeError("Instagram: " + str(d.get("error", {}).get("message", d))[:300])
        cid = d["id"]
        for _ in range(90):
            await asyncio.sleep(5)
            st = (await c.get(f"{IG}/{cid}", params={"fields": "status_code,status", "access_token": tok})).json()
            if st.get("status_code") == "FINISHED":
                break
            if st.get("status_code") in ("ERROR", "EXPIRED"):
                raise RuntimeError("Instagram обработка: " + str(st.get("status")))
        r = await c.post(f"{IG}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok})
        d = r.json()
        if "id" not in d:
            raise RuntimeError("Instagram: " + str(d.get("error", {}).get("message", d))[:300])
        pr = (await c.get(f"{IG}/{d['id']}", params={"fields": "permalink", "access_token": tok})).json()
    return pr.get("permalink", ""), d["id"]


# ---------- TikTok ----------
TT_SCOPE = "user.info.basic,video.upload,video.publish"


def tt_redirect():
    import os
    base = (db.get_setting("public_url") or os.environ.get("KADRO_PUBLIC_URL", "")).rstrip("/")
    return f"{base}/api/oauth/tiktok"


def tt_auth_url(state):
    s = db.all_settings()
    q = {"client_key": s["tt_client_key"], "scope": TT_SCOPE, "response_type": "code",
         "redirect_uri": tt_redirect(), "state": state}
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode(q)


async def tt_exchange(code):
    s = db.all_settings()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post("https://open.tiktokapis.com/v2/oauth/token/", data={
            "client_key": s["tt_client_key"], "client_secret": s["tt_client_secret"], "code": code,
            "grant_type": "authorization_code", "redirect_uri": tt_redirect()},
            headers={"Content-Type": "application/x-www-form-urlencoded"})
    d = r.json()
    if "refresh_token" not in d:
        raise RuntimeError("TikTok: " + str(d.get("error_description") or d))
    db.set_setting("tt_refresh_token", d["refresh_token"])
    return True


async def _tt_token():
    s = db.all_settings()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post("https://open.tiktokapis.com/v2/oauth/token/", data={
            "client_key": s["tt_client_key"], "client_secret": s["tt_client_secret"],
            "grant_type": "refresh_token", "refresh_token": s["tt_refresh_token"]},
            headers={"Content-Type": "application/x-www-form-urlencoded"})
    d = r.json()
    if "access_token" not in d:
        raise RuntimeError("TikTok: " + str(d.get("error_description") or d))
    if d.get("refresh_token"):
        db.set_setting("tt_refresh_token", d["refresh_token"])
    return d["access_token"]


async def _tiktok(p):
    s = db.all_settings()
    tok = await _tt_token()
    size = Path(p["final"]).stat().st_size
    src = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
    h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"}
    async with httpx.AsyncClient(timeout=600) as c:
        if s["tt_mode"] == "direct":
            ci = (await c.post("https://open.tiktokapis.com/v2/post/publish/creator_info/query/", headers=h)).json()
            opts = (ci.get("data") or {}).get("privacy_level_options") or ["SELF_ONLY"]
            privacy = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in opts else opts[0]
            body = {"post_info": {"title": _caption(p, 2000), "privacy_level": privacy, "disable_comment": False,
                                  "disable_duet": False, "disable_stitch": False, "is_aigc": True},
                    "source_info": src}
            url = "https://open.tiktokapis.com/v2/post/publish/video/init/"
        else:
            body = {"source_info": src}
            url = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
        d = (await c.post(url, json=body, headers=h)).json()
        if (d.get("error") or {}).get("code") not in (None, "ok"):
            raise RuntimeError("TikTok: " + str(d["error"].get("message") or d["error"].get("code")))
        up = d["data"]["upload_url"]
        r = await c.put(up, content=Path(p["final"]).read_bytes(),
                        headers={"Content-Type": "video/mp4", "Content-Range": f"bytes 0-{size-1}/{size}"})
        if r.status_code not in (200, 201):
            raise RuntimeError(f"TikTok загрузка {r.status_code}")
    return "" if s["tt_mode"] != "direct" else "https://www.tiktok.com/"


def status(pid):
    return {r["platform"]: r for r in db.q("SELECT * FROM publications WHERE project_id=?", (pid,))}

