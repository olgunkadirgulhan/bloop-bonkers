#!/usr/bin/env python3
"""Bloop Bonkers video motoru: 3B görünümlü orijinal karakterler, ikiye bölünmüş ekran "A vs B" Shorts.

Telif yok: karakterler, sahne, müzik ve efektlerin hepsi kodla üretilir.
Bir video = plan (format + karakter + gag listesi + müzik tohumu). Planı run.py seçer.

  .venv/bin/python bloop.py --preview 3,9 [--gags soda,balloon] [--cast zip] [--format level]
"""
import math, os, random, subprocess, sys, wave
from functools import lru_cache
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
import imageio_ffmpeg

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, S = 1080, 1920, 30, 2
TOP, PH = 170, 875
FONT = os.path.join(HERE, 'fonts', 'LuckiestGuy-Regular.ttf')
INTRO, GAG, OUTRO, NDUR = 1.4, 8.0, 3.2, 3.2
SR = 44100

DARK = (28, 22, 40)
HANDC = (250, 250, 255)
ANT = (255, 215, 60)
KETCHUP = (215, 30, 30)
COOKIE = (205, 140, 70)
PINK = (255, 150, 195)
R = 150
CX, GY = 320, 800
FLOOR, TX0, TX1, TTOP = 600, 640, 1030, 540

CAST = {
    'bloop': dict(name='Bloop', color=(125, 80, 235), shoe=(255, 150, 30), acc='antenna'),
    'zip': dict(name='Zip', color=(255, 196, 40), shoe=(60, 140, 255), acc='spikes'),
    'grumbo': dict(name='Grumbo', color=(70, 185, 90), shoe=(150, 75, 40), acc='unibrow'),
    'mimi': dict(name='Mimi', color=(255, 125, 185), shoe=(125, 90, 225), acc='bow'),
    'pip': dict(name='Pip', color=(70, 175, 240), shoe=(255, 95, 95), acc='glasses'),
    'chonk': dict(name='Chonk', color=(255, 145, 60), shoe=(70, 70, 95), acc='cap'),
    'ziggy': dict(name='Ziggy', color=(60, 200, 170), shoe=(255, 200, 40), acc='headphones'),
    'duke': dict(name='Duke', color=(165, 120, 95), shoe=(40, 40, 50), acc='mustache'),
    'luna': dict(name='Luna', color=(175, 140, 235), shoe=(255, 255, 255), acc='flower'),
    'rex': dict(name='Rex', color=(230, 80, 70), shoe=(40, 120, 200), acc='beanie'),
    'kiki': dict(name='Kiki', color=(120, 225, 195), shoe=(255, 120, 60), acc='sunglasses'),
    'boris': dict(name='Boris', color=(110, 130, 195), shoe=(60, 40, 30), acc='bowtie'),
    'nova': dict(name='Nova', color=(250, 175, 150), shoe=(150, 90, 200), acc='crown'),
    'pepper': dict(name='Pepper', color=(200, 90, 160), shoe=(250, 210, 60), acc='scarf'),
    'jojo': dict(name='Jojo', color=(240, 228, 215), shoe=(230, 60, 90), acc='ponytail'),
    # 2026-11-30 yeni oyuncular
    'gus': dict(name='Gus', color=(95, 105, 120), shoe=(220, 40, 60), acc='tophat'),
    'fizz': dict(name='Fizz', color=(255, 225, 70), shoe=(90, 200, 250), acc='partyhat'),
    'vex': dict(name='Vex', color=(150, 40, 60), shoe=(30, 30, 38), acc='horns'),
    'tango': dict(name='Tango', color=(255, 170, 120), shoe=(60, 60, 75), acc='bandana'),
}

# (üst etiket, alt etiket, kapanış sorusu)
FORMATS = {
    'psycho': ('NORMAL', 'PSYCHOPATH', 'WHICH ONE ARE YOU?'),
    'level': ('LEVEL 1', 'LEVEL 100', 'WHAT LEVEL ARE YOU?'),
    'expect': ('EXPECTATION', 'REALITY', 'SO TRUE?'),
    # 'mom' (Mom watching vs not) kaldırıldı: çocuk davranışı teması, kanal 13+ kitleye yönelik
    'boss': ('BOSS WATCHING', 'BOSS NOT WATCHING', 'BE HONEST...'),
    'public': ('IN PUBLIC', 'AT HOME', 'WHICH ONE ARE YOU?'),
    'clock': ('ME AT 8 AM', 'ME AT 3 AM', 'WHICH ONE ARE YOU?'),
    # 2026-10-12 rakip analizi: 'What parents see vs what I see' 212M izlenme → kendi versiyonumuz
    'see': ('WHAT THEY SEE', 'WHAT I SEE', 'SO TRUE?'),
    # 2026-11-30 yeni formatlar (kullanıcı: yeni formatlar) — yetişkin/genç kitle, Dex/Mom vs Dad'den farklı çerçeve
    'payday': ('BEFORE PAYDAY', 'AFTER PAYDAY', 'BE HONEST...'),
    'monday': ('MONDAY ME', 'FRIDAY ME', 'WHICH DAY IS IT?'),
    'diet': ('DAY 1 OF DIET', 'DAY 3 OF DIET', 'SO TRUE?'),
    'sleepy': ('8 HOURS OF SLEEP', '2 HOURS OF SLEEP', 'WHICH ONE ARE YOU?'),
}

# Tek ekran "bir günü" formatı (2026-10-12): bölünmüş ekran yok, karakterin kaotik günü saat kartlarıyla anlatılır.
# FORMATS'a girmez (bölüm/derleme araçları 3'lü bölünmüş ekran formatı bekliyor); run.py ayrıca seçer.
DAY_TIMES = {3: ('8:00 AM', '2:00 PM', '11:00 PM'), 4: ('7:00 AM', '12:30 PM', '6:00 PM', '11:59 PM')}
DAYSEG = 5.0

CHAR = dict(CAST['bloop'])
PLAN = {}


SER = None   # (dizi, bölüm) ya da None


def configure(plan):
    global PLAN, CHAR, SER, INTRO
    import series
    PLAN = plan
    SER = series.episode(plan)
    INTRO = 2.0 if SER else 1.4   # dizide açılış cümlesi okunsun
    CHAR = dict(CAST[plan['cast']])


# ---------------------------------------------------------------- yardımcılar
def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def seg(t, a, b): return clamp((t - a) / (b - a))
def sm(u): u = clamp(u); return u * u * (3 - 2 * u)
def lerp(a, b, u): return a + (b - a) * u
def lerpc(c1, c2, u): return tuple(int(round(lerp(a, b, u))) for a, b in zip(c1, c2))
def lp(a, b, u): return (lerp(a[0], b[0], u), lerp(a[1], b[1], u))
def back(u):
    u = clamp(u); c = 1.7; v = u - 1
    return 1 + (c + 1) * v ** 3 + c * v ** 2
def spring(t, amp=1.0, f=9.0, damp=6.0):
    return amp * math.exp(-damp * t) * math.sin(f * t) if t > 0 else 0.0
def rotv(x, y, ang):  # saat yönünde (ekran koordinatı)
    a = math.radians(ang)
    return (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
def L(v): return int(round(v * S))
def box(x0, y0, x1, y1): return [L(x0), L(y0), L(x1), L(y1)]


# ---------------------------------------------------------------- 3B sprite'lar
LIGHT = np.array([-0.45, -0.6, 0.66]); LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0, 0, 1.0]); HALF /= np.linalg.norm(HALF)


@lru_cache(64)
def sphere_base(color, spec=0.5):
    n = 640
    y, x = np.mgrid[0:n, 0:n].astype(float)
    x = (x + 0.5) / n * 2 - 1; y = (y + 0.5) / n * 2 - 1
    d = x * x + y * y; z = np.sqrt(np.clip(1 - d, 0, 1))
    lam = np.clip(x * LIGHT[0] + y * LIGHT[1] + z * LIGHT[2], 0, 1)
    shade = 0.40 + 0.68 * lam
    rim = np.clip(1 - z, 0, 1) ** 3 * 0.15
    bounce = np.clip(y, 0, 1) * (1 - z) * 0.22
    sp = np.clip(x * HALF[0] + y * HALF[1] + z * HALF[2], 0, 1) ** 60 * spec
    c = np.array(color, float) / 255
    rgb = c * shade[..., None] + (bounce + rim)[..., None] * np.array([1.0, 0.95, 0.9]) * c + sp[..., None]
    a = np.clip((1 - np.sqrt(d)) * n * 0.5, 0, 1)
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 1) * 255, a * 255]).astype(np.uint8))


def sphere(color, w, h, spec=0.5):
    return sphere_base(tuple(color), spec).resize((max(1, L(w)), max(1, L(h))), Image.BILINEAR)


@lru_cache(None)
def cyl(color, w, h, rad=0, spec=0.35):
    pw, ph = L(w), L(h)
    x = (np.arange(pw) + 0.5) / pw * 2 - 1
    z = np.sqrt(np.clip(1 - x * x, 0, 1))
    lam = np.clip(x * LIGHT[0] + z * LIGHT[2] + 0.25, 0, 1)
    shade = 0.42 + 0.6 * lam
    sp = np.clip(x * HALF[0] + z * HALF[2], 0, 1) ** 30 * spec
    row = np.clip(np.array(color, float) / 255 * shade[:, None] + sp[:, None], 0, 1)
    vy = np.linspace(1.06, 0.9, ph)[:, None, None]
    rgb = np.clip(row[None, :, :] * vy, 0, 1) * 255
    m = Image.new('L', (pw, ph), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=L(rad), fill=255)
    im = Image.fromarray(rgb.astype(np.uint8)).convert('RGBA'); im.putalpha(m)
    return im


@lru_cache(None)
def shadow_base():
    m = Image.new('L', (256, 128), 0); ImageDraw.Draw(m).ellipse([24, 24, 232, 104], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(14))
    im = Image.new('RGBA', (256, 128), (0, 0, 0, 0)); im.putalpha(m.point(lambda a: int(a * 0.4)))
    return im


def put(img, spr, cx, cy):
    img.paste(spr, (int(round(cx * S - spr.width / 2)), int(round(cy * S - spr.height / 2))), spr)
def put_sphere(img, color, cx, cy, w, h, spec=0.5): put(img, sphere(color, w, h, spec), cx, cy)
def put_rot(img, spr, cx, cy, ang):
    put(img, spr.rotate(-ang, resample=Image.BICUBIC, expand=True) if ang else spr, cx, cy)
def put_shadow(img, cx, cy, w, h):
    put(img, shadow_base().resize((max(1, L(w)), max(1, L(h))), Image.BILINEAR), cx, cy)
def fade(spr, k):
    s = spr.copy(); s.putalpha(spr.getchannel('A').point(lambda a: int(a * k))); return s
def scaled(spr, s):
    return spr.resize((max(1, int(spr.width * s)), max(1, int(spr.height * s))), Image.BILINEAR)


def particles(img, seed, t0, tt, n, origin, vx, vy, g, colors, size, life=2.0, emit=0.0):
    """Basit fizik parçacıkları. emit>0 ise parçacıklar emit saniye boyunca sırayla çıkar."""
    rnd = random.Random(seed)
    for k in range(n):
        te = t0 + (emit * k / n if emit else 0)
        c = rnd.choice(colors); ux, uy = rnd.uniform(*vx), rnd.uniform(*vy); s = rnd.uniform(*size)
        age = tt - te
        if 0 <= age < life:
            x = origin[0] + ux * age; y = origin[1] + uy * age + 0.5 * g * age * age
            if -60 < y < PH + 60: put_sphere(img, c, x, y, s, s, 0.6)


# ---------------------------------------------------------------- yazı
@lru_cache(None)
def font(sz): return ImageFont.truetype(FONT, sz)


@lru_cache(None)
def text_spr(txt, sz, fill, stroke=DARK):
    sw = max(2, sz // 9); f = font(sz); bb = f.getbbox(txt, stroke_width=sw)
    im = Image.new('RGBA', (bb[2] - bb[0] + 6, bb[3] - bb[1] + 6), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((3 - bb[0], 3 - bb[1]), txt, font=f, fill=fill, stroke_width=sw, stroke_fill=stroke)
    return im


def put_text_px(img, txt, x, y, sz, fill, scale=1.0, rot=0, max_w=None):
    if scale <= 0.02: return
    spr = text_spr(txt, sz, fill)
    if max_w and spr.width > max_w: scale *= max_w / spr.width
    if scale != 1: spr = scaled(spr, scale)
    if rot: spr = spr.rotate(-rot, resample=Image.BICUBIC, expand=True)
    img.paste(spr, (int(x - spr.width / 2), int(y - spr.height / 2)), spr)


def put_text(img, txt, cx, cy, sz, fill, scale=1.0, rot=0, max_w=None):
    put_text_px(img, txt, L(cx), L(cy), L(sz), fill, scale, rot, L(max_w) if max_w else None)


# ---------------------------------------------------------------- sahne
ROOMS = ('living', 'kitchen', 'bedroom', 'office', 'bathroom', 'garage', 'cafe', 'library', 'gym', 'diner', 'arcade', 'studio', 'greenhouse', 'spaceship', 'hotel')
FLOORS = {'living': (196, 138, 88), 'kitchen': (214, 204, 186), 'bedroom': (176, 120, 150), 'office': (150, 152, 165),
          'bathroom': (225, 228, 238), 'garage': (128, 128, 134), 'cafe': (150, 100, 70),
          'library': (120, 80, 55), 'gym': (70, 72, 80), 'diner': (235, 235, 235),
          'arcade': (60, 42, 80), 'studio': (105, 90, 82), 'greenhouse': (150, 132, 100), 'spaceship': (140, 145, 158), 'hotel': (150, 40, 52),
          'spooky': (70, 52, 62),    # spooky: yalnız Cadılar Bayramı döneminde (ROOMS dışında)
          'xmas': (150, 95, 60)}     # xmas: yalnız Aralık'ta (ROOMS dışında; 2026-11-16)


@lru_cache(None)
def background(wall, room='living'):
    w, h = L(W), L(PH)
    yy = np.arange(h)[:, None] / S; xx = np.arange(w)[None, :] / S
    k = 0.84 + 0.2 * (yy / FLOOR)
    if room == 'bedroom':      # puantiyeli duvar kâğıdı
        stripe = ((((xx + 30 * ((yy // 60) % 2)) % 60 - 30) ** 2 + ((yy % 60) - 30) ** 2) < 49) * 0.06
    elif room == 'office':
        stripe = 0.0 * xx
    elif room == 'bathroom':   # tam duvar fayans
        stripe = (((xx % 60) < 3) | ((yy % 60) < 3)) * -0.10 + 0.0 * yy
    elif room == 'garage':     # beton paneller
        stripe = ((xx // 160) % 2) * -0.03 + (((xx % 160) < 3) * -0.08) + 0.0 * yy
    elif room == 'spooky':     # karanlık, eski duvar kâğıdı
        stripe = -0.42 + ((xx // 70) % 2 == 0) * 0.05 + 0.0 * yy
    elif room == 'xmas':       # sıcak, küçük baklava desenli duvar kâğıdı
        stripe = (((xx + yy) % 80 < 3) | ((xx - yy) % 80 < 3)) * 0.07 + 0.02 + 0.0 * yy
    elif room == 'arcade':     # karanlık + neon şeritler
        stripe = -0.5 + (((yy % 120) < 6) * 0.9) + 0.0 * xx
    elif room == 'studio':     # akustik sünger
        stripe = ((((xx % 50) - 25) ** 2 + ((yy % 50) - 25) ** 2) < 200) * -0.12 - 0.15
    elif room == 'greenhouse': # cam paneller
        stripe = (((xx % 140) < 5) | ((yy % 140) < 5)) * 0.18 + 0.05 + 0.0 * yy
    elif room == 'spaceship':  # metal paneller + perçin
        stripe = (((xx % 180) < 4) | ((yy % 120) < 4)) * -0.2 + ((((xx % 180) - 14) ** 2 + ((yy % 120) - 14) ** 2) < 20) * -0.3 - 0.1
    elif room == 'hotel':      # geniş altın çizgiler
        stripe = (((xx // 45) % 3) == 0) * 0.08 + ((yy > 420) & (yy < 430)) * -0.3
    elif room == 'library':    # ahşap lambri
        stripe = ((xx % 90) < 4) * -0.18 + (yy > 380) * -0.10
    elif room == 'gym':
        stripe = ((yy > 360) & (yy < 400)) * 0.25 + 0.0 * xx
    elif room == 'diner':      # alt duvar dama
        stripe = ((yy > 380) & (((xx // 50) + (yy // 50)) % 2 == 0)) * -0.35 + 0.0 * xx
    elif room == 'cafe':       # tuğla
        stripe = (((yy % 40) < 4) | (((xx + 40 * ((yy // 40) % 2)) % 80) < 4)) * -0.16 + ((xx * 7 + (yy // 40) * 13) % 5 == 0) * 0.0
    elif room == 'kitchen':    # alt duvarda fayans
        stripe = ((yy > 380) & (((xx % 70) < 3) | ((yy % 70) < 3))) * -0.12
    else:
        stripe = ((xx // 60) % 2 == 0) * 0.035
    rgb_w = np.array(wall, float) * (k + stripe)[..., None]
    fy = np.clip((yy - FLOOR) / (PH - FLOOR), 0, 1)
    rgb_f = np.array(FLOORS.get(room, FLOORS['living']), float) * (0.8 + 0.28 * fy)[..., None] * np.ones_like(xx)[..., None]
    rgb = np.where((yy < FLOOR)[..., None], rgb_w, rgb_f)
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert('RGBA')
    d = ImageDraw.Draw(img)
    for y in (628, 662, 706, 760, 826):
        d.line(box(0, y, W, y), fill=(150, 100, 60), width=L(2))
    d.rectangle(box(0, FLOOR - 18, W, FLOOR + 2), fill=(246, 240, 232))
    d.line(box(0, FLOOR + 2, W, FLOOR + 2), fill=(170, 150, 130), width=L(3))
    d.rounded_rectangle(box(660, 60, 960, 330), radius=L(14), fill=(250, 250, 248))
    for i in range(0, 250):
        d.line(box(676, 76 + i, 944, 76 + i), fill=lerpc((120, 190, 250), (205, 235, 255), i / 250))
    for cx_, cy_, s in ((740, 150, 1.0), (880, 230, 0.7)):
        for dx, dy, r in ((-30, 8, 26), (0, 0, 36), (32, 8, 26)):
            d.ellipse(box(cx_ + dx * s - r * s, cy_ + dy * s - r * s, cx_ + dx * s + r * s, cy_ + dy * s + r * s), fill=(255, 255, 255))
    if room == 'office':       # pencerede şehir
        for k_, (bx, bh) in enumerate(((690, 120), (740, 170), (800, 90), (850, 150), (905, 110))):
            d.rectangle(box(bx, 326 - bh, bx + 44, 326), fill=(150, 165, 190))
            for wy in range(int(326 - bh + 12), 316, 26):
                d.rectangle(box(bx + 10, wy, bx + 18, wy + 10), fill=(255, 240, 170)); d.rectangle(box(bx + 26, wy, bx + 34, wy + 10), fill=(255, 240, 170))
    d.rectangle(box(806, 76, 814, 314), fill=(250, 250, 248)); d.rectangle(box(676, 195, 944, 203), fill=(250, 250, 248))
    if room == 'kitchen':      # üst dolap
        for x0 in (40, 190):
            d.rounded_rectangle(box(x0, 50, x0 + 140, 260), radius=L(8), fill=(245, 245, 240), outline=(170, 160, 150), width=L(3))
            d.rounded_rectangle(box(x0 + 110, 140, x0 + 120, 190), radius=L(4), fill=(150, 150, 160))
    elif room == 'bedroom':    # yıldızlı poster
        d.rounded_rectangle(box(70, 80, 250, 300), radius=L(6), fill=(60, 50, 110))
        for sx_, sy_, r_ in ((120, 140, 10), (200, 120, 7), (160, 220, 14), (220, 260, 6), (100, 270, 8)):
            d.ellipse(box(sx_ - r_, sy_ - r_, sx_ + r_, sy_ + r_), fill=(255, 230, 120))
        d.ellipse(box(170, 140, 230, 200), fill=(250, 245, 220)); d.ellipse(box(188, 132, 244, 188), fill=(60, 50, 110))
    elif room == 'bathroom':   # ayna
        d.ellipse(box(60, 60, 260, 320), fill=(200, 200, 205)); d.ellipse(box(74, 74, 246, 306), fill=(200, 230, 245))
        d.line(box(110, 120, 150, 90), fill=(255, 255, 255), width=L(8)); d.line(box(110, 170, 190, 100), fill=(255, 255, 255), width=L(6))
    elif room == 'garage':     # alet panosu
        d.rectangle(box(40, 70, 300, 330), fill=(175, 140, 100))
        for yh in range(85, 330, 24):
            for xh in range(55, 300, 24): d.ellipse(box(xh - 3, yh - 3, xh + 3, yh + 3), fill=(120, 95, 70))
        d.rectangle(box(80, 110, 92, 230), fill=(120, 80, 50)); d.rectangle(box(62, 100, 110, 130), fill=(110, 110, 120))
        d.rectangle(box(170, 110, 182, 260), fill=(150, 150, 160)); d.ellipse(box(158, 92, 194, 128), outline=(150, 150, 160), width=L(10))
        d.rounded_rectangle(box(220, 120, 280, 280), radius=L(8), fill=(220, 60, 50))
    elif room == 'spooky':     # gece penceresi + yarasalar + örümcek ağı + balkabağı
        d.rectangle(box(676, 76, 944, 326), fill=(25, 25, 60))
        d.ellipse(box(840, 100, 910, 170), fill=(250, 240, 200))
        for bx, by in ((730, 150), (790, 230), (880, 260)):
            d.polygon([(L(bx - 26), L(by)), (L(bx - 8), L(by - 8)), (L(bx), L(by + 4)), (L(bx + 8), L(by - 8)), (L(bx + 26), L(by))], fill=(15, 10, 20))
        d.rectangle(box(806, 76, 814, 314), fill=(90, 80, 70)); d.rectangle(box(676, 195, 944, 203), fill=(90, 80, 70))
        for a in range(0, 91, 18):
            ex, ey = rotv(0, 230, -a); d.line(box(0, 0, ex * -1 if False else abs(ex), abs(ey)), fill=(220, 220, 230), width=L(2))
        for r_ in (60, 120, 180): d.arc(box(-r_, -r_, r_, r_), 0, 90, fill=(220, 220, 230), width=L(2))
        put_sphere(img, (255, 140, 30), 180, 250, 150, 120, 0.4)
        d = ImageDraw.Draw(img)
        for dx in (-30, 30): d.polygon([(L(180 + dx - 16), L(240)), (L(180 + dx), L(222)), (L(180 + dx + 16), L(240))], fill=(255, 230, 90))
        d.chord(box(140, 250, 220, 290), 0, 180, fill=(255, 230, 90))
    elif room == 'xmas':       # karlı gece penceresi + ışık zinciri + süslü çam + hediyeler
        d.rectangle(box(676, 76, 944, 326), fill=(28, 34, 80))
        for k in range(26):
            r_ = random.Random(100 + k); sx_, sy_ = r_.uniform(684, 936), r_.uniform(84, 300); rr = r_.uniform(3, 7)
            d.ellipse(box(sx_ - rr, sy_ - rr, sx_ + rr, sy_ + rr), fill=(250, 250, 255))
        d.rectangle(box(676, 300, 944, 326), fill=(245, 248, 255))
        d.rectangle(box(806, 76, 814, 314), fill=(250, 250, 248)); d.rectangle(box(676, 195, 944, 203), fill=(250, 250, 248))
        for k in range(17):   # ışık zinciri
            x_ = 20 + k * 60; y_ = 34 + 16 * math.sin(k * 0.9)
            if k: d.line(box(x_ - 60, 34 + 16 * math.sin((k - 1) * 0.9), x_, y_), fill=(40, 90, 50), width=L(4))
            d.ellipse(box(x_ - 10, y_ + 2, x_ + 10, y_ + 26), fill=[(255, 70, 70), (255, 215, 60), (80, 200, 255), (120, 230, 120)][k % 4])
        wx, wy = 470, 215   # kapı çelengi: dikey kadrajda etiket ve karakter başının arasında görünen boş duvar
        for k in range(28):
            a_ = k * 2 * math.pi / 28; px, py = wx + 82 * math.cos(a_), wy + 82 * math.sin(a_)
            d.ellipse(box(px - 26, py - 26, px + 26, py + 26), fill=[(40, 120, 60), (55, 145, 75), (30, 100, 50)][k % 3])
        for k in range(10):
            a_ = k * 2 * math.pi / 10 + 0.3; px, py = wx + 82 * math.cos(a_), wy + 82 * math.sin(a_)
            d.ellipse(box(px - 9, py - 9, px + 9, py + 9), fill=(220, 40, 50))
        d.polygon([(L(wx), L(wy + 70)), (L(wx - 44), L(wy + 44)), (L(wx - 44), L(wy + 96))], fill=(210, 30, 45))
        d.polygon([(L(wx), L(wy + 70)), (L(wx + 44), L(wy + 44)), (L(wx + 44), L(wy + 96))], fill=(210, 30, 45))
        d.ellipse(box(wx - 14, wy + 56, wx + 14, wy + 84), fill=(240, 60, 70))
    elif room == 'arcade':     # oyun makinesi
        d.rounded_rectangle(box(60, 60, 280, 360), radius=L(16), fill=(30, 20, 60), outline=(80, 220, 255), width=L(6))
        d.rectangle(box(90, 100, 250, 220), fill=(20, 200, 140)); d.rectangle(box(110, 130, 140, 150), fill=(255, 230, 60))
        d.ellipse(box(180, 150, 210, 180), fill=(255, 80, 150))
        for x in (110, 150, 190, 230): d.ellipse(box(x - 12, 260, x + 12, 284), fill=(255, 80, 150) if x % 80 else (80, 220, 255))
    elif room == 'studio':     # ON AIR
        d.rounded_rectangle(box(70, 150, 300, 250), radius=L(14), fill=(200, 30, 40), outline=(255, 120, 120), width=L(6))
        f_ = font(L(54)); tw = d.textlength('ON AIR', font=f_); d.text((L(185) - tw / 2, L(176)), 'ON AIR', font=f_, fill=(255, 255, 255))
    elif room == 'greenhouse': # asılı saksılar
        for x, yb in ((110, 210), (230, 260)):
            d.line(box(x, 40, x, yb - 40), fill=(90, 70, 50), width=L(4))
            d.rounded_rectangle(box(x - 40, yb - 40, x + 40, yb + 10), radius=L(10), fill=(200, 100, 60))
            for k in range(5): d.ellipse(box(x - 60 + k * 26, yb - 70 + (k % 2) * 16, x - 20 + k * 26, yb - 30 + (k % 2) * 16), fill=(70, 170, 80))
    elif room == 'spaceship':  # lomboz + kontrol paneli
        d.ellipse(box(684, 64, 936, 336), fill=(12, 12, 32), outline=(170, 175, 190), width=L(16))
        for k in range(14):
            r_ = random.Random(k); sx_, sy_ = r_.uniform(720, 900), r_.uniform(100, 300); rr = r_.uniform(2, 5)
            d.ellipse(box(sx_ - rr, sy_ - rr, sx_ + rr, sy_ + rr), fill=(255, 255, 230))
        d.ellipse(box(820, 220, 880, 280), fill=(230, 120, 70))
        d.rounded_rectangle(box(50, 120, 300, 280), radius=L(12), fill=(50, 55, 70))
        for k in range(8): d.ellipse(box(75 + (k % 4) * 55, 150 + (k // 4) * 60, 105 + (k % 4) * 55, 180 + (k // 4) * 60), fill=[(255, 80, 80), (80, 220, 120), (255, 220, 60), (80, 170, 255)][k % 4])
    elif room == 'hotel':      # altın çerçeveli tablo
        d.rectangle(box(60, 80, 290, 300), fill=(200, 160, 60)); d.rectangle(box(78, 98, 272, 282), fill=(70, 110, 150))
        d.polygon([(L(78), L(282)), (L(150), L(170)), (L(200), L(230)), (L(272), L(150)), (L(272), L(282))], fill=(60, 130, 90))
    elif room == 'library':    # büyük kitaplık
        d.rectangle(box(30, 40, 320, 360), fill=(95, 60, 40))
        for shelf in (40, 120, 200, 280):
            d.rectangle(box(30, shelf + 72, 320, shelf + 80), fill=(70, 45, 30))
            x = 40
            for j in range(9):
                bw = 20 + (j * 7 + shelf) % 12; bh = 50 + (j * 13 + shelf) % 18
                d.rectangle(box(x, shelf + 72 - bh, x + bw, shelf + 72), fill=[(150, 50, 50), (50, 90, 150), (190, 150, 60), (60, 120, 80), (110, 70, 140)][(j + shelf // 40) % 5])
                x += bw + 4
    elif room == 'gym':        # motivasyon posteri
        d.rounded_rectangle(box(50, 70, 290, 320), radius=L(8), fill=(30, 30, 35), outline=(255, 210, 50), width=L(6))
        for i_, (tx, sz_) in enumerate((('NO', 40), ('PAIN', 46), ('NO', 40), ('GAIN', 46))):
            f_ = font(L(sz_)); tw = d.textlength(tx, font=f_)
            d.text((L(170) - tw / 2, L(95 + i_ * 54)), tx, font=f_, fill=(255, 210, 50) if i_ % 2 else (255, 255, 255))
    elif room == 'diner':      # neon tabela
        d.rounded_rectangle(box(70, 150, 310, 290), radius=L(20), fill=(40, 30, 50), outline=(255, 80, 150), width=L(8))
        f_ = font(L(76)); tw = d.textlength('EAT', font=f_)
        d.text((L(190) - tw / 2, L(176)), 'EAT', font=f_, fill=(255, 120, 190))
    elif room == 'cafe':       # tebeşir menü
        d.rounded_rectangle(box(40, 70, 300, 330), radius=L(8), fill=(120, 80, 50))
        d.rectangle(box(54, 84, 286, 316), fill=(40, 50, 45))
        bloop_menu = [(170, 120, 'MENU'), (170, 190, 'coffee ~ 3'), (170, 240, 'cake ~ 4'), (170, 290, 'tea ~ 2')]
        for x_, y_, tx in bloop_menu:
            f_ = font(L(30 if tx == 'MENU' else 22)); tw = d.textlength(tx, font=f_)
            d.text((L(x_) - tw / 2, L(y_) - L(16)), tx, font=f_, fill=(235, 235, 225))
    elif room == 'office':     # kitaplık
        d.rectangle(box(50, 60, 280, 340), fill=(130, 90, 60))
        for shelf in (60, 150, 240):
            d.rectangle(box(50, shelf + 82, 280, shelf + 90), fill=(100, 65, 40))
            x = 62
            for j in range(7):
                bw = 22 + (j * 7) % 13; bh = 58 + (j * 11) % 20
                d.rectangle(box(x, shelf + 82 - bh, x + bw, shelf + 82), fill=[(200, 70, 70), (70, 120, 200), (240, 190, 60), (90, 170, 110), (160, 100, 190)][(j + shelf) % 5])
                x += bw + 5
    else:
        d.rounded_rectangle(box(60, 90, 240, 240), radius=L(6), fill=(120, 80, 50))
        d.rectangle(box(74, 104, 226, 226), fill=(170, 220, 240))
        d.polygon([(L(74), L(226)), (L(130), L(150)), (L(170), L(200)), (L(200), L(170)), (L(226), L(226))], fill=(90, 170, 90))
        d.ellipse(box(180, 118, 210, 148), fill=(255, 210, 60))
    put_shadow(img, (TX0 + TX1) / 2, GY + 6, 470, 46)
    for x in (TX0 + 30, TX1 - 30):
        put(img, cyl((120, 72, 40), 26, 250, 6), x, 690)
    d.rounded_rectangle(box(TX0 - 12, TTOP - 10, TX1 + 12, TTOP + 14), radius=L(10), fill=(212, 148, 92))
    d.rounded_rectangle(box(TX0 - 12, TTOP + 8, TX1 + 12, TTOP + 40), radius=L(8), fill=(150, 90, 50))
    d.line(box(TX0 - 4, TTOP + 10, TX1 + 4, TTOP + 10), fill=(230, 175, 120), width=L(3))
    return img


def bg(wall, v):
    room = PLAN.get('room', 'living') if PLAN else 'living'
    return background(wall if v == 'N' else lerpc(wall, (110, 45, 90), 0.3), room).copy()


# ---------------------------------------------------------------- karakter
def hand_default(i, cx=CX, gy=GY, sx=1.0, sy=1.0):
    cy = gy - 26 - R * sy
    return (cx - R * sx - 24, cy + 52) if i == 0 else (cx + R * sx + 24, cy + 52)


def mouth_y(sy=1.0): return GY - 26 - R * sy + 52 * sy
def head_top(sy=1.0): return GY - 26 - 2 * R * sy


def draw_char(img, cx, gy, o):
    t = o.get('t', 0.0)
    lvl = speaking(t)
    if lvl > 0.12:   # dudak senkronu: ses yüksekliğine göre ağız açıklığı
        o = dict(o, mouth='open', mo=min(1.0, 0.3 + 0.9 * lvl))
    b = math.sin(t * 3.4) * 0.018
    sx = o.get('sx', 1.0) * (1 - b); sy = o.get('sy', 1.0) * (1 + b)
    col = o.get('color', CHAR['color']); acc = CHAR['acc']
    rx, ry = R * sx, R * sy; cy = gy - 26 - ry
    put_shadow(img, cx, gy + 2, rx * 2.4, 52)
    for s in (-1, 1): put_sphere(img, CHAR['shoe'], cx + s * 58, gy - 18, 96, 52, 0.6)
    d = ImageDraw.Draw(img)
    if acc == 'antenna':
        ang = math.sin(t * 4.1) * 8 + o.get('ant', 0)
        tipx = cx + math.sin(math.radians(ang)) * 72; tipy = cy - ry - math.cos(math.radians(ang)) * 72 + 10
        d.line(box(cx, cy - ry + 14, tipx, tipy), fill=lerpc(col, (0, 0, 0), 0.4), width=L(7))
        put_sphere(img, ANT, tipx, tipy, 36, 36, 0.7)
    elif acc == 'spikes':
        for a in (-38, -12, 14, 40):
            px, py = rotv(0, -ry - 18, a)
            put_rot(img, sphere(lerpc(col, (255, 120, 0), 0.35), 46, 96, 0.5), cx + px * 0.95, cy + py * 0.95, a + math.sin(t * 5 + a) * 4)
    if acc == 'ponytail':
        put_rot(img, sphere((120, 75, 45), 90, 170, 0.4), cx + rx * 0.95, cy - ry * 0.35 + math.sin(t * 5) * 6, -25)
    put_sphere(img, col, cx, cy, 2 * rx, 2 * ry, 0.45)
    d = ImageDraw.Draw(img)
    if acc == 'ponytail':
        d.chord(box(cx - 0.9 * rx, cy - ry - 6, cx + 0.9 * rx, cy - ry + 90 * sy), 180, 360, fill=(120, 75, 45))
        put_sphere(img, (230, 60, 90), cx + rx * 0.82, cy - ry * 0.55, 34, 34, 0.5)
        d = ImageDraw.Draw(img)
    if acc == 'crown':
        top = cy - ry + 6
        pts = [(cx - 70, top + 10), (cx - 70, top - 50), (cx - 35, top - 20), (cx, top - 64), (cx + 35, top - 20), (cx + 70, top - 50), (cx + 70, top + 10)]
        d.polygon([(L(x), L(y)) for x, y in pts], fill=(250, 200, 50), outline=DARK)
        for x in (-35, 0, 35): put_sphere(img, (230, 60, 90) if x else (80, 160, 240), cx + x, top - 6, 18, 18, 0.6)
        d = ImageDraw.Draw(img)
    if acc == 'cap':
        capc = (40, 95, 205)
        d.chord(box(cx - 0.8 * rx, cy - ry - 16, cx + 0.8 * rx, cy - ry + 112 * sy), 180, 360, fill=capc, outline=DARK, width=L(5))
        d.rounded_rectangle(box(cx + 0.1 * rx, cy - ry + 36 * sy, cx + 1.05 * rx, cy - ry + 60 * sy), radius=L(10),
                            fill=lerpc(capc, (0, 0, 0), 0.25), outline=DARK, width=L(4))
        d.ellipse(box(cx - 12, cy - ry - 26, cx + 12, cy - ry - 4), fill=lerpc(capc, (255, 255, 255), 0.3))
    if acc == 'beanie':
        bc = (40, 170, 160)
        d.chord(box(cx - 0.86 * rx, cy - ry - 20, cx + 0.86 * rx, cy - ry + 130 * sy), 180, 360, fill=bc, outline=DARK, width=L(5))
        d.rounded_rectangle(box(cx - 0.84 * rx, cy - ry + 34 * sy, cx + 0.84 * rx, cy - ry + 62 * sy), radius=L(10),
                            fill=lerpc(bc, (255, 255, 255), 0.25), outline=DARK, width=L(4))
        put_sphere(img, (255, 255, 255), cx, cy - ry - 26, 48, 48, 0.3)
        d = ImageDraw.Draw(img)
    if acc == 'headphones':
        d.arc(box(cx - rx - 8, cy - ry - 24, cx + rx + 8, cy + ry * 0.3), 180, 360, fill=(45, 45, 55), width=L(16))
        for s_ in (-1, 1): put_sphere(img, (230, 60, 90), cx + s_ * (rx + 2), cy - 24 * sy, 64, 104, 0.6)
        d = ImageDraw.Draw(img)
    # 2026-11-30 yeni oyuncular (kullanıcı: yeni oyuncular) — kendi aksesuarları
    if acc == 'tophat':
        top = cy - ry + 14
        d.rounded_rectangle(box(cx - 92, top - 14, cx + 92, top + 10), radius=L(8), fill=(30, 30, 38), outline=DARK, width=L(4))
        d.rounded_rectangle(box(cx - 58, top - 120, cx + 58, top - 8), radius=L(8), fill=(30, 30, 38), outline=DARK, width=L(4))
        d.rectangle(box(cx - 58, top - 40, cx + 58, top - 22), fill=(220, 40, 60))
    if acc == 'partyhat':
        top = cy - ry + 10; sw = math.sin(t * 3) * 4
        tri(img, [(cx - 58, top + 6), (cx + 58, top + 6), (cx + sw, top - 130)], (90, 200, 250))
        d = ImageDraw.Draw(img)
        for k_, c_ in enumerate(((255, 220, 60), (255, 90, 150), (255, 255, 255))):
            y_ = top - 18 - k_ * 36; w_ = 50 - k_ * 14
            d.ellipse(box(cx + sw * k_ / 3 - 9, y_ - 9, cx + sw * k_ / 3 + 9, y_ + 9), fill=c_)
        put_sphere(img, (255, 220, 60), cx + sw, top - 136, 30, 30, 0.6)
        d = ImageDraw.Draw(img)
    if acc == 'horns':
        for s_ in (-1, 1):
            hx = cx + s_ * rx * 0.55; hy = cy - ry * 0.86
            tri(img, [(hx - 22, hy + 10), (hx + 22, hy + 10), (hx + s_ * 14, hy - 62)], (255, 245, 230))
        d = ImageDraw.Draw(img)
    if acc == 'bandana':
        bc = (230, 50, 60); by_ = cy - ry * 0.7
        d.chord(box(cx - 0.9 * rx, cy - ry - 8, cx + 0.9 * rx, cy - ry + 150 * sy), 180, 360, fill=bc, outline=DARK, width=L(5))
        for k_ in range(5): d.ellipse(box(cx - 80 + k_ * 40 - 6, by_ - 40, cx - 80 + k_ * 40 + 6, by_ - 28), fill=(255, 255, 255))
        tri(img, [(cx + rx * 0.8, by_ - 10), (cx + rx * 1.25, by_ - 40 + math.sin(t * 6) * 8), (cx + rx * 1.2, by_ + 20)], bc)
        d = ImageDraw.Draw(img)
    puff = o.get('puff', 0.0)
    for s in (-1, 1):
        if puff > 0.02:
            put_sphere(img, lerpc(col, (255, 255, 255), 0.12), cx + s * 74 * sx, cy + 40 * sy, 84 * puff, 74 * puff, 0.4)
        else:
            put(img, fade(sphere((255, 110, 160), 46, 26, 0.0), 0.45), cx + s * 92 * sx, cy + 30 * sy)
    eyes = o.get('eyes', 'normal'); look = o.get('look', (0.0, 0.0))
    blink = o.get('blink', 1.0)
    if (t % 3.3) < 0.12 and eyes != 'crazy': blink = min(blink, 0.08)
    es = o.get('eye_s', 1.0)
    rnd = random.Random(int(t * FPS) * 7 + 3)
    br = o.get('brow')
    for side in (-1, 1):
        ex = cx + side * 50 * sx; ey = cy - 28 * sy
        if eyes == 'happy':
            d.arc(box(ex - 30, ey - 18, ex + 30, ey + 30), 200, 340, fill=DARK, width=L(9))
            continue
        erx, ery, pr, jx, jy = 36 * es, 48 * es, 17, 0.0, 0.0
        bl = blink
        if eyes == 'crazy':
            k = 1.22 if side == 1 else 1.02
            erx *= k; ery *= k; pr = 8
            jx, jy = rnd.uniform(-2.5, 2.5), rnd.uniform(-2.5, 2.5)
            if side == -1 and (t % 1.7) < 0.1: bl = 0.55
        if eyes == 'sleepy': bl = min(bl, 0.4)
        e_ry = max(3, ery * bl)
        d.ellipse(box(ex - erx, ey - e_ry, ex + erx, ey + e_ry), fill=(255, 255, 255), outline=DARK, width=L(4))
        if eyes == 'crazy':
            for vy in (-0.4, 0.3):
                x0 = ex + side * erx * 0.95; y0 = ey + vy * e_ry
                d.line(box(x0, y0, x0 - side * 14, y0 + 6), fill=(230, 60, 70), width=L(2))
        if bl > 0.3:
            px = ex + look[0] * (erx - pr - 6) + jx; py = ey + look[1] * (e_ry - pr - 6) + jy + 3
            d.ellipse(box(px - pr, py - pr, px + pr, py + pr), fill=DARK)
            if pr > 10:
                hx, hy = px - pr * 0.45, py - pr * 0.45
                d.ellipse(box(hx - 5, hy - 5, hx + 5, hy + 5), fill=(255, 255, 255))
        if acc == 'bow':  # kirpikler
            for k in (0, 1, 2):
                a = math.radians(-150 + k * 25) if side == -1 else math.radians(-30 - k * 25)
                x0, y0 = ex + math.cos(a) * erx, ey + math.sin(a) * e_ry
                d.line(box(x0, y0, x0 + math.cos(a) * 14, y0 + math.sin(a) * 14), fill=DARK, width=L(4))
        if br:
            top = ey - e_ry - 12
            if br == 'angry': p0, p1 = (ex - side * 26, top + 8), (ex + side * 34, top - 14)
            else: p0, p1 = (ex - side * 26, top - 12), (ex + side * 34, top + 2)
            d.line(box(p0[0], p0[1], p1[0], p1[1]), fill=DARK, width=L(10))
    if acc == 'glasses':
        gy_ = cy - 28 * sy
        for side in (-1, 1):
            ex = cx + side * 50 * sx
            d.ellipse(box(ex - 50 * es, gy_ - 54 * es, ex + 50 * es, gy_ + 54 * es), outline=DARK, width=L(9))
        d.line(box(cx - 4 * sx, gy_ - 6, cx + 4 * sx, gy_ - 6), fill=DARK, width=L(9))
    if acc == 'unibrow' and not br and eyes != 'happy':
        yb = cy - 28 * sy - 48 * es - 16
        d.line([(L(cx - 88 * sx), L(yb + 6)), (L(cx), L(yb - 4)), (L(cx + 88 * sx), L(yb + 6))], fill=DARK, width=L(13), joint='curve')
    if acc == 'bow':
        bx, by = cx + 70 * sx, cy - ry * 0.82
        for s in (-1, 1): put_rot(img, sphere((235, 50, 90), 58, 40, 0.6), bx + s * 30, by, s * 20)
        put_sphere(img, (255, 80, 120), bx, by, 26, 26, 0.6)
        d = ImageDraw.Draw(img)
    m = o.get('mouth', 'smile'); mx, my = cx, cy + 52 * sy; ma = o.get('mo', 1.0)
    if m == 'smile':
        d.arc(box(mx - 42, my - 34, mx + 42, my + 22), 25, 155, fill=DARK, width=L(8))
    elif m == 'flat':
        d.line(box(mx - 24, my, mx + 24, my), fill=DARK, width=L(8))
    elif m == 'open':
        w = 32 + 20 * ma; h = 12 + 52 * ma
        d.ellipse(box(mx - w, my - h * 0.4, mx + w, my + h * 0.75), fill=(110, 25, 40), outline=DARK, width=L(5))
        if h > 28:
            d.chord(box(mx - w * 0.55, my + h * 0.28, mx + w * 0.55, my + h * 1.0), 180, 360, fill=(240, 110, 130))
    elif m == 'grin':
        w = 76 * ma; ey0, ey1 = my - 40, my + 46; ecy, ery_ = (ey0 + ey1) / 2, (ey1 - ey0) / 2
        d.chord(box(mx - w, ey0, mx + w, ey1), 0, 180, fill=(255, 255, 255), outline=DARK, width=L(5))
        d.line(box(mx - w + 12, ecy + 20, mx + w - 12, ecy + 20), fill=DARK, width=L(3))
        for dx in range(-56, 57, 19):
            if abs(dx) < w - 8:
                yb = ecy + ery_ * math.sqrt(max(0, 1 - (dx / w) ** 2)) - 3
                d.line(box(mx + dx, ecy + 2, mx + dx, yb), fill=DARK, width=L(3))
    elif m == 'o':
        s = 1 + 0.3 * ma
        d.ellipse(box(mx - 14 * s, my - 6 * s, mx + 14 * s, my + 22 * s), fill=(110, 25, 40), outline=DARK, width=L(4))
    elif m == 'chew':
        k = abs(math.sin(t * 16))
        d.ellipse(box(mx - 26, my - 2 - 6 * k, mx + 26, my + 10 + 8 * k), fill=(110, 25, 40), outline=DARK, width=L(4))
    if acc == 'sunglasses':   # alnın üstünde (gözler ifade için açık kalsın)
        gy_ = cy - ry * 0.62
        for s_ in (-1, 1): d.rounded_rectangle(box(cx + s_ * 46 - 38, gy_ - 20, cx + s_ * 46 + 38, gy_ + 22), radius=L(14), fill=(30, 30, 40), outline=(255, 255, 255), width=L(3))
        d.line(box(cx - 8, gy_ - 6, cx + 8, gy_ - 6), fill=(30, 30, 40), width=L(6))
    if acc == 'bowtie':
        by_ = cy + ry * 0.78
        tri(img, [(cx, by_), (cx - 60, by_ - 30), (cx - 60, by_ + 30)], (220, 40, 60)); tri(img, [(cx, by_), (cx + 60, by_ - 30), (cx + 60, by_ + 30)], (220, 40, 60))
        put_sphere(img, (180, 30, 50), cx, by_, 26, 26, 0.4)
    if acc == 'scarf':
        sy_ = cy + ry * 0.6
        d.rounded_rectangle(box(cx - rx * 0.85, sy_ - 22, cx + rx * 0.85, sy_ + 22), radius=L(18), fill=(60, 170, 220), outline=DARK, width=L(4))
        d.rounded_rectangle(box(cx + 40, sy_ - 4, cx + 84, sy_ + 90), radius=L(14), fill=(60, 170, 220), outline=DARK, width=L(4))
    if acc == 'flower':
        fx, fy = cx - 72 * sx, cy - ry * 0.8
        for a in range(0, 360, 72):
            px, py = rotv(0, -24, a); put_sphere(img, (255, 255, 255), fx + px, fy + py, 34, 34, 0.3)
        put_sphere(img, (255, 200, 60), fx, fy, 26, 26, 0.5)
    if acc == 'mustache':
        for s_ in (-1, 1): put_rot(img, sphere((85, 50, 30), 96, 34, 0.3), mx + s_ * 40, my - 24, s_ * 14)
    hs = o.get('hands', [None, None]); bob = math.sin(t * 3.4 + 1) * 5
    dflt = [(cx - rx - 24, cy + 52 + bob), (cx + rx + 24, cy + 52 - bob)]
    for i in (0, 1):
        p = hs[i] if hs[i] is not None else dflt[i]
        put_sphere(img, HANDC, p[0], p[1], 74, 68, 0.55)
    return dict(cy=cy, mx=mx, my=my, ry=ry)


def hand(img, p): put_sphere(img, HANDC, p[0], p[1], 74, 68, 0.55)


# ---------------------------------------------------------------- çekiç (saat + balkabağı)
@lru_cache(None)
def hammer_spr(lh):
    half = lh + 140
    im = Image.new('RGBA', (L(2 * half), L(2 * half)), (0, 0, 0, 0)); c = half
    put(im, cyl((240, 190, 95), 30, lh + 30, 12), c, c - lh / 2 + 15)
    put(im, cyl((220, 45, 50), 130, 250, 22).rotate(90, expand=True), c, c - lh)
    for s in (-1, 1): put(im, cyl((255, 200, 40), 138, 30, 10).rotate(90, expand=True), c + s * 122, c - lh)
    return im


HPIV = (CX + R + 30, GY - 26 - R - 20)


def hammer_angle(tt, tgt, rise, imps):
    """Çekiç açısı: rise'da arkadan yükselir, her imps anında hedefe iner; None = görünmez."""
    dx, dy = tgt[0] - HPIV[0], tgt[1] - HPIV[1]
    lh = int(math.hypot(dx, dy)); th = math.degrees(math.atan2(dx, -dy))
    if tt < rise: return None, lh
    if tt < rise + 0.5: return lerp(-170, -30, back(seg(tt, rise, rise + 0.5))), lh
    i1 = imps[0]
    if tt < i1 - 0.15: return -30 + math.sin(tt * 60) * 2, lh
    if tt < i1: return lerp(-30, th, seg(tt, i1 - 0.15, i1) ** 2), lh
    for k, imp in enumerate(imps):
        nxt = imps[k + 1] if k + 1 < len(imps) else None
        if nxt is None or tt < nxt - 0.35:
            return th - spring(tt - imp, 6, 20, 6), lh
        if tt < nxt - 0.1: return lerp(th, th - 55, sm(seg(tt, nxt - 0.35, nxt - 0.1))), lh
        if tt < nxt: return lerp(th - 55, th, seg(tt, nxt - 0.1, nxt) ** 2), lh
    return th, lh


def draw_hammer(img, ang, lh):
    if ang is not None:
        put_rot(img, hammer_spr(lh), HPIV[0], HPIV[1], ang); hand(img, HPIV)


# ---------------------------------------------------------------- gag: kurabiye
PLX = 840


@lru_cache(None)
def cookie_front(bites):
    sz = 100; n = L(sz)
    im = sphere(COOKIE, sz, sz, 0.25).copy(); d = ImageDraw.Draw(im)
    rnd = random.Random(5)
    for _ in range(9):
        a = rnd.uniform(0, 6.28); rr = rnd.uniform(0, 0.33) * n
        x = n / 2 + math.cos(a) * rr; y = n / 2 + math.sin(a) * rr; s = rnd.uniform(5, 9) * S
        d.ellipse([x - s, y - s, x + s, y + s], fill=(80, 45, 25, 255))
    a = im.getchannel('A'); da = ImageDraw.Draw(a)
    for bx, by in ((0.02, 0.42), (0.08, 0.8), (0.1, 0.08), (0.42, 0.5))[:bites]:
        rr = 0.3 * n; da.ellipse([bx * n - rr, by * n - rr, bx * n + rr, by * n + rr], fill=0)
    im.putalpha(Image.fromarray(np.minimum(np.array(a), np.array(im.getchannel('A')))))
    return im


def draw_plate_stack(img, n):
    put_sphere(img, (245, 245, 250), PLX, TTOP - 4, 250, 46, 0.6)
    for i in range(n):
        put_sphere(img, COOKIE, PLX, TTOP - 22 - i * 24, 124, 40, 0.3)


def gag_cookie(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    if v == 'N':
        hd = hand_default(1); top = (PLX, TTOP - 22 - 5 * 24); hm = (CX + 128, my + 24)
        if tt < 0.5: hr = lp(hd, top, sm(seg(tt, 0, 0.5)))
        elif tt < 2.75: hr = lp(top, hm, sm(seg(tt, 0.5, 0.9)))
        else: hr = lp(hm, hd, sm(seg(tt, 2.75, 3.1)))
        bt = [1.1, 1.6, 2.1, 2.6]
        bites = sum(1 for b in bt if tt >= b)
        mouth, mo = 'smile', 1.0
        for b in bt:
            if b - 0.18 <= tt < b: mouth, mo = 'open', 0.6
            elif b <= tt < b + 0.35: mouth = 'chew'
        o.update(hands=[None, hr], mouth=mouth, mo=mo, look=(0.9, 0.1) if tt < 0.9 else (0.6, 0.3))
        if tt > 2.8: o.update(eyes='happy')
        draw_plate_stack(img, 6 if tt < 0.5 else 5)
        draw_char(img, CX, GY, o)
        if tt >= 0.5 and bites < 4:
            put(img, cookie_front(bites), hr[0] - 32, hr[1] - 42); hand(img, hr)
        for b in bt:
            particles(img, int(b * 10), b, tt, 5, (CX + 40, my), (-80, 140), (-260, -60), 2200, [COOKIE], (11, 15), 0.6)
    else:
        Ls = [0.6 + i * 0.36 for i in range(6)]; FL = 0.32
        launched = sum(1 for a in Ls if tt >= a)
        arrived = [a + FL for a in Ls if tt >= a + FL]
        g = 0.065 * len(arrived)
        wob = spring(tt - arrived[-1], 0.07, 22, 5) if arrived else 0.0
        burp = spring(tt - 3.0, 0.12, 20, 4) if tt >= 3.0 else 0.0
        sx = 1 + g + wob + burp; sy = 1 + g * 0.8 - wob * 0.6 - burp * 0.6
        mouth, mo = 'grin', 1.0
        if 0.45 <= tt < 2.75: mouth = 'open'
        if 3.0 <= tt < 3.45: mouth, mo = 'open', 0.8
        eyes = 'happy' if 3.5 <= tt < 4.3 else 'crazy'
        o.update(sx=sx, sy=sy, mouth=mouth, mo=mo, eyes=eyes, brow='angry', look=(0.9, 0.05) if tt < 2.6 else (0, 0))
        draw_plate_stack(img, 6 - launched)
        info = draw_char(img, CX, GY, o)
        for i, a in enumerate(Ls):
            u = (tt - a) / FL
            if 0 <= u < 1:
                st = (PLX, TTOP - 22 - (5 - i) * 24)
                x = lerp(st[0], CX, u); y = lerp(st[1], info['my'] + 10, u) - 170 * math.sin(math.pi * u)
                put_rot(img, scaled(cookie_front(0), lerp(1, 0.55, u)), x, y, 720 * u)
        if 3.0 <= tt < 4.3:
            put_text(img, 'BURP!', CX + 250, info['my'] - 170, 100, (140, 230, 90), scale=back(seg(tt, 3.0, 3.2)), rot=-12)
        if 3.0 <= tt < 3.4: shake = 14 * (1 - seg(tt, 3.0, 3.4))
    return shake


# ---------------------------------------------------------------- gag: çalar saat
CLX = 840


@lru_cache(None)
def clock_spr():
    im = Image.new('RGBA', (L(220), L(230)), (0, 0, 0, 0))
    for s in (-1, 1): put_sphere(im, (60, 60, 72), 110 + s * 50, 212, 36, 30)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(box(100, 22, 120, 60), radius=L(4), fill=(70, 70, 80))
    for s in (-1, 1): put_sphere(im, (255, 205, 50), 110 + s * 54, 62, 76, 64, 0.7)
    put_sphere(im, (225, 45, 55), 110, 135, 172, 172, 0.5)
    put_sphere(im, (255, 255, 250), 110, 138, 130, 130, 0.15)
    d = ImageDraw.Draw(im)
    for k in range(12):
        a = k * math.pi / 6; r0, r1 = (48, 58) if k % 3 == 0 else (52, 58)
        d.line(box(110 + math.cos(a) * r0, 138 + math.sin(a) * r0, 110 + math.cos(a) * r1, 138 + math.sin(a) * r1), fill=DARK, width=L(3))
    d.line(box(110, 138, 110, 96), fill=DARK, width=L(6)); d.line(box(110, 138, 140, 150), fill=DARK, width=L(6))
    d.ellipse(box(103, 131, 117, 145), fill=(225, 45, 55))
    return im


def draw_clock(img, f=1.0, ring_t=None, jit=1.0):
    spr = clock_spr(); rot = dx = 0.0
    if ring_t is not None:
        rot = math.sin(ring_t * 75) * 7 * jit; dx = math.sin(ring_t * 53) * 4 * jit
    if f < 0.999:
        spr = spr.resize((int(spr.width * (1 + (1 - f) * 0.7)), max(2, int(spr.height * f))), Image.BILINEAR)
    put_rot(img, spr, CLX + dx, TTOP + 2 - spr.height / S / 2, rot)
    if ring_t is not None and jit > 0.5:
        idx = int(ring_t / 0.14) % 2
        put_text(img, 'RING!', CLX + (-95 if idx else 95), TTOP - 285, 62, (255, 230, 60), rot=-15 if idx else 15)


def gag_alarm(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        hd = hand_default(1); top = (CLX, TTOP - 238); press = (CLX, TTOP - 220)
        if tt < 0.6: hr = hd
        elif tt < 1.1: hr = lp(hd, top, sm(seg(tt, 0.6, 1.1)))
        elif tt < 1.35: hr = lp(top, press, math.sin(math.pi * seg(tt, 1.1, 1.35)))
        else: hr = lp(top, hd, sm(seg(tt, 1.35, 1.8)))
        f = 1 - 0.08 * math.sin(math.pi * seg(tt, 1.15, 1.35))
        eyes, mouth, mo = 'sleepy', 'flat', 1.0
        if 1.4 <= tt < 2.3: mouth, mo = 'open', 0.3 + 0.7 * math.sin(math.pi * seg(tt, 1.4, 2.3))
        if tt >= 2.3: eyes, mouth = 'happy', 'smile'
        draw_clock(img, f, t if 0 <= t < 1.2 else None)
        o.update(hands=[None, hr], eyes=eyes, mouth=mouth, mo=mo, look=(1, -0.3))
        draw_char(img, CX, GY, o)
    else:
        imp1, imp2 = 1.5, 3.05
        f = 1.0
        if tt >= imp1: f = 0.28 + spring(tt - imp1, 0.08, 26, 7)
        if tt >= imp2: f = 0.13 + spring(tt - imp2, 0.05, 26, 7)
        ang, lh = hammer_angle(tt, (CLX, TTOP - 105), 0.6, [imp1, imp2])
        if t < 0.4: eyes, mouth, brow = 'sleepy', 'flat', None
        else: eyes, mouth, brow = ('happy' if tt > 3.6 else 'crazy'), 'grin', 'angry'
        ring_t = t if 0 <= t < imp1 else (t if 2.35 <= t < 2.6 else None)
        draw_clock(img, f, ring_t, 1.0 if t < imp1 else 0.3)
        if 2.35 <= t < 2.9: put_text(img, 'ring...', CLX + 60, TTOP - 120, 42, (255, 230, 60), rot=10)
        particles(img, 11, imp1, tt, 9, (CLX, TTOP - 40), (-380, 460), (-950, -480), 2400,
                  [(150, 150, 165), (255, 205, 50), (225, 45, 55), (60, 60, 72)], (18, 40))
        o.update(hands=[None, HPIV if ang is not None else None], eyes=eyes, mouth=mouth, brow=brow, look=(1, -0.2))
        draw_char(img, CX, GY, o)
        draw_hammer(img, ang, lh)
        if imp1 <= tt < 2.2: put_text(img, 'SMASH!', CLX - 20, TTOP - 330, 96, (255, 90, 70), scale=back(seg(tt, imp1, imp1 + 0.2)), rot=-8)
        if imp2 <= tt < 3.8: put_text(img, 'BONK!', CLX - 20, TTOP - 330, 96, (255, 200, 60), scale=back(seg(tt, imp2, imp2 + 0.2)), rot=8)
        if imp1 <= tt < imp1 + 0.35: shake = 18 * (1 - seg(tt, imp1, imp1 + 0.35))
        if imp2 <= tt < imp2 + 0.35: shake = 22 * (1 - seg(tt, imp2, imp2 + 0.35))
    return shake


# ---------------------------------------------------------------- gag: ketçap
PFX = 820
BREST = (985, TTOP - 115)


@lru_cache(None)
def fries_spr():
    im = Image.new('RGBA', (L(300), L(170)), (0, 0, 0, 0))
    put_sphere(im, (245, 245, 250), 150, 140, 262, 44, 0.6)
    rnd = random.Random(3)
    for _ in range(13):
        put_rot(im, cyl((250, 200, 70), 18, 82, 6), rnd.uniform(85, 215), rnd.uniform(100, 118), rnd.uniform(-32, 32))
    return im


@lru_cache(None)
def bottle_spr():
    im = Image.new('RGBA', (L(100), L(290)), (0, 0, 0, 0))
    put(im, cyl((250, 250, 250), 26, 22, 6), 50, 38)
    put(im, cyl((250, 250, 250), 52, 34, 10), 50, 60)
    put(im, cyl(KETCHUP, 84, 192, 34), 50, 168)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(box(12, 140, 88, 200), radius=L(8), fill=(255, 250, 235))
    lab = text_spr('KETCHUP', L(15), KETCHUP, (255, 250, 235))
    im.paste(lab, (L(50) - lab.width // 2, L(170) - lab.height // 2), lab)
    return im


def nozzle(c, ang):
    v = rotv(0, -117, ang); return (c[0] + v[0], c[1] + v[1])


def gag_ketchup(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); grab = (BREST[0] - 48, BREST[1] + 30)
    put(img, fries_spr(), PFX, TTOP - 75)
    if v == 'N':
        over = (PFX - 40, TTOP - 250)
        if tt < 0.5: bc, ang = BREST, 0.0
        elif tt < 2.1: u = sm(seg(tt, 0.5, 1.0)); bc, ang = lp(BREST, over, u), 150 * u
        elif tt < 2.6: u = sm(seg(tt, 2.1, 2.6)); bc, ang = lp(over, BREST, u), 150 * (1 - u)
        else: bc, ang = BREST, 0.0
        if tt < 0.5: hr = lp(hd, grab, sm(seg(tt, 0, 0.5)))
        elif tt < 2.6: off = rotv(-48, 30, ang); hr = (bc[0] + off[0], bc[1] + off[1])
        else: hr = lp(grab, hd, sm(seg(tt, 2.6, 2.9)))
        nz = nozzle(over, 150)
        for i, d0 in enumerate((1.15, 1.5, 1.85)):
            dt = tt - d0; ox = (-30, 12, 44)[i]
            if dt >= 0.22: put_sphere(img, KETCHUP, nz[0] + ox, TTOP - 70, 30, 18, 0.7)
            elif dt >= 0: put_sphere(img, KETCHUP, nz[0] + ox * dt / 0.22, nz[1] + 1500 * dt * dt + 10, 16, 22, 0.7)
        o.update(hands=[None, hr], look=(1, 0.3), eyes='happy' if tt > 2.7 else 'normal')
        draw_char(img, CX, GY, o)
        put_rot(img, bottle_spr(), bc[0], bc[1], ang); hand(img, hr)
    else:
        fill = sm(seg(tt, 1.3, 3.0))
        sx, sy = 1 + 0.12 * fill, 1 + 0.06 * fill
        if tt >= 3.3: sx += spring(tt - 3.3, 0.1, 20, 5); sy -= spring(tt - 3.3, 0.06, 20, 5)
        my = mouth_y(sy); above = (CX + 4, my - 227)
        tossed = False
        if tt < 0.5: bc, ang = BREST, 0.0
        elif tt < 1.1: u = sm(seg(tt, 0.5, 1.1)); bc, ang = lp(BREST, above, u), 180 * u
        elif tt < 3.0: bc, ang = (above[0] + math.sin(tt * 40) * 2, above[1]), 180.0
        else:
            dt = tt - 3.0; tossed = True
            bc, ang = (above[0] + 700 * dt, above[1] - 500 * dt + 1400 * dt * dt), 180 + 900 * dt
        if tt < 0.5: hr = lp(hd, grab, sm(seg(tt, 0, 0.5)))
        elif tt < 3.0: off = rotv(-48, 30, ang); hr = (bc[0] + off[0], bc[1] + off[1])
        else: hr = None
        mouth, mo = 'grin', 1.0
        if 1.0 <= tt < 3.05: mouth, mo = 'open', 0.8 + 0.2 * math.sin(tt * 20)
        if 3.3 <= tt < 3.7: mouth, mo = 'open', 0.7
        eyes = 'happy' if 3.3 <= tt < 4.3 else 'crazy'
        o.update(sx=sx, sy=sy, color=lerpc(CHAR['color'], (232, 45, 45), fill), hands=[None, hr],
                 mouth=mouth, mo=mo, eyes=eyes, brow='angry', look=(1, 0.2) if tt < 1.0 else (0, -1))
        info = draw_char(img, CX, GY, o)
        if 1.1 <= tt < 3.0:
            nz = nozzle(bc, 180); d = ImageDraw.Draw(img)
            pts = [(L(nz[0] + math.sin(tt * 30 + k) * 3), L(lerp(nz[1], info['my'], k / 8))) for k in range(9)]
            d.line(pts, fill=KETCHUP, width=L(22), joint='curve')
            d.line([(x - L(4), y) for x, y in pts], fill=(255, 110, 100), width=L(4))
        if not tossed or bc[1] < PH + 200:
            put_rot(img, bottle_spr(), bc[0], bc[1], ang)
        if hr is not None: hand(img, hr)
        if 3.3 <= tt < 4.4:
            put_text(img, 'AHHH!', CX + 250, info['cy'] - 120, 100, (255, 120, 90), scale=back(seg(tt, 3.3, 3.5)), rot=-10)
    return shake


# ---------------------------------------------------------------- gag: pasta
CKX = 840
CAKE_C = (CKX, TTOP - 106)
CANDLES = (78, 120, 162)


@lru_cache(None)
def cake_spr():
    im = Image.new('RGBA', (L(240), L(240)), (0, 0, 0, 0))
    put(im, cyl((150, 90, 60), 210, 92, 22), 120, 182)
    for x, hh in ((30, 40), (62, 30), (96, 46), (140, 34), (176, 44), (210, 30)):
        put_sphere(im, PINK, x, 146 + hh / 2, 24, hh, 0.5)
    put_sphere(im, PINK, 120, 138, 226, 60, 0.6)
    for i, x in enumerate(CANDLES):
        put(im, cyl(((120, 200, 255), (255, 240, 120), (150, 230, 150))[i], 14, 54, 5), x, 108)
        ImageDraw.Draw(im).line(box(x, 74, x, 81), fill=DARK, width=L(3))
    return im


def flames(img, k, t):
    if k <= 0.02: return
    for x in CANDLES:
        fx, fy = CAKE_C[0] + x - 120, CAKE_C[1] - 52
        fl = 1 + 0.14 * math.sin(t * 23 + x)
        put_sphere(img, (255, 160, 40), fx, fy - 4 * k, 18 * k, 34 * k * fl, 0.2)
        put_sphere(img, (255, 245, 190), fx, fy, 8 * k, 16 * k * fl, 0.0)


def wind(img, a, b, t, n=4, spread=22, w=6, speed=900):
    d = ImageDraw.Draw(img)
    dx, dy = b[0] - a[0], b[1] - a[1]; dist = math.hypot(dx, dy); ux, uy = dx / dist, dy / dist
    for i in range(n):
        off = (i - (n - 1) / 2) * spread
        for j in range(3):
            s = (t * speed + j * dist / 3 + i * 47) % dist
            x0, y0 = a[0] + ux * s - uy * off, a[1] + uy * s + ux * off
            d.line(box(x0, y0, x0 + ux * 60, y0 + uy * 60), fill=(235, 245, 255), width=L(w))


@lru_cache(None)
def splat_spr():
    im = Image.new('RGBA', (L(W), L(PH)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    rnd = random.Random(21); c = (540, 430)
    blobs = [(c[0], c[1], 340)]
    for _ in range(30):
        a = rnd.uniform(0, 6.28); r = rnd.uniform(200, 420); s = rnd.uniform(40, 150)
        blobs.append((c[0] + math.cos(a) * r, c[1] + math.sin(a) * r * 0.85, s))
    for _ in range(40):
        a = rnd.uniform(0, 6.28); r = rnd.uniform(420, 620); s = rnd.uniform(8, 30)
        blobs.append((c[0] + math.cos(a) * r, c[1] + math.sin(a) * r, s))
    for x, y, s in blobs: d.ellipse(box(x - s, y - s, x + s, y + s), fill=PINK + (255,))
    for x, y, s in blobs[:20]:
        d.ellipse(box(x - s * 0.75, y - s * 0.75, x, y), fill=(255, 200, 222, 255))
    for _ in range(14):
        put_sphere(im, (150, 90, 60), c[0] + rnd.uniform(-300, 300), c[1] + rnd.uniform(-240, 240), rnd.uniform(30, 70), rnd.uniform(26, 56), 0.3)
    for i, col in enumerate(((120, 200, 255), (255, 240, 120), (150, 230, 150))):
        put_rot(im, cyl(col, 30, 120, 10), c[0] - 150 + i * 150, c[1] - 120 + i * 40, (-30, 15, 50)[i])
    return im


DRIPS = [(x, 430 + math.sqrt(max(0, 330 ** 2 - (x - 540) ** 2)) * 0.95 - 20, w, sp)
         for x, w, sp in ((290, 34, 180), (380, 46, 120), (470, 30, 210), (560, 52, 90), (650, 36, 160), (740, 42, 140))]


def confetti(img, seed, t0, tt, origin):
    dt = tt - t0
    if dt < 0: return
    rnd = random.Random(seed); d = ImageDraw.Draw(img)
    for _ in range(36):
        c = rnd.choice([(255, 80, 80), (255, 210, 60), (90, 200, 255), (120, 230, 120), (240, 120, 255)])
        vx, vy, sp = rnd.uniform(-520, 420), rnd.uniform(-1100, -500), rnd.uniform(5, 14)
        x = origin[0] + vx * dt + math.sin(dt * sp) * 12; y = origin[1] + vy * dt + 1300 * dt * dt
        if y < PH:
            pts = [rotv(px, py, math.degrees(dt * sp)) for px, py in ((-9, -5), (9, -5), (9, 5), (-9, 5))]
            d.polygon([(L(x + px), L(y + py)) for px, py in pts], fill=c)


def gag_cake(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    if v == 'N':
        puff, sx, mouth, mo = 0.0, 1.0, 'smile', 1.0
        if 0.3 <= tt < 0.9: u = sm(seg(tt, 0.3, 0.9)); puff, sx, mouth = u, 1 + 0.07 * u, 'flat'
        elif 0.9 <= tt < 1.6: u = sm(seg(tt, 0.9, 1.6)); puff, sx, mouth = 1 - u, 1.07 - 0.07 * u, 'o'
        hands = [None, None]; eyes = 'normal'
        if tt >= 1.7: eyes, mouth, mo = 'happy', 'open', 0.55
        if 1.8 <= tt < 3.0:
            sep = 18 + 55 * abs(math.sin(math.pi * (tt - 1.8) / 0.3)); cy = GY - 26 - R
            hands = [(CX - sep - 20, cy + 95), (CX + sep + 20, cy + 95)]
        put(img, cake_spr(), *CAKE_C)
        flames(img, 1 - sm(seg(tt, 0.95, 1.35)), gt)
        o.update(puff=puff, sx=sx, mouth=mouth, mo=mo, eyes=eyes, hands=hands, look=(1, -0.5))
        draw_char(img, CX, GY, o)
        if 0.9 <= tt < 1.55: wind(img, (CX + 50, my), (CAKE_C[0] - 40, CAKE_C[1] - 50), tt)
        if tt >= 1.35:
            for x in CANDLES:
                for j in range(3):
                    age = tt - 1.35 - j * 0.15
                    if 0 < age < 1.2:
                        s = 26 + 40 * age
                        put(img, fade(sphere((200, 200, 210), s, s, 0.1), 0.7 * (1 - age / 1.2)),
                            CAKE_C[0] + x - 120 + math.sin(age * 6 + x) * 10, CAKE_C[1] - 60 - age * 130)
        confetti(img, 7, 1.7, tt, (CAKE_C[0], CAKE_C[1] - 80))
        if tt >= 1.7: put_text(img, 'YAY!', 560, 240, 96, (120, 230, 120), scale=back(seg(tt, 1.7, 1.9)), rot=-8)
    else:
        u = sm(seg(tt, 0.1, 1.6))
        if tt < 1.6:
            sx, sy, puff, mouth = 1 + 0.75 * u, 1 + 0.45 * u, 1.3 * u, 'flat'
            shake = 5 * u
        else:
            k = max(0.0, 1 - (tt - 1.6) / 0.15)
            sx = 1 + 0.75 * k + spring(tt - 1.75, 0.08, 18, 5); sy = 1 + 0.45 * k; puff = 0.0
            mouth = 'o' if tt < 2.2 else 'grin'
        eyes = 'happy' if tt >= 4.0 else 'crazy'
        o.update(sx=sx, sy=sy, puff=puff, mouth=mouth, mo=1.0, eyes=eyes, brow='angry', look=(1, -0.5))
        if tt < 1.62:
            put(img, cake_spr(), *CAKE_C); flames(img, 1.0, gt)
        draw_char(img, CX, GY, o)
        if 1.6 <= tt < 2.1:
            wind(img, (CX + 60, mouth_y(sy)), (CAKE_C[0] + 60, CAKE_C[1] - 60), tt, n=7, spread=34, w=10, speed=1800)
        if 1.62 <= tt < 2.1:
            u2 = seg(tt, 1.62, 2.1)
            pos = lp(CAKE_C, (540, 430), u2 ** 1.5)
            put_rot(img, scaled(cake_spr(), 1 + 6 * u2 * u2), pos[0], pos[1], 540 * u2)
        if tt >= 2.1:
            off = sm(seg(tt, 3.8, 4.6)) * (PH + 80)
            if off < PH + 60:
                put(img, splat_spr(), W / 2, PH / 2 + off); d = ImageDraw.Draw(img)
                for x, y0, w, sp in DRIPS:
                    ln = min(sp * (tt - 2.1), 380); y = y0 + off
                    d.rectangle(box(x - w / 2, y, x + w / 2, y + ln), fill=PINK)
                    d.ellipse(box(x - w / 2, y + ln - w / 2, x + w / 2, y + ln + w / 2), fill=PINK)
            if tt < 2.9:
                put_text(img, 'SPLAT!', 540, 180, 120, (255, 255, 255), scale=back(seg(tt, 2.1, 2.3)), rot=-6)
        if 2.1 <= tt < 2.5: shake = 24 * (1 - seg(tt, 2.1, 2.5))
    return shake


# ---------------------------------------------------------------- gag: gazoz
CANP = (850, TTOP - 66)
SODA = (150, 85, 40)


@lru_cache(None)
def can_spr():
    im = Image.new('RGBA', (L(80), L(140)), (0, 0, 0, 0))
    put(im, cyl((40, 120, 230), 70, 124, 16), 40, 74)
    put_sphere(im, (205, 205, 215), 40, 16, 62, 14, 0.8)
    lab = text_spr('FIZZ', L(20), (255, 255, 255))
    im.paste(lab, (L(40) - lab.width // 2, L(80) - lab.height // 2), lab)
    return im


def gag_soda(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        sip = (CX + 112, my - 20)
        if tt < 0.5: cp, ang = CANP, 0.0
        elif tt < 2.3:
            cp = lp(CANP, sip, sm(seg(tt, 0.5, 0.9)))
            ang = -40 * sm(seg(tt, 0.9, 1.1)) * (1 - sm(seg(tt, 2.0, 2.2)))
        elif tt < 2.8: cp, ang = lp(sip, CANP, sm(seg(tt, 2.3, 2.8))), 0.0
        else: cp, ang = CANP, 0.0
        off = rotv(40, 24, ang)
        if tt < 0.5: hr = lp(hd, (CANP[0] + 40, CANP[1] + 24), sm(seg(tt, 0, 0.5)))
        elif tt < 2.8: hr = (cp[0] + off[0], cp[1] + off[1])
        else: hr = lp((CANP[0] + 40, CANP[1] + 24), hd, sm(seg(tt, 2.8, 3.1)))
        mouth = 'o' if 1.05 <= tt < 2.05 else 'smile'
        o.update(hands=[None, hr], mouth=mouth, eyes='happy' if 1.1 <= tt < 2.0 or tt > 2.9 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        put_rot(img, can_spr(), cp[0], cp[1], ang); hand(img, hr)
        if 2.1 <= tt < 3.0: put_text(img, 'AHH~', CX + 40, 300, 70, (120, 200, 255), scale=back(seg(tt, 2.1, 2.3)), rot=-6)
    else:
        sp = (CX + 205, GY - 26 - R - 30)
        if tt < 0.5: cp, ang = CANP, 0.0
        elif tt < 0.8: cp, ang = lp(CANP, sp, sm(seg(tt, 0.5, 0.8))), 0.0
        elif tt < 1.7: cp, ang = (sp[0] + math.sin(tt * 47) * 18, sp[1] + math.sin(tt * 45) * 45), math.sin(tt * 45) * 22
        else: cp, ang = sp, 0.0
        off = rotv(40, 24, ang)
        hr = lp(hd, (CANP[0] + 40, CANP[1] + 24), sm(seg(tt, 0, 0.5))) if tt < 0.5 else (cp[0] + off[0], cp[1] + off[1])
        soak = sm(seg(tt, 2.2, 3.0)) * 0.45
        eyes = 'happy' if tt > 3.4 else 'crazy'
        mouth = 'open' if 1.7 <= tt < 2.4 else 'grin'
        o.update(hands=[None, hr], mouth=mouth, mo=1.0, eyes=eyes, brow='angry' if tt < 1.7 else None,
                 color=lerpc(CHAR['color'], SODA, soak), look=(1, -0.6) if tt > 1.7 else (1, 0))
        info = draw_char(img, CX, GY, o)
        put_rot(img, can_spr(), cp[0], cp[1], ang); hand(img, hr)
        top = (sp[0], sp[1] - 62)
        particles(img, 3, 1.72, tt, 70, top, (-260, 160), (-1500, -1000), 1900,
                  [SODA, (190, 120, 60), (255, 250, 240)], (16, 34), life=1.6, emit=1.2)
        if tt > 2.4:
            particles(img, 4, 2.4, tt, 14, (CX, info['cy'] - info['ry']), (-160, 160), (0, 60), 700, [SODA], (12, 20), life=1.6, emit=1.2)
        if 1.72 <= tt < 2.7: put_text(img, 'FIZZ!', 640, 150, 110, (120, 200, 255), scale=back(seg(tt, 1.72, 1.9)), rot=-10)
        if 1.72 <= tt < 2.0: shake = 10
    return shake


# ---------------------------------------------------------------- gag: dondurma
SCOOP = (150, 230, 190)


@lru_cache(None)
def cone_spr():
    im = Image.new('RGBA', (L(90), L(170)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.polygon([(L(10), L(66)), (L(80), L(66)), (L(45), L(166))], fill=(225, 170, 100))
    for k in range(-3, 5):
        d.line(box(10 + k * 16, 66, 45 + k * 16 - 30, 166), fill=(185, 125, 60), width=L(2))
        d.line(box(80 - k * 16, 66, 45 - k * 16 + 30, 166), fill=(185, 125, 60), width=L(2))
    mask = Image.new('L', im.size, 0)
    ImageDraw.Draw(mask).polygon([(L(10), L(66)), (L(80), L(66)), (L(45), L(166))], fill=255)
    im.putalpha(mask)
    return im


def draw_cone(img, c, scoop):
    put(img, cone_spr(), c[0], c[1])
    if scoop > 0.05:
        put_sphere(img, SCOOP, c[0], c[1] - 30 - 30 * (1 - scoop), 92 * scoop, 84 * scoop, 0.6)


def gag_icecream(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y(); rest = (CX + 175, my + 15); lick = (CX + 98, my + 40)
    if v == 'N':
        hp = rest; scoop = 1.0; mouth = 'smile'
        for k, li in enumerate((0.6, 1.3, 2.0)):
            if li - 0.25 <= tt < li: hp = lp(rest, lick, sm(seg(tt, li - 0.25, li))); mouth = 'open'
            elif li <= tt < li + 0.3: hp = lp(lick, rest, sm(seg(tt, li, li + 0.3)))
            if tt >= li: scoop = 1 - 0.15 * (k + 1)
        o.update(hands=[None, hp], mouth=mouth, mo=0.5, eyes='happy' if tt > 2.3 else 'normal', look=(1, 0.2))
        draw_char(img, CX, GY, o)
        draw_cone(img, (hp[0] - 4, hp[1] - 25), scoop); hand(img, hp)
        if tt >= 2.3: put_text(img, 'YUM!', 560, 260, 96, SCOOP, scale=back(seg(tt, 2.3, 2.5)), rot=-8)
    else:
        bite = (CX + 62, my + 38)
        if tt < 0.3: hp = rest
        elif tt < 0.55: hp = lp(rest, bite, sm(seg(tt, 0.3, 0.55)))
        elif tt < 0.9: hp = lp(bite, rest, sm(seg(tt, 0.55, 0.9)))
        elif 3.0 <= tt < 3.25: hp = lp(rest, bite, sm(seg(tt, 3.0, 3.25)))
        else: hp = rest
        scoop = 1.0 if tt < 0.55 else 0.0
        frz = sm(seg(tt, 1.3, 1.6)) * (1 - sm(seg(tt, 3.8, 4.7)))
        shiver = math.sin(tt * 70) * 4 * frz
        mouth, mo = 'grin', 1.0
        if 0.35 <= tt < 0.55: mouth = 'open'
        elif 0.55 <= tt < 1.2 or 3.25 <= tt < 3.8: mouth = 'chew'
        elif frz > 0.3: mo = 0.85 + 0.15 * math.sin(tt * 40)
        eyes = 'happy' if tt > 4.0 else 'crazy'
        o.update(hands=[None, hp], mouth=mouth, mo=mo, eyes=eyes, color=lerpc(CHAR['color'], (175, 225, 255), frz * 0.85),
                 look=(1, 0.2) if tt < 1.3 else (0, -0.8))
        info = draw_char(img, CX + shiver, GY, o)
        if tt < 3.25: draw_cone(img, (hp[0] - 4, hp[1] - 25), scoop)
        hand(img, hp)
        if frz > 0.05:
            for k in range(8):
                a = tt * 1.5 + k * 0.785
                put(img, fade(sphere((235, 248, 255), 22, 22, 0.9), frz), CX + math.cos(a) * 200, info['cy'] + math.sin(a) * 170)
        if 1.3 <= tt < 3.0:
            put_text(img, 'BRAIN FREEZE!', 560, 270, 86, (175, 225, 255), scale=back(seg(tt, 1.3, 1.5)), rot=-5, max_w=1000)
        if 3.25 <= tt < 3.5: shake = 6
    return shake


# ---------------------------------------------------------------- gag: balon
BALLOON = (235, 60, 75)


def draw_balloon(img, c, r, string_to=None):
    if string_to:
        ImageDraw.Draw(img).line(box(c[0], c[1] + r, string_to[0], string_to[1]), fill=(90, 90, 100), width=L(3))
    put_sphere(img, BALLOON, c[0], c[1], 1.84 * r, 2 * r, 0.8)
    put_sphere(img, BALLOON, c[0], c[1] + r + 4, 18, 14, 0.4)


def gag_balloon(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    if v == 'N':
        breaths = ((0.2, 0.6), (0.8, 1.2), (1.4, 1.8))
        r = 12 + sum(20 * sm(seg(tt, a, b)) for a, b in breaths)
        puff = max([math.sin(math.pi * seg(tt, a, b)) for a, b in breaths] + [0])
        o.update(puff=puff * 0.9, mouth='o' if tt < 1.9 else 'smile', eyes='happy' if tt > 2.4 else 'normal', look=(1, 0))
        if tt >= 1.9:
            hp = lp(hand_default(1), (CX + 200, my - 40), sm(seg(tt, 1.9, 2.3)))
            o['hands'] = [None, hp]
        draw_char(img, CX, GY, o)
        if tt < 1.9:
            draw_balloon(img, (CX + 30 + r * 0.92, my - 4), r)
        else:
            c = lp((CX + 30 + r * 0.92, my - 4), (CX + 250, 270 + math.sin(gt * 3) * 12), sm(seg(tt, 1.9, 2.5)))
            draw_balloon(img, c, r, string_to=hp)
            hand(img, hp)
    else:
        u = seg(tt, 0.2, 2.6)
        popped = tt >= 2.65
        r = 12 + 330 * u ** 1.3 + math.sin(tt * 30) * 4 * u
        soot = 0.55 if popped else 0.0
        knock = -spring(tt - 2.65, 40, 12, 4) if popped else 0.0
        o.update(puff=0 if popped else 0.6 + 0.6 * u, mouth='grin' if popped and tt > 3.3 else ('flat' if popped else 'o'),
                 eyes='happy' if tt > 4.0 else ('normal' if popped else 'crazy'), brow=None if popped else 'angry',
                 color=lerpc(CHAR['color'], (55, 50, 60), soot), look=(0, 0) if popped else (1, 0))
        draw_char(img, CX + knock, GY, o)
        if not popped:
            draw_balloon(img, (CX + 30 + r * 0.92, mouth_y() - 4), r)
            shake = 6 * u * u
        particles(img, 9, 2.65, tt, 16, (CX + 330, 400), (-900, 900), (-1100, 300), 1500, [BALLOON], (20, 46), life=1.5)
        if popped and tt < 3.6:
            put_text(img, 'POP!', 600, 300, 150, (255, 230, 60), scale=back(seg(tt, 2.65, 2.85)), rot=-8)
        if 2.65 <= tt < 3.0: shake = 26 * (1 - seg(tt, 2.65, 3.0))
    return shake


# ---------------------------------------------------------------- gag: balkabağı (Ekim)
PKX = 845
PK = (245, 130, 30)


@lru_cache(None)
def pumpkin_spr(stage, lit):
    im = Image.new('RGBA', (L(220), L(180)), (0, 0, 0, 0))
    put(im, cyl((95, 120, 40), 18, 40, 6), 112, 30)
    for dx, w in ((-55, 90), (55, 90), (-28, 100), (28, 100), (0, 104)):
        put_sphere(im, lerpc(PK, (200, 90, 10), 0.2 if abs(dx) > 40 else 0), 110 + dx, 104, w, 140, 0.4)
    d = ImageDraw.Draw(im); hole = (255, 200, 70) if lit else (70, 35, 10)
    if stage >= 1:
        for s in (-1, 1): d.polygon([(L(110 + s * 42), L(70)), (L(110 + s * 18), L(102)), (L(110 + s * 62), L(102))], fill=hole)
    if stage >= 2: d.polygon([(L(110), L(108)), (L(100), L(124)), (L(120), L(124))], fill=hole)
    if stage >= 3:
        pts = [(60, 134), (75, 146), (90, 136), (105, 150), (120, 136), (135, 150), (150, 136), (162, 134), (140, 160), (80, 160)]
        d.polygon([(L(x), L(y)) for x, y in pts], fill=hole)
    return im


def gag_pumpkin(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    pc = (PKX, TTOP - 86)
    if v == 'N':
        cuts = (1.2, 1.6, 2.0)
        stage = sum(1 for c in cuts if tt >= c); lit = tt >= 2.4
        at = (PKX - 115, TTOP - 110)
        if tt < 0.9: hr = lp(hand_default(1), at, sm(seg(tt, 0.4, 0.9)))
        elif tt < 2.15: hr = (at[0] + math.sin(tt * 30) * 10, at[1] + math.cos(tt * 23) * 12)
        else: hr = lp(at, hand_default(1), sm(seg(tt, 2.15, 2.5)))
        if lit:
            put(img, fade(sphere((255, 210, 90), 330, 280, 0.0), 0.35 + 0.1 * math.sin(gt * 9)), pc[0], pc[1])
        put(img, pumpkin_spr(stage, lit), *pc)
        o.update(hands=[None, hr], eyes='happy' if lit else 'normal', mouth='open' if lit else 'smile', mo=0.5, look=(1, -0.1))
        draw_char(img, CX, GY, o)
        if lit: put_text(img, 'SPOOKY!', 560, 250, 90, (255, 170, 50), scale=back(seg(tt, 2.4, 2.6)), rot=-8)
    else:
        imp = 1.3
        ang, lh = hammer_angle(tt, (PKX, TTOP - 80), 0.4, [imp])
        smashed = tt >= imp
        if not smashed: put(img, pumpkin_spr(0, False), *pc)
        else:
            put_sphere(img, PK, PKX, TTOP - 8, 300 + spring(tt - imp, 30, 20, 6), 34, 0.3)
        particles(img, 5, imp, tt, 14, (PKX, TTOP - 60), (-500, 500), (-1000, -400), 2300, [PK, (220, 110, 20)], (24, 50))
        particles(img, 6, imp, tt, 18, (PKX, TTOP - 60), (-420, 420), (-900, -300), 2300, [(250, 240, 210)], (8, 12))
        hat = None
        if smashed:
            u = seg(tt, imp, imp + 1.1)
            ht = (CX + 8, head_top() - 12)
            hat = (lerp(PKX, ht[0], u), lerp(TTOP - 150, ht[1], u) - 380 * math.sin(math.pi * u), 720 * u if u < 1 else 0)
        o.update(hands=[None, HPIV if ang is not None else None], eyes='happy' if tt > 3.2 else 'crazy',
                 mouth='grin', brow=None if tt > 3.2 else 'angry', look=(1, 0) if tt < 2 else (0, -1),
                 ant=-25 if tt > imp + 1.1 else 0)
        draw_char(img, CX, GY, o)
        if hat:
            spr = Image.new('RGBA', (L(110), L(80)), (0, 0, 0, 0))
            put_sphere(spr, PK, 55, 56, 110, 46, 0.4); put(spr, cyl((95, 120, 40), 18, 40, 6), 57, 22)
            put_rot(img, spr, hat[0], hat[1], hat[2])
        draw_hammer(img, ang, lh)
        if imp <= tt < 2.1: put_text(img, 'SMASH!', PKX - 20, TTOP - 330, 96, (255, 140, 40), scale=back(seg(tt, imp, imp + 0.2)), rot=-8)
        if imp <= tt < imp + 0.35: shake = 20 * (1 - seg(tt, imp, imp + 0.35))
    return shake


# ---------------------------------------------------------------- gag kataloğu

# ================================================================ yeni gag'ler (2026-10-08): çeşitlilik, tekrar azaltma
# ---------------------------------------------------------------- gag: kahve
COFFEE = (95, 60, 35)
MUGP = (850, TTOP - 44)
POTP = (975, TTOP - 70)


@lru_cache(None)
def mug_spr():
    im = Image.new('RGBA', (L(110), L(100)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse(box(62, 22, 104, 70), outline=(235, 235, 240), width=L(9))
    put(im, cyl((245, 245, 248), 70, 84, 12), 42, 54)
    put_sphere(im, COFFEE, 42, 16, 62, 14, 0.5)
    return im


@lru_cache(None)
def pot_spr(level):
    im = Image.new('RGBA', (L(110), L(170)), (0, 0, 0, 0))
    put(im, cyl((205, 225, 240), 90, 130, 30, spec=0.6), 55, 100)
    d = ImageDraw.Draw(im)
    if level > 0.02:
        h = 110 * level
        d.rounded_rectangle(box(14, 160 - h, 96, 158), radius=L(18), fill=COFFEE)
    d.rectangle(box(30, 26, 80, 38), fill=(40, 40, 46))
    d.ellipse(box(95, 70, 112, 130), outline=(40, 40, 46), width=L(7))
    return im


def gag_coffee(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        sip = (CX + 112, my - 18)
        if tt < 0.5: cp, ang = MUGP, 0.0
        elif tt < 2.3:
            cp = lp(MUGP, sip, sm(seg(tt, 0.5, 0.9)))
            ang = -35 * sm(seg(tt, 0.9, 1.1)) * (1 - sm(seg(tt, 2.0, 2.2)))
        elif tt < 2.8: cp, ang = lp(sip, MUGP, sm(seg(tt, 2.3, 2.8))), 0.0
        else: cp, ang = MUGP, 0.0
        hr = lp(hd, (MUGP[0] + 44, MUGP[1] + 20), sm(seg(tt, 0, 0.5))) if tt < 0.5 else \
            ((cp[0] + 44, cp[1] + 20) if tt < 2.8 else lp((MUGP[0] + 44, MUGP[1] + 20), hd, sm(seg(tt, 2.8, 3.1))))
        put(img, pot_spr(0.8), *POTP)
        o.update(hands=[None, hr], mouth='o' if 1.05 <= tt < 2.05 else 'smile',
                 eyes='happy' if 1.1 <= tt < 2.0 or tt > 2.6 else 'sleepy' if tt < 0.9 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        put_rot(img, mug_spr(), cp[0], cp[1], ang); hand(img, hr)
        if 2.1 <= tt < 3.0: put_text(img, 'MMM~', CX + 60, 300, 72, (230, 190, 140), scale=back(seg(tt, 2.1, 2.3)), rot=-6)
    else:
        above = (CX + 4, my - 230)
        drink = 1.0 <= tt < 2.4
        if tt < 0.5: pp, ang, lvl = POTP, 0.0, 0.8
        elif tt < 1.0: pp, ang, lvl = lp(POTP, above, sm(seg(tt, 0.5, 1.0))), 175 * sm(seg(tt, 0.5, 1.0)), 0.8
        elif tt < 2.4: pp, ang, lvl = (above[0] + math.sin(tt * 40) * 2, above[1]), 175.0, 0.8 * (1 - seg(tt, 1.0, 2.4))
        else:
            dt = tt - 2.4; pp, ang, lvl = (above[0] - 600 * dt, above[1] - 400 * dt + 1500 * dt * dt), 175 - 700 * dt, 0.0
        hr = lp(hd, (POTP[0] - 50, POTP[1] + 30), sm(seg(tt, 0, 0.5))) if tt < 0.5 else \
            ((pp[0] - 50, pp[1] + 30) if tt < 2.4 else None)
        hyper = sm(seg(tt, 2.4, 2.7))
        # 3.3-4.3: ışık hızında sağa fırlayıp soldan geri gelir
        if 3.3 <= tt < 3.7: cx = lerp(CX, 1400, seg(tt, 3.3, 3.7) ** 2)
        elif 3.7 <= tt < 4.2: cx = lerp(-400, CX, sm(seg(tt, 3.7, 4.2)))
        else: cx = CX + math.sin(tt * 90) * 7 * hyper
        o.update(hands=[None, hr], mouth='open' if drink else 'grin', mo=1.0, eyes='crazy' if tt > 0.3 else 'sleepy',
                 brow='angry' if tt > 0.3 else None, eye_s=1.0 + 0.25 * hyper, look=(1, -0.4) if drink else (0, 0),
                 color=lerpc(CHAR['color'], (230, 120, 60), 0.25 * hyper))
        info = draw_char(img, cx, GY, o)
        if drink:
            d = ImageDraw.Draw(img); nz = (pp[0], pp[1] + 80)
            d.line([(L(nz[0] + math.sin(tt * 30 + k) * 3), L(lerp(nz[1], info['my'], k / 6))) for k in range(7)],
                   fill=COFFEE, width=L(18), joint='curve')
        if tt < 3.3 or pp[1] < PH + 200:
            put_rot(img, pot_spr(round(lvl, 1)), pp[0], pp[1], ang)
        if hr is not None: hand(img, hr)
        if hyper > 0.5 and not (3.3 <= tt < 4.2):
            d = ImageDraw.Draw(img)
            for k in range(6):
                a = k * 1.05 + tt * 3
                x0, y0 = CX + math.cos(a) * 230, info['cy'] + math.sin(a) * 200
                d.line(box(x0, y0, x0 + math.cos(a) * 40, y0 + math.sin(a) * 40), fill=(255, 220, 90), width=L(6))
        if 3.3 <= tt < 4.2: wind(img, (CX - 300, info['cy']), (CX + 500, info['cy']), tt, n=6, spread=40, w=9, speed=2400)
        if 2.5 <= tt < 3.4: put_text(img, 'MAXIMUM POWER!', 540, 250, 84, (255, 200, 60), scale=back(seg(tt, 2.5, 2.7)), rot=-6, max_w=1000)
        if 3.3 <= tt < 3.6: shake = 12
    return shake


# ---------------------------------------------------------------- gag: sakız
GUM = (255, 120, 190)


def gag_gum(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        r = 8 + 40 * sm(seg(tt, 1.0, 2.2)) if tt < 2.3 else 0
        mouth = 'chew' if tt < 1.0 else ('o' if tt < 2.3 else 'smile')
        o.update(mouth=mouth, eyes='happy' if tt > 2.5 else 'normal', look=(0.2, 0.3))
        info = draw_char(img, CX, GY, o)
        if r:
            put_sphere(img, GUM, CX + 6, info['my'] + 8, 2 * r, 1.9 * r, 0.8)
        if 2.3 <= tt < 2.6: put_text(img, 'pop', CX + 120, info['my'] - 60, 50, GUM, scale=back(seg(tt, 2.3, 2.45)))
        if tt >= 2.3:
            for k, (dx, dy) in enumerate(((-30, 10), (34, 4), (0, 30))):
                put_sphere(img, GUM, CX + dx, info['my'] + dy, 26, 18, 0.5)
    else:
        grow = sm(seg(tt, 0.8, 3.0)); r = 8 + 250 * grow
        lift = 360 * sm(seg(tt, 2.2, 3.7)) if tt < 3.9 else 360 * (1 - sm(seg(tt, 3.9, 4.3))) + spring(tt - 4.3, -30, 18, 6)
        popped = tt >= 3.9
        o.update(mouth='chew' if tt < 0.8 else ('o' if not popped else 'grin'), eyes='crazy', brow='angry' if tt < 2.2 else None,
                 look=(0, -0.8) if 2.2 <= tt < 3.9 else (0.2, 0.3), sy=1.0 + spring(tt - 4.3, -0.15, 20, 5) if tt > 4.3 else 1.0)
        info = draw_char(img, CX, GY - max(lift, 0), o)
        if not popped:
            put_sphere(img, GUM, CX + 6, info['my'] + 10 - r * 0.9, 2 * r, 1.9 * r, 0.85)
            if 2.4 <= tt < 3.8: put_text(img, 'WHEEE!', 640, 200, 100, GUM, scale=back(seg(tt, 2.4, 2.6)), rot=-8)
        else:
            particles(img, 12, 3.9, tt, 18, (CX, info['my'] - 200), (-700, 700), (-900, 200), 1500, [GUM], (24, 50), life=1.2)
            for dx, dy, s in ((-70, -60, 60), (60, -90, 50), (-20, 10, 70), (80, 30, 44), (-90, 40, 40)):
                put_sphere(img, GUM, CX + dx, info['cy'] + dy, s, s * 0.7, 0.5)
            if tt < 4.5: put_text(img, 'POP!', 600, 280, 140, (255, 230, 60), scale=back(seg(tt, 3.9, 4.05)), rot=-8)
        if 3.9 <= tt < 4.2: shake = 22
    return shake


# ---------------------------------------------------------------- gag: patlamış mısır
POT2 = (850, TTOP - 50)
CORN = [(255, 248, 225), (255, 236, 170), (250, 225, 140)]


def gag_popcorn(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y(); hd = hand_default(1)
    if v == 'N':
        put_sphere(img, (210, 120, 60), 850, TTOP - 10, 230, 60, 0.4)            # kâse
        for k in range(14):
            rnd = random.Random(k); put_sphere(img, rnd.choice(CORN), 850 + rnd.uniform(-90, 90), TTOP - 40 + rnd.uniform(-14, 6), 30, 26, 0.3)
        grabs = (0.6, 1.5, 2.4)
        hr, mouth = hd, 'smile'
        for g in grabs:
            if g - 0.35 <= tt < g: hr = lp(hd, (850, TTOP - 60), sm(seg(tt, g - 0.35, g)))
            elif g <= tt < g + 0.3: hr = lp((850, TTOP - 60), (CX + 90, my + 10), sm(seg(tt, g, g + 0.3))); mouth = 'open'
            elif g + 0.3 <= tt < g + 0.6: hr = lp((CX + 90, my + 10), hd, sm(seg(tt, g + 0.3, g + 0.6))); mouth = 'chew'
        o.update(hands=[None, hr], mouth=mouth, mo=0.5, eyes='happy' if tt > 2.9 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        if any(g <= tt < g + 0.3 for g in grabs): put_sphere(img, CORN[0], hr[0] - 10, hr[1] - 30, 26, 22, 0.3)
    else:
        put(img, cyl((70, 70, 80), 160, 90, 18), *POT2)
        lid_t = tt - 1.0
        if lid_t < 0:
            put_sphere(img, (90, 90, 100), POT2[0], POT2[1] - 50, 170, 34, 0.7)
        elif lid_t < 1.5:
            put_rot(img, sphere((90, 90, 100), 170, 34, 0.7), POT2[0] + 300 * lid_t, POT2[1] - 50 - 900 * lid_t + 1400 * lid_t ** 2, 600 * lid_t)
        particles(img, 21, 1.0, tt, 130, (POT2[0], POT2[1] - 40), (-520, 260), (-1600, -900), 1900, CORN, (14, 24), life=2.2, emit=2.4)
        pile = sm(seg(tt, 1.6, 4.0))
        if pile > 0.01:
            put_sphere(img, CORN[1], 600, GY + 10, 900 * pile, 90 * pile, 0.3)
        o.update(mouth='open' if 1.2 <= tt < 3.6 else 'grin', mo=1.0, eyes='crazy', brow='angry',
                 look=(0.6, -0.9) if tt > 1.0 else (1, 0), hands=[(CX - 200, mouth_y() - 120), (CX + 200, mouth_y() - 120)] if 1.2 <= tt < 3.6 else [None, None])
        draw_char(img, CX, GY, o)
        if 1.0 <= tt < 2.6: put_text(img, 'POP POP POP!', 560, 210, 92, (255, 230, 120), scale=back(seg(tt, 1.0, 1.2)), rot=-6, max_w=980)
        if 1.0 <= tt < 1.25: shake = 10
    return shake


# ---------------------------------------------------------------- gag: diş macunu
PASTE = (225, 250, 250)
FOAM = (245, 252, 255)


@lru_cache(None)
def tube_spr():
    im = Image.new('RGBA', (L(60), L(170)), (0, 0, 0, 0))
    put(im, cyl((70, 150, 230), 52, 120, 10), 30, 100)
    put(im, cyl((250, 250, 250), 22, 26, 6), 30, 28)
    ImageDraw.Draw(im).rectangle(box(6, 150, 54, 162), fill=(60, 130, 210))
    return im


@lru_cache(None)
def brush_spr():
    im = Image.new('RGBA', (L(40), L(200)), (0, 0, 0, 0))
    put(im, cyl((120, 210, 140), 16, 170, 8), 20, 110)
    d = ImageDraw.Draw(im)
    for k in range(5):
        d.rectangle(box(8 + k * 5, 4, 10 + k * 5, 26), fill=(255, 255, 255))
    return im


def gag_toothpaste(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    hl, hr = (CX - 200, my + 20), (CX + 200, my + 20)
    if v == 'N':
        brushing = 1.4 <= tt < 2.8
        if brushing: hr = (CX + 60 + math.sin(tt * 40) * 18, my + 10)
        o.update(hands=[hl, hr], mouth='grin' if brushing else 'smile', mo=0.7,
                 eyes='happy' if tt > 2.9 else 'normal', look=(0.6, 0.4))
        draw_char(img, CX, GY, o)
        put_rot(img, tube_spr(), hl[0], hl[1] - 60, 30 if 0.6 <= tt < 1.2 else 0); hand(img, hl)
        put_rot(img, brush_spr(), hr[0] - 10, hr[1] - 70, -70 if brushing else 0)
        if 0.9 <= tt < 1.4: put_sphere(img, PASTE, hr[0] - 10, hr[1] - 160, 22, 16, 0.6)
        hand(img, hr)
        if brushing:
            for k in range(3): put_sphere(img, FOAM, CX + 40 + k * 18, my + 12 + (k % 2) * 8, 18, 16, 0.4)
        if tt > 2.9: put_text(img, 'SHINY!', 560, 250, 90, (130, 220, 255), scale=back(seg(tt, 2.9, 3.1)), rot=-6)
    else:
        squeeze = sm(seg(tt, 0.6, 2.0))
        foam = sm(seg(tt, 2.0, 2.8))
        o.update(hands=[hl, hr], mouth='grin', eyes='crazy', brow='angry', look=(1, 0.5),
                 sx=1.0 + 0.05 * math.sin(tt * 30) * (0.5 <= tt < 2.0))
        draw_char(img, CX, GY, o)
        put_rot(img, scaled(tube_spr(), 1 - 0.4 * squeeze), hl[0], hl[1] - 60, 40 * (tt > 0.4)); hand(img, hl)
        if squeeze > 0.01:  # tüpten çıkan uzun macun şeridi: masaya, odaya dolanır
            d = ImageDraw.Draw(img)
            n = int(40 * squeeze) + 2
            pts = [(L(hl[0] + 60 + k * 18), L(hl[1] - 120 + 90 * math.sin(k * 0.6 + tt * 2))) for k in range(n)]
            d.line(pts, fill=PASTE, width=L(22), joint='curve')
            d.line(pts, fill=(140, 230, 230), width=L(6), joint='curve')
        if foam > 0.01:
            rnd = random.Random(5)
            for k in range(int(70 * foam)):
                x = rnd.uniform(-50, W + 50); y = rnd.uniform(GY - 420 * foam, GY + 80); s = rnd.uniform(50, 130)
                put_sphere(img, FOAM, x, y, s, s * 0.9, 0.3)
        if 2.0 <= tt < 3.0: put_text(img, 'FOAM PARTY!', 540, 230, 100, (130, 220, 255), scale=back(seg(tt, 2.0, 2.2)), rot=-6)
        if 2.0 <= tt < 2.3: shake = 12
        if tt > 3.2:  # köpükten kafası çıkar, köpük sakallı sırıtma
            info = draw_char(img, CX, GY, dict(o, eyes='happy'))
            for dx, dy in ((-40, 70), (0, 90), (40, 70), (-70, 50), (70, 50)):
                put_sphere(img, FOAM, CX + dx, info['my'] + dy - 20, 60, 50, 0.3)
    return shake


# ---------------------------------------------------------------- gag: sandviç
LAYERS = [(235, 195, 130), (120, 200, 90), (250, 210, 80), (230, 80, 70), (240, 160, 160)]
SAND = (840, TTOP - 8)


def stack(img, n, x=SAND[0], base=SAND[1], s=1.0):
    d = ImageDraw.Draw(img)
    put_sphere(img, (245, 245, 250), x, base + 4, 250 * s, 40 * s, 0.6)
    for k in range(n):
        c = LAYERS[0] if k in (0, n - 1) else LAYERS[1 + (k % 4)]
        y = base - 10 * s - k * 17 * s
        d.rounded_rectangle(box(x - 105 * s, y - 14 * s, x + 105 * s, y + 4 * s), radius=L(9 * s), fill=c)
        d.line(box(x - 100 * s, y - 13 * s, x + 100 * s, y - 13 * s), fill=lerpc(c, (255, 255, 255), 0.35), width=L(3))


def gag_sandwich(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y(); hd = hand_default(1)
    if v == 'N':
        n = min(3, 1 + int(tt / 0.4)) if tt < 1.4 else 3
        if tt < 1.6:
            stack(img, n)
            hr = hd
        else:
            hr = lp((SAND[0], SAND[1] - 40), (CX + 120, my + 10), sm(seg(tt, 1.6, 2.0)))
            stack(img, 0)
        o.update(hands=[None, hr], mouth='open' if 2.0 <= tt < 2.2 else ('chew' if 2.2 <= tt < 2.7 else 'smile'),
                 mo=0.6, eyes='happy' if tt > 2.7 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        if tt >= 1.6:
            stack(img, 3, hr[0] - 40, hr[1] - 10, 0.45)
            hand(img, hr)
    else:
        n = 3 + int(30 * sm(seg(tt, 0.2, 2.4)))
        eat = sm(seg(tt, 3.0, 3.5))
        puff = 1.4 * sm(seg(tt, 3.3, 3.6)) * (1 - sm(seg(tt, 4.1, 4.4)))
        o.update(mouth='open' if 2.9 <= tt < 3.5 else ('chew' if 3.5 <= tt < 4.1 else 'grin'), mo=1.0, eyes='crazy',
                 brow='angry', puff=puff, look=(1, -0.9) if tt < 2.9 else (0, 0))
        info = draw_char(img, CX, GY, o)
        if eat < 1:  # kule masadan ağzına uçar ve küçülür
            x = lerp(SAND[0], CX, eat); base = lerp(SAND[1], info['my'] + 40, eat)
            stack(img, n, x, base, 1 - 0.75 * eat)
        if 1.0 <= tt < 2.9: put_text(img, f'{n} LAYERS', 330, 260, 72, (255, 220, 120), rot=-6)
        if 4.0 <= tt < 4.8: put_text(img, 'ONE BITE.', 560, 260, 100, (255, 220, 120), scale=back(seg(tt, 4.0, 4.2)), rot=-6)
        if 2.2 <= tt < 2.9: shake = 4
    return shake


# ---------------------------------------------------------------- gag: hediye
GIFT = (235, 70, 90)
RIBBON = (255, 215, 80)
GIFTP = (845, TTOP)


def gift_box(img, cx, base, s, lid_dy=0.0, ribbon=True, col=GIFT):
    w, h = 190 * s, 150 * s
    put(img, cyl(col, w, h, 10 * s), cx, base - h / 2)
    d = ImageDraw.Draw(img)
    if ribbon:
        d.rectangle(box(cx - 14 * s, base - h, cx + 14 * s, base), fill=RIBBON)
    lid_y = base - h - 14 * s - lid_dy
    put(img, cyl(lerpc(col, (255, 255, 255), 0.15), w + 20 * s, 34 * s, 8 * s), cx, lid_y)
    if ribbon:
        d.rectangle(box(cx - 14 * s, lid_y - 17 * s, cx + 14 * s, lid_y + 17 * s), fill=RIBBON)
        for sgn in (-1, 1):
            put_rot(img, sphere(RIBBON, 60 * s, 34 * s, 0.6), cx + sgn * 28 * s, lid_y - 26 * s, sgn * 25)


def gag_gift(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        lid = 160 * sm(seg(tt, 1.2, 1.8))
        gift_box(img, *GIFTP, 1.0, lid_dy=lid, ribbon=tt < 1.0)
        if tt >= 1.8:  # oyuncak ayı kutudan çıkar
            up = 80 * back(seg(tt, 1.8, 2.2))
            put_sphere(img, (200, 140, 90), GIFTP[0], GIFTP[1] - 150 - up + 40, 110, 100, 0.4)
            for sgn in (-1, 1): put_sphere(img, (200, 140, 90), GIFTP[0] + sgn * 40, GIFTP[1] - 190 - up + 40, 36, 36, 0.4)
        hr = lp(hand_default(1), (GIFTP[0] - 30, GIFTP[1] - 180), sm(seg(tt, 0.3, 0.8))) if tt < 1.9 else \
            lp((GIFTP[0] - 30, GIFTP[1] - 180), hand_default(1), sm(seg(tt, 1.9, 2.2)))
        o.update(hands=[None, hr], mouth='open' if tt > 2.0 else 'smile', mo=0.5, eyes='happy' if tt > 2.0 else 'normal', look=(1, -0.2))
        draw_char(img, CX, GY, o)
        if tt > 2.1: put_text(img, 'AWW!', 560, 260, 96, (255, 170, 190), scale=back(seg(tt, 2.1, 2.3)), rot=-6)
        confetti(img, 31, 2.0, tt, (GIFTP[0], GIFTP[1] - 200))
    else:
        rips = (1.0, 2.0, 3.0)
        level = sum(1 for r in rips if tt >= r)
        s = (1.0, 0.68, 0.45, 0.26)[level]
        jig = math.sin(tt * 50) * 6 if any(r - 0.5 <= tt < r for r in rips) else 0
        if tt < 3.8:
            gift_box(img, GIFTP[0] + jig, GIFTP[1], s, col=(GIFT, (90, 160, 240), (120, 210, 120), (240, 180, 60))[level])
        else:  # en içteki kutu açılır: tek bir şeker
            put_sphere(img, (255, 120, 200), GIFTP[0], GIFTP[1] - 20, 40, 30, 0.8)
        for k, r in enumerate(rips):
            particles(img, 40 + k, r, tt, 26, (GIFTP[0], GIFTP[1] - 120 * s), (-600, 600), (-900, -200), 1600,
                      [(GIFT, (90, 160, 240), (120, 210, 120))[k], RIBBON], (18, 34), life=1.3)
        hands = [(GIFTP[0] - 120 + jig, GIFTP[1] - 120 * s), (GIFTP[0] + 120 - jig, GIFTP[1] - 120 * s)] if 0.4 < tt < 3.8 else [None, None]
        reveal = tt >= 3.8
        o.update(hands=hands, mouth='flat' if 3.8 <= tt < 4.3 else 'grin', eyes='normal' if 3.8 <= tt < 4.3 else 'crazy',
                 brow=None if reveal else 'angry', look=(1, 0.2))
        draw_char(img, CX, GY, o)
        if 1.0 <= tt < 3.6:
            put_text(img, ('ANOTHER BOX?!', 'AGAIN?!', 'SERIOUSLY?!')[min(level - 1, 2)], 560, 230, 88, (255, 230, 120),
                     scale=back(seg(tt, rips[min(level - 1, 2)], rips[min(level - 1, 2)] + 0.2)), rot=-6, max_w=980)
        if reveal: put_text(img, '...ONE CANDY.', 560, 250, 92, (255, 170, 210), scale=back(seg(tt, 3.8, 4.0)), rot=-6, max_w=980)
        if any(r <= tt < r + 0.2 for r in rips): shake = 9
    return shake


GAGS = {
    'cookie': dict(title='EATING A COOKIE', name='Cookie', wall=(250, 215, 160), fn=gag_cookie,
                   N=[(0.5, 'pop'), (1.1, 'crunch'), (1.6, 'crunch'), (2.1, 'crunch'), (2.6, 'crunch'), (2.85, 'pop')],
                   P=[(0.0, 'sting')] + [(0.6 + i * 0.36, 'whoosh_s') for i in range(6)]
                     + [(0.92 + i * 0.36, 'gulp') for i in range(6)] + [(3.0, 'burp')]),
    'alarm': dict(title='ALARM CLOCK', name='Alarm Clock', wall=(185, 212, 240), fn=gag_alarm,
                  N=[(0.0, 'ring', 1.2), (1.2, 'click'), (1.4, 'yawn'), (2.3, 'pop')],
                  P=[(0.0, 'ring', 1.5), (0.4, 'sting'), (0.6, 'whoosh'), (1.35, 'whoosh_s'), (1.5, 'smash'),
                     (1.7, 'boing'), (2.35, 'ring_weak'), (2.95, 'whoosh_s'), (3.05, 'bonk')]),
    'ketchup': dict(title='KETCHUP', name='Ketchup', wall=(205, 235, 190), fn=gag_ketchup,
                    N=[(0.5, 'pop'), (1.15, 'squirt'), (1.5, 'squirt'), (1.85, 'squirt'), (2.7, 'pop')],
                    P=[(0.0, 'sting'), (1.1, 'slurp', 1.9), (3.0, 'whoosh'), (3.3, 'ahh')]),
    'cake': dict(title='BIRTHDAY CAKE', name='Birthday Cake', wall=(245, 205, 225), fn=gag_cake,
                 N=[(0.9, 'blow', 0.6), (1.7, 'pop'), (1.7, 'horn'), (2.1, 'clap'), (2.4, 'clap'), (2.7, 'clap')],
                 P=[(0.0, 'sting'), (0.1, 'inhale', 1.5), (1.6, 'blow', 0.5), (1.65, 'whoosh'), (2.1, 'splat')]),
    'soda': dict(title='OPENING A SODA', name='Soda', wall=(200, 225, 250), fn=gag_soda,
                 N=[(0.5, 'pop'), (1.0, 'psst'), (1.1, 'slurp', 0.9), (2.1, 'ahh')],
                 P=[(0.0, 'sting'), (0.8, 'rattle', 0.9), (1.72, 'psst'), (1.72, 'fizz', 1.6), (3.4, 'pop')]),
    'icecream': dict(title='ICE CREAM', name='Ice Cream', wall=(255, 230, 200), fn=gag_icecream,
                     N=[(0.6, 'lick'), (1.3, 'lick'), (2.0, 'lick'), (2.3, 'pop')],
                     P=[(0.0, 'sting'), (0.55, 'crunch'), (0.75, 'gulp'), (1.3, 'freeze'), (3.25, 'crunch'), (3.6, 'gulp')]),
    'balloon': dict(title='BLOWING A BALLOON', name='Balloon', wall=(215, 240, 235), fn=gag_balloon,
                    N=[(0.2, 'blow', 0.4), (0.8, 'blow', 0.4), (1.4, 'blow', 0.4), (1.9, 'boing'), (2.4, 'pop')],
                    P=[(0.0, 'sting'), (0.2, 'blow', 2.4), (2.65, 'bang'), (3.3, 'boing')]),
    'pumpkin': dict(title='HALLOWEEN PUMPKIN', name='Pumpkin', wall=(120, 95, 150), fn=gag_pumpkin, months=(9, 10),
                    N=[(1.2, 'carve'), (1.6, 'carve'), (2.0, 'carve'), (2.4, 'ding')],
                    P=[(0.0, 'sting'), (0.4, 'whoosh'), (1.15, 'whoosh_s'), (1.3, 'smash'), (2.4, 'boing')]),
}

GAGS.update({
    'coffee': dict(title='MORNING COFFEE', name='Coffee', wall=(240, 222, 200), fn=gag_coffee,
                   N=[(0.5, 'pop'), (1.0, 'slurp', 1.0), (2.1, 'ahh')],
                   P=[(0.0, 'sting'), (1.0, 'slurp', 1.4), (2.4, 'whoosh'), (3.3, 'whoosh'), (3.7, 'whoosh'), (4.2, 'boing')]),
    'gum': dict(title='BUBBLE GUM', name='Bubble Gum', wall=(232, 218, 246), fn=gag_gum,
                N=[(0.2, 'crunch'), (1.0, 'blow', 1.2), (2.3, 'pop')],
                P=[(0.0, 'sting'), (0.8, 'blow', 2.2), (2.4, 'boing'), (3.9, 'bang'), (4.3, 'boing')]),
    'popcorn': dict(title='POPCORN', name='Popcorn', wall=(250, 232, 195), fn=gag_popcorn,
                    N=[(0.6, 'crunch'), (1.5, 'crunch'), (2.4, 'crunch')],
                    P=[(0.0, 'sting'), (1.0, 'bang')] + [(1.05 + i * 0.13, 'pop') for i in range(18)]),
    'toothpaste': dict(title='BRUSHING TEETH', name='Toothpaste', wall=(205, 236, 242), fn=gag_toothpaste,
                       N=[(0.9, 'squirt'), (1.4, 'rattle', 1.4), (2.9, 'ding')],
                       P=[(0.0, 'sting'), (0.6, 'squirt'), (1.2, 'squirt'), (2.0, 'splat'), (2.1, 'fizz', 1.5)]),
    'sandwich': dict(title='MAKING A SANDWICH', name='Sandwich', wall=(236, 226, 205), fn=gag_sandwich,
                     N=[(0.4, 'pop'), (0.8, 'pop'), (1.2, 'pop'), (2.0, 'crunch'), (2.3, 'crunch')],
                     P=[(0.0, 'sting')] + [(0.2 + i * 0.08, 'pop') for i in range(27)] + [(3.0, 'whoosh'), (3.5, 'gulp'), (4.0, 'burp')]),
    'gift': dict(title='OPENING A GIFT', name='Gift', wall=(215, 230, 250), fn=gag_gift,
                 N=[(0.8, 'rattle', 0.4), (1.2, 'whoosh'), (1.8, 'pop'), (2.0, 'horn')],
                 P=[(0.0, 'sting'), (1.0, 'bang'), (2.0, 'bang'), (3.0, 'bang'), (3.8, 'ding')]),
})


# ================================================================ 2026-10-10 yeni gag'ler (20'ye çıkış)
def tri(img, pts, fill):
    ImageDraw.Draw(img).polygon([(L(x), L(y)) for x, y in pts], fill=fill, outline=DARK)


# ---------------------------------------------------------------- gag: pizza
CRUST, CHEESE, PEPP = (225, 160, 80), (250, 205, 90), (200, 50, 45)
PIZ = (835, TTOP - 22)


def draw_pizza(img, cx, cy, w, fold=0.0, missing=0):
    """fold 0 → düz pizza, 1 → taco gibi ikiye katlanmış (yarım ay)."""
    h = 70 * (1 - fold) + 150 * fold
    if fold < 0.5:
        put_sphere(img, CRUST, cx, cy, w, h, 0.3)
        put_sphere(img, CHEESE, cx, cy - 6, w - 30, h - 22, 0.2)
        for k, (dx, dy) in enumerate(((-70, -6), (0, -14), (70, -4), (-30, 10), (40, 12))):
            if k >= missing: put_sphere(img, PEPP, cx + dx * w / 260, cy + dy, 34, 14, 0.4)
        if missing:
            tri(img, [(cx, cy - 6), (cx + w / 2 - 6, cy - 14), (cx + w / 2 - 6, cy + 16)], (40, 30, 50))
    else:
        d = ImageDraw.Draw(img)
        d.chord(box(cx - w / 2, cy - h, cx + w / 2, cy + h * 0.2), 180, 360, fill=CRUST, outline=DARK, width=L(4))
        d.chord(box(cx - w / 2 + 16, cy - h + 18, cx + w / 2 - 16, cy + h * 0.2 - 6), 180, 360, fill=CHEESE)
        for dx in (-60, 0, 60): put_sphere(img, PEPP, cx + dx * w / 260, cy - h * 0.45, 30, 22, 0.4)


def gag_pizza(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        took = tt >= 0.7
        draw_pizza(img, *PIZ, 260, missing=1 if took else 0)
        if tt < 0.7: hr = lp(hd, (PIZ[0] + 60, PIZ[1] - 10), sm(seg(tt, 0.2, 0.7)))
        elif tt < 1.1: hr = lp((PIZ[0] + 60, PIZ[1] - 10), (CX + 120, my), sm(seg(tt, 0.7, 1.1)))
        elif tt < 2.4: hr = (CX + 120, my)
        else: hr = lp((CX + 120, my), hd, sm(seg(tt, 2.4, 2.8)))
        bites = int(clamp((tt - 1.2) / 0.4, 0, 3)) if tt > 1.2 else 0
        o.update(hands=[None, hr], mouth='chew' if 1.2 <= tt < 2.4 else 'smile',
                 eyes='happy' if tt > 2.4 else 'normal', look=(1, 0.2))
        draw_char(img, CX, GY, o)
        if took and tt < 2.4 and bites < 3:
            s = 1 - bites * 0.3
            tri(img, [(hr[0] - 10, hr[1] - 30), (hr[0] + 90 * s, hr[1] - 50), (hr[0] + 90 * s, hr[1] - 6)], CHEESE)
        hand(img, hr)
        if 1.3 <= tt < 2.3: put_text(img, 'mmm', CX + 160, 330, 60, CRUST, scale=back(seg(tt, 1.3, 1.5)), rot=-6)
    else:
        fold = sm(seg(tt, 0.9, 1.5))
        lift = sm(seg(tt, 0.3, 0.9))
        pc = lp(PIZ, (CX + 30, my - 40), sm(seg(tt, 1.5, 2.1)))
        if tt < 0.3: pc = PIZ
        eaten = sm(seg(tt, 2.2, 3.2))
        hands = [None, None] if tt < 0.3 else [(pc[0] - 130, pc[1] + 10), (pc[0] + 130, pc[1] + 10)]
        o.update(hands=hands, mouth='open' if 1.9 <= tt < 3.2 else ('grin' if tt >= 3.2 else 'smile'), mo=1.0,
                 eyes='crazy', brow='angry' if tt < 3.2 else None, look=(1, 0) if tt < 1.5 else (0, 0.4),
                 puff=sm(seg(tt, 2.4, 3.0)) * (1 - sm(seg(tt, 3.6, 4.2))))
        draw_char(img, CX, GY, o)
        if eaten < 0.98:
            draw_pizza(img, pc[0], pc[1] - lift * 20, 260 * (1 - eaten * 0.9), fold=fold)
            for h_ in hands:
                if h_: hand(img, h_)
        if 1.0 <= tt < 2.3: put_text(img, 'PIZZA TACO!', 600, 200, 110, CHEESE, scale=back(seg(tt, 1.0, 1.2)), rot=-7, max_w=980)
        if 3.4 <= tt < 4.8: put_text(img, 'ONE BITE.', 620, 220, 110, (255, 255, 255), scale=back(seg(tt, 3.4, 3.6)), rot=6)
        if 3.2 <= tt < 3.45: shake = 12
    return shake


# ---------------------------------------------------------------- gag: telefon şarjı
PHONE = (850, TTOP - 95)


def draw_phone(img, cx, cy, pct, col_bar=None, plugged=False):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box(cx - 52, cy - 92, cx + 52, cy + 92), radius=L(18), fill=(30, 30, 40), outline=DARK, width=L(4))
    d.rounded_rectangle(box(cx - 42, cy - 80, cx + 42, cy + 80), radius=L(10), fill=(60, 70, 100))
    d.rounded_rectangle(box(cx - 26, cy - 40, cx + 26, cy + 50), radius=L(6), outline=(255, 255, 255), width=L(4))
    d.rectangle(box(cx - 10, cy - 50, cx + 10, cy - 40), fill=(255, 255, 255))
    f = clamp(pct / 100)
    col = col_bar or ((230, 60, 60) if pct < 20 else (90, 210, 110))
    if f > 0: d.rectangle(box(cx - 20, cy + 44 - 82 * f, cx + 20, cy + 44), fill=col)
    if plugged:
        d.line(box(cx, cy + 92, cx, TTOP + 10), fill=(240, 240, 240), width=L(8))
        d.line(box(cx, TTOP + 10, TX1 + 40, TTOP + 10), fill=(240, 240, 240), width=L(8))


def gag_phone(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1)
    if v == 'N':
        plugged = tt >= 1.0
        pct = 3 + (8 * sm(seg(tt, 1.2, 3.0)) if plugged else 0)
        draw_phone(img, *PHONE, pct, plugged=plugged)
        hr = lp(hd, (PHONE[0], PHONE[1] + 110), sm(seg(tt, 0.4, 0.9))) if tt < 1.0 else lp((PHONE[0], PHONE[1] + 110), hd, sm(seg(tt, 1.0, 1.4)))
        o.update(hands=[None, hr], mouth='smile', eyes='happy' if tt > 1.6 else 'normal', look=(1, -0.1))
        draw_char(img, CX, GY, o); hand(img, hr)
        put_text(img, f'{int(pct)}%', PHONE[0], PHONE[1] - 150, 60, (230, 60, 60) if pct < 20 else (90, 210, 110))
        if 1.6 <= tt < 3.2: put_text(img, 'charging...', 560, 300, 54, (255, 255, 255), scale=back(seg(tt, 1.6, 1.8)), rot=-4)
    else:
        pct = 99 if tt < 3.2 else 100
        draw_phone(img, *PHONE, pct, plugged=True)
        lean = sm(seg(tt, 0.2, 0.8)) * 120 * (1 - sm(seg(tt, 3.2, 3.4)))
        jump = 260 * math.sin(math.pi * clamp((tt - 3.3) / 0.7)) if 3.3 <= tt < 4.0 else 0
        o.update(mouth='flat' if tt < 3.2 else 'open', mo=1.0, eyes='crazy', brow='angry' if tt < 3.2 else None,
                 look=(1, -0.3), eye_s=1.0 + 0.25 * sm(seg(tt, 0.8, 3.0)),
                 hands=[(CX + lean - 190, GY - 420), (CX + lean + 190, GY - 420)] if tt >= 3.3 else [None, None])
        draw_char(img, CX + lean, GY - jump, o)
        put_text(img, f'{pct}%', PHONE[0], PHONE[1] - 150, 66 if tt < 3.2 else 90, (90, 210, 110),
                 scale=1.0 + (0.3 * math.sin(tt * 30) if tt >= 3.2 else 0))
        if 1.0 <= tt < 3.2:
            dots = '.' * (1 + int((tt - 1.0) / 0.5) % 3)
            put_text(img, 'WAITING' + dots, 560, 250, 70, (255, 255, 255))
        if tt >= 3.2:
            confetti(img, 31, 3.2, tt, (PHONE[0], PHONE[1] - 120))
            put_text(img, '100%!!!', 560, 230, 140, (255, 230, 60), scale=back(seg(tt, 3.2, 3.4)), rot=-8)
            if tt < 3.5: shake = 14
    return shake


# ---------------------------------------------------------------- gag: bitki sulama
POT = (860, TTOP - 50)
LEAF = (70, 170, 80)


def draw_plant(img, size, flower=0.0):
    put(img, cyl((200, 100, 60), 120, 100, 14), POT[0], POT[1] + 30)
    d = ImageDraw.Draw(img)
    top = POT[1] - 20 - 120 * size
    d.line(box(POT[0], POT[1] - 10, POT[0], top), fill=(60, 140, 60), width=L(10 + 8 * min(size, 3)))
    n = 2 + int(size * 3)
    for k in range(n):
        y = POT[1] - 30 - (POT[1] - 30 - top) * (k + 1) / (n + 1)
        s = -1 if k % 2 else 1
        put_rot(img, sphere(LEAF, 90 + 20 * min(size, 3), 40 + 8 * min(size, 3), 0.4), POT[0] + s * (50 + 10 * min(size, 3)), y, s * 25)
    if flower > 0:
        fs = 40 + 70 * flower * min(size, 2.5)
        for a in range(0, 360, 60):
            px, py = rotv(0, -fs * 0.6, a)
            put_sphere(img, (255, 120, 170), POT[0] + px, top + py, fs * 0.7, fs * 0.7, 0.4)
        put_sphere(img, (255, 215, 60), POT[0], top, fs * 0.6, fs * 0.6, 0.5)
    return top


def gag_plant(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1)
    if v == 'N':
        grow = sm(seg(tt, 1.6, 2.6))
        draw_plant(img, 0.5 + 0.3 * grow, flower=sm(seg(tt, 2.3, 2.8)))
        can = lp((CX + 200, GY - 220), (POT[0] - 110, POT[1] - 170), sm(seg(tt, 0.2, 0.8))) if tt < 2.2 else lp((POT[0] - 110, POT[1] - 170), (CX + 200, GY - 220), sm(seg(tt, 2.2, 2.6)))
        ang = 35 * sm(seg(tt, 0.8, 1.0)) * (1 - sm(seg(tt, 1.9, 2.1)))
        put_rot(img, cyl((90, 160, 220), 110, 90, 16), can[0], can[1], ang)
        if 0.9 <= tt < 2.0:
            particles(img, 41, 0.9, tt, 16, (can[0] + 70, can[1] + 20), (20, 80), (0, 150), 1600, [(120, 190, 255)], (10, 16), life=0.5, emit=1.0)
        o.update(hands=[None, (can[0] - 40, can[1] + 20)], mouth='smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o); hand(img, (can[0] - 40, can[1] + 20))
    else:
        grow = sm(seg(tt, 1.8, 3.6))
        top = draw_plant(img, 0.5 + 4.5 * grow, flower=sm(seg(tt, 3.2, 3.8)))
        bk = (POT[0] - 160, POT[1] - 230)
        ang = 110 * sm(seg(tt, 0.7, 1.1))
        if tt < 2.0:
            put_rot(img, cyl((150, 150, 165), 170, 150, 10), bk[0], bk[1], ang)
        if 0.9 <= tt < 2.0:
            particles(img, 42, 0.9, tt, 90, (bk[0] + 60, bk[1] + 30), (40, 300), (-200, 200), 1800, [(110, 180, 255), (170, 215, 255)], (18, 36), life=0.7, emit=0.9)
        flood = sm(seg(tt, 1.0, 1.8)) * (1 - sm(seg(tt, 2.8, 3.6)))
        if flood > 0.01: put_sphere(img, (110, 180, 255), 560, GY + 6, 1000 * flood, 70 * flood, 0.6)
        o.update(hands=[None, (bk[0] - 70, bk[1] + 40)] if tt < 2.0 else [None, None], mouth='grin' if tt < 3.0 else 'open',
                 mo=1.0, eyes='crazy', brow='angry' if tt < 1.8 else None, look=(1, -0.8) if tt > 2.0 else (1, 0))
        draw_char(img, CX, GY, o)
        if tt < 2.0: hand(img, (bk[0] - 70, bk[1] + 40))
        if 0.9 <= tt < 1.9: put_text(img, 'EXTRA WATER!', 600, 160, 96, (110, 180, 255), scale=back(seg(tt, 0.9, 1.1)), rot=-6, max_w=980)
        if 3.3 <= tt: put_text(img, 'JUNGLE MODE', 520, 240, 110, LEAF, scale=back(seg(tt, 3.3, 3.5)), rot=7, max_w=900)
        if 1.8 <= tt < 3.6: shake = 4
    return shake


# ---------------------------------------------------------------- gag: cips
BAG = (845, TTOP - 90)
CHIP = [(245, 200, 90), (235, 185, 70), (250, 215, 120)]


def draw_bag(img, cx, cy, ang=0.0, s=1.0):
    spr = Image.new('RGBA', (L(200 * s), L(240 * s)), (0, 0, 0, 0))
    d = ImageDraw.Draw(spr)
    d.rounded_rectangle([L(10 * s), L(10 * s), L(190 * s), L(230 * s)], radius=L(20 * s), fill=(220, 50, 60), outline=DARK, width=L(4))
    d.rectangle([L(10 * s), L(10 * s), L(190 * s), L(40 * s)], fill=(190, 35, 45))
    d.ellipse([L(50 * s), L(80 * s), L(150 * s), L(170 * s)], fill=CHIP[0], outline=DARK, width=L(3))
    put_rot(img, spr, cx, cy, ang)


def gag_chips(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        draw_bag(img, *BAG)
        if tt < 0.7: hr = lp(hd, (BAG[0], BAG[1] - 90), sm(seg(tt, 0.2, 0.7)))
        elif tt < 1.1: hr = lp((BAG[0], BAG[1] - 90), (CX + 110, my), sm(seg(tt, 0.7, 1.1)))
        else: hr = lp((CX + 110, my), hd, sm(seg(tt, 1.3, 1.7)))
        o.update(hands=[None, hr], mouth='chew' if 1.2 <= tt < 2.6 else 'smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if 0.7 <= tt < 1.2: put_sphere(img, CHIP[0], hr[0] - 20, hr[1] - 30, 46, 34, 0.3)
        hand(img, hr)
        if 1.2 <= tt < 2.2: put_text(img, 'crunch', CX + 170, 330, 54, CHIP[1], scale=back(seg(tt, 1.2, 1.4)), rot=-5)
    else:
        bp = lp(BAG, (CX + 40, my - 330), sm(seg(tt, 0.4, 1.0))) if tt >= 0.4 else BAG
        ang = 160 * sm(seg(tt, 0.9, 1.3))
        o.update(mouth='open' if 1.2 <= tt < 3.0 else 'chew' if tt < 3.8 else 'grin', mo=1.0, eyes='crazy', brow='angry',
                 look=(0, -0.9) if tt > 1.0 else (1, 0), puff=sm(seg(tt, 2.4, 3.0)) * (1 - sm(seg(tt, 3.8, 4.4))),
                 hands=[(bp[0] - 110, bp[1] + 30), (bp[0] + 110, bp[1] + 30)] if tt >= 0.4 else [None, None])
        info = draw_char(img, CX, GY, o)
        particles(img, 51, 1.2, tt, 80, (bp[0] - 10, bp[1] + 90), (-120, 120), (100, 300), 1500, CHIP, (24, 40), life=0.6, emit=1.7)
        crumbs = sm(seg(tt, 1.6, 3.0))
        for k in range(int(26 * crumbs)):
            r_ = random.Random(k); put_sphere(img, r_.choice(CHIP), CX + r_.uniform(-330, 420), GY + r_.uniform(-10, 30), 30, 14, 0.2)
        draw_bag(img, bp[0], bp[1], ang)
        if tt >= 0.4:
            hand(img, (bp[0] - 110, bp[1] + 30)); hand(img, (bp[0] + 110, bp[1] + 30))
        if 2.9 <= tt < 4.0: put_text(img, 'CRUNCH!!!', 620, 260, 130, CHIP[1], scale=back(seg(tt, 2.9, 3.1)), rot=-7)
        if 2.9 <= tt < 3.9: shake = 6 + 6 * math.sin(tt * 40)
    return shake


# ---------------------------------------------------------------- gag: limon
LEMON = (255, 225, 50)
GLASSP = (850, TTOP - 75)


def gag_lemon(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        gp = lp(GLASSP, (CX + 140, my - 10), sm(seg(tt, 0.5, 1.0))) if tt < 2.2 else lp((CX + 140, my - 10), GLASSP, sm(seg(tt, 2.2, 2.7)))
        put(img, cyl((255, 245, 170), 90, 140, 10), *gp)
        put_sphere(img, LEMON, gp[0] + 30, gp[1] - 70, 50, 30, 0.4)
        hr = lp(hd, (GLASSP[0] - 50, GLASSP[1]), sm(seg(tt, 0.1, 0.5))) if tt < 0.5 else ((gp[0] - 50, gp[1]) if tt < 2.7 else lp((GLASSP[0] - 50, GLASSP[1]), hd, sm(seg(tt, 2.7, 3.1))))
        o.update(hands=[None, hr], mouth='o' if 1.0 <= tt < 2.0 else 'smile', eyes='happy' if 1.0 <= tt < 2.0 or tt > 2.6 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o); hand(img, hr)
        if 2.0 <= tt < 3.0: put_text(img, 'AHH~', CX + 60, 300, 70, LEMON, scale=back(seg(tt, 2.0, 2.2)), rot=-6)
    else:
        lp_ = lp((GLASSP[0], TTOP - 40), (CX + 90, my), sm(seg(tt, 0.3, 0.8)))
        bitten = tt >= 1.0
        sour = sm(seg(tt, 1.0, 1.3)) * (1 - sm(seg(tt, 3.2, 3.6)))
        o.update(hands=[None, lp_] if tt < 1.3 else [None, None], mouth='flat' if 1.0 <= tt < 3.2 else ('grin' if tt >= 3.2 else 'open'),
                 mo=1.0, eyes='happy' if 1.0 <= tt < 3.2 else 'crazy', brow='angry' if tt < 1.0 else None,
                 sx=1.0 - 0.25 * sour, sy=1.0 + 0.12 * sour, color=lerpc(CHAR['color'], LEMON, 0.55 * sour), look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt < 1.3:
            put_sphere(img, LEMON, lp_[0] + 30, lp_[1] - 10, 120 if not bitten else 90, 90, 0.5); hand(img, lp_)
        if 1.1 <= tt < 3.0: put_text(img, 'SOUR!!!', 620, 200, 150, LEMON, scale=1.0 + 0.08 * math.sin(tt * 40), rot=-8)
        if 3.4 <= tt: put_text(img, '...ANOTHER ONE.', 600, 260, 84, (255, 255, 255), scale=back(seg(tt, 3.4, 3.6)), rot=5, max_w=950)
        if 1.0 <= tt < 3.0: shake = 7
    return shake


# ---------------------------------------------------------------- gag: donut
DONUT, ICING = (215, 150, 80), (255, 140, 190)
DPLATE = (850, TTOP - 30)


def draw_donut(img, cx, cy, s=1.0, bite=0.0):
    put_sphere(img, DONUT, cx, cy, 130 * s, 90 * s, 0.4)
    put_sphere(img, ICING, cx, cy - 6 * s, 112 * s, 72 * s, 0.6)
    put_sphere(img, (40, 30, 50), cx, cy - 4 * s, 36 * s, 24 * s, 0.0)
    for k, (dx, dy) in enumerate(((-30, -20), (20, -26), (34, 4), (-36, 8), (4, 22))):
        put_sphere(img, [(255, 255, 255), (120, 200, 255), (255, 220, 60)][k % 3], cx + dx * s, cy + dy * s, 14 * s, 6 * s, 0.2)


def gag_donut(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        put_sphere(img, (245, 245, 250), DPLATE[0], DPLATE[1] + 22, 230, 40, 0.5)
        dp = lp(DPLATE, (CX + 140, my), sm(seg(tt, 0.5, 1.0))) if tt < 2.2 else (CX + 140, my)
        s = 1.0 - 0.35 * (tt >= 1.4) - 0.35 * (tt >= 1.9)
        hr = lp(hd, DPLATE, sm(seg(tt, 0.1, 0.5))) if tt < 0.5 else ((dp[0] + 30, dp[1] + 20) if tt < 2.3 else lp((dp[0] + 30, dp[1] + 20), hd, sm(seg(tt, 2.3, 2.7))))
        o.update(hands=[None, hr], mouth='chew' if 1.3 <= tt < 2.6 else 'smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt < 2.3: draw_donut(img, dp[0], dp[1], s * 0.8)
        hand(img, hr)
    else:
        on = sm(seg(tt, 0.4, 1.2))
        info_y = GY - 26 - R - 28
        eyes_c = [(CX - 50, info_y), (CX + 50, info_y)]
        o.update(mouth='grin' if tt < 2.6 else ('open' if tt < 3.4 else 'chew'), mo=1.0, eyes='crazy', brow='angry' if tt < 2.6 else None,
                 look=(0, 0), hands=[(CX - 175, info_y + 20), (CX + 175, info_y + 20)] if 0.4 <= tt < 2.6 else [None, None])
        draw_char(img, CX, GY, o)
        if tt < 2.6:
            for k, e in enumerate(eyes_c):
                src = (DPLATE[0] - 40 + 80 * k, DPLATE[1])
                p = lp(src, e, on)
                draw_donut(img, p[0], p[1], 0.85)
            if tt >= 0.4:
                hand(img, (CX - 175, info_y + 20)); hand(img, (CX + 175, info_y + 20))
        elif tt < 3.2:
            k = sm(seg(tt, 2.6, 3.2))
            for e in eyes_c:
                p = lp(e, (CX, mouth_y() + 10), k); draw_donut(img, p[0], p[1], 0.85 * (1 - k))
        if 1.2 <= tt < 2.6: put_text(img, 'DONUT GLASSES', 600, 200, 100, ICING, scale=back(seg(tt, 1.2, 1.4)), rot=-6, max_w=960)
        if 3.4 <= tt: put_text(img, 'BREAKFAST.', 620, 240, 110, (255, 255, 255), scale=back(seg(tt, 3.4, 3.6)), rot=6)
        if 2.6 <= tt < 2.9: shake = 9
    return shake


GAGS.update({
    'pizza': dict(debut='2026-10-17', title='EATING PIZZA', name='Pizza', wall=(250, 225, 205), fn=gag_pizza,
                  N=[(0.7, 'pop'), (1.2, 'crunch'), (1.6, 'crunch'), (2.0, 'crunch')],
                  P=[(0.0, 'sting'), (1.0, 'whoosh'), (2.2, 'gulp'), (2.6, 'gulp'), (3.2, 'burp')]),
    'phone': dict(debut='2026-10-17', title='CHARGING PHONE', name='Phone', wall=(215, 225, 240), fn=gag_phone,
                  N=[(0.9, 'click'), (1.6, 'ding')],
                  P=[(0.0, 'sting'), (1.0, 'rattle', 2.0), (3.2, 'ding'), (3.25, 'horn'), (3.3, 'clap')]),
    'plant': dict(debut='2026-10-17', title='WATERING A PLANT', name='Plant', wall=(220, 238, 215), fn=gag_plant,
                  N=[(0.9, 'fizz', 1.0), (2.3, 'pop'), (2.4, 'ding')],
                  P=[(0.0, 'sting'), (0.9, 'splat'), (0.95, 'fizz', 1.0), (1.8, 'boing'), (2.6, 'boing'), (3.3, 'ding')]),
    'chips': dict(debut='2026-10-17', title='EATING CHIPS', name='Chips', wall=(245, 228, 200), fn=gag_chips,
                  N=[(0.6, 'rattle', 0.3), (1.2, 'crunch'), (1.6, 'crunch'), (2.0, 'crunch')],
                  P=[(0.0, 'sting'), (0.5, 'rattle', 0.6), (1.2, 'whoosh')] + [(2.9 + i * 0.12, 'crunch') for i in range(8)]),
    'lemon': dict(debut='2026-10-17', title='LEMONADE', name='Lemon', wall=(250, 245, 205), fn=gag_lemon,
                  N=[(1.0, 'slurp', 1.0), (2.0, 'ahh')],
                  P=[(0.0, 'sting'), (1.0, 'crunch'), (1.1, 'freeze'), (3.4, 'boing')]),
    'donut': dict(debut='2026-10-17', title='DONUT BREAKFAST', name='Donut', wall=(250, 220, 235), fn=gag_donut,
                  N=[(0.5, 'pop'), (1.4, 'crunch'), (1.9, 'crunch')],
                  P=[(0.0, 'sting'), (0.5, 'whoosh'), (1.2, 'boing'), (2.6, 'gulp'), (3.0, 'gulp'), (3.4, 'burp')]),
})


# ================================================================ 2026-10-10 (2) yeni gag'ler (24'e çıkış)
def flash(img, a):
    if a > 0: img.alpha_composite(Image.new('RGBA', img.size, (255, 255, 255, int(255 * clamp(a)))))


# ---------------------------------------------------------------- gag: hapşırık
def gag_sneeze(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    if v == 'N':
        inh = sm(seg(tt, 0.2, 1.1)) * (1 - sm(seg(tt, 1.2, 1.4)))
        elbow = (CX + 70, my - 10) if 1.0 <= tt < 1.8 else None
        o.update(mouth='o' if tt < 1.2 else ('open' if tt < 1.6 else 'smile'), mo=0.4, eyes='sleepy' if tt < 1.2 else ('happy' if tt < 1.6 or tt > 2.2 else 'normal'),
                 sy=1.0 + 0.05 * inh, look=(0, -0.6) if tt < 1.2 else (0, 0), hands=[None, elbow])
        draw_char(img, CX, GY, o)
        if 1.2 <= tt < 2.0:
            put_text(img, 'achoo', CX + 190, 330, 56, (255, 255, 255), scale=back(seg(tt, 1.2, 1.35)), rot=-6)
            particles(img, 61, 1.2, tt, 6, (CX + 90, my), (40, 160), (-80, 40), 300, [(235, 245, 255)], (8, 12), life=0.5)
        if 2.1 <= tt: put_text(img, 'excuse me', CX + 150, 330, 48, (200, 200, 220), scale=back(seg(tt, 2.1, 2.3)), rot=-4)
    else:
        inh = sm(seg(tt, 0.2, 2.0))
        blast = tt >= 2.2
        push = (-260 * sm(seg(tt, 2.2, 2.45)) + 260 * sm(seg(tt, 2.9, 3.6))) if blast else 0
        o.update(mouth='o' if not blast else ('open' if tt < 2.9 else 'grin'), mo=1.0,
                 eyes='sleepy' if tt < 1.4 else 'crazy', brow='angry' if 1.4 <= tt < 2.2 else None,
                 sx=1.0 + 0.18 * inh * (not blast), sy=1.0 + 0.22 * inh * (not blast), look=(0, -0.8) if not blast else (1, 0))
        info = draw_char(img, CX + push, GY, o)
        if blast:
            particles(img, 62, 2.2, tt, 70, (CX + push + 120, info['my']), (500, 1500), (-500, 300), 300,
                      [(235, 245, 255), (210, 230, 255)], (14, 34), life=1.0, emit=0.5)
            if tt < 3.4: put_text(img, 'ACHOO!!!', 640, 230, 160, (255, 255, 255), scale=back(seg(tt, 2.2, 2.35)), rot=-9)
            if tt < 2.6: shake = 20
        if 3.6 <= tt: put_text(img, 'BLESS ME.', 620, 250, 100, (255, 230, 60), scale=back(seg(tt, 3.6, 3.8)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: spagetti
NOODLE, SAUCE = (245, 215, 130), (200, 50, 40)
PLATE = (850, TTOP - 20)


def draw_spaghetti(img, left=1.0):
    put_sphere(img, (245, 245, 250), PLATE[0], PLATE[1] + 10, 260, 50, 0.6)
    if left > 0.05:
        put_sphere(img, NOODLE, PLATE[0], PLATE[1] - 14 * left, 170 * left, 70 * left, 0.3)
        put_sphere(img, SAUCE, PLATE[0], PLATE[1] - 34 * left, 80 * left, 34 * left, 0.5)


def gag_spaghetti(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        draw_spaghetti(img, 1.0 - 0.15 * (tt >= 1.4))
        if tt < 0.6: hr = lp(hd, (PLATE[0] - 30, PLATE[1] - 90), sm(seg(tt, 0.1, 0.6)))
        elif tt < 1.1: hr = (PLATE[0] - 30 + 14 * math.sin(tt * 30), PLATE[1] - 90)
        elif tt < 1.5: hr = lp((PLATE[0] - 30, PLATE[1] - 90), (CX + 120, my + 40), sm(seg(tt, 1.1, 1.5)))
        elif tt < 2.2: hr = (CX + 120, my + 40)
        else: hr = lp((CX + 120, my + 40), hd, sm(seg(tt, 2.2, 2.6)))
        o.update(hands=[None, hr], mouth='chew' if 1.5 <= tt < 2.6 else 'smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, 0.2))
        draw_char(img, CX, GY, o)
        d = ImageDraw.Draw(img)
        d.line(box(hr[0], hr[1], hr[0] + 10, hr[1] - 90), fill=(200, 200, 210), width=L(7))
        if tt < 2.2: put_sphere(img, NOODLE, hr[0] + 10, hr[1] - 92, 46, 38, 0.3)
        hand(img, hr)
    else:
        left = 1.0 - sm(seg(tt, 1.0, 3.4))
        draw_spaghetti(img, left)
        o.update(mouth='o' if 0.8 <= tt < 3.4 else ('grin' if tt >= 3.4 else 'smile'), mo=0.5, eyes='crazy', brow='angry' if tt < 3.4 else None,
                 look=(1, 0.3), puff=sm(seg(tt, 1.5, 3.0)) * (1 - sm(seg(tt, 3.6, 4.2))))
        info = draw_char(img, CX, GY, o)
        if 0.8 <= tt < 3.4:
            d = ImageDraw.Draw(img)
            x0, y0 = CX + 14, info['my'] + 6; x1, y1 = PLATE[0], PLATE[1] - 30 * left
            pts = []
            for i in range(41):
                u = i / 40
                wob = math.sin(u * 14 + tt * 25) * 26 * (1 - abs(2 * u - 1))
                pts.append((L(lerp(x0, x1, u)), L(lerp(y0, y1, u) - 140 * math.sin(math.pi * u) + wob)))
            d.line(pts, fill=NOODLE, width=L(12), joint='curve')
            put_text(img, 'SLURRRRP!', 600, 200, 120, NOODLE, scale=1.0 + 0.05 * math.sin(tt * 30), rot=-7)
        if tt >= 3.4:
            for dx, dy, s_ in ((-60, -40, 30), (40, -70, 24), (70, 10, 34), (-20, 30, 22)):
                put_sphere(img, SAUCE, CX + dx, info['cy'] + dy, s_, s_ * 0.8, 0.5)
            put_text(img, 'ONE NOODLE.', 620, 240, 100, (255, 255, 255), scale=back(seg(tt, 3.4, 3.6)), rot=6)
            if tt < 3.6: shake = 10
    return shake


# ---------------------------------------------------------------- gag: selfie
def gag_selfie(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1)
    up = (CX + 250, GY - 470)
    if v == 'N':
        hr = lp(hd, up, sm(seg(tt, 0.3, 0.9))) if tt < 2.4 else lp(up, hd, sm(seg(tt, 2.4, 2.8)))
        o.update(hands=[None, hr], mouth='smile', eyes='happy' if 1.3 <= tt < 2.2 else 'normal', look=(1, -0.6))
        draw_char(img, CX, GY, o)
        draw_phone(img, hr[0] + 10, hr[1] - 60, 80); hand(img, hr)
        flash(img, 0.4 * (1 - seg(tt, 1.5, 1.6)) if 1.5 <= tt < 1.6 else 0)
        if 1.8 <= tt: put_text(img, 'nice.', 620, 320, 64, (255, 255, 255), scale=back(seg(tt, 1.8, 2.0)), rot=-4)
    else:
        hr = lp(hd, up, sm(seg(tt, 0.2, 0.6)))
        k = int((tt - 0.8) / 0.4) if tt >= 0.8 else -1   # 2,5 flaş/sn: ışığa duyarlılık sınırı (3/sn) altında
        poses = [('grin', 'crazy', (1, -0.6), 1.0), ('o', 'happy', (0, 0), 1.08), ('open', 'crazy', (-1, -0.3), 0.94),
                 ('grin', 'happy', (0, 0), 1.0), ('flat', 'normal', (1, 0), 1.1), ('open', 'happy', (0, 0), 0.92)]
        m, e, lk, sq = poses[k % len(poses)] if k >= 0 else ('smile', 'normal', (1, -0.6), 1.0)
        tilt = 30 * math.sin(k * 1.7) if k >= 0 else 0
        o.update(hands=[(CX - 200, GY - 330 + 40 * math.sin(k)) if k >= 0 else None, hr], mouth=m, mo=1.0, eyes=e, look=lk,
                 sx=sq, sy=2 - sq, brow='angry' if k % 3 == 2 else None)
        draw_char(img, CX + tilt, GY, o)
        draw_phone(img, hr[0] + 10, hr[1] - 60, 80); hand(img, hr)
        if k >= 0 and tt < 4.2:
            f = (tt - 0.8) % 0.4
            flash(img, 0.3 * (1 - f / 0.08) if f < 0.08 else 0)
            put_text(img, f'x{(k + 1) * 4}', 760, 240, 120, (255, 230, 60), rot=-6)
        if tt >= 4.2: put_text(img, 'ONE MORE.', 620, 250, 110, (255, 255, 255), scale=back(seg(tt, 4.2, 4.4)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: acı sos
HOT = (215, 35, 30)
BOTTLE = (860, TTOP - 85)


@lru_cache(None)
def hot_spr():
    spr = Image.new('RGBA', (L(80), L(190)), (0, 0, 0, 0))
    spr.alpha_composite(cyl(HOT, 70, 130, 22), (L(5), L(55)))
    spr.alpha_composite(cyl((240, 240, 240), 36, 60, 8), (L(22), L(0)))
    d = ImageDraw.Draw(spr)
    d.rectangle([L(14), L(95), L(66), L(135)], fill=(255, 235, 200))
    d.polygon([(L(40), L(100)), (L(30), L(125)), (L(40), L(132)), (L(50), L(125))], fill=HOT)
    return spr


def gag_hotsauce(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    taco = (760, TTOP - 30)
    if v == 'N':
        put_sphere(img, (240, 200, 100), *taco, 170, 70, 0.4)
        put_sphere(img, (110, 180, 80), taco[0], taco[1] - 20, 120, 30, 0.3)
        bp = lp(BOTTLE, (taco[0] + 20, taco[1] - 170), sm(seg(tt, 0.4, 0.9))) if tt < 2.0 else lp((taco[0] + 20, taco[1] - 170), BOTTLE, sm(seg(tt, 2.0, 2.4)))
        ang = 150 * sm(seg(tt, 0.9, 1.1)) * (1 - sm(seg(tt, 1.6, 1.8)))
        put_rot(img, hot_spr(), bp[0], bp[1], ang)
        if 1.1 <= tt < 1.5:
            y = lerp(bp[1] + 60, taco[1] - 30, seg(tt, 1.1, 1.5)); put_sphere(img, HOT, taco[0] + 20, y, 20, 26, 0.6)
        if tt >= 1.5: put_sphere(img, HOT, taco[0] + 20, taco[1] - 30, 22, 12, 0.6)
        hr = (bp[0] - 50, bp[1] + 30) if 0.4 <= tt < 2.4 else hd
        o.update(hands=[None, hr], mouth='smile', eyes='happy' if tt > 1.9 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o); hand(img, hr)
        if 1.5 <= tt: put_text(img, 'one drop.', 600, 320, 60, (255, 255, 255), scale=back(seg(tt, 1.5, 1.7)), rot=-4)
    else:
        bp = lp(BOTTLE, (CX + 140, my - 70), sm(seg(tt, 0.3, 0.8))) if tt < 2.2 else (CX + 140, my - 70)
        ang = 120 * sm(seg(tt, 0.8, 1.0)) if tt < 2.2 else 0
        heat = sm(seg(tt, 1.6, 2.4))
        o.update(hands=[None, (bp[0] + 40, bp[1] + 30)] if tt < 2.2 else [None, None],
                 mouth='o' if 1.0 <= tt < 2.2 else ('open' if tt < 3.8 else 'grin'), mo=1.0,
                 eyes='crazy', brow='angry' if tt < 1.0 else None, color=lerpc(CHAR['color'], HOT, 0.75 * heat), look=(1, 0) if tt < 2.2 else (0, -0.5))
        info = draw_char(img, CX, GY - (spring(tt - 2.4, 40, 12, 3) if tt > 2.4 else 0), o)
        if tt < 2.2:
            put_rot(img, hot_spr(), bp[0], bp[1], ang); hand(img, (bp[0] + 40, bp[1] + 30))
        if tt >= 2.4:
            particles(img, 71, 2.4, tt, 60, (CX + 90, info['my']), (300, 900), (-300, 100), -200,
                      [(255, 120, 30), (255, 200, 40), (255, 80, 20)], (20, 44), life=0.6, emit=1.4)
            particles(img, 72, 2.4, tt, 30, (CX, info['cy'] - info['ry']), (-120, 120), (-500, -300), 0,
                      [(200, 200, 210), (230, 230, 235)], (30, 60), life=1.0, emit=1.8)
            if tt < 3.9: put_text(img, 'SPICY!!!', 640, 220, 150, (255, 140, 30), scale=1.0 + 0.06 * math.sin(tt * 35), rot=-8)
            if tt < 3.9: shake = 8
        if 4.0 <= tt: put_text(img, '...MILD.', 620, 250, 110, (255, 255, 255), scale=back(seg(tt, 4.0, 4.2)), rot=6)
    return shake


GAGS.update({
    'sneeze': dict(debut='2026-10-24', title='WHEN YOU SNEEZE', name='Sneeze', wall=(225, 235, 245), fn=gag_sneeze,
                   N=[(0.2, 'inhale', 0.9), (1.2, 'pop')],
                   P=[(0.0, 'sting'), (0.2, 'inhale', 1.9), (2.2, 'bang'), (2.25, 'whoosh'), (2.9, 'boing')]),
    'spaghetti': dict(debut='2026-10-24', title='EATING SPAGHETTI', name='Spaghetti', wall=(250, 230, 215), fn=gag_spaghetti,
                      N=[(0.7, 'rattle', 0.4), (1.6, 'crunch'), (2.0, 'crunch')],
                      P=[(0.0, 'sting'), (0.9, 'slurp', 2.5), (3.4, 'splat'), (3.6, 'burp')]),
    'selfie': dict(debut='2026-10-24', title='TAKING A SELFIE', name='Selfie', wall=(240, 225, 245), fn=gag_selfie,
                   N=[(1.5, 'click'), (1.8, 'ding')],
                   P=[(0.0, 'sting')] + [(0.8 + i * 0.4, 'click') for i in range(9)] + [(4.2, 'boing')]),
    'hotsauce': dict(debut='2026-10-24', title='HOT SAUCE', name='Hot Sauce', wall=(250, 225, 210), fn=gag_hotsauce,
                     N=[(1.1, 'pop'), (1.6, 'ding')],
                     P=[(0.0, 'sting'), (1.0, 'gulp'), (1.5, 'gulp'), (2.4, 'blow', 1.4), (2.4, 'horn'), (4.0, 'ding')]),
})


# ================================================================ 2026-10-11 yeni gag'ler (34'e çıkış)
def rain(img, tt, n=70, seed=0, speed=1100):
    d = ImageDraw.Draw(img, 'RGBA')
    for k in range(n):
        x = (k * 97 + seed * 31) % 1080
        y = (tt * speed + k * 137) % 940 - 60
        d.line(box(x, y, x - 8, y + 34), fill=(150, 190, 255, 200), width=L(4))


def umbrella(img, cx, cy, up=True, col=(230, 70, 90), water=0.0):
    d = ImageDraw.Draw(img)
    if up:
        d.chord(box(cx - 180, cy - 130, cx + 180, cy + 70), 180, 360, fill=col, outline=DARK, width=L(5))
        for dx in (-90, 0, 90): d.line(box(cx + dx * 0.5, cy - 128, cx + dx, cy - 30), fill=lerpc(col, (0, 0, 0), 0.3), width=L(4))
        d.line(box(cx, cy - 30, cx, cy + 190), fill=DARK, width=L(7))
    else:
        d.chord(box(cx - 180, cy - 60, cx + 180, cy + 140), 0, 180, fill=col, outline=DARK, width=L(5))
        if water > 0: d.chord(box(cx - 170 * water ** 0.3, cy + 40 - 50 * water, cx + 170 * water ** 0.3, cy + 40 + 40 * water), 0, 180, fill=(120, 180, 255))
        d.line(box(cx, cy + 40, cx, cy - 170), fill=DARK, width=L(7))


def gag_umbrella(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1)
    rain(img, gt, seed=1 if v == 'N' else 2)
    if v == 'N':
        open_ = sm(seg(tt, 0.5, 1.0))
        hr = lp(hd, (CX + 60, GY - 200), open_)
        o.update(hands=[None, hr], mouth='smile', eyes='happy' if tt > 1.2 else 'sleepy', look=(0, -0.7))
        draw_char(img, CX, GY, o)
        if open_ > 0.05: umbrella(img, CX + 60, GY - 200 - 190 * open_, col=lerpc((120, 120, 140), (230, 70, 90), open_))
        hand(img, hr)
        if tt > 1.4: put_text(img, 'cozy.', 640, 330, 60, (255, 255, 255), scale=back(seg(tt, 1.4, 1.6)), rot=-4)
    else:
        water = sm(seg(tt, 0.6, 2.4))
        drink = sm(seg(tt, 2.6, 3.0))
        ucy = lerp(GY - 330, mouth_y() - 140, drink)
        hr = (CX + 140, ucy + 130)
        o.update(hands=[None, hr], mouth='grin' if tt < 2.6 else ('open' if tt < 3.8 else 'grin'), mo=1.0, eyes='crazy',
                 brow='angry' if tt < 2.6 else None, look=(0.6, -0.8) if tt < 2.6 else (0, 0),
                 puff=sm(seg(tt, 3.0, 3.4)) * (1 - sm(seg(tt, 3.8, 4.2))))
        draw_char(img, CX, GY, o)
        umbrella(img, CX + 140, ucy, up=False, water=water * (1 - sm(seg(tt, 3.0, 3.7))))
        hand(img, hr)
        if 1.0 <= tt < 2.6: put_text(img, 'COLLECTING...', 620, 210, 84, (120, 180, 255), rot=-5, max_w=980)
        if tt >= 3.7: put_text(img, 'FREE WATER!', 620, 240, 110, (255, 255, 255), scale=back(seg(tt, 3.7, 3.9)), rot=6, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: pankek
PANC = (235, 185, 105)
PAN = (850, TTOP - 22)


def draw_pan(img, cx, cy):
    d = ImageDraw.Draw(img)
    d.line(box(cx + 120, cy + 6, cx + 260, cy - 20), fill=(40, 40, 50), width=L(16))
    put_sphere(img, (60, 60, 70), cx, cy, 260, 60, 0.6)
    put_sphere(img, (35, 35, 42), cx, cy - 6, 210, 40, 0.2)


def gag_pancake(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    draw_pan(img, *PAN)
    if v == 'N':
        u = seg(tt, 1.0, 1.7)
        y = PAN[1] - 20 - 230 * math.sin(math.pi * u)
        put_rot(img, sphere(PANC, 190, 44 + 30 * abs(math.sin(math.pi * u)), 0.3), PAN[0], y, 360 * u)
        o.update(mouth='o' if 1.0 <= tt < 1.7 else 'smile', eyes='happy' if tt > 1.8 else 'normal', look=(1, -0.6) if 1.0 <= tt < 1.7 else (1, 0.2))
        draw_char(img, CX, GY, o)
        if tt > 1.8: put_text(img, 'nailed it', 600, 320, 60, PANC, scale=back(seg(tt, 1.8, 2.0)), rot=-5)
    else:
        if tt < 0.7:
            put_sphere(img, PANC, PAN[0], PAN[1] - 20, 190, 44, 0.3); ppos = None
        elif tt < 1.3:
            u = seg(tt, 0.7, 1.3); ppos = (lerp(PAN[0], CX, u), lerp(PAN[1] - 20, -300, sm(u)))
        elif tt < 3.0:
            ppos = None
        else:
            ppos = (CX, lerp(-200, head_top() - 4, sm(seg(tt, 3.0, 3.35))))
        waiting = 1.3 <= tt < 3.0
        o.update(mouth='flat' if waiting else ('grin' if tt >= 3.35 else 'o'), eyes='crazy', brow='angry' if tt < 0.7 else None,
                 look=(0, -1) if waiting or tt < 3.3 and tt > 0.7 else (1, 0), sy=1.0 - (0.08 if 3.35 <= tt < 3.5 else 0))
        draw_char(img, CX, GY, o)
        if ppos: put_rot(img, sphere(PANC, 200, 50, 0.3), ppos[0], ppos[1], 0 if tt >= 3.0 else 720 * tt)
        if 0.7 <= tt < 1.4: shake = 6
        if waiting:
            dots = '.' * (1 + int((tt - 1.3) / 0.4) % 3)
            put_text(img, 'WAIT FOR IT' + dots, 620, 250, 80, (255, 255, 255))
        if tt >= 3.4: put_text(img, 'PERFECT.', 620, 240, 120, PANC, scale=back(seg(tt, 3.4, 3.6)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: mısır gevreği
FLAKE = [(240, 190, 90), (225, 160, 60), (250, 210, 120)]
BOWL = (780, TTOP - 20)


def cereal_box(img, cx, cy, ang):
    spr = Image.new('RGBA', (L(140), L(200)), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    d.rounded_rectangle([0, 0, L(139), L(199)], radius=L(8), fill=(240, 120, 40), outline=DARK, width=L(4))
    d.ellipse([L(30), L(60), L(110), L(140)], fill=(255, 220, 90)); put_rot(img, spr, cx, cy, ang)


def milk_carton(img, cx, cy, ang):
    spr = Image.new('RGBA', (L(110), L(190)), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    d.rectangle([0, L(40), L(109), L(189)], fill=(250, 250, 250), outline=DARK, width=L(4))
    d.polygon([(0, L(40)), (L(55), 0), (L(109), L(40))], fill=(80, 140, 230), outline=DARK)
    put_rot(img, spr, cx, cy, ang)


def gag_cereal(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    d = ImageDraw.Draw(img)
    put_sphere(img, (90, 150, 220), BOWL[0], BOWL[1], 220, 90, 0.5)
    if v == 'N':
        cereal_box(img, BOWL[0] + 70, BOWL[1] - 200, 120 * sm(seg(tt, 0.3, 0.6)) * (1 - sm(seg(tt, 1.3, 1.5))))
        particles(img, 81, 0.6, tt, 40, (BOWL[0] + 20, BOWL[1] - 170), (-60, 60), (100, 300), 1400, FLAKE, (14, 22), life=0.4, emit=0.7)
        if tt > 0.8: put_sphere(img, FLAKE[0], BOWL[0], BOWL[1] - 30, 160 * min(1, (tt - 0.8) / 0.6), 40, 0.3)
        milk_carton(img, BOWL[0] + 190, BOWL[1] - 180, 110 * sm(seg(tt, 1.6, 1.9)) * (1 - sm(seg(tt, 2.5, 2.7))))
        if 1.9 <= tt < 2.5: d.line(box(BOWL[0] + 110, BOWL[1] - 140, BOWL[0] + 40, BOWL[1] - 30), fill=(250, 250, 250), width=L(14))
        o.update(mouth='smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o)
    else:
        over = sm(seg(tt, 0.6, 2.2))
        milk_carton(img, BOWL[0] + 190, BOWL[1] - 180, 110 * sm(seg(tt, 0.3, 0.6)) * (1 - sm(seg(tt, 2.2, 2.4))))
        if 0.6 <= tt < 2.2: d.line(box(BOWL[0] + 110, BOWL[1] - 140, BOWL[0] + 40, BOWL[1] - 30), fill=(250, 250, 250), width=L(14))
        if over > 0: put_sphere(img, (250, 250, 250), 620, GY + 10, 1000 * over, 70 * over, 0.6)
        if over > 0.2: put_sphere(img, (250, 250, 250), BOWL[0], BOWL[1] - 30, 230, 50, 0.6)
        cereal_box(img, BOWL[0] + 70, BOWL[1] - 220, 160 * sm(seg(tt, 2.4, 2.7)))
        particles(img, 82, 2.7, tt, 90, (BOWL[0] + 10, BOWL[1] - 180), (-200, 200), (100, 400), 1500, FLAKE, (16, 26), life=0.8, emit=1.0)
        o.update(mouth='grin', mo=1.0, eyes='crazy', brow='angry', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        if 0.8 <= tt < 2.6: put_text(img, 'MILK FIRST.', 600, 220, 120, (255, 255, 255), scale=back(seg(tt, 0.8, 1.0)), rot=-6)
        if tt >= 3.6: put_text(img, 'NO REGRETS.', 600, 230, 110, (255, 230, 60), scale=back(seg(tt, 3.6, 3.8)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: yumurta
EGG, YOLK = (250, 245, 230), (255, 190, 40)


def gag_egg(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1)
    put_sphere(img, (230, 230, 240), BOWL[0], BOWL[1], 220, 90, 0.5)
    if v == 'N':
        ep = lp(hd, (BOWL[0], BOWL[1] - 90), sm(seg(tt, 0.3, 0.9))) if tt < 1.6 else lp((BOWL[0], BOWL[1] - 90), hd, sm(seg(tt, 1.6, 2.0)))
        cracked = tt >= 1.0
        o.update(hands=[None, ep], mouth='smile', eyes='happy' if tt > 1.6 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        if not cracked: put_sphere(img, EGG, ep[0], ep[1] - 50, 60, 76, 0.5)
        else:
            y = lerp(BOWL[1] - 90, BOWL[1] - 34, sm(seg(tt, 1.0, 1.3)))
            put_sphere(img, YOLK, BOWL[0], y, 50, 40 if tt < 1.3 else 26, 0.6)
        hand(img, ep)
        if 1.0 <= tt < 1.5: put_text(img, 'tap', BOWL[0], BOWL[1] - 200, 50, (255, 255, 255), scale=back(seg(tt, 1.0, 1.15)))
    else:
        top = head_top()
        ep = lp(hd, (CX + 30, top - 40), sm(seg(tt, 0.3, 0.9)))
        smashed = tt >= 1.0
        o.update(hands=[None, ep] if tt < 1.4 else [None, None], mouth='grin' if tt < 1.0 else ('open' if tt < 1.6 else 'grin'), mo=1.0,
                 eyes='crazy' if tt < 1.0 or tt > 1.6 else 'happy', brow='angry' if tt < 1.0 else None, look=(0, -1) if tt < 1.0 else (1, 0),
                 sy=1.0 - (0.1 if 1.0 <= tt < 1.15 else 0))
        info = draw_char(img, CX, GY, o)
        if not smashed: put_sphere(img, EGG, ep[0], ep[1] - 40, 60, 76, 0.5)
        else:
            put_sphere(img, YOLK, CX + 10, info['cy'] - info['ry'] + 10, 120, 50, 0.6)
            put_sphere(img, (255, 250, 235), CX + 10, info['cy'] - info['ry'] + 4, 170, 46, 0.4)
            put_sphere(img, YOLK, CX + 6, info['cy'] - info['ry'] + 2, 64, 44, 0.7)
            for k in range(3):
                dy = ((tt - 1.0 - k * 0.5) % 1.6) * 160
                put_sphere(img, YOLK, CX - 70 + k * 70, info['cy'] - info['ry'] + 40 + dy, 22, 30, 0.6)
            if tt < 1.6: put_text(img, 'CRACK!', 620, 220, 120, (255, 255, 255), scale=back(seg(tt, 1.0, 1.15)), rot=-8)
        if tt < 1.4: hand(img, ep)
        if 1.0 <= tt < 1.2: shake = 12
        if tt >= 2.4: put_text(img, 'PROTEIN.', 620, 240, 120, YOLK, scale=back(seg(tt, 2.4, 2.6)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: karpuz
MELON, MELON_IN = (60, 150, 70), (240, 70, 80)
MEL = (840, TTOP - 80)


def draw_melon(img, cx, cy, s=1.0, bite=0.0):
    put_sphere(img, MELON, cx, cy, 300 * s, 190 * s, 0.4)
    d = ImageDraw.Draw(img)
    for dx in (-80, -30, 20, 70):
        d.arc(box(cx + dx * s - 40 * s, cy - 92 * s, cx + dx * s + 40 * s, cy + 92 * s), 250, 290, fill=(35, 100, 45), width=L(10 * s))
    if bite > 0:
        put_sphere(img, (250, 250, 230), cx - 60 * s, cy - 10 * s, 170 * s * bite, 160 * s * bite, 0.1)
        put_sphere(img, MELON_IN, cx - 60 * s, cy - 10 * s, 150 * s * bite, 140 * s * bite, 0.2)


def gag_watermelon(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        draw_melon(img, *MEL, bite=0.0)
        sp = lp((MEL[0] - 120, MEL[1] + 20), (CX + 130, my), sm(seg(tt, 0.6, 1.1))) if tt < 2.3 else None
        hr = lp(hd, (MEL[0] - 120, MEL[1] + 20), sm(seg(tt, 0.2, 0.6))) if tt < 0.6 else (sp if sp else hd)
        o.update(hands=[None, hr], mouth='chew' if 1.2 <= tt < 2.3 else 'smile', eyes='happy' if tt > 2.3 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if sp and tt >= 0.6:
            tri(img, [(sp[0] - 60, sp[1] - 60), (sp[0] + 60, sp[1] - 60), (sp[0], sp[1] + 40)], MELON_IN)
        hand(img, hr)
    else:
        mp = lp(MEL, (CX + 60, my - 20), sm(seg(tt, 0.3, 0.9)))
        bite = sm(seg(tt, 1.2, 3.0))
        o.update(mouth='open' if 1.0 <= tt < 3.0 else 'grin', mo=1.0, eyes='crazy', brow='angry' if tt < 1.0 else None, look=(1, 0),
                 puff=sm(seg(tt, 1.6, 2.6)) * (1 - sm(seg(tt, 3.2, 3.8))),
                 hands=[(mp[0] - 170, mp[1] + 20), (mp[0] + 170, mp[1] + 20)] if tt >= 0.3 else [None, None])
        draw_char(img, CX, GY, o)
        draw_melon(img, mp[0] + 40 * (tt >= 0.9), mp[1], 1.0, bite)
        if tt >= 0.3:
            hand(img, (mp[0] - 170, mp[1] + 20)); hand(img, (mp[0] + 170, mp[1] + 20))
        particles(img, 91, 3.2, tt, 24, (CX + 90, my), (300, 900), (-500, -100), 1500, [(30, 25, 30)], (10, 16), life=1.0, emit=0.6)
        if 1.2 <= tt < 3.0: put_text(img, 'NOM NOM NOM', 620, 200, 96, MELON_IN, scale=1.0 + 0.05 * math.sin(tt * 30), rot=-6, max_w=980)
        if tt >= 3.3: put_text(img, 'NO KNIFE.', 620, 240, 120, (255, 255, 255), scale=back(seg(tt, 3.3, 3.5)), rot=6)
        if 1.2 <= tt < 3.0: shake = 3
    return shake


# ---------------------------------------------------------------- gag: halter
def dumbbell(img, cx, cy, s=1.0, col=(255, 120, 170)):
    d = ImageDraw.Draw(img)
    d.line(box(cx - 60 * s, cy, cx + 60 * s, cy), fill=(120, 120, 130), width=L(12 * s))
    for sx_ in (-1, 1): put_sphere(img, col, cx + sx_ * 60 * s, cy, 50 * s, 70 * s, 0.6)


def gag_dumbbell(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    if v == 'N':
        rep = abs(math.sin(math.pi * clamp((tt - 0.4) / 2.2) * 3)) if 0.4 <= tt < 2.6 else 0
        hr = (CX + R + 30, lerp(GY - 120, my - 60, rep))
        o.update(hands=[None, hr], mouth='flat' if rep > 0.5 else 'smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, -0.2))
        draw_char(img, CX, GY, o)
        dumbbell(img, hr[0] + 10, hr[1], 0.7); hand(img, hr)
        if tt > 2.6: put_text(img, '3 reps. done.', 620, 320, 60, (255, 255, 255), scale=back(seg(tt, 2.6, 2.8)), rot=-4)
    else:
        lift = sm(seg(tt, 0.5, 1.4)); fall = sm(seg(tt, 2.0, 2.25))
        squash = fall * (1 - sm(seg(tt, 3.4, 3.8)))
        sy = 1.0 - 0.55 * squash; sx = 1.0 + 0.45 * squash
        top = GY - 26 - 2 * R * sy
        by = lerp(GY - 140, top - 230, lift) if tt < 2.0 else lerp(top - 230, top - 20, fall)
        if tt >= 3.4: by = lerp(top - 20, top - 260, sm(seg(tt, 3.4, 3.8)))
        hands = [(CX - 230, by + 20), (CX + 230, by + 20)] if (tt < 2.0 or tt >= 3.4) else [None, None]
        o.update(hands=hands, mouth='flat' if tt < 1.4 else ('open' if tt < 3.4 else 'grin'), mo=1.0, eyes='crazy' if tt < 2.0 or tt >= 3.4 else 'happy',
                 brow='angry' if tt < 2.0 else None, sx=sx, sy=sy, look=(0, -1) if tt < 2.0 else (0, 0))
        draw_char(img, CX, GY, o)
        dumbbell(img, CX, by, 2.6, col=(40, 40, 50))
        for h_ in hands:
            if h_: hand(img, h_)
        if 0.6 <= tt < 2.0: put_text(img, '500 KG', 700, 250, 110, (255, 230, 60), rot=-6)
        if 2.0 <= tt < 2.3: shake = 22
        if tt >= 3.6: put_text(img, 'LEG DAY.', 640, 240, 120, (255, 255, 255), scale=back(seg(tt, 3.6, 3.8)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: vantilatör
FANP = (870, TTOP - 150)


def draw_fan(img, cx, cy, ang, blur=0.0):
    d = ImageDraw.Draw(img, 'RGBA')
    d.line(box(cx, cy + 60, cx, cy + 140), fill=(80, 80, 90), width=L(14))
    put_sphere(img, (90, 90, 100), cx, cy + 146, 140, 30, 0.5)
    d.ellipse(box(cx - 120, cy - 120, cx + 120, cy + 120), outline=(160, 160, 170), width=L(6))
    if blur > 0.5:
        d.ellipse(box(cx - 110, cy - 110, cx + 110, cy + 110), fill=(150, 200, 240, 120))
    else:
        for k in range(3):
            a = ang + k * 120; px, py = rotv(0, -70, a)
            put_rot(img, sphere((120, 190, 240), 60, 130, 0.4), cx + px, cy + py, a)
    put_sphere(img, (70, 70, 80), cx, cy, 44, 44, 0.6)


def gag_fan(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    d = ImageDraw.Draw(img, 'RGBA')
    if v == 'N':
        spd = sm(seg(tt, 0.5, 1.2))
        draw_fan(img, *FANP, gt * 400 * spd)
        for k in range(3):
            x = FANP[0] - 150 - ((tt * 300 + k * 120) % 360)
            if spd > 0.3: d.line(box(x, 360 + k * 70, x - 60, 360 + k * 70), fill=(255, 255, 255, 150), width=L(4))
        o.update(mouth='smile', eyes='happy' if tt > 1.2 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt > 1.4: put_text(img, 'ahh~ breeze', 600, 320, 56, (255, 255, 255), scale=back(seg(tt, 1.4, 1.6)), rot=-4)
    else:
        spd = sm(seg(tt, 0.4, 1.0))
        draw_fan(img, *FANP, gt * 2000, blur=spd)
        slide = 150 * sm(seg(tt, 1.2, 2.6)) * (1 - sm(seg(tt, 3.8, 4.4)))
        for k in range(8):
            x = FANP[0] - 150 - ((tt * 1400 + k * 90) % 700)
            if spd > 0.3: d.line(box(x, 300 + k * 50, x - 140, 300 + k * 50), fill=(255, 255, 255, 170), width=L(6))
        o.update(mouth='open' if 1.0 <= tt < 3.8 else 'grin', mo=0.6 + 0.4 * math.sin(gt * 50), eyes='happy' if 1.0 <= tt < 3.8 else 'crazy',
                 brow='angry' if tt < 1.0 else None, sx=1.0 + 0.12 * spd * (tt < 3.8), sy=1.0 - 0.06 * spd * (tt < 3.8), look=(1, 0))
        draw_char(img, CX - slide, GY, o)
        if 1.0 <= tt < 3.8: put_text(img, 'MAX SPEED!', 620, 200, 120, (120, 190, 240), scale=1.0 + 0.04 * math.sin(tt * 40), rot=-6)
        if 1.0 <= tt < 3.8: shake = 5
        if tt >= 4.0: put_text(img, 'REFRESHING.', 620, 240, 110, (255, 255, 255), scale=back(seg(tt, 4.0, 4.2)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: muz
BAN = (255, 220, 60)


def banana(img, cx, cy, ang=0.0, peeled=0.0, s=1.0):
    put_rot(img, sphere(BAN if peeled < 0.5 else (250, 245, 210), 190 * s, 50 * s, 0.5), cx, cy, ang + 20)
    if peeled > 0:
        for k in (-1, 1):
            put_rot(img, sphere(BAN, 120 * s, 34 * s, 0.4), cx + k * 40 * s * peeled, cy + 40 * s, ang + 20 + k * 50 * peeled)


def gag_banana(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        bp = lp((850, TTOP - 30), (CX + 140, my - 10), sm(seg(tt, 0.3, 0.8)))
        peel = sm(seg(tt, 0.9, 1.5))
        hr = (bp[0] + 20, bp[1] + 40) if tt >= 0.3 else hd
        o.update(hands=[None, hr], mouth='chew' if 1.7 <= tt < 2.8 else 'smile', eyes='happy' if tt > 2.8 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt < 2.8: banana(img, bp[0], bp[1], -60 * peel, peel, 1.0 - 0.5 * sm(seg(tt, 1.7, 2.6)))
        hand(img, hr)
    else:
        bp = lp((850, TTOP - 30), (CX + 60, my + 10), sm(seg(tt, 0.3, 0.9)))
        inside = sm(seg(tt, 1.2, 2.2))
        o.update(mouth='open' if 1.0 <= tt < 2.2 else 'chew' if tt < 3.6 else 'grin', mo=1.0, eyes='crazy', brow='angry' if tt < 2.2 else None,
                 look=(1, 0), puff=sm(seg(tt, 2.0, 2.4)) * (1 - sm(seg(tt, 3.4, 3.8))))
        draw_char(img, CX, GY, o)
        if inside < 0.98: banana(img, bp[0] + 120 * (1 - inside), bp[1], 0, 0.0, 1.0)
        if 1.2 <= tt < 2.2: put_text(img, 'NO PEELING', 620, 210, 100, BAN, scale=back(seg(tt, 1.2, 1.4)), rot=-6, max_w=980)
        if tt >= 3.6: put_text(img, '...PEEL INCLUDED.', 600, 250, 84, (255, 255, 255), scale=back(seg(tt, 3.6, 3.8)), rot=5, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: kâğıt uçak
def plane(img, cx, cy, s=1.0, ang=0.0):
    spr = Image.new('RGBA', (L(240 * s), L(120 * s)), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    d.polygon([(0, L(60 * s)), (L(239 * s), L(10 * s)), (L(90 * s), L(119 * s))], fill=(250, 250, 255), outline=DARK)
    d.line([(0, L(60 * s)), (L(239 * s), L(10 * s))], fill=(190, 190, 210), width=L(3))
    put_rot(img, spr, cx, cy, ang)


def gag_paperplane(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1)
    if v == 'N':
        throw = tt >= 1.0
        hr = lp(hd, (CX + 220, GY - 330), sm(seg(tt, 0.4, 0.9))) if tt < 1.3 else lp((CX + 220, GY - 330), hd, sm(seg(tt, 1.3, 1.7)))
        o.update(hands=[None, hr], mouth='smile' if tt < 1.0 else 'o', eyes='happy' if tt > 2.2 else 'normal', look=(1, -0.5))
        draw_char(img, CX, GY, o)
        if not throw: plane(img, hr[0] + 60, hr[1] - 20, 0.6, -10)
        else:
            u = seg(tt, 1.0, 2.6); plane(img, lerp(CX + 280, 1040, u), GY - 350 + 140 * math.sin(math.pi * u) * 0.6 + 60 * u, 0.6, -10 + 20 * u)
        hand(img, hr)
        if tt > 2.4: put_text(img, 'nice flight', 600, 300, 56, (255, 255, 255), scale=back(seg(tt, 2.4, 2.6)), rot=-4)
    else:
        grow = sm(seg(tt, 0.3, 1.0))
        fly = sm(seg(tt, 2.0, 3.4))
        px, py = lerp(CX + 20, 1300, fly), lerp(GY - 30, -260, fly)
        o.update(mouth='grin', mo=1.0, eyes='crazy', brow='angry' if tt < 2.0 else None, look=(1, -0.5))
        if tt < 1.4:
            draw_char(img, CX, GY, o); plane(img, CX + 250, GY - 120, 0.6 + 1.8 * grow, -8)
        else:
            plane(img, px + 30, py + 60, 2.4, -8 - 18 * fly)
            draw_char(img, px - 30, py - 30 + 20 * math.sin(tt * 8), o)
        if 1.4 <= tt < 2.0: put_text(img, 'BOARDING...', 640, 230, 90, (255, 255, 255), rot=-5)
        if 2.0 <= tt < 3.4: put_text(img, 'BYE!', 600, 220, 150, (255, 230, 60), scale=back(seg(tt, 2.0, 2.2)), rot=-8)
        if tt >= 3.6: put_text(img, '...gone.', 540, 330, 80, (220, 220, 230), scale=back(seg(tt, 3.6, 3.8)), rot=4)
    return shake


# ---------------------------------------------------------------- gag: tükenmez kalem
def pen(img, cx, cy, clicked):
    d = ImageDraw.Draw(img)
    d.line(box(cx, cy, cx + 20, cy - 150), fill=(60, 110, 220), width=L(16))
    d.line(box(cx + 20, cy - 150, cx + 24, cy - 168 + (8 if clicked else 0)), fill=(230, 230, 240), width=L(10))
    d.line(box(cx - 4, cy + 4, cx, cy + 20), fill=(40, 40, 50), width=L(5))


def gag_pen(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    d = ImageDraw.Draw(img)
    d.rectangle(box(720, TTOP - 16, 980, TTOP - 4), fill=(250, 250, 245))
    hp = (CX + 230, GY - 300)
    if v == 'N':
        clicked = tt >= 0.6
        o.update(hands=[None, hp], mouth='smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        pen(img, hp[0] + 10, hp[1] - 20, clicked); hand(img, hp)
        if 1.0 <= tt:
            w = min(1, (tt - 1.0) / 1.4)
            pts = [(L(740 + 220 * w * i / 20), L(TTOP - 30 - 10 * math.sin(i * 1.3))) for i in range(21)]
            d.line(pts, fill=(60, 110, 220), width=L(4))
        if 0.6 <= tt < 1.0: put_text(img, 'click', hp[0] + 120, hp[1] - 170, 46, (255, 255, 255), scale=back(seg(tt, 0.6, 0.75)))
    else:
        k = int((tt - 0.6) / 0.11) if 0.6 <= tt < 4.0 else (-1 if tt < 0.6 else 31)
        clicked = k >= 0 and k % 2 == 0 and tt < 4.0
        twitch = (math.sin(gt * 60) * 0.06) if 1.5 <= tt < 4.0 else 0
        o.update(hands=[None, hp], mouth='grin', mo=0.8 + 0.2 * clicked, eyes='crazy', brow='angry' if tt < 2.0 else None,
                 look=(1, -0.3), eye_s=1.0 + twitch + (0.15 if tt >= 2.5 else 0))
        draw_char(img, CX, GY, o)
        pen(img, hp[0] + 10, hp[1] - 20 + (6 if clicked else 0), clicked); hand(img, hp)
        if k >= 0 and tt < 4.0: put_text(img, f'CLICK x{min(k + 1, 31)}', 640, 230, 110, (255, 255, 255), rot=-6)
        if tt >= 4.1: put_text(img, 'SATISFYING.', 620, 250, 110, (255, 230, 60), scale=back(seg(tt, 4.1, 4.3)), rot=6)
    return shake


GAGS.update({
    'umbrella': dict(debut='2026-10-31', title='RAINY DAY', name='Umbrella', wall=(200, 210, 230), fn=gag_umbrella,
                     N=[(0.5, 'whoosh_s'), (1.0, 'pop')],
                     P=[(0.0, 'sting'), (0.6, 'fizz', 1.8), (3.0, 'slurp', 0.8), (3.7, 'ahh')]),
    'pancake': dict(debut='2026-10-31', title='MAKING PANCAKES', name='Pancake', wall=(250, 235, 210), fn=gag_pancake,
                    N=[(0.3, 'fizz', 0.6), (1.0, 'whoosh_s'), (1.7, 'pop'), (1.9, 'ding')],
                    P=[(0.0, 'sting'), (0.7, 'whoosh'), (3.0, 'whoosh_s'), (3.35, 'splat'), (3.5, 'ding')]),
    'cereal': dict(debut='2026-10-31', title='BREAKFAST CEREAL', name='Cereal', wall=(245, 235, 215), fn=gag_cereal,
                   N=[(0.6, 'rattle', 0.7), (1.9, 'squirt'), (2.6, 'ding')],
                   P=[(0.0, 'sting'), (0.6, 'squirt'), (1.2, 'squirt'), (1.8, 'splat'), (2.7, 'rattle', 1.0), (3.6, 'boing')]),
    'egg': dict(debut='2026-10-31', title='CRACKING AN EGG', name='Egg', wall=(250, 240, 220), fn=gag_egg,
                N=[(1.0, 'click'), (1.25, 'splat')],
                P=[(0.0, 'sting'), (1.0, 'smash'), (1.05, 'splat'), (2.4, 'boing')]),
    'watermelon': dict(debut='2026-10-31', title='WATERMELON', name='Watermelon', wall=(225, 245, 215), fn=gag_watermelon,
                       N=[(1.2, 'crunch'), (1.6, 'crunch'), (2.0, 'crunch')],
                       P=[(0.0, 'sting')] + [(1.2 + i * 0.25, 'crunch') for i in range(7)] + [(3.2, 'blow', 0.5), (3.3, 'boing')]),
    'dumbbell': dict(debut='2026-11-07', title='GYM TIME', name='Dumbbell', wall=(215, 220, 230), fn=gag_dumbbell,
                     N=[(0.8, 'pop'), (1.5, 'pop'), (2.2, 'pop'), (2.6, 'ding')],
                     P=[(0.0, 'sting'), (0.5, 'inhale', 1.0), (2.0, 'bang'), (2.05, 'bonk'), (3.4, 'boing'), (3.6, 'horn')]),
    'fan': dict(debut='2026-11-07', title='HOT DAY', name='Fan', wall=(250, 235, 200), fn=gag_fan,
                N=[(0.5, 'click'), (0.6, 'blow', 2.0)],
                P=[(0.0, 'sting'), (0.4, 'click'), (0.5, 'blow', 3.3), (1.0, 'whoosh'), (4.0, 'ding')]),
    'banana': dict(debut='2026-11-07', title='EATING A BANANA', name='Banana', wall=(250, 245, 210), fn=gag_banana,
                   N=[(0.9, 'rattle', 0.5), (1.7, 'crunch'), (2.1, 'crunch')],
                   P=[(0.0, 'sting'), (1.2, 'gulp'), (2.2, 'crunch'), (2.6, 'crunch'), (3.0, 'crunch'), (3.6, 'burp')]),
    'paperplane': dict(debut='2026-11-07', title='PAPER PLANE', name='Paper Plane', wall=(215, 230, 250), fn=gag_paperplane,
                       N=[(1.0, 'whoosh_s'), (2.4, 'ding')],
                       P=[(0.0, 'sting'), (0.3, 'rattle', 0.7), (2.0, 'whoosh'), (2.2, 'horn'), (3.6, 'pop')]),
    'pen': dict(debut='2026-11-07', title='CLICKING A PEN', name='Pen', wall=(230, 225, 240), fn=gag_pen,
                N=[(0.6, 'click'), (1.0, 'rattle', 1.2)],
                P=[(0.0, 'sting')] + [(0.6 + i * 0.22, 'click') for i in range(16)] + [(4.1, 'ding')]),
})


# ================================================================ 2026-10-11 (2) yeni gag'ler (44'e çıkış)
TOAST = (225, 170, 100)
TOASTER = (840, TTOP - 60)


def toaster(img, cx, cy):
    put(img, cyl((190, 195, 205), 220, 130, 30), cx, cy)
    d = ImageDraw.Draw(img)
    for dx in (-45, 45): d.rounded_rectangle(box(cx + dx - 30, cy - 66, cx + dx + 30, cy - 56), radius=L(4), fill=(40, 40, 50))
    d.rectangle(box(cx + 100, cy - 10, cx + 124, cy + 4), fill=(60, 60, 70))


def toast(img, cx, cy, ang=0.0, s=1.0):
    spr = Image.new('RGBA', (L(90 * s), L(100 * s)), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    d.rounded_rectangle([0, L(10 * s), L(89 * s), L(99 * s)], radius=L(10 * s), fill=TOAST, outline=(150, 100, 50), width=L(5 * s))
    d.ellipse([0, 0, L(89 * s), L(40 * s)], fill=TOAST, outline=(150, 100, 50), width=L(5 * s))
    put_rot(img, spr, cx, cy, ang)


def gag_toast(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    if v == 'N':
        up = 60 * sm(seg(tt, 1.0, 1.15))
        for dx in (-45, 45): toast(img, TOASTER[0] + dx, TOASTER[1] - 70 - up)
        toaster(img, *TOASTER)
        o.update(mouth='smile', eyes='happy' if tt > 1.3 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt > 1.0: put_text(img, 'ding!', TOASTER[0], TOASTER[1] - 260, 54, (255, 255, 255), scale=back(seg(tt, 1.0, 1.2)))
    else:
        toaster(img, *TOASTER)
        u = seg(tt, 0.8, 2.6)
        for k, dx in enumerate((-45, 45)):
            if tt < 0.8: toast(img, TOASTER[0] + dx, TOASTER[1] - 70)
            elif u < 1:
                x = lerp(TOASTER[0] + dx, CX + 10, u); y = TOASTER[1] - 70 - 900 * u + 820 * u * u + k * 30
                toast(img, x, y, 720 * u + k * 90)
        catch = tt >= 2.6
        o.update(mouth='open' if 1.6 <= tt < 2.6 else ('chew' if tt < 3.6 else 'grin'), mo=1.0, eyes='crazy', brow='angry' if tt < 0.8 else None,
                 look=(0.3, -1) if 0.8 <= tt < 2.6 else (1, 0), puff=sm(seg(tt, 2.6, 2.8)) * (1 - sm(seg(tt, 3.4, 3.8))))
        draw_char(img, CX, GY, o)
        if 0.8 <= tt < 1.1: shake = 14
        if 0.8 <= tt < 2.0: put_text(img, 'LAUNCH!', 640, 220, 120, (255, 140, 40), scale=back(seg(tt, 0.8, 1.0)), rot=-8)
        if catch: put_text(img, 'CAUGHT IT.', 620, 240, 110, (255, 255, 255), scale=back(seg(tt, 2.6, 2.8)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: yoyo
YOYO = (230, 60, 80)


def gag_yoyo(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    d = ImageDraw.Draw(img)
    hp = (CX + R + 40, GY - 220)
    if v == 'N':
        drop = abs(math.sin(math.pi * clamp((tt - 0.4) / 2.4) * 3)) if 0.4 <= tt < 2.8 else 0
        y = hp[1] + 20 + 260 * drop
        o.update(hands=[None, hp], mouth='smile', eyes='happy' if tt > 2.8 else 'normal', look=(1, 0.5 * drop))
        draw_char(img, CX, GY, o)
        d = ImageDraw.Draw(img); d.line(box(hp[0], hp[1], hp[0], y), fill=(250, 250, 250), width=L(3))
        put_sphere(img, YOYO, hp[0], y, 60, 60, 0.6); hand(img, hp)
    else:
        a = (tt - 0.5) * 6.0 if tt >= 0.5 else 0
        r_ = 120 + 300 * sm(seg(tt, 0.5, 2.0))
        tangled = tt >= 3.0
        if not tangled:
            yx, yy = hp[0] + math.cos(a) * r_, hp[1] + math.sin(a) * r_ * 0.7
        o.update(hands=[None, hp] if not tangled else [None, None], mouth='grin' if not tangled else 'flat', mo=1.0, eyes='crazy' if not tangled else 'happy',
                 brow='angry' if tt < 1.0 else None, look=(1, 0))
        info = draw_char(img, CX, GY, o)
        d = ImageDraw.Draw(img)
        if not tangled:
            d.line(box(hp[0], hp[1], yx, yy), fill=(250, 250, 250), width=L(3))
            put_sphere(img, YOYO, yx, yy, 64, 64, 0.6); hand(img, hp)
            if tt >= 1.0: put_text(img, 'AROUND THE WORLD!', 600, 180, 84, YOYO, rot=-6, max_w=980)
        else:
            for k in range(7):
                yk = info['cy'] - 120 + k * 40
                d.arc(box(CX - 160, yk - 30, CX + 160, yk + 30), 0, 180, fill=(250, 250, 250), width=L(5))
            put_sphere(img, YOYO, CX + 150, info['cy'] + 60, 60, 60, 0.6)
            put_text(img, 'TANGLED.', 620, 240, 120, (255, 255, 255), scale=back(seg(tt, 3.0, 3.2)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: peçete
TBOX = (850, TTOP - 50)


def gag_tissue(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box(TBOX[0] - 90, TBOX[1] - 50, TBOX[0] + 90, TBOX[1] + 50), radius=L(10), fill=(120, 190, 230), outline=DARK, width=L(4))
    d.ellipse(box(TBOX[0] - 40, TBOX[1] - 58, TBOX[0] + 40, TBOX[1] - 42), fill=(250, 250, 255))
    hd = hand_default(1)
    if v == 'N':
        hr = lp(hd, (TBOX[0], TBOX[1] - 110), sm(seg(tt, 0.3, 0.8))) if tt < 1.2 else lp((TBOX[0], TBOX[1] - 110), (CX + 90, mouth_y() - 30), sm(seg(tt, 1.2, 1.6)))
        o.update(hands=[None, hr], mouth='smile', eyes='happy' if tt > 2.0 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt >= 0.8: put_sphere(img, (250, 250, 255), hr[0], hr[1] - 40, 90, 70, 0.2)
        hand(img, hr)
        if tt > 2.0: put_text(img, 'one is enough', 600, 330, 54, (255, 255, 255), scale=back(seg(tt, 2.0, 2.2)), rot=-4)
    else:
        pull = sm(seg(tt, 0.5, 3.8))
        n = int(40 * pull)
        for k in range(n):
            r_ = random.Random(k)
            put_rot(img, sphere((250, 250, 255), 110, 70, 0.15), 560 + r_.uniform(-420, 420), GY - 10 - r_.uniform(0, 260 * pull), r_.uniform(-40, 40))
        ph = (CX + 220 + 40 * math.sin(gt * 18), GY - 300)
        o.update(hands=[None, ph], mouth='grin', mo=1.0, eyes='crazy', brow='angry' if tt < 1.0 else None, look=(1, -0.3))
        draw_char(img, CX, GY, o)
        if tt >= 0.5 and tt < 3.9:
            d = ImageDraw.Draw(img); d.line(box(TBOX[0], TBOX[1] - 50, ph[0], ph[1]), fill=(250, 250, 255), width=L(40))
        hand(img, ph)
        if 1.0 <= tt < 3.8: put_text(img, f'x{int(1 + 99 * pull)}', 760, 220, 120, (255, 255, 255), rot=-6)
        if tt >= 3.9: put_text(img, 'INFINITE.', 620, 240, 120, (120, 190, 230), scale=back(seg(tt, 3.9, 4.1)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: sivrisinek
def mosquito(img, x, y, gt):
    d = ImageDraw.Draw(img, 'RGBA')
    flap = 10 * math.sin(gt * 80)
    d.ellipse(box(x - 30, y - 22 - flap, x - 2, y - 2), fill=(230, 240, 255, 180))
    d.ellipse(box(x + 2, y - 22 + flap, x + 30, y - 2), fill=(230, 240, 255, 180))
    d.ellipse(box(x - 12, y - 8, x + 12, y + 8), fill=(50, 45, 55))
    d.line(box(x - 12, y, x - 34, y + 6), fill=(50, 45, 55), width=L(3))


def gag_mosquito(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        mx, my_ = 700 + 120 * math.sin(gt * 3), 330 + 60 * math.sin(gt * 5)
        hit = tt >= 1.4
        hr = lp(hand_default(1), (mx, my_), sm(seg(tt, 1.0, 1.4))) if tt < 1.8 else lp((mx, my_), hand_default(1), sm(seg(tt, 1.8, 2.2)))
        o.update(hands=[None, hr], mouth='flat' if tt < 1.4 else 'smile', eyes='normal' if tt < 1.6 else 'happy', look=(1, -0.6))
        draw_char(img, CX, GY, o)
        if not hit: mosquito(img, mx, my_, gt)
        hand(img, hr)
        if 1.4 <= tt < 2.0: put_text(img, 'clap', mx, my_ - 90, 54, (255, 255, 255), scale=back(seg(tt, 1.4, 1.55)))
    else:
        d = ImageDraw.Draw(img)
        swings = (0.8, 1.6, 2.4)
        k = sum(1 for s in swings if tt >= s)
        targets = [(800, 300), (560, 420), (900, 470), (CX + 6, mouth_y() - 70)]
        mpos = targets[min(k, 3)] if tt < 3.2 else targets[3]
        mx, my_ = mpos[0] + 20 * math.sin(gt * 9), mpos[1] + 14 * math.cos(gt * 11)
        if tt >= 3.2: mx, my_ = targets[3]
        sw = targets[max(0, k - 1)] if k else (CX + 200, GY - 300)
        ang = -60 if any(s <= tt < s + 0.15 for s in swings) else 20
        o.update(mouth='grin' if tt < 3.2 else 'o', mo=1.0, eyes='crazy', brow='angry', look=(1, -0.4) if tt < 3.2 else (0, -0.2),
                 hands=[None, (sw[0] - 40, sw[1] + 160)])
        draw_char(img, CX, GY, o)
        d = ImageDraw.Draw(img)
        d.line(box(sw[0] - 40, sw[1] + 160, sw[0], sw[1]), fill=(120, 80, 50), width=L(10))
        put_rot(img, sphere((255, 90, 90), 130, 150, 0.2), sw[0], sw[1] - 30, ang)
        hand(img, (sw[0] - 40, sw[1] + 160))
        mosquito(img, mx, my_, gt)
        if any(s <= tt < s + 0.2 for s in swings): shake = 16; put_text(img, 'MISS!', 640, 200, 110, (255, 255, 255), rot=-8)
        if tt >= 3.3: put_text(img, '...HE WINS.', 620, 250, 100, (255, 230, 60), scale=back(seg(tt, 3.3, 3.5)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: şekerleme (uyku)
def zzz(img, tt, x, y, big=False):
    for k in range(3):
        a = (tt * 0.8 + k / 3) % 1.0
        put_text(img, 'Z', x + 60 * a + k * 10, y - 200 * a, (60 if not big else 120) * (0.6 + a), (200, 210, 255), rot=-10)


def gag_nap(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        put_sphere(img, (250, 250, 255), CX, GY - 10, 360, 70, 0.3)
        o.update(mouth='smile' if tt < 0.8 else 'o', mo=0.2, eyes='sleepy' if tt < 0.8 else 'happy', sy=1.0 - 0.06 * sm(seg(tt, 0.8, 1.2)))
        draw_char(img, CX, GY, o)
        if tt > 1.0: zzz(img, tt, CX + 120, 380)
    else:
        snore = math.sin(gt * 4)
        o.update(mouth='open', mo=0.5 + 0.5 * max(0, snore), eyes='crazy', look=(0, 0), sy=1.0 + 0.04 * snore)
        draw_char(img, CX, GY, o)
        if tt > 0.8: zzz(img, tt, CX + 140, 380, big=True)
        if tt > 0.8 and snore > 0.7: shake = 8
        if 1.0 <= tt < 3.0: put_text(img, 'SLEEPING.', 680, 200, 100, (200, 210, 255), rot=-6)
        if tt >= 3.2: put_text(img, '(eyes open)', 640, 250, 80, (255, 255, 255), scale=back(seg(tt, 3.2, 3.4)), rot=5)
    return shake


# ---------------------------------------------------------------- gag: kâğıt top / basketbol
BIN = (930, GY - 40)


def trash_bin(img):
    put(img, cyl((110, 120, 140), 140, 170, 12), *BIN)
    put_sphere(img, (70, 80, 95), BIN[0], BIN[1] - 84, 140, 30, 0.3)


def gag_basket(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    trash_bin(img)
    paper = (245, 245, 240)
    if v == 'N':
        u = seg(tt, 0.8, 1.6)
        bx, by = (lerp(CX + 200, BIN[0], u), lerp(GY - 300, BIN[1] - 90, u) - 260 * math.sin(math.pi * u)) if tt < 1.6 else (BIN[0], BIN[1] - 70)
        o.update(hands=[None, (CX + 200, GY - 300) if tt < 0.9 else None], mouth='smile', eyes='happy' if tt > 1.7 else 'normal', look=(1, -0.2))
        draw_char(img, CX, GY, o)
        if tt < 1.6: put_sphere(img, paper, bx, by, 60, 56, 0.3)
        if tt >= 1.6: put_text(img, 'in.', 760, 330, 60, (255, 255, 255), scale=back(seg(tt, 1.6, 1.8)))
    else:
        pts = [(CX + 200, GY - 320), (140, 200), (960, 250), (150, 560), (720, 180), (BIN[0], BIN[1] - 80)]
        u = clamp((tt - 0.6) / 3.0) * (len(pts) - 1)
        i = min(int(u), len(pts) - 2); f = u - i
        bx, by = lerp(pts[i][0], pts[i + 1][0], f), lerp(pts[i][1], pts[i + 1][1], f)
        o.update(mouth='grin' if tt < 3.6 else 'open', mo=1.0, eyes='crazy', brow='angry' if tt < 0.6 else None,
                 look=((bx - CX) / 600, (by - 500) / 500), hands=[None, (CX + 200, GY - 320) if tt < 0.7 else None])
        draw_char(img, CX, GY, o)
        if tt < 3.6: put_sphere(img, paper, bx, by, 64, 60, 0.3)
        if 0.6 <= tt < 3.6 and (u % 1) < 0.12: shake = 8; put_text(img, 'BOING', bx, by - 70, 60, (255, 255, 255))
        if tt >= 3.6:
            confetti(img, 77, 3.6, tt, (BIN[0], BIN[1] - 120))
            put_text(img, 'NOTHING BUT NET!', 560, 230, 96, (255, 230, 60), scale=back(seg(tt, 3.6, 3.8)), rot=-6, max_w=960)
    return shake


# ---------------------------------------------------------------- gag: koli bandı
TAPE = (200, 160, 100)


def gag_tape(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    d = ImageDraw.Draw(img)
    if v == 'N':
        d.rectangle(box(720, TTOP - 150, 980, TTOP - 4), fill=(200, 150, 90), outline=(140, 100, 60), width=L(4))
        w = sm(seg(tt, 0.8, 1.8))
        if w > 0: d.rectangle(box(720, TTOP - 160, 720 + 260 * w, TTOP - 136), fill=(230, 200, 150))
        o.update(mouth='smile', eyes='happy' if tt > 2.0 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt > 2.0: put_text(img, 'sealed.', 850, 300, 56, (255, 255, 255), scale=back(seg(tt, 2.0, 2.2)))
    else:
        wraps = int(9 * sm(seg(tt, 0.6, 3.2)))
        spin = math.sin(gt * 20) * 10 if 0.6 <= tt < 3.2 else 0
        o.update(mouth='grin' if wraps < 5 else 'flat', mo=1.0, eyes='crazy', brow='angry' if tt < 0.6 else None, look=(0, 0))
        info = draw_char(img, CX + spin, GY, o)
        d = ImageDraw.Draw(img, 'RGBA')
        for k in range(wraps):
            yk = info['cy'] + info['ry'] - 30 - k * 34
            d.rounded_rectangle(box(CX - 165 + spin, yk - 14, CX + 165 + spin, yk + 14), radius=L(8), fill=(230, 200, 150, 235))
        if 0.6 <= tt < 3.2: put_text(img, 'RRRRIP!', 700, 220, 110, TAPE, rot=-6)
        if tt >= 3.3: put_text(img, 'SECURE.', 650, 250, 120, (255, 255, 255), scale=back(seg(tt, 3.3, 3.5)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: piyano
KEYS = (650, TTOP - 30)


def keyboard(img, hit=-1):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box(KEYS[0], KEYS[1] - 40, KEYS[0] + 380, KEYS[1] + 20), radius=L(10), fill=(40, 40, 50))
    for k in range(12):
        x = KEYS[0] + 10 + k * 30
        d.rectangle(box(x, KEYS[1] - 30, x + 26, KEYS[1] + 12), fill=(180, 180, 190) if k == hit else (250, 250, 250))
        if k % 7 not in (2, 6): d.rectangle(box(x + 18, KEYS[1] - 30, x + 34, KEYS[1] - 8), fill=(30, 30, 35))


def notes(img, seed, t0, tt, n, big=False):
    d = ImageDraw.Draw(img)
    for k in range(n):
        r_ = random.Random(seed + k); te = t0 + k * 0.25; a = tt - te
        if 0 <= a < 1.4:
            s = 1.6 if big else 1.0
            x = KEYS[0] + 190 + r_.uniform(-200, 200) + 60 * a; y = KEYS[1] - 80 - 220 * a
            c = r_.choice([(255, 120, 170), (120, 190, 255), (255, 220, 60)])
            d.ellipse(box(x - 16 * s, y - 11 * s, x + 16 * s, y + 11 * s), fill=c, outline=DARK, width=L(3))
            d.line(box(x + 14 * s, y, x + 14 * s, y - 60 * s), fill=DARK, width=L(5))
            d.line(box(x + 14 * s, y - 60 * s, x + 34 * s, y - 44 * s), fill=DARK, width=L(5))


def gag_piano(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        hit = int(tt * 4) % 12 if 0.5 <= tt < 2.6 else -1
        keyboard(img, hit)
        hr = (KEYS[0] + 20 + max(hit, 0) * 30, KEYS[1] - 40)
        o.update(hands=[None, hr], mouth='smile', eyes='happy', look=(1, 0.4))
        draw_char(img, CX, GY, o); hand(img, hr)
        notes(img, 5, 0.5, tt, 8)
    else:
        bang = 0.6 <= tt < 3.4 and (tt * 6) % 1 < 0.5
        keyboard(img, int(tt * 13) % 12)
        hands = [(KEYS[0] + 60, KEYS[1] - 60 - 80 * bang), (KEYS[0] + 300, KEYS[1] - 60 - 80 * (not bang))]
        o.update(hands=hands, mouth='open' if 0.6 <= tt < 3.4 else 'grin', mo=1.0, eyes='crazy', brow='angry', look=(1, 0.4))
        draw_char(img, CX + 30 * math.sin(gt * 12) * (0.6 <= tt < 3.4), GY, o)
        for h_ in hands: hand(img, h_)
        notes(img, 9, 0.6, tt, 14, big=True)
        if 0.6 <= tt < 3.4: shake = 6
        if tt >= 3.5: put_text(img, 'MASTERPIECE.', 600, 230, 110, (255, 255, 255), scale=back(seg(tt, 3.5, 3.7)), rot=6, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: kaktüs
CACT = (70, 160, 90)


def cactus(img, cx, by, s=1.0):
    put(img, cyl((200, 100, 60), 110 * s, 80 * s, 10), cx, by)
    put_sphere(img, CACT, cx, by - 110 * s, 80 * s, 160 * s, 0.4)
    put_rot(img, sphere(CACT, 40 * s, 90 * s, 0.4), cx - 52 * s, by - 120 * s, -30)
    put_rot(img, sphere(CACT, 40 * s, 80 * s, 0.4), cx + 50 * s, by - 140 * s, 30)
    d = ImageDraw.Draw(img)
    for k in range(10):
        r_ = random.Random(k); x = cx + r_.uniform(-36, 36) * s; y = by - 110 * s + r_.uniform(-70, 70) * s
        d.line(box(x, y, x + r_.choice((-1, 1)) * 12 * s, y - 6 * s), fill=(250, 250, 230), width=L(2))


def gag_cactus(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        cactus(img, 850, TTOP - 30)
        dr = 0.8 <= tt < 1.8
        o.update(mouth='smile', eyes='happy' if tt > 1.8 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if dr: particles(img, 101, 0.8, tt, 8, (850, TTOP - 260), (-20, 20), (0, 100), 1200, [(120, 190, 255)], (10, 14), life=0.4, emit=0.9)
        if tt > 2.0: put_text(img, 'one drop a week', 640, 320, 52, (255, 255, 255), scale=back(seg(tt, 2.0, 2.2)), rot=-4)
    else:
        cp = lp((850, TTOP - 30), (CX + 120, GY - 10), sm(seg(tt, 0.4, 1.0)))
        hug = sm(seg(tt, 1.0, 1.4))
        o.update(mouth='grin' if tt < 1.4 else ('open' if tt < 3.0 else 'smile'), mo=1.0, eyes='happy' if tt < 1.0 else 'crazy',
                 brow=None, look=(1, 0), hands=[(CX + 30, GY - 140), (CX + 220, GY - 140)] if hug > 0.5 else [None, None])
        draw_char(img, CX, GY, o)
        cactus(img, cp[0], cp[1])
        if hug > 0.5:
            hand(img, (CX + 30, GY - 140)); hand(img, (CX + 220, GY - 140))
        if 1.4 <= tt < 3.0: put_text(img, 'OUCH!!!', 640, 200, 140, (255, 90, 90), scale=1.0 + 0.06 * math.sin(tt * 40), rot=-8); shake = 10
        if tt >= 3.1: put_text(img, '...WORTH IT.', 620, 250, 100, (255, 255, 255), scale=back(seg(tt, 3.1, 3.3)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: sosisli
BUN, SAUSAGE = (230, 175, 100), (190, 80, 60)


def hotdog(img, cx, cy, sausage=True, bun=True, s=1.0):
    if bun: put_sphere(img, BUN, cx, cy + 8 * s, 220 * s, 60 * s, 0.3)
    if sausage:
        put_sphere(img, SAUSAGE, cx, cy - 6 * s, 240 * s, 38 * s, 0.6)
        d = ImageDraw.Draw(img)
        d.line([(L(cx - 80 * s + k * 20 * s), L(cy - 14 * s + (6 if k % 2 else -2) * s)) for k in range(9)], fill=(255, 220, 60), width=L(5))
    if bun: put_sphere(img, BUN, cx, cy + 22 * s, 200 * s, 30 * s, 0.3)


def gag_hotdog(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        hp = lp((850, TTOP - 30), (CX + 150, my), sm(seg(tt, 0.4, 0.9))) if tt < 2.6 else None
        s = 1.0 - 0.3 * (tt >= 1.4) - 0.3 * (tt >= 2.0)
        hr = (hp[0] - 40, hp[1] + 30) if hp and tt >= 0.4 else hd
        o.update(hands=[None, hr], mouth='chew' if 1.2 <= tt < 2.6 else 'smile', eyes='happy' if tt > 2.6 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if hp: hotdog(img, hp[0], hp[1], s=0.7 * s)
        hand(img, hr)
    else:
        sp = lp((850, TTOP - 36), (CX + 40, my), sm(seg(tt, 0.6, 1.2)))
        gone = sm(seg(tt, 1.2, 2.0))
        hotdog(img, 850, TTOP - 30, sausage=False)
        o.update(mouth='open' if 1.0 <= tt < 2.0 else ('chew' if tt < 3.0 else 'grin'), mo=1.0, eyes='crazy', brow='angry' if tt < 1.0 else None,
                 look=(1, 0), hands=[None, (sp[0] + 120, sp[1] + 10)] if 0.6 <= tt < 2.0 else [None, None])
        draw_char(img, CX, GY, o)
        if 0.3 <= tt and gone < 0.98:
            put_sphere(img, SAUSAGE, sp[0] + 100 * (1 - gone), sp[1], 240 * (1 - gone * 0.9), 38, 0.6)
            if tt < 2.0: hand(img, (sp[0] + 120, sp[1] + 10))
        if tt < 0.3: hotdog(img, 850, TTOP - 30)
        if tt >= 3.0: put_text(img, 'BUN IS FOR GUESTS.', 600, 250, 84, (255, 255, 255), scale=back(seg(tt, 3.0, 3.2)), rot=5, max_w=980)
    return shake


GAGS.update({
    'toast': dict(debut='2026-11-14', title='MAKING TOAST', name='Toast', wall=(245, 230, 205), fn=gag_toast,
                  N=[(1.0, 'ding'), (1.05, 'pop')],
                  P=[(0.0, 'sting'), (0.8, 'bang'), (0.85, 'whoosh'), (2.6, 'gulp'), (2.8, 'crunch'), (3.2, 'crunch')]),
    'yoyo': dict(debut='2026-11-14', title='PLAYING YO-YO', name='Yo-Yo', wall=(230, 220, 245), fn=gag_yoyo,
                 N=[(0.6, 'whoosh_s'), (1.4, 'whoosh_s'), (2.2, 'whoosh_s')],
                 P=[(0.0, 'sting'), (0.5, 'whoosh'), (1.2, 'whoosh'), (1.9, 'whoosh'), (2.6, 'whoosh'), (3.0, 'boing')]),
    'tissue': dict(debut='2026-11-14', title='NEED A TISSUE', name='Tissue', wall=(225, 235, 245), fn=gag_tissue,
                   N=[(0.8, 'whoosh_s'), (1.6, 'blow', 0.4)],
                   P=[(0.0, 'sting')] + [(0.5 + i * 0.3, 'whoosh_s') for i in range(11)] + [(3.9, 'ding')]),
    'mosquito': dict(debut='2026-11-14', title='MOSQUITO ATTACK', name='Mosquito', wall=(230, 235, 220), fn=gag_mosquito,
                     N=[(1.4, 'clap'), (1.6, 'ding')],
                     P=[(0.0, 'sting'), (0.8, 'smash'), (1.6, 'smash'), (2.4, 'smash'), (3.3, 'boing')]),
    'nap': dict(debut='2026-11-14', title='TAKING A NAP', name='Nap', wall=(200, 205, 235), fn=gag_nap,
                N=[(0.3, 'yawn'), (1.2, 'inhale', 1.0)],
                P=[(0.0, 'sting'), (0.8, 'burp'), (1.6, 'burp'), (2.4, 'burp'), (3.2, 'boing')]),
    'basket': dict(debut='2026-11-21', title='TRASH SHOT', name='Trash Shot', wall=(220, 230, 240), fn=gag_basket,
                   N=[(0.8, 'whoosh_s'), (1.6, 'pop')],
                   P=[(0.0, 'sting'), (0.6, 'whoosh'), (1.2, 'boing'), (1.8, 'boing'), (2.4, 'boing'), (3.0, 'boing'), (3.6, 'horn'), (3.65, 'clap')]),
    'tape': dict(debut='2026-11-21', title='PACKING A BOX', name='Tape', wall=(240, 230, 215), fn=gag_tape,
                 N=[(0.8, 'rattle', 1.0), (2.0, 'ding')],
                 P=[(0.0, 'sting'), (0.6, 'rattle', 2.6), (3.3, 'boing')]),
    'piano': dict(debut='2026-11-21', title='PLAYING PIANO', name='Piano', wall=(235, 225, 250), fn=gag_piano,
                  N=[(0.5 + i * 0.25, 'ding') for i in range(8)],
                  P=[(0.0, 'sting')] + [(0.6 + i * 0.17, 'bang') for i in range(16)] + [(3.5, 'clap')]),
    'cactus': dict(debut='2026-11-21', title='CACTUS CARE', name='Cactus', wall=(245, 235, 215), fn=gag_cactus,
                   N=[(0.8, 'fizz', 0.8), (2.0, 'ding')],
                   P=[(0.0, 'sting'), (1.0, 'whoosh_s'), (1.4, 'smash'), (1.45, 'horn'), (3.1, 'boing')]),
    'hotdog': dict(debut='2026-11-21', title='HOT DOG', name='Hot Dog', wall=(250, 230, 210), fn=gag_hotdog,
                   N=[(1.2, 'crunch'), (1.6, 'crunch'), (2.0, 'crunch')],
                   P=[(0.0, 'sting'), (1.2, 'slurp', 0.8), (2.0, 'gulp'), (2.4, 'crunch'), (3.0, 'burp')]),
})


# ================================================================ 2026-10-11 (3) yeni gag'ler (50'ye çıkış)
BOBA = (60, 40, 35)
TEA = (215, 175, 140)


def boba_cup(img, cx, cy, fill=1.0, balls=1.0):
    put(img, cyl((245, 240, 235), 100, 150, 14), cx, cy)
    if fill > 0: put(img, cyl(TEA, 92, 140 * fill, 10), cx, cy + 70 * (1 - fill))
    for k in range(int(9 * balls)):
        put_sphere(img, BOBA, cx - 30 + (k % 3) * 30, cy + 54 - (k // 3) * 22, 24, 24, 0.6)
    d = ImageDraw.Draw(img)
    d.line(box(cx + 10, cy - 75, cx + 40, cy - 170), fill=(255, 120, 170), width=L(12))


def gag_boba(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    my = mouth_y()
    cup = (CX + 170, my + 60)
    if v == 'N':
        sip = 0.6 <= tt < 2.2
        boba_cup(img, *cup, fill=1.0 - 0.3 * sm(seg(tt, 0.6, 2.2)))
        o.update(mouth='o' if sip else 'smile', eyes='happy' if tt > 2.2 else 'normal', look=(1, 0.4), hands=[None, (cup[0] - 10, cup[1] + 30)])
        draw_char(img, CX, GY, o); hand(img, (cup[0] - 10, cup[1] + 30))
    else:
        suck = sm(seg(tt, 0.4, 1.6))
        boba_cup(img, *cup, fill=1.0 - suck, balls=1.0 - suck)
        firing = 2.0 <= tt < 3.8
        o.update(mouth='o' if tt < 2.0 else ('open' if firing else 'grin'), mo=0.6, eyes='crazy', brow='angry' if tt < 2.0 else None,
                 look=(1, 0), puff=suck * (1 - sm(seg(tt, 3.2, 3.8))), hands=[None, (cup[0] - 10, cup[1] + 30)])
        info = draw_char(img, CX, GY, o); hand(img, (cup[0] - 10, cup[1] + 30))
        if firing:
            for k in range(12):
                a = (tt - 2.0) * 3 - k * 0.15
                if 0 <= a < 1: put_sphere(img, BOBA, CX + 60 + 900 * a, info['my'] - 10 + 30 * math.sin(k), 30, 30, 0.6)
            put_text(img, 'PEW PEW PEW!', 640, 200, 100, (255, 120, 170), scale=1.0 + 0.04 * math.sin(tt * 40), rot=-6, max_w=980)
            shake = 4
        if tt >= 3.9: put_text(img, 'BOBA CANNON.', 620, 240, 100, (255, 255, 255), scale=back(seg(tt, 3.9, 4.1)), rot=6, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: iskambil kulesi
def card_tower(img, levels, base_x=835, base_y=TTOP - 6, fall=0.0, seed=0):
    d = ImageDraw.Draw(img)
    rnd = random.Random(seed)
    for lv in range(levels):
        n = max(1, 4 - lv % 4) if levels <= 4 else max(1, 3 - (lv * 3) // levels)
        for k in range(n):
            x = base_x + (k - (n - 1) / 2) * 70
            y = base_y - lv * 72
            if fall > 0:
                x += rnd.uniform(-400, 400) * fall; y += (base_y - y) * fall + rnd.uniform(-40, 20) * fall
            ang = rnd.uniform(-90, 90) * fall
            for s_ in (-1, 1):
                p0 = rotv(s_ * 30, 36, ang); p1 = rotv(0, -36, ang)
                d.line(box(x + p0[0], y + p0[1], x + p1[0], y + p1[1]), fill=(250, 250, 250), width=L(8))


def gag_cards(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        card_tower(img, 1 + int(2 * sm(seg(tt, 0.4, 2.0))))
        o.update(mouth='smile', eyes='happy' if tt > 2.2 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt > 2.2: put_text(img, 'cute.', 840, 280, 60, (255, 255, 255), scale=back(seg(tt, 2.2, 2.4)))
    else:
        lv = 1 + int(6 * sm(seg(tt, 0.3, 2.4)))
        fall = sm(seg(tt, 3.0, 3.6))
        card_tower(img, lv, fall=fall, seed=3)
        sneeze = 2.6 <= tt < 3.0
        o.update(mouth='o' if sneeze else ('grin' if tt < 3.0 else 'open'), mo=1.0, eyes='sleepy' if sneeze else 'crazy',
                 brow='angry' if tt < 2.4 else None, look=(1, -0.6), sy=1.0 + 0.1 * sneeze)
        draw_char(img, CX, GY, o)
        if 2.95 <= tt < 3.5: put_text(img, 'ACHOO', 560, 330, 90, (255, 255, 255), rot=-8)
        if 1.0 <= tt < 2.6: put_text(img, f'LEVEL {lv}', 660, 160, 90, (255, 230, 60), rot=-5)
        if tt >= 3.7: put_text(img, '...AGAIN.', 640, 240, 110, (255, 255, 255), scale=back(seg(tt, 3.7, 3.9)), rot=6)
        if 3.0 <= tt < 3.3: shake = 10
    return shake


# ---------------------------------------------------------------- gag: telefon araması
def gag_phonecall(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    ring = math.sin(gt * 60) * 8 if tt < 1.0 else 0
    if v == 'N':
        hp = lp((850, TTOP - 95), (CX + 120, mouth_y() - 40), sm(seg(tt, 1.0, 1.4)))
        o.update(hands=[None, (hp[0] - 20, hp[1] + 60)] if tt >= 1.0 else [None, None], mouth='open' if tt >= 1.5 and (tt * 4) % 1 < 0.5 else 'smile', mo=0.4,
                 eyes='happy' if tt > 1.6 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        draw_phone(img, hp[0] + ring, hp[1], 70)
        if tt >= 1.0: hand(img, (hp[0] - 20, hp[1] + 60))
        if tt < 1.0: put_text(img, 'RING RING', 850, TTOP - 260, 50, (255, 255, 255))
        if tt > 1.6: put_text(img, '"hello?"', 600, 320, 60, (255, 255, 255), scale=back(seg(tt, 1.6, 1.8)), rot=-4)
    else:
        grab = tt >= 1.4
        u = seg(tt, 1.8, 2.6)
        if not grab: pp = (850 + ring, TTOP - 95)
        elif tt < 1.8: pp = lp((850, TTOP - 95), (CX + 220, GY - 360), sm(seg(tt, 1.4, 1.8)))
        else: pp = (lerp(CX + 220, 760, u), lerp(GY - 360, -150, u) + 200 * math.sin(math.pi * u))
        o.update(mouth='flat' if tt < 1.4 else 'grin', mo=1.0, eyes='crazy', brow='angry', look=(1, -0.2),
                 hands=[None, (CX + 200, GY - 330)] if 1.4 <= tt < 2.0 else [None, None], eye_s=1.0 + 0.3 * (tt < 1.4))
        draw_char(img, CX, GY, o)
        if tt < 2.6: draw_phone(img, pp[0], pp[1], 70)
        if 1.4 <= tt < 2.0: hand(img, (CX + 200, GY - 330))
        if tt < 1.4: put_text(img, 'RING RING', 850, TTOP - 260, 50, (255, 255, 255))
        if 2.0 <= tt < 3.0: put_text(img, 'NOPE!', 620, 220, 150, (255, 90, 90), scale=back(seg(tt, 2.0, 2.2)), rot=-8); shake = 6
        if tt >= 3.2: put_text(img, 'TEXT ME.', 620, 240, 120, (255, 255, 255), scale=back(seg(tt, 3.2, 3.4)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: kazı kazan
TICKET = (850, TTOP - 50)


def ticket(img, scratched, prize):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box(TICKET[0] - 130, TICKET[1] - 70, TICKET[0] + 130, TICKET[1] + 40), radius=L(12), fill=(255, 220, 90), outline=DARK, width=L(4))
    d.rounded_rectangle(box(TICKET[0] - 100, TICKET[1] - 50, TICKET[0] + 100, TICKET[1] + 20), radius=L(8), fill=(255, 255, 255) if scratched >= 1 else (170, 170, 180))
    if scratched > 0:
        d.rectangle(box(TICKET[0] - 100, TICKET[1] - 50, TICKET[0] - 100 + 200 * scratched, TICKET[1] + 20), fill=(255, 255, 255))
        if scratched > 0.6:
            f_ = font(L(54)); tw = d.textlength(prize, font=f_)
            d.text((L(TICKET[0]) - tw / 2, L(TICKET[1] - 44)), prize, font=f_, fill=(40, 150, 60))


def gag_scratch(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        sc = sm(seg(tt, 0.6, 1.8))
        ticket(img, sc, '$2')
        hr = (TICKET[0] - 100 + 200 * sc, TICKET[1] - 60 + 10 * math.sin(gt * 30)) if 0.6 <= tt < 1.8 else hand_default(1)
        o.update(hands=[None, hr], mouth='smile', eyes='happy' if tt > 2.0 else 'normal', look=(1, 0.4))
        draw_char(img, CX, GY, o); hand(img, hr)
        if tt > 2.0: put_text(img, 'nice, $2', 640, 300, 60, (255, 255, 255), scale=back(seg(tt, 2.0, 2.2)), rot=-4)
    else:
        sc = sm(seg(tt, 0.4, 1.4))
        ticket(img, sc, '$1')
        win = tt >= 1.6
        jump = 220 * abs(math.sin((tt - 1.6) * 6)) if win and tt < 3.8 else 0
        o.update(mouth='open' if win else 'grin', mo=1.0, eyes='crazy', brow='angry' if not win else None, look=(1, 0.3),
                 hands=[(CX - 190, GY - 420 - jump), (CX + 190, GY - 420 - jump)] if win else [None, None])
        draw_char(img, CX, GY - jump, o)
        if not win: put_text(img, 'scratch scratch', 640, 300, 60, (255, 255, 255), rot=-4)
        if win:
            confetti(img, 61, 1.6, tt, (CX, GY - 500))
            put_text(img, '$1!!! I\'M RICH!', 620, 200, 100, (60, 200, 90), scale=1.0 + 0.05 * math.sin(tt * 30), rot=-7, max_w=980)
            if tt < 2.0: shake = 10
    return shake


# ---------------------------------------------------------------- gag: ayakkabı bağcığı
def gag_shoelace(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    d = ImageDraw.Draw(img)
    if v == 'N':
        tie = 0.4 <= tt < 2.0
        o.update(mouth='smile', eyes='happy' if tt > 2.0 else 'normal', look=(0, 1) if tie else (1, 0),
                 hands=[(CX - 58, GY - 30), (CX + 58, GY - 30)] if tie else [None, None])
        draw_char(img, CX, GY, o)
        for s_ in (-1, 1):
            d = ImageDraw.Draw(img)
            d.arc(box(CX + s_ * 58 - 22, GY - 46, CX + s_ * 58 + 22, GY - 18), 180, 360, fill=(255, 255, 255), width=L(5))
        if tie:
            hand(img, (CX - 58, GY - 30)); hand(img, (CX + 58, GY - 30))
        if tt > 2.0: put_text(img, 'double knot.', 600, 320, 56, (255, 255, 255), scale=back(seg(tt, 2.0, 2.2)), rot=-4)
    else:
        run = tt >= 1.6
        fall = sm(seg(tt, 2.0, 2.3))
        x = CX + 120 * sm(seg(tt, 1.6, 2.0))
        o.update(mouth='grin' if not run else ('open' if tt < 3.4 else 'flat'), mo=1.0, eyes='crazy' if tt < 2.3 else 'happy', brow='angry' if tt < 1.6 else None,
                 look=(0, 1) if tt < 1.4 else (1, 0), hands=[(CX - 58, GY - 30), (CX + 58, GY - 30)] if 0.4 <= tt < 1.4 else [None, None])
        if fall > 0:
            spr = Image.new('RGBA', img.size, (0, 0, 0, 0))
            draw_char(spr, x, GY, o)
            img.alpha_composite(spr.rotate(-80 * fall, center=(L(x + 120), L(GY)), resample=Image.BICUBIC))
        else:
            draw_char(img, x, GY, o)
        d = ImageDraw.Draw(img)
        d.line(box(x - 58, GY - 24, x + 58, GY - 24), fill=(255, 255, 255), width=L(6))
        if 0.4 <= tt < 1.4: hand(img, (CX - 58, GY - 30)); hand(img, (CX + 58, GY - 30))
        if 1.6 <= tt < 2.1: put_text(img, 'GO!', 640, 240, 130, (255, 255, 255), rot=-8)
        if 2.2 <= tt < 2.5: shake = 18
        if tt >= 2.8: put_text(img, 'SECURITY KNOT.', 620, 220, 100, (255, 230, 60), scale=back(seg(tt, 2.8, 3.0)), rot=6, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: şişe çevirme
def water_bottle(img, cx, cy, ang, s=1.0):
    spr = Image.new('RGBA', (L(70 * s), L(170 * s)), (0, 0, 0, 0))
    spr.alpha_composite(cyl((180, 220, 250), 70 * s, 140 * s, 18), (0, L(30 * s)))
    spr.alpha_composite(cyl((90, 140, 230), 36 * s, 34 * s, 6), (L(17 * s), 0))
    put_rot(img, spr, cx, cy, ang)


def gag_bottleflip(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    land = (850, TTOP - 85)
    if v == 'N':
        u = seg(tt, 0.6, 1.4)
        if tt < 0.6: bx, by, ang = CX + 220, GY - 300, 0
        elif u < 1: bx, by, ang = lerp(CX + 220, land[0], u), lerp(GY - 300, land[1], u) - 260 * math.sin(math.pi * u), 360 * u
        else: bx, by, ang = land[0] + 30, TTOP - 40, 90 + 20 * (1 - sm(seg(tt, 1.4, 1.6)))
        o.update(hands=[None, (CX + 220, GY - 300) if tt < 0.7 else None], mouth='smile' if tt < 1.4 else 'flat', eyes='normal', look=(1, -0.3))
        draw_char(img, CX, GY, o)
        water_bottle(img, bx, by, ang)
        if tt > 1.6: put_text(img, 'oh well.', 620, 320, 60, (255, 255, 255), scale=back(seg(tt, 1.6, 1.8)), rot=-4)
    else:
        flips = [(0.5, 1.3, land), (1.5, 2.3, (CX, head_top() - 70)), (2.5, 3.3, land)]
        o.update(mouth='grin', mo=1.0, eyes='crazy', brow='angry' if tt < 1.3 else None, look=(1, -0.5))
        draw_char(img, CX, GY, o)
        bx, by, ang = CX + 220, GY - 300, 0
        for a, b, tgt in flips:
            if a <= tt < b:
                u = seg(tt, a, b); src = (CX + 220, GY - 300) if a < 1.5 else (land if a > 2 else (CX + 220, GY - 300))
                bx, by, ang = lerp(src[0], tgt[0], u), lerp(src[1], tgt[1], u) - 300 * math.sin(math.pi * u), 720 * u
            elif tt >= b:
                bx, by, ang = tgt[0], tgt[1], 0
        if tt >= 3.3:
            water_bottle(img, land[0], land[1], 0); water_bottle(img, CX, head_top() - 70, 0); water_bottle(img, land[0] + 90, land[1] - 160, 0)
        else:
            if tt >= 2.3: water_bottle(img, CX, head_top() - 70, 0)
            if tt >= 1.3 and tt < 2.5: water_bottle(img, land[0], land[1], 0)
            water_bottle(img, bx, by, ang)
        hits = [b for a, b, _ in flips if b <= tt < b + 0.4]
        if hits: put_text(img, 'CLACK!', 640, 220, 100, (255, 255, 255), rot=-6)
        if tt >= 3.5: put_text(img, '3 FOR 3.', 620, 250, 120, (255, 230, 60), scale=back(seg(tt, 3.5, 3.7)), rot=6)
    return shake


GAGS.update({
    'boba': dict(debut='2026-11-28', title='BUBBLE TEA', name='Bubble Tea', wall=(245, 225, 235), fn=gag_boba,
                 N=[(0.6, 'slurp', 1.6), (2.2, 'ahh')],
                 P=[(0.0, 'sting'), (0.4, 'slurp', 1.2), (2.0, 'pop'), (2.3, 'pop'), (2.6, 'pop'), (2.9, 'pop'), (3.2, 'pop'), (3.9, 'boing')]),
    'cards': dict(debut='2026-11-28', title='HOUSE OF CARDS', name='Cards', wall=(215, 235, 225), fn=gag_cards,
                  N=[(0.6, 'click'), (1.3, 'click'), (2.2, 'ding')],
                  P=[(0.0, 'sting')] + [(0.4 + i * 0.35, 'click') for i in range(6)] + [(2.6, 'inhale', 0.4), (2.95, 'blow', 0.3), (3.0, 'smash')]),
    'phonecall': dict(debut='2026-11-28', title='PHONE CALL', name='Phone Call', wall=(225, 230, 245), fn=gag_phonecall,
                      N=[(0.0, 'ring', 1.0), (1.2, 'click')],
                      P=[(0.0, 'ring', 1.4), (1.4, 'sting'), (1.8, 'whoosh'), (2.6, 'smash'), (3.2, 'ding')]),
    'scratch': dict(debut='2026-11-28', title='SCRATCH CARD', name='Scratch Card', wall=(245, 240, 210), fn=gag_scratch,
                    N=[(0.6, 'rattle', 1.2), (2.0, 'ding')],
                    P=[(0.0, 'sting'), (0.4, 'rattle', 1.0), (1.6, 'horn'), (1.65, 'clap'), (2.0, 'clap'), (2.4, 'clap')]),
    'shoelace': dict(debut='2026-11-28', title='TYING SHOES', name='Shoelaces', wall=(230, 230, 220), fn=gag_shoelace,
                     N=[(0.6, 'rattle', 1.2), (2.0, 'ding')],
                     P=[(0.0, 'sting'), (0.4, 'rattle', 1.0), (1.6, 'whoosh'), (2.2, 'bang'), (2.8, 'boing')]),
    'bottleflip': dict(debut='2026-11-28', title='BOTTLE FLIP', name='Bottle Flip', wall=(220, 235, 245), fn=gag_bottleflip,
                       N=[(0.6, 'whoosh_s'), (1.4, 'bonk')],
                       P=[(0.0, 'sting'), (0.5, 'whoosh_s'), (1.3, 'click'), (1.5, 'whoosh_s'), (2.3, 'click'), (2.5, 'whoosh_s'), (3.3, 'click'), (3.5, 'horn')]),
})


# ================================================================ 2026-10-12 Cadılar Bayramı (Ekim)
CANDY = [(255, 90, 90), (255, 200, 60), (120, 200, 255), (180, 120, 255), (120, 220, 120)]
CBOWL = (840, TTOP - 30)


def candy_bowl(img, cx, cy, n=12, s=1.0):
    put_sphere(img, (255, 140, 30), cx, cy, 230 * s, 110 * s, 0.4)
    d = ImageDraw.Draw(img)
    for dx, w in ((-40, 22), (40, 22)): d.polygon([(L(cx + dx * s - w * s), L(cy - 20 * s)), (L(cx + dx * s), L(cy - 2 * s)), (L(cx + dx * s + w * s), L(cy - 20 * s))], fill=(40, 25, 20))
    d.arc(box(cx - 50 * s, cy - 6 * s, cx + 50 * s, cy + 34 * s), 20, 160, fill=(40, 25, 20), width=L(6 * s))
    for k in range(n):
        r_ = random.Random(k)
        put_rot(img, sphere(r_.choice(CANDY), 44 * s, 26 * s, 0.6), cx + r_.uniform(-80, 80) * s, cy - 50 * s + r_.uniform(-14, 10) * s, r_.uniform(-40, 40))


def gag_candybowl(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hd = hand_default(1); my = mouth_y()
    if v == 'N':
        took = tt >= 0.8
        candy_bowl(img, *CBOWL, n=11 if took else 12)
        hr = lp(hd, (CBOWL[0], CBOWL[1] - 70), sm(seg(tt, 0.3, 0.8))) if tt < 0.8 else lp((CBOWL[0], CBOWL[1] - 70), (CX + 110, my), sm(seg(tt, 0.8, 1.2)))
        o.update(hands=[None, hr], mouth='chew' if 1.2 <= tt < 2.4 else 'smile', eyes='happy' if tt > 2.4 else 'normal', look=(1, 0.2))
        draw_char(img, CX, GY, o)
        if took and tt < 1.3: put_rot(img, sphere(CANDY[0], 44, 26, 0.6), hr[0], hr[1] - 30, 20)
        hand(img, hr)
        if tt > 2.4: put_text(img, 'just one.', 620, 320, 60, (255, 255, 255), scale=back(seg(tt, 2.4, 2.6)), rot=-4)
    else:
        bp = lp(CBOWL, (CX + 30, my - 230), sm(seg(tt, 0.4, 1.0)))
        tip = sm(seg(tt, 1.0, 1.4))
        o.update(mouth='open' if 1.2 <= tt < 2.8 else ('chew' if tt < 3.6 else 'grin'), mo=1.0, eyes='crazy', brow='angry', look=(0, -0.8) if tt > 1.0 else (1, 0),
                 puff=sm(seg(tt, 2.2, 2.8)) * (1 - sm(seg(tt, 3.6, 4.2))), hands=[(bp[0] - 130, bp[1] + 20), (bp[0] + 130, bp[1] + 20)] if tt >= 0.4 else [None, None])
        draw_char(img, CX, GY, o)
        particles(img, 111, 1.3, tt, 50, (bp[0], bp[1] + 40), (-90, 90), (100, 300), 1400, CANDY, (20, 34), life=0.6, emit=1.4)
        if tt < 3.0:
            spr = Image.new('RGBA', img.size, (0, 0, 0, 0)); candy_bowl(spr, bp[0], bp[1], n=int(12 * (1 - sm(seg(tt, 1.3, 2.7)))))
            img.alpha_composite(spr.rotate(-160 * tip, center=(L(bp[0]), L(bp[1])), resample=Image.BICUBIC))
        else:
            put_sphere(img, (255, 140, 30), CX, head_top() + 10, 250, 120, 0.4)   # boş kova şapka oldu
        if tt >= 0.4 and tt < 3.0:
            hand(img, (bp[0] - 130, bp[1] + 20)); hand(img, (bp[0] + 130, bp[1] + 20))
        if 1.3 <= tt < 2.8: put_text(img, 'TRICK OR TREAT!', 600, 200, 96, (255, 140, 30), scale=1.0 + 0.04 * math.sin(tt * 30), rot=-6, max_w=980)
        if tt >= 3.6: put_text(img, 'ALL TREATS.', 620, 250, 110, (255, 255, 255), scale=back(seg(tt, 3.6, 3.8)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: kostüm
def ghost_sheet(img, cx, gy, k, gt):
    d = ImageDraw.Draw(img)
    top = gy - 26 - 2 * R - 30
    h = (2 * R + 70) * k
    pts = [(cx - R - 30, top + h)] + [(cx - R - 30 + i * (2 * R + 60) / 6, top + h + (18 if i % 2 else -6) + 6 * math.sin(gt * 6 + i)) for i in range(7)]
    d.chord(box(cx - R - 30, top, cx + R + 30, top + 2 * R + 40), 180, 360, fill=(248, 248, 255), outline=DARK, width=L(5))
    if k > 0.2:
        d.polygon([(L(cx - R - 30), L(top + R + 20))] + [(L(x), L(y)) for x, y in pts[1:]] + [(L(cx + R + 30), L(top + R + 20))], fill=(248, 248, 255))
    for s_ in (-1, 1): d.ellipse(box(cx + s_ * 50 - 26, top + 110, cx + s_ * 50 + 26, top + 170), fill=(20, 20, 30))


def gag_costume(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        on = sm(seg(tt, 0.5, 1.1))
        o.update(mouth='smile', eyes='happy' if tt > 1.3 else 'normal', look=(1, -0.4))
        info = draw_char(img, CX, GY, o)
        d = ImageDraw.Draw(img)
        hy = lerp(head_top() - 300, head_top() + 8, on)                      # küçük cadı şapkası
        d.polygon([(L(CX - 90), L(hy)), (L(CX + 90), L(hy)), (L(CX + 20), L(hy - 170))], fill=(60, 30, 90), outline=DARK)
        d.rounded_rectangle(box(CX - 130, hy - 10, CX + 130, hy + 14), radius=L(10), fill=(60, 30, 90), outline=DARK, width=L(4))
        if tt > 1.4: put_text(img, 'cute witch.', 620, 320, 60, (200, 160, 255), scale=back(seg(tt, 1.4, 1.6)), rot=-4)
    else:
        k = sm(seg(tt, 0.4, 1.2))
        boo = 1.6 <= tt < 2.4
        scared = tt >= 2.4
        jump = 200 * math.sin(math.pi * clamp((tt - 2.4) / 0.5)) if 2.4 <= tt < 2.9 else 0
        o.update(mouth='open', mo=1.0, eyes='crazy', look=(-1, 0) if scared else (1, 0))
        draw_char(img, CX, GY - jump, o)
        if k > 0: ghost_sheet(img, CX, GY - jump, k, gt)
        if boo: put_text(img, 'BOO!', 640, 230, 170, (255, 255, 255), scale=back(seg(tt, 1.6, 1.75)), rot=-8); shake = 14
        if scared: put_text(img, '...SCARED MYSELF.', 600, 260, 84, (255, 140, 30), scale=back(seg(tt, 2.5, 2.7)), rot=5, max_w=980)
    return shake


GAGS.update({
    'candybowl': dict(title='TRICK OR TREAT', name='Candy Bowl', wall=(90, 70, 120), fn=gag_candybowl, months=(10,),
                      N=[(0.8, 'rattle', 0.3), (1.3, 'crunch'), (1.8, 'crunch')],
                      P=[(0.0, 'sting'), (1.2, 'rattle', 1.6), (2.8, 'gulp'), (3.2, 'crunch'), (3.6, 'burp')]),
    'costume': dict(title='HALLOWEEN COSTUME', name='Costume', wall=(80, 70, 110), fn=gag_costume, months=(10,),
                    N=[(0.5, 'whoosh_s'), (1.1, 'pop'), (1.4, 'ding')],
                    P=[(0.0, 'sting'), (0.4, 'whoosh'), (1.6, 'bang'), (1.65, 'horn'), (2.4, 'boing')]),
})


# ================================================================ 2026-10-12 (2) yeni gag'ler (62'ye çıkış)
MW = (850, TTOP - 75)


def microwave(img, secs, door=0.0, food=True):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box(MW[0] - 150, MW[1] - 80, MW[0] + 150, MW[1] + 70), radius=L(14), fill=(225, 225, 230), outline=DARK, width=L(4))
    d.rounded_rectangle(box(MW[0] - 130, MW[1] - 60, MW[0] + 60, MW[1] + 50), radius=L(8), fill=(40, 40, 50) if door < 0.5 else (90, 80, 70))
    if food: put_sphere(img, (240, 170, 80), MW[0] - 35, MW[1] + 20, 90, 40, 0.4)
    d = ImageDraw.Draw(img)
    d.rectangle(box(MW[0] + 75, MW[1] - 60, MW[0] + 140, MW[1] - 25), fill=(20, 30, 20))
    f_ = font(L(26)); txt = f'0:{max(0, int(secs)):02d}'; tw = d.textlength(txt, font=f_)
    d.text((L(MW[0] + 107) - tw / 2, L(MW[1] - 58)), txt, font=f_, fill=(90, 255, 120))


def gag_microwave(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        secs = 30 - 10 * tt if tt < 2.6 else 0
        microwave(img, secs)
        o.update(mouth='smile', eyes='happy' if tt > 2.6 else 'sleepy', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt > 2.6: put_text(img, 'beep beep', MW[0], MW[1] - 170, 54, (255, 255, 255), scale=back(seg(tt, 2.6, 2.8)))
    else:
        secs = 10 - 2.9 * tt if tt < 3.1 else 1
        opened = tt >= 3.1
        lean = 140 * sm(seg(tt, 0.3, 1.0))
        microwave(img, secs, door=1.0 if opened else 0.0)
        o.update(mouth='flat' if not opened else 'grin', mo=1.0, eyes='crazy', brow='angry', look=(1, 0),
                 eye_s=1.0 + 0.2 * sm(seg(tt, 1.5, 3.0)), hands=[None, (MW[0] - 160, MW[1] + 10)] if opened else [None, None])
        draw_char(img, CX + lean, GY, o)
        if opened: hand(img, (MW[0] - 160, MW[1] + 10))
        if 1.0 <= tt < 3.1: put_text(img, 'STARING CONTEST', 620, 220, 84, (255, 255, 255), rot=-5, max_w=980)
        if opened: put_text(img, '0:01. BEAT IT.', 620, 230, 110, (90, 255, 120), scale=back(seg(tt, 3.1, 3.3)), rot=6, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: kapı zili
def door_frame(img, ding=False):
    d = ImageDraw.Draw(img)
    d.rectangle(box(860, 250, 1040, GY + 10), fill=(140, 90, 55), outline=DARK, width=L(4))
    d.ellipse(box(880, 520, 900, 540), fill=(240, 200, 60))
    if ding: put_text(img, 'DING DONG', 850, 200, 54, (255, 230, 60), rot=-4)


def gag_doorbell(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        door_frame(img, ding=tt < 0.9)
        x = lerp(CX, 760, sm(seg(tt, 0.9, 1.8)))
        o.update(mouth='smile', eyes='happy' if tt > 1.8 else 'normal', look=(1, 0))
        draw_char(img, x, GY, o)
        if tt > 2.0: put_text(img, '"hi! thanks!"', 600, 300, 60, (255, 255, 255), scale=back(seg(tt, 2.0, 2.2)), rot=-4)
    else:
        door_frame(img, ding=(tt < 3.6 and (tt * 2) % 1 < 0.5))
        hide = sm(seg(tt, 0.4, 1.0))
        o.update(mouth='flat', eyes='crazy', look=(1, 0), sy=1.0 - 0.45 * hide, sx=1.0 + 0.2 * hide)
        draw_char(img, lerp(CX, 760, hide), GY, o)
        dk = Image.new('RGBA', img.size, (10, 10, 25, int(150 * sm(seg(tt, 1.0, 1.3))))); img.alpha_composite(dk)
        if 1.2 <= tt: put_text(img, "NOBODY'S HOME.", 560, 220, 100, (255, 255, 255), scale=back(seg(tt, 1.2, 1.4)), rot=-6, max_w=980)
        if tt >= 3.0: put_text(img, '(whispering)', 560, 320, 60, (200, 200, 220), scale=back(seg(tt, 3.0, 3.2)), rot=4)
    return shake


# ---------------------------------------------------------------- gag: buzdolabı
FRIDGE = (900, GY - 230)


def fridge(img, open_):
    d = ImageDraw.Draw(img, 'RGBA')
    d.rounded_rectangle(box(FRIDGE[0] - 120, 300, FRIDGE[0] + 120, GY + 10), radius=L(16), fill=(235, 238, 245), outline=DARK, width=L(4))
    if open_ > 0.05:
        d.rectangle(box(FRIDGE[0] - 110, 310, FRIDGE[0] + 110, GY), fill=(255, 250, 220, int(255 * open_)))
        for y in (420, 540, 660): d.line(box(FRIDGE[0] - 110, y, FRIDGE[0] + 110, y), fill=(200, 200, 210), width=L(4))
        put_sphere(img, (250, 250, 250), FRIDGE[0] - 50, 400, 50, 80, 0.5)
        d = ImageDraw.Draw(img, 'RGBA')
        d.polygon([(L(FRIDGE[0] - 120), L(300)), (L(FRIDGE[0] - 120 - 140 * open_), L(330)), (L(FRIDGE[0] - 120 - 140 * open_), L(GY - 20)), (L(FRIDGE[0] - 120), L(GY + 10))], fill=(220, 224, 232), outline=DARK)
    else:
        d.rectangle(box(FRIDGE[0] - 100, 460, FRIDGE[0] - 88, 560), fill=(150, 150, 160))


def gag_fridge(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        op = sm(seg(tt, 0.4, 0.8)) * (1 - sm(seg(tt, 1.8, 2.2)))
        fridge(img, op)
        o.update(mouth='smile', eyes='happy' if tt > 2.2 else 'normal', look=(1, 0), hands=[None, (CX + 220, GY - 150)] if 1.2 <= tt < 2.6 else [None, None])
        draw_char(img, CX + 120, GY, o)
        if 1.2 <= tt < 2.6:
            put_sphere(img, (250, 250, 250), CX + 260, GY - 200, 50, 80, 0.5); hand(img, (CX + 220, GY - 150))
    else:
        cycles = [(0.3, 1.1), (1.5, 2.3), (2.7, 3.5)]
        op = max(sm(seg(tt, a, a + 0.25)) * (1 - sm(seg(tt, b - 0.25, b))) for a, b in cycles)
        fridge(img, op)
        k = sum(1 for a, _ in cycles if tt >= a)
        o.update(mouth='flat', eyes='crazy' if k < 3 else 'sleepy', look=(1, 0), brow='angry' if k >= 2 else None)
        draw_char(img, CX + 120, GY, o)
        if k: put_text(img, f'CHECK #{k}', 640, 210, 100, (255, 255, 255), rot=-6)
        if tt >= 3.6: put_text(img, 'STILL NOTHING.', 600, 300, 96, (255, 230, 60), scale=back(seg(tt, 3.6, 3.8)), rot=6, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: çamaşır
SHIRTS = [(230, 80, 80), (80, 150, 230), (250, 210, 60), (120, 200, 120), (200, 120, 220), (250, 150, 60)]


def shirt(img, cx, cy, col, ang=0.0, s=1.0):
    spr = Image.new('RGBA', (L(120 * s), L(100 * s)), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    d.polygon([(L(30 * s), 0), (L(90 * s), 0), (L(120 * s), L(30 * s)), (L(100 * s), L(45 * s)), (L(95 * s), L(100 * s)),
               (L(25 * s), L(100 * s)), (L(20 * s), L(45 * s)), (0, L(30 * s))], fill=col, outline=DARK)
    put_rot(img, spr, cx, cy, ang)


def gag_laundry(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        folded = int(4 * sm(seg(tt, 0.4, 2.4)))
        for k in range(folded): put_sphere(img, SHIRTS[k], 840, TTOP - 20 - k * 22, 140, 26, 0.3)
        o.update(mouth='smile', eyes='happy' if tt > 2.4 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        if tt > 2.5: put_text(img, 'neat.', 840, 330, 60, (255, 255, 255), scale=back(seg(tt, 2.5, 2.7)))
    else:
        n = int(6 * sm(seg(tt, 1.6, 3.2)))
        o.update(mouth='grin', mo=1.0, eyes='crazy', brow='angry' if tt < 1.6 else None, look=(0, -0.6), sx=1.0 + 0.05 * n, sy=1.0 + 0.03 * n,
                 color=SHIRTS[(n - 1) % 6] if n else None)
        if not n: o.pop('color')
        draw_char(img, CX, GY, o)
        for k in range(6):
            if k >= n and tt >= 0.4:
                a = (tt - 0.4) * 3 + k
                shirt(img, 560 + 300 * math.cos(a), 260 + 120 * math.sin(a * 1.3), SHIRTS[k], a * 60, 0.9)
        if 0.4 <= tt < 1.6: put_text(img, 'THROW!', 640, 180, 110, (255, 255, 255), rot=-6)
        if tt >= 3.4: put_text(img, f'WEARING ALL {6}.', 620, 240, 100, (255, 230, 60), scale=back(seg(tt, 3.4, 3.6)), rot=6, max_w=980)
    return shake


# ---------------------------------------------------------------- gag: satranç
def chessboard(img, cx, cy, ang=0.0, lift=0.0, pieces=True):
    spr = Image.new('RGBA', (L(240), L(240)), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    for i in range(6):
        for j in range(6):
            d.rectangle([L(i * 40), L(j * 40), L(i * 40 + 39), L(j * 40 + 39)], fill=(240, 220, 180) if (i + j) % 2 else (120, 80, 50))
    spr = spr.resize((L(240), L(90)))
    put_rot(img, spr, cx, cy - lift, ang)
    if pieces and ang == 0:
        for k in range(5):
            put_sphere(img, (30, 30, 35) if k % 2 else (250, 250, 250), cx - 90 + k * 45, cy - 30 - lift, 26, 40, 0.6)


def gag_chess(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    B = (840, TTOP - 20)
    if v == 'N':
        chessboard(img, *B)
        o.update(mouth='flat' if tt < 1.6 else 'smile', eyes='normal' if tt < 1.6 else 'happy', look=(1, 0.3),
                 hands=[None, (B[0] - 40, B[1] - 60)] if 0.8 <= tt < 1.4 else [None, None])
        draw_char(img, CX, GY, o)
        if 0.8 <= tt < 1.4: hand(img, (B[0] - 40, B[1] - 60))
        if tt > 1.6: put_text(img, 'good move.', 640, 320, 58, (255, 255, 255), scale=back(seg(tt, 1.6, 1.8)), rot=-4)
    else:
        flip = sm(seg(tt, 1.2, 1.6))
        if tt < 1.2: chessboard(img, *B)
        else:
            chessboard(img, B[0] + 120 * flip, B[1], ang=200 * flip, lift=260 * math.sin(math.pi * flip), pieces=False)
            particles(img, 121, 1.2, tt, 12, (B[0], B[1] - 40), (-300, 400), (-900, -300), 1600, [(30, 30, 35), (250, 250, 250)], (24, 40), life=1.4)
        o.update(mouth='flat' if tt < 1.2 else 'grin', mo=1.0, eyes='crazy', brow='angry', look=(1, 0.3),
                 hands=[None, (B[0] - 130, B[1] - 20)] if 1.0 <= tt < 1.6 else [None, None])
        draw_char(img, CX, GY, o)
        if 1.0 <= tt < 1.6: hand(img, (B[0] - 130, B[1] - 20))
        if 1.2 <= tt < 1.5: shake = 14
        if tt >= 1.8: put_text(img, 'CHECKMATE.', 620, 230, 120, (255, 255, 255), scale=back(seg(tt, 1.8, 2.0)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: karaoke
def mic(img, cx, cy):
    d = ImageDraw.Draw(img)
    d.line(box(cx, cy, cx + 10, cy + 90), fill=(40, 40, 50), width=L(14))
    put_sphere(img, (170, 170, 180), cx - 4, cy - 10, 60, 60, 0.7)


def gag_karaoke(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    hp = (CX + 150, mouth_y() + 30)
    if v == 'N':
        o.update(mouth='o' if (tt * 2) % 1 < 0.5 else 'smile', mo=0.4, eyes='happy', look=(1, 0), hands=[None, hp])
        draw_char(img, CX, GY, o); mic(img, hp[0] + 20, hp[1] - 60); hand(img, hp)
        for k in range(3):
            a = ((tt + k * 0.4) % 1.2) / 1.2
            put_text(img, 'la', hp[0] + 120 + 80 * a, hp[1] - 120 - 160 * a, 44, (200, 220, 255))
    else:
        loud = sm(seg(tt, 1.0, 1.5))
        o.update(mouth='open', mo=0.6 + 0.4 * loud, eyes='happy' if tt < 1.0 else 'crazy', look=(0, -0.4), hands=[None, hp],
                 sy=1.0 + 0.08 * loud * math.sin(gt * 40))
        draw_char(img, CX, GY, o); mic(img, hp[0] + 20, hp[1] - 60); hand(img, hp)
        if tt >= 1.0:
            d = ImageDraw.Draw(img, 'RGBA')
            for k in range(4):
                r_ = 80 + ((tt * 500 + k * 120) % 480)
                d.arc(box(hp[0] - r_, hp[1] - 60 - r_, hp[0] + r_, hp[1] - 60 + r_), -60, 60, fill=(255, 255, 255, 160), width=L(6))
            put_text(img, 'AAAAAAH!', 640, 200, 130, (255, 120, 170), scale=1.0 + 0.05 * math.sin(tt * 40), rot=-6)
            shake = 8 * loud
        if tt >= 2.6:
            d = ImageDraw.Draw(img)
            for a in (0, 50, 110, 160): ex, ey = rotv(0, -60, a); d.line(box(810, 200, 810 + ex, 200 + ey), fill=(255, 255, 255), width=L(4))
        if tt >= 3.6: put_text(img, 'HIGH NOTE.', 620, 330, 96, (255, 255, 255), scale=back(seg(tt, 3.6, 3.8)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: kaykay
def board(img, cx, cy, ang=0.0):
    spr = Image.new('RGBA', (L(240), L(70)), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    d.rounded_rectangle([0, 0, L(239), L(26)], radius=L(13), fill=(230, 90, 60), outline=DARK, width=L(3))
    for x in (40, 200): d.ellipse([L(x - 16), L(32), L(x + 16), L(64)], fill=(250, 220, 80), outline=DARK)
    put_rot(img, spr, cx, cy, ang)


def gag_skate(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        x = lerp(CX - 60, CX + 380, sm(seg(tt, 0.3, 2.6)))
        o.update(mouth='smile', eyes='happy', look=(1, 0))
        board(img, x, GY + 10)
        draw_char(img, x, GY - 40, o)
    else:
        u = seg(tt, 0.6, 1.6)
        x = lerp(CX, CX + 300, u) if tt < 1.6 else CX + 300
        jump = 360 * math.sin(math.pi * u) if 0.6 <= tt < 1.6 else 0
        spin = 360 * u if 0.6 <= tt < 1.6 else 0
        landed = tt >= 1.6
        if not landed:
            board(img, x, GY + 10 - jump * 0.7, spin * 2)
            spr = Image.new('RGBA', img.size, (0, 0, 0, 0))
            o.update(mouth='grin', mo=1.0, eyes='crazy', brow='angry', look=(1, 0))
            draw_char(spr, x, GY - 40 - jump, o)
            img.alpha_composite(spr.rotate(-spin, center=(L(x), L(GY - 190 - jump)), resample=Image.BICUBIC))
        else:
            board(img, x + 120, GY + 10, 15)
            o.update(mouth='o', eyes='happy', look=(0, 0), sy=1.0)
            spr = Image.new('RGBA', img.size, (0, 0, 0, 0)); draw_char(spr, x, GY, o)
            img.alpha_composite(spr.rotate(180, center=(L(x), L(GY - 150)), resample=Image.BICUBIC))
            if tt < 1.9: shake = 16
            put_text(img, 'NAILED IT.', 620, 220, 120, (255, 255, 255), scale=back(seg(tt, 1.8, 2.0)), rot=6)
        if 0.6 <= tt < 1.6: put_text(img, 'KICKFLIP!', 640, 180, 110, (230, 90, 60), rot=-6)
    return shake


# ---------------------------------------------------------------- gag: mum
def candle(img, x, y, flame=True, s=1.0, gt=0.0):
    put(img, cyl((250, 240, 225), 34 * s, 90 * s, 6), x, y)
    if flame:
        put_sphere(img, (255, 200, 60), x + 2 * math.sin(gt * 20 + x), y - 60 * s, 18 * s, 34 * s, 0.2)
        put_sphere(img, (255, 250, 200), x, y - 56 * s, 8 * s, 16 * s, 0.1)


def gag_candle(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        candle(img, 840, TTOP - 40, flame=tt >= 0.8, gt=gt)
        o.update(mouth='smile', eyes='happy' if tt > 1.0 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o)
        if tt > 1.2: put_text(img, 'relaxing...', 620, 320, 58, (255, 220, 150), scale=back(seg(tt, 1.2, 1.4)), rot=-4)
    else:
        n = int(30 * sm(seg(tt, 0.4, 2.6)))
        for k in range(n):
            r_ = random.Random(k)
            x = r_.uniform(80, 1040); y = r_.choice([TTOP - 40, GY + 6, 600 + r_.uniform(0, 160)]) if x > 640 else GY + 6 - r_.uniform(0, 40)
            candle(img, x, y, s=r_.uniform(0.6, 1.0), gt=gt)
        glow = Image.new('RGBA', img.size, (255, 140, 40, int(70 * sm(seg(tt, 1.0, 2.6))))); img.alpha_composite(glow)
        sweat = tt >= 2.6
        o.update(mouth='grin' if not sweat else 'open', mo=0.6, eyes='happy' if tt < 2.6 else 'crazy', look=(0, 0), color=lerpc(CHAR['color'], (255, 90, 60), 0.3 * sm(seg(tt, 2.0, 3.0))))
        info = draw_char(img, CX, GY, o)
        if sweat:
            for k in range(3):
                dy = ((tt - 2.6 + k * 0.3) % 0.9) * 120
                put_sphere(img, (150, 200, 255), CX - 90 + k * 90, info['cy'] - 80 + dy, 18, 26, 0.6)
        if tt >= 2.8: put_text(img, 'COZY.', 620, 230, 140, (255, 220, 150), scale=back(seg(tt, 2.8, 3.0)), rot=6)
    return shake


# ---------------------------------------------------------------- gag: dart
BOARD = (840, 320)


def dartboard(img, hits):
    for r_, c in ((110, (30, 30, 35)), (85, (240, 230, 200)), (60, (200, 50, 50)), (35, (240, 230, 200)), (14, (200, 50, 50))):
        put_sphere(img, c, BOARD[0], BOARD[1], 2 * r_, 2 * r_, 0.1)
    d = ImageDraw.Draw(img)
    for x, y in hits:
        d.line(box(x, y, x + 36, y + 14), fill=(60, 60, 70), width=L(6)); d.polygon([(L(x + 36), L(y + 14)), (L(x + 52), L(y + 4)), (L(x + 50), L(y + 24))], fill=(255, 90, 90))


def gag_darts(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        hit = tt >= 1.2
        dartboard(img, [(BOARD[0] - 40, BOARD[1] - 30)] if hit else [])
        o.update(mouth='smile', eyes='happy' if hit else 'normal', look=(1, -0.6), hands=[None, (CX + 200, GY - 330)] if tt < 1.0 else [None, None])
        draw_char(img, CX, GY, o)
        if tt < 1.0: hand(img, (CX + 200, GY - 330))
        if hit: put_text(img, 'not bad.', 640, 360, 58, (255, 255, 255), scale=back(seg(tt, 1.2, 1.4)), rot=-4)
    else:
        throws = [0.8, 1.3, 1.8, 2.3, 2.8]
        spots = [(150, 140), (620, 520), (1000, 600), (520, 120), (BOARD[0] - 26, BOARD[1] - 8)]
        hits = [s for th, s in zip(throws, spots) if tt >= th]
        dartboard(img, hits)
        d = ImageDraw.Draw(img)
        o.update(mouth='grin', mo=1.0, eyes='happy', look=(1, -0.6), hands=[None, (CX + 200, GY - 330)])
        info = draw_char(img, CX, GY, o)
        d = ImageDraw.Draw(img)
        d.rectangle(box(CX - 130, info['cy'] - 70, CX + 130, info['cy'] - 10), fill=(30, 30, 40))      # göz bandı
        hand(img, (CX + 200, GY - 330))
        if any(th <= tt < th + 0.2 for th in throws[:4]): put_text(img, 'MISS', 640, 200, 90, (255, 255, 255), rot=-6)
        if tt >= 2.8:
            put_text(img, 'BULLSEYE. PRO.', 600, 220, 100, (255, 230, 60), scale=back(seg(tt, 2.8, 3.0)), rot=6, max_w=980)
            confetti(img, 131, 2.8, tt, BOARD)
    return shake


# ---------------------------------------------------------------- gag: bulaşık
def plate(img, x, y, s=1.0, dirty=True):
    put_sphere(img, (245, 245, 250), x, y, 120 * s, 34 * s, 0.6)
    if dirty: put_sphere(img, (200, 120, 60), x + 10 * s, y - 4 * s, 40 * s, 12 * s, 0.2)


def gag_dishes(img, v, t, gt):
    tt = max(t, 0.0); shake = 0.0; o = dict(t=gt)
    if v == 'N':
        clean = int(3 * sm(seg(tt, 0.4, 2.4)))
        for k in range(3): plate(img, 840, TTOP - 10 - k * 18, dirty=k >= clean)
        o.update(mouth='smile', eyes='happy' if tt > 2.4 else 'normal', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        particles(img, 141, 0.4, tt, 20, (840, TTOP - 60), (-60, 60), (-200, -60), 300, [(220, 240, 255)], (14, 24), life=0.8, emit=2.0)
    else:
        trash_bin(img)
        k = int(6 * sm(seg(tt, 0.4, 2.8)))
        for i in range(6):
            if i >= k: plate(img, 760, TTOP - 10 - i * 18)
            else:
                a = clamp((tt - 0.4 - i * 0.4) / 0.4)
                if a < 1: plate(img, lerp(760, BIN[0], a), lerp(TTOP - 60, BIN[1] - 90, a) - 120 * math.sin(math.pi * a), 0.9)
        o.update(mouth='grin', mo=1.0, eyes='crazy', brow='angry', look=(1, 0.3))
        draw_char(img, CX, GY, o)
        if 0.4 <= tt < 2.8 and (tt * 2.5) % 1 < 0.3: put_text(img, 'CRASH', BIN[0], BIN[1] - 220, 60, (255, 255, 255))
        if tt >= 3.0: put_text(img, 'NO MORE DISHES.', 600, 230, 96, (255, 255, 255), scale=back(seg(tt, 3.0, 3.2)), rot=6, max_w=980)
    return shake


GAGS.update({
    'microwave': dict(debut='2026-12-05', title='MICROWAVE', name='Microwave', wall=(230, 235, 240), fn=gag_microwave,
                      N=[(0.2, 'click'), (2.6, 'ding'), (2.8, 'ding')],
                      P=[(0.0, 'sting'), (0.2, 'click'), (3.1, 'click'), (3.2, 'horn')]),
    'doorbell': dict(debut='2026-12-05', title='DOORBELL', name='Doorbell', wall=(235, 225, 215), fn=gag_doorbell,
                     N=[(0.0, 'ding'), (0.3, 'ding'), (1.8, 'click')],
                     P=[(0.0, 'ding'), (0.3, 'ding'), (0.5, 'sting'), (1.5, 'ding'), (2.5, 'ding'), (3.5, 'ding')]),
    'fridge': dict(debut='2026-12-05', title='CHECKING THE FRIDGE', name='Fridge', wall=(225, 235, 240), fn=gag_fridge,
                   N=[(0.4, 'psst'), (2.0, 'click')],
                   P=[(0.3, 'psst'), (1.0, 'click'), (1.5, 'psst'), (2.2, 'click'), (2.7, 'psst'), (3.4, 'click'), (3.6, 'sting')]),
    'laundry': dict(debut='2026-12-05', title='FOLDING LAUNDRY', name='Laundry', wall=(230, 230, 245), fn=gag_laundry,
                    N=[(0.6, 'whoosh_s'), (1.2, 'whoosh_s'), (1.8, 'whoosh_s'), (2.5, 'ding')],
                    P=[(0.0, 'sting'), (0.4, 'whoosh'), (1.0, 'whoosh'), (1.6, 'pop'), (2.0, 'pop'), (2.4, 'pop'), (2.8, 'pop'), (3.4, 'boing')]),
    'chess': dict(debut='2026-12-05', title='PLAYING CHESS', name='Chess', wall=(225, 220, 210), fn=gag_chess,
                  N=[(1.0, 'click'), (1.6, 'ding')],
                  P=[(0.0, 'sting'), (1.2, 'whoosh'), (1.3, 'smash'), (1.8, 'ding')]),
    'karaoke': dict(debut='2026-12-12', title='KARAOKE NIGHT', name='Karaoke', wall=(70, 55, 110), fn=gag_karaoke,
                    N=[(0.3 + i * 0.5, 'ding') for i in range(5)],
                    P=[(0.0, 'sting'), (1.0, 'horn'), (1.0, 'blow', 1.6), (2.6, 'smash'), (3.6, 'clap')]),
    'skate': dict(debut='2026-12-12', title='SKATEBOARD', name='Skateboard', wall=(215, 225, 235), fn=gag_skate,
                  N=[(0.3, 'rattle', 2.2)],
                  P=[(0.0, 'sting'), (0.6, 'whoosh'), (1.6, 'bonk'), (1.65, 'smash'), (1.9, 'boing')]),
    'candle': dict(debut='2026-12-12', title='SCENTED CANDLE', name='Candle', wall=(240, 225, 210), fn=gag_candle,
                   N=[(0.8, 'click'), (1.2, 'ahh')],
                   P=[(0.0, 'sting')] + [(0.4 + i * 0.22, 'click') for i in range(10)] + [(2.8, 'fizz', 1.2)]),
    'darts': dict(debut='2026-12-12', title='PLAYING DARTS', name='Darts', wall=(220, 230, 220), fn=gag_darts,
                  N=[(1.0, 'whoosh_s'), (1.2, 'click')],
                  P=[(0.0, 'sting')] + [(th, 'whoosh_s') for th in (0.7, 1.2, 1.7, 2.2, 2.7)] + [(2.8, 'horn'), (2.85, 'clap')]),
    'dishes': dict(debut='2026-12-12', title='DOING THE DISHES', name='Dishes', wall=(220, 235, 240), fn=gag_dishes,
                   N=[(0.4, 'fizz', 2.0), (2.4, 'ding')],
                   P=[(0.0, 'sting')] + [(0.8 + i * 0.4, 'smash') for i in range(6)] + [(3.0, 'boing')]),
})


# ================================================================ 2026-10-13 durum fabrikası (kullanıcı: durumları 3 katına çıkar)
# Her durum = bir nesne (şekil + renkler + etiket) + normal davranış + psikopat davranışı + kendi espri yazıları.
# Elle çizilmiş 62 durumun yanında; nesne, davranış ve yazı her durumda farklı.
FPROP = (850, TTOP - 60)


@lru_cache(512)
def prop_spr(shape, c1, c2, c3, label, s=1.0):
    w = L(170 * s); spr = Image.new('RGBA', (w, w), (0, 0, 0, 0)); d = ImageDraw.Draw(spr)
    u = lambda v: int(v * w / 170)
    ol = dict(outline=DARK, width=max(2, u(4)))
    if shape == 'round':
        d.ellipse([u(25), u(30), u(145), u(150)], fill=c1, **ol)
        d.ellipse([u(50), u(50), u(80), u(75)], fill=tuple(min(255, x + 70) for x in c1))
        if c2: d.ellipse([u(78), u(12), u(110), u(40)], fill=c2, **ol)
        if c3: d.arc([u(30), u(40), u(140), u(140)], 200, 340, fill=c3, width=u(8))
    elif shape == 'stack':
        for i, (c, h) in enumerate(((c1, 30), (c3 or c2, 14), (c2, 22), (c1, 34))):
            y0 = u(130 - i * 24 - h)
            d.rounded_rectangle([u(20), y0, u(150), y0 + u(h)], radius=u(h / 2), fill=c, **ol)
    elif shape == 'box':
        d.rounded_rectangle([u(35), u(20), u(135), u(155)], radius=u(10), fill=c1, **ol)
        d.rectangle([u(45), u(70), u(125), u(115)], fill=c2)
        if label:
            f = font(u(26)); tw = d.textlength(label, font=f); d.text((u(85) - tw / 2, u(78)), label, font=f, fill=c3 or DARK)
    elif shape == 'cup':
        d.rounded_rectangle([u(30), u(45), u(120), u(150)], radius=u(14), fill=c1, **ol)
        d.ellipse([u(36), u(40), u(114), u(62)], fill=c2)
        d.arc([u(105), u(70), u(155), u(125)], 270, 90, fill=c1, width=u(12))
        if c3:
            for k in range(3): d.arc([u(45 + k * 22), u(5), u(65 + k * 22), u(38)], 180, 360, fill=c3, width=u(4))
    elif shape == 'bottle':
        d.rounded_rectangle([u(50), u(55), u(120), u(160)], radius=u(18), fill=c1, **ol)
        d.rectangle([u(70), u(20), u(100), u(60)], fill=c1, **ol)
        d.rectangle([u(66), u(10), u(104), u(28)], fill=c2, **ol)
        if label:
            d.rectangle([u(55), u(95), u(115), u(130)], fill=c3 or (255, 255, 255))
            f = font(u(20)); tw = d.textlength(label, font=f); d.text((u(85) - tw / 2, u(102)), label, font=f, fill=DARK)
    elif shape == 'cone':
        d.polygon([(u(85), u(160)), (u(30), u(45)), (u(140), u(45))], fill=c1, **ol)
        d.ellipse([u(30), u(10), u(140), u(70)], fill=c2, **ol)
        if c3:
            for x, y in ((60, 35), (95, 25), (110, 45)): d.ellipse([u(x - 8), u(y - 8), u(x + 8), u(y + 8)], fill=c3)
    elif shape == 'stick':
        d.rounded_rectangle([u(70), u(10), u(100), u(160)], radius=u(14), fill=c1, **ol)
        d.ellipse([u(55), u(0), u(115), u(55)], fill=c2, **ol)
        if c3: d.rectangle([u(70), u(110), u(100), u(125)], fill=c3)
    elif shape == 'hat':     # sivri ucu yukarıda (parti/büyücü şapkası, trafik konisi, çadır)
        d.polygon([(u(85), u(5)), (u(25), u(140)), (u(145), u(140))], fill=c1, **ol)
        d.rounded_rectangle([u(15), u(130), u(155), u(155)], radius=u(10), fill=c2 or c1, **ol)
        if c3: d.ellipse([u(72), u(0), u(98), u(26)], fill=c3, **ol)
    elif shape == 'crown':
        d.polygon([(u(20), u(140)), (u(20), u(50)), (u(52), u(90)), (u(85), u(30)), (u(118), u(90)), (u(150), u(50)), (u(150), u(140))], fill=c1, **ol)
        for x in (52, 85, 118): d.ellipse([u(x - 9), u(110), u(x + 9), u(128)], fill=c3 or (230, 60, 90))
    elif shape == 'diamond':
        d.polygon([(u(85), u(5)), (u(150), u(80)), (u(85), u(160)), (u(20), u(80))], fill=c1, **ol)
        d.line([(u(85), u(5)), (u(85), u(160))], fill=c2 or DARK, width=u(4)); d.line([(u(20), u(80)), (u(150), u(80))], fill=c2 or DARK, width=u(4))
    elif shape == 'disc':
        d.ellipse([u(15), u(60), u(155), u(130)], fill=c1, **ol)
        d.ellipse([u(45), u(75), u(125), u(115)], fill=c2)
        if c3:
            for k in range(5):
                x = u(40 + k * 22); d.ellipse([x - u(5), u(85), x + u(5), u(95)], fill=c3)
    return spr


def fprop(img, spec, cx, cy, s=1.0, ang=0.0):
    put_rot(img, prop_spr(spec['shape'], spec['c1'], spec.get('c2'), spec.get('c3'), spec.get('label', ''), max(0.1, round(s * 20) / 20)), cx, cy, ang)


def fsay(img, txt, tt, t0, y=210, sz=104, col=(255, 230, 60), rot=-7, t1=99.0):
    if t0 <= tt < t1 and txt: put_text(img, txt, 610, y, sz, col, scale=back(seg(tt, t0, t0 + 0.2)), rot=rot, max_w=980)


def fnormal(img, spec, tt, gt):
    o = dict(t=gt); hd = hand_default(1); my = mouth_y()
    if spec['food'] or spec['n'] == 'use':
        pp = lp(FPROP, (CX + 140, my - 10), sm(seg(tt, 0.4, 1.0))) if tt < 2.3 else lp((CX + 140, my - 10), FPROP, sm(seg(tt, 2.3, 2.8)))
        sc = 1.0 - (0.35 * sm(seg(tt, 1.2, 2.2)) if spec['food'] else 0)
        hr = (pp[0] - 50, pp[1] + 40) if 0.4 <= tt < 2.8 else lp(hd, (FPROP[0] - 50, FPROP[1] + 40), sm(seg(tt, 0.1, 0.4)))
        o.update(hands=[None, hr], mouth='chew' if spec['food'] and 1.2 <= tt < 2.3 else 'smile', eyes='happy' if tt > 1.2 else 'normal', look=(1, 0))
        draw_char(img, CX, GY, o); fprop(img, spec, pp[0], pp[1], 1.05 * sc); hand(img, hr)
    else:   # admire: kaldırıp beğenerek bakar
        pp = lp(FPROP, (CX + 230, GY - 380), sm(seg(tt, 0.4, 1.0)))
        hr = (pp[0] - 40, pp[1] + 60)
        o.update(hands=[None, hr], mouth='smile', eyes='happy' if tt > 1.0 else 'normal', look=(1, -0.6))
        draw_char(img, CX, GY, o); fprop(img, spec, pp[0], pp[1], 1.15); hand(img, hr)
        if tt > 1.1: particles(img, 301, 1.1, tt, 6, (pp[0], pp[1] - 60), (-80, 80), (-160, -60), 0, [(255, 240, 150)], (10, 16), life=1.0, emit=1.2)
    if tt > 1.8 and spec.get('ntxt'): put_text(img, spec['ntxt'], 640, 320, 56, (255, 255, 255), scale=back(seg(tt, 1.8, 2.0)), rot=-4, max_w=900)


FST = {'tw': None, 'tt': 0.0, 'gid': ''}
TWISTS = ['guest', 'twin', 'faint', 'bow', 'shrink', 'sleep', None]


def fdc(img, x, gy, o):
    """Psikopat karakterini çizer; sürpriz son (bayılma, küçülme, reverans, uyuma) burada uygulanır."""
    tw, tt = FST['tw'], FST['tt']; k = sm(seg(tt, 3.95, 4.35))
    if tw and k > 0:
        o = dict(o)
        if tw == 'shrink': o['sx'] = o.get('sx', 1.0) * (1 - 0.6 * k); o['sy'] = o.get('sy', 1.0) * (1 - 0.6 * k)
        elif tw == 'bow': o['sy'] = o.get('sy', 1.0) * (1 - 0.2 * math.sin(math.pi * clamp((tt - 3.95) / 0.5))); o['eyes'] = 'happy'; o['mouth'] = 'smile'
        elif tw == 'sleep': o['eyes'] = 'happy'; o['mouth'] = 'o'; o['mo'] = 0.3; o['brow'] = None
        elif tw == 'faint':
            o['eyes'] = 'crazy'; o['mouth'] = 'o'
            layer = Image.new('RGBA', img.size, (0, 0, 0, 0)); info = draw_char(layer, x, gy, o)
            img.alpha_composite(layer.rotate(-80 * k, center=(L(x + 130), L(gy)), resample=Image.BICUBIC)); return info
    return draw_char(img, x, gy, o)


def ftwist(img, spec, tt, gt):
    """Sürpriz sonun sahnenin geri kalanı: yeni karakter, ikiz, alkış, zzz."""
    tw = FST['tw']
    if not tw or tt < 3.9: return
    k = sm(seg(tt, 3.9, 4.3))
    if tw in ('guest', 'twin'):
        global CHAR
        keep = CHAR
        if tw == 'guest':
            others = [c for c in CAST if CAST[c]['name'] != keep['name']]
            CHAR = dict(CAST[others[sum(map(ord, FST['gid'])) % len(others)]])
        try:
            draw_char(img, lerp(1180, 830, k), GY, dict(t=gt, eyes='crazy' if tw == 'twin' else 'normal', mouth='grin' if tw == 'twin' else 'o', mo=0.8,
                                                        look=(-1, 0), eye_s=1.0 + (0.25 if tw == 'guest' else 0)))
        finally:
            CHAR = keep
        put_text(img, '?!' if tw == 'guest' else 'TWINS?!', 830, 450, 80, (255, 230, 60), scale=back(seg(tt, 4.1, 4.3)), rot=8)
    elif tw == 'bow':
        put_text(img, 'THANK YOU.', 600, 560, 70, (255, 255, 255), scale=back(seg(tt, 4.0, 4.2)), rot=-4)
        particles(img, 341, 4.0, tt, 12, (CX, head_top() - 40), (-300, 300), (-500, -200), 900, [(255, 230, 60), (255, 120, 170)], (10, 18), life=0.8)
    elif tw == 'sleep':
        for q in range(3):
            a = ((tt - 3.95) * 0.9 + q / 3) % 1.0
            put_text(img, 'Z', CX + 120 + 60 * a, head_top() - 40 - 160 * a, 60 * (0.6 + a), (200, 210, 255), rot=-10)
    elif tw == 'shrink':
        put_text(img, '...tiny.', 600, 560, 64, (255, 255, 255), scale=back(seg(tt, 4.2, 4.4)), rot=-4)
    elif tw == 'faint':
        put_text(img, 'x_x', CX + 260, GY - 120, 70, (255, 255, 255), scale=back(seg(tt, 4.3, 4.5)))


def fpsycho(img, spec, tt, gt):
    o = dict(t=gt); my = mouth_y(); m = spec['p']; shake = 0.0; mid, end = spec['mid'], spec['end']
    if m == 'gulp_all':
        n = 8; eaten = int(n * clamp((tt - 0.8) / 2.0)) if tt >= 0.8 else 0
        for k in range(eaten, n): fprop(img, spec, FPROP[0] + (k % 2) * 30 - 15, FPROP[1] + 30 - k * 40, 0.78)
        if 0.8 <= tt < 2.8:
            a = ((tt - 0.8) * n / 2.0) % 1.0
            fprop(img, spec, lerp(FPROP[0], CX + 40, a), lerp(FPROP[1] - 240, my, a) - 120 * math.sin(math.pi * a), 0.7, 360 * a)
        o.update(mouth='open' if 0.8 <= tt < 2.8 else ('chew' if tt < 3.6 else 'grin'), mo=1.0, eyes='crazy', brow='angry' if tt < 2.8 else None,
                 look=(1, 0), puff=sm(seg(tt, 2.4, 2.9)) * (1 - sm(seg(tt, 3.4, 3.9))))
        fdc(img, CX, GY, o); fsay(img, mid, tt, 0.8, t1=3.6); fsay(img, end, tt, 3.6, 250, 104, (255, 255, 255), 6)
    elif m == 'explode':
        g = 1 + 2.2 * sm(seg(tt, 0.6, 2.5)); boom = tt >= 2.6
        o.update(mouth='grin' if not boom else 'open', mo=1.0, eyes='crazy', brow='angry' if not boom else None, look=(1, -0.2),
                 color=lerpc(CHAR['color'], spec['c1'], 0.45 * sm(seg(tt, 2.6, 2.9))), hands=[None, (CX + 200, GY - 260)] if not boom else [None, None])
        fdc(img, CX, GY, o)
        if not boom: fprop(img, spec, CX + 280 + 20 * g, GY - 300 - 20 * g, 0.9 * g, math.sin(tt * 30) * 4 * g); hand(img, (CX + 200, GY - 260))
        else:
            particles(img, 311, 2.6, tt, 60, (CX + 300, GY - 340), (-900, 900), (-1100, 300), 1600, [spec['c1'], spec.get('c2') or spec['c1']], (16, 40), life=1.6)
            if tt < 2.9: flash(img, 0.25 * (1 - seg(tt, 2.6, 2.9))); shake = 18
        fsay(img, mid, tt, 2.6, 200, 150, (255, 140, 40), -8, t1=3.7); fsay(img, end, tt, 3.7, 300, 96, (255, 255, 255), 6)
    elif m == 'spam':
        k = int((tt - 0.6) / 0.18) if 0.6 <= tt < 3.8 else (-1 if tt < 0.6 else 17)
        up = 0.6 <= tt < 3.8 and (tt * 5.5) % 1 < 0.5
        pp = (CX + 150, my - 10) if up else (CX + 230, GY - 180)
        o.update(hands=[None, (pp[0] - 40, pp[1] + 40)], mouth='open' if up else 'grin', mo=1.0, eyes='crazy', look=(1, 0),
                 eye_s=1.0 + (0.08 * math.sin(gt * 60) if tt > 1.6 else 0))
        fdc(img, CX, GY, o); fprop(img, spec, pp[0], pp[1], 0.95); hand(img, (pp[0] - 40, pp[1] + 40))
        if k >= 0: put_text(img, f'x{min(k + 1, 18) * spec.get("mult", 1)}', 780, 230, 110, (255, 255, 255), rot=-6)
        fsay(img, end, tt, 3.9, 330, 100, (255, 230, 60), 6)
    elif m == 'wear':
        on = sm(seg(tt, 0.6, 1.4)); top = head_top()
        pp = lp(FPROP, (CX, top - 50), on)
        o.update(mouth='grin', mo=0.8, eyes='happy' if tt > 1.4 else 'crazy', look=(0, -0.4) if tt < 1.4 else (1, 0), sy=1.0 + 0.03 * math.sin(gt * 6))
        fdc(img, CX, GY, o); fprop(img, spec, pp[0], pp[1], 0.8 + 0.6 * on, -10 * on + (6 * math.sin(gt * 5) if tt > 1.4 else 0))
        if tt > 1.4: particles(img, 321, 1.4, tt, 14, (CX, top - 60), (-200, 200), (-300, -80), 200, [(255, 240, 150), (255, 255, 255)], (10, 18), life=1.0, emit=2.4)
        fsay(img, mid, tt, 1.4, t1=3.4); fsay(img, end, tt, 3.4, 300, 100, (255, 255, 255), 6)
    elif m == 'giant':
        drop = sm(seg(tt, 1.0, 1.5)); squash = drop * (1 - sm(seg(tt, 3.3, 3.8)))
        o.update(mouth='grin' if tt < 1.0 else ('flat' if tt < 3.3 else 'open'), mo=1.0, eyes='crazy' if tt < 1.5 else 'happy', look=(0, -1) if tt < 1.5 else (0, 0),
                 sy=1.0 - 0.55 * squash, sx=1.0 + 0.4 * squash)
        fdc(img, CX, GY, o)
        if tt >= 0.4:
            y = lerp(-300, GY - 26 - 2 * R * (1 - 0.55 * squash) - 170, drop) if tt < 3.3 else lerp(GY - 300, -400, sm(seg(tt, 3.3, 3.9)))
            fprop(img, spec, CX, y, 3.2)
        if 1.5 <= tt < 1.8: shake = 20
        fsay(img, mid, tt, 0.4, 200, 100, (255, 230, 60), t1=3.5); fsay(img, end, tt, 3.5, 300, 100, (255, 255, 255), 6)
    elif m == 'launch':
        pts = [(CX + 200, GY - 320), (980, 200), (120, 260), (900, 560), (CX, head_top() - 40)]
        u_ = clamp((tt - 0.6) / 2.4) * (len(pts) - 1); i = min(int(u_), len(pts) - 2); f = u_ - i
        bx, by = lerp(pts[i][0], pts[i + 1][0], f), lerp(pts[i][1], pts[i + 1][1], f)
        hit = tt >= 3.0
        o.update(mouth='grin' if not hit else 'o', mo=1.0, eyes='crazy' if not hit else 'happy', brow='angry' if tt < 0.6 else None,
                 look=((bx - CX) / 600, (by - 500) / 500), hands=[None, (CX + 200, GY - 320)] if tt < 0.7 else [None, None],
                 sy=1.0 - (0.15 if 3.0 <= tt < 3.2 else 0))
        fdc(img, CX, GY, o)
        fprop(img, spec, bx if not hit else CX + 40 * math.sin(gt * 9), by if not hit else head_top() - 50, 0.85, tt * 500)
        if 0.6 <= tt < 3.0 and (u_ % 1) < 0.12: put_text(img, 'BOING', bx, by - 80, 56, (255, 255, 255))
        if 3.0 <= tt < 3.25: shake = 12; put_text(img, 'BONK!', 640, 220, 130, (255, 255, 255), rot=-8)
        fsay(img, end, tt, 3.5, 300, 100, (255, 230, 60), 6)
    elif m == 'float':
        g = 1 + 0.8 * sm(seg(tt, 0.4, 1.4)); lift = 170 * sm(seg(tt, 1.6, 3.4)) * (1 - sm(seg(tt, 3.8, 4.1)))
        o.update(mouth='open' if 1.6 <= tt < 3.8 else 'grin', mo=1.0, eyes='happy' if 1.6 <= tt < 3.8 else 'crazy', look=(0, -0.8),
                 hands=[None, (CX + 60, GY - lift - 2 * R - 30)])
        fdc(img, CX, GY - lift, o)
        ImageDraw.Draw(img).line(box(CX + 60, GY - lift - 2 * R - 30, CX + 60, GY - lift - 2 * R - 80 * g), fill=(250, 250, 250), width=L(3))
        fprop(img, spec, CX + 60, GY - lift - 2 * R - 80 * g - 55 * g, 0.75 * g, 8 * math.sin(gt * 3))
        hand(img, (CX + 60, GY - lift - 2 * R - 30))
        if 3.9 <= tt < 4.2: shake = 12
        fsay(img, mid, tt, 1.6, 560, 96, (255, 255, 255), t1=4.0); fsay(img, end, tt, 4.0, 560, 96, (255, 230, 60), 6)
    elif m == 'color':
        pp = lp(FPROP, (CX + 60, my), sm(seg(tt, 0.4, 1.1)))
        k = sm(seg(tt, 1.4, 2.6))
        o.update(mouth='open' if 0.9 <= tt < 1.4 else 'grin', mo=1.0, eyes='crazy' if tt < 2.6 else 'happy', look=(1, 0) if tt < 1.4 else (0, -0.3),
                 color=lerpc(CHAR['color'], spec['c1'], 0.85 * k), sx=1.0 + 0.06 * math.sin(gt * 20) * k, sy=1.0 + 0.06 * math.cos(gt * 20) * k)
        info = fdc(img, CX, GY, o)
        if tt < 1.3: fprop(img, spec, pp[0], pp[1], 0.95 * (1 - 0.6 * seg(tt, 1.0, 1.3)))
        if tt >= 1.4: particles(img, 331, 1.4, tt, 24, (CX, info['cy']), (-260, 260), (-420, -120), 300, [spec['c1'], (255, 255, 255)], (10, 20), life=0.9, emit=2.4)
        fsay(img, mid, tt, 1.4, t1=3.4); fsay(img, end, tt, 3.4, 300, 100, (255, 255, 255), 6)
    elif m == 'stack':        # kule yapıp yıkar
        n = int(11 * sm(seg(tt, 0.5, 2.6))); fallen = tt >= 2.9
        o.update(mouth='grin' if not fallen else 'o', mo=1.0, eyes='crazy' if not fallen else 'happy', look=(1, -0.8) if not fallen else (1, 0.3),
                 hands=[None, (720, TTOP - 30 - n * 46)] if 0.5 <= tt < 2.6 else [None, None])
        fdc(img, CX, GY, o)
        if not fallen:
            for k in range(n): fprop(img, spec, 760 + math.sin(gt * 7 + k) * k * 2.2 * seg(tt, 1.8, 2.9), TTOP - 30 - k * 46, 0.62)
            if 0.5 <= tt < 2.6: hand(img, (720, TTOP - 30 - n * 46))
        else:
            for k in range(11):
                r_ = random.Random(k); a = clamp((tt - 2.9) / 0.5)
                fprop(img, spec, lerp(760, 300 + r_.uniform(0, 700), a), lerp(TTOP - 30 - k * 46, GY + r_.uniform(-20, 20), a * a), 0.6, r_.uniform(-180, 180) * a)
            if tt < 3.15: shake = 16
        fsay(img, mid or 'TOWER!', tt, 1.2, t1=2.9); fsay(img, end, tt, 3.2, 300, 100, (255, 255, 255), 6)
    elif m == 'juggle':       # hokkabazlık, sonra hepsi kafasına
        drop = tt >= 3.0; k4 = 4
        o.update(mouth='grin' if not drop else 'o', mo=1.0, eyes='crazy' if not drop else 'happy', look=(0, -0.9),
                 hands=[(CX - 120, GY - 330 + 30 * math.sin(gt * 12)), (CX + 120, GY - 330 - 30 * math.sin(gt * 12))] if 0.6 <= tt < 3.0 else [None, None],
                 sy=1.0 - (0.12 if 3.2 <= tt < 3.4 else 0))
        fdc(img, CX, GY, o)
        for q in range(k4):
            if not drop and tt >= 0.6:
                a = gt * 5 + q * math.tau / k4
                fprop(img, spec, CX + 170 * math.cos(a), head_top() - 170 + 110 * math.sin(a), 0.6, a * 60)
            elif drop:
                f_ = clamp((tt - 3.0 - q * 0.08) / 0.3)
                fprop(img, spec, CX - 60 + q * 40, lerp(head_top() - 260, head_top() - 10 + q * 6, f_), 0.6, 90 * q)
        if 0.6 <= tt < 3.0: hand(img, (CX - 120, GY - 330 + 30 * math.sin(gt * 12))); hand(img, (CX + 120, GY - 330 - 30 * math.sin(gt * 12)))
        if 3.2 <= tt < 3.45: shake = 12
        fsay(img, mid or 'JUGGLE MASTER!', tt, 0.8, t1=3.0); fsay(img, end, tt, 3.4, 300, 100, (255, 255, 255), 6)
    elif m == 'hide':         # etrafa bakıp gizlice yer/saklar
        sneak = 0.3 <= tt < 1.6; grab = sm(seg(tt, 1.6, 2.0)); ate = tt >= 2.2
        pp = lp(FPROP, (CX + 40, my), grab)
        o.update(mouth='flat' if sneak else ('o' if not ate else 'smile'), mo=0.6, eyes='normal', look=((-1 if (tt * 1.6) % 2 < 1 else 1), 0) if sneak else (1, 0),
                 brow='angry' if sneak else None, puff=sm(seg(tt, 2.0, 2.3)) * (1 - sm(seg(tt, 3.0, 3.4))))
        fdc(img, CX, GY, o)
        if tt < 2.1: fprop(img, spec, pp[0], pp[1], 0.85 * (1 - 0.5 * grab))
        if sneak: fsay(img, mid or '*looks around*', tt, 0.3, 300, 70, (200, 200, 220), -3, 1.6)
        if ate: fsay(img, 'WHAT?', tt, 2.4, 230, 110, (255, 255, 255), 6, 3.4); fsay(img, end, tt, 3.4, 300, 100, (255, 230, 60), 6)
    elif m == 'spin':         # kasırga gibi döner
        spin_ = 0.8 <= tt < 3.0
        o.update(mouth='open' if spin_ else 'grin', mo=1.0, eyes='crazy' if not spin_ else 'happy', look=(0, 0),
                 sx=(0.35 + 0.65 * abs(math.cos(gt * 16))) if spin_ else 1.0 + 0.06 * math.sin(gt * 10), sy=1.0 + 0.05 * math.sin(gt * 9) * (tt >= 3.0))
        fdc(img, CX, GY, o)
        if spin_:
            a = gt * 16; fprop(img, spec, CX + 190 * math.cos(a), GY - 200 - 20 * math.sin(a), 0.7, a * 40)
            dd = ImageDraw.Draw(img, 'RGBA')
            for k in range(5):
                y = GY - 60 - k * 70; w_ = 140 + k * 30
                dd.arc(box(CX - w_, y - 20, CX + w_, y + 20), (gt * 900 + k * 70) % 360, (gt * 900 + k * 70 + 200) % 360, fill=(255, 255, 255, 150), width=L(5))
        else: fprop(img, spec, FPROP[0] if tt < 0.8 else CX + 200, FPROP[1] if tt < 0.8 else GY - 60, 0.8)
        fsay(img, mid or 'TORNADO MODE!', tt, 0.9, t1=3.0); fsay(img, end, tt, 3.2, 300, 100, (255, 255, 255), 6)
    return shake


def make_fgag(spec):
    def fn(img, v, t, gt):
        tt = max(t, 0.0)
        if v == 'N':
            fnormal(img, spec, tt, gt); return 0.0
        if spec['p'] == 'giant': fprop(img, spec, *FPROP, 1.0)
        FST.update(tw=spec.get('tw'), tt=tt, gid=spec.get('gid', ''))
        sh = fpsycho(img, spec, tt, gt); ftwist(img, spec, tt, gt)
        return sh
    return fn


FSFX_N = {True: [(0.6, 'pop'), (1.3, 'crunch'), (1.8, 'crunch')], False: [(0.6, 'whoosh_s'), (1.2, 'ding')]}
FSFX_P = {'gulp_all': [(0.0, 'sting')] + [(0.9 + i * 0.25, 'gulp') for i in range(8)] + [(3.1, 'burp')],
          'explode': [(0.0, 'sting'), (0.6, 'inhale', 1.8), (2.6, 'bang'), (3.4, 'boing')],
          'spam': [(0.0, 'sting')] + [(0.6 + i * 0.36, 'click') for i in range(9)] + [(3.9, 'ding')],
          'wear': [(0.0, 'sting'), (0.6, 'whoosh'), (1.4, 'ding'), (1.6, 'clap'), (1.9, 'clap')],
          'giant': [(0.0, 'sting'), (1.0, 'whoosh'), (1.5, 'smash'), (3.4, 'boing')],
          'launch': [(0.0, 'sting'), (0.6, 'whoosh'), (1.2, 'boing'), (1.8, 'boing'), (2.4, 'boing'), (3.0, 'bonk')],
          'float': [(0.0, 'sting'), (0.4, 'inhale', 1.0), (1.6, 'whoosh'), (3.9, 'boing')],
          'color': [(0.0, 'sting'), (1.0, 'gulp'), (1.4, 'fizz', 1.2), (3.4, 'ding')],
          'stack': [(0.0, 'sting')] + [(0.6 + i * 0.2, 'pop') for i in range(10)] + [(2.9, 'smash'), (3.1, 'bang')],
          'juggle': [(0.0, 'sting')] + [(0.7 + i * 0.4, 'whoosh_s') for i in range(6)] + [(3.2, 'bonk'), (3.35, 'boing')],
          'hide': [(0.0, 'sting'), (0.4, 'psst'), (1.7, 'whoosh_s'), (2.2, 'gulp'), (2.4, 'ding')],
          'spin': [(0.0, 'sting'), (0.8, 'whoosh'), (1.4, 'whoosh'), (2.0, 'whoosh'), (2.6, 'whoosh'), (3.1, 'boing')]}
FSFX_T = {'guest': [(4.0, 'boing')], 'twin': [(4.0, 'pop')], 'faint': [(4.3, 'bonk')], 'bow': [(4.0, 'clap'), (4.2, 'clap')],
          'shrink': [(3.95, 'freeze')], 'sleep': [(4.0, 'yawn')], None: []}
# 2026-10-13 davranış dağılımı dengesi (kullanıcı: aynı davranış tekrar etmesin): 31 'spam'ın çoğu yeni davranışlara
FMODE = {'carrot': 'hide', 'tea': 'hide', 'pretzel': 'juggle', 'corn': 'spin', 'peanutbutter': 'hide', 'globe': 'spin', 'book': 'stack',
         'drum': 'juggle', 'sponge': 'spin', 'perfume': 'spin', 'mirror': 'hide', 'snowglobe': 'spin', 'dice': 'juggle', 'cube': 'stack',
         'telescope': 'hide', 'pingpong': 'juggle', 'radio': 'stack', 'xylophone': 'stack', 'tambourine': 'juggle', 'maracas': 'spin',
         'cowbell': 'juggle', 'cheese': 'stack', 'cupcake': 'stack', 'jelly': 'juggle', 'mint': 'hide', 'icecube': 'stack',
         'avocado': 'hide', 'orange': 'juggle', 'grapes': 'hide', 'meatball': 'stack'}


def register_factory(rows, debut0='2026-10-15', per_group=5):
    from datetime import date as _date, timedelta as _td
    d0 = _date.fromisoformat(debut0); cnt = {}
    for i, r in enumerate(rows):
        gid, title, name, shape, c1, c2, c3, label, food, n, p, mid, end = r[:13]
        p = FMODE.get(gid, p)
        cnt[p] = cnt.get(p, 0) + 1
        tw = TWISTS[(cnt[p] + len(p)) % len(TWISTS)]            # her davranış içinde sürpriz son sırayla değişir
        spec = dict(shape=shape, c1=c1, c2=c2, c3=c3, label=label, food=food, n=n, p=p, mid=mid, end=end, tw=tw, gid=gid,
                    ntxt=r[13] if len(r) > 13 else None, mult=r[14] if len(r) > 14 else 1)
        wall = tuple(int(lerp(x, 245, 0.72)) for x in c1)
        GAGS[gid] = dict(debut=str(d0 + _td(days=i // (per_group * 2))), title=title, name=name, wall=wall, fn=make_fgag(spec),
                         N=FSFX_N[bool(food)], P=FSFX_P[p] + FSFX_T[tw], factory=True, mode=p, twist=tw)

# (id, başlık, ad, şekil, c1, c2, c3, etiket, yiyecek, normal, psikopat, orta yazı, son yazı[, normal yazı, sayaç çarpanı])
FROWS = [
    ('apple', 'EATING AN APPLE', 'Apple', 'round', (220, 40, 50), (90, 160, 60), None, '', True, 'use', 'gulp_all', 'TEN APPLES.', 'DOCTOR? NEVER.'),
    ('orange', 'PEELING AN ORANGE', 'Orange', 'round', (255, 150, 30), (80, 150, 60), None, '', True, 'use', 'color', 'ORANGE MODE!', 'VITAMIN C OVERLOAD.'),
    ('burger', 'BURGER LUNCH', 'Burger', 'stack', (215, 150, 80), (120, 60, 40), (90, 170, 60), '', True, 'use', 'gulp_all', 'BURGER TOWER!', 'STILL HUNGRY.'),
    ('taco', 'TACO TUESDAY', 'Taco', 'cone', (240, 200, 90), (120, 70, 40), (90, 170, 60), '', True, 'use', 'explode', 'TACO BOOM!', 'CRUNCH TIME.'),
    ('sushi', 'EATING SUSHI', 'Sushi', 'disc', (40, 40, 45), (250, 250, 250), (255, 120, 90), '', True, 'use', 'gulp_all', 'SUSHI TRAIN!', 'NO CHOPSTICKS.'),
    ('cupcake', 'CUPCAKE', 'Cupcake', 'cup', (230, 130, 170), (255, 240, 250), None, '', True, 'use', 'color', 'SUGAR RUSH!', 'PINK FOREVER.'),
    ('cheese', 'CHEESE PLATE', 'Cheese', 'cone', (255, 210, 70), (255, 225, 110), (230, 180, 40), '', True, 'use', 'gulp_all', 'CHEESE PARTY!', 'SAY CHEESE.'),
    ('carrot', 'EATING A CARROT', 'Carrot', 'stick', (255, 140, 40), (80, 170, 70), (230, 110, 30), '', True, 'use', 'spam', '', 'NIGHT VISION.'),
    ('grapes', 'GRAPES', 'Grapes', 'round', (130, 60, 170), (80, 150, 60), None, '', True, 'use', 'gulp_all', 'ALL THE GRAPES!', 'GRAPE EXPECTATIONS.'),
    ('strawberry', 'STRAWBERRIES', 'Strawberry', 'round', (230, 40, 60), (80, 160, 60), None, '', True, 'use', 'color', 'BERRY MODE!', 'JAM SESSION.'),
    ('milk', 'GLASS OF MILK', 'Milk', 'box', (250, 250, 250), (80, 140, 230), (255, 255, 255), 'MILK', True, 'use', 'color', 'MILK MOUSTACHE!', 'GOT MILK.'),
    ('juicebox', 'JUICE BOX', 'Juice Box', 'box', (255, 170, 40), (255, 230, 120), None, 'JUICE', True, 'use', 'explode', 'SQUEEZE!', 'JUICED.'),
    ('tea', 'CUP OF TEA', 'Tea', 'cup', (240, 240, 245), (190, 120, 60), (230, 230, 240), '', True, 'use', 'spam', '', 'TEA TIME. FOREVER.'),
    ('cocoa', 'HOT COCOA', 'Hot Cocoa', 'cup', (200, 90, 60), (110, 60, 40), (250, 250, 250), '', True, 'use', 'color', 'COCOA GLOW!', 'MARSHMALLOW MODE.'),
    ('baguette', 'FRESH BAGUETTE', 'Baguette', 'stick', (220, 160, 90), (200, 140, 70), None, '', True, 'use', 'giant', 'GIANT BAGUETTE!', 'OUI.'),
    ('croissant', 'CROISSANT', 'Croissant', 'cone', (230, 170, 80), (240, 190, 100), None, '', True, 'use', 'gulp_all', 'CROISSANT x8!', 'TRES CHAOS.'),
    ('cookiejar', 'COOKIE JAR', 'Cookie Jar', 'bottle', (200, 230, 255), (220, 120, 60), (250, 220, 180), 'COOKIES', True, 'use', 'gulp_all', 'THE WHOLE JAR!', 'JAR EMPTY.'),
    ('pretzel', 'PRETZEL SNACK', 'Pretzel', 'disc', (200, 130, 60), (150, 90, 40), (255, 255, 255), '', True, 'use', 'spam', '', 'SALTY.'),
    ('bagel', 'BAGEL BREAKFAST', 'Bagel', 'disc', (220, 160, 80), (250, 240, 220), None, '', True, 'use', 'wear', 'BAGEL HAT!', 'BREAKFAST CROWN.'),
    ('popsicle', 'POPSICLE', 'Popsicle', 'stick', (255, 90, 140), (255, 140, 180), (220, 180, 120), '', True, 'use', 'color', 'BRAIN FREEZE 2!', 'POPSICLE PERSON.'),
    ('cottoncandy', 'COTTON CANDY', 'Cotton Candy', 'stick', (240, 230, 230), (255, 170, 210), None, '', True, 'use', 'float', 'CLOUD RIDE!', 'SUGAR CLOUD.'),
    ('corn', 'CORN ON THE COB', 'Corn', 'stick', (255, 220, 70), (110, 180, 80), None, '', True, 'use', 'spam', '', 'TYPEWRITER STYLE.'),
    ('pear', 'A PEAR', 'Pear', 'round', (190, 210, 80), (110, 80, 40), None, '', True, 'use', 'launch', '', 'PEAR-SHAPED.'),
    ('cherry', 'CHERRIES', 'Cherries', 'round', (200, 20, 40), (80, 150, 60), None, '', True, 'use', 'gulp_all', 'CHERRY BOMB!', 'PITS INCLUDED.'),
    ('avocado', 'AVOCADO TOAST', 'Avocado', 'round', (110, 150, 60), (160, 110, 60), None, '', True, 'use', 'color', 'GUACAMOLE MODE!', 'EXTRA GREEN.'),
    ('meatball', 'MEATBALLS', 'Meatballs', 'round', (140, 70, 40), None, (200, 60, 40), '', True, 'use', 'gulp_all', 'MEATBALL MOUNTAIN!', 'MAMMA MIA.'),
    ('noodles', 'INSTANT NOODLES', 'Noodles', 'cup', (250, 240, 230), (240, 210, 120), (230, 230, 240), '', True, 'use', 'explode', 'NOODLE BOOM!', 'INSTANT REGRET.'),
    ('jelly', 'JELLY DESSERT', 'Jelly', 'round', (120, 220, 120), None, None, '', True, 'use', 'color', 'JELLY MODE!', 'WOBBLE WOBBLE.'),
    ('cakeslice', 'SLICE OF CAKE', 'Cake Slice', 'cone', (250, 230, 200), (255, 150, 190), (255, 90, 90), '', True, 'use', 'giant', 'GIANT SLICE!', 'WORTH IT.'),
    ('marshmallow', 'MARSHMALLOWS', 'Marshmallow', 'round', (250, 245, 245), None, None, '', True, 'use', 'gulp_all', 'CHUBBY BUNNY!', 'FLUFFY.'),
    ('nachos', 'NACHOS', 'Nachos', 'cone', (250, 200, 70), (255, 170, 40), None, '', True, 'use', 'explode', 'CHEESE ERUPTION!', 'NACHO PROBLEM.'),
    ('coconut', 'COCONUT', 'Coconut', 'round', (120, 80, 50), (110, 170, 70), None, '', True, 'use', 'launch', '', 'COCONUT HEAD.'),
    ('smoothie', 'BERRY SMOOTHIE', 'Smoothie', 'bottle', (255, 130, 170), (250, 250, 250), (255, 255, 255), 'SMOOTHIE', True, 'use', 'color', 'BERRY BLAST!', 'BLENDED.'),
    ('energy', 'ENERGY DRINK', 'Energy Drink', 'bottle', (60, 200, 120), (40, 40, 50), (255, 255, 255), 'ZAP', True, 'use', 'color', 'ZAP MODE!', "CAN'T STOP."),
    ('lollipop', 'LOLLIPOP', 'Lollipop', 'stick', (230, 230, 230), (255, 90, 160), None, '', True, 'use', 'wear', 'LOLLIPOP HAT!', 'SWEET STYLE.'),
    ('peanutbutter', 'PEANUT BUTTER', 'Peanut Butter', 'bottle', (250, 240, 220), (200, 40, 40), (200, 140, 70), 'PB', True, 'use', 'spam', '', 'STUCK.'),
    ('fries', 'FRENCH FRIES', 'Fries', 'box', (230, 40, 40), (255, 210, 70), (255, 255, 255), 'FRIES', True, 'use', 'gulp_all', 'ALL THE FRIES!', 'FRY GUY.'),
    ('pie', 'PUMPKIN PIE', 'Pie', 'disc', (230, 140, 50), (250, 180, 90), None, '', True, 'use', 'gulp_all', 'THE WHOLE PIE!', 'PIE FACE.'),
    ('icecube', 'CHEWING ICE', 'Ice Cube', 'box', (200, 230, 250), (220, 240, 255), None, '', True, 'use', 'color', 'ICE MODE!', 'COOL. VERY COOL.'),
    ('chili', 'CHILI PEPPER', 'Chili', 'stick', (220, 40, 30), (80, 160, 60), None, '', True, 'use', 'color', 'FIRE MODE!', 'TOO SPICY? NO.'),
    ('mint', 'BREATH MINT', 'Mint', 'round', (120, 220, 190), (250, 250, 250), None, '', True, 'use', 'color', 'FRESH BREATH!', 'MINTY.'),
    ('gummy', 'GUMMY BEARS', 'Gummy Bears', 'round', (255, 90, 90), None, None, '', True, 'use', 'gulp_all', 'GUMMY ARMY!', 'BEAR-LY FULL.'),
    ('soup', 'BOWL OF SOUP', 'Soup', 'cup', (240, 240, 245), (230, 120, 60), (230, 230, 240), '', True, 'use', 'explode', 'SOUP VOLCANO!', 'SOUPER.'),
    ('pizzabox', 'PIZZA DELIVERY', 'Pizza Box', 'box', (230, 200, 150), (200, 60, 40), (250, 250, 250), 'PIZZA', True, 'use', 'giant', 'FAMILY SIZE!', 'ALL MINE.'),
    ('duck', 'RUBBER DUCK', 'Rubber Duck', 'round', (255, 220, 40), (255, 140, 40), None, '', False, 'admire', 'giant', 'GIANT DUCK!', 'QUACK.'),
    ('basketball', 'BASKETBALL', 'Basketball', 'round', (240, 120, 40), None, (60, 40, 30), '', False, 'admire', 'launch', '', 'NOTHING BUT FACE.'),
    ('beachball', 'BEACH BALL', 'Beach Ball', 'round', (250, 250, 250), (230, 60, 60), (60, 120, 230), '', False, 'admire', 'float', 'BEACH BALL RIDE!', "SURF'S UP."),
    ('bowling', 'BOWLING BALL', 'Bowling Ball', 'round', (40, 40, 60), None, (80, 80, 100), '', False, 'admire', 'giant', 'STRIKE!', 'SPARE ME.'),
    ('globe', 'SPINNING A GLOBE', 'Globe', 'round', (60, 140, 230), (230, 180, 60), (90, 180, 90), '', False, 'admire', 'spam', '', 'SEEN THE WORLD.'),
    ('book', 'READING A BOOK', 'Book', 'box', (180, 60, 60), (240, 230, 210), (60, 40, 40), 'READ', False, 'admire', 'spam', '', '400 BOOKS. TODAY.', None, 20),
    ('laptop', 'WORKING ON A LAPTOP', 'Laptop', 'box', (160, 170, 190), (60, 140, 220), (255, 255, 255), 'WORK', False, 'admire', 'explode', 'OVERHEATED!', 'REBOOT.'),
    ('remote', 'TV REMOTE', 'Remote', 'box', (50, 50, 60), (200, 60, 60), (255, 255, 255), 'TV', False, 'admire', 'spam', '', 'CHANNEL 9999.', None, 50),
    ('controller', 'VIDEO GAMES', 'Controller', 'disc', (70, 70, 90), (40, 40, 50), (230, 60, 80), '', False, 'admire', 'spam', '', 'BUTTON MASHER.', None, 10),
    ('headset', 'NEW HEADPHONES', 'Headphones', 'disc', (60, 60, 70), (230, 60, 90), None, '', False, 'admire', 'wear', 'BASS BOOST!', "CAN'T HEAR YOU."),
    ('shades', 'SUNGLASSES', 'Sunglasses', 'disc', (30, 30, 40), (60, 60, 80), None, '', False, 'admire', 'wear', 'TOO COOL!', 'INDOORS.'),
    ('partyhat', 'PARTY HAT', 'Party Hat', 'hat', (250, 90, 160), (250, 220, 90), (80, 180, 250), '', False, 'admire', 'wear', 'PARTY MODE!', 'EVERY DAY.'),
    ('flower', 'PICKING A FLOWER', 'Flower', 'round', (255, 120, 170), (250, 220, 60), None, '', False, 'admire', 'wear', 'FLOWER CROWN!', 'BLOOMING.'),
    ('teddy', 'TEDDY BEAR', 'Teddy Bear', 'round', (180, 120, 70), (180, 120, 70), None, '', False, 'admire', 'giant', 'GIANT TEDDY!', 'BEAR HUG.'),
    ('pillow', 'FLUFFING A PILLOW', 'Pillow', 'box', (240, 240, 250), (220, 220, 240), (120, 120, 160), 'ZZZ', False, 'admire', 'launch', '', 'PILLOW FIGHT CHAMP.'),
    ('lamp', 'DESK LAMP', 'Lamp', 'stick', (240, 220, 150), (255, 240, 180), (80, 80, 90), '', False, 'admire', 'spam', '', 'ON. OFF. ON.'),
    ('guitar', 'PLAYING GUITAR', 'Guitar', 'stick', (200, 120, 60), (120, 70, 40), (40, 40, 40), '', False, 'admire', 'explode', 'ROCK STAR!', 'ENCORE.'),
    ('drum', 'PLAYING DRUMS', 'Drum', 'disc', (230, 60, 60), (250, 250, 250), (250, 200, 60), '', False, 'admire', 'spam', '', 'NEIGHBORS MOVED OUT.'),
    ('trophy', 'WINNING A TROPHY', 'Trophy', 'cup', (250, 200, 50), (255, 220, 90), None, '', False, 'admire', 'wear', 'CHAMPION HAT!', 'I WON. SOMETHING.'),
    ('camera', 'TAKING PHOTOS', 'Camera', 'box', (60, 60, 70), (120, 170, 220), (255, 255, 255), 'CAM', False, 'admire', 'spam', '', '1000 PHOTOS.', None, 50),
    ('paint', 'PAINTING A WALL', 'Paint', 'cup', (230, 80, 80), (60, 150, 230), None, '', False, 'admire', 'color', 'PAINT BATH!', 'MASTERPIECE.'),
    ('fishbowl', 'FISH BOWL', 'Fish Bowl', 'round', (170, 220, 250), (255, 150, 40), None, '', False, 'admire', 'wear', 'FISHBOWL HELMET!', 'SPACE FISH.'),
    ('bubblewand', 'BLOWING BUBBLES', 'Bubbles', 'stick', (120, 200, 250), (200, 240, 255), None, '', False, 'admire', 'float', 'BUBBLE RIDE!', 'POP.'),
    ('kite', 'FLYING A KITE', 'Kite', 'diamond', (230, 60, 60), (250, 200, 60), (60, 120, 230), '', False, 'admire', 'float', 'KITE FLIGHT!', 'NO WIND NEEDED.'),
    ('soap', 'WASHING HANDS', 'Soap', 'round', (255, 180, 220), None, (255, 255, 255), '', False, 'use', 'color', 'SQUEAKY CLEAN!', 'BUBBLE PERSON.'),
    ('sponge', 'CLEANING UP', 'Sponge', 'box', (250, 220, 60), (110, 190, 90), None, '', False, 'admire', 'spam', '', 'SPARKLING.'),
    ('shampoo', 'WASHING HAIR', 'Shampoo', 'bottle', (90, 180, 230), (250, 250, 250), (255, 255, 255), 'SHAMPOO', False, 'admire', 'explode', 'FOAM EXPLOSION!', 'SILKY.'),
    ('perfume', 'PERFUME', 'Perfume', 'bottle', (220, 160, 240), (250, 200, 60), (255, 255, 255), 'PARFUM', False, 'admire', 'spam', '', 'SMELLS LIKE CHAOS.'),
    ('mirror', 'LOOKING IN THE MIRROR', 'Mirror', 'round', (200, 230, 250), (180, 150, 90), None, '', False, 'admire', 'spam', '', 'STILL PERFECT.'),
    ('hairdryer', 'HAIR DRYER', 'Hair Dryer', 'stick', (230, 90, 150), (60, 60, 70), None, '', False, 'admire', 'float', 'BLOWN AWAY!', 'NEW HAIRSTYLE.'),
    ('broom', 'SWEEPING', 'Broom', 'stick', (200, 150, 80), (220, 180, 90), (150, 90, 40), '', False, 'admire', 'float', 'BROOM RIDE!', 'NOT A WITCH.'),
    ('calendar', 'MONDAY', 'Calendar', 'box', (250, 250, 250), (230, 60, 60), (60, 60, 60), 'MON', False, 'admire', 'spam', '', "IT'S FRIDAY NOW."),
    ('envelope', 'SENDING A LETTER', 'Letter', 'box', (250, 240, 220), (230, 80, 80), None, 'MAIL', False, 'admire', 'launch', '', 'DELIVERED.'),
    ('snowglobe', 'SNOW GLOBE', 'Snow Globe', 'round', (200, 230, 250), (120, 90, 60), None, '', False, 'admire', 'spam', '', 'BLIZZARD.'),
    ('trafficcone', 'TRAFFIC CONE', 'Traffic Cone', 'hat', (255, 120, 40), (255, 255, 255), None, '', False, 'admire', 'wear', 'CONE HAT!', 'UNDER CONSTRUCTION.'),
    ('piggybank', 'PIGGY BANK', 'Piggy Bank', 'round', (255, 160, 190), (255, 140, 170), None, '', False, 'admire', 'explode', 'JACKPOT!', 'BROKE AGAIN.'),
    ('dice', 'BOARD GAME NIGHT', 'Dice', 'box', (250, 250, 250), (250, 250, 250), (40, 40, 40), '6', False, 'admire', 'spam', '', 'ALWAYS SIX.'),
    ('cube', 'PUZZLE CUBE', 'Puzzle Cube', 'box', (230, 60, 60), (60, 120, 230), (250, 200, 50), '', False, 'admire', 'spam', '', 'SOLVED. (NOT REALLY.)'),
    ('sunflower', 'SUNFLOWER', 'Sunflower', 'round', (250, 200, 40), (120, 80, 40), None, '', False, 'admire', 'giant', 'GIANT SUNFLOWER!', 'PHOTOSYNTHESIS.'),
    ('cloud', 'RAINY CLOUD', 'Cloud', 'round', (210, 215, 230), None, None, '', False, 'admire', 'float', 'CLOUD NINE!', 'HEAD IN THE CLOUDS.'),
    ('wand', 'MAGIC WAND', 'Magic Wand', 'stick', (250, 220, 80), (255, 240, 140), None, '', False, 'admire', 'color', 'MAGIC MODE!', 'SPARKLY.'),
    ('rocket', 'TOY ROCKET', 'Rocket', 'stick', (250, 250, 250), (230, 60, 60), (60, 120, 230), '', False, 'admire', 'float', 'LIFT OFF!', 'HOUSTON?'),
    ('telescope', 'STARGAZING', 'Telescope', 'stick', (90, 90, 120), (60, 60, 80), None, '', False, 'admire', 'spam', '', 'SAW EVERYTHING.'),
    ('frisbee', 'FRISBEE', 'Frisbee', 'disc', (60, 200, 150), (80, 220, 170), None, '', False, 'admire', 'launch', '', 'CAUGHT IT. WITH FACE.'),
    ('football', 'FOOTBALL', 'Football', 'round', (140, 80, 40), None, (255, 255, 255), '', False, 'admire', 'launch', '', 'TOUCHDOWN?'),
    ('soccer', 'SOCCER BALL', 'Soccer Ball', 'round', (250, 250, 250), None, (40, 40, 40), '', False, 'admire', 'launch', '', 'GOAL... ISH.'),
    ('golf', 'GOLF BALL', 'Golf Ball', 'round', (250, 250, 250), None, (220, 220, 220), '', False, 'admire', 'launch', '', 'HOLE IN ONE.'),
    ('puck', 'HOCKEY PUCK', 'Hockey Puck', 'disc', (40, 40, 45), (60, 60, 70), None, '', False, 'admire', 'launch', '', 'SLAP SHOT.'),
    ('pingpong', 'PING PONG', 'Ping Pong', 'round', (255, 160, 60), None, None, '', False, 'admire', 'spam', '', 'RALLY x500.', None, 30),
    ('kettlebell', 'KETTLEBELL', 'Kettlebell', 'round', (50, 50, 60), (70, 70, 80), None, '', False, 'admire', 'giant', 'TOO HEAVY!', 'GAINS?'),
    ('trumpet', 'TRUMPET PRACTICE', 'Trumpet', 'stick', (250, 200, 60), (250, 210, 80), None, '', False, 'admire', 'explode', 'TOOT!', 'WOKE THE CITY.'),
    ('radio', 'RADIO', 'Radio', 'box', (90, 90, 110), (200, 200, 210), (40, 40, 40), 'FM', False, 'admire', 'spam', '', 'MAX VOLUME.'),
    ('tablet', 'SCROLLING', 'Tablet', 'box', (40, 40, 50), (90, 160, 230), (255, 255, 255), '', False, 'admire', 'spam', '', 'SCROLLED THE INTERNET.', None, 100),
    ('lightbulb', 'CHANGING A LIGHT BULB', 'Light Bulb', 'round', (255, 240, 150), (200, 200, 210), None, '', False, 'admire', 'explode', 'BRIGHT IDEA!', 'GENIUS.'),
    ('watergun', 'WATER GUN', 'Water Gun', 'box', (60, 160, 240), (250, 200, 60), None, '', False, 'admire', 'explode', 'SOAKED!', 'SPLASH ZONE.'),
    ('towel', 'SPA DAY', 'Towel', 'box', (120, 200, 230), (250, 250, 250), None, 'SPA', False, 'admire', 'wear', 'TOWEL TURBAN!', 'RELAXED. VERY.'),
    ('slime', 'PLAYING WITH SLIME', 'Slime', 'round', (130, 230, 90), None, None, '', False, 'admire', 'color', 'SLIME TIME!', 'STICKY.'),
    ('glitter', 'GLITTER', 'Glitter', 'bottle', (240, 180, 250), (250, 250, 250), (255, 255, 255), 'GLITTER', False, 'admire', 'explode', 'GLITTER BOMB!', 'FOREVER SHINY.'),
    ('popper', 'PARTY POPPER', 'Party Popper', 'cone', (250, 90, 140), (250, 220, 80), (80, 180, 250), '', False, 'admire', 'explode', 'SURPRISE!', 'CELEBRATED MYSELF.'),
    ('snowball', 'SNOWBALL', 'Snowball', 'round', (245, 250, 255), None, None, '', False, 'admire', 'launch', '', 'BRRR.'),
    ('wizardhat', 'WIZARD HAT', 'Wizard Hat', 'hat', (70, 50, 140), (90, 70, 170), (250, 220, 80), '', False, 'admire', 'wear', 'WIZARD MODE!', 'MAGIC? MAYBE.'),
    ('crown', 'GOLDEN CROWN', 'Crown', 'crown', (250, 200, 50), (255, 220, 90), (230, 60, 90), '', False, 'admire', 'wear', 'KING MODE!', 'BOW DOWN.'),
    ('xylophone', 'XYLOPHONE', 'Xylophone', 'box', (230, 90, 90), (250, 200, 60), (60, 160, 230), '', False, 'admire', 'spam', '', 'SYMPHONY.', None, 5),
    ('tambourine', 'TAMBOURINE', 'Tambourine', 'disc', (250, 220, 150), (200, 150, 90), (250, 250, 250), '', False, 'admire', 'spam', '', 'JINGLE JINGLE.'),
    ('maracas', 'MARACAS', 'Maracas', 'stick', (250, 90, 90), (250, 200, 60), None, '', False, 'admire', 'spam', '', 'SHAKE IT.'),
    ('cowbell', 'COWBELL', 'Cowbell', 'cup', (200, 200, 210), (150, 150, 160), None, '', False, 'admire', 'spam', '', 'MORE COWBELL.'),
    ('yogaball', 'YOGA BALL', 'Yoga Ball', 'round', (120, 90, 220), None, None, '', False, 'admire', 'giant', 'GIANT BALL!', 'BOUNCY.'),
    ('balloonanimal', 'BALLOON DOG', 'Balloon Dog', 'round', (60, 180, 240), (60, 180, 240), None, '', False, 'admire', 'float', 'UP UP AWAY!', 'GOOD BOY.'),
    ('magnet', 'BIG MAGNET', 'Magnet', 'cone', (220, 50, 50), (200, 200, 210), None, '', False, 'admire', 'launch', '', 'ATTRACTIVE.'),
    ('alarmclock2', 'SNOOZE BUTTON', 'Snooze', 'round', (90, 160, 230), (250, 250, 250), None, '', False, 'admire', 'spam', '', 'FIVE MORE MINUTES.', None, 5),
    ('keyboard', 'TYPING', 'Keyboard', 'box', (60, 60, 70), (200, 200, 210), (40, 40, 40), 'ABC', False, 'admire', 'spam', '', '1000 WORDS PER MINUTE.', None, 50),
    ('handfan', 'HAND FAN', 'Hand Fan', 'cone', (250, 120, 160), (250, 200, 220), None, '', False, 'admire', 'float', 'TOO MUCH BREEZE!', 'AIRBORNE.'),
    ('megaphone', 'MEGAPHONE', 'Megaphone', 'cone', (250, 200, 50), (250, 250, 250), None, '', False, 'admire', 'explode', 'HELLO?!', 'INDOOR VOICE.'),
    ('tent', 'CAMPING', 'Tent', 'hat', (90, 170, 90), (110, 190, 110), None, '', False, 'admire', 'giant', 'GIANT TENT!', 'GLAMPING.'),
    ('lantern', 'PAPER LANTERN', 'Lantern', 'round', (255, 140, 60), (230, 60, 50), None, '', False, 'admire', 'float', 'LANTERN FLIGHT!', 'GLOWING UP.'),
    ('sock', 'LOST SOCK', 'Sock', 'stick', (240, 90, 90), (250, 250, 250), None, '', False, 'admire', 'wear', 'SOCK HAT!', 'FOUND IT.'),
    ('mug', 'WORLD BEST MUG', 'Mug', 'cup', (250, 250, 250), (230, 80, 80), None, '', False, 'admire', 'wear', 'MUG HAT!', 'WORLD BEST HAT.'),
    ('present', 'SECRET SANTA', 'Present', 'box', (60, 160, 90), (230, 50, 60), (250, 250, 250), '', False, 'admire', 'giant', 'GIANT PRESENT!', 'IT WAS SOCKS.'),
    ('bell', 'DESK BELL', 'Desk Bell', 'cup', (250, 200, 60), (200, 200, 210), None, '', False, 'admire', 'spam', '', 'SERVICE?!', None, 5),
    ('stapler', 'STAPLER', 'Stapler', 'box', (220, 50, 50), (40, 40, 50), None, '', False, 'admire', 'spam', '', 'STAPLED EVERYTHING.'),
    ('plantmister', 'PLANT MISTER', 'Plant Mister', 'bottle', (120, 200, 160), (60, 60, 70), (255, 255, 255), 'MIST', False, 'admire', 'color', 'PHOTOSYNTHESIS!', 'I AM A PLANT NOW.'),
]

register_factory(FROWS)

# 2026-10-17 (kullanıcı: Bloop'ta günde 2 uzun bölüm, eşsiz) → 120 yeni durum; havuz ~307
FROWS2 = [
    ('kiwi', 'EATING A KIWI', 'Kiwi', 'round', (110, 170, 60), (82, 127, 45), None, '', True, 'use', 'gulp_all', 'KIWI CRUSH!', 'FUZZY FEAST.'),
    ('mango', 'MANGO TIME', 'Mango', 'round', (250, 180, 40), (187, 135, 30), None, '', True, 'use', 'color', 'MANGO MODE!', 'GOLDEN BLOOP.'),
    ('peach', 'A JUICY PEACH', 'Peach', 'round', (250, 170, 130), (187, 127, 97), None, '', True, 'use', 'juggle', 'PEACH JUGGLE!', 'JUST PEACHY.'),
    ('plum', 'PLUM SNACK', 'Plum', 'round', (120, 50, 110), (90, 37, 82), None, '', True, 'use', 'stack', 'PLUM TOWER!', 'PLUM PERFECT.'),
    ('blueberry', 'BLUEBERRIES', 'Blueberry', 'round', (60, 80, 170), (45, 60, 127), None, '', True, 'use', 'color', 'BLUE BLOOP!', 'BERRY BLUE.'),
    ('pineapple', 'PINEAPPLE', 'Pineapple', 'cone', (240, 200, 60), (180, 150, 45), None, '', True, 'use', 'wear', 'PINEAPPLE HAT!', 'TROPICAL KING.'),
    ('lime', 'SQUEEZING A LIME', 'Lime', 'round', (130, 200, 60), (97, 150, 45), None, '', True, 'use', 'explode', 'LIME BLAST!', 'SOUR POWER.'),
    ('radish', 'A RADISH', 'Radish', 'round', (220, 60, 90), (165, 45, 67), None, '', True, 'use', 'launch', 'RADISH ROCKET!', 'ROOT TO ORBIT.'),
    ('potato', 'BAKED POTATO', 'Potato', 'round', (200, 160, 100), (150, 120, 75), None, '', True, 'use', 'giant', 'MEGA POTATO!', 'COUCH POTATO.'),
    ('tomato', 'A RIPE TOMATO', 'Tomato', 'round', (230, 50, 40), (172, 37, 30), None, '', True, 'use', 'explode', 'SPLAT!', 'KETCHUP LATER.'),
    ('cucumber', 'CUCUMBER SLICES', 'Cucumber', 'disc', (120, 190, 90), (90, 142, 67), None, '', True, 'use', 'wear', 'SPA DAY!', 'SO RELAXED.'),
    ('broccoli', 'BROCCOLI', 'Broccoli', 'cone', (60, 150, 60), (45, 112, 45), None, '', True, 'use', 'giant', 'TREE OF VEGGIES!', 'ATE THE FOREST.'),
    ('onion', 'CHOPPING AN ONION', 'Onion', 'round', (230, 200, 170), (172, 150, 127), None, '', True, 'use', 'spin', 'ONION SPIN!', 'NOT CRYING. YOU ARE.'),
    ('garlicbread', 'GARLIC BREAD', 'Garlic Bread', 'stick', (230, 200, 140), (172, 150, 105), None, '', True, 'use', 'gulp_all', 'GARLIC STORM!', 'NO VAMPIRES TODAY.'),
    ('muffin', 'BLUEBERRY MUFFIN', 'Muffin', 'cup', (180, 120, 70), (135, 90, 52), None, '', True, 'use', 'stack', 'MUFFIN STACK!', 'MUFFIN TOP.'),
    ('waffle', 'WAFFLES', 'Waffle', 'box', (230, 180, 90), (172, 135, 67), None, '', True, 'use', 'stack', 'WAFFLE WALL!', 'SYRUP FLOOD.'),
    ('crepe', 'CREPES', 'Crepe', 'disc', (240, 210, 160), (180, 157, 120), None, '', True, 'use', 'spin', 'CREPE SPIN!', 'FLIPPED IT.'),
    ('burrito', 'BURRITO', 'Burrito', 'stick', (230, 200, 140), (172, 150, 105), None, '', True, 'use', 'giant', 'MEGA BURRITO!', 'WRAPPED FOREVER.'),
    ('dumpling', 'DUMPLINGS', 'Dumpling', 'round', (245, 240, 225), (183, 180, 168), None, '', True, 'use', 'juggle', 'DUMPLING JUGGLE!', 'STEAMY SKILLS.'),
    ('ramen', 'INSTANT RAMEN', 'Ramen', 'cup', (240, 90, 60), (180, 67, 45), None, '', True, 'use', 'gulp_all', 'SLURP STORM!', 'ONE NOODLE LEFT.'),
    ('curry', 'CURRY NIGHT', 'Curry', 'cup', (230, 160, 40), (172, 120, 30), None, '', True, 'use', 'color', 'SPICY GLOW!', 'TOO HOT.'),
    ('omelet', 'OMELET', 'Omelet', 'disc', (250, 220, 90), (187, 165, 67), None, '', True, 'use', 'launch', 'FLIP TO SPACE!', 'BREAKFAST ORBIT.'),
    ('bacon', 'BACON STRIPS', 'Bacon', 'stick', (200, 80, 60), (150, 60, 45), None, '', True, 'use', 'gulp_all', 'SIZZLE SIZZLE!', 'BACON FOREVER.'),
    ('sausage', 'SAUSAGES', 'Sausage', 'stick', (180, 90, 60), (135, 67, 45), None, '', True, 'use', 'juggle', 'SAUSAGE SHOW!', 'GRILL MASTER.'),
    ('cheesecake', 'CHEESECAKE', 'Cheesecake', 'box', (250, 240, 210), (187, 180, 157), None, '', True, 'use', 'giant', 'CHEESECAKE PALACE!', 'ONE SLICE? NO.'),
    ('brownie', 'BROWNIES', 'Brownie', 'box', (110, 70, 40), (82, 52, 30), None, '', True, 'use', 'stack', 'BROWNIE BRICKS!', 'CHOCOLATE HOUSE.'),
    ('macaron', 'MACARONS', 'Macaron', 'disc', (240, 170, 200), (180, 127, 150), None, '', True, 'use', 'color', 'PASTEL BLOOP!', 'FANCY NOW.'),
    ('caramelapple', 'CARAMEL APPLE', 'Caramel Apple', 'round', (200, 130, 50), (150, 97, 37), None, '', True, 'use', 'hide', 'WHERE IS IT?', 'STUCK TO MY FACE.'),
    ('granola', 'GRANOLA BAR', 'Granola Bar', 'stick', (190, 150, 90), (142, 112, 67), None, '', True, 'use', 'launch', 'GRANOLA ROCKET!', 'HEALTHY? NOPE.'),
    ('chocolate', 'CHOCOLATE BAR', 'Chocolate', 'box', (100, 60, 40), (75, 45, 30), None, '', True, 'use', 'gulp_all', 'CHOCOLATE RAIN!', 'MELTED. HAPPY.'),
    ('candycane', 'CANDY CANE', 'Candy Cane', 'stick', (230, 60, 60), (172, 45, 45), None, '', True, 'use', 'spin', 'CANDY CYCLONE!', 'MINTY DIZZY.'),
    ('jellybean', 'JELLY BEANS', 'Jelly Beans', 'round', (200, 80, 180), (150, 60, 135), None, '', True, 'use', 'explode', 'BEAN BOMB!', 'RAINBOW MESS.'),
    ('licorice', 'LICORICE', 'Licorice', 'stick', (60, 40, 40), (45, 30, 30), None, '', True, 'use', 'wear', 'LICORICE MUSTACHE!', 'VERY DISTINGUISHED.'),
    ('pudding', 'PUDDING CUP', 'Pudding', 'cup', (240, 200, 120), (180, 150, 90), None, '', True, 'use', 'float', 'PUDDING FLIGHT!', 'WOBBLY CLOUD.'),
    ('yogurt', 'YOGURT', 'Yogurt', 'cup', (250, 250, 245), (187, 187, 183), None, '', True, 'use', 'color', 'YOGURT GLOW!', 'CULTURED NOW.'),
    ('lemonade', 'LEMONADE', 'Lemonade', 'bottle', (250, 230, 90), (187, 172, 67), None, '', True, 'use', 'gulp_all', 'LEMON LAKE!', 'SOUR SMILE.'),
    ('milkshake', 'MILKSHAKE', 'Milkshake', 'cup', (240, 180, 200), (180, 135, 150), None, '', True, 'use', 'float', 'SHAKE CLOUD!', 'BRAIN FREEZE.'),
    ('icedtea', 'ICED TEA', 'Iced Tea', 'bottle', (190, 120, 60), (142, 90, 45), None, '', True, 'use', 'launch', 'TEA ROCKET!', 'STEEPED IN SPACE.'),
    ('kebab', 'KEBAB SKEWER', 'Kebab', 'stick', (190, 110, 60), (142, 82, 45), None, '', True, 'use', 'juggle', 'SKEWER SHOW!', 'MEAT NINJA.'),
    ('springroll', 'SPRING ROLLS', 'Spring Roll', 'stick', (230, 190, 120), (172, 142, 90), None, '', True, 'use', 'stack', 'ROLL TOWER!', 'CRISPY CASTLE.'),
    ('pickle', 'A PICKLE', 'Pickle', 'stick', (110, 160, 60), (82, 120, 45), None, '', True, 'use', 'giant', 'MEGA PICKLE!', 'BIG DILL.'),
    ('olive', 'OLIVES', 'Olive', 'round', (90, 110, 50), (67, 82, 37), None, '', True, 'use', 'launch', 'OLIVE CANNON!', 'OLIVE YOU.'),
    ('peanut', 'PEANUTS', 'Peanuts', 'round', (210, 170, 110), (157, 127, 82), None, '', True, 'use', 'juggle', 'PEANUT PARADE!', 'SHELL SHOCK.'),
    ('cracker', 'CRACKERS', 'Crackers', 'box', (230, 190, 110), (172, 142, 82), None, '', True, 'use', 'explode', 'CRUMB STORM!', 'CRACKED UP.'),
    ('bread', 'A LOAF OF BREAD', 'Bread', 'box', (220, 170, 100), (165, 127, 75), None, '', True, 'use', 'wear', 'BREAD HELMET!', 'TOAST OF THE TOWN.'),
    ('cinnamonroll', 'CINNAMON ROLL', 'Cinnamon Roll', 'disc', (210, 150, 90), (157, 112, 67), None, '', True, 'use', 'spin', 'ROLL ROLL ROLL!', 'SWIRL KING.'),
    ('tortilla', 'TORTILLA CHIPS', 'Tortilla Chips', 'cone', (240, 200, 90), (180, 150, 67), None, '', True, 'use', 'hide', 'CHIP DISGUISE!', 'NOBODY SAW ME.'),
    ('apricot', 'APRICOTS', 'Apricot', 'round', (250, 170, 80), (187, 127, 60), None, '', True, 'use', 'float', 'FLOATING FRUIT!', 'APRI-COOL.'),
    ('fig', 'FIGS', 'Fig', 'round', (120, 70, 110), (90, 52, 82), None, '', True, 'use', 'hide', 'FIG-URE IT OUT.', 'HIDDEN SNACK.'),
    ('papaya', 'PAPAYA', 'Papaya', 'round', (250, 150, 60), (187, 112, 45), None, '', True, 'use', 'color', 'PAPAYA PAINT!', 'TROPICAL DRIP.'),
    ('beanie', 'NEW BEANIE', 'Beanie', 'hat', (60, 120, 200), (45, 90, 150), None, '', False, 'admire', 'wear', 'BEANIE BOSS!', 'COZY FOREVER.'),
    ('cowboyhat', 'COWBOY HAT', 'Cowboy Hat', 'hat', (170, 120, 70), (127, 90, 52), None, '', False, 'admire', 'wear', 'YEEHAW!', 'SHERIFF BLOOP.'),
    ('tiara', 'SPARKLY TIARA', 'Tiara', 'crown', (240, 200, 230), (180, 150, 172), None, '', False, 'admire', 'wear', 'ROYAL BLOOP!', 'BOW BEFORE ME.'),
    ('sweatband', 'SWEATBAND', 'Sweatband', 'disc', (230, 60, 60), (172, 45, 45), None, '', False, 'admire', 'wear', 'WORKOUT MODE!', 'SWEATED ONCE.'),
    ('scarf', 'WINTER SCARF', 'Scarf', 'stick', (200, 60, 80), (150, 45, 60), None, '', False, 'admire', 'wear', 'SCARF CAPE!', 'SUPER COZY.'),
    ('bowtie', 'BOW TIE', 'Bow Tie', 'disc', (60, 60, 120), (45, 45, 90), None, '', False, 'admire', 'wear', 'VERY FANCY!', 'BUSINESS BLOOP.'),
    ('goggles', 'SWIM GOGGLES', 'Goggles', 'disc', (60, 180, 220), (45, 135, 165), None, '', False, 'admire', 'wear', 'DIVE MODE!', 'NO WATER NEEDED.'),
    ('earmuffs', 'EARMUFFS', 'Earmuffs', 'disc', (230, 120, 170), (172, 90, 127), None, '', False, 'admire', 'wear', 'WHAT? WHAT?!', 'TOTAL SILENCE.'),
    ('rainboots', 'RAIN BOOTS', 'Rain Boots', 'box', (240, 200, 40), (180, 150, 30), None, '', False, 'admire', 'wear', 'BOOT HAT!', 'WRONG END.'),
    ('mitten', 'MITTENS', 'Mittens', 'cup', (220, 80, 80), (165, 60, 60), None, '', False, 'admire', 'wear', 'MITTEN EARS!', 'WARM HEAD.'),
    ('whistle', 'A WHISTLE', 'Whistle', 'cup', (200, 200, 210), (150, 150, 157), None, '', False, 'admire', 'spam', '', 'TWEEEET!', None, 5),
    ('bikehorn', 'BIKE HORN', 'Bike Horn', 'cup', (240, 200, 60), (180, 150, 45), None, '', False, 'admire', 'spam', '', 'HONK HONK!', None, 5),
    ('clickpen', 'CLICKY PEN', 'Clicky Pen', 'stick', (60, 120, 220), (45, 90, 165), None, '', False, 'admire', 'spam', '', 'CLICK x1000.', None, 5),
    ('stopwatch', 'STOPWATCH', 'Stopwatch', 'disc', (220, 220, 230), (165, 165, 172), None, '', False, 'admire', 'spam', '', 'TIME IS MINE.', None, 5),
    ('calculator', 'CALCULATOR', 'Calculator', 'box', (60, 60, 70), (45, 45, 52), None, '', False, 'admire', 'spam', '', 'ERROR ERROR.', None, 5),
    ('lightswitch', 'LIGHT SWITCH', 'Light Switch', 'box', (240, 240, 235), (180, 180, 176), None, '', False, 'admire', 'spam', '', 'DISCO HOUSE.', None, 5),
    ('bubblewrap', 'BUBBLE WRAP', 'Bubble Wrap', 'box', (200, 230, 250), (150, 172, 187), None, '', False, 'admire', 'spam', '', 'POP POP POP!', None, 5),
    ('squeakytoy', 'SQUEAKY TOY', 'Squeaky Toy', 'round', (250, 120, 150), (187, 90, 112), None, '', False, 'admire', 'spam', '', 'SQUEAK SYMPHONY.', None, 5),
    ('typewriter', 'TYPEWRITER', 'Typewriter', 'box', (90, 90, 100), (67, 67, 75), None, '', False, 'admire', 'spam', '', 'NOVEL DONE. ALL Z.', None, 5),
    ('metronome', 'METRONOME', 'Metronome', 'cone', (150, 100, 60), (112, 75, 45), None, '', False, 'admire', 'spam', '', 'TICK TICK TICK.', None, 5),
    ('glowstick', 'GLOW STICK', 'Glow Stick', 'stick', (90, 240, 150), (67, 180, 112), None, '', False, 'admire', 'color', 'GLOW MODE!', 'NIGHT LIGHT.'),
    ('pinata', 'PINATA', 'Pinata', 'round', (240, 140, 40), (180, 105, 30), None, '', False, 'admire', 'explode', 'CANDY SKY!', 'BEST PARTY.'),
    ('sparkler', 'SPARKLER', 'Sparkler', 'stick', (250, 220, 90), (187, 165, 67), None, '', False, 'admire', 'color', 'SPARKLE BLOOP!', 'SHINY.'),
    ('lavalamp', 'LAVA LAMP', 'Lava Lamp', 'bottle', (230, 80, 150), (172, 60, 112), None, '', False, 'admire', 'color', 'LAVA MODE!', 'GROOVY.'),
    ('prism', 'GLASS PRISM', 'Prism', 'diamond', (200, 230, 250), (150, 172, 187), None, '', False, 'admire', 'color', 'RAINBOW BLOOP!', 'PURE LIGHT.'),
    ('paintroller', 'PAINT ROLLER', 'Paint Roller', 'stick', (90, 160, 230), (67, 120, 172), None, '', False, 'admire', 'color', 'BLUE EVERYTHING!', 'NEW LOOK.'),
    ('crayon', 'CRAYONS', 'Crayons', 'stick', (240, 80, 60), (180, 60, 45), None, '', False, 'admire', 'color', 'CRAYON BLOOP!', 'MASTERPIECE.'),
    ('kaleidoscope', 'KALEIDOSCOPE', 'Kaleidoscope', 'stick', (180, 90, 200), (135, 67, 150), None, '', False, 'admire', 'spin', 'KALEIDO SPIN!', 'SEEING STARS.'),
    ('fidget', 'FIDGET SPINNER', 'Fidget Spinner', 'disc', (60, 200, 180), (45, 150, 135), None, '', False, 'admire', 'spin', 'MAX SPIN!', 'STILL SPINNING.'),
    ('spintop', 'SPINNING TOP', 'Spinning Top', 'cone', (230, 60, 60), (172, 45, 45), None, '', False, 'admire', 'spin', 'TOP SPEED!', 'DIZZY CHAMP.'),
    ('pinwheel', 'PINWHEEL', 'Pinwheel', 'disc', (240, 200, 60), (180, 150, 45), None, '', False, 'admire', 'spin', 'WIND POWER!', 'HUMAN TURBINE.'),
    ('hulahoop', 'HULA HOOP', 'Hula Hoop', 'disc', (240, 80, 200), (180, 60, 150), None, '', False, 'admire', 'spin', 'HOOP STORM!', 'NEVER STOPPING.'),
    ('juggleballs', 'JUGGLING BALLS', 'Juggling Balls', 'round', (230, 60, 60), (172, 45, 45), None, '', False, 'admire', 'juggle', 'TEN BALLS!', 'CIRCUS READY.'),
    ('puzzlecube', 'PUZZLE CUBE', 'Puzzle Cube', 'box', (230, 60, 60), (172, 45, 45), None, '', False, 'admire', 'juggle', 'CUBE JUGGLE!', 'SOLVED? NO.'),
    ('hackysack', 'HACKY SACK', 'Hacky Sack', 'round', (200, 150, 90), (150, 112, 67), None, '', False, 'admire', 'juggle', 'FOOT SKILLS!', 'NEVER DROPS.'),
    ('bowlingpins', 'BOWLING PINS', 'Bowling Pins', 'bottle', (250, 250, 250), (187, 187, 187), None, '', False, 'admire', 'juggle', 'PIN JUGGLE!', 'STRIKE STYLE.'),
    ('dominoes', 'DOMINOES', 'Dominoes', 'box', (40, 40, 45), (30, 30, 33), None, '', False, 'admire', 'stack', 'DOMINO TOWER!', 'DO NOT SNEEZE.'),
    ('woodblocks', 'WOODEN BLOCKS', 'Wooden Blocks', 'box', (210, 170, 110), (157, 127, 82), None, '', False, 'admire', 'stack', 'BLOCK TOWER!', 'TALLEST EVER.'),
    ('papercups', 'PAPER CUPS', 'Paper Cups', 'cup', (250, 250, 250), (187, 187, 187), None, '', False, 'admire', 'stack', 'CUP PYRAMID!', 'DO NOT TOUCH.'),
    ('crates', 'WOODEN CRATES', 'Crates', 'box', (180, 130, 80), (135, 97, 60), None, '', False, 'admire', 'stack', 'CRATE CASTLE!', 'KING OF CRATES.'),
    ('coins', 'COINS', 'Coins', 'disc', (250, 200, 60), (187, 150, 45), None, '', False, 'admire', 'stack', 'COIN TOWER!', 'RICH-ISH.'),
    ('hatboxes', 'HAT BOXES', 'Hat Boxes', 'box', (230, 130, 170), (172, 97, 127), None, '', False, 'admire', 'stack', 'BOX TOWER!', 'NO HATS INSIDE.'),
    ('boomerang', 'BOOMERANG', 'Boomerang', 'stick', (230, 140, 40), (172, 105, 30), None, '', False, 'admire', 'launch', 'BOOMERANG THROW!', 'IT CAME BACK. TWICE.'),
    ('waterballoon', 'WATER BALLOON', 'Water Balloon', 'round', (90, 170, 240), (67, 127, 180), None, '', False, 'admire', 'launch', 'SPLASH SHOT!', 'EVERYONE IS WET.'),
    ('birdie', 'BADMINTON BIRDIE', 'Birdie', 'cone', (250, 250, 250), (187, 187, 187), None, '', False, 'admire', 'launch', 'BIRDIE TO SPACE!', 'GAME OVER.'),
    ('rubberband', 'RUBBER BAND', 'Rubber Band', 'disc', (230, 170, 90), (172, 127, 67), None, '', False, 'admire', 'launch', 'SNAP SHOT!', 'MISSED EVERYTHING.'),
    ('springtoy', 'TOY SPRING', 'Toy Spring', 'stick', (200, 200, 210), (150, 150, 157), None, '', False, 'admire', 'launch', 'BOING TO THE MOON!', 'STILL BOUNCING.'),
    ('feather', 'A FEATHER', 'Feather', 'stick', (240, 230, 250), (180, 172, 187), None, '', False, 'admire', 'float', 'FEATHER FLIGHT!', 'LIGHT AS AIR.'),
    ('parachute', 'TOY PARACHUTE', 'Parachute', 'hat', (60, 180, 120), (45, 135, 90), None, '', False, 'admire', 'float', 'SKYDIVE!', 'SOFT LANDING.'),
    ('dandelion', 'DANDELION', 'Dandelion', 'stick', (250, 240, 200), (187, 180, 150), None, '', False, 'admire', 'float', 'WISH CLOUD!', 'MAKE A WISH.'),
    ('leaf', 'AUTUMN LEAF', 'Leaf', 'disc', (230, 120, 40), (172, 90, 30), None, '', False, 'admire', 'float', 'LEAF RIDE!', 'FALL SEASON.'),
    ('hotairballoon', 'TOY HOT AIR BALLOON', 'Hot Air Balloon', 'round', (230, 80, 60), (172, 60, 45), None, '', False, 'admire', 'float', 'UP UP AND AWAY!', 'SEE YOU LATER.'),
    ('magnifier', 'MAGNIFYING GLASS', 'Magnifying Glass', 'disc', (200, 220, 240), (150, 165, 180), None, '', False, 'admire', 'giant', 'MEGA EYE!', 'I SEE ALL.'),
    ('beanbag', 'BEAN BAG', 'Bean Bag', 'round', (90, 120, 200), (67, 90, 150), None, '', False, 'admire', 'giant', 'MEGA BEAN BAG!', 'NEVER GETTING UP.'),
    ('plushwhale', 'PLUSH WHALE', 'Plush Whale', 'round', (90, 140, 220), (67, 105, 165), None, '', False, 'admire', 'giant', 'GIANT WHALE!', 'BIG HUG.'),
    ('mushroom', 'A MUSHROOM', 'Mushroom', 'cone', (220, 60, 60), (165, 45, 45), None, '', False, 'admire', 'giant', 'MUSHROOM HOUSE!', 'I LIVE HERE NOW.'),
    ('sandcastle', 'SANDCASTLE', 'Sandcastle', 'cone', (240, 200, 120), (180, 150, 90), None, '', False, 'admire', 'giant', 'SAND PALACE!', 'BEACH KING.'),
    ('spoon', 'A SPOON', 'Spoon', 'stick', (200, 200, 210), (150, 150, 157), None, '', False, 'admire', 'hide', 'SPOON DISGUISE!', 'TOTALLY INVISIBLE.'),
    ('cardboardbox', 'CARDBOARD BOX', 'Cardboard Box', 'box', (200, 160, 110), (150, 120, 82), None, '', False, 'admire', 'hide', 'BOX MODE!', 'YOU SAW NOTHING.'),
    ('newspaper', 'NEWSPAPER', 'Newspaper', 'box', (240, 240, 235), (180, 180, 176), None, '', False, 'admire', 'hide', 'UNDERCOVER!', 'SECRET AGENT.'),
    ('lampshade', 'LAMPSHADE', 'Lampshade', 'cone', (240, 220, 170), (180, 165, 127), None, '', False, 'admire', 'hide', 'LAMP DISGUISE!', 'I AM FURNITURE.'),
    ('sleepmask', 'SLEEP MASK', 'Sleep Mask', 'disc', (120, 90, 180), (90, 67, 135), None, '', False, 'admire', 'hide', 'GOOD NIGHT!', 'DO NOT DISTURB.'),
    ('paperbag', 'PAPER BAG', 'Paper Bag', 'box', (200, 160, 110), (150, 120, 82), None, '', False, 'admire', 'hide', 'BAG HEAD!', 'NEW IDENTITY.'),
    ('flashlight', 'FLASHLIGHT', 'Flashlight', 'stick', (60, 60, 70), (45, 45, 52), None, '', False, 'admire', 'spam', '', 'MORSE CODE CHAOS.', None, 5),
    ('ruler', 'A RULER', 'Ruler', 'stick', (240, 220, 90), (180, 165, 67), None, '', False, 'admire', 'giant', 'MEGA RULER!', 'MEASURED THE SKY.'),
    ('eraser', 'ERASER', 'Eraser', 'box', (240, 150, 170), (180, 112, 127), None, '', False, 'admire', 'explode', 'ERASER BLAST!', 'MISTAKES GONE.'),
    ('gluestick', 'GLUE STICK', 'Glue Stick', 'stick', (230, 230, 240), (172, 172, 180), None, '', False, 'admire', 'hide', 'STUCK TO THE WALL!', 'PART OF THE HOUSE.'),
    ('notebook', 'NOTEBOOK', 'Notebook', 'box', (90, 160, 230), (67, 120, 172), None, '', False, 'admire', 'float', 'PAGE PLANE!', 'HOMEWORK FLEW AWAY.'),
    ('backpack', 'BACKPACK', 'Backpack', 'box', (230, 90, 60), (172, 67, 45), None, '', False, 'admire', 'wear', 'BACKPACK HAT!', 'READY FOR SCHOOL.'),
    ('sleepingbag', 'SLEEPING BAG', 'Sleeping Bag', 'box', (60, 120, 90), (45, 90, 67), None, '', False, 'admire', 'hide', 'BURRITO MODE!', 'NAP FOREVER.'),
]
register_factory(FROWS2, debut0='2026-10-18', per_group=10)

# 2026-11-30 (kullanıcı: yeni sahneler) herkesin tanıdığı günlük eşyalar + Aralık — Ekim hitleri tanıdık eşyalarla açtı
FROWS6 = [
    ('nuggets', 'CHICKEN NUGGETS', 'Nuggets', 'disc', (230, 170, 80), (200, 130, 50), None, '', True, 'use', 'gulp_all', '20 PIECE MEAL!', 'SAUCE? NO.'),
    ('cereal2', 'LATE NIGHT CEREAL', 'Midnight Cereal', 'cup', (80, 140, 230), (255, 230, 120), (250, 250, 250), '', True, 'use', 'color', 'CEREAL MODE!', 'MILK FIRST.'),
    ('energydrink', 'ENERGY DRINK', 'Energy Drink', 'bottle', (40, 200, 90), (20, 20, 25), None, 'ZAP', True, 'use', 'spin', 'MAX VOLTS!', 'NO SLEEP.'),
    ('leftovers', 'FRIDGE LEFTOVERS', 'Leftovers', 'box', (250, 250, 245), (230, 120, 60), None, '', True, 'use', 'gulp_all', 'ALL OF THEM!', 'OOPS.'),
    ('gingerbread', 'GINGERBREAD MAN', 'Gingerbread', 'disc', (190, 110, 55), (250, 250, 250), None, '', True, 'use', 'hide', 'RUN RUN RUN!', 'CAUGHT YOU.'),
    ('eggnog', 'EGGNOG', 'Eggnog', 'cup', (250, 240, 210), (200, 140, 70), None, '', True, 'use', 'color', 'NOG GLOW!', 'HO HO HO.'),
    ('chargercable', 'PHONE CHARGER', 'Phone Charger', 'stick', (250, 250, 250), (60, 60, 70), None, '', False, 'use', 'spin', '1% BATTERY!', '100% ME.'),
    ('wifi', 'WIFI ROUTER', 'Wifi Router', 'box', (250, 250, 250), (60, 200, 120), None, 'WIFI', False, 'admire', 'spin', 'FULL BARS!', 'CONNECTED.'),
    ('airfryer', 'AIR FRYER', 'Air Fryer', 'box', (40, 40, 45), (255, 140, 40), None, '', False, 'use', 'explode', 'AIR FRY ALL!', 'CRISPY.'),
    ('hoodie', 'COMFY HOODIE', 'Hoodie', 'hat', (120, 120, 140), (250, 250, 250), None, '', False, 'use', 'wear', 'HOOD UP!', 'MINE NOW.'),
    ('slippers', 'FUZZY SLIPPERS', 'Slippers', 'box', (255, 190, 210), (250, 250, 250), None, '', False, 'use', 'launch', 'ZOOM ZOOM!', 'SO COMFY.'),
    ('vacuum2', 'ROBOT VACUUM', 'Robot Vacuum', 'disc', (50, 50, 60), (60, 200, 240), None, '', False, 'admire', 'launch', 'RIDE IT!', 'CLEAN!'),
    ('selfiestick', 'SELFIE STICK', 'Selfie Stick', 'stick', (40, 40, 48), (250, 250, 250), None, '', False, 'use', 'spam', '', '1000 PICS.'),
    ('snowman', 'MINI SNOWMAN', 'Snowman', 'stack', (250, 250, 255), (255, 140, 40), (40, 40, 48), '', False, 'admire', 'giant', 'MEGA SNOWMAN!', 'FROSTY.'),
    ('ornament', 'CHRISTMAS ORNAMENT', 'Ornament', 'round', (220, 40, 60), (250, 210, 60), None, '', False, 'admire', 'juggle', 'JUGGLE TIME!', 'CAREFUL.'),
    ('giftbox', 'WRAPPING A GIFT', 'Gift Box', 'box', (60, 160, 90), (230, 40, 60), None, '', False, 'use', 'stack', 'GIFT MOUNTAIN!', 'TAPE!'),
    ('waterbottle', 'WATER BOTTLE', 'Water Bottle', 'bottle', (90, 170, 240), (250, 250, 250), None, '', True, 'use', 'float', 'HYDRATED!', '8 LITERS.'),
    ('sock2', 'MISMATCHED SOCKS', 'Socks', 'box', (255, 120, 60), (60, 140, 230), None, '', False, 'use', 'wear', 'SOCK FASHION!', 'ICONIC.'),
]
register_factory(FROWS6, debut0='2026-12-01', per_group=4)

def total(plan=None):
    p = plan or PLAN
    if p.get('format') == 'day':
        return INTRO + DAYSEG * len(p['gags']) + OUTRO
    return INTRO + GAG * len(p['gags']) + OUTRO


# ---------------------------------------------------------------- kare
def finish_panel(p, shake, gt, dim):
    z = 1.15; cx, cy = L(560), L(470)
    dx = math.sin(gt * 90) * shake * S if shake > 0.5 else 0.0
    dy = math.cos(gt * 77) * shake * S if shake > 0.5 else 0.0
    p = p.transform(p.size, Image.AFFINE, (1 / z, 0, cx - p.width / 2 / z + dx, 0, 1 / z, cy - p.height / 2 / z + dy), resample=Image.BILINEAR)
    p = p.convert('RGB').reduce(S)
    if dim: p = ImageEnhance.Brightness(p).enhance(0.55)
    return p


def outro_panel(v, gt):
    img = bg(GAGS[PLAN['gags'][0]]['wall'], v)
    if v == 'N':
        cy = GY - 26 - R
        draw_char(img, CX, GY, dict(t=gt, eyes='happy', mouth='open', mo=0.5,
                                    hands=[None, (CX + R + 40 + math.sin(gt * 12) * 25, cy - 40)]))
    else:
        draw_char(img, CX, GY, dict(t=gt, eyes='crazy', brow='angry', mouth='grin', look=(-0.2, 0.3)))
        put_rot(img, hammer_spr(300), HPIV[0], HPIV[1], 25 + math.sin(gt * 2) * 3)
        hand(img, HPIV)
    return img


def cold():
    """2027-01-01 (Analytics: gösterilenlerin ~yarısı ilk anda kaydırıyor): açılış = videonun sonraki bir durumunun en çılgın anı,
    sesiyle. Döner: (durum anahtarı, o anın başlangıç saniyesi). Dizide None (kendi açılış cümlesi var)."""
    if SER or not PLAN.get('cold', 1): return None
    best = None
    for key in PLAN['gags'][1:]:   # ilk durum olmasın: hemen ardından tekrar ederdi
        ts = [ev[0] for ev in GAGS[key]['P'] if ev[1] in LOUD_EV and 0.5 < ev[0] < NDUR]
        if ts: best = (key, ts[-1])
    if best is None: best = (PLAN['gags'][-1], NDUR * 0.6)
    return best[0], max(0.0, min(best[1] - 0.35, NDUR - INTRO))


def render_day(i):
    """Tek ekran: üstte saat kartı + durum adı, ortada tek büyük panel, altta kaos ölçeri."""
    T = i / FPS
    gags = [GAGS[k] for k in PLAN['gags']]; n = len(gags); name = CHAR['name'].upper()
    frame = Image.new('RGB', (W, H), (24, 20, 38))
    py = 350; Z = 1.22; ph2 = int(PH * Z)
    paste = frame.paste
    def big(p, xy):  # tek panel daha büyük: 1.22x ölçek, yanlardan kırp
        p = p.resize((int(W * Z), ph2), Image.LANCZOS)
        paste(p.crop(((p.width - W) // 2, 0, (p.width - W) // 2 + W, ph2)), xy)
    frame.paste = big
    end = INTRO + DAYSEG * n
    if T < INTRO:
        c = cold()
        if c:
            g = GAGS[c[0]]; img = bg(g['wall'], 'P'); sh = g['fn'](img, 'P', c[1] + T, T)
        else:
            img = bg(gags[0]['wall'], 'N'); gags[0]['fn'](img, 'N', -1, T); sh = 0
        frame.paste(finish_panel(img, sh, T, False), (0, py))
        top, sub, tstart, k = f"{name}'S DAY", 'WHAT COULD GO WRONG?', -1.0 if c else 0.0, -1
    elif T < end:
        k = int((T - INTRO) // DAYSEG); gl = T - INTRO - k * DAYSEG; g = gags[k]
        SPEAKER[0] = 'P'
        img = bg(g['wall'], 'P'); sh = g['fn'](img, 'P', gl - 0.2, T)
        SPEAKER[0] = None
        frame.paste(finish_panel(img, sh, T, False), (0, py))
        top, sub, tstart = DAY_TIMES.get(n, DAY_TIMES[4])[min(k, 3)], g['title'], INTRO + k * DAYSEG
    else:
        SPEAKER[0] = 'P'; frame.paste(finish_panel(outro_panel('P', T), 0, T, False), (0, py)); SPEAKER[0] = None
        top, sub, tstart, k = f'RATE {name}\'S DAY', 'COMMENT 1-10!', end, n
    frame.paste = paste
    d = ImageDraw.Draw(frame)
    put_text_px(frame, top, W // 2, 140, 120, (255, 230, 60), scale=back(seg(T, tstart, tstart + 0.25)), rot=-3, max_w=1000)
    put_text_px(frame, sub, W // 2, 275, 64, (255, 255, 255), scale=back(seg(T, tstart + 0.1, tstart + 0.35)), max_w=1030)
    d.rectangle([0, py - 6, W, py], fill=DARK); d.rectangle([0, py + ph2, W, py + ph2 + 6], fill=DARK)
    # kaos ölçeri: her durumla dolar
    y0 = py + ph2 + 90
    put_text_px(frame, 'CHAOS METER', W // 2, y0, 52, (255, 255, 255))
    fill = 0.0 if k < 0 else min(1.0, (k + seg(T, tstart, tstart + 0.6) if k < n else n) / n)
    d.rounded_rectangle([120, y0 + 50, W - 120, y0 + 110], radius=30, fill=(50, 40, 70), outline=DARK, width=5)
    if fill > 0.02:
        d.rounded_rectangle([126, y0 + 56, 126 + int((W - 252) * fill), y0 + 104], radius=24,
                            fill=lerpc((90, 220, 120), (240, 60, 60), fill))
    return frame


def render_frame(i):
    return render_frame_raw(i)


def render_frame_raw(i):
    if PLAN.get('format') == 'day':
        return render_day(i)
    T = i / FPS
    gags = [GAGS[k] for k in PLAN['gags']]
    A, B, Q = FORMATS[PLAN['format']]
    frame = Image.new('RGB', (W, H), (24, 20, 38))
    if T < INTRO:
        title = f'{A} VS {B}'; tstart = 0.0; g = gags[0]
        if SER: title = f"{SER[0]['name'].upper()} - EP {PLAN['ep']}"
        c = cold()
        if c: g = GAGS[c[0]]; tstart = -1.0   # yazı ilk karede tam
        for v, y in (('N', TOP), ('P', TOP + PH)):
            img = bg(g['wall'], v); sh = g['fn'](img, v, c[1] + T if c else -1, T); frame.paste(finish_panel(img, sh if c and v == 'P' else 0, T, False), (0, y))
    elif T < INTRO + GAG * len(gags):
        k = int((T - INTRO) // GAG); gl = T - INTRO - k * GAG; g = gags[k]
        title = g['title']; tstart = INTRO + k * GAG
        if SER:   # hikâye cümlesi: önce üst panel, sonra alt panel
            title = SER[1]['beats'][k][gl >= NDUR]; tstart += NDUR * (gl >= NDUR)
        SPEAKER[0] = 'N' if gl < NDUR else None
        img = bg(g['wall'], 'N'); sn = g['fn'](img, 'N', min(gl, NDUR), T)
        frame.paste(finish_panel(img, sn if gl < NDUR else 0, T, gl >= NDUR), (0, TOP))
        SPEAKER[0] = 'P' if gl >= NDUR else None
        img = bg(g['wall'], 'P'); sp = g['fn'](img, 'P', gl - NDUR, T)
        SPEAKER[0] = None
        frame.paste(finish_panel(img, sp, T, gl < NDUR), (0, TOP + PH))
    else:
        title = Q; tstart = INTRO + GAG * len(gags)
        if SER: title = f"SUBSCRIBE FOR EP {PLAN['ep'] + 1}" if PLAN['ep'] < len(SER[0]['eps']) else 'THE END?'
        SPEAKER[0] = 'N'; frame.paste(finish_panel(outro_panel('N', T), 0, T, False), (0, TOP))
        SPEAKER[0] = 'P'; frame.paste(finish_panel(outro_panel('P', T), 0, T, False), (0, TOP + PH))
        SPEAKER[0] = None
    d = ImageDraw.Draw(frame)
    put_text_px(frame, title, W // 2, TOP // 2 + 4, 76, (255, 255, 255), scale=back(seg(T, tstart, tstart + 0.25)), max_w=1030)
    for y0, txt, c in ((TOP, (SER[0]['labels'][0] if SER else f'1. {A}'), (60, 190, 90)), (TOP + PH, (SER[0]['labels'][1] if SER else f'2. {B}'), (225, 50, 60))):
        spr = text_spr(txt, 44, (255, 255, 255))
        d.rounded_rectangle([22, y0 + 22, 22 + spr.width + 28, y0 + 22 + spr.height + 20], radius=16, fill=c, outline=DARK, width=4)
        frame.paste(spr, (36, y0 + 32), spr)
    d.rectangle([0, TOP + PH - 5, W, TOP + PH + 5], fill=DARK)
    d.ellipse([W // 2 - 56, TOP + PH - 56, W // 2 + 56, TOP + PH + 56], fill=(255, 210, 50), outline=DARK, width=6)
    put_text_px(frame, 'VS', W // 2, TOP + PH + 2, 54, (255, 255, 255))
    if T < INTRO and not cold():
        put_text_px(frame, SER[1]['hook'][0] if SER else A, W // 2, TOP + 300, 130, (120, 235, 130), scale=back(seg(T, 0.0, 0.25)), rot=-5, max_w=1000)
        put_text_px(frame, SER[1]['hook'][1] if SER else B, W // 2, TOP + PH + 300, 130, (255, 90, 90), scale=back(seg(T, 0.45, 0.7)), rot=5, max_w=1000)
    elif T >= INTRO + GAG * len(gags):   # kapanış
        tt = T - (INTRO + GAG * len(gags)); s = back(seg(tt, 0.1, 0.4)) * (1 + 0.05 * math.sin(tt * 8))
        put_text_px(frame, SER[1]['cliff'][0] if SER else 'COMMENT', W // 2, TOP + PH - 180, 110, (255, 230, 60), scale=s, rot=-4, max_w=940)
        put_text_px(frame, SER[1]['cliff'][1] if SER else '1 OR 2!', W // 2, TOP + PH + 170, 130, (255, 255, 255), scale=s, rot=4, max_w=940)
    return frame


@lru_cache(2)
def _first_frame(key):
    return render_frame_raw(0)


def render_frame_loop(i):
    """Shorts başa sarar: son 0.45 sn ilk kareye karışır, video kesintisiz dönüyor gibi görünür (tekrar izlenme)."""
    T = i / FPS; tot = total(); f = render_frame_raw(i)
    if T > tot - 0.45:
        f = Image.blend(f, _first_frame(str(PLAN.get('seed'))), seg(T, tot - 0.45, tot))
    return f


def _frame_bytes(i): return render_frame_loop(i).tobytes()


# ---------------------------------------------------------------- ses
rng = np.random.default_rng(1)
def t_arr(d): return np.arange(int(SR * d)) / SR
def noise(d): return rng.uniform(-1, 1, int(SR * d))
def dec(d, k): return np.exp(-t_arr(d) * k)
def lpf(x, k): return np.convolve(x, np.ones(k) / k, mode='same') if k > 1 else x
def bell(d, p=1.0): return np.sin(np.linspace(0, np.pi, int(SR * d))) ** p
def osc(freq, shape='sine'):
    ph = 2 * np.pi * np.cumsum(freq) / SR
    if shape == 'saw': return 2 * ((ph / (2 * np.pi)) % 1) - 1
    return np.sin(ph)
def sweep(f0, f1, d, shape='sine'): return osc(np.geomspace(f0, f1, int(SR * d)), shape)


def sfx(name, dur=None):
    if name == 'pop': x, g = sweep(900, 240, 0.09) * dec(0.09, 35), 0.6
    elif name == 'crunch':
        n = noise(0.18); m = (rng.uniform(0, 1, len(n) // 220 + 1) > 0.45).repeat(220)[:len(n)]
        x, g = lpf(n, 2) * m * dec(0.18, 14), 0.55
    elif name == 'gulp': x, g = sweep(420, 140, 0.16) * bell(0.16), 0.7
    elif name == 'burp':
        s = sweep(95, 70, 0.7, 'saw') * (1 + 0.5 * noise(0.7)); x, g = lpf(s, 18) * bell(0.7, 0.5), 1.0
    elif name == 'ring':
        tt = t_arr(dur); x = (np.sin(2 * np.pi * 1750 * tt) + 0.6 * np.sin(2 * np.pi * 2630 * tt)) * (np.sin(2 * np.pi * 22 * tt) > 0); g = 0.22
    elif name == 'ring_weak':
        x = osc(np.linspace(1500, 1000, int(SR * 0.3))) * (np.sin(2 * np.pi * 18 * t_arr(0.3)) > 0) * dec(0.3, 5); g = 0.12
    elif name == 'click': x, g = np.diff(noise(0.02), prepend=0) * dec(0.02, 200), 0.5
    elif name in ('smash', 'bonk'):
        d = 0.6 if name == 'smash' else 0.35
        th = sweep(110 if name == 'smash' else 160, 40, d) * dec(d, 6)
        nz = lpf(noise(d), 3) * dec(d, 9)
        cl = sum(np.sin(2 * np.pi * f * t_arr(d)) * dec(d, k) for f, k in ((523, 7), (787, 9), (1187, 11)))
        x, g = th + 0.7 * nz + 0.25 * cl, 1.0 if name == 'smash' else 0.85
    elif name in ('whoosh', 'whoosh_s'):
        d = 0.4 if name == 'whoosh' else 0.22; x = lpf(noise(d), 10) * bell(d, 2); g = 0.6 if name == 'whoosh' else 0.3
    elif name == 'squirt': x, g = lpf(noise(0.2), 5) * dec(0.2, 10) + 0.3 * sweep(700, 250, 0.2) * dec(0.2, 15), 0.5
    elif name == 'slurp':
        tt = t_arr(dur); n = lpf(noise(dur), 6) * (0.6 + 0.4 * np.sin(2 * np.pi * 8 * tt))
        s = osc(220 + 70 * np.sin(2 * np.pi * 6 * tt)); x, g = (n * 1.5 + 0.35 * s) * bell(dur, 0.3), 0.55
    elif name == 'ahh':
        tt = t_arr(0.8); f = 170 * (1 - 0.15 * tt / 0.8) + 4 * np.sin(2 * np.pi * 5.5 * tt)
        x, g = lpf(osc(f, 'saw'), 9) * bell(0.8, 0.4), 0.7
    elif name == 'inhale': x, g = lpf(noise(dur), 4) * np.linspace(0, 1, int(SR * dur)) ** 2, 0.6
    elif name == 'blow': x, g = lpf(noise(dur), 12) * bell(dur, 0.5), 0.8
    elif name == 'splat': x, g = sweep(80, 40, 0.5) * dec(0.5, 8) + 3 * lpf(noise(0.5), 20) * dec(0.5, 10), 1.0
    elif name == 'horn':
        tt = t_arr(0.55); x, g = lpf(osc(520 + 30 * np.sin(2 * np.pi * 6 * tt), 'saw'), 5) * bell(0.55, 0.3), 0.3
    elif name == 'clap': x, g = np.diff(noise(0.08), prepend=0) * dec(0.08, 60), 0.45
    elif name == 'sting':
        x = lpf(osc(np.full(int(SR * 0.9), 110.0), 'saw') + osc(np.full(int(SR * 0.9), 55.6), 'saw'), 6) * dec(0.9, 3.5)
        x += 0.5 * np.sin(2 * np.pi * 55 * t_arr(0.9)) * dec(0.9, 3); g = 0.55
    elif name == 'ding':
        x = np.sin(2 * np.pi * 1320 * t_arr(0.9)) * dec(0.9, 5) + 0.4 * np.sin(2 * np.pi * 2640 * t_arr(0.9)) * dec(0.9, 8); g = 0.35
    elif name == 'boing':
        tt = t_arr(0.5); x, g = osc(180 + 300 * tt + 40 * np.sin(2 * np.pi * 18 * tt)) * dec(0.5, 5), 0.4
    elif name == 'yawn':
        tt = t_arr(0.9); f = np.linspace(330, 190, len(tt)) + 6 * np.sin(2 * np.pi * 5 * tt)
        x, g = (osc(f) + 0.3 * lpf(noise(0.9), 8)) * bell(0.9, 0.6), 0.3
    elif name == 'psst': x, g = np.diff(noise(0.25), prepend=0) * dec(0.25, 9), 0.4
    elif name == 'fizz': x, g = np.diff(noise(dur), prepend=0) * (rng.uniform(0, 1, int(SR * dur)) > 0.6) * dec(dur, 1.5), 0.45
    elif name == 'rattle':
        tt = t_arr(dur); x, g = lpf(noise(dur), 3) * (np.sin(2 * np.pi * 15 * tt) > 0.3), 0.45
    elif name == 'lick': x, g = lpf(noise(0.14), 4) * bell(0.14) + 0.4 * sweep(300, 700, 0.14) * bell(0.14), 0.45
    elif name == 'freeze':
        tt = t_arr(1.2); x = sum(np.sin(2 * np.pi * f * (1 - 0.25 * tt / 1.2) * tt) * (0.5 + 0.5 * np.sin(2 * np.pi * (9 + j) * tt))
                                for j, f in enumerate((2100, 2650, 3150, 3700))) * dec(1.2, 2); g = 0.3
    elif name == 'bang': x, g = sweep(150, 40, 0.4) * dec(0.4, 8) + lpf(noise(0.4), 2) * dec(0.4, 14), 1.0
    elif name == 'carve':
        tt = t_arr(0.28); x, g = lpf(noise(0.28), 3) * (0.6 + 0.4 * np.sin(2 * np.pi * 30 * tt)) * bell(0.28), 0.4
    else: raise ValueError(name)
    return x / (np.abs(x).max() + 1e-9) * g


def music(dur, seed):
    rnd = random.Random(seed)
    bpm = rnd.choice([116, 120, 124, 128, 132]); beat = 60 / bpm; key = rnd.randint(-3, 3)
    out = np.zeros(int(SR * dur) + SR)
    def mf(m): return 440 * 2 ** ((m + key - 69) / 12)
    def pluck(f, d, k, bright):
        tt = t_arr(d); return (np.sin(2 * np.pi * f * tt) + bright * np.sin(4 * np.pi * f * tt) + 0.12 * np.sin(6 * np.pi * f * tt)) * np.exp(-tt * k)
    def add(t0, x):
        i0 = int(t0 * SR); out[i0:i0 + len(x)] += x[:max(0, len(out) - i0)]
    prog = rnd.choice([[48, 45, 41, 43], [48, 43, 45, 41], [45, 41, 48, 43], [48, 41, 43, 48]])
    penta = [60, 62, 64, 67, 69, 72, 74, 76]; bright = rnd.uniform(0.2, 0.5)
    motif = [None if rnd.random() < 0.3 else rnd.choice(penta) for _ in range(16)]
    motif2 = [m if (m is None or rnd.random() < 0.6) else rnd.choice(penta) for m in motif]
    for b in range(int(dur / beat) + 1):
        t0 = b * beat; bar = b // 4; root = prog[bar % 4]
        add(t0, 0.9 * pluck(mf(root if b % 2 == 0 else root + 7), 0.35, 7, 0.35))
        if b % 2 == 0: add(t0, 0.8 * sweep(130, 45, 0.18) * dec(0.18, 18))
        else: add(t0, 0.25 * lpf(noise(0.12), 2) * dec(0.12, 30))
        add(t0 + beat / 2, 0.12 * np.diff(noise(0.03), prepend=0) * dec(0.03, 120))
        mot = motif if (bar // 2) % 2 == 0 else motif2
        for h in (0, 1):
            n = mot[(b * 2 + h) % 16]
            if n is not None: add(t0 + h * beat / 2, 0.32 * pluck(mf(n), 0.25, 11, bright))
    out = out[:int(SR * dur)]
    out *= np.clip((dur - t_arr(dur)) / 0.6, 0, 1)
    return out / np.abs(out).max() * 0.22


VOWELS = {'a': (800, 1200), 'e': (500, 1900), 'i': (320, 2300), 'o': (500, 900), 'u': (350, 800)}


def voice_pitch():
    """Karakter başına sabit ses perdesi (Bloop orta, Chonk/Duke/Boris kalın, Mimi/Nova/Luna ince)."""
    keys = list(CAST)
    base = {'chonk': 165, 'duke': 160, 'boris': 165, 'grumbo': 170, 'mimi': 300, 'nova': 290, 'luna': 285, 'pepper': 280,
            'jojo': 290, 'kiki': 275, 'pip': 240}
    return base.get(PLAN.get('cast'), 200 + 9 * (keys.index(PLAN.get('cast', 'bloop')) % 9))


@lru_cache(None)
def load_clip(f):
    with wave.open(f) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float64) / 32768
    nz = np.nonzero(np.abs(x) > 0.02)[0]
    return x[max(0, nz[0] - 200):nz[-1] + 800] if len(nz) else None


@lru_cache(None)
def anime_clips(kind, voice='puck'):
    """Anime ünlemleri: voices/<Ses>/ex/<tür>_<n>.wav (voice_lib), yoksa voices/legacy/<tür>_<n>.wav (ilk kütüphane)."""
    import glob
    files = sorted(glob.glob(os.path.join(HERE, 'voices', voice, 'ex', f'{kind}_*.wav'))) or \
        sorted(glob.glob(os.path.join(HERE, 'voices', 'legacy', f'{kind}_*.wav')))
    return [x for x in (load_clip(f) for f in files) if x is not None]


def line_clip(gag, which):
    """Durum repliği (voices/<Ses>/lines/<durum>_<N|P>.wav); karakterin sesi voice_lines.voices_for ile seçilir."""
    import voice_lines
    v = voice_lines.voices_for(PLAN.get('cast', 'bloop'))[0]
    # 3 varyant (<durum>_<N|P>.wav, ..._N2, ..._N3): mevcut olanlardan videoya göre biri (aynı cümle hep tekrar etmesin)
    cands = [f for f in (os.path.join(HERE, 'voices', v, 'lines', f'{gag}_{which}{suf}.wav') for suf in ('', '2', '3'))
             if os.path.exists(f)]
    up = 1.0
    if not cands and v != 'Puck':   # 2026-10-13: kızların psikopat replikleri (Zephyr/Kore) doğrulanamadı → Puck repliği ince tona
        cands = [f for f in (os.path.join(HERE, 'voices', 'Puck', 'lines', f'{gag}_{which}{suf}.wav') for suf in ('', '2', '3'))
                 if os.path.exists(f)]
        up = 1.22
    if not cands: return None
    f = cands[random.Random(f"{PLAN.get('seed')}-{gag}-{which}").randrange(len(cands))]
    x = load_clip(f)
    if x is None: return None
    r = up * (1.0 + ((sum(map(ord, PLAN.get('cast', 'bloop'))) % 7) - 3) * 0.02)   # karakter başına hafif perde farkı
    x = np.interp(np.arange(0, len(x) - 1, r), np.arange(len(x)), x)
    return x / (np.abs(x).max() + 1e-9) * 0.8


def catch_clip():
    """Karakterin tekrar eden sözü (voice_lines.CATCH): voices/<Ses>/lines/catch_<karakter>.wav."""
    import voice_lines
    f = os.path.join(HERE, 'voices', voice_lines.voices_for(PLAN.get('cast', 'bloop'))[0], 'lines', f"catch_{PLAN.get('cast', 'bloop')}.wav")
    x = load_clip(f) if os.path.exists(f) else None
    return None if x is None else x / (np.abs(x).max() + 1e-9) * 0.8


def anime_voice(kind, pitch, seed=0):
    """Ünlem klibi; karakterin perdesine göre (200 Hz = olduğu gibi) hızlandırılıp inceltilir/kalınlaştırılır."""
    import voice_lines
    ev = voice_lines.voices_for(PLAN.get('cast', 'bloop'))[1]
    clips = anime_clips(kind, ev) or anime_clips({'talk': 'hm', 'yay': 'giggle'}.get(kind, 'hm'), ev)
    if not clips: return None
    x = clips[random.Random(seed).randrange(len(clips))]
    r = min(1.6, max(0.8, pitch / 200))
    x = np.interp(np.arange(0, len(x) - 1, r), np.arange(len(x)), x)
    return x / (np.abs(x).max() + 1e-9) * 0.75


def babble(kind, pitch, seed=0):
    a = anime_voice(kind, pitch, seed)
    return a if a is not None else synth_babble(kind, pitch, seed)


def synth_babble(kind, pitch, seed=0):
    """Anlamsız ama konuşma gibi duyulan karakter sesi (Simlish tarzı): heceler = harmonik toplamı + formant zarfı."""
    rnd = random.Random(seed)
    plan = {'hm': (2, 0.16, 0.9, 1.0), 'giggle': (5, 0.09, 1.5, 1.25), 'yell': (1, 0.32, 1.25, 1.2),
            'yay': (2, 0.2, 1.1, 1.35), 'evil': (6, 0.12, 0.85, 0.9), 'talk': (4, 0.12, 1.0, 1.0)}[kind]
    n_syl, d, loud, up = plan
    out = []
    for j in range(n_syl):
        v = rnd.choice('aeiou') if kind not in ('giggle', 'evil') else ('e' if kind == 'giggle' else 'a')
        f1, f2 = VOWELS[v]
        tt = t_arr(d)
        if kind == 'yay': f0 = pitch * np.linspace(1.0, up * 1.2, len(tt)) if j else pitch * np.ones(len(tt))
        elif kind == 'evil': f0 = pitch * (1.1 - 0.05 * j) * np.ones(len(tt))
        elif kind == 'giggle': f0 = pitch * up * (1 + 0.04 * j) * np.ones(len(tt))
        else: f0 = pitch * (up if j == 0 else rnd.uniform(0.85, 1.15)) * np.linspace(1.05, 0.95, len(tt))
        ph = 2 * np.pi * np.cumsum(f0) / SR
        x = np.zeros(len(tt))
        for h in range(1, 24):
            fh = h * f0.mean()
            a = np.exp(-((fh - f1) / 160) ** 2) + 0.7 * np.exp(-((fh - f2) / 220) ** 2) + 0.15 / h
            x += a * np.sin(h * ph)
        env = np.minimum(1, t_arr(d) / 0.015) * np.minimum(1, (d - t_arr(d)) / 0.05)
        if kind in ('giggle', 'evil'):  # nefesli "h" başı
            x = x * env + 0.25 * lpf(noise(d), 3) * np.exp(-t_arr(d) * 40)
        out.append(x * env)
        out.append(np.zeros(int(SR * (0.03 if kind != 'evil' else 0.05))))
    x = np.concatenate(out)
    return x / (np.abs(x).max() + 1e-9) * 0.42 * loud


LOUD_EV = ('smash', 'bang', 'splat', 'bonk', 'burp', 'freeze', 'sting')


def audio_events():
    """(efektler, sesler): [(t0, dizi)], [(t0, dizi, kim)] — kim: 'N' üst panel / 'P' alt panel (dudak senkronu için)."""
    fx, vox = [], []
    def place(t0, x): fx.append((t0, x))
    def say(t0, x, who='P'):
        if x is not None: vox.append((t0, x, who))
    pv = voice_pitch(); vs = PLAN.get('seed', 1)
    c = cold()
    if c:
        for ev in GAGS[c[0]]['P']:
            if c[1] - 0.05 <= ev[0] < c[1] + INTRO - 0.1: place(max(0.0, ev[0] - c[1]), sfx(ev[1], *ev[2:]))
        say(0.4, babble('yell', pv, vs + 99))
    else:
        for t0 in (0.0, 0.45): place(t0, sfx('pop'))
    if PLAN.get('format') == 'day':
        if not c: say(0.6, catch_clip() if catch_clip() is not None else babble('talk', pv, vs))
        for k, key in enumerate(PLAN['gags']):
            g = GAGS[key]; base = INTRO + k * DAYSEG + 0.2
            place(base - 0.15, sfx('whoosh_s'))
            say(base + 0.05, line_clip(key, 'P') if line_clip(key, 'P') is not None else babble('giggle', pv, vs + k))
            yelled = False
            for ev in g['P']:
                place(base + ev[0], sfx(ev[1], *ev[2:]))
                if ev[1] in LOUD_EV and not yelled and ev[0] > 1.6:
                    say(base + ev[0] + 0.15, babble('yell', pv, vs + 7 * k)); yelled = True
        end = INTRO + DAYSEG * len(PLAN['gags'])
        place(end, sfx('ding')); say(end + 0.5, babble('evil', pv, vs))
    else:
        for k, key in enumerate(PLAN['gags']):
            g = GAGS[key]; base = INTRO + k * GAG
            ln, lp = line_clip(key, 'N'), line_clip(key, 'P')
            say(base + 0.1, ln if ln is not None else babble('hm', pv, vs + k), 'N')
            for ev in g['N']: place(base + ev[0], sfx(ev[1], *ev[2:]))
            say(base + NDUR + 0.1, lp if lp is not None else babble('giggle', pv, vs + 3 * k))
            yelled = False
            for ev in g['P']:
                place(base + NDUR + ev[0], sfx(ev[1], *ev[2:]))
                if ev[1] in LOUD_EV and not yelled and ev[0] > (lp is not None and len(lp) / SR + 0.2 or 0):
                    say(base + NDUR + ev[0] + 0.15, babble('yell', pv, vs + 5 * k)); yelled = True
        end = INTRO + GAG * len(PLAN['gags'])
        place(end, sfx('ding')); say(end + 0.4, babble('yay', pv, vs), 'N'); say(end + 1.3, babble('evil', pv, vs))
    return fx, vox


@lru_cache(4)
def speech_levels(key):
    """Kare başına konuşma genliği {'N': dizi, 'P': dizi} (30 fps)."""
    _, vox = audio_events()
    nf = int(total() * FPS) + 2
    lv = {'N': np.zeros(nf), 'P': np.zeros(nf)}
    hop = SR // FPS
    for t0, x, who in vox:
        k = len(x) // hop
        if k == 0: continue
        rms = np.sqrt((x[:k * hop].reshape(k, hop) ** 2).mean(axis=1))
        i0 = int(round(t0 * FPS))
        seg_ = lv[who][i0:i0 + k]; seg_ += rms[:len(seg_)]
    for w in lv: lv[w] /= (lv[w].max() + 1e-9)
    return lv


SPEAKER = [None]   # render sırasında etkin panelin kimliği ('N'/'P'); None = konuşma yok


def speaking(t):
    w = SPEAKER[0]
    if w is None: return 0.0
    lv = speech_levels(str(PLAN.get('seed')) + PLAN.get('format', '') + PLAN.get('cast', ''))[w]
    i = int(t * FPS)
    return float(lv[i]) if 0 <= i < len(lv) else 0.0


def build_audio(path):
    tot = total(); n = int(SR * tot); mus = music(tot, PLAN['seed'])
    mix = np.zeros(n); vo = np.zeros(n)
    fx, vox = audio_events()
    for t0, x in fx:
        i0 = int(t0 * SR); mix[i0:i0 + len(x)] += x[:max(0, n - i0)]
    for t0, x, _ in vox:   # karakter sesi ayrı izde: müziği bu sırada kısarız
        i0 = int(t0 * SR); vo[i0:i0 + len(x)] += x[:max(0, n - i0)]
    env = np.convolve(np.abs(vo), np.ones(int(SR * 0.25)) / int(SR * 0.25), mode='same')
    duck = 1 - 0.65 * np.clip(env / (env.max() + 1e-9) * 4, 0, 1)
    mix = mus[:n] * duck[:len(mus[:n])] + mix + vo * 1.15
    mix *= np.clip((tot - t_arr(tot)[:n]) / 0.25, 0, 1)   # döngüye temiz geçiş
    mix = mix / np.abs(mix).max() * 0.92
    pcm = (np.repeat(mix[:, None], 2, axis=1) * 32767).astype(np.int16)
    with wave.open(path, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- video
def render_video(plan, out_dir, workers=None):
    configure(plan)
    os.makedirs(out_dir, exist_ok=True)
    wav = os.path.join(out_dir, 'audio.wav'); mp4 = os.path.join(out_dir, 'video.mp4')
    build_audio(wav)
    nf = int(total() * FPS)
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-i', wav, '-c:v', 'libx264', '-preset', 'medium',
           '-crf', '19', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', mp4]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with Pool(workers or os.cpu_count(), initializer=configure, initargs=(plan,)) as pool:
        for i, buf in enumerate(pool.imap(_frame_bytes, range(nf), chunksize=6)):
            p.stdin.write(buf)
            if i % 150 == 0: print(f'  frame {i}/{nf}', flush=True)
    p.stdin.close()
    if p.wait() != 0: raise RuntimeError('ffmpeg failed')
    os.remove(wav)
    return mp4


def _arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


if __name__ == '__main__':
    plan = dict(format=_arg('--format', 'psycho'), cast=_arg('--cast', 'bloop'), seed=1,
                gags=_arg('--gags', 'cookie,alarm,ketchup,cake').split(','))
    out = os.path.join(HERE, 'output', 'preview')
    if '--preview' in sys.argv:
        configure(plan); os.makedirs(out, exist_ok=True)
        for s in _arg('--preview', '3').split(','):
            render_frame(int(float(s) * FPS)).save(os.path.join(out, f'p_{s}.png'))
        print('preview ok')
    else:
        print(render_video(plan, out))
