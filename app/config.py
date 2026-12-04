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
    "motion": {"label": "Повтори движение", "note": "Твой герой повторяет движение из видео-образца"},
    "remix": {"label": "Переиграть ролик", "note": "Та же озвучка и подача, другие герои"},
}

# цены шагов в кредитах Kie (1 кредит ≈ $0.005)
PRICES = {"talk_sec": {"480p": 3, "720p": 12}, "voice": 4, "music": 12, "sfx": 2, "llm": 1,
          "motion_sec": {"720p": 6, "1080p": 9}}
MOTION_MODELS = {"kling-2.6/motion-control": "Kling 2.6", "kling-3.0/motion-control": "Kling 3.0"}

LANGS = {"ru": "Russian", "en": "English"}

# Голоса ElevenLabs (через Kie): id -> (подпись, пол, описание для сценариста)
VOICE_INFO = {
    "nPczCjzI2devNBz1zQrb": ("Brian — глубокий мужской", "m", "deep resonant middle-aged male"),
    "JBFqnCBsd6RMkjVDRZzb": ("George — тёплый взрослый", "m", "warm mature male, storyteller"),
    "onwK4e9ZLuTAKqWW03F9": ("Daniel — уверенный диктор", "m", "authoritative male news voice"),
    "pqHfZKP75CyOUSzRfj6F": ("Bill — пожилой мужской", "m", "old grumpy male, raspy"),
    "N2lVS1w4EtoT3dr4eOWO": ("Callum — хриплый мужской", "m", "hoarse intense male"),
    "TX3LPaxmHKxFdv7VOQHJ": ("Liam — молодой мужской", "m", "young energetic male"),
    "iP95p4xoKVk53GoZ742B": ("Chris — простой парень", "m", "casual friendly young male"),
    "IKne3meq5aSn9XLyUdCD": ("Charlie — живой мужской", "m", "lively playful male"),
    "cjVigY5qzO86Huf0OWal": ("Eric — спокойный мужской", "m", "smooth calm male"),
    "bIHbv24MWmeRgasZH58o": ("Will — дружелюбный парень", "m", "chill relaxed young male"),
    "zYcjlYFOd3taleS0gkk3": ("Edward — бархатный мужской", "m", "velvet sly male, villain-like"),
    "SAz9YHcvj6GT2YYXdXww": ("River — нейтральный", "n", "neutral calm androgynous"),
    "FGY2WhTYpPnrIDTdsKH5": ("Laura — бодрый женский", "f", "upbeat young female"),
    "pPdl9cQBQq4p6mRkZy2Z": ("Emma — мягкий женский", "f", "soft gentle female"),
    "TC0Zp7WVFzhA8zpTlRqV": ("Aria — уверенный женский", "f", "confident mature female"),
    "lcMyyd2HUfFzxdCaC4Ta": ("Lucy — живой женский", "f", "bright lively female"),
    "XrExE9yKIg1WjnnlVkGX": ("Matilda — тёплый женский", "f", "warm friendly female"),
    "cgSgspJ2msm6clMCkdW9": ("Jessica — игривый женский", "f", "playful expressive young female"),
    "XB0fDUnXU5powFXDhCwa": ("Charlotte — загадочный женский", "f", "sultry mysterious female"),
    "EXAVITQu4vr4xnSDxMaL": ("Sarah — мягкий молодой", "f", "soft young female"),
}
VOICES = {k: v[0] for k, v in VOICE_INFO.items()}

# Рубрики: узнаваемые форматы-серии
RUBRICS = {
    "talk": {"label": "Если бы … могли говорить", "format": "dialog", "style": "pixar",
             "note": "Предметы или органы разговаривают",
             "rule": "Rubric 'If X could talk': objects, organs, animals or abstract things talk to each other like people. "
                     "top_text MUST be in the form 'Если бы <X> могли разговаривать:' (or English 'If <X> could talk:')."},
    "organs": {"label": "Органы ночью", "format": "dialog", "style": "pixar", "note": "Мозг, желудок, сердце спорят",
               "rule": "Rubric 'Organs at night': brain, stomach, heart, liver etc. argue as coworkers inside the body at night. "
                       "top_text like 'Мозг и желудок в 2 часа ночи'."},
    "pov": {"label": "POV", "format": "meme", "style": "photo", "note": "POV-мем с подписью",
            "rule": "Rubric POV: a relatable situation shown from the viewer's perspective. top_text MUST start with 'POV:'."},
    "pets": {"label": "Животные как люди", "format": "meme", "style": "photo", "note": "Звери в человеческих ситуациях",
             "rule": "Rubric 'Animals act like humans': a real-looking animal in a very human situation with a straight face. "
                     "top_text is an ironic caption like 'Тот самый глава семьи'."},
    "office": {"label": "Офис и начальник", "format": "dialog", "style": "cartoon2d", "note": "Работа, созвоны, дедлайны",
               "rule": "Rubric 'Office life': boss, employee, coworkers; relatable work humour, deadlines, calls, salaries."},
    "family": {"label": "Семья", "format": "dialog", "style": "pixar", "note": "Мама, папа, дети, бабушка",
               "rule": "Rubric 'Family': parents, kids, grandma; warm relatable family humour."},
    "fact": {"label": "Факт, который вы не знали", "format": "fact", "style": "photo", "note": "Удивительный исторический факт",
             "rule": "Rubric 'A fact you did not know': one surprising, verified historical fact. top_text starts with 'Факт:' or a short hook."},
    "whatif": {"label": "Что если бы…", "format": "fact", "style": "pixar", "note": "Альтернативная история",
               "rule": "Rubric 'What if…': a playful alternative-history scenario; clearly framed as hypothetical, based on real facts. "
                       "top_text starts with 'Что если бы'."},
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
    "dialog_voices": "fixed",
    "talk_resolution": "720p",
    "auto_qa": "1",
    "default_quality": "final",
    "music_default": "ai",
    "music_volume": "0.14",
    "queue_paused": "0",
    "autopilot_rubrics": "",
    "autopilot_cast": "1",
    "autopilot_learn": "1",
    "autopilot_trends": "1",
    "fx_default": "on",
    "fact_mode": "kenburns",
    "ig_cookies": "",
    "motion_model": "kling-2.6/motion-control",
    "autopilot_series": "1",
    "autopilot_refs": "1",
    "simple_mode": "1",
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
    "ig_access_token", "tt_client_secret", "tt_refresh_token", "ig_cookies",
}
