#!/usr/bin/env python3
"""List-style posts ("10 เว็บ AI ...") in a black/red tech look.

    python3 listicle.py lists/list001.json --out output

Outputs, for list NNN:
  listNNN_slide1.png ... (1080x1920 carousel slides: cover, list pages, end)
  listNNN.mp4            (vertical Short: items appear one by one, with music)
  listNNN_youtube.txt    (title / description / tags)

JSON: {"number", "title", "subtitle", "emoji", "items": [{"name", "desc"}],
       "per_page", "cta", "description", "tags"}
"""
import argparse, json, math, os, subprocess, tempfile, wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from render import font, wrap, music, boing, W, H, FPS, SR
from facts import emoji_img

RED, WHITE, GREY = (235, 28, 36), (255, 255, 255), (170, 170, 170)


def base(seed=0):
    """Black background with red diagonal stripes and circuit lines."""
    img = Image.new("RGB", (W, H), (8, 8, 10))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    # top-left and bottom-right diagonal slashes
    for k, (w, a) in enumerate([(70, 255), (34, 200), (16, 140)]):
        o = k * 95
        g.polygon([(-50, 300 - o), (420 - o, -60), (420 - o + w, -60), (-50, 300 - o + w)], fill=RED + (a,))
        g.polygon([(W + 50, H - 330 + o), (W - 430 + o, H + 60), (W - 430 + o - w, H + 60), (W + 50, H - 330 + o - w)], fill=RED + (a,))
    # circuit traces with end dots
    for (x0, y0, x1, y1, x2) in [(760, 150, 860, 230, 1080), (0, 1640, 120, 1720, 330)]:
        g.line([(x0, y0), (x1, y1), (x2, y1)], fill=RED + (230,), width=5)
        g.ellipse([x0 - 12, y0 - 12, x0 + 12, y0 + 12], outline=RED + (255,), width=5)
    blurred = glow.filter(ImageFilter.GaussianBlur(14))
    img.paste(blurred, (0, 0), blurred)
    img.paste(glow, (0, 0), glow)
    return img


def fit(d, text, maxw, size, minsize=40):
    while size > minsize and d.textlength(text, font=font(size)) > maxw:
        size -= 2
    return font(size)


def item_block(d, y, n, it, show=1.0):
    """Draw one item at y; returns height used. show (0-1) fades it in."""
    a = int(255 * max(0.0, min(1.0, show)))
    dx = int((1 - min(1.0, show)) * 60)
    x = 90 + dx
    d.ellipse([x - 56, y + 30, x - 30, y + 56], fill=RED + (a,))
    head = f"{n}. {it['name']}"
    hf = fit(d, head, W - x - 80, 84)
    d.text((x, y), f"{n}.", font=hf, fill=RED + (a,))
    nx = x + d.textlength(f"{n}. ", font=hf)
    d.text((nx, y), it["name"], font=hf, fill=WHITE + (a,))
    df = font(52)
    lines = wrap(it["desc"], df, W - x - 90, d)[:2]
    for j, ln in enumerate(lines):
        d.text((x, y + 108 + j * 64), ln, font=df, fill=GREY + (a,))
    return 108 + len(lines) * 64 + 52


def page_items(ep):
    per = ep.get("per_page", 5)
    items = ep["items"]
    return [items[i:i + per] for i in range(0, len(items), per)]


def cover(ep, t=1.0):
    img = base()
    d = ImageDraw.Draw(img, "RGBA")
    em = emoji_img(ep["emoji"], 380)
    bob = int(12 * math.sin(t * 3))
    img.paste(em, ((W - em.width) // 2, 430 + bob), em)
    tf = font(120)
    lines = wrap(ep["title"], tf, W - 160, d)
    while len(lines) > 3:
        tf = font(tf.size - 8); lines = wrap(ep["title"], tf, W - 160, d)
    y = 920
    for i, ln in enumerate(lines):
        d.text((W / 2, y), ln, font=tf, fill=RED if i == 0 else WHITE, anchor="mt", stroke_width=4, stroke_fill=(0, 0, 0))
        y += tf.size + 24
    d.text((W / 2, y + 30), ep["subtitle"], font=font(54), fill=GREY, anchor="mt")
    d.text((W / 2, 1700), "เลื่อนดูต่อ >>", font=font(50), fill=WHITE, anchor="mm")
    return img


def list_page(ep, p, shown=None, t=0.0):
    """shown: float number of items visible on this page (None = all)."""
    img = base()
    d = ImageDraw.Draw(img, "RGBA")
    em = emoji_img(ep["emoji"], 170)
    img.paste(em, (W - 250, 300), em)
    d.text((90, 330), ep["title"], font=fit(d, ep["title"], W - 380, 62), fill=WHITE)
    d.line([(90, 430), (W - 90, 430)], fill=RED, width=6)
    items = page_items(ep)[p]
    start = sum(len(x) for x in page_items(ep)[:p])
    y = 500
    for i, it in enumerate(items):
        s = 1.0 if shown is None else shown - i
        if s <= 0: break
        y += item_block(d, y, start + i + 1, it, s)
    return img


def end_slide(ep, t=1.0):
    img = base()
    d = ImageDraw.Draw(img, "RGBA")
    pulse = 1 + 0.04 * math.sin(t * 6)
    bw, bh = int(720 * pulse), int(190 * pulse)
    d.rounded_rectangle([(W - bw) / 2, 700 - bh / 2, (W + bw) / 2, 700 + bh / 2], 40, fill=RED)
    d.text((W / 2, 700), "กดติดตาม!", font=font(96), fill=WHITE, anchor="mm")
    d.text((W / 2, 900), "รู้แล้วว้าว! คลิปใหม่ทุกวัน", font=font(58), fill=WHITE, anchor="mm")
    cf = font(56)
    for j, ln in enumerate(wrap(ep["cta"], cf, W - 200, d)):
        d.text((W / 2, 1080 + j * 72), ln, font=cf, fill=GREY, anchor="mm")
    em = emoji_img("💬", 200)
    img.paste(em, ((W - em.width) // 2, 1300), em)
    return img


def timeline(ep):
    """List of (start, dur, kind, page). cover 3s, each item 2.6s, end 5s."""
    tl, t = [("cover", 0, 3.0)], 3.0
    for p, items in enumerate(page_items(ep)):
        dur = len(items) * 2.6 + 1.2
        tl.append((("page", p), t, dur)); t += dur
    tl.append(("end", t, 5.0)); t += 5.0
    return tl, t


def frame(ep, t, tl):
    for kind, t0, dur in tl:
        if t0 <= t < t0 + dur:
            lt = t - t0
            if kind == "cover": return cover(ep, lt)
            if kind == "end": return end_slide(ep, lt)
            return list_page(ep, kind[1], shown=lt / 2.6 * 1.0 + 0.6, t=lt)
    return end_slide(ep, 5.0)


def render(ep, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    tag = f"list{int(ep['number']):03d}"
    # carousel slides
    slides = [cover(ep)] + [list_page(ep, p) for p in range(len(page_items(ep)))] + [end_slide(ep)]
    for i, s in enumerate(slides, 1):
        s.save(os.path.join(out_dir, f"{tag}_slide{i}.png"))
    # video
    tl, seconds = timeline(ep)
    n = int(seconds * SR)
    sfx = np.zeros(n + SR * 2)
    def put(x, at): a = int(at * SR); sfx[a:a + len(x)] += x
    put(boing(), 0.3)
    for kind, t0, dur in tl:
        if kind != "cover" and kind != "end":
            for i in range(len(page_items(ep)[kind[1]])):
                tt = t0 + max(0.0, (i + 1 - 0.6) * 2.6)
                k = np.arange(int(0.12 * SR)) / SR
                put(0.25 * np.sin(2 * np.pi * 1400 * k) * np.exp(-k * 30), tt)
    put(boing(), tl[-1][1] + 0.2)
    mix = music(seconds, ep["number"] * 11 + 5) * 0.85 + sfx[:n]
    mix = mix / max(1.0, np.max(np.abs(mix)) / 0.95)
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "mix.wav")
        with wave.open(wav, "w") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
        out = os.path.join(out_dir, f"{tag}.mp4")
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                               "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{seconds:.2f}",
                               "-movflags", "+faststart", out], stdin=subprocess.PIPE)
        for fi in range(int(seconds * FPS)):
            ff.stdin.write(frame(ep, fi / FPS, tl).convert("RGB").tobytes())
        ff.stdin.close(); ff.wait()
    with open(os.path.join(out_dir, f"{tag}_youtube.txt"), "w") as f:
        f.write(f"ชื่อคลิป:\n{ep['title']} | รู้แล้วว้าว!\n\nคำอธิบาย:\n{ep['description']}\n\n"
                f"แท็ก:\n{', '.join(ep['tags'])}\n")
    print(f"rendered {out} ({seconds:.0f}s) + {len(slides)} slides")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("episode"); ap.add_argument("--out", default="output")
    a = ap.parse_args(); render(json.load(open(a.episode, encoding="utf-8")), a.out)
