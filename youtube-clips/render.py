#!/usr/bin/env python3
"""Render a fun vertical (1080x1920) Thai comedy clip from an episode JSON.

Usage: python3 render.py episodes/ep001.json [--out out_dir] [--seconds 105]

Episode JSON:
{
  "number": 1,
  "title": "...",            # on-screen + YouTube title
  "description": "...",
  "tags": ["..."],
  "lines": [ {"who": "bit"|"bibi", "text": "...", "punch": false, "pop": "ปึ้ง!"} ]
}
Needs: ffmpeg, espeak-ng (Thai voice), pythainlp, Pillow, numpy.
"""
import argparse, json, math, os, random, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from pythainlp.tokenize import word_tokenize

W, H, FPS, SR = 1080, 1920, 24, 22050
VOICELESS = True
FONT_DIR = "/usr/share/fonts/opentype/tlwg"

def font(size, name="Sawasdee-Bold.otf"):
    for n in (name, "Waree-Bold.otf", "Loma-Bold.otf"):
        p = os.path.join(FONT_DIR, n)
        if os.path.exists(p):
            return ImageFont.truetype(p, size, layout_engine=ImageFont.Layout.RAQM)
    return ImageFont.load_default()

CHARS = {
    "bit":  {"name": "บิต",  "voice": "th+m3", "pitch": 35, "color": (64, 170, 255), "x": 300},
    "bibi": {"name": "บีบี้", "voice": "th+f4", "pitch": 75, "color": (255, 110, 170), "x": 780},
}
BGS = [((255, 214, 92), (255, 150, 80)), ((140, 230, 200), (70, 160, 230)),
       ((200, 170, 255), (255, 140, 200)), ((255, 240, 150), (120, 220, 150))]

# ---------------- audio ----------------
def tts(text, who, speed, path):
    c = CHARS[who]
    subprocess.run(["espeak-ng", "-v", c["voice"], "-p", str(c["pitch"]), "-s", str(speed),
                    "-a", "180", "-w", path, text], check=True)
    with wave.open(path) as w:
        sr = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    if sr != SR:
        a = np.interp(np.linspace(0, len(a), int(len(a) * SR / sr), endpoint=False), np.arange(len(a)), a)
    return a

def boing(dur=0.45):
    t = np.linspace(0, dur, int(SR * dur), False)
    f = 300 + 500 * np.exp(-t * 6) * np.sin(2 * np.pi * 9 * t)
    return 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4)

def music(total, seed):
    rng = random.Random(seed)
    bpm = 118; beat = 60 / bpm
    scale = [0, 2, 4, 7, 9, 12, 14]
    root = rng.choice([57, 60, 62, 55])
    prog = rng.choice([[0, 5, 3, 4], [0, 3, 4, 3], [0, 4, 5, 3]])
    deg = [0, 2, 4, 5, 7, 9, 11]
    out = np.zeros(int(total * SR) + SR)
    mel = [rng.choice(scale) for _ in range(16)]
    def note(m, d, vol, kind):
        t = np.linspace(0, d, int(SR * d), False); f = 440 * 2 ** ((m - 69) / 12)
        if kind == "sq": w = np.sign(np.sin(2 * np.pi * f * t)) * 0.5
        elif kind == "tri": w = 2 * np.abs(2 * ((f * t) % 1) - 1) - 1
        else: w = np.sin(2 * np.pi * f * t)
        return vol * w * np.minimum(1, np.exp(-t * 3) + 0.15) * np.minimum(1, (d - t) * 40)
    i = 0; t0 = 0.0
    while t0 < total:
        bar = (i // 8) % 4; chord = root + deg[prog[bar]]
        s = int(t0 * SR)
        def add(x):
            e = min(len(out), s + len(x)); out[s:e] += x[:e - s]
        add(note(chord - 12, beat / 2, 0.22, "tri"))
        if i % 2 == 0: add(note(chord + mel[i % 16], beat / 2, 0.07, "sq"))
        if i % 4 == 0:  # kick
            tt = np.linspace(0, .15, int(SR * .15), False); add(0.35 * np.sin(2 * np.pi * (60 + 120 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 20))
        if i % 4 == 2:  # snare-ish
            tt = np.linspace(0, .1, int(SR * .1), False); add(0.08 * np.random.randn(len(tt)) * np.exp(-tt * 30))
        i += 1; t0 += beat / 2
    return out[: int(total * SR)]

# ---------------- timing ----------------
def blip(dur=0.12):
    t = np.linspace(0, dur, int(SR * dur), False)
    return 0.18 * np.sin(2 * np.pi * (900 + 1200 * t / dur) * t) * np.exp(-t * 25)

def build_timeline_silent(ep, seconds):
    """No voice-over: each line stays on screen for a reading time proportional to its length."""
    intro, outro, gap = 2.5, 6.0, 0.3
    budget = seconds - intro - outro - gap * len(ep["lines"])
    weights = [max(len(l["text"]), 18) for l in ep["lines"]]
    per = budget / sum(weights)
    t = intro; tl = []
    for l, w in zip(ep["lines"], weights):
        d = w * per
        tl.append({**l, "start": t, "end": t + d, "audio": np.zeros(int(d * SR))}); t += d + gap
    return tl, min(len(l["text"]) / (w * per) for l, w in zip(ep["lines"], weights))

def build_timeline(ep, seconds, tmp):
    intro, outro, gap = 2.5, 6.0, 0.35
    budget = seconds - intro - outro
    speed = 155
    for _ in range(8):
        clips = [tts(l["text"], l["who"], speed, os.path.join(tmp, f"l{i}.wav")) for i, l in enumerate(ep["lines"])]
        speech = sum(len(c) for c in clips) / SR + gap * len(clips)
        if speech <= budget or speed >= 230: break
        speed = int(speed * speech / budget) + 3
    extra = max(0.0, budget - speech) / max(1, len(clips))
    extra = min(extra, 1.5)  # don't make awkward silences; remaining time goes to outro
    t = intro; tl = []
    for l, c in zip(ep["lines"], clips):
        d = len(c) / SR
        tl.append({**l, "start": t, "end": t + d, "audio": c}); t += d + gap + extra
    return tl, speed

def mix_audio(tl, seconds, seed):
    n = int(seconds * SR); voice = np.zeros(n); sfx = np.zeros(n)
    for s in tl:
        a = int(s["start"] * SR); e = min(n, a + len(s["audio"])); voice[a:e] += s["audio"][: e - a]
        if s.get("punch"):
            pass
        if VOICELESS:
            b = blip(); a = int(s["start"] * SR); sfx[a:a + len(b)] += b[: n - a]
        if s.get("punch"):
            b = boing(); a2 = int(s["end"] * SR) + 1000; e2 = min(n, a2 + len(b)); sfx[a2:e2] += b[: e2 - a2]
    bgm = music(seconds, seed)
    env = np.convolve(np.abs(voice), np.ones(2000) / 2000, mode="same")
    duck = 1 - 0.6 * np.clip(env * 12, 0, 1)
    mix = voice * 1.0 + bgm * duck * (0.9 if VOICELESS else 0.55) + sfx
    mix /= max(1.0, np.max(np.abs(mix)) / 0.95)
    return mix, voice

# ---------------- drawing ----------------
def grad(c1, c2):
    y = np.linspace(0, 1, H)[:, None, None]
    arr = (np.array(c1)[None, None] * (1 - y) + np.array(c2)[None, None] * y).astype(np.uint8)
    return Image.fromarray(np.repeat(arr, W, axis=1), "RGB")

def wrap(text, f, maxw, draw):
    raw = word_tokenize(text, engine="newmm"); words = []
    i = 0
    while i < len(raw):  # keep numbers glued to the following unit word ("1 เมตร", "2,000 ปี")
        w = raw[i]
        if w.strip().replace(",", "").replace(".", "").isdigit() and i + 2 < len(raw) and raw[i + 1] == " ":
            w = w + " " + raw[i + 2]; i += 2
        words.append(w); i += 1
    lines = [""]
    for w in words:
        trial = lines[-1] + w
        if draw.textlength(trial, font=f) > maxw and lines[-1].strip() and any(ch.isalnum() for ch in w):
            lines.append(w.lstrip())
        else:
            lines[-1] = trial
    return [l.strip() for l in lines if l.strip()]

def robot(d, key, t, talking, amp, active):
    c = CHARS[key]; x = c["x"]; base = 960
    bounce = (math.sin(t * 9) * 14 if talking else math.sin(t * 2 + x) * 5)
    scale = 1.08 if active else 0.95
    y = base + bounce; s = 205 * scale
    col = c["color"] if active else tuple(int(v * .8 + 40) for v in c["color"])
    # antenna
    d.line([x, y - s - 70, x, y - s], fill=(60, 60, 80), width=10)
    d.ellipse([x - 22, y - s - 100, x + 22, y - s - 56], fill=(255, 80, 80) if talking else (255, 200, 80))
    # body + head
    d.rounded_rectangle([x - s * .7, y + s * .95, x + s * .7, y + s * 1.9], 40, fill=col, outline=(40, 40, 60), width=8)
    d.rounded_rectangle([x - s, y - s, x + s, y + s * .9], 60, fill=col, outline=(40, 40, 60), width=10)
    d.rounded_rectangle([x - s * .8, y - s * .75, x + s * .8, y + s * .65], 40, fill=(30, 35, 60))
    blink = (t * 1.3 + x / 400) % 4 < 0.12
    for ex in (-s * .38, s * .38):
        if blink: d.rectangle([x + ex - 34, y - 45, x + ex + 34, y - 35], fill=(120, 255, 230))
        else: d.ellipse([x + ex - 36, y - 80, x + ex + 36, y], fill=(120, 255, 230))
    mo = 8 + amp * 110 if talking else 8
    d.rounded_rectangle([x - 70, y + 50 - mo / 2 + 30, x + 70, y + 50 + mo / 2 + 30], 20, fill=(255, 120, 140))
    nf = font(56)
    d.text((x, y + s * 2.2), c["name"], font=nf, fill=(40, 40, 60), anchor="mm", stroke_width=6, stroke_fill=(255, 255, 255))

def render(ep, out_dir, seconds):
    os.makedirs(out_dir, exist_ok=True)
    tag = f"ep{int(ep['number']):03d}"
    with tempfile.TemporaryDirectory() as tmp:
        tl, speed = build_timeline_silent(ep, seconds) if VOICELESS else build_timeline(ep, seconds, tmp)
        mix, voice = mix_audio(tl, seconds, ep["number"])
        wav = os.path.join(tmp, "mix.wav")
        with wave.open(wav, "w") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
        hop = SR // FPS
        env = np.array([np.sqrt(np.mean(voice[i:i + hop] ** 2)) if i < len(voice) else 0 for i in range(0, int(seconds * SR), hop)])
        env = np.clip(env * 6, 0, 1)
        bgs = [grad(*b) for b in BGS]
        tf, sf, bf, pf = font(86 if VOICELESS else 78), font(64), font(110), font(150)
        out = os.path.join(out_dir, f"{tag}.mp4")
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                               "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", str(seconds), "-shortest",
                               "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        wrap_cache = {}
        tsz = 64
        while tsz > 30 and ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(ep["title"], font=font(tsz)) > W - 140: tsz -= 2
        title_font = font(tsz)
        nframes = int(seconds * FPS)
        outro_start = max(tl[-1]["end"] + 0.6, seconds - 6)
        for fi in range(nframes):
            t = fi / FPS
            cur = next((i for i, s in enumerate(tl) if s["start"] - 0.25 <= t < (tl[i + 1]["start"] - 0.25 if i + 1 < len(tl) else s["end"] + 0.6)), None)
            img = bgs[(cur or 0) % len(bgs)].copy(); d = ImageDraw.Draw(img)
            # floating confetti dots
            rng = random.Random(7)
            for k in range(26):
                cx = (rng.random() * W + t * (20 + 40 * rng.random())) % W; cy = (rng.random() * H - t * (40 + 60 * rng.random())) % H
                r = 8 + rng.random() * 16; d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255))
            # title banner
            d.rounded_rectangle([40, 110, W - 40, 330], 50, fill=(255, 255, 255), outline=(40, 40, 60), width=8)
            d.text((W / 2, 175), f"บิต & บีบี้  EP.{ep['number']}", font=sf, fill=(255, 90, 120), anchor="mm")
            d.text((W / 2, 262), ep["title"], font=title_font, fill=(40, 40, 60), anchor="mm")
            if t < 2.5:  # intro pop
                k = min(1, t / 0.4); sz = int(40 + 110 * k)
                d.text((W / 2, 560), "เริ่มแล้ว!!", font=font(sz), fill=(255, 255, 255), anchor="mm", stroke_width=10, stroke_fill=(40, 40, 60))
            seg = tl[cur] if cur is not None else None
            talking_key = seg["who"] if seg and seg["start"] <= t < seg["end"] else None
            for key in CHARS:
                robot(d, key, t, talking_key == key, (0.5 + 0.5 * abs(math.sin(t * 11)) if VOICELESS else env[min(fi, len(env) - 1)]), seg is not None and seg["who"] == key)
            if seg and t < outro_start:
                if seg.get("pop") and t > seg["end"] - 0.2:
                    k = min(1, (t - seg["end"] + 0.2) / 0.25)
                    d.text((W / 2, 520), seg["pop"], font=font(int(60 + 100 * k)), fill=(255, 230, 0), anchor="mm", stroke_width=12, stroke_fill=(200, 40, 60))
                key = (cur,)
                if key not in wrap_cache: wrap_cache[key] = wrap(seg["text"], tf, W - 160, d)
                lines = wrap_cache[key][:4]
                top = 1680 - len(lines) * 45
                col = CHARS[seg["who"]]["color"]
                d.rounded_rectangle([40, top - 70, W - 40, top + len(lines) * 98 + 10], 40, fill=(255, 255, 255), outline=col, width=12)
                for j, ln in enumerate(lines):
                    d.text((W / 2, top + j * 98), ln, font=tf, fill=(30, 30, 50), anchor="mm")
            if t >= outro_start:
                d.rounded_rectangle([60, 380, W - 60, 720], 60, fill=(255, 60, 90), outline=(255, 255, 255), width=10)
                pulse = 1 + 0.06 * math.sin(t * 8)
                d.text((W / 2, 500), "กดติดตาม!", font=font(int(120 * pulse)), fill=(255, 255, 255), anchor="mm")
                d.text((W / 2, 640), "มีคลิปใหม่ทุกวัน 8 โมงเช้า", font=font(64), fill=(255, 255, 255), anchor="mm")
            ff.stdin.write(img.tobytes())
        ff.stdin.close(); ff.wait()
        # thumbnail
        th = grad(*BGS[ep["number"] % len(BGS)]).resize((1280, 720)); d = ImageDraw.Draw(th)
        for key, x in (("bit", 230), ("bibi", 1050)):
            c = CHARS[key]; d.rounded_rectangle([x - 150, 260, x + 150, 560], 50, fill=c["color"], outline=(40, 40, 60), width=10)
            d.ellipse([x - 90, 340, x - 30, 400], fill=(30, 35, 60)); d.ellipse([x + 30, 340, x + 90, 400], fill=(30, 35, 60))
            d.rounded_rectangle([x - 60, 450, x + 60, 500], 20, fill=(255, 120, 140))
        tsz = 110
        while True:
            thumb_lines = wrap(ep.get("thumb", ep["title"]), font(tsz), 480, d)[:3]
            if tsz <= 50 or max(d.textlength(l, font=font(tsz)) for l in thumb_lines) <= 480: break
            tsz -= 6
        for j, ln in enumerate(thumb_lines):
            d.text((640, 360 - (len(thumb_lines) - 1) * tsz // 2 + j * tsz), ln, font=font(tsz), fill=(255, 255, 255), anchor="mm", stroke_width=12, stroke_fill=(40, 40, 60))
        th.save(os.path.join(out_dir, f"{tag}_thumbnail.png"))
        with open(os.path.join(out_dir, f"{tag}_youtube.txt"), "w") as f:
            f.write(f"ชื่อคลิป:\n{ep['title']} | บิต & บีบี้ EP.{ep['number']}\n\nคำอธิบาย:\n{ep['description']}\n\n"
                    f"แท็ก:\n{', '.join(ep['tags'])}\n\n" + " ".join('#' + x.replace(' ', '') for x in ep['tags'][:5]) + "\n")
        if VOICELESS: print(f"rendered {out} (no voice; fastest line needs reading {speed:.1f} chars/s, keep <= 14; lines end {tl[-1]['end']:.1f}s of {seconds}s)"); return out
        print(f"rendered {out} (tts speed {speed}, speech ends {tl[-1]['end']:.1f}s of {seconds}s)")
        return out

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("episode"); ap.add_argument("--out", default="output"); ap.add_argument("--seconds", type=float, default=105)
    ap.add_argument("--voice", action="store_true", help="add robot voice-over (default: no voice, music + subtitles only)")
    a = ap.parse_args(); VOICELESS = not a.voice
    render(json.load(open(a.episode, encoding="utf-8")), a.out, a.seconds)
