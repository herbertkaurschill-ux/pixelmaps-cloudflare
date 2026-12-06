#!/usr/bin/env python3
"""PixelMaps Shorts, Design "Straße + Urkunde".

9-Sekunden-Clip: Stadtansicht -> Zoom auf die echte Straße -> Pixel faellt ->
Urkunden-Karte faehrt rein. Kartenmaterial: OpenStreetMap (Attribution im Bild).

  python3 scripts/clipmap_street.py --city berlin --lang de --out /tmp/street-de.mp4
  python3 scripts/clipmap_street.py --city istanbul --lang tr --out public/clips/campaign/street-tr.mp4
"""
import argparse, math, os, shutil, subprocess, sys, tempfile, urllib.request
import numpy as np

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clipmap as C
import audio_techno as A

W, H, FPS = C.W, C.H, C.FPS
BG = (5, 9, 17)
CYAN = (86, 225, 236)
SOFT = (166, 240, 255)
WHITE = (255, 255, 255)
MAP_H = 1180
CENTER_OFFSET = 74  # Zielpunkt sitzt etwas über der Mitte -> Platz für die Urkunde
CARD_W, CARD_H = 940, 1010
CARD_Y = 1860 - CARD_H
TILE_DIR = os.path.join(HERE, "assets", "tiles", "streets")
LEVELS = [12, 13, 14, 15, 16]
WIN_TILES = 6

CITIES = {
    "berlin": (52.5200, 13.4050),
    "istanbul": (41.0082, 28.9784),
    "moscow": (55.7558, 37.6173),
    "rome": (41.9028, 12.4964),
    "milan": (45.4642, 9.1900),
    "madrid": (40.4168, -3.7038),
    "shanghai": (31.2304, 121.4737),
}
CITY_LABEL = {
    "berlin": "BERLIN", "istanbul": "İSTANBUL", "moscow": "МОСКВА",
    "rome": "ROMA", "milan": "MILANO", "madrid": "MADRID", "shanghai": "上海",
}
T = {
    "de": dict(claim1="Ein Ort, der dir gehört.", claim2="Für immer.", chip="DEIN PIXEL · 1 €",
               cert="URKUNDE", cert_sub="Gründungspixel", title="Dein Pixel.",
               name="Dein Name. Dein Emoji.", price="1 € · einmalig · kein Abo",
               map_caption="Lageplan", cta="Sichere dir deinen · pixelmaps.org"),
    "en": dict(claim1="A place that's yours.", claim2="Forever.", chip="YOUR PIXEL · €1",
               cert="CERTIFICATE", cert_sub="First 1,000 pixels", title="Your pixel.",
               name="Your name. Your emoji.", price="€1 · one-time · no subscription",
               map_caption="Location", cta="Claim yours · pixelmaps.org"),
    "tr": dict(claim1="Sana ait bir yer.", claim2="Sonsuza kadar.", chip="PİKSELİN · 1 €",
               cert="SERTİFİKA", cert_sub="İlk 1000 piksel", title="Pikselin.",
               name="İsmin. Emojin.", price="1 € · tek ödeme · abonelik yok",
               map_caption="Konum", cta="Senin olsun · pixelmaps.org"),
    "ru": dict(claim1="Место, которое твоё.", claim2="Навсегда.", chip="ТВОЙ ПИКСЕЛЬ · 1 €",
               cert="СЕРТИФИКАТ", cert_sub="Первые 1000 пикселей", title="Твой пиксель.",
               name="Твоё имя. Твой эмодзи.", price="1 € · один раз · без подписки",
               map_caption="Расположение", cta="Забери свой · pixelmaps.org"),
    "it": dict(claim1="Un posto che è tuo.", claim2="Per sempre.", chip="IL TUO PIXEL · 1 €",
               cert="CERTIFICATO", cert_sub="Primi 1000 pixel", title="Il tuo pixel.",
               name="Il tuo nome. Il tuo emoji.", price="1 € · una volta · nessun abbonamento",
               map_caption="Posizione", cta="Rendi tuo · pixelmaps.org"),
    "es": dict(claim1="Un lugar que es tuyo.", claim2="Para siempre.", chip="TU PÍXEL · 1 €",
               cert="CERTIFICADO", cert_sub="Primeros 1000 píxeles", title="Tu píxel.",
               name="Tu nombre. Tu emoji.", price="1 € · pago único · sin suscripción",
               map_caption="Ubicación", cta="Hazlo tuyo · pixelmaps.org"),
    "zh": dict(claim1="一个属于你的地方。", claim2="永久保留。", chip="你的像素 · 1 €",
               cert="证书", cert_sub="前 1000 个像素", title="你的像素。",
               name="你的名字。你的表情。", price="1 € · 一次付费 · 无订阅",
               map_caption="位置", cta="拥有你的像素 · pixelmaps.org"),
}


# ── Kartenkacheln ───────────────────────────────────────────────────────
def tile(z, x, y):
    p = os.path.join(TILE_DIR, f"z{z}_{x}_{y}.png")
    if os.path.exists(p):
        return Image.open(p).convert("RGB")
    os.makedirs(TILE_DIR, exist_ok=True)
    url = f"https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    req = urllib.request.Request(url, headers={
        "User-Agent": "pixelmaps-clipbuilder/1.0 (https://pixelmaps.org)"})
    import time
    time.sleep(0.06)  # hoeflich gegenueber dem Tile-Server
    with urllib.request.urlopen(req, timeout=30) as r, open(p, "wb") as f:
        f.write(r.read())
    return Image.open(p).convert("RGB")


MAP_STYLE = "steel"


def level_image(lat, lon, z, style=None):
    n = 2 ** z
    fx = (lon + 180) / 360.0 * n
    fy = (1 - math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) / math.pi) / 2 * n
    x0, y0 = int(fx) - WIN_TILES // 2, int(fy) - WIN_TILES // 2
    img = Image.new("RGB", (256 * WIN_TILES, 256 * WIN_TILES))
    for i in range(WIN_TILES):
        for j in range(WIN_TILES):
            img.paste(tile(z, x0 + i, y0 + j), (i * 256, j * 256))
    style = style or MAP_STYLE
    if style == "steel":
        # Helle OSM-Karte, kühl abgedunkelt, Strassen bleiben gut lesbar.
        img = ImageEnhance.Color(img).enhance(0.55)
        img = ImageEnhance.Brightness(img).enhance(0.68)
        img = ImageEnhance.Contrast(img).enhance(1.22)
        img = Image.blend(img, Image.new("RGB", img.size, (26, 52, 74)), 0.22)
    elif style == "site":
        # Genau der Filter der Website, nur etwas heller.
        img = ImageEnhance.Color(img).enhance(0.72)
        img = ImageEnhance.Brightness(img).enhance(0.62)
        img = ImageEnhance.Contrast(img).enhance(1.18)
    else:  # "cool"
        from PIL import ImageOps
        gray = img.convert("L")
        img = ImageOps.colorize(gray, black=(8, 14, 24), white=(150, 182, 204)).convert("RGB")
        img = ImageEnhance.Contrast(img).enhance(1.14)
    return img, (fx - x0) * 256, (fy - y0) * 256


def ease_io(u):
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, u)))


def ease_out(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 3


def zoom_at(t):
    if t <= 0.9:
        return 12.0
    if t >= 4.4:
        return 16.0
    return 12.0 + 4.0 * ease_io((t - 0.9) / 3.5)


def pick_level(z):
    best = LEVELS[0]
    for L in LEVELS:
        if MAP_H * 2 ** (L - z) <= 256 * WIN_TILES:
            best = L
    return best


# ── Overlay-Bausteine ───────────────────────────────────────────────────
def faded(layer, a):
    if a >= 1:
        return layer
    r, g, b, al = layer.split()
    al = al.point(lambda x: int(x * max(0.0, min(1.0, a))))
    return Image.merge("RGBA", (r, g, b, al))


def text_layer(lines, alpha=1.0):
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for text, y, size, style, col in lines:
        f = C.font_for(text, size, style)
        d.text(((W - d.textlength(text, font=f)) / 2, y), text, font=f, fill=col + (255,))
    return faded(lay, alpha)


def chip(text, size, style, fill, fg, pad=(30, 14), outline=None):
    f = C.font_for(text, size, style)
    tmp = ImageDraw.Draw(Image.new("L", (1, 1)))
    tw = tmp.textlength(text, font=f)
    w, h = int(tw + pad[0] * 2), int(size + pad[1] * 2)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h / 2, fill=fill,
                        outline=outline, width=2)
    d.text((pad[0], pad[1] - 2), text, font=f, fill=fg)
    return im


def pixel_marker(s, pulse=0.0, glyph=None):
    """Leuchtender Pixel mit Ringen und echtem Emoji im Kern."""
    size = int(s * 5.2)
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = size / 2
    for k, a in ((2.0, 0.07), (1.55, 0.12), (1.15, 0.2)):
        r = s * k * (1.0 + 0.12 * pulse)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=CYAN + (int(a * 255),))
    hs = s * 1.35
    d.rounded_rectangle([cx - hs, cy - hs, cx + hs, cy + hs], radius=max(3, hs * 0.22),
                        fill=CYAN + (235,), outline=(230, 255, 255, 255), width=3)
    if glyph:
        # 🍀 ist ein echtes, verfuegbares Emoji – kein erfundener Pixelinhalt.
        C.paste_emoji(im, glyph, cx, cy, int(s * 1.55))
    return im


# ── Urkunde (Papier + Siegel) ───────────────────────────────────────────
PAPER = (247, 244, 236)
INK = (34, 40, 50)
INK_SOFT = (104, 108, 116)
GOLD = (196, 160, 104)
SERIF_DIR = "/System/Library/Fonts/Supplemental"
_SERIF_FILES = {"regular": "Georgia.ttf", "bold": "Georgia Bold.ttf", "italic": "Georgia Italic.ttf"}


def serif(size, style="regular"):
    from PIL import ImageFont
    p = os.path.join(SERIF_DIR, _SERIF_FILES.get(style, "Georgia.ttf"))
    if os.path.exists(p):
        return ImageFont.truetype(p, size)
    return C.font(size, "bold" if style == "bold" else "regular")


def serif_for(text, size, style="regular"):
    s = str(text or "")
    if any("\u0900" <= ch <= "\u097f" for ch in s) or any("\u4e00" <= ch <= "\u9fff" for ch in s):
        return C.font_for(text, size, style)
    return serif(size, style)


def tracked(d, text, y, f, fill, track=10, cx=CARD_W // 2):
    widths = [d.textlength(ch, font=f) for ch in text]
    total = sum(widths) + track * max(0, len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=f, fill=fill)
        x += w + track


def seal(size, top, bottom):
    """Rundes Prägesiegel."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = size / 2
    d.ellipse([2, 2, size - 3, size - 3], outline=GOLD + (200,), width=3)
    d.ellipse([11, 11, size - 12, size - 12], outline=GOLD + (110,), width=1)
    ft = serif(int(size * 0.34), "bold")
    d.text(((size - d.textlength(top, font=ft)) / 2, size * 0.26), top, font=ft, fill=INK)
    fb = serif(int(size * 0.16), "regular")
    tracked(d, bottom, size * 0.60, fb, INK_SOFT, track=3, cx=c)
    return im


def certificate(lang, thumb, city):
    """Urkunden-Karte als RGBA inkl. Schatten, leicht gedreht."""
    t = T.get(lang, T["en"])
    im = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, CARD_W - 1, CARD_H - 1], radius=10, fill=PAPER + (255,))
    # feine Papierstruktur
    noise = Image.effect_noise((CARD_W, CARD_H), 9).convert("RGB")
    tex = Image.blend(im.convert("RGB"), noise, 0.045)
    mask = Image.new("L", (CARD_W, CARD_H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, CARD_W - 1, CARD_H - 1], radius=10, fill=255)
    im = Image.new("RGBA", (CARD_W, CARD_H), (0, 0, 0, 0))
    im.paste(tex, (0, 0), mask)
    d = ImageDraw.Draw(im)
    # Doppelrahmen
    d.rounded_rectangle([26, 26, CARD_W - 27, CARD_H - 27], radius=6, outline=GOLD + (130,), width=2)
    d.rounded_rectangle([36, 36, CARD_W - 37, CARD_H - 37], radius=4, outline=GOLD + (60,), width=1)
    # Kopf
    tracked(d, t["cert"], 62, serif(30), INK_SOFT + (255,), track=12)
    f_sub = serif_for(t["cert_sub"], 44, "bold")
    d.text(((CARD_W - d.textlength(t["cert_sub"], font=f_sub)) / 2, 108), t["cert_sub"],
           font=f_sub, fill=INK + (255,))
    d.line([120, 184, CARD_W - 120, 184], fill=GOLD + (110,), width=2)
    # Lageplan
    ts = 280
    th = thumb.resize((ts, ts), Image.LANCZOS).convert("RGBA")
    x0 = (CARD_W - ts) // 2
    im.alpha_composite(th, (x0, 212))
    d.rounded_rectangle([x0, 212, x0 + ts, 212 + ts], outline=INK + (45,), width=2)
    mk = pixel_marker(7)
    im.alpha_composite(mk, (x0 + ts // 2 - mk.width // 2, 212 + ts // 2 - mk.height // 2))
    cap = f"{t['map_caption']} · {CITY_LABEL.get(city, city).title()}"
    f_cap = serif_for(cap, 22, "italic")
    d.text(((CARD_W - d.textlength(cap, font=f_cap)) / 2, 504), cap, font=f_cap, fill=INK_SOFT + (255,))
    # Widmung + sichtbare Emoji-Auswahl (verfuegbare Emojis, keine Fake-Pixel)
    f_t = serif_for(t["title"], 50, "bold")
    d.text(((CARD_W - d.textlength(t["title"], font=f_t)) / 2, 540), t["title"], font=f_t, fill=INK + (255,))
    f_n = serif_for(t["name"], 30)
    d.text(((CARD_W - d.textlength(t["name"], font=f_n)) / 2, 606), t["name"], font=f_n, fill=INK_SOFT + (255,))
    emojis = ["🍀", "🚀", "🦊", "🌍", "🌊"]
    ew, eh, gap = 78, 78, 22
    total_w = len(emojis) * ew + (len(emojis) - 1) * gap
    ex = (CARD_W - total_w) // 2
    for glyph in emojis:
        d.rounded_rectangle([ex, 650, ex + ew, 650 + eh], radius=18,
                            fill=(231, 235, 231, 255), outline=GOLD + (120,), width=2)
        em = C.emoji_image(glyph, 52)
        if em:
            im.alpha_composite(em, (ex + (ew - em.width) // 2, 650 + (eh - em.height) // 2))
        ex += ew + gap
    d.line([150, 750, CARD_W - 150, 750], fill=GOLD + (90,), width=1)
    f_p = serif_for(t["price"], 31, "bold")
    d.text(((CARD_W - d.textlength(t["price"], font=f_p)) / 2, 770), t["price"], font=f_p, fill=INK + (255,))
    # Fuss + Siegel. Der Call-to-Action steht direkt auf der Urkunde, damit er
    # beim Hochfahren mitkommt und nicht in der Plattform-Bedienleiste landet.
    cta_txt = t["cta"]
    f_url = serif_for(cta_txt, 24, "bold")
    while d.textlength(cta_txt, font=f_url) > 640 and f_url.size > 18:
        f_url = serif_for(cta_txt, f_url.size - 1, "bold")
    tw = d.textlength(cta_txt, font=f_url)
    d.text((70, 858), cta_txt, font=f_url, fill=INK + (255,))
    d.line([70, 902, 70 + tw, 902], fill=INK + (55,), width=1)
    sg = seal(126, "1.000", "PIXEL")
    im.alpha_composite(sg, (CARD_W - 196, 806))
    # leicht drehen + Schatten
    im = im.rotate(-1.6, resample=Image.BICUBIC, expand=True)
    alpha = im.getchannel("A").point(lambda a: int(a * 0.38))
    shadow = Image.new("RGBA", im.size, (0, 0, 0, 255))
    shadow.putalpha(alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    out = Image.new("RGBA", (im.width + 48, im.height + 64), (0, 0, 0, 0))
    out.alpha_composite(shadow, (24, 44))
    out.alpha_composite(im, (24, 24))
    return out


# ── Sound-Effekte ───────────────────────────────────────────────────────
def synth_sfx(path, dur):
    """Whoosh beim Zoom, Impact beim Pixel, Glocke bei der Urkunde."""
    SR = C.SR
    n = int(dur * SR)
    out = np.zeros(n)
    rng = np.random.default_rng(11)
    noise = rng.standard_normal(n)
    lp = np.convolve(noise, np.ones(32) / 32, mode="same")
    hp = noise - lp
    a, b = int(0.8 * SR), int(4.4 * SR)
    env = np.zeros(n)
    env[a:b] = np.linspace(0, 1, b - a) ** 2.2
    out += hp * env * 0.13
    i0 = int(4.4 * SR)
    tt = np.arange(n - i0) / SR
    out[i0:] += (np.sin(2 * np.pi * 54 * tt) + 0.35 * np.sin(2 * np.pi * 108 * tt)) \
        * np.exp(-tt / 0.17) * 0.55
    d0 = int(4.56 * SR)
    tt = np.arange(n - d0) / SR
    ding = (np.sin(2 * np.pi * 1046.5 * tt) + 0.5 * np.sin(2 * np.pi * 1568 * tt)
            + 0.22 * np.sin(2 * np.pi * 2093 * tt))
    out[d0:] += ding * np.exp(-tt / 0.5) * (1 - np.exp(-tt / 0.004)) * 0.15
    c0 = int(5.4 * SR)
    tt = np.arange(n - c0) / SR
    ch = (np.sin(2 * np.pi * 523.25 * tt) + 0.55 * np.sin(2 * np.pi * 659.25 * tt)
          + 0.35 * np.sin(2 * np.pi * 783.99 * tt))
    out[c0:] += ch * np.exp(-tt / 0.95) * (1 - np.exp(-tt / 0.02)) * 0.11
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        pcm = np.clip(out, -1, 1)
        w.writeframes(np.stack([pcm, pcm], axis=1).__mul__(32767).astype(np.int16).tobytes())


# ── Hauptbau ────────────────────────────────────────────────────────────
def build(city, lang, out, duration=9.0):
    if city not in CITIES:
        raise SystemExit("unbekannte Stadt: " + city)
    lat, lon = CITIES[city]
    t = T.get(lang, T["en"])
    tmp = tempfile.mkdtemp(prefix="street")
    fd = os.path.join(tmp, "f")
    os.makedirs(fd)
    try:
        print(f"lade Kacheln für {city} …", flush=True)
        levels = {z: level_image(lat, lon, z) for z in LEVELS}
        # Mini-Karte für die Urkunde (Stadtmaßstab, quadratisch)
        thumb, tx, ty = level_image(lat, lon, 13)
        thumb = thumb.crop((int(tx) - 320, int(ty) - 320, int(tx) + 320, int(ty) + 320)).resize((320, 320), Image.LANCZOS)
        card = certificate(lang, thumb, city)
        frames = int(duration * FPS)
        for i in range(frames):
            tnow = i / FPS
            z = zoom_at(tnow)
            L = pick_level(z)
            img, cx, cy = levels[L]
            f_scale = 2 ** (L - z)
            cw, ch = int(W * f_scale), int(MAP_H * f_scale)
            x0 = max(0, min(img.width - cw, int(cx - cw / 2)))
            y0 = max(0, min(img.height - ch, int(cy - ch / 2 + CENTER_OFFSET)))
            frame = img.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, MAP_H), Image.LANCZOS)
            full = Image.new("RGBA", (W, H), BG)
            full.paste(frame, (0, 0))
            # weicher Übergang zur Textzone
            fade = Image.new("L", (1, 240))
            for k in range(240):
                fade.putpixel((0, k), int(255 * (k / 239) ** 1.5))
            fade = fade.resize((W, 240))
            full.paste(Image.composite(Image.new("RGB", (W, 240), BG),
                                       full.crop((0, MAP_H - 240, W, MAP_H)), fade), (0, MAP_H - 240))

            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            # Ortsmarke oben
            a_city = min(1.0, tnow / 0.45) * (1.0 - min(1.0, max(0.0, (tnow - 3.9) / 0.6)))
            if a_city > 0.01:
                c = chip(CITY_LABEL[city], 34, "demi", (4, 14, 26, 200), (240, 255, 255, 255),
                         outline=(86, 225, 236, 130))
                lay.alpha_composite(faded(c, a_city), ((W - c.width) // 2, 104))
            # Claim
            a_claim = min(1.0, max(0.0, (tnow - 0.35) / 0.55)) * (1.0 - min(1.0, max(0.0, (tnow - 4.9) / 0.5)))
            if a_claim > 0.01:
                lay.alpha_composite(text_layer([
                    (t["claim1"], 1244, 74, "bold", WHITE),
                    (t["claim2"], 1330, 74, "bold", CYAN),
                ], a_claim))
            # Pixel faellt
            if tnow >= 4.35:
                u = min(1.0, (tnow - 4.35) / 0.5)
                s = 10 + 12 * ease_out(u)
                pulse = 0.5 + 0.5 * math.sin((tnow - 4.35) * 5.0)
                m = pixel_marker(s, pulse, glyph="🍀")
                px, py = W // 2, MAP_H // 2 - CENTER_OFFSET
                lay.alpha_composite(m, (px - m.width // 2, py - m.height // 2))
                if tnow >= 4.7:
                    a = min(1.0, (tnow - 4.7) / 0.35)
                    c = chip(t["chip"], 30, "demi", (4, 14, 26, 225), (240, 255, 255, 255),
                             outline=(86, 225, 236, 130))
                    lay.alpha_composite(faded(c, a), ((W - c.width) // 2, py + 62))
            # Impact-Ring beim Aufsetzen des Pixels
            if 4.35 <= tnow <= 5.6:
                u = (tnow - 4.35) / 1.25
                for off in (0.0, 0.22):
                    uu = u - off
                    if 0 <= uu <= 1:
                        r = 46 + 320 * ease_out(uu)
                        a = int(150 * (1 - uu) ** 1.6)
                        d2 = ImageDraw.Draw(lay)
                        d2.ellipse([W // 2 - r, MAP_H // 2 - CENTER_OFFSET - r,
                                    W // 2 + r, MAP_H // 2 - CENTER_OFFSET + r],
                                   outline=CYAN + (a,), width=max(2, int(7 * (1 - uu))))
            # Urkunde faehrt rein. Unterkante bei 1500: die unteren ~380 px
            # verdecken TikTok/Reels/Shorts mit Beschreibung, Buttons und
            # Musikzeile – inklusive CTA und Siegel auf der Urkunde.
            if tnow >= 5.35:
                u = ease_out((tnow - 5.35) / 0.75)
                top = 1500 - card.height
                cy_card = int(1920 + 60 - (1920 + 60 - top) * u)
                a = min(1.0, (tnow - 5.35) / 0.4)
                lay.alpha_composite(faded(card, a), ((W - card.width) // 2, cy_card))
            # Attribution (Pflicht). Auf der hellen Karte ist hellgraue Schrift
            # kaum lesbar, deshalb kleiner dunkler Chip oben rechts – ausserhalb
            # der Plattform-Bedienleiste und dauerhaft im Bild.
            attr_chip = chip("© OpenStreetMap", 20, "regular",
                             (4, 14, 26, 135), (214, 230, 242, 225), pad=(14, 8))
            lay.alpha_composite(attr_chip, (W - attr_chip.width - 22, 16))
            full = Image.alpha_composite(full, lay)
            full.convert("RGB").save(os.path.join(fd, f"f{i:04d}.png"))
        # Video + Ton
        ff = os.environ.get("FFMPEG") or "ffmpeg"
        silent = os.path.join(tmp, "s.mp4")
        subprocess.run([ff, "-y", "-framerate", str(FPS), "-i", os.path.join(fd, "f%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", silent],
                       check=True, capture_output=True)
        audio = A.write_techno(os.path.join(tmp, "techno.wav"), duration + 0.4, bpm=126, seed=17)
        fx = os.path.join(tmp, "sfx.wav")
        synth_sfx(fx, duration + 0.4)
        ad = os.path.join(tmp, "m.m4a")
        subprocess.run([ff, "-y", "-i", audio, "-i", fx, "-filter_complex",
                        "[0:a][1:a]amix=inputs=2:duration=longest:weights=0.55 1.0,"
                        "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000",
                        "-ac", "2", "-c:a", "aac", "-b:a", "160k", ad], check=True, capture_output=True)
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        subprocess.run([ff, "-y", "-i", silent, "-i", ad,
                        "-af", f"afade=t=out:st={duration - 0.6}:d=0.5",
                        "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart",
                        "-shortest", out], check=True, capture_output=True)
        print("OK: " + out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", required=True, choices=list(CITIES))
    ap.add_argument("--lang", required=True, choices=list(T))
    ap.add_argument("--out", required=True)
    ap.add_argument("--duration", type=float, default=9.0)
    ap.add_argument("--map", dest="map_style", default="steel", choices=["steel", "site", "cool"])
    a = ap.parse_args()
    globals()["MAP_STYLE"] = a.map_style
    build(a.city, a.lang, a.out, a.duration)
