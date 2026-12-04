"""Скачивание видео по ссылке: Instagram Reels, TikTok, YouTube Shorts (через yt-dlp)."""
import asyncio
import re
import time
from pathlib import Path

from . import db
from .config import DATA_DIR, MEDIA_DIR

ALLOWED = ("instagram.com", "tiktok.com", "youtube.com", "youtu.be", "vk.com", "vkvideo.ru", "pinterest.", "x.com", "twitter.com")


class FetchError(Exception):
    pass


class _Quiet:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def _cookies():
    raw = (db.get_setting("ig_cookies") or "").strip()
    if not raw:
        return None
    f = DATA_DIR / "cookies.txt"
    if not raw.startswith("# Netscape"):
        raw = "# Netscape HTTP Cookie File\n" + raw
    f.write_text(raw + "\n")
    return str(f)


def _human(e):
    t = str(e)
    low = t.lower()
    if "login" in low or "rate-limit" in low or "cookies" in low or "private" in low:
        return ("Instagram просит вход. Вставь cookies в Настройки → «Скачивание по ссылке» "
                "или скачай ролик на телефон и загрузи файлом")
    if "unsupported url" in low:
        return "Эта ссылка не поддерживается — нужна ссылка на сам ролик"
    if "too long" in low or "duration" in low:
        return "Ролик длиннее 3 минут"
    return "Не получилось скачать: " + re.sub(r"\x1b\[[0-9;]*m", "", t)[-200:]


def _download(url, folder):
    import yt_dlp
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"dl_{int(time.time() * 1000)}"
    opts = {
        "outtmpl": str(folder / f"{stem}.%(ext)s"), "format": "bv*[height<=1920]+ba/b", "merge_output_format": "mp4",
        "noplaylist": True, "playlist_items": "1", "quiet": True, "no_warnings": True, "noprogress": True,
        "max_filesize": 150 * 1024 * 1024, "socket_timeout": 30, "retries": 2,
        "logger": _Quiet(),
        "match_filter": lambda info, *a, **k: "too long" if (info.get("duration") or 0) > 180 else None,
    }
    ck = _cookies()
    if ck:
        opts["cookiefile"] = ck
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=True)
    except Exception as e:
        raise FetchError(_human(e))
    files = sorted(folder.glob(stem + ".*"))
    files = [f for f in files if f.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv")]
    if not files:
        raise FetchError("Ролик не скачался (возможно, длиннее 3 минут или это не видео)")
    title = (info or {}).get("description") or (info or {}).get("title") or ""
    return files[0], title[:300]


async def download(url, folder_name):
    url = (url or "").strip()
    if not re.match(r"^https?://", url):
        raise FetchError("Вставь ссылку вида https://www.instagram.com/reel/…")
    if not any(d in url.lower() for d in ALLOWED):
        raise FetchError("Поддерживаются ссылки Instagram, TikTok, YouTube, VK")
    return await asyncio.to_thread(_download, url, MEDIA_DIR / folder_name)
