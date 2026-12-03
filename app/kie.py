"""Клиент Kie.ai: картинки, видео, озвучка. Плюс mock-режим для проверки без трат."""
import asyncio
import json
import random
import subprocess
import time
from pathlib import Path

import httpx

from . import db
from .config import KIE_BASE


class KieError(Exception):
    pass


class TaskFailed(KieError):
    """Kie сам отклонил задачу — за неё не списали, можно заказывать заново."""


def _key():
    k = db.get_setting("kie_key").strip()
    if not k:
        raise KieError("Не задан ключ Kie.ai (Настройки → Ключи)")
    return k


def is_mock():
    return db.get_setting("mock") == "1"


async def _post(path, payload):
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(KIE_BASE + path, json=payload, headers={"Authorization": f"Bearer {_key()}"})
    try:
        data = r.json()
    except Exception:
        raise KieError(f"Kie HTTP {r.status_code}: {r.text[:200]}")
    if data.get("code") != 200:
        raise KieError(f"Kie: {data.get('msg') or data}")
    return data.get("data") or {}


async def _get(path, params=None):
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.get(KIE_BASE + path, params=params, headers={"Authorization": f"Bearer {_key()}"})
    data = r.json()
    if data.get("code") != 200:
        raise KieError(f"Kie: {data.get('msg') or data}")
    return data.get("data")


async def balance():
    if is_mock():
        return 99999
    d = await _get("/api/v1/chat/credit")
    return d if isinstance(d, (int, float)) else (d or {}).get("credits", d)


async def create_task(model, inp):
    if is_mock():
        return "mock_" + model.replace("/", "_") + "_" + str(int(time.time() * 1000)) + str(random.randint(100, 999))
    if model == "suno":
        d = await _post("/api/v1/generate", inp)
        tid = d.get("taskId")
        if not tid:
            raise KieError(f"Kie Suno не вернул taskId: {d}")
        return "suno:" + tid
    d = await _post("/api/v1/jobs/createTask", {"model": model, "input": inp})
    tid = d.get("taskId")
    if not tid:
        raise KieError(f"Kie не вернул taskId: {d}")
    return tid


def _urls(obj, out):
    if isinstance(obj, str):
        if obj.startswith("http"):
            out.append(obj)
    elif isinstance(obj, list):
        for x in obj:
            _urls(x, out)
    elif isinstance(obj, dict):
        # приоритет: финальные ссылки
        for k in ("result_urls", "resultUrls", "resultUrl", "audioUrl", "audio_url"):
            if k in obj:
                _urls(obj[k], out)
        for k, v in obj.items():
            if k not in ("result_urls", "resultUrls", "resultUrl", "origin_urls", "originUrls"):
                _urls(v, out)
        for k in ("origin_urls", "originUrls"):
            if k in obj:
                _urls(obj[k], out)
    return out


async def poll(task_id, timeout=1500, on_tick=None):
    """Ждём задачу. Возвращает (urls, credits)."""
    if task_id.startswith("mock_"):
        await asyncio.sleep(0.3)
        return ["mock://" + task_id], 0.0
    t0 = time.time()
    delay = 4
    if task_id.startswith("suno:"):
        return await _poll_suno(task_id[5:], timeout, on_tick)
    while True:
        d = await _get("/api/v1/jobs/recordInfo", {"taskId": task_id})
        state = (d or {}).get("state")
        if state == "success":
            rj = d.get("resultJson") or "{}"
            try:
                rj = json.loads(rj) if isinstance(rj, str) else rj
            except Exception:
                rj = {"raw": rj}
            urls = []
            _urls(rj, urls)
            seen, uniq = set(), []
            for u in urls:
                if u not in seen:
                    seen.add(u)
                    uniq.append(u)
            if not uniq:
                raise KieError("Kie: задача готова, но ссылки на результат нет")
            return uniq, float(d.get("creditsConsumed") or 0)
        if state == "fail":
            raise TaskFailed(f"Kie: {d.get('failMsg') or d.get('failCode') or 'ошибка генерации'}")
        if time.time() - t0 > timeout:
            raise KieError("Kie: истекло время ожидания")
        if on_tick:
            on_tick(min(0.95, (time.time() - t0) / 180))
        await asyncio.sleep(delay)
        delay = min(delay + 1, 10)


async def _poll_suno(tid, timeout, on_tick):
    t0 = time.time()
    while True:
        d = await _get("/api/v1/generate/record-info", {"taskId": tid}) or {}
        st = (d.get("status") or "").upper()
        if st in ("SUCCESS", "FIRST_SUCCESS", "TEXT_SUCCESS") or (st == "SUCCESS"):
            urls = [u for u in _urls(d.get("response") or d, []) if any(x in u.lower() for x in (".mp3", ".wav", ".m4a", "audio"))]
            if urls and st != "TEXT_SUCCESS":
                return urls, 0.0
        if "FAIL" in st or "ERROR" in st:
            raise TaskFailed(f"Kie Suno: {d.get('errorMessage') or st}")
        if time.time() - t0 > timeout:
            raise KieError("Kie Suno: истекло время ожидания")
        await asyncio.sleep(6)


async def download(url, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if url.startswith("mock://"):
        _mock_file(url, dest)
        return dest
    async with httpx.AsyncClient(timeout=300, follow_redirects=True) as c:
        r = await c.get(url)
        if r.status_code in (401, 403, 404):
            d = await _post("/api/v1/common/download-url", {"url": url})
            fresh = d if isinstance(d, str) else d.get("url") or d.get("downloadUrl")
            r = await c.get(fresh)
        r.raise_for_status()
        dest.write_bytes(r.content)
    return dest


def _mock_file(url, dest: Path):
    """Заглушки для mock-режима: картинка/видео/аудио через ffmpeg."""
    seed = abs(hash(url)) % 360
    color = f"0x{(seed * 7919) % 0xFFFFFF:06x}"
    ext = dest.suffix.lower()
    if ext in (".png", ".jpg", ".jpeg"):
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920",
               "-vf", "drawbox=x=240:y=560:w=600:h=800:color=white@0.35:t=fill", "-frames:v", "1", str(dest)]
    elif ext == ".mp4":
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=1080x1920:r=30:d=4",
               "-f", "lavfi", "-i", "sine=frequency=220:duration=0.6,apad=pad_dur=0.5",
               "-f", "lavfi", "-i", "sine=frequency=330:duration=1.4",
               "-filter_complex", "[1][2]concat=n=2:v=0:a=1,apad[a];[0]drawbox=x='200+100*sin(t*2)':y=700:w=680:h=500:color=white@0.4:t=fill[v]",
               "-map", "[v]", "-map", "[a]", "-t", "4", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", str(dest)]
    else:
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=180:duration=1.2",
               "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-filter_complex", "[0][1]concat=n=2:v=0:a=1,atrim=0:2.5",
               str(dest)]
    subprocess.run(cmd, check=True)
