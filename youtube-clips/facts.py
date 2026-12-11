#!/usr/bin/env python3
"""Render a "เรื่องจริงไม่น่าเชื่อ" (amazing true facts) vertical clip, no voice-over.

Usage: python3 facts.py facts/ep004.json [--out output] [--seconds 105]

JSON:
{
  "number": 4,
  "title": "5 เรื่องจริงไม่น่าเชื่อ เกี่ยวกับสัตว์",   # on-screen + YouTube title
  "hook": "ข้อ 5 คนส่วนใหญ่ไม่เคยรู้!",              # intro line
  "thumb": "ปลาหมึกมี 3 หัวใจ!?",                     # thumbnail text
  "thumb_emoji": "🐙",
  "question": "ข้อไหนว้าวที่สุด? คอมเมนต์เลข 1-5",     # outro call to comment
  "description": "...", "tags": ["..."],
  "facts": [ {"emoji": "🐙", "headline": "ปลาหมึกยักษ์มี 3 หัวใจ", "detail": "..."} ]   # 5 facts
}
"""
import argparse, json, math, os, random, subprocess, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from render import font, wrap, music, boing, W, H, FPS, SR

EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
PALETTE = [((30, 30, 80), (120, 40, 160), (255, 210, 60)), ((10, 60, 90), (20, 150, 160), (255, 120, 90)),
           ((70, 20, 60), (220, 70, 110), (120, 240, 220)), ((20, 50, 40), (40, 150, 90), (255, 230, 90)),
           ((40, 30, 90), (60, 110, 220), (255, 150, 220))]
_emoji_cache = {}

def emoji_img(ch, size):
    key = (ch, size)
    if key not in _emoji_cache:
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
        try:
            ImageDraw.Draw(im).text((80, 80), ch, font=ImageFont.truetype(EMOJI_FONT, 109), embedded_color=True, anchor="mm")
        except OSError:
            ImageDraw.Draw(im).text((80, 80), "?", font=font(110), fill="white", anchor="mm")
        bbox = im.getbbox() or (0, 0, 160, 160)
        bw, bh = max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1]); sc = size / max(bw, bh)
        _emoji_cache[key] = im.crop(bbox).resize((max(1, int(bw * sc)), max(1, int(bh * sc))), Image.LANCZOS)
    return _emoji_cache[key]

def grad(c1, c2):
    y = np.linspace(0, 1, H)[:, None, None]
    return Image.fromarray(np.repeat((np.array(c1) * (1 - y) + np.array(c2) * y).astype(np.uint8), W, axis=1), "RGB")

def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3
def back(x):
    x = max(0.0, min(1.0, x)); c = 1.7
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2

def tone(f0, f1, dur, vol):
    t = np.linspace(0, dur, int(SR * dur), False)
    return vol * np.sin(2 * np.pi * np.cumsum(np.linspace(f0, f1, len(t))) / SR) * np.exp(-t * 6)

def whoosh(dur=0.5):
    n = int(SR * dur); x = np.random.randn(n); k = np.linspace(0, 1, n)
    x = np.convolve(x, np.ones(30) / 30, mode="same")
    return 0.5 * x * np.sin(np.pi * k) ** 2

def layout(ep, seconds):
    intro, outro = 4.0, 7.0
    per = (seconds - intro - outro) / len(ep["facts"])
    return intro, per, seconds - outro

def build_audio(ep, seconds):
    n = int(seconds * SR); intro, per, outro_t = layout(ep, seconds)
    sfx = np.zeros(n + SR * 2)
    def put(x, t): a = int(t * SR); sfx[a:a + len(x)] += x
    put(boing(), 0.3)
    for i in range(len(ep["facts"])):
        t0 = intro + i * per
        put(whoosh(), t0 - 0.15); put(tone(880, 1320, 0.35, 0.25), t0 + 0.9); put(tone(1320, 1760, 0.3, 0.18), t0 + 1.0)
    put(boing(), outro_t + 0.2)
    bgm = music(seconds, ep["number"] * 7 + 3)
    mix = bgm * 0.85 + sfx[:n]
    return mix / max(1.0, np.max(np.abs(mix)) / 0.95)

def text_center(d, xy, txt, f, fill, stroke=0, sfill=(0, 0, 0)):
    d.text(xy, txt, font=f, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=sfill)

def draw_frame(ep, t, seconds, bgs, cache):
    intro, per, outro_t = layout(ep, seconds)
    nf = len(ep["facts"])
    idx = int((t - intro) // per) if intro <= t < outro_t else None
    pal = PALETTE[(idx if idx is not None else ep["number"]) % len(PALETTE)]
    img = bgs[(idx if idx is not None else ep["number"]) % len(bgs)].copy()
    d = ImageDraw.Draw(img, "RGBA")
    # rotating light rays
    cx, cy = W / 2, 760
    for k in range(12):
        a = t * 0.25 + k * math.pi / 6
        pts = [(cx, cy), (cx + 1600 * math.cos(a - 0.12), cy + 1600 * math.sin(a - 0.12)), (cx + 1600 * math.cos(a + 0.12), cy + 1600 * math.sin(a + 0.12))]
        d.polygon(pts, fill=(255, 255, 255, 18))
    # sparkles
    rng = random.Random(3)
    for k in range(30):
        x = rng.random() * W; y = (rng.random() * H - t * (15 + 30 * rng.random())) % H
        r = 3 + 6 * (0.5 + 0.5 * math.sin(t * 3 + k)); d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 140))
    # header
    d.rounded_rectangle([50, 90, W - 50, 300], 44, fill=(0, 0, 0, 110))
    text_center(d, (W / 2, 150), f"รู้แล้วว้าว! EP.{ep['number']}", font(60), pal[2])
    tf = cache.setdefault("title_font", None)
    if tf is None:
        sz = 66
        while sz > 34 and d.textlength(ep["title"], font=font(sz)) > W - 150: sz -= 2
        tf = cache["title_font"] = font(sz)
    text_center(d, (W / 2, 240), ep["title"], tf, (255, 255, 255))

    if t < intro:
        k = back(t / 0.6)
        em = emoji_img(ep.get("thumb_emoji", ep["facts"][0]["emoji"]), max(10, int(380 * k)))
        img.paste(em, (int(W / 2 - em.width / 2), int(820 - em.height / 2 + 15 * math.sin(t * 4))), em)
        text_center(d, (W / 2, 1180), "รู้หรือไม่...?", font(int(40 + 90 * back((t - 0.4) / 0.5))), (255, 255, 255), 10, (0, 0, 0))
        if t > 1.2:
            lines = wrap(ep["hook"], font(72), W - 160, d)
            for j, ln in enumerate(lines[:2]):
                text_center(d, (W / 2, 1360 + j * 95), ln, font(72), pal[2], 8, (0, 0, 0))
    elif idx is not None:
        f = ep["facts"][idx]; lt = t - intro - idx * per
        # number badge
        k = back(lt / 0.5); r = 95 * k
        d.ellipse([W / 2 - r, 420 - r, W / 2 + r, 420 + r], fill=pal[2] + (255,), outline=(255, 255, 255), width=8)
        if k > 0.3: text_center(d, (W / 2, 420), f"#{idx + 1}", font(int(100 * k)), (30, 30, 40))
        # emoji
        ek = back((lt - 0.3) / 0.6)
        if ek > 0.02:
            em = emoji_img(f["emoji"], max(10, int(330 * ek)))
            img.paste(em, (int(W / 2 - em.width / 2), int(780 - em.height / 2 + 12 * math.sin(lt * 3))), em)
        # headline
        hk = back((lt - 0.9) / 0.5)
        if hk > 0:
            key = ("h", idx)
            if key not in cache:
                sz = 92
                while True:
                    lines = wrap(f["headline"], font(sz), W - 180, d)
                    orphan = len(lines) >= 2 and len(lines[-1].strip()) <= 4
                    if (len(lines) <= 2 and not orphan) or sz <= 56: break
                    sz -= 6
                cache[key] = (lines[:3], sz)
            lines, sz = cache[key]
            hf = font(max(10, int(sz * hk)))
            for j, ln in enumerate(lines):
                text_center(d, (W / 2, 1085 + j * (sz + 18) - (len(lines) - 1) * (sz + 18) / 2), ln, hf, (255, 255, 255), 10, (0, 0, 0))
        # detail card, words revealed progressively
        if lt > 2.2:
            key = ("d", idx)
            if key not in cache:
                mw = W - 200
                lines = wrap(f["detail"], font(60), mw, d)
                while len(lines) >= 2 and len(lines[-1].strip()) <= 6 and mw > W - 420:
                    mw -= 30; cand = wrap(f["detail"], font(60), mw, d)
                    if len(cand) > len(lines) + 1: break
                    lines = cand
                cache[key] = lines[:5]
            lines = cache[key]
            top = 1290; bh = 40 + len(lines) * 80
            a = ease((lt - 2.2) / 0.4)
            d.rounded_rectangle([60, top + 30 * (1 - a), W - 60, top + bh + 30 * (1 - a)], 40, fill=(255, 255, 255, int(235 * a)))
            total = sum(len(l) for l in lines); shown = int(total * min(1, (lt - 2.4) / max(1.0, per * 0.33)))
            for j, ln in enumerate(lines):
                vis = ln[:max(0, shown)]; shown -= len(ln)
                if vis: d.text((100, top + 60 + j * 80), vis, font=font(60), fill=(30, 30, 50), anchor="lm")
        # progress bar
        p = lt / per
        d.rounded_rectangle([100, 1800, W - 100, 1830], 15, fill=(0, 0, 0, 90))
        d.rounded_rectangle([100, 1800, 100 + (W - 200) * p, 1830], 15, fill=pal[2] + (255,))
        text_center(d, (W / 2, 1760), f"{idx + 1} / {nf}", font(44), (255, 255, 255))
    else:
        lt = t - outro_t
        k = back(lt / 0.6)
        d.rounded_rectangle([70, 420, W - 70, 820], 60, fill=(255, 60, 90, 255), outline=(255, 255, 255), width=10)
        text_center(d, (W / 2, 560), "กดติดตาม!", font(int(10 + 120 * k * (1 + 0.05 * math.sin(lt * 8)))), (255, 255, 255))
        text_center(d, (W / 2, 710), "เรื่องจริงไม่น่าเชื่อ ทุกวัน 8 โมงเช้า", font(54), (255, 255, 255))
        if lt > 0.6:
            lines = wrap(ep["question"], font(78), W - 160, d)
            for j, ln in enumerate(lines[:3]):
                text_center(d, (W / 2, 1100 + j * 105), ln, font(78), (255, 255, 255), 10, (0, 0, 0))
            em = emoji_img("💬", 220); img.paste(em, (int(W / 2 - 110), int(1430 + 15 * math.sin(lt * 5))), em)
    return img

def render(ep, out_dir, seconds):
    os.makedirs(out_dir, exist_ok=True); tag = f"facts{int(ep['number']):03d}"
    mix = build_audio(ep, seconds)
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "mix.wav")
        with wave.open(wav, "w") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
        out = os.path.join(out_dir, f"{tag}.mp4")
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                               "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", str(seconds),
                               "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        bgs = [grad(p[0], p[1]) for p in PALETTE]; cache = {}
        for fi in range(int(seconds * FPS)):
            ff.stdin.write(draw_frame(ep, fi / FPS, seconds, bgs, cache).convert("RGB").tobytes())
        ff.stdin.close(); ff.wait()
    # thumbnail 1280x720
    p = PALETTE[ep["number"] % len(PALETTE)]
    th = grad(p[0], p[1]).resize((1280, 720)); d = ImageDraw.Draw(th, "RGBA")
    for k in range(12):
        a = k * math.pi / 6
        d.polygon([(330, 380), (330 + 1500 * math.cos(a - .12), 380 + 1500 * math.sin(a - .12)), (330 + 1500 * math.cos(a + .12), 380 + 1500 * math.sin(a + .12))], fill=(255, 255, 255, 22))
    em = emoji_img(ep.get("thumb_emoji", ep["facts"][0]["emoji"]), 440); th.paste(em, (110, int(380 - em.height / 2)), em)
    sz = 120
    while True:
        lines = wrap(ep["thumb"], font(sz), 640, d)
        if (len(lines) <= 3 and max(d.textlength(l, font=font(sz)) for l in lines) <= 640) or sz <= 50: break
        sz -= 6
    for j, ln in enumerate(lines):
        d.text((910, 380 - (len(lines) - 1) * (sz + 10) / 2 + j * (sz + 10)), ln, font=font(sz), fill=p[2], anchor="mm", stroke_width=12, stroke_fill=(0, 0, 0))
    th.convert("RGB").save(os.path.join(out_dir, f"{tag}_thumbnail.png"))
    with open(os.path.join(out_dir, f"{tag}_youtube.txt"), "w") as f:
        f.write(f"ชื่อคลิป:\n{ep['title']} | รู้แล้วว้าว! EP.{ep['number']}\n\nคำอธิบาย:\n{ep['description']}\n\n"
                f"แท็ก:\n{', '.join(ep['tags'])}\n\n" + " ".join('#' + x.replace(' ', '') for x in ep['tags'][:5]) + "\n")
    print(f"rendered {out}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("episode"); ap.add_argument("--out", default="output"); ap.add_argument("--seconds", type=float, default=105)
    a = ap.parse_args(); render(json.load(open(a.episode, encoding="utf-8")), a.out, a.seconds)
