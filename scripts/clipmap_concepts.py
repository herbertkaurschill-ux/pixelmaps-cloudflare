#!/usr/bin/env python3
"""Design-Konzepte fuer die Shorts: 3 Stills (1080x1920) + Kontaktabzug.
Zeigt, wie ein Clip aussehen koennte, der Lust auf den eigenen Pixel macht.
Kein Video, keine Veroeffentlichung - nur Vorschau.
"""
import math, os, sys, urllib.request
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clipmap as C

W, H = C.W, C.H
BG = (5, 9, 17)
BG2 = (8, 14, 28)
CYAN = (86, 225, 236)
SOFT = (166, 240, 255)
TILE_DIR = os.path.join(HERE, "assets", "tiles", "streets")
os.makedirs(TILE_DIR, exist_ok=True)


def tile(z, x, y):
    p = os.path.join(TILE_DIR, f"z{z}_{x}_{y}.png")
    if not os.path.exists(p):
        url = f"https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        req = urllib.request.Request(url, headers={
            "User-Agent": "pixelmaps-clipbuilder/1.0 (https://pixelmaps.org)"})
        with urllib.request.urlopen(req, timeout=30) as r, open(p, "wb") as f:
            f.write(r.read())
    return Image.open(p).convert("RGB")


def street(lat, lon, z, nx=3, ny=3):
    n = 2 ** z
    fx = (lon + 180) / 360.0 * n
    fy = (1 - math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) / math.pi) / 2 * n
    x0, y0 = int(fx) - nx // 2, int(fy) - ny // 2
    img = Image.new("RGB", (256 * nx, 256 * ny))
    for i in range(nx):
        for j in range(ny):
            img.paste(tile(z, x0 + i, y0 + j), (i * 256, j * 256))
    return img, (fx - x0) * 256, (fy - y0) * 256


def grade(img, sat=0.25, bri=0.42, con=1.25):
    img = ImageEnhance.Color(img).enhance(sat)
    img = ImageEnhance.Brightness(img).enhance(bri)
    img = ImageEnhance.Contrast(img).enhance(con)
    return img


def crop_at(img, cx, cy, w, h):
    x = max(0, min(img.width - w, int(cx - w / 2)))
    y = max(0, min(img.height - h, int(cy - h / 2)))
    return img.crop((x, y, x + w, y + h))


def pill(d, xy, text, f, fill=(6, 20, 34, 235), outline=(86, 225, 236, 120), fg=(255, 255, 255, 255), pad=(44, 18)):
    tw = d.textlength(text, font=f)
    x, y = xy
    w, h = tw + pad[0] * 2, f.size + pad[1] * 2
    d.rounded_rectangle([x, y, x + w, y + h], radius=h / 2, fill=fill, outline=outline, width=2)
    d.text((x + pad[0], y + pad[1] - 4), text, font=f, fill=fg)
    return w


def center_text(d, text, y, f, fill):
    d.text(((W - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)


def glow_pixel(layer, x, y, s=26, col=(86, 225, 236)):
    d = ImageDraw.Draw(layer)
    for k, a in ((6.0, 0.08), (4.0, 0.12), (2.6, 0.2), (1.7, 0.35)):
        r = s * k
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (int(a * 255),))
    d.rounded_rectangle([x - s, y - s, x + s, y + s], radius=5, fill=col + (255,),
                        outline=(235, 255, 255, 255), width=3)


def frame():
    return Image.new("RGB", (W, H), BG)


def add_attribution(img, text="© OpenStreetMap"):
    d = ImageDraw.Draw(img)
    f = C.font(22, "regular")
    d.text((W - d.textlength(text, font=f) - 26, H - 34), text, font=f, fill=(120, 150, 170, 150))


# ── Konzept 1: echte Straße + Pixel ──────────────────────────────────────
def concept_street(out):
    lat, lon = 52.5200, 13.4050  # Berlin
    big, cx, cy = street(lat, lon, 16, 3, 3)
    m = grade(big).crop((int(cx) - 540, int(cy) - 600, int(cx) + 540, int(cy) + 600))
    img = frame()
    img.paste(m, (0, 0))
    # weicher Verlauf nach unten
    fade = Image.new("L", (1, 260))
    for i in range(260):
        fade.putpixel((0, i), int(255 * (i / 259) ** 1.6))
    fade = fade.resize((W, 260))
    dark = Image.new("RGB", (W, 260), BG)
    img.paste(Image.composite(dark, img.crop((0, 940, W, 1200)), fade), (0, 940))

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glow_pixel(layer, W / 2, 560)
    img = Image.alpha_composite(img.convert("RGBA"), layer)
    d = ImageDraw.Draw(img)
    f_chip = C.font(30, "demi")
    tw = d.textlength("DEIN PIXEL · 1 €", font=f_chip)
    d.rounded_rectangle([W / 2 - tw / 2 - 28, 616, W / 2 + tw / 2 + 28, 676], radius=30,
                        fill=(4, 14, 26, 225), outline=(86, 225, 236, 140), width=2)
    d.text(((W - tw) / 2, 628), "DEIN PIXEL · 1 €", font=f_chip, fill=(240, 255, 255, 255))

    center_text(d, "Deine Straße.", 1248, C.font(82, "bold"), (255, 255, 255, 255))
    center_text(d, "Für immer.", 1344, C.font(82, "bold"), CYAN + (255,))
    center_text(d, "1 € · kein Abo · PDF-Urkunde", 1476, C.font(36, "regular"), SOFT + (255,))
    f_cta = C.font(40, "demi")
    tw = d.textlength("pixelmaps.org", font=f_cta)
    d.rounded_rectangle([W / 2 - tw / 2 - 46, 1580, W / 2 + tw / 2 + 46, 1668], radius=44,
                        fill=(0, 170, 200, 255))
    d.text(((W - tw) / 2, 1596), "pixelmaps.org", font=f_cta, fill=(255, 255, 255, 255))
    add_attribution(img)
    img.convert("RGB").save(out)
    return out


# ── Konzept 2: Emoji-Auswahl ────────────────────────────────────────────
def concept_emoji(out):
    lat, lon = 52.5200, 13.4050
    big, cx, cy = street(lat, lon, 13, 3, 3)
    m = grade(big, bri=0.30).resize((1080, 1080), Image.LANCZOS)
    img = frame()
    img.paste(m, (0, 420))
    img = img.filter(ImageFilter.GaussianBlur(0.4))
    d = ImageDraw.Draw(img)
    center_text(d, "Dein Emoji.", 300, C.font(88, "bold"), (255, 255, 255, 255))
    center_text(d, "Dein Pixel.", 392, C.font(88, "bold"), CYAN + (255,))
    y = 760
    for i, e in enumerate(["🍀", "🦊", "🚀"]):
        x = W / 2 + (i - 1) * 280
        card = Image.new("RGBA", (240, 240), (0, 0, 0, 0))
        dc = ImageDraw.Draw(card)
        dc.rounded_rectangle([0, 0, 239, 239], radius=48, fill=(6, 18, 32, 235),
                             outline=(86, 225, 236, 90), width=3)
        C.paste_emoji(card, e, 120, 120, 130)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.alpha_composite(card, (int(x - 120), y))
        img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(img)
    center_text(d, "Bleibt für immer auf der Karte.", 1180, C.font(38, "regular"), SOFT + (255,))
    f_cta = C.font(40, "demi")
    tw = d.textlength("1 € · pixelmaps.org", font=f_cta)
    d.rounded_rectangle([W / 2 - tw / 2 - 46, 1300, W / 2 + tw / 2 + 46, 1388], radius=44,
                        fill=(0, 170, 200, 255))
    d.text(((W - tw) / 2, 1316), "1 € · pixelmaps.org", font=f_cta, fill=(255, 255, 255, 255))
    add_attribution(img)
    img.convert("RGB").save(out)
    return out


# ── Konzept 3: Urkunde ──────────────────────────────────────────────────
def concept_cert(out):
    img = frame()
    d = ImageDraw.Draw(img)
    for gy in range(0, H, 90):
        d.line([0, gy, W, gy], fill=(70, 220, 255, 10))
    world = C.load_world_map().resize((1080, 1080), Image.LANCZOS)
    thumb = grade(world.crop((420, 250, 660, 490)), sat=1.0, bri=1.2, con=1.1)
    # Karte im Hintergrund
    bgm = world.resize((1400, 1400), Image.LANCZOS).crop((160, 160, 1240, 1240))
    bgm = grade(bgm, bri=0.22)
    img.paste(bgm, (0, 500))

    card = Image.new("RGBA", (840, 1120), (0, 0, 0, 0))
    dc = ImageDraw.Draw(card)
    dc.rounded_rectangle([0, 0, 839, 1119], radius=40, fill=(9, 16, 28, 248),
                         outline=(86, 225, 236, 120), width=3)
    dc.rounded_rectangle([40, 40, 799, 200], radius=24, fill=(6, 22, 34, 255))
    f_eb = C.font(30, "medium")
    dc.text((72, 78), "URKUNDE", font=f_eb, fill=(86, 225, 236, 255))
    dc.text((72, 124), "Gründungspixel", font=C.font(52, "bold"), fill=(255, 255, 255, 255))
    card.alpha_composite(thumb.convert("RGBA"), (270, 236))
    # Pixel auf der Mini-Karte
    dc.rounded_rectangle([270 + 118, 236 + 118, 270 + 130, 236 + 130], radius=2,
                         fill=(86, 225, 236, 255))
    for line, size, style, col, y in [
        ("Dein Pixel.", 62, "bold", (255, 255, 255, 255), 620),
        ("Dein Name. Dein Emoji.", 38, "regular", (166, 240, 255, 255), 706),
        ("Auf der Weltkarte. Für immer.", 38, "regular", (166, 240, 255, 255), 758),
        ("1 € · einmalig · kein Abo", 40, "demi", (255, 255, 255, 255), 880),
    ]:
        tw = dc.textlength(line, font=C.font(size, style))
        dc.text(((840 - tw) / 2, y), line, font=C.font(size, style), fill=col)
    dc.text((72, 1024), "pixelmaps.org", font=C.font(34, "demi"), fill=(86, 225, 236, 255))
    # gestempelt wirkender Rand
    dc.rounded_rectangle([60, 990, 780, 1074], radius=20, outline=(86, 225, 236, 60), width=2)
    img.alpha_composite(card, (120, 300)) if img.mode == "RGBA" else img.paste(card, (120, 300), card)
    d = ImageDraw.Draw(img)
    center_text(d, "Dein Pixel als Urkunde.", 1560, C.font(54, "bold"), (255, 255, 255, 255))
    center_text(d, "1 € · pixelmaps.org", 1650, C.font(36, "regular"), SOFT + (255,))
    add_attribution(img)
    img.convert("RGB").save(out)
    return out


if __name__ == "__main__":
    a = concept_street("/tmp/concept-street.png")
    b = concept_emoji("/tmp/concept-emoji.png")
    c = concept_cert("/tmp/concept-cert.png")
    sheet = Image.new("RGB", (1620, 960), (0, 0, 0))
    for i, p in enumerate([a, b, c]):
        im = Image.open(p).convert("RGB").resize((540, 960), Image.LANCZOS)
        sheet.paste(im, (i * 540, 0))
    sheet.save("/tmp/concepts.png")
    print("OK /tmp/concepts.png")
