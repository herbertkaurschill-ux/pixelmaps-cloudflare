#!/usr/bin/env python3
"""Comic-Erklärshort für PixelMaps – 15 s, 1080x1920, kostenlos und lokal.

Design: Papierhintergrund mit Rasterpunkten, dicke schwarze Panel-Ränder,
Sprechblasen, Text in Fettschrift, Comic-Icons aus PIL-Primitive. Ton:
neuronale Stimme (edge-tts, Fallback say), Techno-Beat und Pop-SFX.

    python3 scripts/comic_short.py --lang de
    python3 scripts/comic_short.py --all
"""
import argparse
import math
import os
import random
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import audio_techno as A
import tts

W, H, FPS, DUR, SR = 1080, 1920, 30, 15.0, 44100
INK = (25, 26, 32)
PAPER = (247, 241, 224)
SKY = (216, 238, 246)
RED = (231, 72, 66)
BLUE = (43, 108, 195)
YELLOW = (250, 203, 68)
GREEN = (42, 168, 120)
CREAM = (255, 252, 240)
MUTED = (108, 112, 120)

# ─────────────────────────────────────────────────────────────────────────
# Szenen: start, Ende, Titel (Caption), Sprechblase, Stimme, Art, Farbe.
# Die finale Textfassung kommt aus dem Storyboard; Reihenfolge und Timing
# bleiben dabei erhalten.
SCENES = [
    dict(start=0.0, end=2.6, cap="PIXELMAPS", bubble="Ein Ort, der dir gehört.",
         voice="Ein Ort, der dir gehört.", kind="hook", bg=YELLOW),
    dict(start=2.6, end=5.8, cap="1. SUCH DEINE STRASSE", bubble="Wo warst du zu Hause?",
         voice="Such deine Straße.", kind="map", bg=SKY),
    dict(start=5.8, end=9.1, cap="2. SETZ DEINEN PIXEL", bubble="ZACK! Dein Pixel.",
         voice="Ein Klick. Dein Pixel.", kind="pixel", bg=CREAM),
    dict(start=9.1, end=12.1, cap="3. DEINE URKUNDE", bubble="1 € · einmal. Für immer.",
         voice="Ein Euro. Einmal. Urkunde dazu.", kind="cert", bg=GREEN),
    dict(start=12.1, end=15.0, cap="DEIN PIXEL WARTET", bubble="Hol dir deins!",
         voice="pixelmaps.org.", kind="cta", bg=INK),
]


# ── Schriften ────────────────────────────────────────────────────────────
def font(size, bold=True, comic=False):
    candidates = (["/System/Library/Fonts/MarkerFelt.ttc"] if comic else [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold
        else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/opt/homebrew/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/opt/homebrew/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ])
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default(size=size)


def fit(text, size, maxw, bold=True, comic=False):
    f = font(size, bold, comic)
    while size > 16 and ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(text, font=f) > maxw:
        size -= 2
        f = font(size, bold, comic)
    return f


def center(d, text, cx, y, f, fill=INK, alpha=255, outline=None, width=0):
    tw = d.textlength(text, font=f)
    x = cx - tw / 2
    kw = {}
    if outline:
        kw = dict(stroke_width=width, stroke_fill=outline)
    d.text((x, y), text, font=f, fill=fill + (alpha,), **kw)


# ── Comic-Grundbausteine ─────────────────────────────────────────────────
def paper(seed=7):
    im = Image.new("RGBA", (W, H), PAPER + (255,))
    d = ImageDraw.Draw(im)
    rng = random.Random(seed)
    for _ in range(3200):
        x, y = rng.randrange(W), rng.randrange(H)
        r = rng.choice((1, 1, 2))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(0, 0, 0, rng.randrange(8, 22)))
    return im


def halftone(box, color=INK, step=34, r=6, alpha=45):
    x0, y0, x1, y1 = box
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for y in range(y0 + step // 2, y1, step):
        for x in range(x0 + step // 2, x1, step):
            rr = max(1, int(r * (0.45 + 0.55 * (y - y0) / max(1, y1 - y0))))
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=color + (alpha,))
    return lay


def panel(base, box, fill, tilt=0):
    """Panel mit Schatten und 9px-Tinte-Rand, optional leicht gedreht."""
    x0, y0, x1, y1 = box
    pad = 34
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle([x0 + pad + 8, y0 + pad + 12, x1 - pad + 8, y1 - pad + 12],
                        radius=26, fill=(0, 0, 0, 70))
    d.rounded_rectangle([x0 + pad, y0 + pad, x1 - pad, y1 - pad],
                        radius=26, fill=fill + (255,), outline=INK + (255,), width=9)
    if tilt:
        lay = lay.rotate(tilt, resample=Image.BICUBIC, center=((x0 + x1) / 2, (y0 + y1) / 2))
    base.alpha_composite(lay)


def bubble(base, box, text, tail="left", color=CREAM, size=64):
    x0, y0, x1, y1 = box
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle([x0, y0, x1, y1], radius=38, fill=color + (255,),
                        outline=INK + (255,), width=8)
    if tail == "left":
        d.polygon([(x0 + 110, y1 - 8), (x0 + 45, y1 + 74), (x0 + 190, y1 - 8)],
                  fill=color + (255,), outline=INK + (255,))
        d.line([(x0 + 110, y1 - 8), (x0 + 45, y1 + 74), (x0 + 190, y1 - 8)],
               fill=INK + (255,), width=8)
    else:
        d.polygon([(x1 - 190, y1 - 8), (x1 - 120, y1 + 74), (x1 - 60, y1 - 8)],
                  fill=color + (255,), outline=INK + (255,))
        d.line([(x1 - 190, y1 - 8), (x1 - 120, y1 + 74), (x1 - 60, y1 - 8)],
               fill=INK + (255,), width=8)
    f = fit(text, size, x1 - x0 - 70, comic=True)
    center(d, text, (x0 + x1) / 2, y0 + (y1 - y0 - size) / 2 - 3, f)
    base.alpha_composite(lay)


def burst(base, cx, cy, r, text, fill=YELLOW):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    pts = []
    for i in range(24):
        a = 2 * math.pi * i / 24 - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.72
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill + (255,), outline=INK + (255,))
    d.line(pts + [pts[0]], fill=INK + (255,), width=8, joint="curve")
    f = fit(text, 96, r * 1.7, comic=True)
    center(d, text, cx, cy - f.size / 2, f)
    base.alpha_composite(lay)


def caption(base, text, fill=YELLOW):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    f = fit(text, 58, W - 130, comic=True)
    w = int(d.textlength(text, font=f)) + 58
    d.rounded_rectangle([(W - w) / 2 - 14, 88, (W + w) / 2 + 14, 168],
                        radius=16, fill=INK + (255,))
    center(d, text, W / 2, 96, f, fill=fill)
    base.alpha_composite(lay)


# ── Icons ────────────────────────────────────────────────────────────────
def icon_map(base, cx, cy, pin=True):
    """Kartenausschnitt als Comic-Raster mit Strassen und Marker."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    x0, y0, x1, y1 = cx - 330, cy - 330, cx + 330, cy + 300
    d.rectangle([x0, y0, x1, y1], fill=(236, 246, 240, 255), outline=INK + (255,), width=8)
    for i in range(5):
        yy = y0 + 60 + i * 120
        d.line([(x0, yy), (x1, yy)], fill=(170, 190, 180, 255), width=14)
        xx = x0 + 70 + i * 120
        d.line([(xx, y0), (xx, y1)], fill=(170, 190, 180, 255), width=14)
    d.line([(x0, cy + 40), (x1, cy - 40)], fill=YELLOW + (255,), width=26)
    d.line([(x0, cy + 40), (x1, cy - 40)], fill=INK + (255,), width=4)
    if pin:
        d.ellipse([cx - 52, cy - 210, cx + 52, cy - 106], fill=RED + (255,),
                  outline=INK + (255,), width=7)
        d.polygon([(cx - 36, cy - 130), (cx + 36, cy - 130), (cx, cy - 42)],
                  fill=RED + (255,), outline=INK + (255,))
        d.ellipse([cx - 15, cy - 176, cx + 15, cy - 146], fill=CREAM + (255,))
    base.alpha_composite(lay)


def icon_cert(base, cx, cy):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    x0, y0, x1, y1 = cx - 280, cy - 330, cx + 280, cy + 280
    d.rectangle([x0 + 12, y0 + 16, x1 + 12, y1 + 16], fill=(0, 0, 0, 60))
    d.rectangle([x0, y0, x1, y1], fill=CREAM + (255,), outline=INK + (255,), width=9)
    d.line([(x0 + 36, y0 + 90), (x1 - 36, y0 + 90)], fill=INK + (255,), width=5)
    center(d, "URKUNDE", cx, y0 + 32, font(60), INK)
    f = font(34, False)
    for i, txt in enumerate(("Dieser Ort gehört dir.", "Für immer.", "1 € · einmalig")):
        center(d, txt, cx, y0 + 150 + i * 80, f, INK)
    # Siegel
    d.ellipse([cx + 110, y1 - 190, cx + 290, y1 - 10], fill=RED + (255,),
              outline=INK + (255,), width=8)
    center(d, "✓", cx + 200, y1 - 172, font(100), CREAM)
    base.alpha_composite(lay)


def icon_coin(base, cx, cy, label="1 €"):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.ellipse([cx - 150, cy - 150, cx + 150, cy + 150], fill=YELLOW + (255,),
              outline=INK + (255,), width=10)
    d.ellipse([cx - 122, cy - 122, cx + 122, cy + 122], outline=INK + (255,), width=4)
    center(d, label, cx, cy - 48, font(120), INK)
    base.alpha_composite(lay)


def icon_hand(base, cx, cy):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.polygon([(cx - 60, cy + 150), (cx - 60, cy - 30), (cx - 25, cy - 60),
               (cx - 25, cy + 20), (cx + 5, cy - 20), (cx + 5, cy + 50),
               (cx + 35, cy + 10), (cx + 35, cy + 90), (cx + 80, cy + 150)],
              fill=PAPER + (255,), outline=INK + (255,))
    d.line([(cx - 60, cy + 150), (cx - 60, cy - 30), (cx - 25, cy - 60),
            (cx - 25, cy + 20), (cx + 5, cy - 20), (cx + 5, cy + 50),
            (cx + 35, cy + 10), (cx + 35, cy + 90), (cx + 80, cy + 150),
            (cx - 60, cy + 150)], fill=INK + (255,), width=7, joint="curve")
    base.alpha_composite(lay)


def attribution(base):
    d = ImageDraw.Draw(base)
    f = font(26, False)
    txt = "© OpenStreetMap"
    w = d.textlength(txt, font=f)
    d.rounded_rectangle([W - w - 54, H - 86, W - 22, H - 34], radius=12,
                        fill=CREAM + (235,), outline=INK + (255,), width=3)
    d.text((W - w - 37, H - 78), txt, font=f, fill=INK + (255,))


def frame(i, scenes, base):
    now = i / FPS
    idx = max(0, min(len(scenes) - 1, next((k for k, s in enumerate(scenes) if now < s["end"]), len(scenes) - 1)))
    s = scenes[idx]
    p = max(0.0, min(1.0, (now - s["start"]) / (s["end"] - s["start"])))
    pop = min(1.0, p / 0.16)

    fr = base.copy()
    fr.alpha_composite(halftone((30, 170, W - 30, H - 40)))
    panel(fr, (40, 185, W - 40, H - 150), s["bg"], tilt=(-0.6 if idx % 2 else 0.7))

    d = ImageDraw.Draw(fr)
    # Panel-Inhalt (mit Pop-Skalierung)
    cx, cy = W // 2, 980
    z = 0.86 + 0.14 * min(1.0, pop)
    k = s["kind"]
    if k == "hook":
        burst(fr, cx, cy - 120, int(330 * z), "1 €", YELLOW)
        icon_coin(fr, cx, cy + 200)
    elif k == "map":
        icon_map(fr, cx, cy)
        icon_hand(fr, cx + 190, cy + 180)
    elif k == "pixel":
        icon_map(fr, cx, cy, pin=False)
        burst(fr, cx + 40, cy - 120, int(230 * z), "ZACK!", RED)
        if p > 0.45:
            icon_coin(fr, cx, cy + 190)
    elif k == "cert":
        icon_cert(fr, cx, cy)
    else:
        icon_coin(fr, cx, cy - 120)
        d = ImageDraw.Draw(fr)
        f = fit("pixelmaps.org", 92, W - 140)
        center(d, "pixelmaps.org", cx, cy + 180, f, PAPER)

    caption(fr, s["cap"])
    # Bubble erst nach 0,2 s, damit der Panel-Aufbau sichtbar ist
    if p > 0.12:
        a = min(1.0, (p - 0.12) / 0.12)
        bubble(fr, (95, 1420, W - 95, 1610), s["bubble"], tail="left" if idx % 2 == 0 else "right")
        if a < 1:
            fr.putalpha(fr.getchannel("A").point(lambda v: int(v)))
    d = ImageDraw.Draw(fr)
    f = font(30, True)
    d.rounded_rectangle([48, 54, 380, 104], radius=12, fill=INK + (255,))
    d.text((66, 58), "PIXELMAPS", font=f, fill=PAPER + (255,))
    attribution(fr)
    return fr.convert("RGB")


def sfx_pop(path, dur, events):
    n = int(dur * SR)
    out = np.zeros(n)
    rng = np.random.default_rng(11)
    for at, gain in events:
        i0 = int(at * SR)
        ln = min(n - i0, int(0.42 * SR))
        if ln <= 0:
            continue
        t = np.arange(ln) / SR
        env = np.exp(-t * 13)
        freq = 540 - 320 * t / 0.42
        out[i0:i0 + ln] += gain * env * (np.sin(2 * np.pi * freq * t) + 0.25 * rng.standard_normal(ln))
    with __import__("wave").open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        pcm = np.clip(out, -1, 1)
        w.writeframes(np.stack([pcm, pcm], axis=1).__mul__(32767).astype(np.int16).tobytes())


def render(out, scenes=SCENES, duration=DUR):
    base = paper()
    tmp = tempfile.mkdtemp(prefix="comic-")
    fd = os.path.join(tmp, "f")
    os.makedirs(fd)
    try:
        for i in range(int(duration * FPS)):
            frame(i, scenes, base).save(os.path.join(fd, f"f{i:04d}.png"))
        ff = os.environ.get("FFMPEG") or "ffmpeg"
        silent = os.path.join(tmp, "s.mp4")
        subprocess.run([ff, "-y", "-v", "error", "-framerate", str(FPS),
                        "-i", os.path.join(fd, "f%04d.png"), "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "18", silent], check=True)

        # Sprache: eine Zeile pro Szene, alle lokal/kostenlos
        voices = []
        for k, s in enumerate(scenes):
            p = os.path.join(tmp, f"v{k}.wav")
            mode = tts.speak(s["voice"], "de", p)
            voices.append((p, max(0.0, s["start"] + 0.2), mode))

        music = A.write_techno(os.path.join(tmp, "techno.wav"), duration + 0.4, bpm=132, seed=23)
        pops = os.path.join(tmp, "pops.wav")
        sfx_pop(pops, duration + 0.4, [(s["start"], 0.28) for s in scenes])

        total = duration + 0.4
        inputs = ["-i", music, "-i", pops]
        chains = [
            f"[0:a]volume=0.24,apad=whole_dur={total}[mus]",
            f"[1:a]volume=0.55,apad=whole_dur={total}[fx]",
        ]
        labels = ["[mus]", "[fx]"]
        for k, (path, at, _mode) in enumerate(voices):
            inputs += ["-i", path]
            ms = int(at * 1000)
            chains.append(f"[{k+2}:a]adelay={ms}|{ms},volume=2.0,apad=whole_dur={total}[v{k}]")
            labels.append(f"[v{k}]")
        chains.append("".join(labels) + f"amix=inputs={len(labels)}:duration=longest:normalize=0,"
                      f"atrim=0:{total},alimiter=limit=0.92,"
                      f"loudnorm=I=-14:TP=-1.0:LRA=9,aresample=48000[a]")
        audio = os.path.join(tmp, "mix.m4a")
        subprocess.run([ff, "-y", "-v", "error", *inputs, "-filter_complex", ";".join(chains),
                        "-map", "[a]", "-ac", "2", "-c:a", "aac", "-b:a", "192k", audio], check=True)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        subprocess.run([ff, "-y", "-v", "error", "-i", silent, "-i", audio, "-c:v", "copy",
                        "-c:a", "copy", "-t", str(duration), "-movflags", "+faststart", out], check=True)
        print("OK:", out, f"({duration:.1f}s)", "Stimme:", ", ".join(m for _, _, m in voices))
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "..", "public", "clips", "comic", "comic-de.mp4"))
    a = ap.parse_args()
    render(a.out)
