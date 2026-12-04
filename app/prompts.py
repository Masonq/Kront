"""Промпты для сценариев, идей и генерации кадров/видео."""
import json

from .config import LANGS, RUBRICS, STYLES, VOICE_INFO

SCRIPT_SCHEMA = """Return ONLY JSON:
{
 "title": "short human-readable title of the video in the target language (2-6 words, normal words with spaces, no underscores)",
 "top_text": "persistent caption shown at the top of the whole video, plain text without emoji ('' if not needed)",
 "characters": [{"id":"latin_id","name":"display name","look":"precise visual description in English: species/age/body/clothes/colors/distinctive details","voice":"voice description in English (age, timbre, manner) or ''","voice_id":"id from the VOICES list that fits this character best (different characters = different voices)"}],
 "setting": "one location description in English, detailed (lighting, props, time of day)",
 "scenes": [{
    "id":"s1",
    "in_shot":["character ids visible in this shot"],
    "shot":"what we see, in English, concrete composition",
    "action":"what moves/happens during the shot, in English",
    "camera":"camera framing/motion in English",
    "seconds":"optional: 4, 6 or 8 — clip length (omit to choose automatically)",
    "speaker":"character id who speaks ('' if nobody, 'narrator' for voice-over)",
    "line":"exact spoken words in the target language ('' if silent)",
    "emotion":"how the line is delivered, English",
    "punch": true|false (true only for the scene with the punchline / climax),
    "sfx":"one comedic sound effect for this scene from SFX list or ''"
 }],
 "caption": "post caption for social networks in the target language, 1–2 lines, may end with an emoji",
 "hashtags": ["5-8 tags in target language without #"],
 "audio": "ambient sound in English",
 "music": "background music description for an instrumental track in English: genre, mood, tempo, instruments (e.g. 'playful pizzicato comedy, light, 100 bpm')"
}"""

SFX = {
    "boom": "deep cinematic vine boom impact, short",
    "record_scratch": "vinyl record scratch stop, comedic",
    "laugh": "short sitcom audience laughter",
    "whoosh": "fast swoosh transition whoosh",
    "ding": "bright cartoon ding bell, idea moment",
    "crickets": "awkward silence crickets chirping",
    "dramatic": "dramatic suspense sting, dun dun dun",
    "bonk": "cartoon bonk hit sound",
    "fail": "sad trombone wah wah fail",
    "pop": "cartoon pop bubble",
}
SFX_TXT = "SFX (use sparingly, 0-3 per video, mostly on the punchline): " + ", ".join(SFX)

VOICES_TXT = "VOICES (id: description): " + "; ".join(f"{k}: {v[2]} ({'male' if v[1]=='m' else 'female' if v[1]=='f' else 'neutral'})" for k, v in VOICE_INFO.items())

FORMAT_RULES = {
    "meme": """FORMAT=meme. One funny, instantly readable visual situation, like viral AI meme reels:
- 1 scene (max 2), each up to 8 seconds; the joke works without sound.
- Usually NO dialogue (line = ''), the humour is in the situation + top_text.
- top_text: a short punchy meme caption (max 6 words) that reframes the scene ironically, e.g. 'Тот самый глава семьи'. Can be '' for pure visual vibe (dancing animal etc.).
- Strong, specific, slightly absurd detail (animal doing a human thing with a straight face).""",
    "dialog": """FORMAT=dialog. A short animated joke/skit told through dialogue, like viral AI cartoon reels:
- 4 to 7 scenes. Each scene has exactly ONE speaker and ONE short line (max 12 words, natural colloquial speech).
- Classic structure: setup -> escalation -> punchline in the last 1–2 scenes. The punchline must be genuinely funny and unexpected.
- 2–3 characters max, each with a distinct recognisable look and voice.
- top_text: optional framing like 'Если бы шахматы могли разговаривать:' (max 7 words) or ''.
- Close-ups / medium shots of the speaker; the speaker's face clearly visible for lip-sync.""",
    "fact": """FORMAT=fact. A surprising, TRUE historical or scientific fact told by a narrator:
- 5 to 7 scenes, speaker='narrator' in every scene, line = narration (max 18 words per scene).
- Hook in the first line (question or shocking statement), payoff at the end. Facts must be accurate — no invented details, dates or numbers you are not sure about.
- characters: the historical people/objects that recur (or [] if none). No speech from characters.
- top_text: short hook title (max 6 words).""",
}


def taste():
    """Вкус пользователя: что он лайкнул и что отклонил — эталон для всех шуток."""
    from . import db
    try:
        good = [r["text"] for r in db.q("SELECT text FROM humor WHERE vote>0 ORDER BY id DESC LIMIT 12")]
        bad = [r["text"] for r in db.q("SELECT text FROM humor WHERE vote<0 ORDER BY id DESC LIMIT 12")]
    except Exception:
        return ""
    out = ""
    if good:
        out += "\nTHE USER'S SENSE OF HUMOR — he really laughed at these, write in THIS kind of humor: " + " ||| ".join(t[:300] for t in good)
    if bad:
        out += "\nHe did NOT find these funny — avoid this kind of jokes: " + " ||| ".join(t[:200] for t in bad)
    return out


COMEDY = """COMEDY RULES (write like a top stand-up comedian and a sketch writer, not like a corporate copywriter):
- Real colloquial speech: short phrases, interruptions, slang, how people actually talk in a kitchen or a garage. Zero literary language, zero exposition.
- Specific > generic: concrete brands-free details, numbers, objects ('девять тысяч за ёлку', not 'дорогая ёлка').
- Misdirection: set up an expectation and flip it; the funniest word goes LAST in the punchline line.
- Escalation (rule of three): each line raises the stakes; the last line is the twist nobody saw coming.
- Character logic: each character wants something and has a clear attitude (lazy, smug, panicking, deadpan). Deadpan reactions are funny.
- A callback to an earlier line in the punchline is gold. Never explain the joke, never end with a moral.
- No cringe puns, no 'ха-ха', no emojis, no 'внезапно'. If a line is not funny — cut it."""


def punchup_messages(script, lang, mat=None):
    lang_name = LANGS.get(lang, "Russian")
    sys = (f"You are a punch-up writer for a viral comedy channel ({lang_name}). Make the lines and top_text FUNNIER and more natural-spoken, "
           "keep the same story, characters, scene count, ids and all visual fields exactly. Shorten flat lines, sharpen the punchline (funniest word last), "
           "make speech sound like real people. " + COMEDY + taste() + (" Natural Russian mat is required, like real people." if mat == "must" else "")
           + " Return ONLY the full script JSON in the same schema.")
    return [{"role": "system", "content": sys}, {"role": "user", "content": json.dumps(script, ensure_ascii=False)}]


def script_messages(fmt, style, lang, idea, extra="", rubric=None, cast=None):
    lang_name = LANGS.get(lang, "Russian")
    if rubric and rubric in RUBRICS:
        extra += "\n" + RUBRICS[rubric]["rule"]
    if cast:
        extra += ("\nUse these EXISTING recurring characters of the channel (keep their id, name, look and voice_id exactly; "
                  "you may add at most one new character): " + json.dumps(cast, ensure_ascii=False))
    sys = f"""You are a head writer of a viral short-video studio (Reels/TikTok/Shorts, vertical 9:16, 15–40 seconds).
{FORMAT_RULES[fmt]}
Visual style of the whole video: {STYLES[style]['label']} — {STYLES[style]['prompt']}.
Target language for top_text, lines, caption, hashtags: {lang_name}. Everything visual (look, setting, shot, action, camera, audio) must be in English.
{COMEDY}{taste()}
Avoid real celebrities and copyrighted characters. No hate, no politics.
{extra}
{VOICES_TXT}
{SFX_TXT}
{SCRIPT_SCHEMA}"""
    user = f"Idea: {idea}" if idea.strip() else "Come up with your own fresh, very funny idea that is likely to go viral. Do not reuse common internet jokes verbatim."
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def ideas_messages(fmt, style, lang, topic, trends=None, hits=None):
    lang_name = LANGS.get(lang, "Russian")
    fmts = fmt or "meme, dialog, fact"
    sys = f"""IDEAS. You generate ideas for viral vertical AI videos (Reels/TikTok/Shorts).
Formats: meme = one funny visual situation with a meme caption; dialog = short animated joke with 2–3 talking characters; fact = surprising true historical fact with a narrator.
Give 8 diverse ideas for format(s): {fmts}. Language of ideas: {lang_name}.
Rate each 1–10 for how hard people will laugh (honestly, most ideas are 5-7) and explain in a few words why.
{COMEDY}{taste()}
A description of a funny situation is NOT a joke. For dialog ideas write the actual lines with the punchline last; for meme ideas the caption itself must be the punchline.
Return ONLY JSON: {{"ideas":[{{"caption":"top caption","idea":"1 sentence: who, where, what happens","lines":[{{"who":"role","text":"line"}}],"format":"meme|dialog|fact","style":"photo|pixar|cartoon2d","score":8,"why":"short"}}]}}"""
    user = f"Topic/direction: {topic}" if topic else "Any topics: animals, everyday life, work, family, history, objects that come alive."
    if hits:
        user += ("\nPROVEN VIRAL FORMATS the user saved (these videos went viral). Make at least half of the ideas in these formats: "
                 "same presentation and humor mechanics, completely new subject and joke. Mention in 'why' which format you used: "
                 + " | ".join(f"[{i + 1}] {h.get('summary', '')} — why it works: {h.get('why_works', '')} — format: {h.get('structure_ru') or h.get('rule', '')}"
                              for i, h in enumerate(hits[:5])))
    if trends:
        user += ("\nFresh trends and dates (use for at least half of the ideas, timely jokes get more views; "
                 "avoid tragedies, politics and real people): " + "; ".join(trends[:25]))
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def character_prompt(style, ch):
    return (f"{STYLES[style]['prompt']}. Character turnaround reference sheet of ONE character: {ch.get('look','')}. "
            "Four full-body views of the SAME character side by side on one wide image, left to right: front view, "
            "three-quarter view, side profile, back view. Identical design, colors and proportions in every view, clear face, "
            "neutral pose, plain light grey studio background, evenly spaced, no text, no letters, no labels, no watermark.")


def front_prompt(style, ch):
    return (f"{STYLES[style]['prompt']}. Single portrait of the character from the reference sheet: {ch.get('look','')}. "
            "Front view, head and shoulders, centered, plain light grey background, no text.")


def frame_prompt(style, script, scene, has_env_ref):
    chars = {c["id"]: c for c in script.get("characters", [])}
    who = [chars[i] for i in scene.get("in_shot", []) if i in chars]
    who_txt = "; ".join(f"{c['name']} — {c['look']}" for c in who)
    p = (f"{STYLES[style]['prompt']}. Vertical 9:16 cinematic frame. Location: {script.get('setting','')}. "
         f"Shot: {scene.get('shot','')}. Camera: {scene.get('camera','')}. ")
    if who_txt:
        p += f"Characters in frame: {who_txt}. Keep every character EXACTLY as in the character reference images (same design, colors, proportions). "
        p += ("A reference image may be a turnaround sheet with several views of the same character — draw each character only ONCE. ")
    if scene.get("speaker") and scene["speaker"] in chars:
        p += f"{chars[scene['speaker']]['name']} is the focus, face clearly visible, mouth slightly open, {scene.get('emotion','')}. "
    if has_env_ref:
        p += "Use the last reference image only as the environment/lighting reference (same place). "
    p += "Leave the top 15% and the area around 70% height free of important details. No text, no captions, no subtitles, no watermark, no logos."
    return p


def video_prompt(fmt, style, script, scene, lang):
    chars = {c["id"]: c for c in script.get("characters", [])}
    lang_name = LANGS.get(lang, "Russian")
    # Veo любит сам впечатывать субтитры к репликам — запрещаем в начале, после реплики и в конце
    p = (f"Clean video frame with absolutely no text overlay, no captions, no subtitles. "
         f"{STYLES[style]['label']} style animation. {scene.get('shot','')}. {scene.get('action','')}. Camera: {scene.get('camera','static')}. ")
    sp = scene.get("speaker")
    line = (scene.get("line") or "").strip()
    if fmt == "dialog" and sp in chars and line:
        c = chars[sp]
        p += (f"The {c['name']} ({c['look']}) speaks in {lang_name}, {c.get('voice') or 'expressive voice'}, "
              f"{scene.get('emotion','')}, with accurate lip-sync, says \"{line}\" (no subtitles). "
              "Only this character speaks, other characters stay silent and react with facial expressions. "
              "Audio: this single line of dialogue plus subtle ambient room sound. No music. ")
    elif fmt == "meme" and line and sp in chars:
        p += (f"The {chars[sp]['name']} says in {lang_name} \"{line}\" (no subtitles), spoken only in {lang_name}, nobody else speaks, "
              f"no English. Audio: {script.get('audio','natural ambient sound')}. ")
    else:
        p += (f"SILENT SCENE: nobody speaks, no dialogue, no talking, no voices, no mumbling, no singing, no narration in any language. "
              f"Audio: only {script.get('audio') or 'natural ambient sound'} and sound effects. ")
    p += ("Keep characters identical to the start frame. Smooth natural motion. "
          "IMPORTANT: do not render any subtitles, captions, letters or words on screen — the image must contain no text at all.")
    return p


def scene_seconds(fmt, scene, model):
    """Длительность клипа для модели (Veo: 4/6/8)."""
    words = len((scene.get("line") or "").split())
    want = scene.get("seconds") or 0
    if want and fmt != "fact":
        need = max(float(want), words / 2.7 + 1.0 if words else 0)
    elif fmt == "meme":
        need = 8
    elif fmt == "fact":
        need = words / 2.6 + 0.8 if words else 4
    else:
        need = words / 2.7 + 1.4
    if model == "kling3":
        return max(3, min(10, int(round(need + 0.4))))
    for d in (4, 6, 8):
        if need <= d:
            return d
    return 8


def qa_frame_messages(img_url, scene, chars):
    who = "; ".join(f"{c['name']}: {c['look']}" for c in chars)
    sys = ("QA. You are a strict quality checker of AI-generated frames for a short video. Look at the image and answer ONLY JSON: "
           '{"ok": true|false, "text": true|false, "issues": ["short issue in Russian"]}. '
           "Mark ok=false only for real defects: any visible text/letters/captions/watermark, deformed faces or hands, extra limbs, "
           "characters clearly not matching their description, empty or wrong scene. Minor stylistic differences are fine.")
    user = [{"type": "text", "text": f"Scene: {scene.get('shot','')}. Characters: {who or 'none'}."},
            {"type": "image_url", "image_url": {"url": img_url}}]
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def qa_clip_messages(img_url):
    sys = ("QA. The image shows 3 frames (start, middle, end) of one AI-generated video clip side by side. Answer ONLY JSON: "
           '{"ok": true|false, "text": true|false, "issues": ["short issue in Russian"]}. '
           "text=true if ANY burned-in subtitles, captions, letters or words appear in any frame. "
           "ok=false if text=true or there are severe glitches (melting faces, morphing bodies, extra limbs).")
    user = [{"type": "text", "text": "Check this clip."}, {"type": "image_url", "image_url": {"url": img_url}}]
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def translate_messages(script, lang):
    lang_name = LANGS.get(lang, "English")
    sys = (f"TRANSLATE. Translate this short-video script into {lang_name}. Translate ONLY these fields: title, top_text, caption, "
           "hashtags, character names, and every scene 'line'. Keep jokes funny and natural for native speakers (adapt wordplay), "
           "keep lines short (similar length). Keep all ids and all English visual fields unchanged. Return ONLY the full JSON.")
    return [{"role": "system", "content": sys}, {"role": "user", "content": json.dumps(script, ensure_ascii=False)}]


def talk_prompt(style, scene, chars):
    sp = next((c for c in chars if c["id"] == scene.get("speaker")), {})
    return (f"{STYLES[style]['label']} style. {sp.get('name','The character')} talks expressively, {scene.get('emotion','')}, "
            f"natural head and body motion, blinking, {scene.get('action','')}. Keep the exact look of the image. No text on screen.")


ANGLES = [
    "Angle: absurd escalation — each line escalates the situation, the last one is the most absurd.",
    "Angle: relatable everyday observation — the audience must think 'that's so me', punchline is a painful truth.",
    "Angle: unexpected twist / wordplay — set up one expectation and flip it in the last line.",
]


def critic_messages(variants, lang):
    lang_name = LANGS.get(lang, "Russian")
    brief = []
    for i, v in enumerate(variants):
        brief.append({"n": i, "top_text": v.get("top_text"), "lines": [s.get("line") for s in v.get("scenes", []) if s.get("line")],
                      "shots": [s.get("shot") for s in v.get("scenes", [])][:3]})
    sys = (f"You are a tough comedy editor of a viral short-video channel ({lang_name} audience). Rate each script 1-10 for: "
           "how funny the punchline is, surprise, relatability, clarity in 3 seconds, rewatch/share potential. Be harsh, most scripts are 5-7. "
           'Return ONLY JSON: {"scores":[n,...], "why":["one short sentence in Russian per script"], "best": index}')
    return [{"role": "system", "content": sys}, {"role": "user", "content": json.dumps(brief, ensure_ascii=False)}]


def reference_messages(sheet_url, transcript, facts=None):
    facts = facts or {}
    sys = ("You analyze a viral short video to reproduce its PRESENTATION exactly (camera, timing, structure, delivery) but NOT its content. "
           f"You see 9 frames in a 3x3 grid (left to right, top to bottom) taken at seconds {facts.get('frame_times')}. "
           f"Video duration: {facts.get('duration')} s. Detected hard cuts (camera changes): {facts.get('cuts')}. "
           "Transcript has timestamps. Return ONLY JSON: {\"format\":\"meme|dialog|fact\",\"style\":\"photo|pixar|cartoon2d\","
           "\"summary\":\"what happens, 1-2 sentences in Russian\",\"why_works\":\"why it is funny/engaging, in Russian\","
           "\"caption_text\":\"the exact on-screen caption text as written in the video (Russian as is) or ''\","
           "\"top_text_pattern\":\"pattern of the on-screen caption, e.g. 'Мужик, который <...>, приходит домой' or ''\","
           "\"subtitles\":\"word|phrase|none\",\"shots\":<number of distinct camera shots>,"
           "\"camera\":\"precise English description of framing and camera: angle, distance, movement, e.g. 'static eye-level shot over the "
           "shoulder of a woman standing with her back to camera, man faces camera in a hallway'\","
           "\"speech\":\"none|dialog|narration|voiceover\",\"audio\":\"English: music/trending sound/ambient/what is heard\","
           "\"beats\":[{\"t\":\"0-3\",\"what\":\"English: what happens in this time range\"}],"
           "\"dialogue\":[{\"who\":\"short role in Russian, e.g. 'пчеловод', 'пчела'\",\"text\":\"the exact line from the transcript (fix only obvious recognition errors)\",\"t\":\"start-end seconds\"}] (all speech in order, [] if no speech),"
           "\"characters_ref\":\"who appears in the reference, English, short\","
           "\"structure_ru\":\"short Russian description of the presentation: план, длительность, что происходит по секундам\","
           "\"rule\":\"precise English instruction for a writer to make a NEW video with EXACTLY this presentation: same duration, "
           "same number of shots and camera framing, same beat structure and pacing, same delivery (speech or silence, caption), "
           "but a different subject, situation and characters\","
           "\"idea\":\"one fresh idea in Russian that keeps EXACTLY the same presentation and length (same camera, same beats, same caption "
           "pattern); only the subject is new. Describe it briefly beat by beat\"}")
    user = [{"type": "text", "text": "Transcript: " + (transcript or "(no speech)")},
            {"type": "image_url", "image_url": {"url": sheet_url}}]
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def series_rule(series, prev):
    txt = (f"This is episode {len(prev) + 1} of the series '{series['name']}'. Premise: {series['premise']}. "
           "Keep characters, their personalities and running gags consistent. Continue the story logically from previous episodes, "
           "each episode is a complete mini-story with its own punchline, and ends with a small hook for the next one. "
           f"top_text MUST be like 'Серия {len(prev) + 1}: <short title>' (or 'Episode N: ...' in English).")
    if prev:
        txt += " Previous episodes (oldest first): " + " | ".join(prev[-6:])
    return txt


def director_messages(script, opts, history, message, scene_id=None):
    state = {"script": script, "music": opts.get("music", "ai"), "sub_mode": opts.get("sub_mode", "auto"), "fx": opts.get("fx", "on")}
    focus = (f"The user is talking ONLY about scene {scene_id}; change only that scene unless the request clearly needs more. "
             if scene_id else "")
    sys = ("You are the director of a short comedy video. The user asks for changes in plain Russian. "
           "Decide the minimal set of changes and return ONLY JSON: "
           '{"reply":"short answer in Russian: what you will change and why", '
           '"script": <FULL modified script JSON, same schema and ids; keep unchanged scenes exactly as they are>, '
           '"music":"ai|off|null", "sub_mode":"auto|word|phrase|none|null", "fx":"on|off|null"}. '
           "Visual fields (shot, action, camera, look, setting) are in English, lines in the video language. "
           "Keep scene ids. To add a scene use id ''. To delete — omit it. Prefer changing lines over visuals when it achieves the goal (cheaper). "
           + focus)
    msgs = [{"role": "system", "content": sys}]
    for h in history[-6:]:
        msgs.append({"role": h["role"], "content": h["text"]})
    msgs.append({"role": "user", "content": "CURRENT STATE: " + json.dumps(state, ensure_ascii=False) + "\nREQUEST: " + message})
    return msgs


def motion_caption_messages(idea, lang):
    lang_name = LANGS.get(lang, "Russian")
    sys = (f"You write captions for a viral short where a character repeats a trending dance/motion. Language: {lang_name}. "
           'Return ONLY JSON {"title":"2-5 words","top_text":"funny meme caption, max 7 words, no emoji","caption":"post text 1-2 lines",'
           '"hashtags":["5-8 tags without #"],"setting":"short English description of a fitting background location"}')
    return [{"role": "system", "content": sys}, {"role": "user", "content": idea or "funny dance"}]


def motion_prompt(style, sc):
    ch = (sc.get("characters") or [{}])[0]
    return (f"The character from the image ({ch.get('look', '')}) performs exactly the same body motion and dance as the person "
            f"in the reference video, {STYLES[style]['label']} style, keep the character design, background and proportions "
            "from the image, smooth natural movement, no text on screen.")


def ref_rule(a, take=None, note=""):
    """Что именно взять из образца — чтобы не копировать ролик один в один."""
    take = set(take or ["format", "humor", "caption"])
    parts = []
    if "lines" in take and a.get("dialogue"):
        dl = [d for d in a["dialogue"] if isinstance(d, dict) and d.get("text")]
        parts.append(
            "REMAKE MODE — the user wants EXACTLY the same dialogue performed by NEW characters. Use these lines word for word, in this order, "
            "keeping who says what (you may only fix obvious speech-recognition mistakes; keep swearing as is): "
            + json.dumps(dl[:60], ensure_ascii=False)
            + ". Map each reference speaker to a new character (different species/people than the reference: "
            + (a.get("characters_ref") or "") + "). One scene per speaker turn; consecutive lines of the same speaker go into one scene (max ~12 seconds of speech per scene). "
            "Use the WHOLE dialogue from start to end — do not cut it (up to 30 scenes). "
            "Use a small set of camera setups (2-4) and write EXACTLY the same 'shot' and 'camera' text every time a setup repeats — "
            "identical shots reuse the same picture, which saves money. "
            "The 'line' field may be longer than 12 words in this mode. Reproduce the reference camera framing and acting/emotions for each line.")
        if (note or "").strip():
            parts.append("USER WISH about the new characters/setting (most important): " + note.strip()[:500])
        parts.append("Visual presentation: " + (a.get("rule") or "") + " Camera: " + (a.get("camera") or ""))
        return " ".join(parts)
    if "format" in take:
        parts.append("Follow the reference PRESENTATION: " + (a.get("rule") or ""))
        talky = (a.get("speech") or "none") != "none" or a.get("format") == "dialog"
        # без речи длинный ролик — это 7 одинаковых сцен за большие деньги; ограничиваем длину
        dur = min(45.0 if talky else 20.0, float(a.get("duration") or 0))
        if dur:
            n = max(1, min(6 if talky else 3, int(-(-dur // 8))))
            beats = "; ".join(f"{x.get('t')}s: {x.get('what')}" for x in (a.get("beats") or []) if isinstance(x, dict))
            parts.append(
                f"STRUCTURE (overrides the default scene count of the format): total length must be about {dur:.0f} seconds. "
                f"The reference has {a.get('shots') or 1} camera shot(s); camera: {a.get('camera') or 'same as reference'}. "
                + (f"Make {n} consecutive scenes filmed from EXACTLY the same camera angle and framing, each continuing the action of the "
                   "previous one, so together they look like one continuous shot. " if int(a.get('shots') or 1) <= 1 and n > 1 else
                   f"Use about {max(n, int(a.get('shots') or 1))} scenes. ")
                + "Each scene has a 'seconds' field (4, 6 or 8) and the sum of seconds must be close to the total length. "
                + (f"Keep the same beat timing, new content: {beats}. " if beats else "")
                + f"Delivery: speech={a.get('speech') or 'none'}; audio: {a.get('audio') or 'as in reference'}. "
                + "EVERY scene must have its own clear beat — something new happens (reaction, escalation, reveal, punchline); "
                  "never repeat the same static picture in several scenes. The funniest moment is in the last scene.")
    if "humor" in take:
        if a.get("transcript") and "unavailable" not in a["transcript"]:
            parts.append("Reference speech (for rhythm and tone only, never copy lines): " + a["transcript"][:600])
        parts.append("Use the same humor mechanics (why it works: " + (a.get("why_works") or "") + ").")
    else:
        parts.append("Use a different kind of joke than the reference.")
    if "caption" in take and a.get("top_text_pattern"):
        parts.append("top_text should follow this pattern (new words): " + a["top_text_pattern"])
    if "situation" in take:
        parts.append("Base the story on the same kind of situation, retold in your own way with a new twist and new punchline: "
                     + (a.get("summary") or ""))
    else:
        parts.append("Invent a completely NEW situation and plot — do NOT reuse the reference story (" + (a.get("summary") or "") + ").")
    if "chars" in take:
        parts.append("Characters may be similar types to the reference, but not the same people.")
    else:
        parts.append("Use completely different characters.")
    if (note or "").strip():
        parts.append("USER WISH (most important, follow it): " + note.strip()[:500])
    parts.append("Never copy the reference joke, lines or caption word for word.")
    return " ".join(parts)




def ref_ideas_messages(a, lang, take=None, note="", avoid=None, mat=None):
    lang_name = LANGS.get(lang, "Russian")
    if take and "lines" in take:
        sys = ("IDEAS. You cast a remake of a viral comedy dialogue: the SAME lines will be performed by NEW characters, and the contrast must make it "
               "even funnier. Reference: " + json.dumps({k: a.get(k) for k in ("summary", "why_works", "characters_ref")}, ensure_ascii=False)
               + " Dialogue: " + json.dumps((a.get("dialogue") or [])[:20], ensure_ascii=False)
               + f". Propose 6 DIFFERENT castings in {lang_name}: who plays each role and where (animals acting like people, grannies on a bench, "
               "kids, office workers, objects, historical figures without real names etc.). The funniest castings create absurd contrast with the lines. "
               'Return ONLY JSON {"ideas":[{"caption":"short title","idea":"Who plays whom and where, 1-2 sentences","lines":[],"score":8,"why":"why the contrast is funny"}]}')
        user = "Make the castings." + (" Do NOT repeat: " + " | ".join(avoid[-12:]) if avoid else "") + (" User wish: " + note[:300] if note else "")
        return [{"role": "system", "content": sys}, {"role": "user", "content": user}]
    tr = a.get("transcript") or ""
    talky = (a.get("speech") or "none") != "none" or a.get("format") == "dialog" or (tr and "unavailable" not in tr and len(tr) > 40)
    sys = ("IDEAS. You are the funniest writer of a viral meme channel. The user loved a viral video and wants NEW videos in exactly "
           "the same presentation. Reference: " + json.dumps({k: a.get(k) for k in ("summary", "why_works", "structure_ru", "camera", "beats",
                                                                                    "top_text_pattern", "speech", "duration")}, ensure_ascii=False)
           + f". Generate 6 DIFFERENT, genuinely funny ideas in {lang_name} that keep the same presentation, length and humor mechanics, "
           "but with a new subject, situation and punchline. Mix: everyday relatable, absurd, work/family, animals acting like people. "
           "Each idea: a catchy caption in the reference caption pattern + 1-2 sentences what happens and the punchline. "
           + ("THE REFERENCE IS A DIALOGUE — the humor is in what characters SAY. Every idea MUST contain the actual dialogue: "
              "3-8 short lines in the same rhythm, tone and type of jokes as the reference lines (rude/street if the reference is rude), "
              "with a strong punchline line at the end. Reference speech for style only (never copy lines): " + (a.get("transcript") or "")[:900] + ". "
              if talky else "")
           + taste() + " Rate how funny/viral each one is 1-10 HONESTLY. No politics, no tragedies, no real celebrities. "
           'Return ONLY JSON {"ideas":[{"caption":"top caption","idea":"what happens, 1-2 sentences","lines":[{"who":"name","text":"line"}],'
           '"score":8,"why":"why it is funny, few words"}]} (lines = [] only if the reference has no speech)')
    user = "Make the ideas."
    if take and "situation" in take:
        user += " Keep the same kind of situation, but retell it with new twists."
    if (note or "").strip():
        user += " User wish (must follow): " + note.strip()[:300]
    if avoid:
        user += " Do NOT repeat these: " + " | ".join(avoid[-12:])
    if mat == "must":
        user += " Characters swear naturally (Russian mat) like in the reference."
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def joke_ideas_messages(jokes, lang, mat=None, avoid=None):
    lang_name = LANGS.get(lang, "Russian")
    sys = ("IDEAS. You are a head writer of a viral comedy channel that acts out jokes as short animated/realistic skits (like viral 'bee and beekeeper' reels). "
           "From the list of today's best human-written jokes pick the 6 FUNNIEST ones that work as a 15-40 second skit with dialogue. "
           "Skip anything political, ethnic, about tragedies or that needs reading to be funny. SKIP puns and wordplay (jokes built on a double meaning "
           "of a word) — they die on screen. Prefer jokes that are funny when ACTED: dumb logic said with a straight face, rude everyday dialogue, "
           "absurd situation, unexpected brutal honesty, a character who doesn't get it. For each: funny casting with contrast "
           "(animals acting like people, grannies, kids, office workers, objects...), place, and the dialogue lines. KEEP the joke's wording "
           "and especially the punchline almost exactly (it is proven funny), only trim and make it spoken. The punchline is the last line. "
           + COMEDY + taste() + (" Natural Russian mat is allowed and welcome." if mat == "must" else "")
           + f" Output language: {lang_name}. Rate 1-10 how hard people will laugh, honestly. "
           'Return ONLY JSON {"ideas":[{"caption":"short top caption or title","idea":"who, where, what happens - 1 sentence","lines":[{"who":"role","text":"line"}],"score":8,"why":"few words"}]}')
    user = "Today's jokes:\n" + "\n---\n".join(jokes[:45])
    if avoid:
        user += "\nAlready used, pick others: " + " | ".join(avoid[-12:])
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


def remix_frame_prompt(style, who, extra="", place=""):
    where = (f"Move the whole scene to a NEW location: {place}. Keep the same camera angle, framing, composition, distances and poses, "
             "but the background, furniture and props around are of the new location (keep objects the characters hold). "
             if place else "Keep the same room, background, lighting and props. ")
    return (f"Recreate THIS frame: same camera angle, framing and composition. {where}"
            f"Replace every person with: {who}. Each new character takes the exact place, pose, gesture and clothing role "
            f"of the person they replace (adapt clothes to the new character, keep props they hold). {STYLES[style]['prompt']}. "
            f"{extra} Remove ALL on-screen text, captions, subtitles, logos and watermarks. No text in the image.")
