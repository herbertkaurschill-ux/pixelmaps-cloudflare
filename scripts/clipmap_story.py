#!/usr/bin/env python3
"""PixelMaps Story-Shorts: 15 Sekunden, Stimme, echtes Produkt, echte Urkunde.

Aufbau (kein KI-Bild, keine erfundenen Daten):
  0,0-2,6  Hook: echte Strassenkarte, "1 EUR / fuer immer", gesprochen
  2,5-5,2  echte Website: Strasse suchen (Screenshot der Live-Suche)
  5,1-7,3  echte Website: Pixel setzen (Karte z17)
  7,2-10,6 echte Urkunde (PDF des eigenen Kaufs 216300736)
 10,8-15,0 CTA mit echtem Kauf-Button + pixelmaps.org

Alle Screenshots kommen aus scripts/campaign/capture-demo.mjs, die Stimme aus
macOS `say` (offline, kostenlos), die Musik aus scripts/audio_techno.py.

  python3 scripts/clipmap_story.py --lang de --out public/clips/story/story-de.mp4
  python3 scripts/clipmap_story.py --all
"""
import argparse, math, os, shutil, subprocess, sys, tempfile, wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clipmap as C
import audio_techno as A

W, H, FPS, SR = 1080, 1920, 30, 44100
DUR = 15.0
BG = (5, 9, 17)
EMERALD = (110, 231, 183)
CYAN = (86, 225, 236)
WHITE = (255, 255, 255)
SOFT = (196, 226, 240)
DIM = (130, 160, 180)
ASSETS = os.path.join(HERE, "assets")
DEMO = os.path.join(ASSETS, "demo")
CERT_PNG = os.path.join(DEMO, "de", "certificate.png")

# ── Texte (12 Sprachen) ─────────────────────────────────────────────────
T = {
 "de": dict(micro="DEIN PIXEL", hook1="1 €.", hook2="für immer.",
            search="Straße suchen", pixel="Pixel setzen", cert="Deine Urkunde.",
            cert_no="Pixel #216300736", cta1="1 € · einmalig", cta2="kein Abo.",
            v1="Dieses Pixel kostet einen Euro. Und es gehört für immer dir.",
            v2="Sichere dir deins auf pixelmaps.org.", voice="Anna"),
 "en": dict(micro="YOUR PIXEL", hook1="€1.", hook2="forever.",
            search="Search a street", pixel="Place your pixel", cert="Your certificate.",
            cert_no="Pixel #216300736", cta1="€1 · one-time", cta2="no subscription.",
            v1="This pixel costs one euro. And it's yours forever.",
            v2="Get yours on pixelmaps.org.", voice="Daniel"),
 "fr": dict(micro="TON PIXEL", hook1="1 €.", hook2="pour toujours.",
            search="Cherche une rue", pixel="Place ton pixel", cert="Ton certificat.",
            cert_no="Pixel #216300736", cta1="1 € · une fois", cta2="sans abonnement.",
            v1="Ce pixel coûte un euro. Pour toujours à toi.",
            v2="Prends le tien sur pixelmaps.org.", voice="Flo"),
 "es": dict(micro="TU PÍXEL", hook1="1 €.", hook2="para siempre.",
            search="Busca una calle", pixel="Coloca tu píxel", cert="Tu certificado.",
            cert_no="Píxel #216300736", cta1="1 € · pago único", cta2="sin suscripción.",
            v1="Este píxel cuesta un euro. Y es tuyo para siempre.",
            v2="Consigue el tuyo en pixelmaps.org.", voice="Flo"),
 "it": dict(micro="IL TUO PIXEL", hook1="1 €.", hook2="per sempre.",
            search="Cerca una via", pixel="Metti il tuo pixel", cert="Il tuo certificato.",
            cert_no="Pixel #216300736", cta1="1 € · una volta", cta2="nessun abbonamento.",
            v1="Questo pixel costa un euro. Ed è tuo per sempre.",
            v2="Prendi il tuo su pixelmaps.org.", voice="Alice"),
 "nl": dict(micro="JOUW PIXEL", hook1="€1.", hook2="voor altijd.",
            search="Zoek een straat", pixel="Zet je pixel", cert="Jouw certificaat.",
            cert_no="Pixel #216300736", cta1="€1 · eenmalig", cta2="geen abonnement.",
            v1="Deze pixel kost één euro. En hij is voor altijd van jou.",
            v2="Pak de jouwe op pixelmaps.org.", voice="Xander"),
 "pl": dict(micro="TWÓJ PIKSEL", hook1="1 €.", hook2="na zawsze.",
            search="Znajdź ulicę", pixel="Ustaw piksel", cert="Twój certyfikat.",
            cert_no="Piksel #216300736", cta1="1 € · jednorazowo", cta2="bez abonamentu.",
            v1="Ten piksel kosztuje jedno euro. I jest twój na zawsze.",
            v2="Zdobądź swój na pixelmaps.org.", voice="Zosia"),
 "pt": dict(micro="O TEU PIXEL", hook1="1 €.", hook2="para sempre.",
            search="Procura uma rua", pixel="Coloca o teu pixel", cert="O teu certificado.",
            cert_no="Pixel #216300736", cta1="1 € · uma vez", cta2="sem subscrição.",
            v1="Este pixel custa um euro. E é teu para sempre.",
            v2="Garante o teu em pixelmaps.org.", voice="Joana"),
 "tr": dict(micro="PİKSELİN", hook1="1 €.", hook2="sonsuza kadar.",
            search="Sokak ara", pixel="Pikselini koy", cert="Sertifikan.",
            cert_no="Piksel #216300736", cta1="1 € · tek ödeme", cta2="abonelik yok.",
            v1="Bu piksel bir euro. Ve sonsuza kadar senin.",
            v2="Seninkini pixelmaps.org üzerinden al.", voice="Yelda"),
 "ru": dict(micro="ТВОЙ ПИКСЕЛЬ", hook1="1 €.", hook2="навсегда.",
            search="Найди улицу", pixel="Поставь пиксель", cert="Твой сертификат.",
            cert_no="Пиксель #216300736", cta1="1 € · один раз", cta2="без подписки.",
            v1="Этот пиксель стоит один евро. И он навсегда твой.",
            v2="Забери свой на pixelmaps.org.", voice="Milena"),
 "zh": dict(micro="你的像素", hook1="1 €.", hook2="永远属于你。",
            search="搜索街道", pixel="放置像素", cert="你的证书。",
            cert_no="像素 #216300736", cta1="1 € · 一次付费", cta2="无订阅。",
            v1="这个像素只要一欧元。它永远属于你。",
            v2="在 pixelmaps.org 领取你的像素。", voice="Tingting"),
 "hi": dict(micro="तुम्हारा पिक्सेल", hook1="1 €.", hook2="हमेशा के लिए।",
            search="गली खोजें", pixel="पिक्सेल रखें", cert="तुम्हारा सर्टिफिकेट।",
            cert_no="पिक्सेल #216300736", cta1="1 € · एक बार", cta2="कोई सदस्यता नहीं।",
            v1="यह पिक्सेल एक यूरो का है। और हमेशा तुम्हारा रहेगा।",
            v2="अपना पिक्सेल pixelmaps.org पर लें।", voice="Lekha"),
}

# ── Zeitplan ────────────────────────────────────────────────────────────
B = dict(hook=(0.10, 2.60), search=(2.45, 5.20), pixel=(5.05, 7.30),
         cert=(7.15, 10.55), cta=(10.75, 15.15))
VOICE2_AT = 11.0


# ── Helfer ──────────────────────────────────────────────────────────────
def ease_out(u):
    u = max(0.0, min(1.0, u))
    return 1 - (1 - u) ** 3


def ease_io(u):
    u = max(0.0, min(1.0, u))
    return 0.5 - 0.5 * math.cos(math.pi * u)


def env(t, a, b, fi=0.28, fo=0.30):
    if t < a or t > b:
        return 0.0
    return min(1.0, (t - a) / fi if fi else 1.0, (b - t) / fo if fo else 1.0)


def measure(text, font):
    return ImageDraw.Draw(Image.new("L", (1, 1))).textlength(text, font=font)


def fit_font(text, size, style, maxw, minsize=18):
    while size > minsize:
        f = C.font_for(text, size, style)
        if measure(text, f) <= maxw:
            return f
        size -= 2
    return C.font_for(text, minsize, style)


def text_c(d, text, font, cx, y, fill, alpha=255, shadow=True):
    tw = d.textlength(text, font=font)
    x = cx - tw / 2
    if shadow:
        sh = (0, 0, 0, int(150 * alpha / 255))
        for ox, oy in ((3, 5), (-3, 5), (0, 6)):
            d.text((x + ox, y + oy), text, font=font, fill=sh)
    d.text((x, y), text, font=font, fill=fill + (alpha,))


def tracked(d, text, font, cx, y, fill, alpha=255, track=8):
    widths = [d.textlength(ch, font=font) for ch in text]
    total = sum(widths) + track * max(0, len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=font, fill=fill + (alpha,))
        x += w + track


def chip(text, size, style, fg=SOFT, bg=(4, 14, 26, 190), outline=(86, 225, 236, 110),
         pad=(26, 12), alpha=1.0):
    f = C.font_for(text, size, style)
    tw = measure(text, f)
    w, h = int(tw + pad[0] * 2), int(size + pad[1] * 2)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h / 2, fill=bg, outline=outline, width=2)
    d.text(((w - tw) / 2, pad[1] - size * 0.08), text, font=f, fill=fg + (255,))
    if alpha < 1:
        a = im.getchannel("A").point(lambda v: int(v * alpha))
        im.putalpha(a)
    return im


def rounded(im, radius=30):
    im = im.convert("RGBA")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width - 1, im.height - 1], radius=radius, fill=255)
    im.putalpha(mask)
    return im


def card(im, width, radius=34, border=(150, 178, 200, 90)):
    """Screenshot als schwebende Karte mit Rand und Schatten."""
    h = int(im.height * width / im.width)
    im = rounded(im.resize((width, h), Image.LANCZOS), radius)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, width - 1, h - 1], radius=radius, outline=border, width=2)
    out = Image.new("RGBA", (width + 56, h + 72), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 255))
    sh.putalpha(im.getchannel("A").point(lambda v: int(v * 0.55)))
    sh = sh.filter(ImageFilter.GaussianBlur(22))
    out.alpha_composite(sh, (34, 44))
    out.alpha_composite(im, (28, 28))
    return out


def paste_fade(base, layer, pos, alpha, slide=0):
    if alpha <= 0.01:
        return
    x, y = pos
    if alpha < 0.999:
        lay = layer.copy()
        a = lay.getchannel("A").point(lambda v: int(v * alpha))
        lay.putalpha(a)
    else:
        lay = layer
    base.alpha_composite(lay, (int(x), int(y) + int(slide)))


def fit_crop(im, w, h, focus=0.5):
    """Bild formatfuellend zuschneiden (cover)."""
    s = max(w / im.width, h / im.height)
    im2 = im.resize((max(w, int(im.width * s + 0.5)), max(h, int(im.height * s + 0.5))), Image.LANCZOS)
    x = (im2.width - w) // 2
    y = int((im2.height - h) * focus)
    return im2.crop((x, y, x + w, y + h))


# ── Vorbereitung ────────────────────────────────────────────────────────
def load_background(lang):
    p = os.path.join(DEMO, lang, "pixel.png")
    if not os.path.exists(p):
        p = os.path.join(DEMO, "de", "pixel.png")
    im = Image.open(p).convert("RGB")
    # Kopfzeile der Website ausblenden, dann weichzeichnen und abdunkeln.
    im = im.crop((0, 150, im.width, min(im.height, 1780)))
    im = fit_crop(im, 1242, 2208, focus=0.5)
    im = im.filter(ImageFilter.GaussianBlur(9))
    im = Image.blend(im, Image.new("RGB", im.size, BG), 0.55)
    return im


def load_cert():
    if not os.path.exists(CERT_PNG):
        raise SystemExit("Urkunde fehlt: " + CERT_PNG + " (scripts/pdf2png.swift)")
    im = Image.open(CERT_PNG).convert("RGB")
    w = 920
    h = int(im.height * w / im.width)
    im = im.resize((w, h), Image.LANCZOS)
    im = im.rotate(-2.2, resample=Image.BICUBIC, expand=True)
    out = Image.new("RGBA", (im.width + 60, im.height + 80), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 255))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rectangle([0, 0, im.width - 1, im.height - 1], fill=255)
    sh.putalpha(m.point(lambda v: int(v * 0.6)))
    sh = sh.filter(ImageFilter.GaussianBlur(26))
    out.alpha_composite(sh, (36, 50))
    out.alpha_composite(im.convert("RGBA"), (30, 30))
    return out


def load_cards(lang):
    d = os.path.join(DEMO, lang)
    def rd(name, fallback="de"):
        p = os.path.join(d, name + ".png")
        if not os.path.exists(p):
            p = os.path.join(DEMO, fallback, name + ".png")
        return Image.open(p).convert("RGB")
    # Suchszene: Eingabe + Trefferliste, ohne Kopfzeile und Seitenfuss.
    s = rd("search")
    search = s.crop((0, 80, s.width, 880))
    # Strassenszene: Kartenmitte (dort sitzt der echte Marker), ohne Kopf.
    st = rd("street")
    street = st.crop((0, 520, st.width, 1520))
    cta = rd("cta")
    return (card(search, 1000), card(street, 960), card(cta, 860, radius=22))


# ── Ton ─────────────────────────────────────────────────────────────────
def say(text, voice, path):
    subprocess.run(["say", "-v", voice, "-o", path, text], check=True)


def to_wav(src, dst):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-ar", str(SR),
                    "-ac", "2", dst], check=True)


def synth_sfx(path, dur):
    """Whoosh (2,4 s), Impact (5,3 s), Glocke (7,4 s), Tick (11,0 s)."""
    n = int(dur * SR)
    out = np.zeros(n)
    rng = np.random.default_rng(23)
    noise = rng.standard_normal(n)
    lp = np.convolve(noise, np.ones(40) / 40, mode="same")
    hp = noise - lp

    def add(sig, at, gain):
        i0 = int(at * SR)
        if i0 >= n:
            return
        seg = sig[: n - i0]
        out[i0:i0 + len(seg)] += seg * gain

    t = np.arange(int(0.8 * SR)) / SR
    add((hp[: len(t)] * (np.linspace(0, 1, len(t)) ** 2) * np.exp(-t / 0.25)), 2.25, 0.10)
    t = np.arange(int(1.2 * SR)) / SR
    add((np.sin(2 * np.pi * 58 * t) + 0.3 * np.sin(2 * np.pi * 116 * t))
        * np.exp(-t / 0.16), 5.30, 0.45)
    t = np.arange(int(1.6 * SR)) / SR
    add((np.sin(2 * np.pi * 1046.5 * t) + 0.5 * np.sin(2 * np.pi * 1568 * t)
         + 0.2 * np.sin(2 * np.pi * 2093 * t)) * np.exp(-t / 0.55), 7.40, 0.12)
    t = np.arange(int(0.25 * SR)) / SR
    add(np.sin(2 * np.pi * 1320 * t) * np.exp(-t / 0.05), 10.85, 0.06)

    pcm = np.clip(out, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.stack([pcm, pcm], axis=1).__mul__(32767).astype(np.int16).tobytes())


# ── Frame ───────────────────────────────────────────────────────────────
def render(lang, out, duration=DUR, keep_frames=None):
    t = T[lang]
    bg = load_background(lang)
    cert = load_cert()
    search_card, street_card, cta_card = load_cards(lang)
    tmp = tempfile.mkdtemp(prefix="story-" + lang + "-")
    fd = os.path.join(tmp, "f")
    os.makedirs(fd)
    try:
        frames = int(duration * FPS)
        # Hintergrund-Zoom 1.00 -> 1.10 (langsam, ruhig)
        for i in range(frames):
            now = i / FPS
            z = 1.0 + 0.10 * (now / duration)
            cw, ch = int(1242 / z), int(2208 / z)
            x0 = (1242 - cw) // 2
            y0 = int((2208 - ch) * 0.42)
            frame = bg.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS).convert("RGBA")

            # dunkler Verlauf oben/unten fuer Textkontrast
            grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(grad)
            for yy in range(0, 760):
                a = int(150 * (1 - yy / 760) ** 1.2)
                gd.line([(0, yy), (W, yy)], fill=(3, 7, 14, a))
            for yy in range(1260, H):
                a = int(170 * ((yy - 1260) / (H - 1260)) ** 1.2)
                gd.line([(0, yy), (W, yy)], fill=(3, 7, 14, a))
            frame = Image.alpha_composite(frame, grad)

            lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)

            # Wortmarke
            bf = C.font(30, "bold")
            d.text((64, 58), "PIXELMAPS", font=bf, fill=WHITE + (235,))
            d.ellipse([64 + d.textlength("PIXELMAPS", font=bf) + 10, 68,
                       64 + d.textlength("PIXELMAPS", font=bf) + 20, 78],
                      fill=EMERALD + (255,))
            # OSM-Attribution (Pflicht, dauerhaft im Bild)
            attr = chip("© OpenStreetMap", 18, "regular", fg=(210, 226, 238),
                        bg=(4, 14, 26, 130), outline=(90, 110, 130, 90), pad=(12, 7))
            lay.alpha_composite(attr, (W - attr.width - 20, 16))

            # ── Hook ──
            a = env(now, *B["hook"], fi=0.35, fo=0.35)
            if a > 0.01:
                mf = fit_font(t["micro"], 30, "demi", 900)
                tracked(d, t["micro"], mf, W // 2, 300, EMERALD, int(235 * a), track=10)
                h1 = fit_font(t["hook1"], 230, "bold", 940, 90)
                text_c(d, t["hook1"], h1, W // 2, 360, WHITE, int(255 * a))
                h2 = fit_font(t["hook2"], 92, "demi", 980, 48)
                text_c(d, t["hook2"], h2, W // 2, 640, CYAN, int(255 * a))
                sub = chip("pixelmaps.org", 26, "regular", fg=SOFT, alpha=a)
                lay.alpha_composite(sub, ((W - sub.width) // 2, 800))

            # ── Suche ──
            a = env(now, *B["search"])
            if a > 0.01:
                u = ease_out((now - B["search"][0]) / 0.5)
                slide = int(90 * (1 - u))
                top = 470
                paste_fade(lay, search_card, ((W - search_card.width) // 2, top), a, slide)
                lab = chip(t["search"], 34, "demi", fg=(240, 255, 255), alpha=a)
                lay.alpha_composite(lab, ((W - lab.width) // 2, 380))
                # Treffer-Zeile hervorheben (der erste echte Treffer)
                k = (now - 3.35) / 0.9
                if -0.1 <= k <= 1:
                    aa = int(150 * a * (0.5 + 0.5 * math.sin(min(1, max(0, k)) * math.pi)))
                    if aa > 0:
                        ImageDraw.Draw(lay).rounded_rectangle(
                            [70, top + 28 + 82, W - 70, top + 28 + 180],
                            radius=16, fill=EMERALD + (int(aa * 0.18),),
                            outline=EMERALD + (aa,), width=3)

            # ── Pixel setzen ──
            a = env(now, *B["pixel"])
            if a > 0.01:
                u = ease_out((now - B["pixel"][0]) / 0.45)
                slide = int(70 * (1 - u))
                top = 460
                paste_fade(lay, street_card, ((W - street_card.width) // 2, top), a, slide)
                lab = chip(t["pixel"], 34, "demi", fg=(240, 255, 255), alpha=a)
                lay.alpha_composite(lab, ((W - lab.width) // 2, 372))
                # Ringe um den echten Marker in der Kartenmitte
                if a > 0.2:
                    cy = top + 28 + int((street_card.height - 72) * 0.5)
                    cx = W // 2
                    for rr, aa in ((30, 80), (52, 40)):
                        ImageDraw.Draw(lay).ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                                                    outline=CYAN + (int(aa * a),), width=4)

            # ── Urkunde ──
            a = env(now, *B["cert"], fi=0.45, fo=0.35)
            if a > 0.01:
                u = ease_out((now - B["cert"][0]) / 0.6)
                top = int(770 + 120 * (1 - u))
                paste_fade(lay, cert, ((W - cert.width) // 2, top), a)
                cf = fit_font(t["cert"], 44, "bold", 900)
                text_c(d, t["cert"], cf, W // 2, 610, WHITE, int(255 * a))
                nf = fit_font(t["cert_no"], 28, "regular", 700)
                text_c(d, t["cert_no"], nf, W // 2, 690, EMERALD, int(235 * a))

            # ── CTA ──
            a = env(now, *B["cta"], fi=0.35, fo=0.25)
            if a > 0.01:
                c1 = fit_font(t["cta1"], 78, "bold", 960)
                text_c(d, t["cta1"], c1, W // 2, 560, WHITE, int(255 * a))
                c2 = fit_font(t["cta2"], 62, "demi", 900)
                text_c(d, t["cta2"], c2, W // 2, 675, EMERALD, int(255 * a))
                cu = ease_out((now - B["cta"][0]) / 0.5)
                paste_fade(lay, cta_card, ((W - cta_card.width) // 2, 830), a, int(50 * (1 - cu)))
                urlf = fit_font("pixelmaps.org", 62, "bold", 900)
                text_c(d, "pixelmaps.org", urlf, W // 2, 1060, CYAN, int(255 * a))
                # dezenter Tipp-Ring auf dem Button
                kk = (now - 12.4) / 0.9
                if 0 <= kk <= 1:
                    bx, by = W // 2, 890
                    r = 40 + 150 * ease_out(kk)
                    ImageDraw.Draw(lay).ellipse([bx - r, by - r, bx + r, by + r],
                                                outline=WHITE + (int(160 * (1 - kk)),), width=4)

            full = Image.alpha_composite(frame, lay)
            full.convert("RGB").save(os.path.join(fd, f"f{i:04d}.png"))

        ff = os.environ.get("FFMPEG") or "ffmpeg"
        silent = os.path.join(tmp, "s.mp4")
        subprocess.run([ff, "-y", "-v", "error", "-framerate", str(FPS),
                        "-i", os.path.join(fd, "f%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium",
                        "-crf", "18", silent], check=True)

        # Stimme
        v1a = os.path.join(tmp, "v1.aiff")
        v2a = os.path.join(tmp, "v2.aiff")
        say(t["v1"], t["voice"], v1a)
        say(t["v2"], t["voice"], v2a)
        v1w, v2w = os.path.join(tmp, "v1.wav"), os.path.join(tmp, "v2.wav")
        to_wav(v1a, v1w)
        to_wav(v2a, v2w)

        music = A.write_techno(os.path.join(tmp, "techno.wav"), duration + 0.4, bpm=126, seed=17)
        sfx = os.path.join(tmp, "sfx.wav")
        synth_sfx(sfx, duration + 0.4)

        v1del = int(0.28 * 1000)
        v2del = int(VOICE2_AT * 1000)
        total = duration + 0.4
        audio = os.path.join(tmp, "mix.m4a")
        fc = (
            f"[1:a]adelay={v1del}|{v1del},volume=2.0,apad=whole_dur={total}[v1];"
            f"[2:a]adelay={v2del}|{v2del},volume=2.0,apad=whole_dur={total}[v2];"
            f"[v1][v2]amix=inputs=2:duration=longest:normalize=0[vo];"
            f"[0:a]volume=0.22,apad=whole_dur={total}[mus];"
            f"[mus][vo][3:a]amix=inputs=3:duration=longest:normalize=0,"
            f"atrim=0:{total},alimiter=limit=0.92,"
            f"loudnorm=I=-14:TP=-1.0:LRA=9,aresample=48000[a]"
        )
        subprocess.run([ff, "-y", "-v", "error", "-i", music, "-i", v1w, "-i", v2w, "-i", sfx,
                        "-filter_complex", fc, "-map", "[a]", "-ac", "2",
                        "-c:a", "aac", "-b:a", "192k", audio], check=True)

        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        subprocess.run([ff, "-y", "-v", "error", "-i", silent, "-i", audio,
                        "-c:v", "copy", "-c:a", "copy", "-t", str(duration),
                        "-movflags", "+faststart", out], check=True)
        print("OK:", out, f"({duration:.1f}s)")
    finally:
        if keep_frames:
            print("frames:", fd)
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", default="de", choices=list(T))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--duration", type=float, default=DUR)
    ap.add_argument("--keep-frames", action="store_true")
    a = ap.parse_args()
    langs = list(T) if a.all else [a.lang]
    for lang in langs:
        out = a.out or os.path.join(HERE, "..", "public", "clips", "story", f"story-{lang}.mp4")
        if a.all:
            out = os.path.join(HERE, "..", "public", "clips", "story", f"story-{lang}.mp4")
        render(lang, out, a.duration, a.keep_frames)
