import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("KADRO_DATA", BASE_DIR / "data"))
MEDIA_DIR = DATA_DIR / "media"
DB_PATH = DATA_DIR / "kadro.db"
FONTS_DIR = BASE_DIR / "app" / "fonts"
WEB_DIST = BASE_DIR / "web" / "dist"
PORT = int(os.environ.get("KADRO_PORT", "8120"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

KIE_BASE = "https://api.kie.ai"

# Видеомодели: id -> описание и цена (кредиты Kie за клип, ориентир)
VIDEO_MODELS = {
    "veo3_fast": {"label": "Veo 3.1 Fast", "note": "Голос и липсинк, лучший баланс", "credits": 65, "speech": True},
    "veo3_lite": {"label": "Veo 3.1 Lite", "note": "Дешевле в 2 раза, голос есть", "credits": 35, "speech": True},
    "veo3": {"label": "Veo 3.1 Quality", "note": "Максимум качества, дорого", "credits": 255, "speech": True},
    "kling3": {"label": "Kling 3.0", "note": "Плавное движение, звук без точной речи", "credits": 114, "speech": False},
}

KIE_LLM_MODELS = {
    "gemini-3.1-pro": "Gemini 3.1 Pro — лучший для сценариев",
    "gemini-3-pro": "Gemini 3 Pro",
    "gpt-5-2": "GPT-5.2",
    "claude-opus-4-5": "Claude Opus 4.5",
}

IMAGE_MODELS = {
    "nano-banana-pro": {"label": "Nano Banana Pro", "credits": 18},
    "nano-banana-2": {"label": "Nano Banana 2", "credits": 8},
}

STYLES = {
    "photo": {
        "label": "Фотореализм",
        "prompt": "Ultra photorealistic cinematic photo, real animals/people, natural textures and fur, shallow depth of field, "
        "warm natural light, shot on 35mm, highly detailed, believable real-world scene",
    },
    "pixar": {
        "label": "3D-мультфильм",
        "prompt": "High-end 3D animated feature film still in the style of modern Pixar / DreamWorks animation, expressive "
        "exaggerated faces, big expressive eyes, soft global illumination, rich warm colors, subsurface scattering, "
        "cinematic low-angle composition, detailed textures",
    },
    "cartoon2d": {
        "label": "2D-мультик",
        "prompt": "2D adult animated sitcom style cartoon, bold clean black outlines, flat cel shading with soft gradients, "
        "exaggerated sarcastic facial expressions, droopy eyelids, simple detailed backgrounds, TV animation look",
    },
}

FORMATS = {
    "meme": {"label": "Мем-сцена", "note": "Одна смешная ситуация, подпись сверху"},
    "dialog": {"label": "Мультик-диалог", "note": "Анекдот в 4–8 сценах, герои говорят"},
    "fact": {"label": "Исторический факт", "note": "Рассказчик и сцены"},
}

LANGS = {"ru": "Russian", "en": "English"}

# Голоса ElevenLabs (через Kie) для рассказчика
VOICES = {
    "nPczCjzI2devNBz1zQrb": "Brian — глубокий мужской",
    "zYcjlYFOd3taleS0gkk3": "Edward — бархатный мужской",
    "TX3LPaxmHKxFdv7VOQHJ": "Liam — молодой мужской",
    "N2lVS1w4EtoT3dr4eOWO": "Callum — хриплый мужской",
    "FGY2WhTYpPnrIDTdsKH5": "Laura — женский",
    "pPdl9cQBQq4p6mRkZy2Z": "Emma — мягкий женский",
    "TC0Zp7WVFzhA8zpTlRqV": "Aria — уверенный женский",
    "lcMyyd2HUfFzxdCaC4Ta": "Lucy — живой женский",
}

DEFAULT_SETTINGS = {
    "password": "",
    "public_url": "",
    "kie_key": "",
    "openrouter_key": "",
    "llm_provider": "kie",
    "kie_llm_model": "gemini-3.1-pro",
    "llm_model": "anthropic/claude-sonnet-4.5",
    "image_model": "nano-banana-pro",
    "video_model": "veo3_fast",
    "resolution": "1080p",
    "narrator_voice": "nPczCjzI2devNBz1zQrb",
    "mock": "0",
    # бренд
    "brand_name": "",
    "brand_handle": "",
    "brand_logo": "",
    "watermark_pos": "bottom",
    "watermark_opacity": "0.55",
    "sub_mode": "auto",
    # автопилот
    "autopilot": "0",
    "autopilot_formats": "meme,dialog,fact",
    "autopilot_styles": "photo,pixar,cartoon2d",
    "autopilot_langs": "ru",
    "autopilot_hours": "10,19",
    "autopilot_topics": "",
    "autopilot_publish": "1",
    "daily_budget_credits": "3000",
    # публикация
    "tg_bot_token": "",
    "tg_chat_ids": "",
    "yt_client_id": "",
    "yt_client_secret": "",
    "yt_refresh_token": "",
    "yt_privacy": "public",
    "ig_access_token": "",
    "ig_user_id": "",
    "tt_client_key": "",
    "tt_client_secret": "",
    "tt_refresh_token": "",
    "tt_mode": "draft",
    "publish_targets": "telegram,youtube,instagram,tiktok",
}

SECRET_KEYS = {
    "password", "kie_key", "openrouter_key", "tg_bot_token", "yt_client_secret", "yt_refresh_token",
    "ig_access_token", "tt_client_secret", "tt_refresh_token",
}
