"""Склейка ролика: нормализация клипов, субтитры (ASS), заголовок, водяной знак, звук."""
import difflib
import json
import re
import subprocess
from pathlib import Path

from .config import FONTS_DIR

W, H, FPS = 1080, 1920, 30


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg: " + (p.stderr or "")[-600:])
    return p


def duration(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True)
    try:
        return float(json.loads(p.stdout)["format"]["duration"])
    except Exception:
        return 0.0


def has_audio(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return bool(p.stdout.strip())


def speech_span(path, noise="-30dB", min_sil=0.25):
    """Начало и конец звучащей части (по тишине). None если звука нет."""
    if not has_audio(path):
        return None
    total = duration(path)
    p = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-af", f"silencedetect=n={noise}:d={min_sil}", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", p.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", p.stderr)]
    sils = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else total
        sils.append((s, e))
    if not sils:
        return (0.0, total)
    a, b = 0.0, total
    if sils[0][0] <= 0.05:
        a = sils[0][1]
    if sils[-1][1] >= total - 0.05:
        b = sils[-1][0]
    if b - a < 0.2:
        return None
    return (a, b)


def normalize(src, dst, start=0.0, end=None, target=None, mute=False, zoom=None):
    """Клип -> 1080x1920@30, стерео 48к. target: точная длина (обрезка или стоп-кадр)."""
    end = end if end is not None else duration(src)
    seg = max(0.3, end - start)
    out_len = target or seg
    pad = max(0.0, out_len - seg)
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1"
    if zoom == "tight":
        vf += f",scale={int(W * 1.08)}:{int(H * 1.08)},crop={W}:{H}"
    elif zoom == "push":
        n = max(1, int(seg * FPS))
        vf += (f",zoompan=z='min(1+0.16*on/{n}\\,1.16)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
               f":s={W}x{H}:fps={FPS},setsar=1")
    if pad > 0.01:
        vf += f",tpad=stop_mode=clone:stop_duration={pad:.3f}"
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{seg:.3f}", "-i", str(src)]
    if mute or not has_audio(src):
        cmd += ["-f", "lavfi", "-t", f"{out_len:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
                "-map", "0:v", "-map", "1:a"]
        af = None
    else:
        cmd += ["-map", "0:v", "-map", "0:a"]
        af = f"aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{out_len:.3f},afade=t=out:st={max(0, out_len - 0.06):.3f}:d=0.06"
    cmd += ["-vf", vf]
    if af:
        cmd += ["-af", af]
    cmd += ["-t", f"{out_len:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(dst)]
    run(cmd)
    return out_len


# ---------- тайминги слов ----------
_whisper = None


def audio16k(path):
    """Звук 16 кГц моно для распознавания речи — через ffmpeg (не зависит от версии PyAV)."""
    import numpy as np
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True, timeout=300)
    return np.frombuffer(p.stdout, dtype=np.int16).astype("float32") / 32768.0


def transcribe_words(path, lang="ru"):
    """Слова с таймингами из любого звука (для субтитров к оригинальной озвучке)."""
    m = _whisper_model()
    if not m:
        return []
    try:
        segs, _ = m.transcribe(audio16k(path), language=lang, word_timestamps=True, vad_filter=True)
        out = []
        for s in segs:
            for w in (s.words or []):
                t = w.word.strip()
                if t:
                    out.append((t, float(w.start), float(w.end)))
        return out
    except Exception:
        return []


def speech_words(path):
    """Сколько слов речи слышно в клипе (0 — речи нет). Для поиска «лишней» озвучки, которую придумало ИИ-видео."""
    m = _whisper_model()
    if not m or not has_audio(path):
        return 0
    try:
        segs, _ = m.transcribe(audio16k(path), vad_filter=True, condition_on_previous_text=False)
        n = 0
        for s in segs:
            if s.no_speech_prob < 0.6 and s.avg_logprob > -1.2:
                n += len(s.text.split())
        return n
    except Exception:
        return 0


def _whisper_model():
    global _whisper
    if _whisper is None:
        try:
            from faster_whisper import WhisperModel  # type: ignore
            _whisper = WhisperModel("base", device="cpu", compute_type="int8")
        except Exception:
            _whisper = False
    return _whisper


def _norm(w):
    return re.sub(r"[^\wа-яё]", "", w.lower().replace("ё", "е"))


def word_times(text, audio_path, span, lang):
    """Тайминги слов фразы: whisper (если есть) + выравнивание по тексту, иначе пропорционально."""
    words = text.split()
    if not words:
        return []
    a, b = span
    m = _whisper_model()
    if m:
        try:
            segs, _ = m.transcribe(audio16k(audio_path), language=lang, word_timestamps=True, vad_filter=False)
            rec = [(w.word.strip(), w.start, w.end) for s in segs for w in (s.words or [])]
            if rec:
                sm = difflib.SequenceMatcher(a=[_norm(w) for w in words], b=[_norm(r[0]) for r in rec], autojunk=False)
                times = [None] * len(words)
                for blk in sm.get_matching_blocks():
                    for k in range(blk.size):
                        times[blk.a + k] = (rec[blk.b + k][1], rec[blk.b + k][2])
                if sum(1 for t in times if t) >= max(1, len(words) // 2):
                    return _fill(words, times, a, b)
        except Exception:
            pass
    return _fill(words, [None] * len(words), a, b)


def _fill(words, times, a, b):
    # пропорциональная раскладка для пропусков, с опорой на найденные точки
    weights = [len(w) + 2 for w in words]
    res = list(times)
    i = 0
    n = len(words)
    while i < n:
        if res[i] is not None:
            i += 1
            continue
        j = i
        while j < n and res[j] is None:
            j += 1
        left = res[i - 1][1] if i > 0 else a
        right = res[j][0] if j < n else b
        if right <= left:
            right = left + 0.25 * (j - i)
        tot = sum(weights[i:j])
        t = left
        for k in range(i, j):
            d = (right - left) * weights[k] / tot
            res[k] = (t, t + d)
            t += d
        i = j
    return [(w, max(a, s), min(max(e, s + 0.12), b + 0.4)) for w, (s, e) in zip(words, res)]


# ---------- ASS ----------
def _ts(t):
    t = max(0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _esc(t):
    return t.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _wrap(text, max_chars):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return "\\N".join(lines)


def build_ass(path, total, top_text, sub_events, mode, handle="", wm_pos="bottom", wm_opacity=0.55):
    """sub_events: список (word, start, end, speaker_idx)."""
    alpha = f"&H{int(255 * (1 - wm_opacity)):02X}&"
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Top,KadroTitle,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,7,0,8,36,36,140,1
Style: Word,KadroCaps,165,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,1,0,1,6,4,2,60,60,420,1
Style: Phrase,KadroCaps,104,&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,0,0,0,0,100,100,0,0,1,6,3,2,50,50,330,1
Style: Mark,KadroSub,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,1,0,1,2,0,2,40,40,150,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    top_text = __import__("re").sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2300-\u23FF\uFE0F\u200D]+", "", top_text or "").strip()
    if top_text:
        wrapped = _wrap(_esc(top_text), 22)
        longest = max(len(x) for x in wrapped.split("\\N"))
        fs = max(64, min(118, int(1000 / (longest * 0.42))))
        ev.append(f"Dialogue: 2,{_ts(0)},{_ts(total)},Top,,0,0,0,,{{\\fs{fs}}}{wrapped}")
    if mode == "word":
        for w, s, e, _ in sub_events:
            txt = _esc(w.upper())
            ev.append(f"Dialogue: 1,{_ts(s)},{_ts(e)},Word,,0,0,0,,{{\\fscx118\\fscy118\\t(0,90,\\fscx100\\fscy100)}}{txt}")
    elif mode == "phrase":
        # группы по 1–4 слова, разрыв на знаках препинания и смене говорящего
        groups, cur = [], []
        for item in sub_events:
            if cur and (len(cur) >= 4 or item[3] != cur[-1][3] or len(" ".join(x[0] for x in cur + [item])) > 22):
                groups.append(cur)
                cur = []
            cur.append(item)
            if re.search(r"[.,!?…:;—]$", item[0]):
                groups.append(cur)
                cur = []
        if cur:
            groups.append(cur)
        for gi, g in enumerate(groups):
            s = g[0][1]
            e = g[-1][2]
            if gi + 1 < len(groups):
                e = min(max(e, s + 0.35), groups[gi + 1][0][1])
            txt = _wrap(_esc(" ".join(x[0] for x in g).upper()), 20)
            ev.append(f"Dialogue: 1,{_ts(s)},{_ts(e)},Phrase,,0,0,0,,{{\\fad(40,0)\\fscx108\\fscy108\\t(0,80,\\fscx100\\fscy100)}}{txt}")
    if handle:
        mv = 150 if wm_pos == "bottom" else 0
        al = "\\an2" if wm_pos == "bottom" else "\\an8"
        pos = "" if wm_pos == "bottom" else "\\pos(540,300)"
        ev.append(f"Dialogue: 0,{_ts(0)},{_ts(total)},Mark,,0,0,{mv},,{{{al}{pos}\\1a{alpha}\\3a{alpha}}}{_esc(handle)}")
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def concat(parts, dst):
    lst = Path(dst).with_suffix(".txt")
    lst.write_text("".join(f"file '{Path(p).resolve()}'\n" for p in parts))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dst)])
    lst.unlink(missing_ok=True)


def is_silent(path):
    p = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-af", "volumedetect", "-vn", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.search(r"max_volume: (-?[\d.]+|-inf) dB", p.stderr)
    if not m or m.group(1) == "-inf":
        return True
    return float(m.group(1)) < -70


def finalize(video, ass_path, dst, logo=None, wm_pos="bottom", wm_opacity=0.55, narration=None, bed_volume=1.0,
             music=None, music_volume=0.14, sfx=None):
    inputs = ["-i", str(video)]
    fc = []
    vlast = "0:v"
    fontsdir = str(FONTS_DIR).replace(":", "\\:")
    assp = str(ass_path).replace(":", "\\:").replace("'", "\\'")
    if logo and Path(logo).exists():
        inputs += ["-i", str(logo)]
        y = "H-h-235" if wm_pos == "bottom" else "190"
        fc.append(f"[1:v]scale=150:-1,format=rgba,colorchannelmixer=aa={wm_opacity}[lg]")
        fc.append(f"[{vlast}][lg]overlay=(W-w)/2:{y}[v1]")
        vlast = "v1"
    fc.append(f"[{vlast}]ass='{assp}':fontsdir='{fontsdir}'[v]")
    a_in = "0:a"
    idx = 2 if (logo and Path(logo).exists()) else 1
    if narration:
        inputs += ["-i", str(narration)]
        fc.append(f"[0:a]volume={bed_volume}[bed];[{idx}:a]aresample=48000,aformat=channel_layouts=stereo[nar];"
                  f"[bed][nar]amix=inputs=2:duration=first:normalize=0[mix]")
        a_in = "mix"
        idx += 1
    silent = not narration and is_silent(video)
    if music and Path(music).exists():
        total = duration(video)
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f},"
                  f"afade=t=in:d=0.4,afade=t=out:st={max(0, total - 1.2):.3f}:d=1.2,volume={music_volume:.3f}[mus]")
        if silent:
            fc.append("[mus]anull[mix2]")
        else:
            # музыка приглушается под речью
            fc.append(f"[{a_in}]asplit=2[sp1][sp2];[mus][sp1]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=350[duck];"
                      f"[sp2][duck]amix=inputs=2:duration=first:normalize=0[mix2]")
        a_in = "mix2"
        silent = False
        idx += 1
    sfx = [(pth, at) for pth, at in (sfx or []) if pth and Path(pth).exists()]
    if sfx:
        labels = []
        for k, (pth, at) in enumerate(sfx):
            inputs += ["-i", str(pth)]
            fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.75,adelay={int(max(0, at) * 1000)}:all=1[fx{k}]")
            labels.append(f"[fx{k}]")
            idx += 1
        fc.append(f"[{a_in}]{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:normalize=0[mix3]")
        a_in = "mix3"
        silent = False
    if not silent:
        fc.append(f"[{a_in}]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
    else:
        fc.append(f"[{a_in}]anull[a]")
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         "-c:a", "aac", "-b:a", "192k", str(dst)])


def cover(video, dst, at=0.5):
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=540:-1", "-q:v", "4", str(dst)])


def concat_audio(parts, dst):
    """parts: [(path|None, length)] -> один wav с паузами."""
    inputs, fc = [], []
    for i, (p, ln) in enumerate(parts):
        if p:
            inputs += ["-i", str(p)]
        else:
            inputs += ["-f", "lavfi", "-t", f"{ln:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        fc.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{ln:.3f}[a{i}]")
    fc.append("".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]")
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "[out]", str(dst)])


def kenburns(img, dst, secs, variant=0):
    """Картинка с движением: плавный наезд/панорама по кадру — локально и бесплатно."""
    n = max(2, int(secs * FPS))
    moves = [
        ("1+0.14*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),          # наезд в центр
        ("1.14-0.14*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),       # отъезд
        ("1.12", "(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"),                # панорама вправо
        ("1.12", "(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)"),            # панорама влево
        ("1+0.1*on/{n}", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/{n})"),     # наезд снизу вверх
    ]
    z, x, y = [m.replace("{n}", str(n)) for m in moves[variant % len(moves)]]
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(img), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
         "-vf", vf, "-t", f"{secs:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
         "-shortest", str(dst)])
    return dst


def reframe(src, dst, ratio):
    """Версия 16:9 или 1:1 из готового вертикального ролика: размытый фон + исходник по центру, без новой генерации."""
    w, h = {"16:9": (1920, 1080), "1:1": (1080, 1080)}[ratio]
    fc = (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=28:2,eq=brightness=-0.08[bg];"
          f"[0:v]scale=-2:{h}[fg];[bg][fg]overlay=(W-w)/2:0,setsar=1,format=yuv420p[v]")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter_complex", fc, "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", "-movflags", "+faststart", str(dst)])
    return dst
