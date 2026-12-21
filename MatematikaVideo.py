#!/usr/bin/env python3
"""
Bilimjon Studio — bolalar uchun bilim videolarini yaratuvchi Windows dasturi (oynali).
Bo'limlar: Raqamjon (matematika), Bayroqjon (bayroqlar), Raqamjon himoyada (Raqamlar jangi).

Imkoniyatlar:
  * Misollarni o'zingiz yozasiz (har qatorda bittadan: 3+4, 12-5, 6*7, 18:3).
  * Yoki GPT (OpenAI) ga buyruq berasiz: "2-sinf uchun 15 ta ko'paytirish misoli".
  * Avtomatik: osondan qiyinga tartiblash va tasodifiy misollar.
  * Har misolga 3 ta variant, taymer, 5 xil ovoz, fon musiqasi, animatsiya.
  * Long (16:9) va Shorts (9:16), Full HD 1080p, 60 kadr/soniya.
  * Javob tushuntirishi, rasmli misollar, maqtov so'zlari, "izohda yoz" chaqiruvi.
  * YouTube uchun nom, tavsif, teglar va muqova rasmi (o'zbekcha / inglizcha).
  * 3.3: dastur nomi «Bilimjon Studio» (bo'limlar nomi o'zgarmadi), yangi belgi.
  * 3.2: Raqamjonga kirishda tanlovlar — format, til, diktor ovozi (10 ta, eshitib tanlash),
    30 ta fon musiqasi (dastur o'zi yaratadi), mayin pastel fon ranglari (7 xil).
  * «Raqamjon himoyada»: Raqamlar jangi — askarlar misolni yechib maxluqlarni yengadi (5 daraja).

Kerakli kutubxonalar:  pip install pillow imageio-ffmpeg
"""

import collections
import heapq
import json
import queue
import math
import os
import random
import re
import shutil
import struct
import time
import subprocess
import sys
import tempfile
import threading
import traceback
import urllib.error
import urllib.request
import wave

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

DASTUR_NOMI = "Bilimjon Studio"
VERSIYA = "4.7"

# =================================================================== VIDEO
# Sifat: Full HD (1920×1080 yoki Shorts uchun 1080×1920), 60 kadr/soniya.
# Hamma narsa "mantiqiy" koordinatalarda chiziladi (Long: 1280×720, Shorts: 720×1280)
# va K koeffitsiyent bilan haqiqiy o'lchamga kattalashtiriladi.

FPS = 60
TOXTAT = threading.Event()   # "To'xtatish" tugmasi bosilganda o'rnatiladi
OXIRGI_KADR = [0.0]          # oxirgi kadr yozilgan vaqt (to'xtatish tugmasini ko'rsatish uchun)
XATO_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "xatolar.log")


class Toxtatildi(Exception):
    def __init__(self):
        super().__init__("Video yaratish to'xtatildi.")


def xato_yoz(sarlavha=""):
    """Oxirgi xatoni to'liq tafsiloti bilan xatolar.log fayliga yozadi."""
    try:
        import datetime
        with open(XATO_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.datetime.now():%Y-%m-%d %H:%M:%S}  v{VERSIYA}  {sarlavha}\n")
            f.write(traceback.format_exc())
    except Exception:  # noqa
        pass


def _kadr_yoz(p, b):
    """Bitta kadrni ffmpeg'ga yuboradi; «To'xtatish» bosilgan bo'lsa to'xtaydi."""
    if TOXTAT.is_set():
        TOXTAT.clear()
        raise Toxtatildi()
    import time as _t
    OXIRGI_KADR[0] = _t.time()
    p.stdin.write(b)
KIRISH = 0.6           # misol paydo bo'lish animatsiyasi (soniya)
JAVOB_KORSATISH = 3.5  # to'g'ri javob + tushuntirish ko'rsatiladigan vaqt
CHIQISH = 0.4          # misol ketish animatsiyasi
SHORTS_MAX = 178       # YouTube Shorts uchun eng ko'p davomiylik (soniya)
SAMPLE_RATE = 44100

# Tinch, chalg'itmaydigan, lekin aniq ranglar
FON = (241, 245, 249)
KARTA = (255, 255, 255)
SOYA = (226, 232, 240)
MATN = (30, 41, 59)
XIRA = (100, 116, 139)
VARIANT_RANGLARI = [(37, 99, 235), (147, 51, 234), (234, 88, 12)]
YASHIL = (22, 163, 74)
KULRANG = (203, 213, 225)
SARIQ = (245, 158, 11)
QIZIL = (220, 38, 38)
OQ = (255, 255, 255)
KOK_OCH = (219, 234, 254)


class _Rejim:
    """Joriy chizish rejimi: Long yoki Shorts."""
    shorts = False
    LW, LH, K = 1280, 720, 1.5
    W, H = 1920, 1080


R = _Rejim()


def rejim(shorts, K=1.5):
    R.shorts = shorts
    R.LW, R.LH = (720, 1280) if shorts else (1280, 720)
    R.K = K
    R.W, R.H = int(R.LW * K), int(R.LH * K)


def z(v):
    return int(round(v * R.K))


# ------------------------------------------------------------ tillar
TILLAR = {
    "uz": {
        "nomi": "O'zbekcha",
        "misol": "Misol",
        "sarlavha": "Keling, sanaymiz!",
        "izoh": "{n} ta misol • har biriga {t} soniya",
        "oxiri": "Barakalla!",
        "oxiri2": "Siz hamma misollarni ishladingiz",
        "obuna": "Obuna bo'ling: {u}",
        "izohga": "Javobingni izohda yoz!",
        "chunki": "chunki",
        "maqtovlar": ["Barakalla!", "Ofarin!", "Zo'r!", "Juda yaxshi!", "Sen aqllisan!",
                      "Qoyil!", "A'lo!", "Ajoyib!"],
    },
    "en": {
        "nomi": "English",
        "misol": "Problem",
        "sarlavha": "Let's count!",
        "izoh": "{n} problems • {t} seconds each",
        "oxiri": "Well done!",
        "oxiri2": "You solved all the problems",
        "obuna": "Subscribe: {u}",
        "izohga": "Write your answer in the comments!",
        "chunki": "because",
        "maqtovlar": ["Great job!", "Well done!", "Awesome!", "Super!", "You're so smart!",
                      "Excellent!", "Brilliant!", "Amazing!"],
    },
}

_SHRIFT_KESH = {}


def shrift(olcham):
    """Haqiqiy piksel o'lchamidagi qalin shrift (keshlanadi)."""
    olcham = max(8, int(olcham))
    if olcham in _SHRIFT_KESH:
        return _SHRIFT_KESH[olcham]
    f = None
    for n in ["C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf",
              "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]:
        try:
            f = ImageFont.truetype(n, olcham)
            break
        except OSError:
            continue
    if f is None:
        f = ImageFont.load_default(olcham)
    _SHRIFT_KESH[olcham] = f
    return f


def F(olcham):
    """Mantiqiy o'lchamdagi shrift."""
    return shrift(olcham * R.K)


def matn(d, x, y, s, olcham, rang, anchor="mm", **kw):
    d.text((z(x), z(y)), s, font=F(olcham), fill=rang, anchor=anchor, **kw)


def sigdir(d, s, olcham, eng_keng):
    """Matn eng_keng (mantiqiy) ichiga sig'adigan shrift o'lchamini qaytaradi."""
    while olcham > 14 and d.textlength(s, font=F(olcham)) > z(eng_keng):
        olcham -= 4
    return olcham

# ------------------------------------------------------------ fon ranglari (mayin, ko'zga yoqimli)
# Har bir mavzu: yuqori va pastki gradient rangi, karta soyasi, noto'g'ri javob plitkasi, bezak rangi.
# Ranglar past kontrastli pastel — bolaning diqqati misolda qoladi, ko'z charchamaydi.
FON_MAVZULARI = {
    "osmon":    dict(nomi="Osmon",    f1=(222, 238, 252), f2=(241, 247, 255), soya=(201, 219, 238),
                     kulrang=(192, 208, 228), naqsh=(180, 210, 244)),
    "yalpiz":   dict(nomi="Yalpiz",   f1=(219, 244, 234), f2=(239, 250, 245), soya=(194, 226, 212),
                     kulrang=(186, 214, 202), naqsh=(165, 222, 196)),
    "shaftoli": dict(nomi="Shaftoli", f1=(255, 234, 222), f2=(255, 246, 239), soya=(239, 212, 198),
                     kulrang=(224, 204, 194), naqsh=(255, 205, 180)),
    "lavanda":  dict(nomi="Lavanda",  f1=(234, 230, 255), f2=(246, 244, 255), soya=(214, 208, 240),
                     kulrang=(204, 200, 228), naqsh=(208, 198, 252)),
    "limon":    dict(nomi="Limon",    f1=(255, 246, 214), f2=(255, 252, 236), soya=(236, 226, 192),
                     kulrang=(220, 214, 192), naqsh=(252, 230, 160)),
    "pushti":   dict(nomi="Pushti",   f1=(255, 231, 239), f2=(255, 244, 248), soya=(238, 208, 220),
                     kulrang=(226, 204, 214), naqsh=(252, 200, 220)),
    "tuman":    dict(nomi="Tuman",    f1=(234, 239, 247), f2=(246, 248, 252), soya=(220, 227, 238),
                     kulrang=(203, 213, 225), naqsh=(214, 224, 240)),
}
MAVZU = dict(FON_MAVZULARI["tuman"], kalit="tuman")
_FON_KESH = {}


def mavzu_tanla(kalit=None, oldingi=None):
    """Fon mavzusini o'rnatadi. kalit=None yoki "tasodifiy" — har safar boshqasi."""
    global SOYA, KULRANG
    if not kalit or kalit not in FON_MAVZULARI:
        tanlov = [k for k in FON_MAVZULARI if k != oldingi] or list(FON_MAVZULARI)
        kalit = random.choice(tanlov)
    MAVZU.clear()
    MAVZU.update(FON_MAVZULARI[kalit], kalit=kalit)
    SOYA, KULRANG = MAVZU["soya"], MAVZU["kulrang"]
    return kalit


def _fon_rasm(kalit, W, H):
    """Mayin gradient + xira yumaloq dog'lar + juda och matematik belgilar (bir marta chiziladi)."""
    m = FON_MAVZULARI[kalit]
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    (r1, g1, b1), (r2, g2, b2) = m["f1"], m["f2"]
    for y in range(H):
        t = y / max(1, H - 1)
        t = t * t * (3 - 2 * t)
        d.line([(0, y), (W, y)], fill=(int(r1 + (r2 - r1) * t), int(g1 + (g2 - g1) * t), int(b1 + (b2 - b1) * t)))
    rnd = random.Random(kalit + str(W))
    kichik = 8
    mask = Image.new("L", (W // kichik, H // kichik), 0)
    dq = ImageDraw.Draw(mask)
    qw, qh = mask.size
    for k in range(7):
        r = rnd.uniform(.12, .26) * max(qw, qh)
        x = rnd.choice([rnd.uniform(-.05, .25), rnd.uniform(.75, 1.05)]) * qw
        y = rnd.uniform(-.05, 1.05) * qh
        dq.ellipse([x - r, y - r, x + r, y + r], fill=rnd.randint(70, 120))
    mask = mask.filter(ImageFilter.GaussianBlur(max(qw, qh) / 30)).resize((W, H), Image.BICUBIC)
    img.paste(Image.new("RGB", (W, H), m["naqsh"]), (0, 0), mask)
    # och belgilar: + − × : faqat chetlarda, deyarli sezilmaydi
    b = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    db = ImageDraw.Draw(b)
    birlik = min(W, H)
    for k in range(26):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        if .2 * W < x < .8 * W and .12 * H < y < .88 * H:
            continue
        db.text((x, y), rnd.choice("+−×:=?123"), font=shrift(birlik * rnd.uniform(.035, .06)),
                fill=m["naqsh"] + (rnd.randint(90, 140),), anchor="mm")
    img.paste(b, (0, 0), b)
    return img


def toza_fon():
    k = (MAVZU["kalit"], R.W, R.H)
    if k not in _FON_KESH:
        _FON_KESH[k] = _fon_rasm(MAVZU["kalit"], R.W, R.H)
    return _FON_KESH[k].copy()


def fon_namuna(kalit, px_w=200, px_h=112):
    """Tanlov oynasi uchun kichik namuna: fon + oq karta + 3 plitka."""
    m = FON_MAVZULARI[kalit]
    im = _fon_rasm(kalit, px_w * 2, px_h * 2)
    d = ImageDraw.Draw(im)
    W, H = im.size
    d.rounded_rectangle([W * .14, H * .16 + 4, W * .86, H * .5 + 4], radius=H * .07, fill=m["soya"])
    d.rounded_rectangle([W * .14, H * .16, W * .86, H * .5], radius=H * .07, fill=(255, 255, 255))
    d.text((W / 2, H * .33), "3 + 4 = ?", font=shrift(H * .14), fill=(22, 163, 74), anchor="mm")
    for i, rg in enumerate([m["kulrang"], (22, 163, 74), m["kulrang"]]):
        x0 = W * (.14 + i * .25)
        d.rounded_rectangle([x0, H * .6, x0 + W * .22, H * .84], radius=H * .05, fill=rg)
    return im.resize((px_w, px_h), Image.LANCZOS)


# ------------------------------------------------------------ misollar
AMAL_BELGI = {"+": "+", "-": "−", "*": "×", "/": ":"}


def misolni_tahlil(qator):
    """'3+4', '12 - 5', '6x7', '18:3', '3+4=7' -> (chiroyli matn, javob) yoki None."""
    q = qator.strip().lower().replace("×", "*").replace("x", "*").replace("х", "*")
    q = q.replace("−", "-").replace("÷", "/").replace(":", "/").replace(" ", "")
    q = q.split("=")[0]
    if not q:
        return None
    if not re.fullmatch(r"\d+([+\-*/]\d+)+", q):
        raise ValueError(f"Tushunarsiz misol: «{qator.strip()}»")
    try:
        javob = eval(q, {"__builtins__": {}}, {})  # faqat raqam va + - * / — xavfsiz
    except ZeroDivisionError:
        raise ValueError(f"Nolga bo'lib bo'lmaydi: «{qator.strip()}»")
    if isinstance(javob, float):
        if not javob.is_integer():
            raise ValueError(f"Javob butun son emas: «{qator.strip()}»")
        javob = int(javob)
    if javob < 0:
        raise ValueError(f"Javob manfiy: «{qator.strip()}»")
    m = re.sub(r"([+\-*/])", lambda x: f" {AMAL_BELGI[x.group(1)]} ", q)
    return m, javob


def qismlar(m):
    """'8 + 5' -> ([8, 5], ['+'])"""
    t = m.split()
    return [int(x) for x in t[0::2]], t[1::2]


def qiyinlik(m, javob):
    """1..6 oraliqda taxminiy qiyinlik."""
    sonlar, amallar = qismlar(m)
    eng_katta = max(sonlar + [javob])
    if ":" in amallar:
        return 6
    if "×" in amallar:
        return 5
    if eng_katta > 20 or len(sonlar) > 2:
        return 4
    if eng_katta > 10:
        return 3
    return 2 if "−" in amallar else 1


def variantlar(javob):
    oraliq = max(3, javob // 5)
    xato = set()
    while len(xato) < 2:
        v = javob + random.choice([-1, 1]) * random.randint(1, oraliq)
        if v >= 0 and v != javob:
            xato.add(v)
    hammasi = [javob, *xato]
    random.shuffle(hammasi)
    return hammasi


def tasodifiy_misol(daraja):
    """10 daraja, har darajada bir nechta xil tur — misollar takrorlanmaydi."""
    r, ch = random.randint, random.choice
    if daraja == 1:      # 5 gacha
        return ch([lambda: f"{r(1, 4)}+{r(1, 4)}", lambda: (lambda a: f"{a}-{r(1, a - 1)}")(r(2, 5))])()
    if daraja == 2:      # 10 gacha
        def q():
            a = r(1, 9); return f"{a}+{r(1, 10 - a)}"
        def ay():
            a = r(4, 10); return f"{a}-{r(1, a - 1)}"
        def onga():      # 10 ni to'ldirish
            a = r(1, 9); return f"{a}+{10 - a}"
        return ch([q, ay, onga])()
    if daraja == 3:      # uch son, 10 gacha
        a, b = r(1, 5), r(1, 4)
        return ch([f"{a}+{b}+{r(1, 10 - a - b) if a + b < 10 else 0}", f"{a + b + 2}-{a}-{r(1, b + 1)}",
                   f"{a}+{b}-{r(1, a + b - 1)}"]).replace("+0", "+1")
    if daraja == 4:      # 20 gacha, o'nlikdan o'tish
        def q():
            a = r(6, 9); return f"{a}+{r(11 - a, 9)}"
        def ay():
            a = r(11, 18); return f"{a}-{r(a - 9, 9)}"
        def juft():      # ikkilantirish
            a = r(5, 10); return f"{a}+{a}"
        return ch([q, ay, juft, lambda: f"{r(10, 15)}+{r(1, 5)}"])()
    if daraja == 5:      # o'nliklar
        a, b = r(1, 8), r(1, 9)
        return ch([f"{a * 10}+{min(b, 9 - a + 1) * 10}", f"{(a + 1) * 10}-{r(1, a) * 10}",
                   f"{r(2, 8) * 10}+{r(1, 9)}"])
    if daraja == 6:      # 100 gacha
        def q():
            a = r(12, 70); return f"{a}+{r(5, 99 - a)}"
        def ay():
            a = r(30, 99); return f"{a}-{r(5, a - 10)}"
        return ch([q, ay, lambda: f"{r(20, 50)}+{r(10, 30)}-{r(5, 20)}"])()
    if daraja == 7:      # ko'paytirish jadvali (oson)
        return f"{ch([2, 3, 4, 5, 10])}*{r(1, 10)}" if random.random() < .5 else f"{r(1, 10)}*{ch([2, 5, 10])}"
    if daraja == 8:      # ko'paytirish jadvali (qiyin)
        return f"{r(3, 9)}*{r(6, 9)}"
    if daraja == 9:      # bo'lish
        b, j = r(2, 9), r(2, 10); return f"{b * j}/{b}"
    # 10: aralash
    return ch([lambda: f"{r(2, 9)}*{r(2, 5)}+{r(1, 20)}", lambda: f"{r(2, 6) * 10}/{ch([2, 5, 10])}",
               lambda: f"{r(11, 19)}*{r(2, 5)}", lambda: f"{r(50, 99)}-{r(10, 40)}+{r(1, 20)}"])()


BAZA_FAYL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "misollar_bazasi.txt")
DARAJA_NOMLARI = {
    1: "5 gacha qo'shish va ayirish", 2: "10 gacha qo'shish va ayirish",
    3: "Uch sonli misollar (10 gacha)", 4: "20 gacha, o'nlikdan o'tib",
    5: "O'nliklar", 6: "100 gacha qo'shish va ayirish",
    7: "Ko'paytirish jadvali (2, 3, 4, 5, 10)", 8: "Ko'paytirish jadvali (6, 7, 8, 9)",
    9: "Bo'lish", 10: "Aralash misollar",
}


def baza_yarat():
    """Barcha mos misollarni daraja bo'yicha to'liq sanab chiqadi."""
    R = range
    d = {k: [] for k in DARAJA_NOMLARI}
    d[1] = [f"{a}+{b}" for a in R(1, 5) for b in R(1, 6 - a)] + \
           [f"{a}-{b}" for a in R(2, 6) for b in R(1, a)]
    d[2] = [f"{a}+{b}" for a in R(1, 10) for b in R(1, 11 - a) if a + b > 5] + \
           [f"{a}-{b}" for a in R(6, 11) for b in R(1, a)]
    d[3] = [f"{a}+{b}+{c}" for a in R(1, 8) for b in R(1, 8) for c in R(1, 8) if a + b + c <= 10] + \
           [f"{a}+{b}-{c}" for a in R(1, 10) for b in R(1, 10) for c in R(1, 10) if a + b <= 10 and c < a + b] + \
           [f"{a}-{b}-{c}" for a in R(5, 11) for b in R(1, 8) for c in R(1, 8) if b + c < a]
    d[4] = [f"{a}+{b}" for a in R(2, 10) for b in R(2, 10) if a + b > 10] + \
           [f"{a}-{b}" for a in R(11, 19) for b in R(2, 10) if a - b < 10] + \
           [f"{a}+{b}" for a in R(11, 18) for b in R(1, 10) if a % 10 + b < 10]
    d[5] = [f"{a * 10}+{b * 10}" for a in R(1, 10) for b in R(1, 10) if a + b <= 10] + \
           [f"{a * 10}-{b * 10}" for a in R(2, 11) for b in R(1, a)] + \
           [f"{a * 10}+{b}" for a in R(1, 10) for b in R(1, 10)]
    d[6] = [f"{a}+{b}" for a in R(11, 90) for b in R(11, 90) if a + b <= 100 and a % 10 and b % 10] + \
           [f"{a}-{b}" for a in R(21, 100) for b in R(11, a - 5) if a % 10 and b % 10]
    d[7] = [f"{a}*{b}" for a in (2, 3, 4, 5, 10) for b in R(1, 11)] + \
           [f"{b}*{a}" for a in (2, 5, 10) for b in R(1, 11)]
    d[8] = [f"{a}*{b}" for a in R(6, 10) for b in R(2, 11)]
    d[9] = [f"{a * b}/{a}" for a in R(2, 11) for b in R(1, 11)]
    d[10] = [f"{a}*{b}+{c}" for a in R(2, 10) for b in R(2, 6) for c in R(1, 11)] + \
            [f"{a}*{b}-{c}" for a in R(2, 10) for b in R(2, 6) for c in R(1, 10) if c < a * b] + \
            [f"{a}*{b}" for a in R(11, 20) for b in R(2, 6)] + \
            [f"{a * b}/{b}+{c}" for a in R(2, 10) for b in R(2, 6) for c in R(1, 10)]
    q = ["# RAQAMJON — MISOLLAR BAZASI",
         "# Har bir [raqam] — daraja (1 = eng oson). Har qatorda bitta misol.",
         "# O'zingiz misol qo'shishingiz yoki o'chirishingiz mumkin. # bilan boshlangan qator — izoh.",
         "# Faylni o'chirsangiz, dastur uni qaytadan to'liq yaratadi.", ""]
    for k, ml in d.items():
        q += [f"[{k}] {DARAJA_NOMLARI[k]}  ({len(ml)} ta)"] + ml + [""]
    with open(BAZA_FAYL, "w", encoding="utf-8") as f:
        f.write("\n".join(q))


def baza_oqi():
    if not os.path.isfile(BAZA_FAYL):
        baza_yarat()
    d, joriy = {}, None
    with open(BAZA_FAYL, encoding="utf-8") as f:
        for q in f:
            q = q.strip()
            if not q or q.startswith("#"):
                continue
            m = re.match(r"\[(\d+)\]", q)
            if m:
                joriy = int(m.group(1)); d.setdefault(joriy, []); continue
            if joriy is not None:
                d[joriy].append(q)
    return {k: v for k, v in d.items() if v}


def tasodifiy_royxat(soni):
    """Osondan qiyinga: misollar bazadagi darajalar bo'ylab taqsimlanadi, takrorlanmaydi."""
    try:
        baza = baza_oqi()
    except Exception:  # noqa
        baza = {}
    darajalar = sorted(baza) or list(range(1, 11))
    royxat = []
    for i in range(soni):
        d = darajalar[i * len(darajalar) // soni]
        for _ in range(100):
            m = random.choice(baza[d]) if d in baza else tasodifiy_misol(d)
            try:
                if m not in royxat and misolni_tahlil(m):
                    break
            except Exception:  # noqa
                pass
        royxat.append(m)
    return royxat


# ------------------------------------------------------------ tushuntirish
def tushuntirish(m, javob, til):
    """Javobning oson yechim yo'li (aqliy hisob usullari)."""
    sonlar, amallar = qismlar(m)
    if len(sonlar) > 2:  # ketma-ket hisoblash
        qadamlar, joriy = [], sonlar[0]
        for amal, b in zip(amallar, sonlar[1:]):
            yangi = {"+": joriy + b, "−": joriy - b, "×": joriy * b,
                     ":": joriy // b if b else 0}[amal]
            qadamlar.append(f"{joriy} {amal} {b} = {yangi}")
            joriy = yangi
        return ",  ".join(qadamlar)
    a, b = sonlar
    amal = amallar[0]
    if amal == "+":
        if a < 10 and b < 10 and a + b <= 10:          # sanab borish
            return f"{a} → " + ", ".join(str(x) for x in range(a + 1, javob + 1))
        if a < 10 and b < 10:                          # o'nlikkacha to'ldirish
            katta, kichik = max(a, b), min(a, b)
            k = 10 - katta
            return f"{katta} + {k} + {kichik - k} = 10 + {kichik - k} = {javob}"
        if b < 10 or a < 10:
            katta, kichik = max(a, b), min(a, b)
            birlik = katta % 10
            k = 10 - birlik
            if birlik and kichik > k:
                return f"{katta} + {k} + {kichik - k} = {katta + k} + {kichik - k} = {javob}"
            onlik = katta - birlik
            return f"{onlik} + ({birlik} + {kichik}) = {onlik} + {birlik + kichik} = {javob}"
        oa, ob = a - a % 10, b - b % 10
        return f"({oa} + {ob}) + ({a % 10} + {b % 10}) = {oa + ob} + {a % 10 + b % 10} = {javob}"
    if amal == "−":
        if a <= 10 and b < 10:                         # orqaga sanash
            return f"{a} → " + ", ".join(str(x) for x in range(a - 1, javob - 1, -1))
        if b < 10:
            birlik = a % 10
            if birlik >= b:
                onlik = a - birlik
                return f"{onlik} + ({birlik} − {b}) = {onlik} + {birlik - b} = {javob}"
            return f"{a} − {birlik} − {b - birlik} = {a - birlik} − {b - birlik} = {javob}"
        ob = b - b % 10
        if b % 10 == 0:
            return f"{a} − {b} = {javob}"
        return f"{a} − {ob} − {b % 10} = {a - ob} − {b % 10} = {javob}"
    if amal == "×":
        kichik, katta = min(a, b), max(a, b)
        if kichik <= 1:
            return None
        if kichik <= 4:                                # takroriy qo'shish
            return " + ".join([str(katta)] * kichik) + f" = {javob}"
        if katta >= 10:
            on, bir = katta - katta % 10, katta % 10
            if bir == 0:
                return None
            return f"{on} × {kichik} + {bir} × {kichik} = {on * kichik} + {bir * kichik} = {javob}"
        if kichik == 5:
            return f"5 × {katta} = 10 × {katta} : 2 = {10 * katta} : 2 = {javob}"
        return f"5 × {katta} + {kichik - 5} × {katta} = {5 * katta} + {(kichik - 5) * katta} = {javob}"
    if amal == ":":
        return f"{TILLAR[til]['chunki']}  {b} × {javob} = {a}"
    return None


# ------------------------------------------------------------ rasmli misollar
OBYEKTLAR = ["olma", "yulduz", "yurak", "gul"]


def rasmli_mi(m, javob):
    sonlar, amallar = qismlar(m)
    return (len(sonlar) == 2 and amallar[0] in "+−" and max(sonlar + [javob]) <= 10
            and min(sonlar) >= 1)


def obyekt(d, tur, cx, cy, s, alfa=255):
    """Mantiqiy (cx, cy) markazda s o'lchamli obyekt chizadi."""
    x, y, r = z(cx), z(cy), z(s) / 2
    A = lambda c: tuple(c) + (alfa,)
    if tur == "olma":
        d.line([(x, y - r * .55), (x + r * .12, y - r * 1.0)], fill=A((120, 72, 32)), width=max(2, int(r * .14)))
        d.ellipse([x + r * .05, y - r * 1.05, x + r * .6, y - r * .72], fill=A((34, 160, 70)))
        d.ellipse([x - r * .9, y - r * .65, x + r * .1, y + r * .9], fill=A((220, 38, 38)))
        d.ellipse([x - r * .1, y - r * .65, x + r * .9, y + r * .9], fill=A((220, 38, 38)))
        d.ellipse([x - r * .55, y - r * .4, x - r * .25, y - r * .05], fill=A((255, 140, 140)))
    elif tur == "yulduz":
        nuqta = []
        for i in range(10):
            rr = r if i % 2 == 0 else r * .45
            a = -math.pi / 2 + i * math.pi / 5
            nuqta.append((x + rr * math.cos(a), y + rr * math.sin(a) + r * .05))
        d.polygon(nuqta, fill=A((250, 204, 21)), outline=A((217, 119, 6)), width=max(2, int(r * .08)))
    elif tur == "yurak":
        rang = A((147, 51, 234))
        d.ellipse([x - r * .92, y - r * .75, x + r * .04, y + r * .2], fill=rang)
        d.ellipse([x - r * .04, y - r * .75, x + r * .92, y + r * .2], fill=rang)
        d.polygon([(x - r * .88, y - r * .1), (x + r * .88, y - r * .1), (x, y + r * .9)], fill=rang)
        d.ellipse([x - r * .6, y - r * .55, x - r * .3, y - r * .25], fill=A((216, 180, 254)))
    else:  # gul
        for k in range(5):
            a = k * 2 * math.pi / 5 - math.pi / 2
            px, py = x + r * .5 * math.cos(a), y + r * .5 * math.sin(a)
            d.ellipse([px - r * .42, py - r * .42, px + r * .42, py + r * .42], fill=A((236, 72, 153)))
        d.ellipse([x - r * .32, y - r * .32, x + r * .32, y + r * .32], fill=A((250, 204, 21)))


def rasmlar_chiz(d, m, tur, cx, cy, eng_keng, eng_s):
    """a + b yoki a − b ni obyektlar bilan ko'rsatadi."""
    (a, b), (amal,) = qismlar(m)
    jami = a + b if amal == "+" else a
    belgi_keng = 60 if amal == "+" else 0
    s = min(eng_s, (eng_keng - belgi_keng) / jami / 1.18)
    qadam = s * 1.18
    keng = jami * qadam + belgi_keng
    x = cx - keng / 2 + qadam / 2
    for i in range(a):
        ochir = amal == "−" and i >= a - b
        obyekt(d, tur, x, cy, s, 90 if ochir else 255)
        if ochir:  # ayirilganlar ustiga qizil X
            k = s * .38
            d.line([(z(x - k), z(cy - k)), (z(x + k), z(cy + k))], fill=QIZIL, width=z(5))
            d.line([(z(x - k), z(cy + k)), (z(x + k), z(cy - k))], fill=QIZIL, width=z(5))
        x += qadam
    if amal == "+":
        matn(d, x - qadam / 2 + belgi_keng / 2, cy, "+", 54, XIRA)
        x += belgi_keng
        for _ in range(b):
            obyekt(d, tur, x, cy, s)
            x += qadam


# ------------------------------------------------------------ kanal
KANAL = {"nomi": "", "user": "", "rasm": None}
_BELGI_KESH = {}


def kanal_tayyorla(nomi="", user="", rasm_yoli=""):
    user = (user or "").strip()
    if user and not user.startswith("@"):
        user = "@" + user
    rasm = None
    if rasm_yoli and os.path.isfile(rasm_yoli):
        try:
            rasm = Image.open(rasm_yoli).convert("RGBA")
        except OSError:
            rasm = None
    KANAL.update(nomi=(nomi or "").strip(), user=user, rasm=rasm)
    _BELGI_KESH.clear()


def kanal_bor():
    return bool(KANAL["nomi"] or KANAL["user"] or KANAL["rasm"])


def kanal_belgisi(px):
    """Kanal rasmini px o'lchamli doira shaklida qaytaradi (rasm bo'lmasa — bosh harf)."""
    px = int(px)
    if px in _BELGI_KESH:
        return _BELGI_KESH[px]
    katta = px * 3
    niqob = Image.new("L", (katta, katta), 0)
    ImageDraw.Draw(niqob).ellipse([0, 0, katta - 1, katta - 1], fill=255)
    if KANAL["rasm"] is not None:
        r = KANAL["rasm"]
        tomon = min(r.size)
        r = r.crop(((r.width - tomon) // 2, (r.height - tomon) // 2,
                    (r.width + tomon) // 2, (r.height + tomon) // 2)).resize((katta, katta))
    else:
        r = Image.new("RGBA", (katta, katta), VARIANT_RANGLARI[0])
        harf = (KANAL["nomi"] or KANAL["user"].lstrip("@") or "M")[0].upper()
        ImageDraw.Draw(r).text((katta // 2, katta // 2 + katta // 30), harf,
                               font=shrift(katta // 2), fill=OQ, anchor="mm")
    belgi = Image.new("RGBA", (katta, katta), (0, 0, 0, 0))
    belgi.paste(r, (0, 0), niqob)
    belgi = belgi.resize((px, px), Image.LANCZOS)
    _BELGI_KESH[px] = belgi
    return belgi


def kanal_qatori(img, cx, cy, olcham=46, rang_nom=MATN, rang_user=XIRA, s_nom=26, s_user=22):
    """[rasm] Kanal nomi  @user — (cx, cy) markazida bir qator (mantiqiy koordinatalar)."""
    if not kanal_bor():
        return
    d = ImageDraw.Draw(img)
    nom, user = KANAL["nomi"][:28], KANAL["user"][:28]
    w_nom = d.textlength(nom, font=F(s_nom)) / R.K if nom else 0
    w_user = d.textlength(user, font=F(s_user)) / R.K if user else 0
    jami = olcham + 14 + w_nom + (12 if nom and user else 0) + w_user
    x = cx - jami / 2
    belgi = kanal_belgisi(z(olcham))
    img.paste(belgi, (z(x), z(cy - olcham / 2)), belgi)
    x += olcham + 14
    if nom:
        matn(d, x, cy, nom, s_nom, rang_nom, anchor="lm")
        x += w_nom + 12
    if user:
        matn(d, x, cy + 1, user, s_user, rang_user, anchor="lm")


# ------------------------------------------------------------ joylashuv
def tartib():
    """Joriy rejim uchun elementlar joylashuvi (mantiqiy koordinatalar)."""
    if not R.shorts:
        x0 = (1280 - 3 * 310 - 2 * 55) / 2
        return dict(
            kanal=(640, 54), hisob=(48, 54), progress=(912, 1232, 54),
            karta=(140, 105, 1140, 335), tenglama=130, tenglama_keng=940, izoh=40,
            rasm_s=86, pill=362,
            variant=[(x0 + i * 365, 385, x0 + i * 365 + 310, 555) for i in range(3)],
            v_olcham=96, taymer=(200, 628, 1080, 652), doira=(1160, 640, 42), maqtov=(640, 642, 46))
    return dict(
        kanal=(360, 70), hisob=(40, 130), progress=(440, 680, 130),
        karta=(40, 170, 680, 530), tenglama=112, tenglama_keng=590, izoh=34,
        rasm_s=64, pill=562,
        variant=[(80, 596 + i * 140, 640, 722 + i * 140) for i in range(3)],
        v_olcham=90, taymer=(80, 1030, 640, 1056), doira=(360, 1118, 46), maqtov=(360, 1090, 56))


# ------------------------------------------------------------ chizish
def yumshoq(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def sakrash(t):
    t = max(0.0, min(1.0, t))
    c = 1.70158
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2


def karta(d, x0, y0, x1, y1, rang, radius=32, soya=True):
    if soya:
        d.rounded_rectangle([z(x0), z(y0 + 8), z(x1), z(y1 + 8)], radius=z(radius), fill=SOYA)
    d.rounded_rectangle([z(x0), z(y0), z(x1), z(y1)], radius=z(radius), fill=rang)


def kadr(c, h, taymer_chiz=True):
    """
    c — misol ma'lumotlari: til, raqam, jami, matn, javob, vars, rasm(tur|None), izoh, maqtov, izohga
    h — holat: kirish, chiqish (0..1), qolgan, taymer (soniya), ochiq (bool), ochiq_t (0..1)
    """
    T = TILLAR[c["til"]]
    L = tartib()
    img = toza_fon()
    d = ImageDraw.Draw(img)

    # --- yuqori qator (doimiy)
    hx, hy = L["hisob"]
    matn(d, hx, hy, f"{T['misol']} {c['raqam']} / {c['jami']}", 30, XIRA, anchor="lm")
    px0, px1, py = L["progress"]
    d.rounded_rectangle([z(px0), z(py - 6), z(px1), z(py + 6)], radius=z(6), fill=SOYA)
    ulush = (c["raqam"] - 1 + (1 if h["ochiq"] else 0)) / c["jami"]
    if ulush > 0:
        d.rounded_rectangle([z(px0), z(py - 6), z(px0 + max(12, (px1 - px0) * ulush)), z(py + 6)],
                            radius=z(6), fill=YASHIL)
    kanal_qatori(img, *L["kanal"])

    # --- harakatlanadigan qatlam
    q_img = Image.new("RGBA", (R.W, R.H), (0, 0, 0, 0))
    q = ImageDraw.Draw(q_img)
    kir, chiq, ochiq = h["kirish"], h["chiqish"], h["ochiq"]

    kx0, ky0, kx1, ky1 = L["karta"]
    kcx = (kx0 + kx1) / 2
    karta(q, kx0, ky0, kx1, ky1, KARTA)
    tenglama = f"{c['matn']} = {c['javob'] if ochiq else '?'}"
    rang_t = YASHIL if ochiq else MATN
    if c["rasm"]:
        ol = sigdir(q, tenglama, int(L["tenglama"] * .62), L["tenglama_keng"])
        matn(q, kcx, ky0 + (ky1 - ky0) * .27, tenglama, ol, rang_t)
        rasmlar_chiz(q, c["matn"], c["rasm"], kcx, ky0 + (ky1 - ky0) * .68,
                     (kx1 - kx0) - 70, L["rasm_s"])
    else:
        ol = sigdir(q, tenglama, L["tenglama"], L["tenglama_keng"])
        izoh_t = yumshoq(h["ochiq_t"] * 2.2 - .6) if ochiq and c["izoh"] else 0
        ty = (ky0 + ky1) / 2 + 6 - (ky1 - ky0) * .17 * izoh_t
        matn(q, kcx, ty, tenglama, ol, rang_t)
        if izoh_t > 0:
            ioh = sigdir(q, c["izoh"], L["izoh"], L["tenglama_keng"] - 40)
            iy = ky1 - (ky1 - ky0) * .2
            ik = q.textlength(c["izoh"], font=F(ioh)) / R.K + 50
            q.rounded_rectangle([z(kcx - ik / 2), z(iy - ioh * .85), z(kcx + ik / 2), z(iy + ioh * .85)],
                                radius=z(ioh * .85), fill=KOK_OCH + (int(255 * izoh_t),))
            matn(q, kcx, iy, c["izoh"], ioh, VARIANT_RANGLARI[0] + (int(255 * izoh_t),))

    # "Javobingni izohda yoz!" (faqat o'ylash vaqtida)
    if c["izohga"] and not ochiq:
        a = yumshoq(kir * 1.5)
        s = c["izohga_matn"]
        ol = 22
        kk = q.textlength(s, font=F(ol)) / R.K + 44
        py = L["pill"]
        q.rounded_rectangle([z(kcx - kk / 2), z(py - 17), z(kcx + kk / 2), z(py + 17)],
                            radius=z(17), fill=(254, 243, 199, int(255 * a)))
        matn(q, kcx, py + 1, s, ol, (180, 83, 9, int(255 * a)))

    # variantlar (navbat bilan "pop" bo'lib chiqadi)
    for i, v in enumerate(c["vars"]):
        t = (kir * KIRISH - 0.12 - i * 0.1) / 0.3
        s = sakrash(t) if kir < 1 else 1.0
        if s <= 0.01:
            continue
        x0, y0, x1, y1 = L["variant"][i]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        togri = v == c["javob"]
        if ochiq:
            rang = YASHIL if togri else KULRANG
            if togri:
                s *= 1 + 0.08 * math.sin(math.pi * min(1, h["ochiq_t"] * 1.5))
        else:
            rang = VARIANT_RANGLARI[i]
        kw, kh = (x1 - x0) * s / 2, (y1 - y0) * s / 2
        karta(q, cx - kw, cy - kh, cx + kw, cy + kh, rang, radius=30 * s)
        if s > 0.6:
            matn(q, cx - kw + 20, cy - kh + 12, "ABC"[i], 30, (255, 255, 255, 210), anchor="la")
            matn(q, cx, cy + 5, str(v), L["v_olcham"] * min(1, s), OQ)
            if ochiq and togri:
                bx, by = cx + kw - 38, cy - kh + 34
                q.line([(z(bx - 15), z(by)), (z(bx - 4), z(by + 12)), (z(bx + 17), z(by - 13))],
                       fill=OQ, width=z(8), joint="curve")

    # maqtov (javob ochilganda)
    if ochiq:
        a = yumshoq(h["ochiq_t"] * 2.5)
        mx, my, ms = L["maqtov"]
        matn(q, mx, my + 16 * (1 - a), c["maqtov"], ms * (0.8 + 0.2 * sakrash(h["ochiq_t"] * 2.5)),
             YASHIL + (int(255 * a),))

    # kirish: pastdan siljib chiqadi; chiqish: chapga siljib yo'qoladi
    dx = z(-160 * yumshoq(chiq))
    dy = z(50 * (1 - yumshoq(kir)))
    alfa = min(yumshoq(kir * 1.6), 1 - yumshoq(chiq))
    if alfa < 1:
        q_img.putalpha(q_img.getchannel("A").point(lambda p: int(p * alfa)))
    img.paste(q_img, (dx, dy), q_img)

    if taymer_chiz and not ochiq and kir >= 1:
        taymer_qosh(img, h["qolgan"], h["taymer"])
    return img


def taymer_qosh(img, qolgan, taymer):
    """Taymerni rasmning ustiga chizadi (tez: faqat kichik qism o'zgaradi)."""
    L = tartib()
    d = ImageDraw.Draw(img)
    ulush = qolgan / taymer
    rang = YASHIL if ulush > .5 else SARIQ if ulush > .25 else QIZIL
    bx0, by0, bx1, by1 = L["taymer"]
    r = (by1 - by0) / 2
    d.rounded_rectangle([z(bx0), z(by0), z(bx1), z(by1)], radius=z(r), fill=SOYA)
    if ulush > .02:
        d.rounded_rectangle([z(bx0), z(by0), z(bx0 + (bx1 - bx0) * ulush), z(by1)],
                            radius=z(r), fill=rang)
    cx, cy, rr = L["doira"]
    d.ellipse([z(cx - rr), z(cy - rr), z(cx + rr), z(cy + rr)], fill=rang)
    matn(d, cx, cy + 2, str(max(1, math.ceil(qolgan - 1e-9))), 54, OQ)


def sarlavha_kadri(m1, m2, t=1.0, m3=None):
    img = toza_fon()
    q = Image.new("RGBA", (R.W, R.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(q)
    a = yumshoq(t)
    s = 0.85 + 0.15 * sakrash(t)
    kanal = kanal_bor()
    cx = R.LW / 2
    kw, kh = (480, 180) if not R.shorts else (310, 230)
    cy = R.LH / 2 + (40 if kanal else 0)
    karta(d, cx - kw * s, cy - kh * s, cx + kw * s, cy + kh * s, KARTA, radius=40)
    keng = kw * 2 - 60
    if kanal:
        r = 150
        d.ellipse([z(cx - r / 2 - 8), z(cy - kh - r / 2 - 8), z(cx + r / 2 + 8), z(cy - kh + r / 2 + 8)],
                  fill=KARTA)
        belgi = kanal_belgisi(z(r))
        q.paste(belgi, (z(cx - r / 2), z(cy - kh - r / 2)), belgi)
        satr = "   ".join(x for x in (KANAL["nomi"], KANAL["user"]) if x)
        matn(d, cx, cy - kh + 120, satr, sigdir(d, satr, 30, keng), XIRA)
        matn(d, cx, cy + 10, m1, sigdir(d, m1, 92, keng), MATN)
        pastki = m3 or m2
        matn(d, cx, cy + kh - 70, pastki, sigdir(d, pastki, 34, keng),
             VARIANT_RANGLARI[0] if m3 else XIRA)
    else:
        matn(d, cx, cy - 40, m1, sigdir(d, m1, 92, keng), MATN)
        matn(d, cx, cy + 80, m2, sigdir(d, m2, 34, keng), XIRA)
    q.putalpha(q.getchannel("A").point(lambda p: int(p * a)))
    img.paste(q, (0, 0), q)
    return img


# ------------------------------------------------------------ muqova (thumbnail)
AMAL_NOMI = {
    "uz": {"+": "qo'shish", "−": "ayirish", "×": "ko'paytirish", ":": "bo'lish"},
    "en": {"+": "addition", "−": "subtraction", "×": "multiplication", ":": "division"},
}


def mavzu(misollar, til):
    tartib_ = ["+", "−", "×", ":"]
    bor = {a for m, _ in misollar for a in qismlar(m)[1]}
    nomlar = [AMAL_NOMI[til][a] for a in tartib_ if a in bor]
    boglovchi = " va " if til == "uz" else " and "
    if len(nomlar) <= 1:
        return nomlar[0] if nomlar else ""
    return ", ".join(nomlar[:-1]) + boglovchi + nomlar[-1]


# Muqova ranglari: (nur 1, nur 2, maskot rangi). Har videoda tasodifiy tanlanadi.
MUQOVA_PALITRA = [
    ((255, 132, 0), (255, 176, 0), (37, 140, 255)),     # quyosh
    ((0, 166, 255), (51, 204, 255), (255, 140, 30)),    # osmon
    ((255, 51, 130), (255, 110, 170), (255, 210, 40)),  # pushti
    ((124, 58, 237), (160, 100, 255), (255, 200, 30)),  # binafsha
    ((16, 190, 100), (60, 220, 135), (255, 90, 140)),   # yashil
    ((240, 40, 60), (255, 90, 80), (40, 200, 255)),     # qizil
]
MQ_QORA = (25, 20, 70)
MQ_SARIQ = (255, 221, 0)


def _ochroq(c, k=0.35):
    return tuple(int(v + (255 - v) * k) for v in c[:3])


def _toqroq(c, k=0.35):
    return tuple(int(v * (1 - k)) for v in c[:3])


def _quyosh_nurlari(img, cx, cy, n, r1, r2):
    """Markazdan tarqaladigan rangli nurlar + chetlari biroz qoraygan fon."""
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, img.width, img.height], fill=r1)
    uz = max(img.width, img.height) * 2
    for i in range(n):
        if i % 2:
            continue
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        d.polygon([(z(cx), z(cy)), (z(cx) + uz * math.cos(a0), z(cy) + uz * math.sin(a0)),
                   (z(cx) + uz * math.cos(a1), z(cy) + uz * math.sin(a1))], fill=r2)
    # markazda yorug' nur, chetlarda soya (vinyetka)
    nur = Image.new("L", img.size, 0)
    ImageDraw.Draw(nur).ellipse([z(cx - 330), z(cy - 330), z(cx + 330), z(cy + 330)], fill=150)
    nur = nur.filter(ImageFilter.GaussianBlur(z(120)))
    img.paste(Image.new("RGB", img.size, (255, 255, 230)), (0, 0), nur)
    soya = Image.new("L", img.size, 170)
    ImageDraw.Draw(soya).ellipse([-z(R.LW * .15), -z(R.LH * .15), z(R.LW * 1.15), z(R.LH * 1.15)], fill=0)
    soya = soya.filter(ImageFilter.GaussianBlur(z(90)))
    img.paste(Image.new("RGB", img.size, MQ_QORA), (0, 0), soya)


def _qavariq_matn(d, x, y, s, ol, rang=OQ, chuqur=10, anchor="mm"):
    """Katta, qalin, 3D ko'rinishli matn: pastga cho'zilgan soya + qora chegara + rang."""
    f = F(ol)
    sw = z(max(4, ol / 11))
    for i in range(chuqur, 0, -1):
        d.text((z(x + i * .7), z(y + i)), s, font=f, fill=MQ_QORA, anchor=anchor,
               stroke_width=sw, stroke_fill=MQ_QORA)
    d.text((z(x), z(y)), s, font=f, fill=rang, anchor=anchor, stroke_width=sw, stroke_fill=MQ_QORA)


def _yulduz_shakl(cx, cy, r_tash, r_ich, uchlar, burchak=0.0):
    nuq = []
    for i in range(uchlar * 2):
        r = r_tash if i % 2 == 0 else r_ich
        a = burchak + math.pi * i / uchlar - math.pi / 2
        nuq.append((z(cx + r * math.cos(a)), z(cy + r * math.sin(a))))
    return nuq


def _savol_portlash(d, cx, cy, r):
    """Sariq "portlash" ichida katta qizil so'roq belgisi."""
    d.polygon([(px + z(8), py + z(10)) for px, py in _yulduz_shakl(cx, cy, r, r * .78, 14, .1)], fill=MQ_QORA)
    d.polygon(_yulduz_shakl(cx, cy, r, r * .78, 14, .1), fill=MQ_SARIQ, outline=MQ_QORA, width=z(6))
    _qavariq_matn(d, cx + 4, cy + 4, "?", r * 1.35, rang=(240, 30, 60), chuqur=6)


def _uchqunlar(d, joylar, rang=OQ):
    for x, y, r in joylar:
        d.polygon(_yulduz_shakl(x, y, r, r * .32, 4), fill=rang)


def _maskot(img, cx, cy, r, rang, qarash=-1):
    """Raqamjon — dumaloq, katta ko'zli, hayratlangan quvnoq qahramon (o'zimizniki).
    qarash: -1 chapga, 1 o'ngga qaraydi."""
    q = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(q)
    ch = z(max(3, r / 22))
    toq = _toqroq(rang, .45)
    # soya
    d.ellipse([z(cx - r * .8), z(cy + r * 1.05), z(cx + r * .8), z(cy + r * 1.25)], fill=(0, 0, 0, 70))
    # oyoqlar
    for s in (-1, 1):
        d.ellipse([z(cx + s * r * .42 - r * .3), z(cy + r * .82), z(cx + s * r * .42 + r * .3), z(cy + r * 1.15)],
                  fill=toq + (255,), outline=MQ_QORA, width=ch)
    # qo'llar: biri tepaga (hayrat), biri yonga
    for (x0, y0, x1, y1) in [(cx - qarash * r * .85, cy + r * .05, cx - qarash * r * 1.35, cy - r * .55),
                             (cx + qarash * r * .85, cy + r * .2, cx + qarash * r * 1.25, cy + r * .45)]:
        d.line([z(x0), z(y0), z(x1), z(y1)], fill=MQ_QORA, width=z(r * .2))
        d.line([z(x0), z(y0), z(x1), z(y1)], fill=toq + (255,), width=z(r * .2) - 2 * ch)
        d.ellipse([z(x1 - r * .16), z(y1 - r * .16), z(x1 + r * .16), z(y1 + r * .16)],
                  fill=OQ + (255,), outline=MQ_QORA, width=ch)
    # tana
    d.ellipse([z(cx - r), z(cy - r), z(cx + r), z(cy + r)], fill=rang + (255,), outline=MQ_QORA, width=ch * 2)
    d.arc([z(cx - r * .84), z(cy - r * .84), z(cx + r * .84), z(cy + r * .84)], 195, 235,
          fill=(255, 255, 255, 150), width=z(r * .09))
    # antenna-yulduzcha
    d.line([z(cx), z(cy - r), z(cx + r * .12), z(cy - r * 1.32)], fill=MQ_QORA, width=ch)
    d.polygon(_yulduz_shakl(cx + r * .12, cy - r * 1.38, r * .2, r * .09, 5), fill=MQ_SARIQ + (255,),
              outline=MQ_QORA, width=max(1, ch // 2))
    # ko'zlar
    for s in (-1, 1):
        ex, ey = cx + s * r * .36, cy - r * .12
        d.ellipse([z(ex - r * .27), z(ey - r * .33), z(ex + r * .27), z(ey + r * .33)], fill=OQ + (255,),
                  outline=MQ_QORA, width=ch)
        px = ex + qarash * r * .1
        d.ellipse([z(px - r * .14), z(ey - r * .1), z(px + r * .14), z(ey + r * .2)], fill=MQ_QORA + (255,))
        d.ellipse([z(px - r * .07), z(ey - r * .05), z(px + r * .01), z(ey + r * .03)], fill=OQ + (255,))
        # qosh (ko'tarilgan)
        d.arc([z(ex - r * .26), z(ey - r * .62), z(ex + r * .26), z(ey - r * .3)], 200, 340,
              fill=MQ_QORA, width=ch * 2)
        # yonoq
        d.ellipse([z(ex + s * r * .12 - r * .14), z(cy + r * .28), z(ex + s * r * .12 + r * .14),
                   z(cy + r * .42)], fill=(255, 90, 120, 120))
    # og'iz: hayratdan ochilgan "O"
    d.ellipse([z(cx - r * .16), z(cy + r * .3), z(cx + r * .16), z(cy + r * .66)], fill=(150, 20, 40, 255),
              outline=MQ_QORA, width=ch)
    d.ellipse([z(cx - r * .09), z(cy + r * .5), z(cx + r * .09), z(cy + r * .64)], fill=(255, 110, 130, 255))
    img.paste(q, (0, 0), q)


def _lenta(img, cx, cy, s, ol, fon, rang, burchak, eng_keng):
    """Qiyshaygan rangli lenta ustida matn (masalan "YECHA OLASANMI?")."""
    q = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(q)
    ol = sigdir(d, s, ol, eng_keng)
    w = d.textlength(s, font=F(ol)) / R.K + ol * 1.1
    h = ol * 1.55
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    d.rounded_rectangle([z(x0 + 8), z(y0 + 10), z(x1 + 8), z(y1 + 10)], radius=z(18), fill=MQ_QORA + (255,))
    d.rounded_rectangle([z(x0), z(y0), z(x1), z(y1)], radius=z(18), fill=fon + (255,), outline=MQ_QORA,
                        width=z(5))
    d.text((z(cx), z(cy + 2)), s, font=F(ol), fill=rang + (255,), anchor="mm", stroke_width=z(ol / 12),
           stroke_fill=MQ_QORA + (255,))
    q = q.rotate(burchak, resample=Image.BICUBIC, center=(z(cx), z(cy)))
    img.paste(q, (0, 0), q)


def _sekundomer(d, cx, cy, r, s):
    ch = z(max(3, r / 12))
    d.rounded_rectangle([z(cx - r * .2), z(cy - r * 1.32), z(cx + r * .2), z(cy - r * .9)], radius=z(r * .08),
                        fill=(240, 40, 60), outline=MQ_QORA, width=ch)
    d.ellipse([z(cx - r), z(cy - r), z(cx + r), z(cy + r)], fill=OQ, outline=MQ_QORA, width=ch * 2)
    d.arc([z(cx - r * .8), z(cy - r * .8), z(cx + r * .8), z(cy + r * .8)], -90, 60, fill=(240, 40, 60),
          width=z(r * .16))
    matn(d, cx, cy + r * .05, s, sigdir(d, s, r * .95, r * 1.5), MQ_QORA)


def _namuna_misol(misollar):
    """Muqova uchun bitta qisqa, o'rtacha qiyinlikdagi misol."""
    ikki = [x for x in misollar if len(qismlar(x[0])[0]) == 2] or list(misollar)
    ornatilgan = sorted(ikki, key=lambda x: (qiyinlik(*x), x[1]))
    m = ornatilgan[min(len(ornatilgan) - 1, int(len(ornatilgan) * .7))][0]
    return m if len(m) <= 9 else min(ornatilgan, key=lambda x: abs(len(x[0]) - 7))[0]


VIKTORINA_RANGLAR = [(235, 40, 50), (30, 110, 230), (245, 130, 20)]  # A, B, C doiralari
MQ_PUSHTI = (232, 0, 120)


def _globus(img, cx, cy, r):
    """Kodda chizilgan kichik yer shari (rangli emoji o'rniga)."""
    q = Image.new("RGBA", (z(r * 2) + 4, z(r * 2) + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(q)
    w = z(r * 2)
    d.ellipse([0, 0, w, w], fill=(40, 150, 245, 255), outline=MQ_QORA + (255,), width=z(4))
    yashil = (60, 190, 80, 255)
    for x, y, a, b in [(.18, .2, .32, .3), (.28, .45, .22, .35), (.6, .15, .3, .25), (.62, .5, .25, .3),
                       (.45, .72, .2, .15)]:
        d.ellipse([w * x, w * y, w * (x + a), w * (y + b)], fill=yashil)
    niqob = Image.new("L", q.size, 0)
    ImageDraw.Draw(niqob).ellipse([z(4), z(4), w - z(4), w - z(4)], fill=255)
    ichki = Image.new("RGBA", q.size, (0, 0, 0, 0))
    ichki.paste(q, (0, 0), niqob)
    d2 = ImageDraw.Draw(ichki)
    d2.ellipse([0, 0, w, w], outline=MQ_QORA + (255,), width=z(4))
    d2.arc([w * .12, w * .1, w * .6, w * .6], 200, 260, fill=(255, 255, 255, 170), width=z(r * .1))
    img.paste(ichki, (z(cx - r), z(cy - r)), ichki)


def _sariq_sarlavha(d, cx, cy, s, ol, eng_keng):
    ol = sigdir(d, s, ol, eng_keng)
    _qavariq_matn(d, cx, cy, s, ol, rang=MQ_SARIQ, chuqur=7)
    return d.textlength(s, font=F(ol)) / R.K


def _izoh_pill(d, cx, cy, son, qolgani, ol):
    """Sariq pill: qizil son + to'q matn ("50 ta davlat")."""
    s1, s2 = str(son), " " + qolgani
    w1, w2 = d.textlength(s1, font=F(ol)) / R.K, d.textlength(s2, font=F(ol)) / R.K
    w, h = w1 + w2 + ol * 1.4, ol * 1.5
    x0 = cx - w / 2
    d.rounded_rectangle([z(x0 + 5), z(cy - h / 2 + 7), z(x0 + w + 5), z(cy + h / 2 + 7)], radius=z(h / 2),
                        fill=MQ_QORA)
    d.rounded_rectangle([z(x0), z(cy - h / 2), z(x0 + w), z(cy + h / 2)], radius=z(h / 2), fill=MQ_SARIQ,
                        outline=MQ_QORA, width=z(4))
    x = x0 + ol * .7
    matn(d, x, cy + 1, s1, ol, (225, 20, 50), anchor="lm")
    matn(d, x + w1, cy + 1, s2, ol, MQ_QORA, anchor="lm")


def _savol_belgi(img, cx, cy, ol, burchak):
    q = Image.new("RGBA", img.size, (0, 0, 0, 0))
    _qavariq_matn(ImageDraw.Draw(q), cx, cy, "?", ol, rang=MQ_SARIQ, chuqur=6)
    q = q.rotate(burchak, resample=Image.BICUBIC, center=(z(cx), z(cy)))
    img.paste(q, (0, 0), q)


def _javob_pill(d, x0, y0, x1, y1, harf, s, rang):
    h = y1 - y0
    d.rounded_rectangle([z(x0 + 5), z(y0 + 7), z(x1 + 5), z(y1 + 7)], radius=z(h / 2), fill=MQ_QORA)
    d.rounded_rectangle([z(x0), z(y0), z(x1), z(y1)], radius=z(h / 2), fill=OQ, outline=MQ_QORA, width=z(4))
    r = h / 2 + 4
    cx, cy = x0 + r - 6, (y0 + y1) / 2
    d.ellipse([z(cx - r), z(cy - r), z(cx + r), z(cy + r)], fill=OQ, outline=MQ_QORA, width=z(4))
    d.ellipse([z(cx - r + 7), z(cy - r + 7), z(cx + r - 7), z(cy + r - 7)], fill=rang)
    matn(d, cx, cy + 1, harf, h * .62, OQ, stroke_width=z(2), stroke_fill=_toqroq(rang, .3))
    keng = x1 - (cx + r) - 30
    matn(d, (cx + r + x1) / 2, cy + 1, s, sigdir(d, s, h * .5, keng), MQ_QORA)


def _viktorina_muqova(yol, shorts, sarlavha, son, qolgani, belgi, chap, javoblar):
    """Viktorina uslubidagi muqova: pushti ramka, ko'k quyosh nurlari, sariq 3D sarlavha,
    sariq pill, chapda katta oq karta (chap(img, x0, y0, x1, y1) chizadi), o'ngda A/B/C javoblar.
    belgi: "globus" yoki "maskot" — sarlavha yonidagi rasm."""
    rejim(shorts, K=2.0 if not shorts else 3.0)
    img = Image.new("RGB", (R.W, R.H), MQ_PUSHTI)
    ram = 16 if not shorts else 20
    fon = Image.new("RGB", (R.W, R.H))
    _quyosh_nurlari(fon, R.LW / 2, R.LH * (.55 if not shorts else .5), 32, (0, 92, 215), (20, 135, 255))
    niqob = Image.new("L", img.size, 0)
    ImageDraw.Draw(niqob).rounded_rectangle([z(ram), z(ram), z(R.LW - ram), z(R.LH - ram)], radius=z(34),
                                            fill=255)
    img.paste(fon, (0, 0), niqob)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([z(ram), z(ram), z(R.LW - ram), z(R.LH - ram)], radius=z(34), outline=MQ_QORA,
                        width=z(5))

    def belgi_qoy(x, y, r):
        if belgi == "globus":
            _globus(img, x, y, r)
        else:
            _maskot(img, x, y + r * .1, r * .72, (255, 200, 30), qarash=-1)

    harflar = "ABC"
    if not shorts:
        if belgi == "maskot":   # katta qahramon chapda, sarlavha o'ngroqda
            _sariq_sarlavha(d, 710, 82, sarlavha, 112, 820)
            _maskot(img, 165, 132, 82, (255, 200, 30), qarash=1)
            d = ImageDraw.Draw(img)
            _izoh_pill(d, 710, 180, son, qolgani, 52)
        else:
            w = _sariq_sarlavha(d, 600, 78, sarlavha, 96, 900)
            belgi_qoy(600 + w / 2 + 62, 74, 48)
            d = ImageDraw.Draw(img)
            _izoh_pill(d, 640, 170, son, qolgani, 48)
            _savol_belgi(img, 80, 175, 110, 12)
        _savol_belgi(img, 1200, 175, 110, -12)
        d = ImageDraw.Draw(img)
        cx0, cy0, cx1, cy1 = 50, 240, 650, 660
        d.rounded_rectangle([z(cx0 + 6), z(cy0 + 9), z(cx1 + 6), z(cy1 + 9)], radius=z(30), fill=MQ_QORA)
        d.rounded_rectangle([z(cx0), z(cy0), z(cx1), z(cy1)], radius=z(30), fill=OQ, outline=MQ_QORA, width=z(5))
        chap(img, cx0 + 26, cy0 + 26, cx1 - 26, cy1 - 26)
        d = ImageDraw.Draw(img)
        for i, s in enumerate(javoblar):
            y = 285 + i * 128
            _javob_pill(d, 700, y, 1235, y + 100, harflar[i], s, VIKTORINA_RANGLAR[i])
    else:
        _sariq_sarlavha(d, 360, 115, sarlavha, 104, 650)
        _izoh_pill(d, 360, 245, son, qolgani, 54)
        belgi_qoy(605, 245, 50)
        _savol_belgi(img, 90, 250, 100, 12)
        d = ImageDraw.Draw(img)
        cx0, cy0, cx1, cy1 = 55, 330, 665, 760
        d.rounded_rectangle([z(cx0 + 6), z(cy0 + 9), z(cx1 + 6), z(cy1 + 9)], radius=z(30), fill=MQ_QORA)
        d.rounded_rectangle([z(cx0), z(cy0), z(cx1), z(cy1)], radius=z(30), fill=OQ, outline=MQ_QORA, width=z(5))
        chap(img, cx0 + 26, cy0 + 26, cx1 - 26, cy1 - 26)
        d = ImageDraw.Draw(img)
        for i, s in enumerate(javoblar):
            y = 820 + i * 140
            _javob_pill(d, 85, y, 650, y + 108, harflar[i], s, VIKTORINA_RANGLAR[i])
    img = img.resize((1280, 720) if not shorts else (1080, 1920), Image.LANCZOS)
    img.save(yol, quality=93)
    return yol


def muqova_yarat(misollar, til, shorts, yol, taymer):
    """YouTube uchun viktorina uslubidagi muqova (Long: 1280×720, Shorts: 1080×1920)."""
    namuna = _namuna_misol(misollar)
    javob = dict(misollar)[namuna]
    sarlavha = "Misolni yeching" if til == "uz" else "Solve it!"
    qolgani = "ta misol" if til == "uz" else "problems"

    def chap(img, x0, y0, x1, y1):
        d = ImageDraw.Draw(img)
        s = namuna + " = ?"
        ol = sigdir(d, s, 180, x1 - x0 - 20)
        _qavariq_matn(d, (x0 + x1) / 2, y0 + (y1 - y0) * .34, s, ol, rang=(30, 110, 230), chuqur=8)
        sek = "soniya" if til == "uz" else "seconds"
        _sekundomer(d, (x0 + x1) / 2 - 95, y1 - 75, 62, f"{taymer:g}")
        matn(d, (x0 + x1) / 2 + 92, y1 - 72, sek, sigdir(d, sek, 58, 220), (225, 20, 50))

    return _viktorina_muqova(yol, shorts, sarlavha, len(misollar), qolgani, "maskot", chap,
                             [str(v) for v in variantlar(javob)])


def bayroq_muqova(savollar, til, shorts, yol):
    """Bayroqjon muqovasi: viktorina uslubi, chapda katta bayroq, o'ngda 3 ta davlat nomi."""
    kalit, vars_, _ = savollar[0]
    nom = lambda k: BAYROQ[k][1 if til == "uz" else 2].upper()  # noqa: E731
    sarlavha = "Bayroqni toping" if til == "uz" else "Guess the flag"
    qolgani = "ta davlat" if til == "uz" else "countries"

    def chap(img, x0, y0, x1, y1):
        br = bayroq_rasm(kalit, z(x1 - x0), z(y1 - y0))
        px, py = z((x0 + x1) / 2) - br.width // 2, z((y0 + y1) / 2) - br.height // 2
        img.paste(br, (px, py))
        ImageDraw.Draw(img).rectangle([px, py, px + br.width - 1, py + br.height - 1], outline=(203, 213, 225),
                                      width=z(2))

    return _viktorina_muqova(yol, shorts, sarlavha, len(savollar), qolgani, "globus", chap,
                             [nom(k) for k in vars_])


# ------------------------------------------------------------ YouTube matni
def youtube_matni(misollar, til, shorts, taymer, qism=None, qismlar_soni=1):
    n = len(misollar)
    mv = mavzu(misollar, til)
    eng = max(qiyinlik(*m) for m in misollar)
    teg_amal = {"+": ("qoshish", "addition"), "−": ("ayirish", "subtraction"),
                "×": ("kopaytirish", "multiplication"), ":": ("bolish", "division")}
    bor = [a for a in ["+", "−", "×", ":"] if any(a in qismlar(m)[1] for m, _ in misollar)]
    kanal = KANAL["nomi"]
    user = KANAL["user"]
    if til == "uz":
        daraja = ("maktabgacha yoshdagi bolalar (4–6 yosh)" if eng <= 2 else
                  "1–2-sinf o'quvchilari" if eng <= 4 else "2–3-sinf o'quvchilari")
        q = f" ({qism}-qism)" if qism and qismlar_soni > 1 else ""
        if shorts:
            nomi = f"{n} ta misol: {mv} — 5 soniyada top! 🧠{q} #shorts"
        else:
            nomi = f"Bolalar uchun matematika: {mv.capitalize()} | {n} ta misol | Aqliy hisob 🧠{q}"
        tavsif = (
            f"Bolalar uchun qiziqarli matematika darsi! 🧮\n"
            f"Bu videoda {n} ta misol bor ({mv}). Har bir misolga {taymer:g} soniya vaqt beriladi: "
            f"o'yla, to'g'ri javobni top va tekshir! Misollar osondan qiyinga qarab boradi, "
            f"javobdan keyin esa oson yechim yo'li ko'rsatiladi.\n\n"
            f"✅ Kimlar uchun: {daraja}\n"
            f"🧠 Foydasi: aqliy hisob, diqqat va tez fikrlashni rivojlantiradi\n"
            f"💬 Javoblaringizni izohlarda yozing!\n\n"
            + (f"📺 {kanal}" + (f" — obuna bo'ling: {user}" if user else "") + "\n" if kanal or user else "")
            + "👍 Video yoqqan bo'lsa, layk bosing va do'stlaringizga ulashing!\n\n")
        hesh = (["#shorts"] if shorts else []) + ["#matematika", "#bolalaruchun", "#aqliyhisob"] + \
               [f"#{teg_amal[a][0]}" for a in bor] + ["#misollar", "#maktab", "#talim"]
        teglar = ["matematika", "bolalar uchun matematika", "aqliy hisob", "misollar",
                  "matematika darsi", "1-sinf matematika", "2-sinf matematika",
                  "bolalar uchun ta'lim", "o'zbekcha darslar"] + [AMAL_NOMI["uz"][a] for a in bor]
    else:
        daraja = ("preschool kids (ages 4–6)" if eng <= 2 else
                  "grades 1–2" if eng <= 4 else "grades 2–3")
        q = f" (Part {qism})" if qism and qismlar_soni > 1 else ""
        if shorts:
            nomi = f"Can you solve {n} {mv} problems? ⏱ 5 seconds each 🧠{q} #shorts"
        else:
            nomi = f"Math for Kids: {mv.title()} | {n} Problems | Mental Math 🧠{q}"
        tavsif = (
            f"A fun math lesson for kids! 🧮\n"
            f"This video has {n} problems ({mv}). You have {taymer:g} seconds for each one: "
            f"think, find the right answer and check! Problems go from easy to hard, and after "
            f"each answer an easy way to solve it is shown.\n\n"
            f"✅ For: {daraja}\n"
            f"🧠 Builds mental math, focus and quick thinking\n"
            f"💬 Write your answers in the comments!\n\n"
            + (f"📺 {kanal}" + (f" — subscribe: {user}" if user else "") + "\n" if kanal or user else "")
            + "👍 If you liked the video, give it a like and share it with friends!\n\n")
        hesh = (["#shorts"] if shorts else []) + ["#math", "#mathforkids", "#mentalmath"] + \
               [f"#{teg_amal[a][1]}" for a in bor] + ["#kidslearning", "#education"]
        teglar = ["math for kids", "mental math", "kids math", "math quiz", "math practice",
                  "learning for kids", "kindergarten math", "1st grade math",
                  "2nd grade math"] + [AMAL_NOMI["en"][a] for a in bor]
    tavsif += " ".join(hesh)
    if len(nomi) > 100:
        nomi = nomi[:97] + "..."
    return {"nomi": nomi, "tavsif": tavsif, "teglar": ", ".join(teglar)}


# ------------------------------------------------------------ ovoz
def _sig(n, f):
    return [f(i / SAMPLE_RATE) for i in range(n)]


def ovoz_turi(tur):
    """5 xil taymer ovozi: (tik, javob ovozi)."""
    sr = SAMPLE_RATE
    if tur == 0:      # yog'och qoshiq (wood block)
        tik = _sig(int(sr * .07), lambda t: .5 * math.sin(2 * math.pi * 1200 * t) * math.exp(-t * 60))
    elif tur == 1:    # qo'ng'iroqcha
        tik = _sig(int(sr * .25), lambda t: .3 * (math.sin(2 * math.pi * 1568 * t)
                                                  + .5 * math.sin(2 * math.pi * 3136 * t)) * math.exp(-t * 14))
    elif tur == 2:    # baraban
        tik = _sig(int(sr * .15), lambda t: .6 * math.sin(2 * math.pi * (140 - 300 * t) * t) * math.exp(-t * 25))
    elif tur == 3:    # ksilofon
        tik = _sig(int(sr * .18), lambda t: .4 * math.sin(2 * math.pi * 880 * t)
                   * math.exp(-t * 22) * (1 + .3 * math.sin(2 * math.pi * 6 * t)))
    else:             # "pop" pufakcha
        tik = _sig(int(sr * .09), lambda t: .45 * math.sin(2 * math.pi * (400 + 4000 * t) * t) * math.exp(-t * 35))
    akkordlar = [(523, 659, 784), (587, 740, 880), (659, 831, 988), (523, 698, 880), (440, 554, 659)]
    ding = []
    for k, f in enumerate(akkordlar[tur]):
        bosh = int(sr * .09 * k)
        nota = _sig(int(sr * .5), lambda t, f=f: .22 * math.sin(2 * math.pi * f * t) * math.exp(-t * 5))
        ding += [0.0] * max(0, bosh + len(nota) - len(ding))
        for i, v in enumerate(nota):
            ding[bosh + i] += v
    return tik, ding


_MUSIQA_KESH = {}


def fon_musiqasi(tur="tinch"):
    """
    Dastur o'zi yaratadigan musiqa (mualliflik huquqi muammosi yo'q).
    "tinch": matematikaga mos, diqqatni chalg'itmaydigan. Do-major: C – Am – F – G, 100 BPM,
    yumshoq akkord fonida marimba arpedjiosi va past bas.
    "jang": Raqamlar jangi uchun g'ayratli kuy (124 BPM, pulsli bas, tez arpedjio, baraban).
    """
    if isinstance(tur, int):
        return musiqa_trek(tur)
    if tur in _MUSIQA_KESH:
        return _MUSIQA_KESH[tur]
    if tur == "jang":
        return _jang_musiqasi()
    sr = SAMPLE_RATE
    zarb = 60 / 100
    takt = 4 * zarb
    hz = lambda n: 440 * 2 ** ((n - 69) / 12)
    akkordlar = [(48, [60, 64, 67]), (45, [57, 60, 64]), (41, [53, 57, 60]), (43, [55, 59, 62])]
    naqshlar = [[0, 1, 2, 3, 2, 1, 0, 1], [0, 2, 1, 3, 2, 3, 1, 2]]
    jami_takt = 8
    buf = [0.0] * int(sr * takt * jami_takt)

    def qosh(bosh, davom, f, kuch, sondirish, hujum=0.005, garmonika=0.0):
        s0 = int(bosh * sr)
        n = int(davom * sr)
        w = 2 * math.pi * f / sr
        for i in range(n):
            j = (s0 + i) % len(buf)   # halqa oxiridagi "dum" boshiga o'raladi
            t = i / sr
            kon = min(1.0, t / hujum) * math.exp(-t * sondirish)
            buf[j] += kuch * kon * (math.sin(w * i) + garmonika * math.sin(4 * w * i))

    for b in range(jami_takt):
        bas, uch = akkordlar[b % 4]
        t0 = b * takt
        for n in uch:
            qosh(t0, takt + 0.4, hz(n), 0.05, 0.6, hujum=0.35)
        qosh(t0, zarb * 2, hz(bas), 0.22, 2.2, hujum=0.01)
        qosh(t0 + 2 * zarb, zarb * 2, hz(bas), 0.16, 2.2, hujum=0.01)
        notalar = uch + [uch[0] + 12]
        naqsh = naqshlar[(b // 4) % 2]
        for k, idx in enumerate(naqsh):
            qosh(t0 + k * zarb / 2, 0.5, hz(notalar[idx] + 12), 0.09, 7.0, garmonika=0.25)
    eng = max(abs(v) for v in buf) or 1.0
    _MUSIQA_KESH["tinch"] = [v / eng for v in buf]
    return _MUSIQA_KESH["tinch"]


def _jang_musiqasi():
    sr = SAMPLE_RATE
    zarb = 60 / 124
    takt = 4 * zarb
    hz = lambda n: 440 * 2 ** ((n - 69) / 12)  # noqa: E731
    # C – G – Am – F (qahramonona, lekin quvnoq)
    akkordlar = [(48, [60, 64, 67]), (43, [55, 59, 62]), (45, [57, 60, 64]), (41, [53, 57, 60])]
    naqshlar = [[0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 3, 2, 3, 2, 1], [0, 2, 1, 3, 0, 2, 1, 3, 3, 2, 1, 0, 1, 2, 3, 2]]
    jami_takt = 8
    buf = [0.0] * int(sr * takt * jami_takt)

    def qosh(bosh, davom, f, kuch, sondirish, hujum=0.004, garmonika=0.0, f_oxir=None):
        s0, n = int(bosh * sr), int(davom * sr)
        faza = 0.0
        for i in range(n):
            j = (s0 + i) % len(buf)
            t = i / sr
            ff = f if f_oxir is None else f + (f_oxir - f) * i / n
            faza += 2 * math.pi * ff / sr
            kon = min(1.0, t / hujum) * math.exp(-t * sondirish)
            buf[j] += kuch * kon * (math.sin(faza) + garmonika * math.sin(3 * faza))

    for b in range(jami_takt):
        bas, uch = akkordlar[b % 4]
        t0 = b * takt
        for n in uch:
            qosh(t0, takt + .3, hz(n), .03, .7, hujum=.25)
        for e in range(8):
            qosh(t0 + e * zarb / 2, zarb / 2, hz(bas), .2 if e % 2 == 0 else .13, 7, garmonika=.15)
        notalar = uch + [uch[0] + 12]
        for k, idx in enumerate(naqshlar[(b // 4) % 2]):
            qosh(t0 + k * zarb / 4, .22, hz(notalar[idx] + 12), .055, 12, garmonika=.2)
        for z_ in range(4):
            qosh(t0 + z_ * zarb, .2, 110, .45, 16, hujum=.002, f_oxir=40)      # baraban (kick)
        for z_ in (1, 3):
            qosh(t0 + z_ * zarb, .12, 220, .12, 25, hujum=.002, f_oxir=160)    # qarsak o'rniga yengil zarb
    eng = max(abs(v) for v in buf) or 1.0
    _MUSIQA_KESH["jang"] = [v / eng for v in buf]
    return _MUSIQA_KESH["jang"]


# ------------------------------------------------------------ musiqa kutubxonasi (30 ta kuy)
# Hamma kuylar shu dasturning o'zida, sinus tonlardan yaratiladi: hech qanday begona fayl, namuna
# yoki yozuv ishlatilmaydi. Litsenziya: Bilimjon Studio o'zi yaratgan original musiqa — videolaringizda
# (YouTube ham) erkin ishlatasiz, Content ID da da'vo bo'lmaydi.
MUSIQA_LITSENZIYA = "Bilimjon Studio ichida yaratilgan original kuy — erkin foydalanish (mualliflik muammosi yo'q)"
KESH_PAPKA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raqamjon_kesh")

# tembrlar: (garmonikalar [(ko'paytma, kuch)], hujum, so'nish, vibrato)
TEMBRLAR = {
    "marimba":  ([(1, 1), (4, .25)], .004, 7.0, 0),
    "qongiroq": ([(1, 1), (2.76, .3), (5.4, .1)], .003, 2.6, 0),
    "kalimba":  ([(1, 1), (3, .16), (6.1, .05)], .004, 4.5, 0),
    "pianino":  ([(1, 1), (2, .42), (3, .18), (4, .08)], .004, 3.2, 0),
    "fleyta":   ([(1, 1), (2, .1), (3, .04)], .07, .9, .005),
    "quticha":  ([(1, 1), (3, .2), (4.2, .08)], .002, 4.0, 0),
    "torli":    ([(1, 1), (2, .5), (3, .3), (4, .15), (5, .08)], .003, 5.5, 0),
}
# akkord pog'onalari (tonikaga nisbatan yarim tonlar): (bas, [uch tovush])
_PG = {"I": (0, [0, 4, 7]), "ii": (2, [2, 5, 9]), "iii": (4, [4, 7, 11]), "IV": (5, [5, 9, 12]),
       "V": (7, [7, 11, 14]), "vi": (9, [9, 12, 16]), "i": (0, [0, 3, 7]), "iv": (5, [5, 8, 12]),
       "VI": (8, [8, 12, 15]), "VII": (10, [10, 14, 17]), "v": (7, [7, 10, 14]), "III": (3, [3, 7, 10])}
_YURISHLAR = [["I", "vi", "IV", "V"], ["I", "V", "vi", "IV"], ["vi", "IV", "I", "V"], ["I", "IV", "vi", "V"],
              ["ii", "V", "I", "vi"], ["I", "iii", "IV", "V"], ["IV", "V", "iii", "vi"], ["I", "IV", "I", "V"],
              ["i", "VI", "III", "VII"], ["i", "iv", "VI", "v"]]
_ARP = [[0, 1, 2, 3, 2, 1, 0, 1], [0, 2, 1, 3, 2, 3, 1, 2], [0, 1, 2, 1, 3, 2, 1, 2], [3, 2, 1, 0, 1, 2, 3, 2],
        [0, -1, 1, -1, 2, -1, 1, -1], [0, 2, 3, 2, 0, 2, 3, 2], [0, -1, 2, 1, -1, 3, 2, -1]]

# (nomi, kayfiyati, BPM, tonika (MIDI), yurish, arpedjio tembri, arp naqshi, bas, baraban, ohang tembri, urug')
#  bas: 0 = uzun, 1 = ikki zarb, 2 = sakkizlik puls, 3 = tonika-kvinta;  baraban: 0 yo'q, 1 yengil, 2 quvnoq
MUSIQALAR = [
    ("Tinch hisob",        "tinch",    100, 60, 0, "marimba",  0, 1, 0, None,      1),
    ("Quyoshli tong",      "quvnoq",   112, 62, 1, "kalimba",  1, 1, 1, "fleyta",  2),
    ("Yulduzli tun",       "mayin",     76, 57, 2, "qongiroq", 3, 0, 0, None,      3),
    ("Kapalaklar raqsi",   "quvnoq",   120, 64, 3, "marimba",  2, 2, 2, "quticha", 4),
    ("Bulutlar ustida",    "mayin",     84, 60, 5, "pianino",  0, 0, 0, "fleyta",  5),
    ("Raqamlar bog'i",     "quvnoq",   108, 65, 0, "torli",    4, 3, 1, "marimba", 6),
    ("Kichik kashfiyot",   "diqqat",    96, 62, 4, "pianino",  1, 1, 0, None,      7),
    ("Yomg'ir tomchilari", "mayin",     90, 57, 8, "kalimba",  6, 0, 0, None,      8),
    ("Sehrli quticha",     "mayin",     88, 67, 1, "quticha",  3, 0, 0, None,      9),
    ("Quvnoq qadamlar",    "quvnoq",   124, 60, 7, "marimba",  5, 3, 2, "fleyta", 10),
    ("Tog' shabadasi",     "tinch",     92, 55, 2, "torli",    0, 1, 0, "fleyta", 11),
    ("Bilimlar yo'li",     "diqqat",   100, 64, 6, "pianino",  2, 1, 1, None,     12),
    ("Shirin tush",        "mayin",     72, 60, 3, "qongiroq", 0, 0, 0, "fleyta", 13),
    ("Velosiped sayri",    "quvnoq",   126, 62, 1, "torli",    4, 2, 2, "kalimba", 14),
    ("Bahor bog'i",        "quvnoq",   110, 67, 5, "kalimba",  1, 3, 1, "quticha", 15),
    ("O'ylab ko'r",        "diqqat",    94, 57, 9, "pianino",  6, 1, 0, None,     16),
    ("Dengiz qirg'og'i",   "tinch",     86, 59, 2, "marimba",  3, 0, 0, "fleyta", 17),
    ("Kosmik sayohat",     "sirli",    100, 57, 8, "qongiroq", 1, 2, 1, None,     18),
    ("Oltin kuz",          "tinch",     96, 60, 9, "torli",    2, 1, 0, "pianino", 19),
    ("Qor parchalari",     "mayin",     80, 72, 0, "quticha",  6, 0, 0, None,     20),
    ("Sport maydoni",      "g'ayratli", 128, 64, 7, "marimba", 4, 2, 2, "torli",  21),
    ("Kitob olami",        "diqqat",    90, 62, 4, "pianino",  0, 1, 0, "fleyta", 22),
    ("Kamalak",            "quvnoq",   116, 65, 3, "kalimba",  5, 3, 1, "marimba", 23),
    ("Oy nuri",            "sirli",     78, 55, 9, "qongiroq", 3, 0, 0, None,     24),
    ("Robotlar o'yini",    "g'ayratli", 122, 60, 1, "torli",   6, 2, 2, "quticha", 25),
    ("Gullar vals",        "mayin",     88, 64, 6, "pianino",  1, 0, 0, "kalimba", 26),
    ("Do'stlar bilan",     "quvnoq",   114, 62, 0, "marimba",  2, 3, 1, "fleyta", 27),
    ("Sirli o'rmon",       "sirli",     92, 57, 8, "kalimba",  4, 1, 0, None,     28),
    ("Yulduzcha sanoq",    "diqqat",   104, 67, 5, "quticha",  0, 1, 1, None,     29),
    ("Katta g'alaba",      "g'ayratli", 118, 60, 3, "torli",   5, 2, 2, "pianino", 30),
]


def _nota_tolqin(f, davom, tembr, kuch, kesh):
    k = (round(f, 2), round(davom, 3), tembr, round(kuch, 3))
    if k in kesh:
        return kesh[k]
    garm, hujum, sond, vib = TEMBRLAR[tembr]
    sr = SAMPLE_RATE
    n = int(davom * sr)
    ws = [(2 * math.pi * f * m / sr, a) for m, a in garm if f * m < sr / 2.2]
    jami_a = sum(a for _, a in ws) or 1
    out = [0.0] * n
    sin, exp = math.sin, math.exp
    for i in range(n):
        t = i / sr
        kon = (t / hujum if t < hujum else 1.0) * exp(-t * sond)
        if i > n - 400:
            kon *= (n - i) / 400
        v = 1 + vib * sin(2 * math.pi * 5.2 * t) if vib else 1
        out[i] = kuch * kon * sum(a * sin(w * i * v) for w, a in ws) / jami_a
    kesh[k] = out
    return out


def _qosh_buf(buf, s0, tolqin):
    L = len(buf)
    s0 %= L
    n = len(tolqin)
    if s0 + n <= L:
        buf[s0:s0 + n] = [a + b for a, b in zip(buf[s0:s0 + n], tolqin)]
    else:
        k = L - s0
        buf[s0:] = [a + b for a, b in zip(buf[s0:], tolqin[:k])]
        _qosh_buf(buf, 0, tolqin[k:])


def _baraban(tur, rnd):
    sr = SAMPLE_RATE
    if tur == "kick":
        n, faza, out = int(sr * .18), 0.0, []
        for i in range(n):
            t = i / sr
            faza += 2 * math.pi * (45 + 70 * math.exp(-t * 30)) / sr
            out.append(.55 * math.sin(faza) * math.exp(-t * 18))
        return out
    if tur == "hat":
        return [.07 * rnd.uniform(-1, 1) * math.exp(-i / sr * 70) for i in range(int(sr * .05))]
    # yengil zarb (snare o'rniga): shovqin + ton
    return [(.12 * rnd.uniform(-1, 1) + .1 * math.sin(2 * math.pi * 190 * i / sr)) * math.exp(-i / sr * 22)
            for i in range(int(sr * .14))]


def musiqa_trek(n):
    """n-kuy (0..29) — halqa (loop) bo'lib takrorlanadigan namunalar ro'yxati. Diskda keshlanadi."""
    kalit = f"trek{n}"
    if kalit in _MUSIQA_KESH:
        return _MUSIQA_KESH[kalit]
    yol = os.path.join(KESH_PAPKA, "musiqa", f"kuy_{n + 1:02d}_v1.wav")
    if os.path.isfile(yol):
        try:
            _MUSIQA_KESH[kalit] = wav_oqi(yol)
            return _MUSIQA_KESH[kalit]
        except Exception:  # noqa
            pass
    nomi, _k, bpm, ton, yur, arp_t, arp_n, bas_t, bar_t, ohang_t, urug = MUSIQALAR[n]
    rnd = random.Random(urug * 7919)
    sr = SAMPLE_RATE
    zarb = 60 / bpm
    takt = 4 * zarb
    jami_takt = 8
    buf = [0.0] * int(sr * takt * jami_takt)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)  # noqa: E731
    kesh = {}
    yurish = [_PG[p] for p in _YURISHLAR[yur]]
    naqsh = _ARP[arp_n]
    # ohang (melodiya): 2 taktli motiv, 2-yarmida biroz o'zgaradi
    motiv = []
    if ohang_t:
        qadam = rnd.choice([2, 2, 4])
        for k in range(8 * 2 // (qadam // 2)):
            motiv.append(None if rnd.random() < .3 else rnd.randint(0, 3))
    for b in range(jami_takt):
        bas_q, uch = yurish[b % 4]
        t0 = b * takt
        # yumshoq akkord foni (pad)
        for m in uch:
            _qosh_buf(buf, int(t0 * sr), _nota_tolqin(hz(ton + m), takt + .5, "fleyta", .035, kesh))
        # bas
        bf = hz(ton - 24 + bas_q)
        if bas_t == 0:
            _qosh_buf(buf, int(t0 * sr), _nota_tolqin(bf, takt, "pianino", .2, kesh))
        elif bas_t == 1:
            for z_ in (0, 2):
                _qosh_buf(buf, int((t0 + z_ * zarb) * sr), _nota_tolqin(bf, zarb * 2, "pianino", .2, kesh))
        elif bas_t == 2:
            for e in range(8):
                _qosh_buf(buf, int((t0 + e * zarb / 2) * sr),
                          _nota_tolqin(bf, zarb / 2, "torli", .14 if e % 2 else .2, kesh))
        else:
            for z_ in range(4):
                f_ = bf if z_ % 2 == 0 else hz(ton - 24 + bas_q + 7)
                _qosh_buf(buf, int((t0 + z_ * zarb) * sr), _nota_tolqin(f_, zarb, "pianino", .18, kesh))
        # arpedjio
        notalar = uch + [uch[0] + 12]
        for k, idx in enumerate(naqsh):
            if idx < 0:
                continue
            _qosh_buf(buf, int((t0 + k * zarb / 2) * sr),
                      _nota_tolqin(hz(ton + 12 + notalar[idx]), .55, arp_t, .085, kesh))
        # ohang
        if motiv:
            dav = 2 * zarb / (len(motiv) / 4)
            yarim = (b % 2) * len(motiv) // 2
            for k in range(len(motiv) // 2):
                idx = motiv[yarim + k]
                if idx is None:
                    continue
                if b >= 4 and k == len(motiv) // 2 - 1:
                    idx = 0
                _qosh_buf(buf, int((t0 + k * dav) * sr),
                          _nota_tolqin(hz(ton + (24 if ton < 64 else 12) + notalar[idx]), dav * 1.6,
                                       ohang_t, .06, kesh))
        # baraban
        if bar_t:
            for z_ in range(4):
                if z_ % 2 == 0 or bar_t == 2:
                    _qosh_buf(buf, int((t0 + z_ * zarb) * sr), _baraban("kick", rnd))
                _qosh_buf(buf, int((t0 + z_ * zarb + zarb / 2) * sr), _baraban("hat", rnd))
            if bar_t == 2:
                for z_ in (1, 3):
                    _qosh_buf(buf, int((t0 + z_ * zarb) * sr), _baraban("zarb", rnd))
    # ovoz balandligini tenglashtirish (RMS bo'yicha) — hamma kuylar bir xil balandlikda eshitiladi
    rms = math.sqrt(sum(v * v for v in buf[::7]) / len(buf[::7])) or 1
    k = .32 / rms
    eng = max(abs(v) for v in buf) * k
    if eng > .98:
        k *= .98 / eng
    buf = [v * k for v in buf]
    try:
        os.makedirs(os.path.dirname(yol), exist_ok=True)
        wav_yoz(yol, buf)
    except OSError:
        pass
    _MUSIQA_KESH[kalit] = buf
    return buf


def musiqa_namuna_yoli(n):
    """Eshitib ko'rish uchun WAV fayl yo'li (kerak bo'lsa yaratadi)."""
    musiqa_trek(n)
    return os.path.join(KESH_PAPKA, "musiqa", f"kuy_{n + 1:02d}_v1.wav")


def wav_yoz(yol, buf, sr=SAMPLE_RATE):
    import array
    a = array.array("h", (int(max(-1.0, min(1.0, v)) * 32000) for v in buf))
    if sys.byteorder == "big":
        a.byteswap()
    with wave.open(yol, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(a.tobytes())


def wav_oqi(yol):
    import array
    with wave.open(yol, "rb") as w:
        assert w.getsampwidth() == 2 and w.getnchannels() == 1
        a = array.array("h", w.readframes(w.getnframes()))
    if sys.byteorder == "big":
        a.byteswap()
    return [v / 32000 for v in a]


def ovoz_ijro(yol):
    """WAV faylni eshittiradi (to'xtatish: ovoz_ijro(None))."""
    try:
        import winsound
        if yol is None:
            winsound.PlaySound(None, 0)
        else:
            winsound.PlaySound(yol, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return
    except ImportError:
        pass
    global _IJRO
    try:
        _IJRO.kill()
    except Exception:  # noqa
        pass
    if yol and shutil.which("aplay"):
        _IJRO = subprocess.Popen(["aplay", "-q", yol])


_IJRO = None


# ------------------------------------------------------------ diktor ovozi (ustoz kabi o'qish)
# Microsoft Edge neyron ovozlari (bepul, internet kerak) — `edge-tts` kutubxonasi orqali.
# Kutubxona birinchi ishlatilganda dastur yonidagi "raqamjon_kesh/kutubxona" papkasiga o'rnatiladi.
# O'zbek tilida Microsoft'da 2 ta haqiqiy ovoz bor (Madina, Sardor). Qolganlari — shu ovozlarning
# balandligi (pitch) va tezligi o'zgartirilgan variantlari. Ingliz tilida 20 tasi ham alohida ovoz.
# (ism, jins "q"/"o", Edge ovozi, tezlik %, balandlik Hz, tavsif)
DIKTORLAR = {
    "uz": [
        ("Madina",  "q", "uz-UZ-MadinaNeural", -6, 0,   "tabiiy, aniq"),
        ("Nilufar", "q", "uz-UZ-MadinaNeural", -14, -6, "mayin, shoshilmaydi"),
        ("Dilnoza", "q", "uz-UZ-MadinaNeural", -4, 22,  "yosh qizcha ovozi"),
        ("Sevara",  "q", "uz-UZ-MadinaNeural", 6, 10,   "quvnoq, tetik"),
        ("Zarina",  "q", "uz-UZ-MadinaNeural", -8, -16, "ustoz, salmoqli"),
        ("Sardor",  "o", "uz-UZ-SardorNeural", -6, 0,   "tabiiy, aniq"),
        ("Jasur",   "o", "uz-UZ-SardorNeural", 0, 16,   "yosh yigit"),
        ("Bekzod",  "o", "uz-UZ-SardorNeural", -10, -16, "chuqur, salmoqli"),
        ("Otabek",  "o", "uz-UZ-SardorNeural", -16, -6, "sekin, ustoz"),
        ("Aziz",    "o", "uz-UZ-SardorNeural", 8, 8,    "quvnoq, g'ayratli"),
        # 4.7 da qo'shilgan — faqat oxiriga qo'shiladi (sozlamada diktor raqami saqlanadi)
        ("Kamola",  "q", "uz-UZ-MadinaNeural", -10, 8,  "yumshoq, ertakchi"),
        ("Gulnoza", "q", "uz-UZ-MadinaNeural", 2, -8,   "ishonchli, aniq"),
        ("Malika",  "q", "uz-UZ-MadinaNeural", -2, 34,  "kichkina qizaloq"),
        ("Shahlo",  "q", "uz-UZ-MadinaNeural", 12, 0,   "tez, chaqqon"),
        ("Nodira",  "q", "uz-UZ-MadinaNeural", -18, 4,  "juda sekin, tushunarli"),
        ("Anvar",   "o", "uz-UZ-SardorNeural", -2, -10, "ishonchli, aniq"),
        ("Temur",   "o", "uz-UZ-SardorNeural", 4, -22,  "juda yo'g'on ovoz"),
        ("Bobur",   "o", "uz-UZ-SardorNeural", -4, 28,  "kichkina bola"),
        ("Sherzod", "o", "uz-UZ-SardorNeural", 14, 2,   "tez, chaqqon"),
        ("Rustam",  "o", "uz-UZ-SardorNeural", -20, 0,  "juda sekin, tushunarli"),
    ],
    "en": [
        ("Ana",         "q", "en-US-AnaNeural",         -4, 0, "child voice"),
        ("Jenny",       "q", "en-US-JennyNeural",       -6, 0, "friendly teacher"),
        ("Aria",        "q", "en-US-AriaNeural",        -6, 0, "clear, positive"),
        ("Emma",        "q", "en-US-EmmaNeural",        -6, 0, "warm, cheerful"),
        ("Michelle",    "q", "en-US-MichelleNeural",    -6, 0, "calm, gentle"),
        ("Guy",         "o", "en-US-GuyNeural",         -6, 0, "friendly"),
        ("Christopher", "o", "en-US-ChristopherNeural", -6, 0, "calm teacher"),
        ("Eric",        "o", "en-US-EricNeural",        -6, 0, "clear, steady"),
        ("Brian",       "o", "en-US-BrianNeural",       -6, 0, "warm, casual"),
        ("Roger",       "o", "en-US-RogerNeural",       -6, 0, "lively"),
        ("Ava",         "q", "en-US-AvaNeural",         -6, 0, "natural, kind"),
        ("Maisie",      "q", "en-GB-MaisieNeural",      -4, 0, "British child"),
        ("Sonia",       "q", "en-GB-SoniaNeural",       -6, 0, "British teacher"),
        ("Libby",       "q", "en-GB-LibbyNeural",       -6, 0, "British, bright"),
        ("Natasha",     "q", "en-AU-NatashaNeural",     -6, 0, "Australian"),
        ("Andrew",      "o", "en-US-AndrewNeural",      -6, 0, "natural, warm"),
        ("Ryan",        "o", "en-GB-RyanNeural",        -6, 0, "British, friendly"),
        ("Thomas",      "o", "en-GB-ThomasNeural",      -6, 0, "British, calm"),
        ("Liam",        "o", "en-CA-LiamNeural",        -6, 0, "Canadian"),
        ("Connor",      "o", "en-IE-ConnorNeural",      -6, 0, "Irish"),
    ],
}
DIKTOR_NAMUNA = {
    "uz": "Salom, bolalar! Men {ism}man. Keling, birga misol yechamiz. Uch qo'shuv to'rt necha bo'ladi? "
          "To'g'ri javob: yetti! Barakalla!",
    "en": "Hi kids! I'm {ism}. Let's solve a problem together. What is three plus four? "
          "The answer is seven! Great job!",
}
TTS_PAPKA = os.path.join(KESH_PAPKA, "kutubxona")


def tts_tayyormi():
    if TTS_PAPKA not in sys.path and os.path.isdir(TTS_PAPKA):
        sys.path.insert(0, TTS_PAPKA)
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        return False


def tts_ornat(xabar=None):
    """edge-tts kutubxonasini o'rnatadi (bir marta, ~10 MB, internet kerak)."""
    if tts_tayyormi():
        return
    flags = 0x08000000 if os.name == "nt" else 0
    py = sys.executable
    if os.name == "nt" and py.lower().endswith("pythonw.exe"):
        py = py[:-5] + ".exe"
    if xabar:
        xabar("Ovoz kutubxonasi o'rnatilmoqda (bir marta, 1–2 daqiqa)...")
    pip_bor = subprocess.run([py, "-m", "pip", "--version"], capture_output=True,
                             creationflags=flags).returncode == 0
    if not pip_bor:
        subprocess.run([py, "-m", "ensurepip", "--default-pip"], capture_output=True, creationflags=flags)
    os.makedirs(TTS_PAPKA, exist_ok=True)
    r = subprocess.run([py, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
                        "--upgrade", "--target", TTS_PAPKA, "edge-tts"],
                       capture_output=True, text=True, creationflags=flags)
    if r.returncode != 0 or not tts_tayyormi():
        raise RuntimeError("Ovoz kutubxonasini o'rnatib bo'lmadi. Internetni tekshiring.\n\n"
                           + (r.stderr or r.stdout or "")[-600:])


def tts_yangila(xabar=None):
    """Microsoft xizmati o'zgarsa — kutubxonani yangi versiyaga yangilash."""
    shutil.rmtree(TTS_PAPKA, ignore_errors=True)
    for k in [k for k in sys.modules if k == "edge_tts" or k.startswith("edge_tts.")]:
        del sys.modules[k]
    tts_ornat(xabar)


def _ffmpeg_dekod(kirish):
    """Istalgan audio fayl -> 44100 Hz mono float ro'yxat."""
    import array
    flags = 0x08000000 if os.name == "nt" else 0
    r = subprocess.run([ffmpeg_topish(), "-loglevel", "error", "-i", kirish, "-f", "s16le", "-ac", "1",
                        "-ar", str(SAMPLE_RATE), "-"], capture_output=True, check=True, creationflags=flags)
    a = array.array("h", r.stdout)
    if sys.byteorder == "big":
        a.byteswap()
    return [v / 32768 for v in a]


def _diktor(til, n):
    royxat = DIKTORLAR.get(til) or DIKTORLAR["uz"]
    return royxat[max(0, min(len(royxat) - 1, n))]


def tts_fayllar(gaplar, til, diktor_n, xabar=None):
    """Gaplarni ovozga aylantiradi. [(gap, mp3_yoli)] — keshdan yoki internetdan."""
    import asyncio
    import hashlib
    tts_ornat(xabar)
    import edge_tts
    _i, _j, ovoz, tez, bal, _t = _diktor(til, diktor_n)
    papka = os.path.join(KESH_PAPKA, "ovoz")
    os.makedirs(papka, exist_ok=True)
    yollar = []
    kerak = []
    for g in gaplar:
        h = hashlib.sha1(f"{ovoz}|{tez}|{bal}|{g}".encode("utf-8")).hexdigest()[:20]
        y = os.path.join(papka, h + ".mp3")
        yollar.append(y)
        if not (os.path.isfile(y) and os.path.getsize(y) > 500) and (g, y) not in kerak:
            kerak.append((g, y))

    async def bitta(g, y, sem):
        async with sem:
            for urinish in range(3):
                try:
                    c = edge_tts.Communicate(g, ovoz, rate=f"{tez:+d}%", pitch=f"{bal:+d}Hz")
                    await c.save(y + ".tmp")
                    os.replace(y + ".tmp", y)
                    return
                except Exception:  # noqa
                    if urinish == 2:
                        raise
                    await asyncio.sleep(1.5)

    async def hammasi():
        sem = asyncio.Semaphore(4)
        tayyor = 0
        for k in range(0, len(kerak), 4):
            await asyncio.gather(*(bitta(g, y, sem) for g, y in kerak[k:k + 4]))
            tayyor += len(kerak[k:k + 4])
            if xabar:
                xabar(f"Diktor ovozi yozilmoqda {tayyor}/{len(kerak)}...")
    if kerak:
        try:
            asyncio.run(hammasi())
        except Exception as e:  # noqa
            raise RuntimeError("Diktor ovozini yaratib bo'lmadi — internet kerak.\n"
                               "Internet bor bo'lsa: tanlovlar oynasida «Ovoz kutubxonasini yangilash» ni bosing.\n\n"
                               f"({type(e).__name__}: {e})")
    return list(zip(gaplar, yollar))


def diktor_namuna_yoli(til, n, xabar=None):
    """Eshitib ko'rish uchun WAV fayl (keshlanadi)."""
    ism = _diktor(til, n)[0]
    (_, mp3), = tts_fayllar([DIKTOR_NAMUNA[til].format(ism=ism)], til, n, xabar)
    wav = mp3[:-4] + ".wav"
    if not os.path.isfile(wav):
        wav_yoz(wav, _ffmpeg_dekod(mp3))
    return wav


# --- sonlarni so'z bilan o'qish
_BIRLAR = ["nol", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz"]
_ONLAR = ["", "o'n", "yigirma", "o'ttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "to'qson"]


def son_uz(n):
    n = int(n)
    if n < 0:
        return "minus " + son_uz(-n)
    if n < 10:
        return _BIRLAR[n]
    q = []
    for qiymat, nom in ((10 ** 9, "milliard"), (10 ** 6, "million"), (1000, "ming"), (100, "yuz")):
        if n >= qiymat:
            k = n // qiymat
            q.append(nom if (k == 1 and qiymat in (100, 1000)) else f"{son_uz(k)} {nom}")
            n %= qiymat
    if n >= 10:
        q.append(_ONLAR[n // 10])
        n %= 10
    if n:
        q.append(_BIRLAR[n])
    return " ".join(q)


AMAL_OQISH = {"uz": {"+": "qo'shuv", "−": "ayiruv", "×": "karra", ":": "bo'luv"},
              "en": {"+": "plus", "−": "minus", "×": "times", ":": "divided by"}}


def misol_oqish(m, til):
    sonlar, amallar = qismlar(m)
    son = son_uz if til == "uz" else str
    gap = son(sonlar[0])
    for a, b in zip(amallar, sonlar[1:]):
        gap += f" {AMAL_OQISH[til][a]} {son(b)}"
    return f"{gap[0].upper() + gap[1:]} necha bo'ladi?" if til == "uz" else f"What is {gap}?"


def javob_oqish(javob, maqtov, til):
    if til == "uz":
        return f"To'g'ri javob: {son_uz(javob)}! {maqtov}"
    return f"The answer is {javob}! {maqtov}"


def ovoz_filtri(wav):
    """YouTube uchun ovozni taxminan -14 LUFS gacha ko'taradi (o'lchab, kuchaytiradi, cho'qqini cheklaydi)."""
    r = subprocess.run([ffmpeg_topish(), "-hide_banner", "-nostats", "-i", wav, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace",
                       creationflags=0x08000000 if os.name == "nt" else 0)
    topildi = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    kuch = -13.5 - float(topildi[-1]) if topildi else 0.0
    return f"volume={max(0.0, min(20.0, kuch)):.1f}dB,alimiter=limit=0.84:level=false"


def ovoz_yoz(yol, voqealar, jami, musiqa=0.0, musiqa_turi="tinch", nutq=None):
    """numpy bo'lsa tez yo'l, bo'lmasa oddiy yo'l (natija bir xil)."""
    try:
        import numpy as np
    except ImportError:
        return _ovoz_yoz_oddiy(yol, voqealar, jami, musiqa, musiqa_turi, nutq)
    n = int(SAMPLE_RATE * (jami + 1))
    buf = np.zeros(n, dtype=np.float32)
    if musiqa > 0:
        halqa = np.asarray(fon_musiqasi(musiqa_turi), dtype=np.float32)
        sondir = SAMPLE_RATE * 2.0
        oxir = int(jami * SAMPLE_RATE)
        past = np.ones(n, dtype=np.float32)
        if nutq:
            otish = int(SAMPLE_RATE * .25)
            for b_, o_ in nutq:
                b_, o_ = int(b_ * SAMPLE_RATE), int(o_ * SAMPLE_RATE)
                i = np.arange(max(0, b_ - otish), min(n, o_ + otish))
                if not len(i):
                    continue
                k = np.where(i < b_, 1 - .6 * (i - b_ + otish) / otish,
                             np.where(i > o_, .4 + .6 * (i - o_) / otish, .4)).astype(np.float32)
                past[i] = np.minimum(past[i], k)
        i = np.arange(n, dtype=np.float64)
        k = musiqa * past.astype(np.float64)
        k = np.where(i < sondir, k * i / sondir,
                     np.where(i > oxir - sondir, k * np.maximum(0.0, (oxir - i) / sondir), k))
        buf[:] = np.resize(halqa, n) * k
    for vaqt, signal in voqealar:
        s0 = int(vaqt * SAMPLE_RATE)
        if 0 <= s0 < n:
            sig = np.asarray(signal, dtype=np.float32)[:n - s0]
            buf[s0:s0 + len(sig)] += sig
    with wave.open(yol, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SAMPLE_RATE)
        w.writeframes((np.clip(buf, -1, 1) * 32000).astype("<i2").tobytes())


def numpy_ornat_fonda():
    """numpy yo'q bo'lsa, fonda bir marta o'rnatib qo'yadi (ovoz qismi tezlashadi)."""
    try:
        import numpy  # noqa
        return
    except ImportError:
        pass
    py = sys.executable
    if os.path.basename(py).lower() == "pythonw.exe" and os.path.isfile(os.path.join(os.path.dirname(py), "python.exe")):
        py = os.path.join(os.path.dirname(py), "python.exe")

    def ish():
        try:
            subprocess.run([py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "numpy"],
                           timeout=600, creationflags=0x08000000 if os.name == "nt" else 0,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:  # noqa
            xato_yoz("numpy o'rnatish")
    threading.Thread(target=ish, daemon=True).start()


def _ovoz_yoz_oddiy(yol, voqealar, jami, musiqa=0.0, musiqa_turi="tinch", nutq=None):
    """nutq — diktor gapirayotgan oraliqlar [(bosh, oxir)]: shu paytda musiqa pasayadi."""
    buf = [0.0] * int(SAMPLE_RATE * (jami + 1))
    if musiqa > 0:
        halqa = fon_musiqasi(musiqa_turi)
        L, n = len(halqa), len(buf)
        sondir = SAMPLE_RATE * 2.0
        oxir = int(jami * SAMPLE_RATE)
        past = [1.0] * n
        if nutq:
            otish = int(SAMPLE_RATE * .25)
            for b_, o_ in nutq:
                b_, o_ = int(b_ * SAMPLE_RATE), int(o_ * SAMPLE_RATE)
                for i in range(max(0, b_ - otish), min(n, o_ + otish)):
                    if i < b_:
                        k = 1 - .6 * (i - b_ + otish) / otish
                    elif i > o_:
                        k = .4 + .6 * (i - o_) / otish
                    else:
                        k = .4
                    if k < past[i]:
                        past[i] = k
        for i in range(n):
            k = musiqa * past[i]
            if i < sondir:
                k *= i / sondir
            elif i > oxir - sondir:
                k *= max(0.0, (oxir - i) / sondir)
            buf[i] = halqa[i % L] * k
    for vaqt, signal in voqealar:
        s = int(vaqt * SAMPLE_RATE)
        for i, v in enumerate(signal):
            if s + i < len(buf):
                buf[s + i] += v
    wav_yoz(yol, buf)


def ffmpeg_topish():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    raise RuntimeError("ffmpeg topilmadi. Buyruq bering:  pip install imageio-ffmpeg")


# ------------------------------------------------------------ video yozish
def _bitta_video(misollar, chiqish, shorts, taymer, sarlavha, til, musiqa, rasmli,
                 progress, boshlangich, umumiy, belgi, diktor=None, musiqa_turi="tinch"):
    """Bitta video faylini yaratadi. Davomiylikni (soniya) qaytaradi.
    diktor — None (ovozsiz) yoki DIKTORLAR[til] ichidagi raqam: ustoz matnni ovoz chiqarib o'qiydi."""
    rejim(shorts)
    T = TILLAR[til]
    ff = ffmpeg_topish()
    maqtovlar = T["maqtovlar"][:]
    random.shuffle(maqtovlar)
    jami = len(misollar)
    obuna = T["obuna"].format(u=KANAL["user"]) if KANAL["user"] else None
    voqealar = []
    # --- diktor gaplari (oldindan tayyorlanadi: ularning uzunligiga qarab video vaqti cho'ziladi)
    gap = {}
    if diktor is not None:
        gaplar = {"sarlavha": sarlavha, "oxiri": f"{T['oxiri']} {T['oxiri2']}."}
        for i, (m, javob) in enumerate(misollar, 1):
            gaplar[("s", i)] = misol_oqish(m, til)
            gaplar[("j", i)] = javob_oqish(javob, maqtovlar[(i - 1) % len(maqtovlar)], til)
        kalitlar = list(gaplar)

        def xabar_(x):
            if progress:
                progress(boshlangich, umumiy, f"{belgi}{x}")
        fayllar = tts_fayllar([gaplar[k] for k in kalitlar], til, diktor, xabar_)
        dekod = {}
        for k, (_g, yol_) in zip(kalitlar, fayllar):
            if yol_ not in dekod:
                dekod[yol_] = _ffmpeg_dekod(yol_)
            gap[k] = dekod[yol_]
    nutq = []

    def gapir(k, vaqt_):
        """k-gapni vaqt_ da boshlaydi; davomiyligini qaytaradi (diktor yo'q bo'lsa 0)."""
        if k not in gap:
            return 0.0
        voqealar.append((vaqt_, gap[k]))
        d_ = len(gap[k]) / SAMPLE_RATE
        nutq.append((vaqt_, vaqt_ + d_))
        return d_
    tmp = tempfile.mkdtemp()
    v_yol, a_yol = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    flags = 0x08000000 if os.name == "nt" else 0  # Windows'da qora oyna chiqmasin
    p = subprocess.Popen(
        [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{R.W}x{R.H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high",
         "-pix_fmt", "yuv420p", "-g", str(FPS * 2), v_yol],
        stdin=subprocess.PIPE, creationflags=flags)
    ovozlar = [ovoz_turi(k) for k in range(5)]
    vaqt = 0.0
    obyekt_turlari = OBYEKTLAR[:]
    random.shuffle(obyekt_turlari)

    def yoz(img, soniya=None):
        nonlocal vaqt
        b = img.tobytes()
        n = 1 if soniya is None else round(soniya * FPS)
        for _ in range(n):
            _kadr_yoz(p, b)
        vaqt += n / FPS

    kutish = 0.8 if shorts else 1.0  # sarlavha kartasi: birinchi kadrdanoq ko'rinadi
    try:
        izoh = T["izoh"].format(n=jami, t=f"{taymer:g}")
        d_ = gapir("sarlavha", vaqt + .3)
        yoz(sarlavha_kadri(sarlavha, izoh), max(kutish, .3 + d_ + .2))

        rasm_soni = 0
        for i, (m, javob) in enumerate(misollar, 1):
            if progress:
                progress(boshlangich + i - 1, umumiy, f"{belgi}{m} = {javob}")
            rasm = None
            if rasmli and rasmli_mi(m, javob):
                rasm = obyekt_turlari[rasm_soni % len(obyekt_turlari)]
                rasm_soni += 1
            c = dict(til=til, raqam=i, jami=jami, matn=m, javob=javob, vars=variantlar(javob),
                     rasm=rasm, izoh=None if rasm else tushuntirish(m, javob, til),
                     maqtov=maqtovlar[(i - 1) % len(maqtovlar)],
                     izohga=(jami >= 3 and (i % 5 == 0 or i == jami)), izohga_matn=T["izohga"])
            tik, ding = ovozlar[(i - 1) % 5]
            asos = dict(taymer=taymer, qolgan=taymer, ochiq=False, ochiq_t=0, kirish=1, chiqish=0)

            def chiz(taymer_chiz=True, **o):
                h = dict(asos); h.update(o)
                return kadr(c, h, taymer_chiz)

            n = int(KIRISH * FPS)
            for k in range(n):                                     # paydo bo'lish
                yoz(chiz(kirish=k / n))
            statik = chiz(taymer_chiz=False)                       # o'ylash vaqti
            d_ = gapir(("s", i), vaqt + .05)                       # ustoz misolni o'qiydi
            if d_:
                im = statik.copy()
                taymer_qosh(im, taymer, taymer)
                yoz(im, d_ + .3)
            for k in range(int(taymer * FPS)):
                if k % FPS == 0:
                    voqealar.append((vaqt, tik))
                im = statik.copy()
                taymer_qosh(im, taymer - k / FPS, taymer)
                yoz(im)
            voqealar.append((vaqt, ding))
            d_ = gapir(("j", i), vaqt + .45)                       # ustoz javobni aytadi
            anim = int(1.0 * FPS)                                  # javob + tushuntirish
            for k in range(anim):
                yoz(chiz(ochiq=True, ochiq_t=k / anim))
            yoz(chiz(ochiq=True, ochiq_t=1), max(JAVOB_KORSATISH - 1.0, .45 + d_ + .45 - 1.0))
            n = int(CHIQISH * FPS)
            for k in range(n):                                     # ketish
                yoz(chiz(ochiq=True, ochiq_t=1, chiqish=(k + 1) / n))

        d_ = gapir("oxiri", vaqt + .3)
        for k in range(int(.6 * FPS)):
            yoz(sarlavha_kadri(T["oxiri"], T["oxiri2"], k / (.6 * FPS), obuna))
        yoz(sarlavha_kadri(T["oxiri"], T["oxiri2"], 1.0, obuna), max(1.9 if shorts else 2.9, d_ + .9))
        p.stdin.close(); p.wait()
        if p.returncode:
            raise RuntimeError("Video kodlashda xato (ffmpeg).")
        if progress:
            progress(boshlangich + jami, umumiy, f"{belgi}ovoz va musiqa qo'shilmoqda...")
        ovoz_yoz(a_yol, voqealar, vaqt, musiqa, musiqa_turi, nutq)
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", v_yol, "-i", a_yol,
                        "-c:v", "copy", "-af", ovoz_filtri(a_yol), "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
                        "-movflags", "+faststart", "-shortest", chiqish],
                       check=True, creationflags=flags)
    finally:
        if p.poll() is None:
            p.kill()
        shutil.rmtree(tmp, ignore_errors=True)
    return vaqt


def shorts_bolish(misollar, taymer, diktor=False):
    """Shorts 3 daqiqadan oshmasligi uchun misollarni qismlarga bo'ladi."""
    bittasi = KIRISH + taymer + JAVOB_KORSATISH + CHIQISH + (3.6 if diktor else 0)
    sigadi = max(1, int((SHORTS_MAX - 4.5) // bittasi))
    qism_soni = math.ceil(len(misollar) / sigadi)
    hajm = math.ceil(len(misollar) / qism_soni)
    return [misollar[i:i + hajm] for i in range(0, len(misollar), hajm)]


def video_yarat(misollar, chiqish, taymer=5, sarlavha=None, til="uz", progress=None,
                kanal_nomi="", kanal_user="", kanal_rasm="", musiqa=0.0,
                format="long", rasmli=True, diktor=None, musiqa_trek=None, fon=None):
    """
    misollar: [(matn, javob), ...]
    format:   "long" (16:9), "shorts" (9:16) yoki "ikkalasi"
    musiqa:   fon musiqasi balandligi, 0 = o'chiq
    diktor:   None yoki DIKTORLAR[til] dagi raqam (0..19) — ustoz ovozi matnni o'qiydi
    musiqa_trek: MUSIQALAR dagi raqam (0..29); None yoki "tasodifiy" — har safar boshqa kuy
    fon:      FON_MAVZULARI kaliti; None yoki "tasodifiy" — har safar boshqa mayin rang
    Qaytaradi: [{'yol', 'turi', 'qism', 'davom', 'muqova', 'youtube'}, ...]
    va hammasini '<nom>_youtube.txt' fayliga yozadi.
    """
    T = TILLAR[til]
    sarlavha = sarlavha or T["sarlavha"]
    kanal_tayyorla(kanal_nomi, kanal_user, kanal_rasm)
    asos = os.path.splitext(chiqish)[0]
    ishlar = []  # (misollar, yol, shorts, qism, qism_soni)
    if format in ("long", "ikkalasi"):
        ishlar.append((misollar, asos + ".mp4", False, None, 1))
    if format in ("shorts", "ikkalasi"):
        bolaklar = shorts_bolish(misollar, taymer, diktor is not None)
        for k, bolak in enumerate(bolaklar, 1):
            nom = asos + ("_shorts" if format == "ikkalasi" else "") + \
                  (f"_{k}" if len(bolaklar) > 1 else "") + ".mp4"
            ishlar.append((bolak, nom, True, k, len(bolaklar)))
    umumiy = sum(len(x[0]) for x in ishlar)
    natija, bosh = [], 0
    if not isinstance(musiqa_trek, int) or not 0 <= musiqa_trek < len(MUSIQALAR):
        musiqa_trek = random.randrange(len(MUSIQALAR))
    if musiqa > 0 and progress:
        progress(0, umumiy, f"Musiqa tayyorlanmoqda: «{MUSIQALAR[musiqa_trek][0]}»...")
    mavzu_tanla(fon)
    for ms, yol, shorts, qism, qs in ishlar:
        belgi = ("Shorts" + (f" {qism}/{qs}" if qs > 1 else "") if shorts else "Long") + ":  "
        davom = _bitta_video(ms, yol, shorts, taymer, sarlavha, til, musiqa, rasmli,
                             progress, bosh, umumiy, belgi, diktor, musiqa_trek)
        bosh += len(ms)
        muqova = muqova_yarat(ms, til, shorts, os.path.splitext(yol)[0] + "_muqova.jpg", taymer)
        natija.append(dict(yol=yol, turi="shorts" if shorts else "long", qism=qism if qs > 1 else None,
                           davom=davom, muqova=muqova,
                           youtube=youtube_matni(ms, til, shorts, taymer, qism, qs)))
    # YouTube matnlarini faylga yozish
    with open(asos + "_youtube.txt", "w", encoding="utf-8") as f:
        for n in natija:
            f.write("=" * 70 + "\n")
            f.write(f"VIDEO:  {os.path.basename(n['yol'])}\nMUQOVA: {os.path.basename(n['muqova'])}\n")
            f.write("=" * 70 + "\n\n")
            f.write("NOMI:\n" + n["youtube"]["nomi"] + "\n\n")
            f.write("TAVSIF:\n" + n["youtube"]["tavsif"] + "\n\n")
            f.write("TEGLAR:\n" + n["youtube"]["teglar"] + "\n\n\n")
    if progress:
        progress(umumiy, umumiy, "Tayyor")
    return natija


# =================================================================== BAYROQNI TOP
# Bayroqlar dastur ichida rasmiy ranglar va geometriya asosida chiziladi (internet kerak emas).
# Davlat bayroqlari mualliflik huquqi bilan himoyalanmaydi; murakkab gerbli bayroqlar ro'yxatga olinmagan.

def _yulduz_n(d, cx, cy, r, rang, n=5, ichki=0.382, burchak=-90):
    nuq = []
    for i in range(n * 2):
        rr = r if i % 2 == 0 else r * ichki
        a = math.radians(burchak + i * 180 / n)
        nuq.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(nuq, fill=rang)


def _hilol(d, cx, cy, r, rang, fon, siljish=0.25, ichki=0.8):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=rang)
    s, r2 = r * siljish, r * ichki
    d.ellipse([cx + s - r2, cy - r2, cx + s + r2, cy + r2], fill=fon)


def _h(ranglar, ulushlar=None):
    def f(d, w, h):
        u = ulushlar or [1] * len(ranglar)
        y = 0
        for rang, k in zip(ranglar, u):
            y2 = y + h * k / sum(u)
            d.rectangle([0, y, w, y2 + 1], fill=rang)
            y = y2
    return f


def _v(ranglar):
    def f(d, w, h):
        for i, rang in enumerate(ranglar):
            d.rectangle([w * i / len(ranglar), 0, w * (i + 1) / len(ranglar) + 1, h], fill=rang)
    return f


def _skandinav(fon, xoch, chegara=None):
    def f(d, w, h):
        d.rectangle([0, 0, w, h], fill=fon)
        cx = w * 0.375
        if chegara:
            t = h * 0.25
            d.rectangle([cx - t / 2, 0, cx + t / 2, h], fill=chegara)
            d.rectangle([0, h / 2 - t / 2, w, h / 2 + t / 2], fill=chegara)
        t = h * (0.125 if chegara else 0.2)
        d.rectangle([cx - t / 2, 0, cx + t / 2, h], fill=xoch)
        d.rectangle([0, h / 2 - t / 2, w, h / 2 + t / 2], fill=xoch)
    return f


def _qosh(*fs):
    def f(d, w, h):
        for g in fs:
            g(d, w, h)
    return f


QZ, OQB, QORA = (206, 17, 38), (255, 255, 255), (0, 0, 0)


def _ozbekiston(d, w, h):
    _h([(0, 153, 181), QZ, OQB, QZ, (30, 181, 58)], [31, 2, 30, 2, 31])(d, w, h)
    _hilol(d, w * 0.095, h * 0.165, h * 0.11, OQB, (0, 153, 181), 0.3, 0.86)
    for qator, soni in enumerate((3, 4, 5)):
        for k in range(soni):
            x = w * (0.37 - k * 0.05)
            y = h * (0.075 + qator * 0.09)
            _yulduz_n(d, x, y, h * 0.027, OQB)


def _yaponiya(d, w, h):
    d.rectangle([0, 0, w, h], fill=OQB)
    r = h * 0.3
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=(188, 0, 45))


def _aqsh(d, w, h):
    _h([(178, 34, 52) if i % 2 == 0 else OQB for i in range(13)])(d, w, h)
    cw, ch = w * 0.4, h * 7 / 13
    d.rectangle([0, 0, cw, ch], fill=(60, 59, 110))
    for q in range(9):
        soni = 6 if q % 2 == 0 else 5
        for k in range(soni):
            x = cw * ((k * 2 + (1 if q % 2 == 0 else 2)) / 12)
            y = ch * (q + 1) / 10
            _yulduz_n(d, x, y, ch * 0.031, OQB)


def _britaniya(d, w, h):
    kok, qiz = (1, 33, 105), (200, 16, 46)
    d.rectangle([0, 0, w, h], fill=kok)
    for (a, b) in (((0, 0), (w, h)), ((0, h), (w, 0))):
        d.line([a, b], fill=OQB, width=int(h * 0.2))
        d.line([a, b], fill=qiz, width=int(h * 0.067))
    d.rectangle([w / 2 - h / 6, 0, w / 2 + h / 6, h], fill=OQB)
    d.rectangle([0, h / 3, w, h * 2 / 3], fill=OQB)
    d.rectangle([w / 2 - h / 10, 0, w / 2 + h / 10, h], fill=qiz)
    d.rectangle([0, h * 0.4, w, h * 0.6], fill=qiz)


def _turkiya(d, w, h):
    fon = (227, 10, 23)
    d.rectangle([0, 0, w, h], fill=fon)
    _hilol(d, w * 0.36, h / 2, h * 0.25, OQB, fon, 0.25, 0.8)
    _yulduz_n(d, w * 0.53, h / 2, h * 0.125, OQB, burchak=180)


def _xitoy(d, w, h):
    d.rectangle([0, 0, w, h], fill=(238, 28, 37))
    sar = (255, 255, 0)
    _yulduz_n(d, w * 5 / 30, h * 5 / 20, h * 3 / 20, sar)
    for x, y in ((10, 2), (12, 4), (12, 7), (10, 9)):
        a = math.degrees(math.atan2(5 - y, 5 - x))
        _yulduz_n(d, w * x / 30, h * y / 20, h / 20, sar, burchak=a)


def _shveytsariya(d, w, h):
    d.rectangle([0, 0, w, h], fill=(218, 41, 28))
    a, b = w * 6 / 32, w * 20 / 32
    d.rectangle([w / 2 - a / 2, h / 2 - b / 2, w / 2 + a / 2, h / 2 + b / 2], fill=OQB)
    d.rectangle([w / 2 - b / 2, h / 2 - a / 2, w / 2 + b / 2, h / 2 + a / 2], fill=OQB)


def _gretsiya(d, w, h):
    kok = (13, 94, 175)
    _h([kok if i % 2 == 0 else OQB for i in range(9)])(d, w, h)
    s = h * 5 / 9
    d.rectangle([0, 0, s, s], fill=kok)
    t = h / 9
    d.rectangle([s / 2 - t / 2, 0, s / 2 + t / 2, s], fill=OQB)
    d.rectangle([0, s / 2 - t / 2, s, s / 2 + t / 2], fill=OQB)


def _bangladesh(d, w, h):
    d.rectangle([0, 0, w, h], fill=(0, 106, 78))
    r = w / 5
    d.ellipse([w * 0.45 - r, h / 2 - r, w * 0.45 + r, h / 2 + r], fill=(244, 42, 65))


def _palau(d, w, h):
    d.rectangle([0, 0, w, h], fill=(0, 153, 255))
    r = h * 0.3
    d.ellipse([w * 0.45 - r, h / 2 - r, w * 0.45 + r, h / 2 + r], fill=(255, 222, 0))


def _pokiston(d, w, h):
    yash = (1, 65, 28)
    d.rectangle([0, 0, w, h], fill=yash)
    d.rectangle([0, 0, w / 4, h], fill=OQB)
    cx, cy = w * 0.625, h / 2
    _hilol(d, cx, cy, h * 0.3, OQB, yash, 0.22, 0.82)
    _yulduz_n(d, cx + h * 0.2, cy - h * 0.12, h * 0.1, OQB, burchak=-40)


def _vyetnam(d, w, h):
    d.rectangle([0, 0, w, h], fill=(218, 37, 29))
    _yulduz_n(d, w / 2, h / 2 + h * 0.02, h * 0.3, (255, 255, 0))


def _ozarbayjon(d, w, h):
    qiz = (239, 51, 64)
    _h([(0, 181, 226), qiz, (80, 158, 47)])(d, w, h)
    _hilol(d, w * 0.47, h / 2, h * 0.15, OQB, qiz, 0.28, 0.8)
    _yulduz_n(d, w * 0.555, h / 2, h * 0.075, OQB, n=8, ichki=0.5)


def _chexiya(d, w, h):
    _h([OQB, (215, 20, 26)])(d, w, h)
    d.polygon([(0, 0), (w / 2, h / 2), (0, h)], fill=(17, 69, 126))


def _kuba(d, w, h):
    _h([(0, 42, 143) if i % 2 == 0 else OQB for i in range(5)])(d, w, h)
    d.polygon([(0, 0), (h * 0.866, h / 2), (0, h)], fill=(207, 20, 43))
    _yulduz_n(d, h * 0.29, h / 2, h * 0.13, OQB)


def _chili(d, w, h):
    _h([OQB, (213, 43, 30)])(d, w, h)
    d.rectangle([0, 0, h / 2, h / 2], fill=(0, 57, 166))
    _yulduz_n(d, h / 4, h / 4, h * 0.11, OQB)


def _tunis(d, w, h):
    qiz = (231, 0, 19)
    d.rectangle([0, 0, w, h], fill=qiz)
    r = h / 4
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=OQB)
    _hilol(d, w / 2 - r * 0.1, h / 2, r * 0.75, qiz, OQB, 0.25, 0.8)
    _yulduz_n(d, w / 2 + r * 0.25, h / 2, r * 0.38, qiz, burchak=180)


def _somali(d, w, h):
    d.rectangle([0, 0, w, h], fill=(65, 137, 221))
    _yulduz_n(d, w / 2, h / 2 + h * 0.02, h * 0.25, OQB)


def _sudan(d, w, h):
    _h([(210, 16, 52), OQB, QORA])(d, w, h)
    d.polygon([(0, 0), (w / 3, h / 2), (0, h)], fill=(0, 114, 41))


def _baa(d, w, h):
    _h([(0, 115, 47), OQB, QORA])(d, w, h)
    d.rectangle([0, 0, w / 4, h], fill=(255, 0, 0))


def _kuvayt(d, w, h):
    _h([(0, 122, 61), OQB, QZ])(d, w, h)
    d.polygon([(0, 0), (w / 4, h / 3), (w / 4, h * 2 / 3), (0, h)], fill=QORA)


def _yamayka(d, w, h):
    d.rectangle([0, 0, w, h], fill=(0, 155, 58))
    d.polygon([(0, 0), (w / 2, h / 2), (0, h)], fill=QORA)
    d.polygon([(w, 0), (w / 2, h / 2), (w, h)], fill=QORA)
    for a, b in (((0, 0), (w, h)), ((0, h), (w, 0))):
        d.line([a, b], fill=(254, 209, 0), width=int(h * 0.13))


def _tanzaniya(d, w, h):
    d.polygon([(0, 0), (w, 0), (0, h)], fill=(30, 181, 58))
    d.polygon([(w, 0), (w, h), (0, h)], fill=(0, 163, 221))
    d.line([(0, h), (w, 0)], fill=(252, 209, 22), width=int(h * 0.36))
    d.line([(0, h), (w, 0)], fill=QORA, width=int(h * 0.24))


def _laos(d, w, h):
    _h([QZ, (0, 40, 104), QZ], [1, 2, 1])(d, w, h)
    r = h * 0.2
    d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=OQB)


def _benin(d, w, h):
    _h([(252, 209, 22), (232, 17, 45)])(d, w, h)
    d.rectangle([0, 0, w * 0.4, h], fill=(0, 135, 81))


def _panama(d, w, h):
    kok, qiz = (0, 82, 147), (218, 18, 26)
    d.rectangle([0, 0, w, h], fill=OQB)
    d.rectangle([w / 2, 0, w, h / 2], fill=qiz)
    d.rectangle([0, h / 2, w / 2, h], fill=kok)
    _yulduz_n(d, w / 4, h / 4, h * 0.1, kok)
    _yulduz_n(d, w * 3 / 4, h * 3 / 4, h * 0.1, qiz)


def _kolumbiya(d, w, h):
    _h([(252, 209, 22), (0, 56, 147), QZ], [2, 1, 1])(d, w, h)


def _tailand(d, w, h):
    q, o, k = (165, 25, 49), (244, 245, 248), (45, 42, 74)
    _h([q, o, k, o, q], [1, 1, 2, 1, 1])(d, w, h)


def _latviya(d, w, h):
    _h([(158, 48, 57), OQB, (158, 48, 57)], [2, 1, 2])(d, w, h)


# (kalit, uz, en, poytaxt_uz, poytaxt_en, daraja, chizish, en/bo'y nisbati, guruh)
BAYROQLAR = [
    ("uz", "O'zbekiston", "Uzbekistan", "Toshkent", "Tashkent", 1, _ozbekiston, 2, "hilol"),
    ("jp", "Yaponiya", "Japan", "Tokio", "Tokyo", 1, _yaponiya, 1.5, "doira"),
    ("fr", "Fransiya", "France", "Parij", "Paris", 1, _v([(0, 35, 149), OQB, (237, 41, 57)]), 1.5, "v3"),
    ("it", "Italiya", "Italy", "Rim", "Rome", 1, _v([(0, 146, 70), OQB, (206, 43, 55)]), 1.5, "v3"),
    ("de", "Germaniya", "Germany", "Berlin", "Berlin", 1, _h([QORA, (221, 0, 0), (255, 206, 0)]), 5 / 3, "h3"),
    ("ru", "Rossiya", "Russia", "Moskva", "Moscow", 1, _h([OQB, (0, 57, 166), (213, 43, 30)]), 1.5, "h3"),
    ("us", "AQSh", "USA", "Vashington", "Washington, D.C.", 1, _aqsh, 1.9, "yulduz"),
    ("gb", "Buyuk Britaniya", "United Kingdom", "London", "London", 1, _britaniya, 2, "xoch"),
    ("tr", "Turkiya", "Turkey", "Anqara", "Ankara", 1, _turkiya, 1.5, "hilol"),
    ("cn", "Xitoy", "China", "Pekin", "Beijing", 1, _xitoy, 1.5, "yulduz"),
    ("ua", "Ukraina", "Ukraine", "Kiyev", "Kyiv", 1, _h([(0, 87, 183), (255, 215, 0)]), 1.5, "h2"),
    ("ch", "Shveytsariya", "Switzerland", "Bern", "Bern", 1, _shveytsariya, 1, "xoch"),
    ("be", "Belgiya", "Belgium", "Bryussel", "Brussels", 2, _v([QORA, (253, 218, 36), (239, 51, 64)]), 1.5, "v3"),
    ("nl", "Niderlandiya", "Netherlands", "Amsterdam", "Amsterdam", 2,
     _h([(174, 28, 40), OQB, (33, 70, 139)]), 1.5, "h3"),
    ("pl", "Polsha", "Poland", "Varshava", "Warsaw", 2, _h([OQB, (220, 20, 60)]), 1.6, "h2"),
    ("ie", "Irlandiya", "Ireland", "Dublin", "Dublin", 2, _v([(22, 155, 98), OQB, (255, 136, 62)]), 2, "v3"),
    ("at", "Avstriya", "Austria", "Vena", "Vienna", 2, _h([(237, 41, 57), OQB, (237, 41, 57)]), 1.5, "h3"),
    ("se", "Shvetsiya", "Sweden", "Stokgolm", "Stockholm", 2, _skandinav((0, 106, 167), (254, 204, 0)), 1.6, "xoch"),
    ("no", "Norvegiya", "Norway", "Oslo", "Oslo", 2, _skandinav((186, 12, 47), (0, 32, 91), OQB), 1.375, "xoch"),
    ("dk", "Daniya", "Denmark", "Kopengagen", "Copenhagen", 2, _skandinav((200, 16, 46), OQB), 1.32, "xoch"),
    ("fi", "Finlyandiya", "Finland", "Xelsinki", "Helsinki", 2, _skandinav(OQB, (0, 47, 108)), 1.65, "xoch"),
    ("gr", "Gretsiya", "Greece", "Afina", "Athens", 2, _gretsiya, 1.5, "xoch"),
    ("bd", "Bangladesh", "Bangladesh", "Dakka", "Dhaka", 2, _bangladesh, 5 / 3, "doira"),
    ("pk", "Pokiston", "Pakistan", "Islomobod", "Islamabad", 2, _pokiston, 1.5, "hilol"),
    ("vn", "Vyetnam", "Vietnam", "Xanoy", "Hanoi", 2, _vyetnam, 1.5, "yulduz"),
    ("az", "Ozarbayjon", "Azerbaijan", "Boku", "Baku", 2, _ozarbayjon, 2, "hilol"),
    ("id", "Indoneziya", "Indonesia", "Jakarta", "Jakarta", 2, _h([(255, 0, 0), OQB]), 1.5, "h2"),
    ("cz", "Chexiya", "Czechia", "Praga", "Prague", 2, _chexiya, 1.5, "uchburchak"),
    ("cu", "Kuba", "Cuba", "Gavana", "Havana", 2, _kuba, 2, "uchburchak"),
    ("cl", "Chili", "Chile", "Santyago", "Santiago", 2, _chili, 1.5, "yulduz"),
    ("co", "Kolumbiya", "Colombia", "Bogota", "Bogotá", 2, _kolumbiya, 1.5, "h3"),
    ("th", "Tailand", "Thailand", "Bangkok", "Bangkok", 2, _tailand, 1.5, "h3"),
    ("hu", "Vengriya", "Hungary", "Budapesht", "Budapest", 3, _h([(206, 41, 57), OQB, (71, 112, 80)]), 2, "h3"),
    ("bg", "Bolgariya", "Bulgaria", "Sofiya", "Sofia", 3, _h([OQB, (0, 150, 110), (214, 38, 18)]), 5 / 3, "h3"),
    ("lt", "Litva", "Lithuania", "Vilnyus", "Vilnius", 3,
     _h([(253, 185, 19), (0, 106, 68), (193, 39, 45)]), 5 / 3, "h3"),
    ("ee", "Estoniya", "Estonia", "Tallin", "Tallinn", 3, _h([(0, 114, 206), QORA, OQB]), 11 / 7, "h3"),
    ("lv", "Latviya", "Latvia", "Riga", "Riga", 3, _latviya, 2, "h3"),
    ("ro", "Ruminiya", "Romania", "Buxarest", "Bucharest", 3, _v([(0, 43, 127), (252, 209, 22), QZ]), 1.5, "v3"),
    ("td", "Chad", "Chad", "Njamena", "N'Djamena", 3, _v([(0, 38, 100), (254, 203, 0), (198, 12, 48)]), 1.5, "v3"),
    ("mc", "Monako", "Monaco", "Monako", "Monaco", 3, _h([QZ, OQB]), 1.25, "h2"),
    ("ye", "Yaman", "Yemen", "San'o", "Sana'a", 3, _h([QZ, OQB, QORA]), 1.5, "h3"),
    ("ng", "Nigeriya", "Nigeria", "Abuja", "Abuja", 3, _v([(0, 135, 81), OQB, (0, 135, 81)]), 2, "v3"),
    ("ml", "Mali", "Mali", "Bamako", "Bamako", 3, _v([(20, 181, 58), (252, 209, 22), QZ]), 1.5, "v3"),
    ("gn", "Gvineya", "Guinea", "Konakri", "Conakry", 3, _v([QZ, (252, 209, 22), (0, 148, 96)]), 1.5, "v3"),
    ("ci", "Kot-d'Ivuar", "Ivory Coast", "Yamusukro", "Yamoussoukro", 3,
     _v([(247, 127, 0), OQB, (0, 158, 96)]), 1.5, "v3"),
    ("is", "Islandiya", "Iceland", "Reykyavik", "Reykjavik", 3,
     _skandinav((2, 82, 156), (220, 30, 53), OQB), 1.39, "xoch"),
    ("am", "Armaniston", "Armenia", "Yerevan", "Yerevan", 3, _h([(217, 0, 18), (0, 51, 160), (242, 168, 0)]), 2, "h3"),
    ("so", "Somali", "Somalia", "Mogadisho", "Mogadishu", 3, _somali, 1.5, "yulduz"),
    ("sd", "Sudan", "Sudan", "Xartum", "Khartoum", 3, _sudan, 2, "uchburchak"),
    ("ae", "BAA", "UAE", "Abu-Dabi", "Abu Dhabi", 3, _baa, 2, "uchburchak"),
    ("kw", "Kuvayt", "Kuwait", "Kuvayt", "Kuwait City", 3, _kuvayt, 2, "uchburchak"),
    ("jm", "Yamayka", "Jamaica", "Kingston", "Kingston", 3, _yamayka, 2, "xoch"),
    ("tz", "Tanzaniya", "Tanzania", "Dodoma", "Dodoma", 3, _tanzaniya, 1.5, "uchburchak"),
    ("tn", "Tunis", "Tunisia", "Tunis", "Tunis", 3, _tunis, 1.5, "hilol"),
    ("la", "Laos", "Laos", "Vyentyan", "Vientiane", 3, _laos, 1.5, "doira"),
    ("ga", "Gabon", "Gabon", "Librevil", "Libreville", 3, _h([(0, 158, 96), (252, 209, 22), (58, 117, 196)]), 4 / 3, "h3"),
    ("sl", "Syerra-Leone", "Sierra Leone", "Fritaun", "Freetown", 3,
     _h([(30, 181, 58), OQB, (0, 114, 198)]), 1.5, "h3"),
    ("bj", "Benin", "Benin", "Porto-Novo", "Porto-Novo", 3, _benin, 1.5, "h2"),
    ("mu", "Mavrikiy", "Mauritius", "Port-Lui", "Port Louis", 3,
     _h([(234, 40, 57), (26, 32, 108), (255, 213, 0), (0, 165, 81)]), 1.5, "h3"),
    ("pw", "Palau", "Palau", "Ngerulmud", "Ngerulmud", 3, _palau, 1.6, "doira"),
    ("lu", "Lyuksemburg", "Luxembourg", "Lyuksemburg", "Luxembourg", 3,
     _h([(237, 41, 57), OQB, (0, 161, 222)]), 5 / 3, "h3"),
    ("pa", "Panama", "Panama", "Panama", "Panama City", 3, _panama, 1.5, "yulduz"),
]
# Qolgan davlatlar: rasmi bir marta internetdan (dastur GitHub omboridan) yuklanadi va raqamjon_kesh/bayroqlar ga saqlanadi.
# Rasmlar Wikimedia asosidagi ochiq to'plamdan (bayroqlar jamoat mulki). Oxirgi ustun — mintaqa (o'xshash javob uchun).
BAYROQLAR_YUKLANADI = [
    ("af", "Afg'oniston", "Afghanistan", "Kobul", "Kabul", 2, None, 1.5, "r_a"),
    ("al", "Albaniya", "Albania", "Tirana", "Tirana", 3, None, 1.4, "r_e"),
    ("dz", "Jazoir", "Algeria", "Jazoir", "Algiers", 2, None, 1.5, "r_f"),
    ("ad", "Andorra", "Andorra", "Andorra-la-Velya", "Andorra la Vella", 3, None, 1.427, "r_e"),
    ("ao", "Angola", "Angola", "Luanda", "Luanda", 3, None, 1.5, "r_f"),
    ("ag", "Antigua va Barbuda", "Antigua and Barbuda", "Sent-Jons", "Saint John's", 3, None, 1.5, "r_m"),
    ("ar", "Argentina", "Argentina", "Buenos-Ayres", "Buenos Aires", 1, None, 1.6, "r_m"),
    ("au", "Avstraliya", "Australia", "Kanberra", "Canberra", 1, None, 2, "r_o"),
    ("bs", "Bagama orollari", "Bahamas", "Nassau", "Nassau", 3, None, 2, "r_m"),
    ("bh", "Bahrayn", "Bahrain", "Manama", "Manama", 3, None, 1.667, "r_a"),
    ("bb", "Barbados", "Barbados", "Bridjtaun", "Bridgetown", 3, None, 1.5, "r_m"),
    ("by", "Belarus", "Belarus", "Minsk", "Minsk", 2, None, 2, "r_e"),
    ("bz", "Beliz", "Belize", "Belmopan", "Belmopan", 3, None, 1.667, "r_m"),
    ("bt", "Butan", "Bhutan", "Thimpxu", "Thimphu", 3, None, 1.5, "r_a"),
    ("bo", "Boliviya", "Bolivia", "Sukre", "Sucre", 3, None, 1.467, "r_m"),
    ("ba", "Bosniya va Gertsegovina", "Bosnia and Herzegovina", "Sarayevo", "Sarajevo", 3, None, 2, "r_e"),
    ("bw", "Botsvana", "Botswana", "Gaborone", "Gaborone", 3, None, 1.5, "r_f"),
    ("br", "Braziliya", "Brazil", "Braziliya", "Brasilia", 1, None, 1.427, "r_m"),
    ("bn", "Bruney", "Brunei", "Bandar-Seri-Begavan", "Bandar Seri Begawan", 3, None, 2, "r_a"),
    ("bf", "Burkina-Faso", "Burkina Faso", "Uagadugu", "Ouagadougou", 3, None, 1.5, "r_f"),
    ("bi", "Burundi", "Burundi", "Gitega", "Gitega", 3, None, 1.667, "r_f"),
    ("cv", "Kabo-Verde", "Cabo Verde", "Praya", "Praia", 3, None, 1.7, "r_f"),
    ("kh", "Kambodja", "Cambodia", "Pnompen", "Phnom Penh", 3, None, 1.56, "r_a"),
    ("cm", "Kamerun", "Cameroon", "Yaunde", "Yaounde", 3, None, 1.5, "r_f"),
    ("ca", "Kanada", "Canada", "Ottava", "Ottawa", 1, None, 2, "r_m"),
    ("cf", "Markaziy Afrika Respublikasi", "Central African Republic", "Bangi", "Bangui", 3, None, 1.5, "r_f"),
    ("km", "Komor orollari", "Comoros", "Moroni", "Moroni", 3, None, 1.667, "r_f"),
    ("cg", "Kongo Respublikasi", "Republic of the Congo", "Brazzavil", "Brazzaville", 3, None, 1.5, "r_f"),
    ("cd", "Kongo Demokratik Respublikasi", "DR Congo", "Kinshasa", "Kinshasa", 3, None, 1.333, "r_f"),
    ("cr", "Kosta-Rika", "Costa Rica", "San-Xose", "San Jose", 3, None, 1.667, "r_m"),
    ("hr", "Xorvatiya", "Croatia", "Zagreb", "Zagreb", 2, None, 2, "r_e"),
    ("cy", "Kipr", "Cyprus", "Nikosiya", "Nicosia", 3, None, 1.5, "r_e"),
    ("dj", "Jibuti", "Djibouti", "Jibuti", "Djibouti", 3, None, 1.5, "r_f"),
    ("dm", "Dominika", "Dominica", "Rozo", "Roseau", 3, None, 2, "r_m"),
    ("do", "Dominikan Respublikasi", "Dominican Republic", "Santo-Domingo", "Santo Domingo", 3, None, 1.5, "r_m"),
    ("ec", "Ekvador", "Ecuador", "Kito", "Quito", 3, None, 1.5, "r_m"),
    ("eg", "Misr", "Egypt", "Qohira", "Cairo", 2, None, 1.5, "r_f"),
    ("sv", "Salvador", "El Salvador", "San-Salvador", "San Salvador", 3, None, 1.773, "r_m"),
    ("gq", "Ekvatorial Gvineya", "Equatorial Guinea", "Malabo", "Malabo", 3, None, 1.5, "r_f"),
    ("er", "Eritreya", "Eritrea", "Asmera", "Asmara", 3, None, 2, "r_f"),
    ("sz", "Esvatini", "Eswatini", "Mbabane", "Mbabane", 3, None, 1.5, "r_f"),
    ("et", "Efiopiya", "Ethiopia", "Addis-Abeba", "Addis Ababa", 3, None, 2, "r_f"),
    ("fj", "Fiji", "Fiji", "Suva", "Suva", 3, None, 2, "r_o"),
    ("gm", "Gambiya", "Gambia", "Banjul", "Banjul", 3, None, 1.5, "r_f"),
    ("ge", "Gruziya", "Georgia", "Tbilisi", "Tbilisi", 2, None, 1.5, "r_a"),
    ("gh", "Gana", "Ghana", "Akkra", "Accra", 3, None, 1.5, "r_f"),
    ("gd", "Grenada", "Grenada", "Sent-Jorjes", "Saint George's", 3, None, 1.667, "r_m"),
    ("gt", "Gvatemala", "Guatemala", "Gvatemala", "Guatemala City", 3, None, 1.6, "r_m"),
    ("gw", "Gvineya-Bisau", "Guinea-Bissau", "Bisau", "Bissau", 3, None, 2, "r_f"),
    ("gy", "Gayana", "Guyana", "Jorjtaun", "Georgetown", 3, None, 1.667, "r_m"),
    ("ht", "Gaiti", "Haiti", "Port-o-Prens", "Port-au-Prince", 3, None, 1.667, "r_m"),
    ("hn", "Gonduras", "Honduras", "Tegusigalpa", "Tegucigalpa", 3, None, 2, "r_m"),
    ("in", "Hindiston", "India", "Nyu-Dehli", "New Delhi", 1, None, 1.5, "r_a"),
    ("ir", "Eron", "Iran", "Tehron", "Tehran", 2, None, 1.753, "r_a"),
    ("iq", "Iroq", "Iraq", "Bag'dod", "Baghdad", 2, None, 1.5, "r_a"),
    ("il", "Isroil", "Israel", "", "", 3, None, 1.373, "r_a"),
    ("jo", "Iordaniya", "Jordan", "Ammon", "Amman", 3, None, 2, "r_a"),
    ("kz", "Qozog'iston", "Kazakhstan", "Astana", "Astana", 1, None, 2, "r_a"),
    ("ke", "Keniya", "Kenya", "Nayrobi", "Nairobi", 2, None, 1.5, "r_f"),
    ("ki", "Kiribati", "Kiribati", "Janubiy Tarava", "South Tarawa", 3, None, 2, "r_o"),
    ("kp", "Shimoliy Koreya", "North Korea", "Pxenyan", "Pyongyang", 2, None, 2, "r_a"),
    ("kr", "Janubiy Koreya", "South Korea", "Seul", "Seoul", 1, None, 1.5, "r_a"),
    ("kg", "Qirg'iziston", "Kyrgyzstan", "Bishkek", "Bishkek", 1, None, 1.667, "r_a"),
    ("lb", "Livan", "Lebanon", "Bayrut", "Beirut", 2, None, 1.5, "r_a"),
    ("ls", "Lesoto", "Lesotho", "Maseru", "Maseru", 3, None, 1.5, "r_f"),
    ("lr", "Liberiya", "Liberia", "Monroviya", "Monrovia", 3, None, 1.9, "r_f"),
    ("ly", "Liviya", "Libya", "Tripoli", "Tripoli", 3, None, 2, "r_f"),
    ("li", "Lixtenshteyn", "Liechtenstein", "Vaduts", "Vaduz", 3, None, 1.667, "r_e"),
    ("mg", "Madagaskar", "Madagascar", "Antananarivu", "Antananarivo", 3, None, 1.5, "r_f"),
    ("mw", "Malavi", "Malawi", "Lilongve", "Lilongwe", 3, None, 1.5, "r_f"),
    ("my", "Malayziya", "Malaysia", "Kuala-Lumpur", "Kuala Lumpur", 2, None, 2, "r_a"),
    ("mv", "Maldiv orollari", "Maldives", "Male", "Male", 3, None, 1.5, "r_a"),
    ("mt", "Malta", "Malta", "Valletta", "Valletta", 3, None, 1.5, "r_e"),
    ("mh", "Marshall orollari", "Marshall Islands", "Majuro", "Majuro", 3, None, 1.9, "r_o"),
    ("mr", "Mavritaniya", "Mauritania", "Nuakshot", "Nouakchott", 3, None, 1.5, "r_f"),
    ("mx", "Meksika", "Mexico", "Mexiko", "Mexico City", 1, None, 1.753, "r_m"),
    ("fm", "Mikroneziya", "Micronesia", "Palikir", "Palikir", 3, None, 1.9, "r_o"),
    ("md", "Moldova", "Moldova", "Kishinyov", "Chisinau", 3, None, 2, "r_e"),
    ("mn", "Mo'g'uliston", "Mongolia", "Ulan-Bator", "Ulaanbaatar", 2, None, 2, "r_a"),
    ("me", "Chernogoriya", "Montenegro", "Podgoritsa", "Podgorica", 3, None, 2, "r_e"),
    ("ma", "Marokash", "Morocco", "Rabot", "Rabat", 2, None, 1.5, "r_f"),
    ("mz", "Mozambik", "Mozambique", "Maputu", "Maputo", 3, None, 1.5, "r_f"),
    ("mm", "Myanma", "Myanmar", "Neypido", "Naypyidaw", 3, None, 1.5, "r_a"),
    ("na", "Namibiya", "Namibia", "Vindxuk", "Windhoek", 3, None, 1.5, "r_f"),
    ("nr", "Nauru", "Nauru", "Yaren", "Yaren", 3, None, 2, "r_o"),
    ("np", "Nepal", "Nepal", "Katmandu", "Kathmandu", 2, None, 0.82, "r_a"),
    ("nz", "Yangi Zelandiya", "New Zealand", "Vellington", "Wellington", 2, None, 2, "r_o"),
    ("ni", "Nikaragua", "Nicaragua", "Managua", "Managua", 3, None, 1.667, "r_m"),
    ("ne", "Niger", "Niger", "Niamey", "Niamey", 3, None, 1.167, "r_f"),
    ("mk", "Shimoliy Makedoniya", "North Macedonia", "Skopye", "Skopje", 3, None, 2, "r_e"),
    ("om", "Ummon", "Oman", "Masqat", "Muscat", 3, None, 2, "r_a"),
    ("pg", "Papua — Yangi Gvineya", "Papua New Guinea", "Port-Morsbi", "Port Moresby", 3, None, 1.333, "r_o"),
    ("py", "Paragvay", "Paraguay", "Asunson", "Asuncion", 3, None, 1.82, "r_m"),
    ("pe", "Peru", "Peru", "Lima", "Lima", 2, None, 1.5, "r_m"),
    ("ph", "Filippin", "Philippines", "Manila", "Manila", 2, None, 2, "r_a"),
    ("pt", "Portugaliya", "Portugal", "Lissabon", "Lisbon", 1, None, 1.5, "r_e"),
    ("qa", "Qatar", "Qatar", "Doha", "Doha", 2, None, 2.542, "r_a"),
    ("rw", "Ruanda", "Rwanda", "Kigali", "Kigali", 3, None, 1.5, "r_f"),
    ("kn", "Sent-Kits va Nevis", "Saint Kitts and Nevis", "Basster", "Basseterre", 3, None, 1.5, "r_m"),
    ("lc", "Sent-Lyusiya", "Saint Lucia", "Kastri", "Castries", 3, None, 2, "r_m"),
    ("vc", "Sent-Vinsent va Grenadinlar", "Saint Vincent and the Grenadines", "Kingstaun", "Kingstown", 3, None, 1.5, "r_m"),
    ("ws", "Samoa", "Samoa", "Apia", "Apia", 3, None, 2, "r_o"),
    ("sm", "San-Marino", "San Marino", "San-Marino", "San Marino", 3, None, 1.333, "r_e"),
    ("st", "San-Tome va Prinsipi", "Sao Tome and Principe", "San-Tome", "Sao Tome", 3, None, 2, "r_f"),
    ("sa", "Saudiya Arabistoni", "Saudi Arabia", "Ar-Riyod", "Riyadh", 1, None, 1.5, "r_a"),
    ("sn", "Senegal", "Senegal", "Dakar", "Dakar", 3, None, 1.5, "r_f"),
    ("rs", "Serbiya", "Serbia", "Belgrad", "Belgrade", 2, None, 1.5, "r_e"),
    ("sc", "Seyshel orollari", "Seychelles", "Viktoriya", "Victoria", 3, None, 2, "r_f"),
    ("sg", "Singapur", "Singapore", "Singapur", "Singapore", 2, None, 1.5, "r_a"),
    ("sk", "Slovakiya", "Slovakia", "Bratislava", "Bratislava", 3, None, 1.5, "r_e"),
    ("si", "Sloveniya", "Slovenia", "Lyublyana", "Ljubljana", 3, None, 2, "r_e"),
    ("sb", "Solomon orollari", "Solomon Islands", "Xoniara", "Honiara", 3, None, 2, "r_o"),
    ("za", "Janubiy Afrika", "South Africa", "Pretoriya", "Pretoria", 2, None, 1.5, "r_f"),
    ("ss", "Janubiy Sudan", "South Sudan", "Juba", "Juba", 3, None, 2, "r_f"),
    ("es", "Ispaniya", "Spain", "Madrid", "Madrid", 1, None, 1.5, "r_e"),
    ("lk", "Shri-Lanka", "Sri Lanka", "Shri-Jayavardenepura-Kotte", "Sri Jayawardenepura Kotte", 3, None, 2, "r_a"),
    ("sr", "Surinam", "Suriname", "Paramaribo", "Paramaribo", 3, None, 1.5, "r_m"),
    ("sy", "Suriya", "Syria", "Damashq", "Damascus", 3, None, 1.5, "r_a"),
    ("tj", "Tojikiston", "Tajikistan", "Dushanbe", "Dushanbe", 1, None, 2, "r_a"),
    ("tl", "Sharqiy Timor", "Timor-Leste", "Dili", "Dili", 3, None, 2, "r_a"),
    ("tg", "Togo", "Togo", "Lome", "Lome", 3, None, 1.62, "r_f"),
    ("to", "Tonga", "Tonga", "Nukualofa", "Nuku'alofa", 3, None, 2, "r_o"),
    ("tt", "Trinidad va Tobago", "Trinidad and Tobago", "Port-of-Speyn", "Port of Spain", 3, None, 1.667, "r_m"),
    ("tm", "Turkmaniston", "Turkmenistan", "Ashxobod", "Ashgabat", 1, None, 1.5, "r_a"),
    ("tv", "Tuvalu", "Tuvalu", "Funafuti", "Funafuti", 3, None, 2, "r_o"),
    ("ug", "Uganda", "Uganda", "Kampala", "Kampala", 3, None, 1.5, "r_f"),
    ("uy", "Urugvay", "Uruguay", "Montevideo", "Montevideo", 3, None, 1.5, "r_m"),
    ("vu", "Vanuatu", "Vanuatu", "Port-Vila", "Port Vila", 3, None, 1.667, "r_o"),
    ("ve", "Venesuela", "Venezuela", "Karakas", "Caracas", 2, None, 1.5, "r_m"),
    ("zm", "Zambiya", "Zambia", "Lusaka", "Lusaka", 3, None, 1.5, "r_f"),
    ("zw", "Zimbabve", "Zimbabwe", "Xarare", "Harare", 3, None, 2, "r_f"),
    ("va", "Vatikan", "Vatican City", "Vatikan", "Vatican City", 3, None, 1, "r_e"),
    ("ps", "Falastin", "Palestine", "", "", 3, None, 2, "r_a"),
]
BAYROQLAR = BAYROQLAR + BAYROQLAR_YUKLANADI   # jami 195 ta: BMT a'zolari + Vatikan + Falastin
BAYROQ = {b[0]: b for b in BAYROQLAR}
TOPLAMLAR = {
    "mashhur": ("Mashhur bayroqlar", "Famous flags", lambda b: b[5] <= 2),
    "hammasi": ("Hamma bayroqlar", "All flags", lambda b: True),
}
_BAYROQ_KESH = {}
BAYROQ_PAPKA = os.path.join(KESH_PAPKA, "bayroqlar")
_BAYROQ_YUKLASH_QULF = threading.Lock()


def _bayroq_fayl(kalit):
    return os.path.join(BAYROQ_PAPKA, kalit + ".png")


def bayroq_bor(kalit):
    """Bayroq rasmi tayyormi: kodda chiziladi yoki allaqachon yuklab olingan."""
    return BAYROQ[kalit][6] is not None or os.path.isfile(_bayroq_fayl(kalit))


def bayroqlar_yukla(kalitlar=None, xabar=None):
    """Yetishmayotgan bayroq rasmlarini (dastur omboridagi bayroqlar/ papkasidan) bir marta yuklab saqlaydi.
    xabar(tayyor, jami). Yuklab bo'lmaganlar ro'yxatini qaytaradi."""
    import io
    from concurrent.futures import ThreadPoolExecutor
    with _BAYROQ_YUKLASH_QULF:
        kerak = [k for k in (kalitlar if kalitlar is not None else list(BAYROQ)) if k in BAYROQ and not bayroq_bor(k)]
        if not kerak:
            return []
        os.makedirs(BAYROQ_PAPKA, exist_ok=True)

        def bitta(k):
            try:
                data = _yuklab_ol(f"bayroqlar/{k}.png", timeout=25)
                if not data.startswith(b"\x89PNG"):
                    raise ValueError("PNG emas")
                Image.open(io.BytesIO(data)).verify()
                vaqtincha = _bayroq_fayl(k) + ".tmp"
                with open(vaqtincha, "wb") as f:
                    f.write(data)
                os.replace(vaqtincha, _bayroq_fayl(k))
                return None
            except Exception:  # noqa
                return k
        xato = []
        with ThreadPoolExecutor(6) as ex:
            for i, natija_ in enumerate(ex.map(bitta, kerak), 1):
                if natija_:
                    xato.append(natija_)
                if xabar:
                    xabar(i, len(kerak))
        return xato


def bayroq_rasm(kalit, eng_w, eng_h):
    """Bayroqni (eng_w x eng_h) ichiga sig'adigan o'lchamda, silliq qilib chizadi (yoki yuklangan rasmdan)."""
    b = BAYROQ[kalit]
    nisbat = b[7]
    w = min(eng_w, eng_h * nisbat)
    h = w / nisbat
    w, h = max(2, int(w)), max(2, int(h))
    k = (kalit, w, h)
    if k not in _BAYROQ_KESH:
        if b[6] is None:
            try:
                with Image.open(_bayroq_fayl(kalit)) as f_:
                    im = f_.convert("RGB")
            except (OSError, ValueError):
                im = Image.new("RGB", (w, h), (226, 232, 240))     # hali yuklanmagan: kulrang «?»
                d = ImageDraw.Draw(im)
                d.text((w / 2, h / 2), "?", font=shrift(max(8, h * .6)), fill=(148, 163, 184), anchor="mm")
                return im
            _BAYROQ_KESH[k] = im.resize((w, h), Image.LANCZOS)
        else:
            S = 3
            im = Image.new("RGB", (w * S, h * S), OQB)
            b[6](ImageDraw.Draw(im), w * S, h * S)
            _BAYROQ_KESH[k] = im.resize((w, h), Image.LANCZOS)
    return _BAYROQ_KESH[k]


BTIL = {
    "uz": dict(sarlavha="BAYROQNI TOP", kirish1="Davlatni bayrog'idan", kirish2="topa olasizmi?",
               kirish3="{n} ta bayroq • har biriga {t} soniya",
               kirish4="Har bir bayroq qaysi davlatniki? 3 ta javobdan to'g'risini toping!",
               savol="Bu qaysi davlat bayrog'i?", poytaxt="Poytaxti: {p}",
               oxiri="Barakalla!", oxiri2="Nechta bayroqni topdingiz?", obuna="Obuna bo'ling: {u}"),
    "en": dict(sarlavha="GUESS THE FLAG", kirish1="Can you guess the country", kirish2="by its flag?",
               kirish3="{n} flags • {t} seconds each",
               kirish4="Which country does each flag belong to? Pick the right answer!",
               savol="Which country's flag is this?", poytaxt="Capital: {p}",
               oxiri="Well done!", oxiri2="How many flags did you guess?", obuna="Subscribe: {u}"),
}

# Ko'zga yoqimli, uyg'un fon ranglari (yuqori, past)
PALITRALAR = [
    ((124, 58, 237), (219, 39, 119)),   # binafsha — pushti
    ((14, 116, 144), (16, 185, 129)),   # moviy — firuza
    ((37, 99, 235), (124, 58, 237)),    # ko'k — binafsha
    ((234, 88, 12), (225, 29, 72)),     # quyosh — qizil
    ((49, 46, 129), (14, 116, 144)),    # tun — moviy
    ((22, 163, 74), (13, 148, 136)),    # yashil — firuza
]
# Tanlovlar oynasidagi nomlar (PALITRALAR bilan bir xil tartibda)
BAYROQ_FONLARI = {
    "binafsha": ("Binafsha", 0), "firuza": ("Dengiz", 1), "kok": ("Ko'k osmon", 2),
    "quyosh": ("Quyosh", 3), "tun": ("Tungi osmon", 4), "yashil": ("Yashil", 5),
}
BAYROQ_SAVOL_GAPLARI = {
    "uz": ["Bu qaysi davlat bayrog'i?", "Bu bayroq qaysi davlatniki?", "Qani, bu qaysi davlat?",
           "Bu bayroqni taniysizmi?"],
    "en": ["Which country's flag is this?", "Whose flag is this?", "Can you name this country?",
           "Do you know this flag?"],
}


def bayroq_fon_namuna(kalit, px_w=176, px_h=99):
    """Tanlov oynasi uchun kichik namuna: gradient fon + oq karta ichida bayroq + 3 javob."""
    if kalit in BAYROQ_FONLARI:
        a, b = PALITRALAR[BAYROQ_FONLARI[kalit][1]]
    else:
        a, b = PALITRALAR[0]
    W, H = px_w * 2, px_h * 2
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / max(1, H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    q = int(H * .2)
    naqsh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dn = ImageDraw.Draw(naqsh)
    for x in range(-H, W + H, q * 2):
        dn.polygon([(x, H), (x + q, H), (x + q + H, 0), (x + H, 0)], fill=(255, 255, 255, 16))
    img.paste(naqsh, (0, 0), naqsh)
    d.rounded_rectangle([W * .06, H * .14, W * .54, H * .86], radius=H * .06, fill=(255, 255, 255))
    rejim(False)
    br = bayroq_rasm("uz", int(W * .4), int(H * .5))
    img.paste(br, (int(W * .3 - br.width / 2), int(H * .5 - br.height / 2)))
    for i in range(3):
        y0 = H * (.16 + i * .25)
        d.rounded_rectangle([W * .6, y0, W * .94, y0 + H * .18], radius=H * .09,
                            fill=(34, 197, 94) if i == 1 else (255, 255, 255))
    return img.resize((px_w, px_h), Image.LANCZOS)


def bayroq_tartibi():
    """Tanlash sahifasidagi tartib: o'zbekcha nom bo'yicha alifbo. [(raqam, kalit), ...] — raqam 1 dan."""
    return [(i, b[0]) for i, b in enumerate(sorted(BAYROQLAR, key=lambda b: b[1].lower().replace("'", "")), 1)]


def raqamlarni_oqi(matn_, eng_kop):
    """«1, 5, 12-20» -> [1, 5, 12, ..., 20] (takrorsiz, yozilgan tartibda). Noto'g'ri qismlar tashlab ketiladi."""
    natija = []
    for q in matn_.replace(";", ",").replace(" ", ",").split(","):
        q = q.strip().replace("–", "-").replace("—", "-")
        if not q:
            continue
        try:
            if "-" in q[1:]:
                a_, b_ = q.split("-", 1)
                a_, b_ = int(a_), int(b_)
                oraliq = range(a_, b_ + 1) if a_ <= b_ else range(a_, b_ - 1, -1)
            else:
                oraliq = [int(q)]
        except ValueError:
            continue
        for n in oraliq:
            if 1 <= n <= eng_kop and n not in natija:
                natija.append(n)
    return natija


def bayroq_savollari(toplam="mashhur", soni=20, til="uz", tanlangan=None):
    """[(kalit, [3 variant kaliti], to'g'ri indeks), ...] — osondan qiyinga.
    tanlangan — foydalanuvchi o'zi tanlagan bayroq kalitlari (shu tartibda chiqadi)."""
    tanlov = [BAYROQ[k] for k in (tanlangan or []) if k in BAYROQ]
    if not tanlov:
        tanlov = [b for b in BAYROQLAR if TOPLAMLAR.get(toplam, TOPLAMLAR["mashhur"])[2](b) and bayroq_bor(b[0])]
        random.shuffle(tanlov)
        tanlov = sorted(tanlov[:max(1, min(soni, len(tanlov)))], key=lambda b: b[5])
    natija = []
    for i, b in enumerate(tanlov):
        qiyin = i >= len(tanlov) / 2
        boshqalar = [x for x in BAYROQLAR if x[0] != b[0]]
        oxshash = [x for x in boshqalar if x[8] == b[8]]
        random.shuffle(oxshash); random.shuffle(boshqalar)
        tanl = (oxshash[:1] if qiyin else []) + boshqalar
        chalg = []
        for x in tanl:
            if x[0] not in chalg:
                chalg.append(x[0])
            if len(chalg) == 2:
                break
        v = chalg + [b[0]]
        random.shuffle(v)
        natija.append((b[0], v, v.index(b[0])))
    return natija


# ------------------------------------------------------------ ovoz effektlari (sintez)
def _shovqin_sweep(davom, f0, f1, kuch=.35):
    """"Vush": filtrlangan shovqin, chastotasi f0 dan f1 ga siljiydi."""
    sr = SAMPLE_RATE
    n = int(sr * davom)
    y, chiq = 0.0, []
    for i in range(n):
        t = i / n
        f = f0 + (f1 - f0) * t
        a = min(1.0, 2 * math.pi * f / sr)
        y += a * (random.uniform(-1, 1) - y)
        chiq.append(kuch * y * math.sin(math.pi * t) * 2.2)
    return chiq


def _ton(davom, f, kuch=.3, sond=6.0, f_oxir=None, garm=0.0):
    sr = SAMPLE_RATE
    n = int(sr * davom)
    faza, chiq = 0.0, []
    for i in range(n):
        t = i / sr
        ff = f if f_oxir is None else f + (f_oxir - f) * i / n
        faza += 2 * math.pi * ff / sr
        chiq.append(kuch * (math.sin(faza) + garm * math.sin(2 * faza)) * math.exp(-t * sond)
                    * min(1.0, t * 400))
    return chiq


def _aralash(*qismlar_):
    """[(boshlanish_soniya, signal), ...] ni bitta signalga qo'shadi."""
    uz = max(int(b * SAMPLE_RATE) + len(s) for b, s in qismlar_)
    buf = [0.0] * uz
    for b, s in qismlar_:
        o = int(b * SAMPLE_RATE)
        for i, v in enumerate(s):
            buf[o + i] += v
    return buf


def otish_ovozi(tur, p=1.0):
    """O'tish animatsiyasiga mos ovoz; p — baland-pastlik (har safar biroz farq)."""
    if tur == "chap" or tur == "ong":
        return _shovqin_sweep(.45, 300 * p, 3500 * p)
    if tur == "pop":
        return _aralash((0, _ton(.12, 300 * p, .5, 30, 900 * p)), (.08, _ton(.25, 1320 * p, .18, 12)))
    if tur == "tushish":
        return _aralash((0, _shovqin_sweep(.25, 3000 * p, 400 * p, .25)),
                        (.3, _ton(.18, 160 * p, .55, 22, 70 * p)), (.52, _ton(.12, 140 * p, .3, 28, 70 * p)))
    if tur == "parda":
        return _aralash((0, _shovqin_sweep(.6, 200 * p, 1800 * p, .3)),
                        *[(.05 + k * .07, _ton(.35, f * p, .1, 8)) for k, f in enumerate((523, 659, 784, 1047))])
    if tur == "uchqun":
        return _aralash(*[(k * .045, _ton(.3, random.choice((1568, 1760, 2093, 2349, 2637)) * p, .09, 10))
                          for k in range(9)])
    return _aralash((0, _ton(.6, 392 * p, .12, 4)), (.1, _ton(.6, 587 * p, .1, 4)))   # so'nish


def galaba_ovozi(k, p=1.0):
    kuylar = [(523, 659, 784, 1047), (587, 740, 880), (659, 784, 988, 1319), (440, 554, 659, 880),
              (784, 988, 1175)]
    kuy = kuylar[k % len(kuylar)]
    return _aralash(*[(i * .09, _ton(.7, f * p, .17, 4.5, garm=.2)) for i, f in enumerate(kuy)])


TAYMER_TURLARI = ["chiziq", "halqa", "nuqtalar", "raketa", "raqam"]


def taymer_tik(tur, p=1.0):
    if tur == "chiziq":
        return _ton(.08, 1200 * p, .4, 55)
    if tur == "halqa":
        return _ton(.25, 1568 * p, .22, 14, garm=.4)
    if tur == "nuqtalar":
        return _ton(.12, (400 + random.random() * 40) * p, .45, 30, 1400 * p)
    if tur == "raketa":
        return _shovqin_sweep(.18, 600 * p, 2500 * p, .18)
    return _ton(.15, 140 * p, .6, 25, 60 * p)


# ------------------------------------------------------------ chizish
OTISHLAR = ["chap", "ong", "pop", "tushish", "parda", "uchqun", "sonish"]


def _fon_bayroq(palitra):
    """Gradient + diagonal chiziqli naqsh."""
    a, b = palitra
    w, h = R.W, R.H
    kichik = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        kichik.putpixel((0, y), tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3)))
    img = kichik.resize((w, h), Image.BILINEAR)
    naqsh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(naqsh)
    q = z(70)
    for x in range(-h, w + h, q * 2):
        d.polygon([(x, h), (x + q, h), (x + q + h, 0), (x + h, 0)], fill=(255, 255, 255, 16))
    img.paste(naqsh, (0, 0), naqsh)
    return img


def _bt():
    if not R.shorts:
        return dict(sarl=(640, 62), yulduz=(70, 62), karta=(60, 125, 700, 610),
                    var=[(760, 160 + i * 150, 1225, 270 + i * 150) for i in range(3)],
                    savol=(380, 590), taymer=(60, 650, 1220, 696), logo=(1215, 62))
    return dict(sarl=(360, 120), yulduz=(70, 120), karta=(50, 200, 670, 640),
                var=[(60, 700 + i * 140, 660, 810 + i * 140) for i in range(3)],
                savol=(360, 603), taymer=(60, 1130, 660, 1200), logo=(650, 120))


def _sarlavha_yoz(d, x, y, s, olcham, rang=(255, 214, 10)):
    d.text((z(x), z(y)), s, font=F(olcham), fill=rang, anchor="mm",
           stroke_width=z(olcham / 9), stroke_fill=(30, 27, 75))


def _soya_karta(q, x0, y0, x1, y1, radius, rang=OQ, alfa=255):
    d = ImageDraw.Draw(q)
    d.rounded_rectangle([z(x0), z(y0 + 9), z(x1), z(y1 + 9)], radius=z(radius), fill=(20, 10, 60, 70))
    d.rounded_rectangle([z(x0), z(y0), z(x1), z(y1)], radius=z(radius), fill=rang + (alfa,))


def bayroq_qatlam(c, ochiq_t=0.0):
    """Savol kartasi va variantlar (shaffof qatlam). c: kalit, vars, togri, raqam, til."""
    L = _bt()
    T = BTIL[c["til"]]
    q = Image.new("RGBA", (R.W, R.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(q)
    x0, y0, x1, y1 = L["karta"]
    _soya_karta(q, x0, y0, x1, y1, 30)
    bx0, by0, bx1, by1 = x0 + 40, y0 + 35, x1 - 40, y1 - 75
    br = bayroq_rasm(c["kalit"], z(bx1 - bx0), z(by1 - by0))
    px, py = z((bx0 + bx1) / 2) - br.width // 2, z((by0 + by1) / 2) - br.height // 2
    d.rectangle([px + z(5), py + z(7), px + br.width + z(5), py + br.height + z(7)], fill=(0, 0, 0, 45))
    q.paste(br, (px, py))
    d.rectangle([px, py, px + br.width - 1, py + br.height - 1], outline=(203, 213, 225, 255), width=max(1, z(1)))
    sx, sy = L["savol"]
    b = BAYROQ[c["kalit"]]
    if ochiq_t > 0:
        a = int(255 * yumshoq(ochiq_t * 2))
        nom = b[1] if c["til"] == "uz" else b[2]
        pt = T["poytaxt"].format(p=b[3] if c["til"] == "uz" else b[4]) if b[3] else ""
        yoz_ = f"{nom}  •  {pt}" if pt else nom
        matn(d, sx, sy - 6, yoz_, sigdir(d, yoz_, 30, x1 - x0 - 40), (22, 163, 74, a))
    else:
        matn(d, sx, sy - 6, T["savol"], sigdir(d, T["savol"], 30, x1 - x0 - 40), (71, 85, 105, 255))
    harflar = "ABC"
    for i, (vx0, vy0, vx1, vy1) in enumerate(L["var"]):
        togri = i == c["togri"]
        rang, alfa, hrang = OQ, 255, (124, 58, 237)
        if ochiq_t > 0:
            if togri:
                rang = tuple(int(255 + (v - 255) * min(1, ochiq_t * 2)) for v in (34, 197, 94))
                hrang = (21, 128, 61)
            else:
                alfa = int(255 - 140 * min(1, ochiq_t * 2))
        s = 1 + (0.06 * math.sin(math.pi * min(1, ochiq_t * 1.6)) if togri and ochiq_t > 0 else 0)
        cx, cy = (vx0 + vx1) / 2, (vy0 + vy1) / 2
        hw, hh = (vx1 - vx0) / 2 * s, (vy1 - vy0) / 2 * s
        _soya_karta(q, cx - hw, cy - hh, cx + hw, cy + hh, hh, rang, alfa)
        r = hh - 14
        lx = cx - hw + 14 + r
        d.ellipse([z(lx - r), z(cy - r), z(lx + r), z(cy + r)], fill=hrang + (alfa,))
        if togri and ochiq_t > .3:     # ✓ shriftsiz chiziladi (Windows Arial'da bu belgi yo'q)
            d.line([(z(lx - r * .42), z(cy + r * .02)), (z(lx - r * .1), z(cy + r * .34)),
                    (z(lx + r * .45), z(cy - r * .32))], fill=(255, 255, 255, alfa), width=z(r * .2), joint="curve")
        else:
            matn(d, lx, cy + 1, harflar[i], r * 1.05, (255, 255, 255, alfa))
        v = BAYROQ[c["vars"][i]]
        nom = v[1] if c["til"] == "uz" else v[2]
        rang_m = (255, 255, 255, 255) if togri and ochiq_t > .4 else (30, 27, 75, alfa)
        matn(d, lx + r + 22, cy + 1, nom, sigdir(d, nom, 44, hw * 2 - 2 * r - 60), rang_m, anchor="lm")
    return q


def _sarlavha_qatlam(fon, c, T):
    """Fon + doimiy yuqori qator (sarlavha, raqam yulduzi, kanal logosi)."""
    L = _bt()
    img = fon.copy()
    d = ImageDraw.Draw(img)
    sx, sy = L["sarl"]
    _sarlavha_yoz(d, sx, sy, T["sarlavha"], sigdir(d, T["sarlavha"], 52 if not R.shorts else 48, R.LW - 290))
    if c:
        yx, yy = L["yulduz"]
        _yulduz_n(d, z(yx), z(yy + 3), z(48), (30, 27, 75), ichki=.48)
        _yulduz_n(d, z(yx), z(yy), z(46), (255, 214, 10), ichki=.48)
        matn(d, yx, yy + 4, str(c["raqam"]), 26 if c["raqam"] < 100 else 20, (30, 27, 75))
    if kanal_bor():
        lx, ly = L["logo"]
        r = 36
        d.ellipse([z(lx - r - 4), z(ly - r - 4), z(lx + r + 4), z(ly + r + 4)], fill=OQ)
        bel = kanal_belgisi(z(2 * r))
        img.paste(bel, (z(lx - r), z(ly - r)), bel)
    return img


def bayroq_taymer(img, tur, qolgan, taymer):
    L = _bt()
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = L["taymer"]
    cy = (y0 + y1) / 2
    ulush = max(0.0, qolgan / taymer)
    rang = (34, 197, 94) if ulush > .5 else (250, 204, 21) if ulush > .25 else (239, 68, 68)
    son = str(max(1, math.ceil(qolgan - 1e-9)))
    tsik = 1 - (qolgan % 1 if qolgan % 1 else 1)        # har soniyadagi faza 0..1
    if tur == "chiziq":
        r = (y1 - y0) / 2 - 6
        d.rounded_rectangle([z(x0), z(cy - r / 2), z(x1), z(cy + r / 2)], radius=z(r / 2), fill=(226, 224, 245))
        xe = x0 + (x1 - x0) * ulush
        if xe - x0 > r:
            d.rounded_rectangle([z(x0), z(cy - r / 2), z(xe), z(cy + r / 2)], radius=z(r / 2), fill=rang)
            d.rounded_rectangle([z(x0 + 6), z(cy - r / 2 + 3), z(xe - 6), z(cy - r / 6)], radius=z(r / 4),
                                fill=tuple(min(255, v + 60) for v in rang))
        R_ = r + 6
        cx = max(x0 + R_, xe)
        d.ellipse([z(cx - R_), z(cy - R_), z(cx + R_), z(cy + R_)], fill=OQ, outline=rang, width=z(5))
        matn(d, cx, cy + 1, son, R_ * 1.1, (30, 27, 75))
    elif tur == "halqa":
        cx, R_ = (x0 + x1) / 2, (y1 - y0) / 2 + 8
        d.ellipse([z(cx - R_), z(cy - R_), z(cx + R_), z(cy + R_)], fill=OQ)
        d.arc([z(cx - R_ + 5), z(cy - R_ + 5), z(cx + R_ - 5), z(cy + R_ - 5)], -90, -90 + 360 * ulush,
              fill=rang, width=z(9))
        matn(d, cx, cy + 1, son, R_ * .95, (30, 27, 75))
    elif tur == "nuqtalar":
        n = int(round(taymer))
        bo = min(70, (x1 - x0) / max(1, n))
        bx = (x0 + x1) / 2 - bo * (n - 1) / 2
        faol = math.ceil(qolgan - 1e-9)
        for k in range(n):
            r = 17
            if k < faol - 1:
                d.ellipse([z(bx + k * bo - r), z(cy - r), z(bx + k * bo + r), z(cy + r)], fill=rang)
            elif k == faol - 1:
                r2 = r * (1.25 - .25 * tsik)
                d.ellipse([z(bx + k * bo - r2), z(cy - r2), z(bx + k * bo + r2), z(cy + r2)], fill=OQ)
                d.ellipse([z(bx + k * bo - r2 + 5), z(cy - r2 + 5), z(bx + k * bo + r2 - 5), z(cy + r2 - 5)],
                          fill=rang)
            else:
                d.ellipse([z(bx + k * bo - r), z(cy - r), z(bx + k * bo + r), z(cy + r)], outline=(226, 224, 245),
                          width=z(3))
    elif tur == "raketa":
        for xx in range(int(x0), int(x1) - 40, 26):
            d.ellipse([z(xx), z(cy - 3), z(xx + 6), z(cy + 3)], fill=(255, 255, 255))
        pr = 22
        d.ellipse([z(x1 - 2 * pr), z(cy - pr), z(x1), z(cy + pr)], fill=(250, 204, 21))
        d.ellipse([z(x1 - 2 * pr + 8), z(cy - pr + 6), z(x1 - 2 * pr + 18), z(cy - pr + 16)], fill=(234, 179, 8))
        rx = x0 + (x1 - x0 - 2 * pr - 40) * (1 - ulush)
        d.polygon([(z(rx - 34), z(cy - 9)), (z(rx - 34 - 18 - 10 * tsik), z(cy)), (z(rx - 34), z(cy + 9))],
                  fill=(251, 146, 60))
        d.rounded_rectangle([z(rx - 36), z(cy - 12), z(rx + 10), z(cy + 12)], radius=z(12), fill=OQ)
        d.polygon([(z(rx + 8), z(cy - 12)), (z(rx + 30), z(cy)), (z(rx + 8), z(cy + 12))], fill=(239, 68, 68))
        d.ellipse([z(rx - 14), z(cy - 6), z(rx - 2), z(cy + 6)], fill=(56, 189, 248))
        matn(d, rx - 12, cy - 34, son, 28, OQ)
    else:   # raqam — sakrab turuvchi katta raqam
        cx = (x0 + x1) / 2
        s = 1 + .35 * max(0.0, 1 - tsik * 4)
        R_ = ((y1 - y0) / 2 + 6) * s
        d.ellipse([z(cx - R_), z(cy - R_), z(cx + R_), z(cy + R_)], fill=rang)
        matn(d, cx, cy + 1, son, R_ * 1.15, OQ)


def _qatlam_otish(fon, q, tur, t, kirish=True):
    """Qatlamni o'tish animatsiyasi bilan fon ustiga qo'yadi. t: 0..1."""
    img = fon.copy()
    if not kirish:
        t = 1 - t
    e = yumshoq(t)
    if tur in ("chap", "ong"):
        yon = 1 if (tur == "chap") == kirish else -1
        dx = int(R.W * (1 - e) * yon)
        img.paste(q, (dx, 0), q)
    elif tur == "tushish":
        b = 1 - abs(math.cos(t * math.pi * 2.5)) * (1 - t) ** 2 if kirish else e
        dy = int(-R.H * (1 - b))
        img.paste(q, (0, dy), q)
    elif tur in ("pop", "uchqun"):
        s = max(0.02, sakrash(t) if kirish else e)
        w, h = max(1, int(R.W * s)), max(1, int(R.H * s))
        q2 = q.resize((w, h), Image.BILINEAR)
        img.paste(q2, ((R.W - w) // 2, (R.H - h) // 2), q2)
        if tur == "uchqun" and kirish and t < .9:
            d = ImageDraw.Draw(img)
            rnd = random.Random(7)
            for k in range(26):
                a = rnd.random() * 2 * math.pi
                rr = (0.1 + t * 0.6) * R.H * (0.6 + rnd.random() * .6)
                x, y = R.W / 2 + rr * math.cos(a), R.H / 2 + rr * math.sin(a)
                _yulduz_n(d, x, y, z(10 + rnd.random() * 12) * (1 - t), (255, 236, 130))
    elif tur == "parda":
        img.paste(q, (0, 0), q)
        d = ImageDraw.Draw(img)
        k = int(R.W * (1 - e))
        ranglar = [(255, 214, 10), (255, 255, 255), (30, 27, 75)]
        for i, rang in enumerate(ranglar):
            kk = k - i * z(30) if kirish else k - i * z(30)
            if kk > 0:
                d.rectangle([R.W - kk, 0, R.W, R.H] if kirish else [0, 0, kk, R.H], fill=rang)
    else:   # so'nish
        q2 = q.copy()
        q2.putalpha(q.getchannel("A").point(lambda p: int(p * e)))
        img.paste(q2, (0, 0), q2)
    return img


def bayroq_kirish_kadri(fon, T, n, taymer, t, namunalar):
    img = _sarlavha_qatlam(fon, None, {"sarlavha": ""})
    d = ImageDraw.Draw(img)
    cx = R.LW / 2
    a = yumshoq(t * 3)
    y1, y2, y3 = (150, 235, 315) if not R.shorts else (250, 340, 430)
    _sarlavha_yoz(d, cx, y1 - 20 * (1 - a), T["kirish1"], sigdir(d, T["kirish1"], 64, R.LW - 80), OQ)
    _sarlavha_yoz(d, cx, y2 - 20 * (1 - a), T["kirish2"], sigdir(d, T["kirish2"], 72, R.LW - 80))
    s3 = T["kirish3"].format(n=n, t=f"{taymer:g}")
    matn(d, cx, y3, s3, sigdir(d, s3, 30, R.LW - 80), (255, 255, 255))
    if not R.shorts:
        kw, kh, gy, qadam = 230, 160, 440, 270
        joylar = [(cx + (i - 1.5) * qadam, gy) for i in range(4)]
    else:
        kw, kh, qadam = 270, 190, 300
        joylar = [(cx + (i % 2 - .5) * qadam, 640 + (i // 2) * 290) for i in range(4)]
    for i, (x, y) in enumerate(joylar):
        tt = max(0.0, min(1.0, (t * 4.5 - 0.6 - i * 0.45)))
        if tt <= 0:
            continue
        s = sakrash(tt)
        w_, h_ = kw * s / 2, kh * s / 2
        q = Image.new("RGBA", (R.W, R.H), (0, 0, 0, 0))
        _soya_karta(q, x - w_, y - h_, x + w_, y + h_, 20)
        br = bayroq_rasm(namunalar[i], max(4, z(kw * s - 36)), max(4, z(kh * s - 36)))
        q.paste(br, (z(x) - br.width // 2, z(y) - br.height // 2))
        img.paste(q, (0, 0), q)
        d = ImageDraw.Draw(img)
        if tt > .5:
            qy = y + kh / 2 + 42
            rr = 30
            d.ellipse([z(x - rr), z(qy - rr), z(x + rr), z(qy + rr)], fill=(255, 214, 10))
            matn(d, x, qy + 2, "?", 40, (30, 27, 75))
    if t > .55:
        yy = (650 if not R.shorts else 1170)
        if R.shorts and "? " in T["kirish4"]:
            q1, q2 = T["kirish4"].split("? ", 1)
            matn(d, cx, yy - 24, q1 + "?", sigdir(d, q1 + "?", 32, R.LW - 60), (255, 255, 255))
            matn(d, cx, yy + 24, q2, sigdir(d, q2, 32, R.LW - 60), (255, 255, 255))
        else:
            matn(d, cx, yy, T["kirish4"], sigdir(d, T["kirish4"], 30, R.LW - 60), (255, 255, 255))
    return img


def bayroq_oxiri_kadri(fon, T, t):
    img = fon.copy()
    d = ImageDraw.Draw(img)
    cx, cy = R.LW / 2, R.LH / 2
    s = sakrash(min(1, t * 2))
    _sarlavha_yoz(d, cx, cy - 70, T["oxiri"], 96 * max(.3, s))
    matn(d, cx, cy + 40, T["oxiri2"], sigdir(d, T["oxiri2"], 40, R.LW - 80), OQ)
    if KANAL["user"]:
        o = T["obuna"].format(u=KANAL["user"])
        matn(d, cx, cy + 110, o, sigdir(d, o, 34, R.LW - 80), (255, 214, 10))
    if kanal_bor():
        bel = kanal_belgisi(z(110))
        img.paste(bel, (z(cx - 55), z(cy - 250)), bel)
    return img


def bayroq_youtube(savollar, til, shorts, taymer):
    n = len(savollar)
    nomlar = [BAYROQ[s[0]][1 if til == "uz" else 2] for s in savollar]
    u = f"\n\n{KANAL['user']}" if KANAL["user"] else ""
    if til == "uz":
        nomi = f"Bayroqni top! 🌍 {n} ta davlat bayrog'i | Bolalar uchun viktorina" + (" #shorts" if shorts else "")
        tavsif = (f"Davlatni bayrog'idan topa olasizmi? 🌍\n{n} ta bayroq, har biriga {taymer:g} soniya. "
                  f"3 ta javobdan to'g'risini toping!\n\nVideodagi davlatlar: {', '.join(nomlar)}.\n\n"
                  "Bolalar dunyoni bilib, o'rganib o'ssin! Oilangiz bilan birga o'ynang. 👨‍👩‍👧"
                  f"{u}\n\n#bayroqlar #viktorina #bolalaruchun #geografiya #talim" + (" #shorts" if shorts else ""))
        teglar = "bayroqni top, bayroqlar, davlatlar, viktorina, bolalar uchun, geografiya, flag quiz, guess the flag"
    else:
        nomi = f"Guess the Flag! 🌍 {n} Country Flags Quiz for Kids" + (" #shorts" if shorts else "")
        tavsif = (f"Can you guess the country by its flag? 🌍\n{n} flags, {taymer:g} seconds each. "
                  f"Pick the right answer from 3 choices!\n\nCountries in this video: {', '.join(nomlar)}.\n\n"
                  "A fun geography quiz for kids and families. 👨‍👩‍👧"
                  f"{u}\n\n#flagquiz #guesstheflag #geography #kidsquiz #education" + (" #shorts" if shorts else ""))
        teglar = "guess the flag, flag quiz, flags of the world, geography quiz, kids quiz, countries, education"
    return dict(nomi=nomi[:100], tavsif=tavsif, teglar=teglar)


BAYROQ_JAVOB = 2.6


def _bayroq_gaplari(savollar, til, T, taymer):
    """Diktor o'qiydigan gaplar: {kalit: matn}."""
    n = len(savollar)
    son = son_uz if til == "uz" else str
    if til == "uz":
        g = {"kirish": f"{T['kirish1']} {T['kirish2']} {son(n).capitalize()} ta bayroq, har biriga {son(int(taymer))} soniya. "
                       "Keling, boshladik!"}
    else:
        g = {"kirish": f"{T['kirish1']} {T['kirish2']} {n} flags, {int(taymer)} seconds each. Let's start!"}
    savol_gaplari = BAYROQ_SAVOL_GAPLARI[til]
    for i, (kalit, _v, _t) in enumerate(savollar, 1):
        b = BAYROQ[kalit]
        g[("s", i)] = savol_gaplari[(i - 1) % len(savol_gaplari)]
        if til == "uz":
            g[("j", i)] = f"To'g'ri javob: {b[1]}!" + (f" Poytaxti — {b[3]}." if b[3] else "")
        else:
            g[("j", i)] = f"It's {b[2]}!" + (f" The capital is {b[4]}." if b[4] else "")
    g["oxiri"] = f"{T['oxiri']} {T['oxiri2']}"
    return g


def _bayroq_bitta(savollar, chiqish, shorts, taymer, til, musiqa, progress, bosh, umumiy, belgi,
                  diktor=None, musiqa_trek=None, fon=None):
    rejim(shorts)
    T = BTIL[til]
    ff = ffmpeg_topish()
    # --- diktor gaplari oldindan tayyorlanadi (uzunligiga qarab video vaqti cho'ziladi)
    gap, nutq = {}, []
    if diktor is not None:
        gaplar = _bayroq_gaplari(savollar, til, T, taymer)
        kalitlar = list(gaplar)

        def xabar_(x):
            if progress:
                progress(bosh, umumiy, f"{belgi}{x}")
        fayllar = tts_fayllar([gaplar[k] for k in kalitlar], til, diktor, xabar_)
        dekod = {}
        for k, (_g, yol_) in zip(kalitlar, fayllar):
            if yol_ not in dekod:
                dekod[yol_] = _ffmpeg_dekod(yol_)
            gap[k] = dekod[yol_]
    tmp = tempfile.mkdtemp()
    v_yol, a_yol = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    flags = 0x08000000 if os.name == "nt" else 0
    p = subprocess.Popen(
        [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{R.W}x{R.H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high",
         "-pix_fmt", "yuv420p", "-g", str(FPS * 2), v_yol],
        stdin=subprocess.PIPE, creationflags=flags)
    vaqt, voqealar = 0.0, []

    def yoz(img, soniya=None):
        nonlocal vaqt
        b_ = img.convert("RGB").tobytes()
        n = 1 if soniya is None else round(soniya * FPS)
        for _ in range(n):
            _kadr_yoz(p, b_)
        vaqt += n / FPS

    def ovoz(sig):
        voqealar.append((vaqt, sig))

    def gapir(k, vaqt_):
        """k-gapni vaqt_ da boshlaydi; davomiyligini qaytaradi (diktor yo'q bo'lsa 0)."""
        if k not in gap:
            return 0.0
        voqealar.append((vaqt_, gap[k]))
        d_ = len(gap[k]) / SAMPLE_RATE
        nutq.append((vaqt_, vaqt_ + d_))
        return d_

    if fon in BAYROQ_FONLARI:
        pal = [PALITRALAR[BAYROQ_FONLARI[fon][1]]]          # tanlangan bitta fon
    else:
        pal = PALITRALAR[:]                                   # har 5 savolda boshqa fon
        random.shuffle(pal)
    fon = _fon_bayroq(pal[0])
    try:
        namunalar = random.sample([b[0] for b in BAYROQLAR if b[5] == 1 and bayroq_bor(b[0])], 4)
        kirish_d = 4.5 if not shorts else 3.6
        nk = int(kirish_d * FPS)
        pop_vaqt = [0.6 + i * 0.45 for i in range(4)]
        for k in range(nk):
            t = k / nk
            for i, pv in enumerate(pop_vaqt):
                if abs(t * 4.5 - pv) < 0.5 / FPS * 4.5 / kirish_d:
                    ovoz(otish_ovozi("pop", 0.9 + i * 0.1))
            yoz(bayroq_kirish_kadri(fon, T, len(savollar), taymer, t, namunalar))
        d_ = gapir("kirish", .3)
        if d_ and .3 + d_ + .4 > vaqt:
            yoz(bayroq_kirish_kadri(fon, T, len(savollar), taymer, 1.0, namunalar), .3 + d_ + .4 - vaqt)

        oldingi_otish, oldingi_taymer = None, None
        ovoz_n = 0
        for i, (kalit, vars_, togri) in enumerate(savollar, 1):
            if progress:
                progress(bosh + i - 1, umumiy, f"{belgi}{BAYROQ[kalit][1]}")
            fon = _fon_bayroq(pal[(i - 1) // 5 % len(pal)])
            c = dict(kalit=kalit, vars=vars_, togri=togri, raqam=i, til=til)
            asos = _sarlavha_qatlam(fon, c, T)
            q = bayroq_qatlam(c)
            otish = random.choice([o for o in OTISHLAR if o != oldingi_otish])
            oldingi_otish = otish
            tt = random.choice([x for x in TAYMER_TURLARI if x != oldingi_taymer])
            oldingi_taymer = tt
            ovoz(otish_ovozi(otish, random.uniform(.88, 1.15)))
            n = int(.6 * FPS)
            for k in range(n):
                yoz(_qatlam_otish(asos, q, otish, (k + 1) / n))
            statik = asos.copy()
            statik.paste(q, (0, 0), q)
            d_ = gapir(("s", i), vaqt + .05)                    # diktor savolni o'qiydi
            yoz(statik, max(0.4, d_ + .3))
            pt = random.uniform(.92, 1.1)
            tik = taymer_tik(tt, pt)
            for k in range(int(taymer * FPS)):
                if k % FPS == 0:
                    ovoz(tik)
                im = statik.copy()
                bayroq_taymer(im, tt, taymer - k / FPS, taymer)
                yoz(im)
            ovoz(galaba_ovozi(ovoz_n, random.uniform(.95, 1.06)))
            ovoz_n += 1
            d_ = gapir(("j", i), vaqt + .35)                    # diktor javobni aytadi
            n = int(.8 * FPS)
            for k in range(n):
                im = asos.copy()
                qq = bayroq_qatlam(c, (k + 1) / n)
                im.paste(qq, (0, 0), qq)
                yoz(im)
            oxirgi = asos.copy()
            oxirgi.paste(qq, (0, 0), qq)
            yoz(oxirgi, max(BAYROQ_JAVOB - .8, .35 + d_ + .4 - .8))
            chiq = random.choice(["chap", "ong", "pop", "sonish"])
            n = int(.35 * FPS)
            for k in range(n):
                yoz(_qatlam_otish(asos, qq, chiq, (k + 1) / n, kirish=False))
        for k in range(int(.6 * FPS)):
            yoz(bayroq_oxiri_kadri(fon, T, k / (.6 * FPS)))
        ovoz(galaba_ovozi(0))
        d_ = gapir("oxiri", vaqt + .2)
        yoz(bayroq_oxiri_kadri(fon, T, 1.0), max(2.4 if shorts else 3.2, d_ + .9))
        p.stdin.close(); p.wait()
        if p.returncode:
            raise RuntimeError("Video kodlashda xato (ffmpeg).")
        if progress:
            progress(bosh + len(savollar), umumiy, f"{belgi}ovoz va musiqa qo'shilmoqda...")
        ovoz_yoz(a_yol, voqealar, vaqt, musiqa, "tinch" if musiqa_trek is None else musiqa_trek, nutq)
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", v_yol, "-i", a_yol,
                        "-c:v", "copy", "-af", ovoz_filtri(a_yol), "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
                        "-movflags", "+faststart", "-shortest", chiqish],
                       check=True, creationflags=flags)
    finally:
        if p.poll() is None:
            p.kill()
        shutil.rmtree(tmp, ignore_errors=True)
    return vaqt


def bayroq_video_yarat(chiqish, toplam="mashhur", soni=20, taymer=5, til="uz", progress=None,
                       kanal_nomi="", kanal_user="", kanal_rasm="", musiqa=0.0, format="long",
                       diktor=None, musiqa_trek=None, fon=None, tanlangan=None):
    """diktor: None yoki DIKTORLAR[til] dagi raqam; musiqa_trek: MUSIQALAR raqami yoki None (tasodifiy);
    fon: BAYROQ_FONLARI kaliti yoki None/"tasodifiy" (har 5 savolda boshqa rang)."""
    kanal_tayyorla(kanal_nomi, kanal_user, kanal_rasm)

    def yuk_xabar(i, n):
        if progress:
            progress(0, 1, f"Bayroq rasmlari yuklanmoqda {i}/{n}...")
    if tanlangan:
        yoq = bayroqlar_yukla(tanlangan, yuk_xabar)
        if yoq:
            raise RuntimeError("Bu bayroqlarning rasmini yuklab bo'lmadi — internet kerak (bir marta):\n"
                               + ", ".join(BAYROQ[k][1] for k in yoq[:15]) + ("..." if len(yoq) > 15 else ""))
    else:
        bayroqlar_yukla(None, yuk_xabar)          # internet bo'lmasa — bor bayroqlardan tanlanadi
    savollar = bayroq_savollari(toplam, soni, til, tanlangan)
    if not isinstance(musiqa_trek, int) or not 0 <= musiqa_trek < len(MUSIQALAR):
        musiqa_trek = random.randrange(len(MUSIQALAR))
    asos = os.path.splitext(chiqish)[0]
    ishlar = []
    if format in ("long", "ikkalasi"):
        ishlar.append((savollar, asos + ".mp4", False, None, 1))
    if format in ("shorts", "ikkalasi"):
        bittasi = .6 + .4 + taymer + BAYROQ_JAVOB + .35 + (3.2 if diktor is not None else 0)
        sig = max(1, int((SHORTS_MAX - 7) // bittasi))
        bol = [savollar[i:i + sig] for i in range(0, len(savollar), sig)]
        for k, b in enumerate(bol, 1):
            nom = asos + ("_shorts" if format == "ikkalasi" else "") + (f"_{k}" if len(bol) > 1 else "") + ".mp4"
            ishlar.append((b, nom, True, k, len(bol)))
    umumiy = sum(len(x[0]) for x in ishlar)
    natija, bosh = [], 0
    if musiqa > 0 and progress:
        progress(0, umumiy, f"Musiqa tayyorlanmoqda: «{MUSIQALAR[musiqa_trek][0]}»...")
    for sv, yol, shorts, qism, qs in ishlar:
        belgi = ("Shorts" + (f" {qism}/{qs}" if qs > 1 else "") if shorts else "Long") + ":  "
        davom = _bayroq_bitta(sv, yol, shorts, taymer, til, musiqa, progress, bosh, umumiy, belgi,
                              diktor, musiqa_trek, fon)
        bosh += len(sv)
        muq = bayroq_muqova(sv, til, shorts, os.path.splitext(yol)[0] + "_muqova.jpg")
        natija.append(dict(yol=yol, turi="shorts" if shorts else "long", qism=qism if qs > 1 else None,
                           davom=davom, muqova=muq, youtube=bayroq_youtube(sv, til, shorts, taymer)))
    with open(asos + "_youtube.txt", "w", encoding="utf-8") as f:
        for n in natija:
            f.write("=" * 70 + f"\nVIDEO:  {os.path.basename(n['yol'])}\nMUQOVA: {os.path.basename(n['muqova'])}\n"
                    + "=" * 70 + "\n\n")
            f.write("NOMI:\n" + n["youtube"]["nomi"] + "\n\nTAVSIF:\n" + n["youtube"]["tavsif"]
                    + "\n\nTEGLAR:\n" + n["youtube"]["teglar"] + "\n\n\n")
    if progress:
        progress(umumiy, umumiy, "Tayyor")
    return natija


# =================================================================== RAQAMJON HIMOYADA
# «Raqamlar jangi»: 5 qatorli maydon. Misol ko'targan maxluqlar (Xatojonlar) bostirib keladi,
# tomoshabin misolni yechadi, so'ng askar to'g'ri javob bilan o'q uzib maxluqni yengadi.
# Hamma qahramon, rasm, musiqa va ovoz dastur ichida yaratiladi (begona o'yindan hech narsa olinmaydi).
QR = MQ_QORA


def _a(c, al=255):
    return tuple(c[:3]) + ((c[3],) if len(c) == 4 else (al,))


def _yulduz_l(cx, cy, r, ich, n=5, burchak=0.0):
    """Mahalliy koordinatalarda yulduz uchlari."""
    return [(cx + (r if i % 2 == 0 else r * ich) * math.cos(burchak + math.pi * i / n - math.pi / 2),
             cy + (r if i % 2 == 0 else r * ich) * math.sin(burchak + math.pi * i / n - math.pi / 2))
            for i in range(n * 2)]


class _Chiz:
    """Kichik rasm (sprayt) chizuvchi: mahalliy birliklarda (u — piksel/birlik).
    3 barobar katta chizib, keyin kichraytiriladi — chiziqlar silliq chiqadi."""
    SS = 3

    def __init__(s, w, h, u):
        s.w, s.h, s.u, s.k = w, h, u, u * s.SS
        s.img = Image.new("RGBA", (max(2, round(w * s.k)), max(2, round(h * s.k))), (0, 0, 0, 0))
        s.d = ImageDraw.Draw(s.img)
        s.ch = max(2, round(2.6 * s.k))
        s.ox = s.oy = 0.0

    def P(s, x, y):
        return ((x + s.ox) * s.k, (y + s.oy) * s.k)

    def B(s, x0, y0, x1, y1):
        a, b = s.P(x0, y0), s.P(x1, y1)
        return [a[0], a[1], max(a[0] + 1, b[0]), max(a[1] + 1, b[1])]

    def _o(s, ol):
        return (_a(QR), s.ch) if ol else (None, 0)

    def el(s, x0, y0, x1, y1, c, ol=True):
        o, w = s._o(ol)
        s.d.ellipse(s.B(x0, y0, x1, y1), fill=_a(c), outline=o, width=w)

    def doira(s, cx, cy, r, c, ol=True):
        s.el(cx - r, cy - r, cx + r, cy + r, c, ol)

    def rr(s, x0, y0, x1, y1, rad, c, ol=True):
        o, w = s._o(ol)
        rad = min(rad, (x1 - x0) / 2, (y1 - y0) / 2)
        s.d.rounded_rectangle(s.B(x0, y0, x1, y1), radius=max(0, rad * s.k), fill=_a(c), outline=o, width=w)

    def pg(s, pts, c, ol=True):
        o, w = s._o(ol)
        s.d.polygon([s.P(x, y) for x, y in pts], fill=_a(c), outline=o, width=w)

    def ln(s, pts, c, w, ol=True):
        P = [s.P(x, y) for x, y in pts]
        wk = w * s.k
        qatlam = ([(QR, wk + 2 * s.ch)] if ol else []) + [(c, wk)]
        for rang, en in qatlam:
            s.d.line(P, fill=_a(rang), width=max(1, round(en)), joint="curve")
            for px, py in (P[0], P[-1]):
                r = en / 2
                s.d.ellipse([px - r, py - r, px + r, py + r], fill=_a(rang))

    def yoy(s, x0, y0, x1, y1, a0, a1, c, w):
        s.d.arc(s.B(x0, y0, x1, y1), a0, a1, fill=_a(c), width=max(1, round(w * s.k)))

    def siluet(s, shakllar, c):
        """Bir nechta shakl — bitta yaxlit tana (ichki chegara chiziqlarisiz)."""
        e0 = s.ch / s.k
        for i in range(2):
            e = e0 if i == 0 else 0
            for sh in shakllar:
                x0, y0, x1, y1 = sh[1:5]
                b = s.B(x0 - e, y0 - e, x1 + e, y1 + e)
                rang = _a(QR) if i == 0 else _a(c)
                if sh[0] == "el":
                    s.d.ellipse(b, fill=rang)
                else:
                    s.d.rounded_rectangle(b, radius=(sh[5] + e) * s.k, fill=rang)

    def tayyor(s):
        return s.img.resize((max(1, round(s.w * s.u)), max(1, round(s.h * s.u))), Image.LANCZOS)


# ------------------------------------------------------------ askarlar (himoyachilar)
ASKAR_TURLARI = ["robot", "ritsar", "mushuk", "sehrgar", "kosmonavt", "ayiq"]
ASKAR_OQI = {"robot": "shar", "ritsar": "kamon", "mushuk": "shuriken", "sehrgar": "yulduz",
             "kosmonavt": "lazer", "ayiq": "yadro"}
ASKAR_RANGLARI = [(37, 99, 235), (220, 38, 38), (22, 163, 74), (147, 51, 234), (234, 88, 12),
                  (219, 39, 119), (8, 145, 178), (202, 138, 4)]
_KUL, _KUL2, _JIGAR = (148, 163, 184), (71, 85, 105), (146, 90, 40)


def askar_sprayt(tur, rang, u, urug=0):
    """Himoyachi askar (o'ngga qaraydi).
    Qaytaradi: (rasm, (oyoq_x, oyoq_y) piksel, (o'q_x, o'q_y) piksel — oyoqqa nisbatan)."""
    rnd = random.Random(urug)
    c = _Chiz(134, 142, u)
    toq, och = _toqroq(rang, .35), _ochroq(rang, .45)
    teri = rnd.choice([(255, 214, 170), (241, 194, 150), (224, 172, 125), (198, 140, 100)])
    if tur == "robot":
        for x in (38, 60):
            c.rr(x, 100, x + 14, 126, 4, _KUL)
        c.rr(31, 120, 57, 136, 7, toq); c.rr(57, 120, 83, 136, 7, toq)
        c.rr(14, 64, 28, 96, 7, toq)
        c.rr(26, 58, 90, 108, 14, rang)
        c.doira(58, 83, 11, och)
        c.ln([(52, 83), (64, 83)], QR, 3, ol=False); c.ln([(58, 77), (58, 89)], QR, 3, ol=False)
        c.ln([(58, 16), (58, 5)], _KUL, 3); c.doira(58, 5, 5, (255, 80, 80))
        c.doira(31, 36, 5, _KUL); c.doira(85, 36, 5, _KUL)
        c.rr(32, 14, 84, 58, 13, rang)
        c.rr(38, 24, 78, 47, 9, (30, 41, 59))
        for x in (50, 67):
            c.el(x - 5, 29, x + 5, 42, (90, 240, 255), ol=False)
        c.yoy(46, 40, 70, 52, 30, 150, (90, 240, 255), 2)
        c.rr(74, 70, 116, 88, 7, _KUL)
        c.rr(110, 66, 124, 92, 4, _KUL2)
        muz = (126, 79)
    elif tur == "ritsar":
        for x in (40, 60):
            c.rr(x, 100, x + 13, 126, 4, _KUL)
        c.el(33, 120, 57, 136, _KUL2); c.el(55, 120, 79, 136, _KUL2)
        c.pg([(30, 62), (86, 62), (94, 112), (22, 112)], rang)
        c.rr(26, 94, 90, 102, 3, (120, 72, 20))
        c.doira(58, 98, 4.5, (250, 204, 21))
        c.el(54, 0, 92, 20, rang)
        c.el(28, 10, 88, 70, (226, 232, 240))
        c.rr(38, 32, 78, 60, 11, teri)
        c.rr(32, 25, 84, 34, 3, _KUL)
        c.doira(51, 44, 3.6, QR, ol=False); c.doira(67, 44, 3.6, QR, ol=False)
        c.yoy(50, 42, 68, 56, 20, 160, QR, 2.2)
        c.pg([(6, 64), (36, 64), (36, 92), (21, 106), (6, 92)], och)
        c.ln([(21, 70), (21, 96)], rang, 4, ol=False); c.ln([(10, 80), (32, 80)], rang, 4, ol=False)
        c.rr(68, 76, 116, 84, 3, _JIGAR)
        c.ln([(110, 60), (118, 80), (110, 100)], (120, 72, 20), 4)
        c.ln([(110, 60), (103, 80), (110, 100)], (240, 240, 240), 1.4, ol=False)
        c.doira(76, 82, 7, teri)
        muz = (122, 80)
    elif tur == "mushuk":
        mo = rnd.choice([(251, 146, 60), (156, 163, 175), (245, 245, 245), (150, 105, 75)])
        kost = (51, 65, 85)
        c.ln([(32, 112), (12, 100), (14, 78)], mo, 8)
        c.el(38, 116, 58, 136, mo); c.el(60, 116, 80, 136, mo)
        c.el(30, 66, 86, 124, kost)
        c.rr(31, 92, 85, 100, 3, rang, ol=False)
        c.pg([(28, 40), (6, 30), (10, 46)], rang); c.pg([(28, 46), (8, 54), (16, 60)], rang)
        c.pg([(30, 36), (28, 6), (54, 22)], mo); c.pg([(86, 36), (88, 6), (62, 22)], mo)
        c.el(24, 16, 92, 74, mo)
        c.pg([(34, 26), (33, 13), (44, 21)], (255, 160, 180), ol=False)
        c.pg([(82, 26), (83, 13), (72, 21)], (255, 160, 180), ol=False)
        c.rr(24, 35, 92, 52, 7, rang)
        c.el(44, 37, 56, 51, OQ); c.el(62, 37, 74, 51, OQ)
        c.doira(52, 44, 3.4, QR, ol=False); c.doira(70, 44, 3.4, QR, ol=False)
        c.pg([(55, 56), (63, 56), (59, 61)], (255, 120, 150), ol=False)
        c.yoy(52, 56, 60, 65, 0, 180, QR, 1.8); c.yoy(58, 56, 66, 65, 0, 180, QR, 1.8)
        for dy in (-3, 2):
            c.ln([(70, 60 + dy / 2), (88, 58 + dy)], QR, 1.1, ol=False)
            c.ln([(46, 60 + dy / 2), (30, 58 + dy)], QR, 1.1, ol=False)
        c.ln([(76, 86), (102, 76)], kost, 9)
        c.doira(104, 75, 7, mo)
        c.pg(_yulduz_l(115, 67, 10, .35, 4), (203, 213, 225))
        c.doira(115, 67, 2, _KUL2, ol=False)
        muz = (116, 68)
    elif tur == "sehrgar":
        to = _toqroq(rang, .3)
        c.pg([(38, 60), (78, 60), (98, 136), (16, 136)], rang)
        for x, y in [(36, 112), (76, 124), (58, 100)]:
            c.pg(_yulduz_l(x, y, 6, .45), (253, 224, 71), ol=False)
        c.el(38, 32, 80, 66, teri)
        c.pg([(40, 54), (78, 54), (59, 98)], OQ)
        c.doira(51, 46, 3.4, QR, ol=False); c.doira(67, 46, 3.4, QR, ol=False)
        c.doira(60, 54, 4, (240, 160, 130))
        c.pg([(30, 38), (88, 38), (72, 14), (64, 0), (54, 16)], to)
        c.pg(_yulduz_l(60, 26, 6, .45), (253, 224, 71), ol=False)
        c.el(20, 31, 98, 45, to)
        c.ln([(78, 94), (112, 70)], (120, 72, 20), 4)
        c.doira(80, 93, 7, teri)
        c.pg(_yulduz_l(114, 66, 11, .45), (253, 224, 71))
        muz = (118, 64)
    elif tur == "kosmonavt":
        oq = (241, 245, 249)
        c.rr(16, 60, 36, 106, 7, (203, 213, 225))
        for x in (38, 60):
            c.rr(x, 100, x + 16, 128, 6, oq)
        c.rr(33, 120, 58, 136, 7, rang); c.rr(57, 120, 82, 136, 7, rang)
        c.rr(28, 58, 88, 110, 16, oq)
        c.rr(44, 70, 72, 90, 4, rang)
        for i, cc in enumerate([(250, 204, 21), (34, 197, 94), (239, 68, 68)]):
            c.doira(50 + i * 8, 80, 2.8, cc, ol=False)
        c.ln([(78, 18), (88, 5)], _KUL, 2.5); c.doira(88, 5, 4.5, (239, 68, 68))
        c.doira(58, 36, 30, oq)
        c.el(39, 20, 79, 54, teri, ol=False)
        c.doira(51, 36, 3.6, QR, ol=False); c.doira(67, 36, 3.6, QR, ol=False)
        c.yoy(50, 36, 68, 48, 20, 160, QR, 2.2)
        c.el(38, 19, 80, 55, (125, 211, 252, 95))
        c.yoy(42, 23, 72, 48, 200, 250, (255, 255, 255, 210), 3)
        c.rr(74, 74, 112, 88, 6, _KUL2); c.rr(108, 72, 122, 90, 4, rang)
        c.doira(78, 84, 7, oq)
        muz = (124, 81)
    else:  # ayiq
        mo = rnd.choice([(161, 98, 58), (205, 140, 85), (120, 80, 50), (235, 235, 228)])
        mo2 = _ochroq(mo, .4)
        c.el(14, 60, 72, 128, mo)
        c.el(26, 78, 60, 122, mo2, ol=False)
        c.el(16, 118, 42, 136, mo)
        c.doira(22, 22, 10, mo); c.doira(66, 22, 10, mo)
        c.doira(22, 22, 5, mo2, ol=False); c.doira(66, 22, 5, mo2, ol=False)
        c.el(12, 14, 76, 72, mo)
        c.rr(14, 13, 74, 27, 7, rang)
        c.el(31, 44, 61, 67, mo2)
        c.el(40, 44, 52, 52, QR, ol=False)
        c.doira(34, 37, 3.6, QR, ol=False); c.doira(56, 37, 3.6, QR, ol=False)
        c.yoy(40, 52, 52, 63, 20, 160, QR, 2)
        c.rr(60, 86, 120, 112, 12, _KUL2)
        c.rr(114, 82, 128, 116, 4, (51, 65, 85))
        c.ln([(72, 88), (72, 110)], (250, 204, 21), 3, ol=False)
        c.doira(80, 120, 15, _JIGAR); c.doira(80, 120, 5, (250, 204, 21))
        c.doira(64, 96, 8, mo)
        muz = (130, 99)
    return c.tayyor(), (60 * u, 136 * u), ((muz[0] - 60) * u, (muz[1] - 136) * u)


def oq_sprayt(tur, rang, u):
    """O'q (snaryad) rasmi; markazi — rasm o'rtasi."""
    c = _Chiz(48, 40, u)
    och = _ochroq(rang, .5)
    if tur == "shar":
        c.doira(24, 20, 17, och + (90,), ol=False)
        c.doira(24, 20, 10, (165, 243, 252))
        c.doira(21, 17, 4, OQ, ol=False)
    elif tur == "kamon":
        c.ln([(4, 20), (34, 20)], _JIGAR, 3)
        c.pg([(32, 13), (45, 20), (32, 27)], (203, 213, 225))
        c.pg([(2, 13), (12, 20), (2, 27), (8, 20)], rang)
    elif tur == "shuriken":
        c.pg(_yulduz_l(24, 20, 15, .33, 4), (203, 213, 225))
        c.doira(24, 20, 3, _KUL2, ol=False)
    elif tur == "yulduz":
        c.doira(24, 20, 17, (253, 224, 71, 80), ol=False)
        c.pg(_yulduz_l(24, 20, 14, .45), (253, 224, 71))
    elif tur == "lazer":
        c.rr(0, 13, 48, 27, 7, rang + (150,), ol=False)
        c.rr(4, 16, 44, 24, 4, och, ol=False)
        c.rr(10, 18, 38, 22, 2, OQ, ol=False)
    else:  # yadro (to'p o'qi)
        c.doira(24, 20, 12, (30, 41, 59))
        c.doira(20, 16, 4, (148, 163, 184), ol=False)
    return c.tayyor()


# ------------------------------------------------------------ maxluqlar (Xatojonlar)
MAXLUQ_RANGLARI = [(132, 204, 22), (74, 222, 128), (168, 85, 247), (45, 212, 191), (251, 146, 60),
                   (244, 114, 182), (96, 165, 250), (234, 179, 8), (163, 177, 120), (129, 140, 248)]


def maxluq_turi(rnd, boss=False, eski=None):
    """Tasodifiy maxluq: rang, shakl, ko'zlar, shox/antenna, og'iz... — har safar boshqacha."""
    for _ in range(20):
        p = dict(rang=rnd.choice(MAXLUQ_RANGLARI), shakl=rnd.choice(["dumaloq", "tomchi", "kvadrat", "nok"]),
                 koz=rnd.choice([1, 2, 2, 3]), tepa=rnd.choice(["shox", "antenna", "tikan", "soch", "yoq"]),
                 ogiz=rnd.choice(["tish", "bitta", "zigzag"]), dog=rnd.random() < .5, yamoq=rnd.random() < .45,
                 qovoq=rnd.random() < .4, koz_r=rnd.uniform(9.5, 12.5), boss=boss)
        if not eski or (p["rang"], p["shakl"]) != (eski["rang"], eski["shakl"]):
            break
    if boss:
        p["rang"] = _toqroq(p["rang"], .15)
    p["top"] = {"dumaloq": 24, "tomchi": 6, "kvadrat": 22, "nok": 4}[p["shakl"]]
    return p


def maxluq_sprayt(p, u, faza=0.0, holat="yur"):
    """Maxluq (chapga yuradi). holat: "yur" yoki "qorq" (qo'rqqan). Oyoq nuqtasi: (70, 180) * u."""
    c = _Chiz(140, 186, u)
    c.oy = 22
    rang = p["rang"]
    toq, och = _toqroq(rang, .3), _ochroq(rang, .35)
    c.el(24, 150, 116, 164, (0, 0, 0, 55), ol=False)
    for i, x in enumerate((50, 90)):
        lift = -8 * max(0.0, math.sin(faza * 2 * math.pi + i * math.pi))
        c.rr(x - 8, 126 + lift, x + 8, 150 + lift, 6, toq)
        c.el(x - 15, 144 + lift, x + 11, 158 + lift, toq)
    c.oy = 22 - 3 * abs(math.sin(faza * 2 * math.pi))
    top = p["top"]
    shakl = p["shakl"]
    if shakl == "dumaloq":
        sh, ey = [("el", 16, 24, 124, 148)], 52
    elif shakl == "tomchi":
        sh, ey = [("el", 28, 6, 112, 84), ("el", 16, 40, 124, 148)], 42
    elif shakl == "kvadrat":
        sh, ey = [("rr", 18, 22, 122, 148, 32)], 52
    else:
        sh, ey = [("el", 34, 4, 106, 72), ("el", 12, 48, 128, 148)], 36
    tepa = p["tepa"]
    if tepa == "shox":
        for s_ in (-1, 1):
            bx = 70 + s_ * 24
            c.pg([(bx - 9, top + 16), (bx + 9, top + 14), (bx + s_ * 12, top - 14)], (254, 243, 199))
    elif tepa == "antenna":
        for s_ in (-1, 1):
            c.ln([(70 + s_ * 12, top + 10), (70 + s_ * 24, top - 10)], toq, 3)
            c.doira(70 + s_ * 24, top - 12, 6, (250, 204, 21))
    elif tepa == "tikan":
        for k in range(3):
            x = 48 + k * 22
            c.pg([(x - 10, top + 16), (x + 10, top + 16), (x, top - 12 + (6 if k != 1 else 0))], toq)
    elif tepa == "soch":
        for k in range(-2, 3):
            c.ln([(70 + k * 6, top + 10), (70 + k * 12, top - 10 + abs(k) * 3)], toq, 4)
    c.siluet(sh, rang)
    c.yoy(24, top + 8, 116, 146, 200, 245, (255, 255, 255, 130), 5)
    if p["dog"]:
        for x, y, r in [(32, 112, 7), (108, 96, 5), (100, 126, 8), (40, 134, 5)]:
            c.doira(x, y, r, toq, ol=False)
    if p["yamoq"]:
        c.rr(88, ey + 30, 110, ey + 48, 3, och)
        for k in range(4):
            c.ln([(91 + k * 6, ey + 27), (91 + k * 6, ey + 51)], QR, 1.3, ol=False)
    n = p["koz"]
    r0 = p["koz_r"] * (1.3 if n == 1 else 1) * (1.18 if holat == "qorq" else 1)
    xs = {1: [70], 2: [53, 87], 3: [45, 70, 95]}[n]
    for i, x in enumerate(xs):
        y = ey - (7 if n == 3 and i == 1 else 0)
        c.el(x - r0, y - r0 * 1.1, x + r0, y + r0 * 1.1, OQ)
        pr = r0 * (.3 if holat == "qorq" else .48)
        c.doira(x - r0 * .32, y + r0 * .12, pr, QR, ol=False)
        c.doira(x - r0 * .32 - pr * .35, y + r0 * .12 - pr * .4, max(.8, pr * .35), OQ, ol=False)
        if p["qovoq"] and holat != "qorq":
            c.d.chord(c.B(x - r0, y - r0 * 1.1, x + r0, y + r0 * 1.1), 180, 360, fill=_a(toq), outline=_a(QR),
                      width=c.ch)
        if p["boss"]:
            sg = 0 if n == 1 else (1 if x < 70 else -1)
            c.ln([(x - r0 - 2, y - r0 * 1.3 - 5 * sg - 4), (x + r0 + 2, y - r0 * 1.3 + 5 * sg - 4)], QR, 4.5,
                 ol=False)
    my = ey + p["koz_r"] * 1.1 + 18 + (4 if n == 1 else 0)
    if holat == "qorq":
        c.el(61, my - 7, 79, my + 11, (120, 20, 40))
    elif p["ogiz"] == "tish":
        c.d.chord(c.B(46, my - 14, 94, my + 12), 0, 180, fill=_a((120, 20, 40)), outline=_a(QR), width=c.ch)
        for x in (56, 68, 80):
            c.pg([(x - 4, my + 1), (x + 4, my + 1), (x, my + 7)], OQ, ol=False)
    elif p["ogiz"] == "bitta":
        c.yoy(50, my - 14, 90, my + 8, 20, 160, QR, 3)
        c.rr(64, my + 5, 72, my + 13, 2, OQ)
    else:
        c.ln([(48 + k * 9, my + (4 if k % 2 else -3)) for k in range(6)], QR, 2.6, ol=False)
    if p["boss"]:
        c.pg([(44, top + 10), (44, top - 16), (57, top - 4), (70, top - 21), (83, top - 4), (96, top - 16),
              (96, top + 10)], (250, 204, 21))
        for x, cc in ((57, (239, 68, 68)), (70, (59, 130, 246)), (83, (34, 197, 94))):
            c.doira(x, top + 3, 3.5, cc, ol=False)
    if holat == "qorq":
        c.pg([(114, ey - 22), (108, ey - 8), (120, ey - 8)], (125, 211, 252), ol=False)
        c.doira(114, ey - 7, 6, (125, 211, 252), ol=False)
    return c.tayyor()


# ------------------------------------------------------------ maydon, matnlar, misollar
HIMOYA_TEMALAR = [
    dict(nom="yoz", osmon=((96, 190, 255), (196, 236, 255)), yo1=(124, 204, 84), yo2=(104, 186, 70),
         tepalik=(86, 168, 72), tuproq=(120, 82, 46), bezak="gul"),
    dict(nom="kuz", osmon=((255, 178, 110), (255, 226, 175)), yo1=(190, 184, 82), yo2=(172, 164, 66),
         tepalik=(206, 118, 52), tuproq=(122, 76, 40), bezak="barg"),
    dict(nom="qish", osmon=((130, 175, 235), (215, 232, 255)), yo1=(236, 244, 252), yo2=(214, 228, 245),
         tepalik=(250, 252, 255), tuproq=(120, 140, 170), bezak="qor"),
    dict(nom="tun", osmon=((22, 26, 74), (70, 58, 140)), yo1=(62, 124, 92), yo2=(52, 108, 80),
         tepalik=(38, 78, 66), tuproq=(40, 52, 50), bezak="chiroq"),
    dict(nom="chol", osmon=((255, 160, 90), (255, 220, 150)), yo1=(234, 200, 124), yo2=(220, 184, 108),
         tepalik=(214, 140, 80), tuproq=(150, 100, 60), bezak="tosh"),
]

HTIL = {
    "uz": dict(sarlavha="RAQAMLAR JANGI!", daraja="{n}-DARAJA", boss="BOSS!", boss2="Kuchli maxluq keldi!",
               galaba="G'ALABA!", galaba2="Bog' himoya qilindi!", kirish="Misolni yech — askar o'q uzadi!",
               izoh="daraja • {n} ta misol", qism="{k}-qism", obuna="Obuna bo'ling: {u}",
               darajalar=["Oson boshlaymiz!", "Qiyinroq!", "Yana qiyinroq!", "Juda qiyin!", "Eng qiyin daraja!"]),
    "en": dict(sarlavha="NUMBER BATTLE!", daraja="LEVEL {n}", boss="BOSS!", boss2="A strong monster is coming!",
               galaba="VICTORY!", galaba2="The garden is safe!", kirish="Solve it — the soldier fires!",
               izoh="levels • {n} problems", qism="Part {k}", obuna="Subscribe: {u}",
               darajalar=["Easy start!", "Harder!", "Even harder!", "Very hard!", "Hardest level!"]),
}

# Qiyinlik: har bir video darajasi (1..5) bazaning qaysi darajalaridan olinadi
HIMOYA_QIYINLIK = {
    "oson": [(1,), (1, 2), (2,), (2, 3), (3, 4)],
    "orta": [(1, 2), (3, 4), (5, 6), (7, 8), (9, 10)],
    "qiyin": [(4, 5), (6,), (7, 8), (8, 9), (9, 10)],
}


def himoya_misollari(har_daraja=4, qiyinlik="orta"):
    """5 daraja, har birida har_daraja ta misol (oxirgisi — BOSS, eng qiyini). Takrorlanmaydi."""
    try:
        baza = baza_oqi()
    except Exception:  # noqa
        baza = {}
    xarita = HIMOYA_QIYINLIK.get(qiyinlik, HIMOYA_QIYINLIK["orta"])
    ishlatilgan, natija = set(), []
    for L, bd in enumerate(xarita, 1):
        ms = []
        for k in range(har_daraja):
            boss = k == har_daraja - 1
            d = bd[-1] if boss else bd[min(len(bd) - 1, k * len(bd) // max(1, har_daraja - 1))]
            r = None
            for _ in range(200):
                q = random.choice(baza[d]) if baza.get(d) else tasodifiy_misol(d)
                try:
                    r = misolni_tahlil(q)
                except Exception:  # noqa
                    r = None
                if r and r[0] not in ishlatilgan and len(r[0]) <= 15:
                    break
            r = r or ("2 + 2", 4)
            ishlatilgan.add(r[0])
            ms.append(r)
        ms[:-1] = sorted(ms[:-1], key=lambda x: (qiyinlik_(x), x[1]))
        natija.append((L, ms))
    return natija


def qiyinlik_(x):
    return qiyinlik(*x)


def _hl():
    """Himoya maydoni joylashuvi (mantiqiy koordinatalar)."""
    if not R.shorts:
        return dict(y0=104, lh=121, def_x=100, sc_a=1.0, sc_m=1.0, m_start=1420, m_stop=920, m_creep=760,
                    font=40, board_max=470, uchish=1800, devor=36, taxta="old",
                    daraja=(18, 10, 214, 56), ball=(1066, 10, 1262, 56), kanal=(640, 33), shrift=27, kanal_ol=34)
    return dict(y0=330, lh=170, def_x=84, sc_a=1.15, sc_m=1.25, m_start=880, m_stop=545, m_creep=475,
                font=48, board_max=420, uchish=1200, devor=20, taxta="tepa",
                daraja=(24, 126, 300, 190), ball=(436, 126, 696, 190), kanal=(360, 58), shrift=36, kanal_ol=44)


class _HSahna:
    """Himoya videosi sahnasi: fon, askarlar, maxluq, o'qlar va effektlarni bitta kadrga yig'adi."""

    def __init__(s, shorts, tema, til):
        rejim(shorts)
        s.L = _hl()
        s.T = HTIL[til]
        s.tema = tema
        s.fon = s._fon()
        s.askar = []
        s.m = None

    def oyoq(s, i):
        L = s.L
        return L["y0"] + L["lh"] * (i + .5) + L["lh"] * .36

    # --- fon (bir marta chiziladi)
    def _fon(s):
        L, t = s.L, s.tema
        rnd = random.Random()
        img = Image.new("RGB", (R.W, R.H))
        d = ImageDraw.Draw(img)
        y0, lh = L["y0"], L["lh"]
        y1 = y0 + 5 * lh
        a, b = t["osmon"]
        for yy in range(z(y0) + 1):
            f = yy / max(1, z(y0))
            d.line([(0, yy), (R.W, yy)], fill=tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3)))
        if t["nom"] == "tun":
            for _ in range(40):
                x, y = rnd.uniform(0, R.LW), rnd.uniform(4, y0 - 20)
                r = rnd.uniform(1, 2.6)
                d.ellipse([z(x - r), z(y - r), z(x + r), z(y + r)], fill=(255, 255, 230))
            mx, my = R.LW * .82, y0 * .42
            d.ellipse([z(mx - 26), z(my - 26), z(mx + 26), z(my + 26)], fill=(255, 248, 210))
            d.ellipse([z(mx - 14), z(my - 30), z(mx + 34), z(my + 18)], fill=a)
        else:
            mx, my = R.LW * .8, y0 * .4
            d.ellipse([z(mx - 40), z(my - 40), z(mx + 40), z(my + 40)], fill=_ochroq(b, .5))
            d.ellipse([z(mx - 28), z(my - 28), z(mx + 28), z(my + 28)], fill=(255, 236, 120))
        for k in range(7):
            cx = R.LW * k / 6 + rnd.uniform(-60, 60)
            r = rnd.uniform(60, 110) * (1.4 if R.shorts else 1)
            d.ellipse([z(cx - r * 1.7), z(y0 - r * .5), z(cx + r * 1.7), z(y0 + r)], fill=t["tepalik"])
        for i in range(5):
            rang = t["yo1"] if i % 2 == 0 else t["yo2"]
            d.rectangle([0, z(y0 + i * lh), R.W, z(y0 + (i + 1) * lh)], fill=rang)
            d.line([(0, z(y0 + i * lh)), (R.W, z(y0 + i * lh))], fill=_toqroq(rang, .12), width=z(3))
        d.rectangle([0, z(y1), R.W, R.H], fill=t["tuproq"])
        d.line([(0, z(y1)), (R.W, z(y1))], fill=_toqroq(t["tuproq"], .3), width=z(4))
        # bezaklar
        for i in range(5):
            rang = t["yo1"] if i % 2 == 0 else t["yo2"]
            for _ in range(14 if not R.shorts else 8):
                x = rnd.uniform(L["def_x"] + 80, R.LW - 12)
                y = y0 + i * lh + rnd.uniform(.12, .9) * lh
                s._bezak(d, x, y, t["bezak"], rnd, rang)
        # askar turadigan joylar
        for i in range(5):
            fy = s.oyoq(i)
            rang = _toqroq(t["yo1"] if i % 2 == 0 else t["yo2"], .18)
            w = 54 * L["sc_a"]
            d.ellipse([z(L["def_x"] - w), z(fy - 12 * L["sc_a"]), z(L["def_x"] + w), z(fy + 10 * L["sc_a"])],
                      fill=rang)
        # chapdagi bog' devori
        dv = L["devor"]
        yog, yog2 = (196, 134, 72), (150, 96, 50)
        d.rectangle([0, z(y0 - 10), z(dv), z(y1)], fill=yog)
        for k in range(int(5 * lh // 30) + 1):
            yy = y0 - 10 + k * 30
            d.line([(0, z(yy)), (z(dv), z(yy))], fill=yog2, width=z(3))
        d.line([(z(dv), z(y0 - 10)), (z(dv), z(y1))], fill=QR, width=z(3))
        return img

    def _bezak(s, d, x, y, tur, rnd, fon_rang):
        ot = _toqroq(fon_rang, .22)
        for k in (-1, 0, 1):
            d.line([(z(x + k * 4), z(y)), (z(x + k * 6), z(y - 9 + abs(k) * 3))], fill=ot, width=z(2))
        if rnd.random() < .5:
            return
        x += rnd.uniform(-14, 14)
        if tur == "gul":
            rr_ = rnd.choice([(255, 255, 255), (250, 204, 21), (244, 114, 182), (248, 113, 113)])
            for k in range(5):
                a = k * 2 * math.pi / 5
                px, py = x + 4.5 * math.cos(a), y + 4.5 * math.sin(a)
                d.ellipse([z(px - 3.6), z(py - 3.6), z(px + 3.6), z(py + 3.6)], fill=rr_)
            d.ellipse([z(x - 2.6), z(y - 2.6), z(x + 2.6), z(y + 2.6)], fill=(250, 204, 21))
        elif tur == "barg":
            rr_ = rnd.choice([(234, 88, 12), (220, 38, 38), (202, 138, 4)])
            d.ellipse([z(x - 7), z(y - 3.5), z(x + 7), z(y + 3.5)], fill=rr_)
        elif tur == "qor":
            d.ellipse([z(x - 10), z(y - 4), z(x + 10), z(y + 4)], fill=(255, 255, 255))
            d.ellipse([z(x - 6), z(y - 1), z(x + 8), z(y + 4)], fill=(203, 220, 240))
        elif tur == "chiroq":
            d.ellipse([z(x - 5), z(y - 5), z(x + 5), z(y + 5)], fill=_ochroq(fon_rang, .25))
            d.ellipse([z(x - 2.2), z(y - 2.2), z(x + 2.2), z(y + 2.2)], fill=(254, 240, 138))
        else:
            d.ellipse([z(x - 8), z(y - 5), z(x + 8), z(y + 4)], fill=(168, 162, 158))
            d.ellipse([z(x - 5), z(y - 4), z(x + 2), z(y - 1)], fill=(214, 211, 209))

    # --- qahramonlar
    def saf(s, rnd):
        """Yangi askarlar safi: 5 qatorga tasodifiy (har xil) askarlar."""
        turlar = rnd.sample(ASKAR_TURLARI, 5)
        ranglar = rnd.sample(ASKAR_RANGLARI, 5)
        u = R.K * s.L["sc_a"]
        s.askar = []
        for tur, rang in zip(turlar, ranglar):
            img, anc, muz = askar_sprayt(tur, rang, u, rnd.random())
            s.askar.append(dict(tur=tur, img=img, anc=anc, muz=muz, oq=oq_sprayt(ASKAR_OQI[tur], rang, R.K * s.L["sc_a"] * 1.3)))

    def maxluq(s, p):
        sc = s.L["sc_m"] * (1.5 if p["boss"] else 1)
        u = R.K * sc
        yur = [maxluq_sprayt(p, u, k / 8) for k in range(8)]
        qorq = maxluq_sprayt(p, u, 0, "qorq")
        oq = Image.new("RGBA", qorq.size, (255, 255, 255, 0))
        oq.putalpha(qorq.getchannel("A"))
        oq = Image.blend(qorq, oq, .75)
        s.m = dict(p=p, sc=sc, yur=yur, qorq=qorq, oq=oq, anc=(70 * u, 180 * u))

    def muzzle(s, i):
        a = s.askar[i]
        return s.L["def_x"] + a["muz"][0] / R.K, s.oyoq(i) + a["muz"][1] / R.K

    def maxluq_nishon(s, x, lane):
        sc = s.m["sc"]
        return x - 36 * sc, s.oyoq(lane) - 64 * sc

    # --- kadr
    def chiz(s, st, vaqt):
        L = s.L
        img = s.fon.copy()
        d = ImageDraw.Draw(img)
        s._hud(img, d, st)
        for i, a in enumerate(s.askar):
            bob = 2.2 * math.sin(2 * math.pi * (vaqt * 1.1 + i * .23))
            x = L["def_x"] - 9 * st["tepki"][i]
            y = s.oyoq(i) + bob + st["dy"][i]
            if y < -40:
                continue
            img.paste(a["img"], (z(x) - round(a["anc"][0]), z(y) - round(a["anc"][1])), a["img"])
        m = st.get("m")
        if m:
            s._maxluq_chiz(img, d, m)
        for o in st["oqlar"]:
            sp = s.askar[o["lane"]]["oq"]
            if o.get("aylan"):
                sp = sp.rotate(o["aylan"], resample=Image.BICUBIC, expand=True)
            img.paste(sp, (z(o["x"]) - sp.width // 2, z(o["y"]) - sp.height // 2), sp)
        for e in st["eff"]:
            s._effekt(img, d, e)
        return img

    def _hud(s, img, d, st):
        L = s.L
        x0, y0, x1, y1 = L["daraja"]
        d.rounded_rectangle([z(x0), z(y0), z(x1), z(y1)], radius=z((y1 - y0) / 2), fill=QR, outline=OQ, width=z(3))
        matn(d, (x0 + x1) / 2, (y0 + y1) / 2 + 1, s.T["daraja"].format(n=st["daraja"]), L["shrift"], MQ_SARIQ)
        x0, y0, x1, y1 = L["ball"]
        d.rounded_rectangle([z(x0), z(y0), z(x1), z(y1)], radius=z((y1 - y0) / 2), fill=QR, outline=OQ, width=z(3))
        cy = (y0 + y1) / 2
        r = (y1 - y0) * .34
        d.polygon(_yulduz_shakl(x0 + 18 + r, cy, r, r * .45, 5), fill=MQ_SARIQ)
        matn(d, (x0 + 36 + 2 * r + x1) / 2, cy + 1, f"{st['ball']} / {st['jami']}", L["shrift"], OQ)
        if kanal_bor():
            cx, cy = L["kanal"]
            ko = L["kanal_ol"]
            sn, su = ko * .6, ko * .5
            nom, user = KANAL["nomi"][:28], KANAL["user"][:28]
            w = ko + 14 + (d.textlength(nom, font=F(sn)) / R.K if nom else 0) + \
                (12 + d.textlength(user, font=F(su)) / R.K if user else 0)
            h = ko / 2 + 6
            d.rounded_rectangle([z(cx - w / 2 - 14), z(cy - h), z(cx + w / 2 + 14), z(cy + h)], radius=z(h),
                                fill=QR)
            kanal_qatori(img, cx, cy, ko, OQ, (203, 213, 225), sn, su)

    def _maxluq_chiz(s, img, d, m):
        L, M = s.L, s.m
        sc = M["sc"]
        lane = m["lane"]
        fy = s.oyoq(lane)
        x = m["x"]
        if m.get("oq"):
            sp = M["oq"]
        elif m.get("holat") == "qorq":
            sp = M["qorq"]
        else:
            sp = M["yur"][int(m.get("faza", 0) * 8) % 8]
        ax, ay = M["anc"]
        ol_ = m.get("olcham", 1.0)
        if ol_ <= .02:
            return
        if ol_ < 1:
            sp = sp.resize((max(1, int(sp.width * ol_)), max(1, int(sp.height * ol_))), Image.BILINEAR)
            ax, ay = ax * ol_, ay * ol_
        img.paste(sp, (z(x) - round(ax), z(fy) - round(ay)), sp)
        if ol_ < 1:
            return
        # misol taxtachasi: Long — oldida (chapda), Shorts — boshidan yuqorida
        boss = M["p"]["boss"]
        s1 = f"{m['matn']} = "
        s2 = str(m["javob"]) if m.get("javob") is not None else "?"
        ol = sigdir(d, s1 + s2, L["font"] * (1.12 if boss else 1), L["board_max"] - 40)
        w1 = d.textlength(s1, font=F(ol)) / R.K
        w2 = d.textlength(s2, font=F(ol)) / R.K
        bw, bh = w1 + w2 + ol * 1.0, ol * 1.6
        tr = 28 if not R.shorts else 30
        rang = M["p"]["rang"]
        if L["taxta"] == "old":
            bx1 = x - 58 * sc
            bx0 = max(L["def_x"] + 90, bx1 - bw)
            bx1 = bx0 + bw
            bcy = max(fy - 112 * sc, 60 + bh / 2)
            by0, by1 = bcy - bh / 2, bcy + bh / 2
            tx = bx1 - 24
            qy = fy - 70 * sc
            d.line([(z(x - 46 * sc), z(fy - 82 * sc)), (z(tx), z(qy))], fill=QR, width=z(13 * sc + 4))
            d.line([(z(x - 46 * sc), z(fy - 82 * sc)), (z(tx), z(qy))], fill=rang, width=z(13 * sc))
            qollar = [qy]
            halqa_x = bx0 - tr - 10
        else:
            tx = x - 30 * sc
            bcx = min(max(tx, bw / 2 + 10), R.LW - bw / 2 - 2 * tr - 26)
            by1 = fy - (182 - M["p"]["top"]) * sc
            by0 = by1 - bh
            bx0, bx1 = bcx - bw / 2, bcx + bw / 2
            qy = fy - 60 * sc
            qollar = [qy - 4, qy - 26 * sc]
            halqa_x = bx1 + tr + 10
        bcx = (bx0 + bx1) / 2
        d.line([(z(tx), z(by1 - 4)), (z(tx), z(qy))], fill=QR, width=z(9 * sc + 3))
        d.line([(z(tx), z(by1 - 4)), (z(tx), z(qy))], fill=(180, 120, 60), width=z(9 * sc))
        d.rounded_rectangle([z(bx0 + 4), z(by0 + 6), z(bx1 + 4), z(by1 + 6)], radius=z(14), fill=(0, 0, 0))
        d.rounded_rectangle([z(bx0), z(by0), z(bx1), z(by1)], radius=z(14), fill=(255, 248, 232),
                            outline=(120, 72, 20), width=z(4))
        cy = (by0 + by1) / 2 + 1
        tx0 = bcx - (w1 + w2) / 2
        matn(d, tx0, cy, s1, ol, MATN, anchor="lm")
        if m.get("javob") is not None:
            pop = m.get("pop", 1.0)
            k = 1 + .35 * math.sin(math.pi * min(1, pop))
            matn(d, tx0 + w1 + w2 / 2, cy, s2, ol * k, YASHIL)
        else:
            matn(d, tx0 + w1 + w2 / 2, cy, s2, ol, (225, 29, 72))
        for hy in qollar:
            r = 10 * sc
            d.ellipse([z(tx - r), z(hy - r), z(tx + r), z(hy + r)], fill=rang, outline=QR, width=z(2.5))
        if m.get("hp") is not None:
            hx0, hx1 = bx0 + 8, bx1 - 8
            d.rounded_rectangle([z(hx0), z(by0 - 24), z(hx1), z(by0 - 8)], radius=z(8), fill=QR)
            if m["hp"] > 0:
                d.rounded_rectangle([z(hx0 + 3), z(by0 - 21), z(hx0 + 3 + (hx1 - hx0 - 6) * m["hp"]), z(by0 - 11)],
                                    radius=z(5), fill=(239, 68, 68))
        if m.get("qolgan") is not None:
            ulush = m["qolgan"] / m["taymer"]
            rr_ = YASHIL if ulush > .5 else SARIQ if ulush > .25 else QIZIL
            cx = halqa_x
            d.ellipse([z(cx - tr), z(cy - tr), z(cx + tr), z(cy + tr)], fill=OQ, outline=QR, width=z(3))
            d.arc([z(cx - tr + 5), z(cy - tr + 5), z(cx + tr - 5), z(cy + tr - 5)], -90, -90 + 360 * ulush,
                  fill=rr_, width=z(6))
            matn(d, cx, cy + 1, str(max(1, math.ceil(m["qolgan"] - 1e-9))), tr * 1.05, MATN)

    def _effekt(s, img, d, e):
        tur, age = e[0], e[-1]
        sc = s.L["sc_a"]
        if tur == "chaqnash":
            _, x, y, _ = e
            r = (10 + 26 * age / .1) * sc
            d.polygon(_yulduz_shakl(x, y, r, r * .45, 8), fill=(255, 230, 80))
            d.ellipse([z(x - r * .35), z(y - r * .35), z(x + r * .35), z(y + r * .35)], fill=OQ)
        elif tur == "zarba":
            _, x, y, _ = e
            f = min(1, age / .25)
            for k in range(8):
                a = k * math.pi / 4 + .3
                dd = (12 + 60 * f) * sc
                r = 10 * (1 - f) * sc + 1
                d.polygon(_yulduz_shakl(x + dd * math.cos(a), y + dd * math.sin(a), r, r * .4, 4),
                          fill=(255, 255, 255) if k % 2 else (253, 224, 71))
        elif tur == "puf":
            _, x, y, kat, _ = e
            f = min(1, age / .6)
            k_ = s.m["sc"] / s.L["sc_m"] if s.m else 1
            kat *= k_
            for k in range(7):
                a = k * 2 * math.pi / 7
                dd = 34 * f * kat * sc
                r = 34 * kat * sc * math.sin(math.pi * min(1, f * 1.25)) * (.8 + .2 * (k % 2))
                if r > 1:
                    cx, cy = x + dd * math.cos(a), y + dd * math.sin(a) * .8
                    d.ellipse([z(cx - r), z(cy - r), z(cx + r), z(cy + r)], fill=(255, 255, 255),
                              outline=(203, 213, 225), width=z(2))
            for k in range(10):
                a = k * 2 * math.pi / 10 + .2
                dd = (40 + 130 * f) * kat * sc
                r = 13 * (1 - f) * kat * sc
                if r > 1:
                    rang = [(253, 224, 71), (244, 114, 182), (96, 165, 250), (74, 222, 128)][k % 4]
                    d.polygon(_yulduz_shakl(x + dd * math.cos(a), y + dd * math.sin(a), r, r * .45, 5), fill=rang)
        elif tur == "ball":
            _, x, y, _ = e
            f = min(1, age / .9)
            ol = 46 * (1 - max(0, (f - .75) / .25))
            if ol > 6:
                _qavariq_matn(d, x, y - 80 * f, "+1", ol, rang=MQ_SARIQ, chuqur=4)
        elif tur == "pufak":
            _, lane, s_, _ = e
            f = sakrash(min(1, age / .3))
            if f <= .05:
                return
            ol = (40 if not R.shorts else 48) * f
            w = d.textlength(s_, font=F(ol)) / R.K + ol * .9
            h = ol * 1.45
            cx = s.L["def_x"] + 70 * sc + w / 2
            cy = max(h / 2 + 62, s.oyoq(lane) - 130 * sc)
            d.polygon([(z(cx - w / 2 + 12), z(cy + h / 2 - 4)), (z(cx - w / 2 + 4), z(cy + h / 2 + 16)),
                       (z(cx - w / 2 + 30), z(cy + h / 2 - 4))], fill=OQ, outline=QR, width=z(3))
            d.rounded_rectangle([z(cx - w / 2), z(cy - h / 2), z(cx + w / 2), z(cy + h / 2)], radius=z(h / 2),
                                fill=OQ, outline=QR, width=z(3))
            d.line([(z(cx - w / 2 + 13), z(cy + h / 2 - 2)), (z(cx - w / 2 + 28), z(cy + h / 2 - 2))], fill=OQ,
                   width=z(4))
            matn(d, cx, cy + 1, s_, ol, YASHIL)

    # --- ustki qatlamlar (kirish, daraja, boss, g'alaba)
    def _parda(s, img, a):
        return Image.blend(img, Image.new("RGB", img.size, (12, 10, 40)), max(0.0, min(1.0, a)))


def _konvert(t, kir=.12, chiq=.15):
    """0..1 vaqt bo'yicha paydo bo'lish/yo'qolish kuchi."""
    return max(0.0, min(1.0, t / kir, (1 - t) / chiq))


def _h_kirish(S, img, t, son_daraja, son_misol, seriya, qism):
    T, cx, cy = S.T, R.LW / 2, R.LH / 2
    img = S._parda(img, .62 * _konvert(t, .08, .1))
    d = ImageDraw.Draw(img)
    if t > .9:
        return img
    s = sakrash(min(1, (t - .05) / .2))
    if s > .05:
        ol = sigdir(d, T["sarlavha"], (104 if not R.shorts else 92), R.LW - 70) * s
        _qavariq_matn(d, cx, cy - 70, T["sarlavha"], ol, rang=MQ_SARIQ, chuqur=8)
    if t > .18:
        s2 = sakrash(min(1, (t - .18) / .18))
        r = 46 * s2
        bx, by = cx, cy - (200 if not R.shorts else 230)
        if r > 4:
            d.ellipse([z(bx - r + 4), z(by - r + 6), z(bx + r + 4), z(by + r + 6)], fill=QR)
            d.ellipse([z(bx - r), z(by - r), z(bx + r), z(by + r)], fill=(239, 38, 60), outline=QR, width=z(4))
            matn(d, bx, by + 1, f"#{seriya}", r * .8, OQ)
        if qism:
            matn(d, cx, cy + 205, T["qism"].format(k=qism), 34, MQ_SARIQ, stroke_width=z(3), stroke_fill=QR)
    if t > .28:
        _izoh_pill(d, cx, cy + 40, son_daraja, T["izoh"].format(n=son_misol), 40 if not R.shorts else 38)
    if t > .4:
        ol = sigdir(d, T["kirish"], 34, R.LW - 60)
        matn(d, cx, cy + 125, T["kirish"], ol, OQ, stroke_width=z(3), stroke_fill=QR)
    return img


def _h_daraja(S, img, t, L_, son=5):
    T, cx, cy = S.T, R.LW / 2, R.LH / 2
    img = S._parda(img, .5 * _konvert(t, .1, .18))
    d = ImageDraw.Draw(img)
    if t > .85:
        return img
    s = sakrash(min(1, t / .2))
    if s > .05:
        _qavariq_matn(d, cx, cy - 30, T["daraja"].format(n=L_), (110 if not R.shorts else 100) * s,
                      rang=MQ_SARIQ, chuqur=9)
    if t > .15:
        sb = T["darajalar"][min(4, L_ - 1)]
        matn(d, cx, cy + 70, sb, sigdir(d, sb, 40, R.LW - 60), OQ, stroke_width=z(3), stroke_fill=QR)
        for k in range(son):
            x = cx + (k - (son - 1) / 2) * 52
            y = cy + 140
            d.polygon(_yulduz_shakl(x, y, 20, 9, 5), fill=MQ_SARIQ if k < L_ else (100, 100, 130), outline=QR,
                      width=z(2))
    return img


def _h_boss(S, img, t):
    T, cx, cy = S.T, R.LW / 2, R.LH / 2
    a = (.3 + .12 * math.sin(t * 30)) * _konvert(t, .1, .2)
    img = Image.blend(img, Image.new("RGB", img.size, (150, 0, 20)), max(0, a))
    d = ImageDraw.Draw(img)
    s = sakrash(min(1, t / .25))
    if s > .05 and t < .85:
        sx = 7 * math.sin(t * 55)
        _qavariq_matn(d, cx + sx, cy - 20, T["boss"], 130 * s, rang=(255, 70, 70), chuqur=9)
        matn(d, cx, cy + 90, T["boss2"], sigdir(d, T["boss2"], 38, R.LW - 60), OQ, stroke_width=z(3), stroke_fill=QR)
    return img


def _h_oxiri(S, img, t, ball, jami):
    T, cx, cy = S.T, R.LW / 2, R.LH / 2
    img = S._parda(img, .62 * min(1, t / .08))
    d = ImageDraw.Draw(img)
    s = sakrash(min(1, t / .15))
    _qavariq_matn(d, cx, cy - 60, T["galaba"], (120 if not R.shorts else 104) * max(.05, s), rang=MQ_SARIQ, chuqur=9)
    for k in range(3):
        sk = sakrash(min(1, max(0, (t - .12 - k * .07) / .12)))
        if sk > .05:
            x, y = cx + (k - 1) * 110, cy - 200 + (12 if k != 1 else 0)
            r = (42 if k != 1 else 54) * sk
            d.polygon(_yulduz_shakl(x + 4, y + 6, r, r * .48, 5), fill=QR)
            d.polygon(_yulduz_shakl(x, y, r, r * .48, 5), fill=MQ_SARIQ, outline=QR, width=z(4))
    if t > .2:
        matn(d, cx, cy + 50, T["galaba2"], sigdir(d, T["galaba2"], 44, R.LW - 60), OQ, stroke_width=z(3),
             stroke_fill=QR)
        matn(d, cx, cy + 120, f"{ball} / {jami}", 44, MQ_SARIQ, stroke_width=z(3), stroke_fill=QR)
    if t > .3 and KANAL["user"]:
        o = T["obuna"].format(u=KANAL["user"])
        matn(d, cx, cy + 195, o, sigdir(d, o, 34, R.LW - 80), OQ, stroke_width=z(3), stroke_fill=QR)
    if kanal_bor() and t > .3 and R.shorts:
        bel = kanal_belgisi(z(100))
        img.paste(bel, (z(cx - 50), z(cy + 245 if R.shorts else cy - 330)), bel)
    return img


# ------------------------------------------------------------ ovozlar
def _h_ovozlar():
    o = {
        "qadam": _ton(.09, 95, .4, 35, 60),
        "qadam_boss": _aralash((0, _ton(.16, 70, .6, 22, 40)), (0, _shovqin_sweep(.1, 400, 120, .2))),
        "irillash": _ton(.55, 170, .28, 3.5, 95, garm=.6),
        "irillash_boss": _ton(.9, 120, .38, 2.5, 60, garm=.8),
        "signal": _aralash(*[(k * .26, _ton(.22, 880 if k % 2 == 0 else 660, .2, 6, garm=.3)) for k in range(4)]),
        "ding": _aralash((0, _ton(.5, 1047, .2, 5)), (.08, _ton(.5, 1319, .18, 5)), (.16, _ton(.6, 1568, .15, 5))),
        "zarba": _aralash((0, _ton(.12, 320, .45, 30, 120)), (0, _shovqin_sweep(.1, 2500, 600, .25))),
        "tushish": otish_ovozi("tushish"),
    }
    o["otish"] = {
        "shar": _ton(.22, 900, .3, 14, 300, garm=.3),
        "kamon": _shovqin_sweep(.2, 2600, 900, .3),
        "shuriken": _shovqin_sweep(.25, 1500, 4200, .25),
        "yulduz": _aralash((0, _ton(.3, 1568, .15, 8)), (.05, _ton(.3, 2093, .12, 8))),
        "lazer": _ton(.25, 1900, .26, 10, 500),
        "yadro": _aralash((0, _ton(.3, 110, .6, 12, 50)), (0, _shovqin_sweep(.22, 1600, 300, .3))),
    }
    return o


# ------------------------------------------------------------ video yozish
H_YURISH, H_YURISH_BOSS, H_BANNER, H_BOSS_OGOH = 1.7, 2.2, 2.4, 1.2


def _himoya_bitta(darajalar, chiqish, shorts, taymer, til, musiqa, progress, bosh, umumiy, belgi,
                  seriya=1, qism=None):
    rnd = random.Random()
    S = _HSahna(shorts, rnd.choice(HIMOYA_TEMALAR), til)
    L = S.L
    ff = ffmpeg_topish()
    tmp = tempfile.mkdtemp()
    v_yol, a_yol = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    flags = 0x08000000 if os.name == "nt" else 0
    p = subprocess.Popen(
        [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{R.W}x{R.H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high",
         "-pix_fmt", "yuv420p", "-g", str(FPS * 2), v_yol],
        stdin=subprocess.PIPE, creationflags=flags)
    vaqt, voqealar = 0.0, []
    O = _h_ovozlar()
    tik = taymer_tik(rnd.choice(TAYMER_TURLARI))

    def yoz(img, n=1):
        nonlocal vaqt
        b_ = img.tobytes()
        for _ in range(n):
            _kadr_yoz(p, b_)
        vaqt += n / FPS

    def ovoz(sig, kech=0.0):
        voqealar.append((vaqt + kech, sig))

    jami = sum(len(ms) for _, ms in darajalar)
    st = dict(daraja=darajalar[0][0], ball=0, jami=jami, dy=[0.0] * 5, tepki=[0.0] * 5, m=None, oqlar=[], eff=[])

    def kadr_(qatlam=None):
        img = S.chiz(st, vaqt)
        return qatlam(img) if qatlam else img

    try:
        # --- kirish
        S.saf(rnd)
        ovoz(galaba_ovozi(rnd.randint(0, 4)), .15)
        n = int(3.6 * FPS)
        for k in range(n):
            yoz(kadr_(lambda im: _h_kirish(S, im, k / n, len(darajalar), jami, seriya, qism)))
        sanoq = 0
        oldingi_lane, eski_p = None, None
        for di, (L_, ms) in enumerate(darajalar):
            st["daraja"] = L_
            # --- daraja bannerchasi (+ yangi askarlar tepadan tushadi)
            yangi = di > 0
            if yangi:
                S.saf(rnd)
                ovoz(O["tushish"], .05)
            ovoz(galaba_ovozi(rnd.randint(0, 4), rnd.uniform(.95, 1.08)), .35)
            n = int(H_BANNER * FPS)
            for k in range(n):
                tt = k / FPS
                for i in range(5):
                    st["dy"][i] = -(1 - sakrash((tt - .05 - i * .07) / .45)) * (S.oyoq(i) + 160) if yangi else 0
                yoz(kadr_(lambda im: _h_daraja(S, im, k / n, L_)))
            st["dy"] = [0.0] * 5
            for j, (mt, javob) in enumerate(ms):
                if progress:
                    progress(bosh + sanoq, umumiy, f"{belgi}{S.T['daraja'].format(n=L_)}: {mt} = {javob}")
                sanoq += 1
                boss = j == len(ms) - 1
                lane = 2 if boss else rnd.choice([i for i in range(5) if i != oldingi_lane])
                oldingi_lane = lane
                pm = maxluq_turi(rnd, boss, eski_p)
                eski_p = pm
                S.maxluq(pm)
                sc = S.m["sc"]
                m = dict(lane=lane, matn=mt, javob=None, x=L["m_start"] + (60 if boss else 0), faza=0)
                st["m"] = None
                if boss:
                    ovoz(O["signal"])
                    n = int(H_BOSS_OGOH * FPS)
                    for k in range(n):
                        yoz(kadr_(lambda im: _h_boss(S, im, k / n)))
                st["m"] = m
                # --- maxluq kirib keladi
                dur = H_YURISH_BOSS if boss else H_YURISH
                ovoz(O["irillash_boss" if boss else "irillash"], .1)
                x0, x1 = m["x"], L["m_stop"] + (30 if boss else 0)
                qadam = O["qadam_boss" if boss else "qadam"]
                n = int(dur * FPS)
                for k in range(n):
                    tt = k / FPS
                    if k % int(.38 * FPS) == 0:
                        ovoz(qadam)
                    m["x"] = x0 + (x1 - x0) * yumshoq(k / n)
                    m["faza"] = tt * (1.4 if boss else 1.8)
                    yoz(kadr_())
                # --- o'ylash vaqti: maxluq sekin yaqinlashadi, taymer
                x2 = L["m_creep"] + (30 if boss else 0)
                n = int(taymer * FPS)
                f0 = m["faza"]
                for k in range(n):
                    if k % FPS == 0:
                        ovoz(tik)
                    m["x"] = x1 + (x2 - x1) * k / n
                    m["faza"] = f0 + k / FPS * .9
                    m["qolgan"], m["taymer"] = taymer - k / FPS, taymer
                    yoz(kadr_())
                m["qolgan"] = None
                # --- javob: askar o'q uzadi
                m["javob"], m["holat"] = javob, "qorq"
                ovoz(O["ding"])
                zarbalar = (3 + (L_ >= 4)) if boss else 2
                mx0, my0 = S.muzzle(lane)
                nx, ny = S.maxluq_nishon(m["x"], lane)
                uchish = max(.12, (nx - mx0) / L["uchish"])
                ft = [.45 + i * .3 for i in range(zarbalar)]
                ht = [f + uchish for f in ft]
                tur = S.askar[lane]["tur"]
                for f in ft:
                    ovoz(O["otish"][ASKAR_OQI[tur]], f)
                for h in ht[:-1]:
                    ovoz(O["zarba"], h)
                ovoz(otish_ovozi("pop", rnd.uniform(.9, 1.1)), ht[-1])
                ovoz(otish_ovozi("uchqun", rnd.uniform(.95, 1.1)), ht[-1] + .08)
                if boss:
                    m["hp"] = 1.0
                jami_t = ht[-1] + .65 + .4
                n = int(jami_t * FPS)
                ball_qoshildi = False
                for k in range(n):
                    t = k / FPS
                    m["pop"] = t / .35
                    m["oq"] = any(0 <= t - h < .09 for h in ht)
                    urildi = sum(1 for h in ht if t >= h)
                    if boss:
                        m["hp"] = 1 - urildi / zarbalar
                    st["oqlar"] = []
                    for f, h in zip(ft, ht):
                        if f <= t < h:
                            q = (t - f) / (h - f)
                            o = dict(lane=lane, x=mx0 + (nx - mx0) * q, y=my0 + (ny - my0) * q)
                            if ASKAR_OQI[tur] in ("shuriken", "yulduz"):
                                o["aylan"] = (t * 900) % 360
                            st["oqlar"].append(o)
                    otgan = [f for f in ft if f <= t]
                    st["tepki"][lane] = max(0.0, 1 - (t - otgan[-1]) / .15) if otgan else 0.0
                    eff = []
                    if t < 1.3:
                        eff.append(("pufak", lane, str(javob), t))
                    for f in otgan:
                        if t - f < .1:
                            eff.append(("chaqnash", mx0, my0, t - f))
                    for h in ht[:-1]:
                        if 0 <= t - h < .25:
                            eff.append(("zarba", nx, ny, t - h))
                    if t >= ht[-1]:
                        m["olcham"] = 1 - yumshoq((t - ht[-1]) / .3)
                        if t - ht[-1] < .6:
                            eff.append(("puf", nx + 30 * sc, ny, 1.5, t - ht[-1]))
                        if t - ht[-1] < .9:
                            eff.append(("ball", nx + 30 * sc, ny - 40 * sc, t - ht[-1]))
                        if not ball_qoshildi:
                            st["ball"] += 1
                            ball_qoshildi = True
                    st["eff"] = eff
                    yoz(kadr_())
                st.update(m=None, oqlar=[], eff=[], tepki=[0.0] * 5)
        # --- g'alaba
        ovoz(galaba_ovozi(0), .1)
        ovoz(otish_ovozi("uchqun"), .3)
        n = int(4.0 * FPS)
        for k in range(n):
            yoz(kadr_(lambda im: _h_oxiri(S, im, k / n, st["ball"], jami)))
        p.stdin.close(); p.wait()
        if p.returncode:
            raise RuntimeError("Video kodlashda xato (ffmpeg).")
        if progress:
            progress(bosh + sanoq, umumiy, f"{belgi}ovoz va musiqa qo'shilmoqda...")
        ovoz_yoz(a_yol, voqealar, vaqt, musiqa, "jang")
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", v_yol, "-i", a_yol,
                        "-c:v", "copy", "-af", ovoz_filtri(a_yol), "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
                        "-movflags", "+faststart", "-shortest", chiqish],
                       check=True, creationflags=flags)
    finally:
        if p.poll() is None:
            p.kill()
        shutil.rmtree(tmp, ignore_errors=True)
    return vaqt


def _himoya_davom(darajalar, taymer):
    return sum(H_BANNER + sum(H_YURISH + taymer + 2.0 for _ in ms) + H_BOSS_OGOH + 1.2 for _, ms in darajalar)


def _himoya_bolish(darajalar, taymer):
    """Shorts 3 daqiqadan oshmasligi uchun darajalarni qismlarga bo'ladi (daraja bo'linmaydi)."""
    chegara = SHORTS_MAX - 9
    for k in range(1, len(darajalar) + 1):
        hajm = math.ceil(len(darajalar) / k)
        qismlar_ = [darajalar[i:i + hajm] for i in range(0, len(darajalar), hajm)]
        if all(_himoya_davom(q, taymer) <= chegara for q in qismlar_):
            return qismlar_
    return [[d] for d in darajalar]


# ------------------------------------------------------------ muqova va YouTube matni
def himoya_muqova(darajalar, til, shorts, yol, seriya=1):
    """Raqamlar jangi muqovasi: pushti ramka, ko'k nurlar, sariq 3D sarlavha, jang sahnasi."""
    rejim(shorts, K=2.0 if not shorts else 3.0)
    T = HTIL[til]
    rnd = random.Random()
    misollar = [x for _, ms in darajalar for x in ms]
    namuna = _namuna_misol(misollar)
    img = Image.new("RGB", (R.W, R.H), MQ_PUSHTI)
    ram = 16 if not shorts else 20
    fon = Image.new("RGB", (R.W, R.H))
    _quyosh_nurlari(fon, R.LW / 2, R.LH * (.55 if not shorts else .5), 32, (0, 92, 215), (20, 135, 255))
    niqob = Image.new("L", img.size, 0)
    ImageDraw.Draw(niqob).rounded_rectangle([z(ram), z(ram), z(R.LW - ram), z(R.LH - ram)], radius=z(34), fill=255)
    img.paste(fon, (0, 0), niqob)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([z(ram), z(ram), z(R.LW - ram), z(R.LH - ram)], radius=z(34), outline=MQ_QORA, width=z(5))
    tema = rnd.choice([t for t in HIMOYA_TEMALAR if t["nom"] != "tun"])
    if not shorts:
        _sariq_sarlavha(d, 640, 80, T["sarlavha"], 100, 1000)
        _izoh_pill(d, 640, 172, len(darajalar), T["izoh"].format(n=len(misollar)), 46)
        _savol_belgi(img, 85, 170, 100, 12)
        _savol_belgi(img, 1195, 170, 100, -12)
        kx0, ky0, kx1, ky1 = 46, 232, 1234, 686
        bo = 3
    else:
        _sariq_sarlavha(d, 360, 120, T["sarlavha"], 100, 640)
        _izoh_pill(d, 360, 250, len(darajalar), T["izoh"].format(n=len(misollar)), 46)
        kx0, ky0, kx1, ky1 = 50, 330, 670, 1210
        bo = 4
    d = ImageDraw.Draw(img)
    # sahna kartasi: maydon qatorlari
    sahna = Image.new("RGB", (z(kx1 - kx0), z(ky1 - ky0)))
    sd = ImageDraw.Draw(sahna)
    for i in range(bo):
        sd.rectangle([0, z((ky1 - ky0) * i / bo), sahna.width, z((ky1 - ky0) * (i + 1) / bo)],
                     fill=tema["yo1"] if i % 2 == 0 else tema["yo2"])
    m_ = Image.new("L", sahna.size, 0)
    ImageDraw.Draw(m_).rounded_rectangle([0, 0, sahna.width - 1, sahna.height - 1], radius=z(30), fill=255)
    d.rounded_rectangle([z(kx0 + 6), z(ky0 + 9), z(kx1 + 6), z(ky1 + 9)], radius=z(30), fill=MQ_QORA)
    img.paste(sahna, (z(kx0), z(ky0)), m_)
    d.rounded_rectangle([z(kx0), z(ky0), z(kx1), z(ky1)], radius=z(30), outline=MQ_QORA, width=z(5))
    # qahramonlar
    tur = rnd.choice(ASKAR_TURLARI)
    rang = rnd.choice(ASKAR_RANGLARI)
    p_orqa, p_old = maxluq_turi(rnd), None
    p_old = maxluq_turi(rnd, eski=p_orqa)
    if not shorts:
        ax, ay, asc = 240, 640, 2.3
        mx, my, msc = 960, 655, 1.75
        ox, oy, osc = 1150, 470, .95
        font, bmax = 74, 560
    else:
        ax, ay, asc = 190, 1180, 2.0
        mx, my, msc = 470, 960, 2.0
        ox, oy, osc = 590, 1170, .95
        font, bmax = 84, 600
    orqa = maxluq_sprayt(p_orqa, R.K * osc, .25)
    img.paste(orqa, (z(ox) - round(70 * R.K * osc), z(oy) - round(180 * R.K * osc)), orqa)
    a_img, anc, muz = askar_sprayt(tur, rang, R.K * asc, rnd.random())
    img.paste(a_img, (z(ax) - round(anc[0]), z(ay) - round(anc[1])), a_img)
    mon = maxluq_sprayt(p_old, R.K * msc, .1)
    img.paste(mon, (z(mx) - round(70 * R.K * msc), z(my) - round(180 * R.K * msc)), mon)
    d = ImageDraw.Draw(img)
    # o'q uchmoqda
    mzx, mzy = ax + muz[0] / R.K, ay + muz[1] / R.K
    nx, ny = mx - 36 * msc, my - 64 * msc
    q = .55
    px, py = mzx + (nx - mzx) * q, mzy + (ny - mzy) * q
    burchak = -math.degrees(math.atan2(ny - mzy, nx - mzx))
    for k in range(1, 4):
        tx, ty = px - (nx - mzx) * .07 * k, py - (ny - mzy) * .07 * k
        d.line([(z(tx - 18), z(ty)), (z(tx + 10), z(ty))], fill=OQ, width=z(5 - k))
    o_img = oq_sprayt(ASKAR_OQI[tur], rang, R.K * asc * 1.1).rotate(burchak, resample=Image.BICUBIC, expand=True)
    img.paste(o_img, (z(px) - o_img.width // 2, z(py) - o_img.height // 2), o_img)
    d.polygon(_yulduz_shakl(mzx + 6, mzy, 22 * asc / 2, 10 * asc / 2, 8), fill=(255, 230, 80))
    # misol taxtachasi
    s1, s2 = f"{namuna} = ", "?"
    ol = sigdir(d, s1 + s2, font, bmax - 50)
    w1, w2 = d.textlength(s1, font=F(ol)) / R.K, d.textlength(s2, font=F(ol)) / R.K
    bw, bh = w1 + w2 + ol * .9, ol * 1.55
    tx = mx - 30 * msc
    bcx = min(max(tx, kx0 + bw / 2 + 14), kx1 - bw / 2 - 14)
    by1 = my - (182 - p_old["top"]) * msc
    by0 = max(ky0 + 14, by1 - bh)
    by1 = by0 + bh
    d.line([(z(tx), z(by1 - 4)), (z(tx), z(my - 60 * msc))], fill=QR, width=z(9 * msc + 4))
    d.line([(z(tx), z(by1 - 4)), (z(tx), z(my - 60 * msc))], fill=(180, 120, 60), width=z(9 * msc))
    for hy in (my - 64 * msc, my - 86 * msc):
        r = 9 * msc
        d.ellipse([z(tx - r), z(hy - r), z(tx + r), z(hy + r)], fill=p_old["rang"], outline=QR, width=z(3))
    d.rounded_rectangle([z(bcx - bw / 2 + 6), z(by0 + 8), z(bcx + bw / 2 + 6), z(by1 + 8)], radius=z(18), fill=QR)
    d.rounded_rectangle([z(bcx - bw / 2), z(by0), z(bcx + bw / 2), z(by1)], radius=z(18), fill=(255, 248, 232),
                        outline=QR, width=z(5))
    x0_ = bcx - (w1 + w2) / 2
    _qavariq_matn(d, x0_ + w1 / 2, (by0 + by1) / 2, s1.strip(), ol, rang=(30, 110, 230), chuqur=5)
    _qavariq_matn(d, x0_ + w1 + w2 / 2, (by0 + by1) / 2, s2, ol * 1.1, rang=(240, 30, 60), chuqur=5)
    # seriya raqami
    sx, sy = (kx1 - 40, ky0 + 2) if not shorts else (kx1 - 44, ky0 + 4)
    r = 52 if not shorts else 58
    d.ellipse([z(sx - r + 5), z(sy - r + 7), z(sx + r + 5), z(sy + r + 7)], fill=QR)
    d.ellipse([z(sx - r), z(sy - r), z(sx + r), z(sy + r)], fill=(239, 38, 60), outline=QR, width=z(5))
    _qavariq_matn(d, sx, sy, f"#{seriya}", sigdir(d, f"#{seriya}", r * .95, r * 1.6), rang=OQ, chuqur=4)
    img = img.resize((1280, 720) if not shorts else (1080, 1920), Image.LANCZOS)
    img.save(yol, quality=93)
    return yol


def himoya_youtube(darajalar, til, shorts, taymer, seriya=1, qism=None, qs=1):
    ms = [x for _, m in darajalar for x in m]
    n = len(ms)
    dl = [L_ for L_, _ in darajalar]
    mv = mavzu(ms, til)
    kanal, user = KANAL["nomi"], KANAL["user"]
    bor = [a for a in ["+", "−", "×", ":"] if any(a in qismlar(m)[1] for m, _ in ms)]
    if til == "uz":
        dar = f"{dl[0]}–{dl[-1]}-daraja" if len(dl) > 1 else f"{dl[0]}-daraja"
        q = f" ({qism}-qism)" if qism and qs > 1 else ""
        if shorts:
            nomi = f"Raqamlar jangi #{seriya}{q} ⚔️ Misolni yech — maxluqni yeng! 🧠 #shorts"
        else:
            nomi = f"RAQAMLAR JANGI #{seriya} ⚔️ {len(dl)} daraja, {n} ta misol | Bolalar uchun matematika o'yini 🧠"
        tavsif = (
            f"⚔️ Raqamlar jangi #{seriya}{q}! Bog'ga misol ko'targan maxluqlar bostirib kelmoqda!\n"
            f"Har bir misolni {taymer:g} soniyada yech — askar to'g'ri javob bilan o'q uzadi va maxluqni yengadi.\n\n"
            f"🎮 Videoda: {dar}, {n} ta misol ({mv}). Har darajaning oxirida — BOSS!\n"
            "📈 Misollar osondan qiyinga: har bir daraja avvalgisidan qiyinroq.\n"
            "🧠 Foydasi: aqliy hisob, diqqat va tez fikrlash rivojlanadi.\n"
            "👨‍👩‍👧 Bola bilan birga o'ynang: javobni ovoz chiqarib ayting!\n\n"
            + (f"📺 {kanal}" + (f" — obuna bo'ling: {user}" if user else "") + "\n" if kanal or user else "")
            + "👍 Video yoqqan bo'lsa, layk bosing va do'stlaringizga ulashing!\n\n")
        hesh = (["#shorts"] if shorts else []) + ["#raqamlarjangi", "#matematika", "#bolalaruchun", "#aqliyhisob",
                                                  "#matematikaoyini", "#misollar", "#talim"]
        teglar = ["raqamlar jangi", "matematika o'yini", "bolalar uchun matematika", "aqliy hisob", "misollar",
                  "matematika", "bolalar uchun o'yin", "1-sinf matematika", "2-sinf matematika",
                  "o'zbekcha darslar"] + [AMAL_NOMI["uz"][a] for a in bor]
    else:
        dar = f"levels {dl[0]}–{dl[-1]}" if len(dl) > 1 else f"level {dl[0]}"
        q = f" (Part {qism})" if qism and qs > 1 else ""
        if shorts:
            nomi = f"Number Battle #{seriya}{q} ⚔️ Solve it to beat the monster! 🧠 #shorts"
        else:
            nomi = f"NUMBER BATTLE #{seriya} ⚔️ {len(dl)} Levels, {n} Math Problems | Math Game for Kids 🧠"
        tavsif = (
            f"⚔️ Number Battle #{seriya}{q}! Monsters carrying math problems are marching into the garden!\n"
            f"Solve each problem in {taymer:g} seconds — the soldier fires the right answer and beats the monster.\n\n"
            f"🎮 In this video: {dar}, {n} problems ({mv}). A BOSS at the end of every level!\n"
            "📈 Easy to hard: every level is harder than the one before.\n"
            "🧠 Builds mental math, focus and quick thinking.\n"
            "👨‍👩‍👧 Play together: say the answer out loud!\n\n"
            + (f"📺 {kanal}" + (f" — subscribe: {user}" if user else "") + "\n" if kanal or user else "")
            + "👍 If you liked the video, give it a like and share it with friends!\n\n")
        hesh = (["#shorts"] if shorts else []) + ["#numberbattle", "#math", "#mathforkids", "#mentalmath",
                                                  "#mathgame", "#kidslearning"]
        teglar = ["number battle", "math game for kids", "math for kids", "mental math", "math quiz",
                  "kids math game", "1st grade math", "2nd grade math", "learning for kids"] + \
                 [AMAL_NOMI["en"][a] for a in bor]
    tavsif += " ".join(hesh)
    if len(nomi) > 100:
        nomi = nomi[:97] + "..."
    return {"nomi": nomi, "tavsif": tavsif, "teglar": ", ".join(teglar)}


def himoya_video_yarat(chiqish, har_daraja=4, taymer=5, til="uz", progress=None, kanal_nomi="", kanal_user="",
                       kanal_rasm="", musiqa=0.0, format="long", qiyinlik="orta", seriya=1):
    """Raqamjon himoyada: 5 daraja, har darajada har_daraja ta misol (oxirgisi BOSS)."""
    kanal_tayyorla(kanal_nomi, kanal_user, kanal_rasm)
    darajalar = himoya_misollari(har_daraja, qiyinlik)
    asos = os.path.splitext(chiqish)[0]
    ishlar = []
    if format in ("long", "ikkalasi"):
        ishlar.append((darajalar, asos + ".mp4", False, None, 1))
    if format in ("shorts", "ikkalasi"):
        bol = _himoya_bolish(darajalar, taymer)
        for k, b in enumerate(bol, 1):
            nom = asos + ("_shorts" if format == "ikkalasi" else "") + (f"_{k}" if len(bol) > 1 else "") + ".mp4"
            ishlar.append((b, nom, True, k, len(bol)))
    umumiy = sum(len(ms) for x in ishlar for _, ms in x[0])
    natija, bosh = [], 0
    for dar, yol, shorts, qism, qs in ishlar:
        belgi = ("Shorts" + (f" {qism}/{qs}" if qs > 1 else "") if shorts else "Long") + ":  "
        davom = _himoya_bitta(dar, yol, shorts, taymer, til, musiqa, progress, bosh, umumiy, belgi, seriya,
                              qism if qs > 1 else None)
        bosh += sum(len(ms) for _, ms in dar)
        muq = himoya_muqova(dar, til, shorts, os.path.splitext(yol)[0] + "_muqova.jpg", seriya)
        natija.append(dict(yol=yol, turi="shorts" if shorts else "long", qism=qism if qs > 1 else None,
                           davom=davom, muqova=muq,
                           youtube=himoya_youtube(dar, til, shorts, taymer, seriya, qism, qs)))
    with open(asos + "_youtube.txt", "w", encoding="utf-8") as f:
        for n in natija:
            f.write("=" * 70 + f"\nVIDEO:  {os.path.basename(n['yol'])}\nMUQOVA: {os.path.basename(n['muqova'])}\n"
                    + "=" * 70 + "\n\n")
            f.write("NOMI:\n" + n["youtube"]["nomi"] + "\n\nTAVSIF:\n" + n["youtube"]["tavsif"]
                    + "\n\nTEGLAR:\n" + n["youtube"]["teglar"] + "\n\n\n")
    if progress:
        progress(umumiy, umumiy, "Tayyor")
    return natija


# =================================================================== TINCHLAN BOLAJON
# 3.7: tinchlantiruvchi Shorts — suv voronkadan labirintga quyiladi, tabiiy oqib chuqurlarni to'ldiradi,
# pastdagi chiqishga yetganda quyilish to'xtaydi (chuqurlarda suv qoladi). 50 ta raqamlangan labirint,
# 15 ta tinch kuy (kodda sintez), obuna/layk bezaklari — hammasi kodda chiziladi, begona fayl yo'q.
_TB_W, _TB_H = 1080, 1920
_TB_FPS = FPS
_TB_SR = SAMPLE_RATE
TB_LABIRINT_SONI = 50
TB_UZUNLIK_MIN, TB_UZUNLIK_MAX = 30, 70
_TB_SUV_YUQORI, _TB_SUV_PAST = (98, 200, 244), (24, 128, 206)
_TB_SUV_CHETI = (178, 232, 255)
# 50 ta labirint urug'i: oldindan tanlangan — suv chiqishga labirintning ko'p qismini to'ldirgandan keyin yetadi
_TB_URUGLAR = [59008197, 16015987, 52024014, 19031834, 50039846, 47047756, 34055636, 14063495, 8071396, 39079408,
               22087276, 51095282, 54103210, 55111132, 1118889, 13126844, 39134841, 22142709, 42150688, 29158568,
               23166469, 7174340, 48182382, 14190199, 33198175, 55206160, 13213953, 8221857, 36229860, 5237686,
               24245662, 8253533, 37261539, 26269425, 41277389, 8285209, 40293224, 49301170, 40309062, 16316909,
               27324861, 14332741, 32340714, 35348642, 43356585, 47364516, 33372393, 45380348, 15388177, 26396129]
TB_BEZAK_ASL = {"obuna": True, "layk": True, "kanal": True}
TB_MATN = {
    "uz": dict(savol="Tinchlandingmi?", yana="Yana bir bor tomosha qil", labirint="Labirint",
               obuna="OBUNA BO'LING", obuna_ok="OBUNA BO'LINDI", layk="LAYK BOSING!",
               muqova1="SUV LABIRINT", muqova2="Tinchlan bolajon"),
    "en": dict(savol="Do you feel calmer?", yana="Watch it once more", labirint="Maze",
               obuna="SUBSCRIBE", obuna_ok="SUBSCRIBED", layk="HIT LIKE!",
               muqova1="WATER MAZE", muqova2="Relax with me"),
}


def _tk(v):
    return int(round(v * 1.5))


_TB_SHRIFT = {}


def _tb_shrift(olcham, serif=False):
    if not serif:
        return shrift(olcham)
    if olcham in _TB_SHRIFT:
        return _TB_SHRIFT[olcham]
    f = None
    for n in ("C:/Windows/Fonts/georgiab.ttf", "georgiab.ttf", "DejaVuSerif-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"):
        try:
            f = ImageFont.truetype(n, olcham)
            break
        except OSError:
            continue
    _TB_SHRIFT[olcham] = f or shrift(olcham)
    return _TB_SHRIFT[olcham]


# --- 15 ta tinchlantiruvchi kuy (3.8: qayta yaratildi — har biri o'z uslubida, bir-biriga o'xshamaydi)
# Hammasi shu yerda sintez qilinadi: begona musiqa yo'q. Har kuy ~40–48 soniyalik halqa (loop),
# keng "zal" aks-sadosi (reverb) bilan; barabansiz, sekin.
# (nomi, tavsif, uslub funksiyasi nomi)
TINCH_KUYLAR = [
    ("Osuda tun",          "musiqa qutisi allasi",     "quticha"),
    ("Sokin ko'l",         "sekin pianino",            "pianino"),
    ("Yomg'ir ostida",     "yomg'ir + mayin tomchi",   "yomgir"),
    ("Dengiz to'lqinlari", "to'lqin shovqini",         "dengiz"),
    ("Shamol qo'ng'iroqlari", "qo'ng'iroqchalar",      "qongiroq"),
    ("Kosmos",             "chuqur, uzun sado",        "kosmos"),
    ("O'rmon tongi",       "qushlar sayrashi",         "ormon"),
    ("Tog' fleytasi",      "fleyta ohangi",            "fleyta"),
    ("Arfa",               "arfa, oqib turgan",        "arfa"),
    ("Kechki gitara",      "mayin gitara",             "gitara"),
    ("Kuylovchi kosa",     "meditatsiya kosasi",       "kosa"),
    ("Iliq torlar",        "skripka torlari",          "torlar"),
    ("Beshik qo'shig'i",   "tebranuvchi alla",         "beshik"),
    ("Qor parchalari",     "yaltiroq qo'ng'iroqcha",   "qor"),
    ("Kalimba bog'i",      "kalimba, yengil",          "kalimba"),
]

_TK_N = 4096
# tembr: (garmonikalar [(karra, kuch)], hujum s, so'nish 1/s, yuqori garmonikalar tezroq so'nishi, vibrato, xor)
_TK_TEMBR = {
    "pad":      ([(1, 1), (2, .3), (3, .1), (4, .04)], 1.6, .10, .2, 0, .0025),
    "torlar":   ([(1, 1), (2, .5), (3, .32), (4, .22), (5, .14), (6, .09), (7, .05)], 1.3, .07, .3, .0025, .003),
    "quticha":  ([(1, 1), (2, .06), (4, .16), (5.9, .05)], .002, 1.5, 1.6, 0, 0),
    "celesta":  ([(1, 1), (2, .22), (3, .05), (4, .08)], .003, 1.1, 1.2, 0, 0),
    "kalimba":  ([(1, 1), (3, .10), (5.8, .04)], .003, 2.2, 1.5, 0, 0),
    "pianino":  ([(1, 1), (2, .40), (3, .16), (4, .08), (5, .04)], .006, .55, 1.0, 0, .0006),
    "qongiroq": ([(1, 1), (2.76, .35), (5.4, .15), (8.93, .05)], .002, .45, .8, 0, 0),
    "glok":     ([(1, 1), (2.76, .25), (5.4, .08)], .001, 1.0, 1.4, 0, 0),
    "marimba":  ([(1, 1), (4, .2), (9.9, .03)], .002, 3.0, 1.5, 0, 0),
    "kosa":     ([(1, 1), (2.71, .45), (5.13, .22), (8.3, .08)], .04, .18, .5, 0, .0018),
    "fleyta":   ([(1, 1), (2, .14), (3, .05), (4, .02)], .22, .12, 0, .005, 0),
    "bas":      ([(1, 1), (2, .18), (3, .04)], .06, .45, .6, 0, 0),
}
_TK_JADVAL = {}


def _tk_hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def _tk_jadval(garm, nyq_karra):
    """Bitta davr jadvali: (asosiy ton, yuqori garmonikalar) — juda yuqorilari tashlab yuboriladi."""
    k = (tuple(garm), nyq_karra)
    if k not in _TK_JADVAL:
        N = _TK_N
        ws = [(m, a) for m, a in garm if m < nyq_karra]
        jami = sum(a for _, a in ws) or 1
        A = [math.sin(2 * math.pi * i / N) * garm[0][1] / jami for i in range(N)]
        B = [sum(a * math.sin(2 * math.pi * m * i / N) for m, a in ws[1:]) / jami for i in range(N)]
        _TK_JADVAL[k] = (A, B)
    return _TK_JADVAL[k]


def _tk_nota(f, dav, tb, kuch, kesh):
    """Bitta nota (jadval-sintez — sof Python'da ham tez)."""
    k = (round(f, 2), round(dav, 3), tb, round(kuch, 4))
    if k in kesh:
        return kesh[k]
    garm, hujum, sond, yuq, vib, xor = _TK_TEMBR[tb]
    sr, N = SAMPLE_RATE, _TK_N
    n = max(1, int(dav * sr))
    nyq = sr / 2.3 / f
    # butun karrali garmonikalar bitta jadvalga; qo'ng'iroqsimonlar (butun emas) — har qism alohida
    if all(float(m).is_integer() for m, _ in garm):
        A, B = _tk_jadval(garm, nyq)
        qismlar = [(A, B, 1.0)]
    else:                                   # garmonik emas: har bir qismni alohida sinus qilib olamiz
        qismlar = None
    import itertools
    import operator
    eA = math.exp(-sond / sr)
    eB = math.exp(-sond * (1 + yuq) / sr)
    envA = list(itertools.accumulate(itertools.repeat(eA, n), operator.mul))
    envB = list(itertools.accumulate(itertools.repeat(eB, n), operator.mul))
    detun = [1.0] if not xor else [1 - xor, 1 + xor]
    out = [0.0] * n
    msk = N - 1
    for d in detun:
        if qismlar:
            A, B, _ = qismlar[0]
            inc = f * d * N / sr
            if vib:
                vw = 2 * math.pi * 4.8 / sr
                vd = vib * N * f / (2 * math.pi * 4.8)
                idx = [int(i * inc + vd * math.sin(vw * i)) & msk for i in range(n)]
            else:
                idx = [int(i * inc) & msk for i in range(n)]
            out = [o + A[j] * ea + B[j] * eb for o, j, ea, eb in zip(out, idx, envA, envB)]
        else:
            jami = sum(a for m, a in garm if m < nyq) or 1
            S = _tk_jadval([(1, 1)], 2)[0]
            for m, a in garm:
                if m >= nyq:
                    continue
                inc = f * m * d * N / sr
                env = envA if m == 1 else envB
                c = a / jami
                out = [o + c * S[int(i * inc) & msk] * e for o, i, e in zip(out, range(n), env)]
    h = max(1, int(hujum * sr))
    s = kuch / len(detun)
    rel = min(n // 3, max(200, int(min(hujum, 1.0) * sr)))
    for i in range(min(h, n)):
        out[i] *= i / h
    for i in range(rel):
        out[n - 1 - i] *= i / rel
    out = [v * s for v in out]
    kesh[k] = out
    return out


def _tk_tor(f, dav, kuch, yorqin, urug):
    """Chertiladigan tor (Karplus-Strong): arfa, gitara."""
    sr = SAMPLE_RATE
    n = int(dav * sr)
    rnd = random.Random(urug)
    D = sr / f - 0.5
    Di = int(D)
    fr = D - Di
    y = [0.0] * n
    shov = [rnd.uniform(-1, 1) for _ in range(Di + 2)]
    for _ in range(int(2 + (1 - yorqin) * 6)):          # boshlang'ich shovqinni yumshatish -> mayinroq ton
        shov = [(shov[i] + shov[i - 1]) * .5 for i in range(len(shov))]
    y[:Di + 2] = shov[:min(n, Di + 2)]
    g = .996 + .0035 * yorqin
    for i in range(Di + 2, n):
        y[i] = g * ((1 - fr) * (y[i - Di] + y[i - Di - 1]) * .5 + fr * (y[i - Di - 1] + y[i - Di - 2]) * .5)
    for i in range(min(300, n)):
        y[n - 1 - i] *= i / 300
    eng = max(1e-9, max(abs(v) for v in y[:Di * 4]))
    return [v * kuch / eng for v in y]


def _tk_shovqin(n, rnd):
    r = rnd.random
    return [r() * 2 - 1 for _ in range(n)]


def _tk_past(x, a, takror=True):
    """Bir qutbli past chastota filtri (halqa uchun ikki marta o'tadi — ulanish joyi silliq)."""
    y = x[-1] * 0
    if takror:
        for v in x[-4000:]:
            y += a * (v - y)
    out = [0.0] * len(x)
    for i, v in enumerate(x):
        y += a * (v - y)
        out[i] = y
    return out


def _tk_comb(x, D, g):
    y = list(x[:D])
    for s in range(D, len(x), D):
        y.extend([a + g * b for a, b in zip(x[s:s + D], y[s - D:s])])
    return y


def _tk_allpass(x, D, g):
    y = [-g * a for a in x[:D]]
    for s in range(D, len(x), D):
        y.extend([-g * a + b + g * c for a, b, c in zip(x[s:s + D], x[s - D:s], y[s - D:s])])
    return y


def _tk_aks(buf, nam=.35, uzun=.84, yorug=.25):
    """Keng zal aks-sadosi (halqa bo'ylab: oxiridagi sado boshiga ulanadi)."""
    L = len(buf)
    dum = min(L, int(SAMPLE_RATE * 5))
    x = _tk_past(buf[-dum:] + buf, yorug, False)
    w = [0.0] * len(x)
    for D in (1557, 1617, 1491, 1422, 1277, 1356):
        c = _tk_comb(x, int(D * SAMPLE_RATE / 44100), uzun)
        w = [a + b for a, b in zip(w, c)]
    for D in (556, 441, 341):
        w = _tk_allpass(w, int(D * SAMPLE_RATE / 44100), .5)
    w = w[dum:]
    k = nam / 6
    return [a * (1 - nam * .5) + b * k for a, b in zip(buf, w)]


# gamma pog'onalari
_TK_MAJ = [0, 2, 4, 5, 7, 9, 11]
_TK_MIN = [0, 2, 3, 5, 7, 8, 10]


def _tk_d(dar, gamma=_TK_MAJ):
    """1-asosli pog'ona (8 = keyingi oktava, 0/-1 = pastki)."""
    d = dar - 1
    return 12 * (d // 7) + gamma[d % 7]


def _tk_kuy_quticha(Q, rnd):
    """Musiqa qutisi allasi, 3/4."""
    ton, bpm = 65, 72
    z = 60 / bpm
    ohang = [(5, 2), (3, 1), (4, 2), (2, 1), (3, 1), (2, 1), (1, 1), (2, 3),
             (5, 2), (3, 1), (6, 2), (5, 1), (4, 1), (3, 1), (2, 1), (1, 3),
             (3, 2), (4, 1), (5, 2), (6, 1), (5, 1), (4, 1), (3, 1), (2, 3),
             (5, 2), (3, 1), (4, 2), (2, 1), (3, 1), (2, 1), (0, 1), (1, 3)]
    akk = [1, 5, 1, 5, 1, 4, 5, 1, 6, 4, 1, 5, 1, 5, 5, 1]
    L = Q.boshla(16 * 3 * z)
    t = 0
    for d, b in ohang:
        Q.nota(t, ton + 12 + _tk_d(d), z * 3.5, "quticha", .16)
        t += b * z
    for b, a in enumerate(akk):
        t0 = b * 3 * z
        r = _tk_d(a)
        Q.nota(t0, ton - 12 + r, z * 3, "quticha", .12)
        for k, dd in ((1, 2), (2, 4)):
            Q.nota(t0 + k * z, ton + _tk_d(a + dd) , z * 2, "quticha", .055)
        if b % 2 == 0:
            for dd in (0, 2, 4):
                Q.nota(t0, ton - 12 + _tk_d(a + dd), z * 6.2, "pad", .022)
    return L, .38


def _tk_kuy_pianino(Q, rnd):
    """Sekin pianino: maj7 akkordlar yoyilib chalinadi, ustida siyrak ohang."""
    ton, bpm = 62, 54
    z = 60 / bpm
    ak = {"I": (0, [4, 7, 11, 14]), "IV": (5, [9, 12, 16, 19]), "vi": (-3, [12, 16, 19, 21]),
          "iii": (4, [7, 11, 14, 16]), "ii": (2, [5, 9, 12, 14]), "V": (-5, [9, 12, 14, 17])}
    yur = ["I", "IV", "vi", "iii", "IV", "I", "ii", "V", "IV", "V"]
    tepa = [16, None, 19, 14, None, 16, 12, None, 14, 11]
    L = Q.boshla(len(yur) * 4 * z)
    for b, a in enumerate(yur):
        t0 = b * 4 * z
        bas, nt = ak[a]
        Q.nota(t0, ton - 24 + bas % 12, 6, "pianino", .09)
        Q.nota(t0, ton - 12 + bas % 12, 5, "pianino", .07)
        for k, (q, ix) in enumerate(((1, 0), (1.5, 1), (2, 2), (2.5, 3), (3.25, 1))):
            Q.nota(t0 + q * z, ton + nt[ix], 4.5, "pianino", .075 - .006 * k)
        if tepa[b] is not None:
            Q.nota(t0 + .02, ton + 12 + tepa[b], 5, "pianino", .085)
    return L, .42


def _tk_kuy_yomgir(Q, rnd):
    """Yomg'ir shovqini + mayin marimba tomchilari + minor pad."""
    ton, sek = 57, 48.0
    L = Q.boshla(sek)
    sr = SAMPLE_RATE
    sh = _tk_shovqin(L, rnd)
    p1 = _tk_past(sh, .3)
    p2 = _tk_past(sh, .08)
    for i in range(L):                                   # shitirlash: o'rta-yuqori chastotalar
        t = i / sr
        Q.buf[i] += (p1[i] - p2[i]) * (.08 + .02 * math.sin(2 * math.pi * t * 3 / sek))
    for _ in range(int(sek * 9)):                       # alohida tomchilar
        t0 = rnd.random() * sek
        Q.nota(t0, ton + 36 + rnd.choice([0, 3, 7, 10, 12]), .05, "marimba", .012)
    yur = [(0, [0, 3, 7]), (8, [8, 12, 15]), (3, [3, 7, 10]), (10, [10, 14, 17])]
    for k, (b, uch) in enumerate(yur):
        t0 = k * sek / 4
        Q.nota(t0, ton - 24 + b, sek / 4 + 2, "bas", .06)
        for m in uch:
            Q.nota(t0, ton - 12 + m, sek / 4 + 2.5, "pad", .03)
    pent = [0, 3, 5, 7, 10, 12, 15]
    t = 1.0
    while t < sek - 1:
        Q.nota(t, ton + 12 + rnd.choice(pent), 1.2, "marimba", .085)
        t += rnd.choice([1.6, 2.4, 3.2, 2.0])
    return L, .45


def _tk_kuy_dengiz(Q, rnd):
    """Dengiz to'lqinlari: shovqin ko'tarilib-tushadi + juda mayin pad."""
    ton, sek = 52, 48.0
    L = Q.boshla(sek)
    sr = SAMPLE_RATE
    sh = _tk_shovqin(L, rnd)
    p_past = _tk_past(sh, .03)
    p_yuq = _tk_past(sh, .25)
    davr = [8.5, 7.0, 9.0, 7.5, 8.0, 8.0]                # jami 48 s
    kuch = [1.0, .7, .9, .65, .85, .75]
    chegara, s = [], 0
    for d in davr:
        chegara.append(s)
        s += d
    for i in range(L):
        t = i / sr
        k = 0
        while k + 1 < len(chegara) and t >= chegara[k + 1]:
            k += 1
        x = (t - chegara[k]) / davr[k]
        e = (x / .45) ** 2 if x < .45 else math.exp(-(x - .45) * 5)   # sekin ko'tarilib, ohista qaytadi
        e = e * kuch[k] + .06
        Q.buf[i] += p_past[i] * e * 1.6 + p_yuq[i] * e * e * .12
    for k, (b, uch) in enumerate([(0, [4, 7, 11]), (5, [9, 12, 16]), (-3, [7, 12, 16]), (5, [9, 12, 14])]):
        t0 = k * 12
        Q.nota(t0, ton - 12 + b, 14, "bas", .04)
        for m in uch:
            Q.nota(t0, ton + m, 14, "pad", .022)
    return L, .3


def _tk_kuy_qongiroq(Q, rnd):
    """Shamol qo'ng'iroqlari: tasodifiy to'plamlar, orqada shamol."""
    ton, sek = 72, 44.0
    L = Q.boshla(sek)
    sr = SAMPLE_RATE
    sh = _tk_shovqin(L, rnd)
    a = _tk_past(sh, .04)
    b = _tk_past(sh, .008)
    for i in range(L):
        t = i / sr
        Q.buf[i] += (a[i] - b[i]) * (.25 + .2 * math.sin(2 * math.pi * t * 2 / sek) ** 2)
    nay = [0, 2, 4, 7, 9, 12, 14]
    t = .5
    while t < sek - .5:
        for _ in range(rnd.randint(2, 5)):
            Q.nota(t, ton + rnd.choice(nay), 4.5, "qongiroq", rnd.uniform(.03, .065))
            t += rnd.uniform(.09, .35)
        t += rnd.uniform(2.2, 4.5)
    Q.nota(0, ton - 36, sek / 2 + 3, "pad", .05)
    Q.nota(sek / 2, ton - 36 + 7, sek / 2 + 3, "pad", .04)
    return L, .5


def _tk_kuy_kosmos(Q, rnd):
    """Kosmos: chuqur uzun pad, sekin almashadigan minor akkordlar, ba'zan yaltiroq."""
    ton, sek = 45, 48.0
    L = Q.boshla(sek)
    yur = [(0, [0, 7, 15, 19]), (8, [8, 15, 20, 24]), (5, [5, 12, 17, 20]), (3, [3, 10, 15, 19])]
    for k, (b, nt) in enumerate(yur):
        t0 = k * 12
        Q.nota(t0 - 1, ton - 12 + b, 15, "pad", .07)
        for m in nt:
            Q.nota(t0 - 1, ton + 12 + m, 15, "pad", .03)
    for k in range(7):
        Q.nota(2 + k * 6.6 + rnd.uniform(0, 1.5), ton + 36 + rnd.choice([0, 3, 7, 10, 14]), 3, "glok", .02)
    return L, .65


def _tk_kuy_ormon(Q, rnd):
    """O'rmon tongi: qushlar sayrashi + iliq pad + ba'zan fleyta."""
    ton, sek = 55, 48.0
    L = Q.boshla(sek)
    sr = SAMPLE_RATE

    def qush(t0, f0, tur):
        bo = []
        if tur == 0:      # "chiv-chiv"
            for k in range(rnd.randint(2, 4)):
                bo.append((k * .16, .07, f0, f0 * 1.35))
        elif tur == 1:    # uzun hushtak pastga
            bo.append((0, .35, f0 * 1.3, f0 * .85))
        else:             # tez trel
            for k in range(8):
                bo.append((k * .05, .035, f0, f0 * 1.15))
        for dt, dav, fa, fb in bo:
            n = int(dav * sr)
            j0 = int((t0 + dt) * sr)
            ph = 0.0
            for i in range(n):
                x = i / n
                ph += 2 * math.pi * (fa + (fb - fa) * x) / sr
                Q.buf[(j0 + i) % L] += .035 * math.sin(ph) * math.sin(math.pi * x)
    t = .7
    while t < sek - 1:
        qush(t, rnd.uniform(2400, 3600), rnd.choice([0, 0, 1, 2]))
        t += rnd.uniform(1.0, 3.2)
    for k, (b, nt) in enumerate([(0, [0, 4, 7]), (5, [5, 9, 12]), (2, [2, 5, 9]), (7, [7, 11, 14])]):
        t0 = k * 12
        Q.nota(t0, ton - 12 + b, 13, "bas", .05)
        for m in nt:
            Q.nota(t0, ton + 12 + m, 13, "pad", .025)
    for t0, m, d in ((5, 19, 2), (7, 16, 3), (29, 21, 2), (31, 19, 3.5)):
        Q.nota(t0, ton + 12 + m, d, "fleyta", .06)
    return L, .4


def _tk_kuy_fleyta(Q, rnd):
    """Tog' fleytasi: pentatonik ohang, ostida doimiy tonika + kvinta."""
    ton, bpm = 62, 56
    z = 60 / bpm
    p = [-5, -2, 0, 3, 5, 7, 10, 12, 15]
    ohang = [(2, 2), (3, 1), (4, 3), (None, 2), (4, 1), (5, 1), (3, 2), (2, 4), (None, 2),
             (5, 2), (6, 1), (7, 3), (6, 1), (5, 1), (4, 4), (None, 2),
             (3, 1.5), (4, .5), (3, 1), (2, 1), (1, 2), (2, 4), (None, 2),
             (4, 2), (3, 1), (2, 1), (1, 1), (0, 1), (2, 6), (None, 2)]
    jami = sum(b for _, b in ohang)
    L = Q.boshla(jami * z)
    t = 0
    for d, b in ohang:
        if d is not None:
            Q.nota(t, ton + 12 + p[d], b * z * 1.15 + .2, "fleyta", .11)
        t += b * z
    yarim = jami * z / 2
    for t0 in (0, yarim):
        Q.nota(t0, ton - 12, yarim + 2, "pad", .07)
        Q.nota(t0, ton - 5, yarim + 2, "pad", .05)
        Q.nota(t0, ton, yarim + 2, "pad", .03)
    return L, .5


def _tk_kuy_arfa(Q, rnd):
    """Arfa: har taktda ikki oktava bo'ylab ko'tariluvchi yoyilma."""
    ton, bpm = 63, 66
    z = 60 / bpm
    yur = [(0, [0, 4, 7]), (4, [4, 7, 11]), (5, [5, 9, 12]), (0, [0, 4, 7]),
           (9, [9, 12, 16]), (5, [5, 9, 12]), (2, [2, 5, 9]), (7, [7, 11, 14])]
    L = Q.boshla(len(yur) * 2 * 4 * z)
    for b, (bas, uch) in enumerate(yur * 2):
        t0 = b * 4 * z
        Q.tor(t0, ton - 24 + bas % 12, 4, .08, .3)
        nt = sorted(set([m % 12 for m in uch]))
        seq = [ton - 12 + x for x in nt] + [ton + x for x in nt] + [ton + 12 + nt[0]]
        if b % 2:
            seq = seq[::-1]
        for k, m in enumerate(seq[:8]):
            Q.tor(t0 + k * z * .5, m, 3, .075, .55)
    return L, .45


def _tk_kuy_gitara(Q, rnd):
    """Kechki gitara: barmoq bilan sekin chertish, I-vi-IV-V."""
    ton, bpm = 55, 62
    z = 60 / bpm
    ak = [(0, [12, 16, 19, 24]), (9, [12, 16, 21, 24]), (5, [12, 17, 21, 24]), (7, [11, 14, 19, 23])]
    naqsh = [0, 2, 3, 4, 1, 3, 2, 3]
    L = Q.boshla(len(ak) * 3 * 4 * z)
    for b in range(len(ak) * 3):
        bas, nt = ak[b % 4]
        t0 = b * 4 * z
        for k, q in enumerate(naqsh):
            m = ton - 12 + bas - (12 if bas > 5 else 0) if q == 0 else ton + nt[q - 1] - 12
            Q.tor(t0 + k * z * .5 + rnd.uniform(0, .012), m, 3.5, .09 if q == 0 else .07 + .01 * (k == 4), .35)
    return L, .35


def _tk_kuy_kosa(Q, rnd):
    """Kuylovchi kosa: uch xil kosa uzoq jaranglaydi."""
    sek = 48.0
    L = Q.boshla(sek)
    kosalar = [(48, .09), (55, .09), (64, .07)]
    reja = [(0, 0), (5.5, 1), (11, 2), (16, 0), (22, 1), (26.5, 2), (32, 0), (37.5, 2), (42, 1)]
    for t0, k in reja:
        m, kuch = kosalar[k]
        Q.nota(t0, m, 14, "kosa", kuch)
    Q.nota(0, 48, sek / 2 + 3, "pad", .025)
    Q.nota(sek / 2, 48, sek / 2 + 3, "pad", .025)
    return L, .55


def _tk_kuy_torlar(Q, rnd):
    """Iliq torlar: sekin kiruvchi akkordlar, ovozlar silliq yuradi."""
    ton, sek = 60, 48.0
    L = Q.boshla(sek)
    ak = [(0, [-5, 4, 7, 12]), (-8, [-5, 4, 7, 11]), (-7, [-3, 5, 9, 12]), (-12, [-5, 4, 7, 12]),
          (-3, [-3, 4, 9, 12]), (-7, [-3, 5, 9, 12]), (-10, [-3, 5, 9, 14]), (-5, [-1, 5, 7, 14])]
    d = sek / len(ak)
    for k, (bas, nt) in enumerate(ak):
        t0 = k * d
        Q.nota(t0 - .5, ton - 12 + bas, d + 2.5, "torlar", .07)
        for m in nt:
            Q.nota(t0 - .5, ton + m, d + 2.5, "torlar", .035)
    return L, .5


def _tk_kuy_beshik(Q, rnd):
    """Beshik qo'shig'i: 6/8 tebranish, celesta ohang, pianino bas."""
    ton, sakkiz = 60, .43
    ohang = [(3, 3), (2, 1), (3, 2), (5, 3), (3, 3),
             (4, 3), (3, 1), (2, 2), (1, 6),
             (3, 3), (2, 1), (3, 2), (5, 3), (6, 3),
             (5, 3), (4, 1), (3, 2), (2, 6),
             (6, 3), (5, 1), (4, 2), (5, 3), (3, 3),
             (4, 3), (3, 1), (2, 2), (3, 6),
             (5, 3), (4, 1), (3, 2), (2, 3), (0, 3),
             (1, 6), (None, 6)]
    jami = sum(b for _, b in ohang)
    L = Q.boshla(jami * sakkiz)
    t = 0
    for dd, b in ohang:
        if dd is not None:
            Q.nota(t, ton + 12 + _tk_d(dd), b * sakkiz + 1.5, "celesta", .12)
        t += b * sakkiz
    takt = 6 * sakkiz
    akk = [1, 1, 4, 1, 1, 1, 5, 5, 6, 6, 4, 1, 1, 5, 1, 1]
    for k in range(int(round(jami / 6))):
        a = akk[k % len(akk)]
        t0 = k * takt
        Q.nota(t0, ton - 12 + _tk_d(a), takt, "pianino", .09)
        Q.nota(t0 + 3 * sakkiz, ton - 12 + _tk_d(a + 4), takt * .7, "pianino", .055)
        Q.nota(t0 + 1 * sakkiz, ton + _tk_d(a + 2) - 12, 1.5, "pianino", .035)
        Q.nota(t0 + 4 * sakkiz, ton + _tk_d(a + 2) - 12, 1.5, "pianino", .035)
    return L, .4


def _tk_kuy_qor(Q, rnd):
    """Qor parchalari: ohista pastga tushuvchi glokenshpil uchliklari, ostida iliq lidiy pad."""
    ton, bpm = 64, 60
    z = 60 / bpm
    L = Q.boshla(48 * z)
    lid = [0, 2, 4, 6, 7, 9, 11, 12, 14, 16, 18, 19]
    for k in range(4):
        t0 = k * 12 * z
        bas, nt = ((0, [0, 4, 7, 11]), (2, [2, 6, 9, 14]))[k % 2]
        Q.nota(t0, ton - 24 + bas, 12 * z + 2, "bas", .05)
        for m in nt:
            Q.nota(t0, ton - 12 + m, 12 * z + 2, "pad", .025)
    for k in range(0, 48, 2):
        if rnd.random() < .25:
            continue
        i0 = rnd.randrange(4, len(lid))
        for j in range(3):
            Q.nota(k * z + j * z * .33, ton + 12 + lid[max(0, i0 - j * rnd.choice([1, 2]))], 2.5, "glok", .05 - .01 * j)
    return L, .5


def _tk_kuy_kalimba(Q, rnd):
    """Kalimba bog'i: takrorlanuvchi kalimba naqshi, ostida yumshoq bas."""
    ton, bpm = 57, 74
    z = 60 / bpm
    ak = [(0, [0, 4, 7]), (5, [5, 9, 12]), (9, [9, 12, 16]), (7, [7, 11, 14])]
    naqsh = [0, 2, 1, 3, 2, 1, 0, 2]
    L = Q.boshla(len(ak) * 3 * 4 * z)
    for b in range(len(ak) * 3):
        bas, uch = ak[b % 4]
        nt = uch + [uch[0] + 12]
        t0 = b * 4 * z
        Q.nota(t0, ton - 24 + bas % 12, 4 * z + 1, "bas", .05)
        for k, q in enumerate(naqsh):
            if b % 3 == 2 and k == 7:
                continue
            Q.nota(t0 + k * z * .5, ton + 12 + nt[q], 1.6, "kalimba", .07 if k % 2 == 0 else .05)
        if b % 4 == 0:
            for m in uch:
                Q.nota(t0, ton + m, 4 * 4 * z, "pad", .015)
    return L, .4


class _TkQurilma:
    def __init__(self, urug):
        self.kesh = {}
        self.buf = []
        self.urug = urug

    def boshla(self, sek):
        self.buf = [0.0] * int(sek * SAMPLE_RATE)
        return len(self.buf)

    def nota(self, t0, midi, dav, tembr, kuch):
        _qosh_buf(self.buf, int(t0 * SAMPLE_RATE), _tk_nota(_tk_hz(midi), dav, tembr, kuch, self.kesh))

    def tor(self, t0, midi, dav, kuch, yorqin):
        k = ("tor", midi, round(dav, 2), round(kuch, 3), yorqin)
        if k not in self.kesh:
            self.kesh[k] = _tk_tor(_tk_hz(midi), dav, kuch, yorqin, midi * 31 + self.urug)
        _qosh_buf(self.buf, int(t0 * SAMPLE_RATE), self.kesh[k])


def tinch_kuy(n):
    """n-tinch kuy (0..14): halqa (loop). Diskda keshlanadi."""
    kalit = f"tinch{n}"
    if kalit in _MUSIQA_KESH:
        return _MUSIQA_KESH[kalit]
    yol = os.path.join(KESH_PAPKA, "musiqa", f"tinch_{n + 1:02d}_v2.wav")
    if os.path.isfile(yol):
        try:
            _MUSIQA_KESH[kalit] = wav_oqi(yol)
            return _MUSIQA_KESH[kalit]
        except Exception:  # noqa
            pass
    uslub = TINCH_KUYLAR[n][2]
    rnd = random.Random(1000 + n * 7919)
    Q = _TkQurilma(n * 101 + 7)
    _L, nam = globals()["_tk_kuy_" + uslub](Q, rnd)
    buf = _tk_aks(Q.buf, nam)
    buf = _tk_past(buf, .55)                            # ozgina yumshatish
    rms = math.sqrt(sum(v * v for v in buf[::7]) / len(buf[::7])) or 1
    eng = max(abs(v) for v in buf) or 1
    k = min(.2 / rms, 1.5 / eng)                       # hamma kuy bir xil balandlikda
    th = math.tanh
    buf = [.92 * th(v * k / .92) for v in buf]          # cho'qqilar yumshoq cheklanadi
    try:
        os.makedirs(os.path.dirname(yol), exist_ok=True)
        wav_yoz(yol, buf)
    except OSError:
        pass
    _MUSIQA_KESH[kalit] = buf
    return buf


def tinch_kuy_namuna_yoli(n):
    tinch_kuy(n)
    return os.path.join(KESH_PAPKA, "musiqa", f"tinch_{n + 1:02d}_v2.wav")


def _tb_sh_qum_soati(u, v):  return abs(u) <= 0.30 + 0.70 * abs(2 * v - 1)
def _tb_sh_olmos(u, v):      return abs(u) <= 1.02 - 0.82 * abs(2 * v - 1)
def _tb_sh_doira(u, v):      return u * u + (2 * v - 1) ** 2 <= 1.0
def _tb_sh_tortburchak(u, v): return True
def _tb_sh_kubok(u, v):
    if v < 0.55:  return abs(u) <= 1.0 - 0.55 * (v / 0.55) ** 2
    if v < 0.80:  return abs(u) <= 0.28
    return abs(u) <= 0.30 + 0.70 * (v - 0.80) / 0.20
def _tb_sh_yurak(u, v):
    x, y = u * 1.25, (0.55 - v) * 2.6
    return (x * x + y * y - 1) ** 3 - x * x * y ** 3 <= 0

TB_SHAKLLAR = [
    ("qum soati", _tb_sh_qum_soati), ("olmos", _tb_sh_olmos), ("yurak", _tb_sh_yurak),
    ("doira", _tb_sh_doira), ("kubok", _tb_sh_kubok), ("to'rtburchak", _tb_sh_tortburchak),
]


def _tb_labirint(W, H, shakl, rnd):
    mask = [[shakl((x + 0.5) / W * 2 - 1, (y + 0.5) / H) for x in range(W)] for y in range(H)]
    # eng katta bog'langan qismni qoldiramiz
    seen, eng = set(), set()
    for y in range(H):
        for x in range(W):
            if mask[y][x] and (x, y) not in seen:
                q, comp = [(x, y)], set([(x, y)])
                seen.add((x, y))
                while q:
                    cx, cy = q.pop()
                    for nx, ny in ((cx+1, cy), (cx-1, cy), (cx, cy+1), (cx, cy-1)):
                        if 0 <= nx < W and 0 <= ny < H and mask[ny][nx] and (nx, ny) not in seen:
                            seen.add((nx, ny)); comp.add((nx, ny)); q.append((nx, ny))
                if len(comp) > len(eng):
                    eng = comp
    kataklar = eng
    # rekursiv backtracker (uzun yo'laklar)
    bosh = rnd.choice(sorted(kataklar))
    tashrif, stek, ulanish = {bosh}, [bosh], set()
    while stek:
        cx, cy = stek[-1]
        qo = [(cx+dx, cy+dy) for dx, dy in ((1,0),(-1,0),(0,1),(0,-1))
              if (cx+dx, cy+dy) in kataklar and (cx+dx, cy+dy) not in tashrif]
        if not qo:
            stek.pop(); continue
        n = rnd.choice(qo)
        tashrif.add(n); stek.append(n)
        ulanish.add(frozenset(((cx, cy), n)))
    return kataklar, ulanish


def _tb_bloklar(W, H, kataklar, ulanish, kirish, chiqish=None):
    """Blok to'ri (2W+1)x(2H+1): toq-toq = katak, orasidagilar = o'tish."""
    p = set()
    for (x, y) in kataklar:
        p.add((2*x+1, 2*y+1))
    for e in ulanish:
        (a, b) = tuple(e)
        p.add((a[0] + b[0] + 1, a[1] + b[1] + 1))
    p.add((2*kirish[0]+1, 2*kirish[1]))          # tepadagi teshik
    if chiqish:
        p.add((2*chiqish[0]+1, 2*chiqish[1]+2))  # pastdagi teshik
    return p


class _TbFizika:
    """Suv manbadan pastga oqadi (qiyalik bo'ylab, pastga yoki yonga), eng past yetib boriladigan
    quruq joyga yig'iladi, ko'l bo'lib ko'tariladi, chetidan oshib keyingi chuqurga to'kiladi.
    Natija: har blok uchun 'cho'kish' (to'lish) navbati va oqim yetib kelish vaqtlari."""
    def __init__(self, p, manba, chiqish=None, c=42, w=12):
        self.bl = sorted(p, key=lambda b: (b[1], b[0]))
        self.ind = {b: i for i, b in enumerate(self.bl)}
        n = len(self.bl)
        self.n = n
        g = lambda b: self.ind.get(b, -1)
        self.qosh = [[j for j in (g((b[0], b[1] + 1)), g((b[0] - 1, b[1])), g((b[0] + 1, b[1])), g((b[0], b[1] - 1))) if j >= 0]
                     for b in self.bl]
        self.past = [g((b[0], b[1] + 1)) for b in self.bl]
        self.h = [-b[1] for b in self.bl]
        def yuza(b):
            wx = w if b[0] % 2 == 0 else c - w
            wy = w if b[1] % 2 == 0 else c - w
            return wx * wy / float((c - w) ** 2)
        self.yuza = [yuza(b) for b in self.bl]
        self.manba = self.ind[manba]
        self.chiqish = self.ind[chiqish] if chiqish else -1

    def hisobla(self, Q=1.0, tau=0.035, cheklov=None):
        """Q: soniyada quyiladigan hajm. Qaytaradi: navbat [(i, t_bosh, t_dav)], oqim {i: (t, ota, masofa)}."""
        n, h, qosh = self.n, self.h, self.qosh
        chokkan = [False] * n
        ota_uf = list(range(n))
        sath = [0] * n
        def top(a):
            while ota_uf[a] != a:
                ota_uf[a] = ota_uf[ota_uf[a]]; a = ota_uf[a]
            return a
        oqim = {}                 # i -> (yetib kelish vaqti, ota, masofa)
        navbat = []
        T = 0.0
        while True:
            # oqim yetib boradigan joylar (pastga/yonga, ko'l orqali)
            eng = {self.manba: h[self.manba]}
            uy = [(-h[self.manba], 0, self.manba, -1, 0)]
            tartib, sana = [], 1
            korildi = set()
            while uy:
                ch, _, i, ota, mas = heapq.heappop(uy)
                if i in korildi:
                    continue
                korildi.add(i)
                ch = -ch
                tartib.append((i, ota, mas))
                for j in qosh[i]:
                    if j in korildi or h[j] > ch:
                        continue
                    yh = min(ch, sath[top(j)]) if chokkan[j] else h[j]
                    if yh > eng.get(j, -10**9):
                        eng[j] = yh
                        heapq.heappush(uy, (-yh, sana, j, i, mas + 1)); sana += 1
            ulgur = {}
            for (i, ota, mas) in tartib:
                if i not in oqim and not chokkan[i]:
                    t0 = oqim[ota][0] + tau if ota in oqim else T
                    oqim[i] = (max(T, t0), ota, mas)
                ulgur[i] = True
            if self.chiqish >= 0 and self.chiqish in ulgur:
                return navbat, oqim, oqim[self.chiqish][0]
            # keyingi cho'kadigan blok: yetib borilgan quruq joylar ichida eng pasti,
            # yoki suv kelayotgan ko'lga tutash eng past quruq blok (ko'l ko'tariladi)
            nomzod = None
            for (i, ota, mas) in tartib:
                if not chokkan[i]:
                    if nomzod is None or h[i] < h[nomzod[0]] or (h[i] == h[nomzod[0]] and nomzod[1] == 1):
                        nomzod = (i, 0)
                else:
                    for j in qosh[i]:
                        if not chokkan[j] and (nomzod is None or h[j] < h[nomzod[0]]):
                            nomzod = (j, 1)
            if nomzod is None:
                return navbat, oqim, T
            i = nomzod[0]
            dav = self.yuza[i] / Q
            t_bosh = max(T, oqim[i][0] if i in oqim else T)
            navbat.append((i, t_bosh, dav))
            T = t_bosh + dav
            chokkan[i] = True
            sath[i] = h[i]
            for j in qosh[i]:
                if chokkan[j]:
                    a, b = top(i), top(j)
                    if a != b:
                        ota_uf[a] = b
                        sath[b] = max(sath[a], sath[b])
            r = top(i)
            sath[r] = max(sath[r], h[i])
            if cheklov and len(navbat) >= cheklov:
                return navbat, oqim, T



def tb_labirint(raqam):
    """raqam (1..TB_LABIRINT_SONI) -> doimiy labirint: (shakl_nomi, kataklar, ulanishlar, kirish katagi)."""
    rnd = random.Random(_TB_URUGLAR[(raqam - 1) % len(_TB_URUGLAR)])
    nomi, shakl = TB_SHAKLLAR[(raqam - 1) % len(TB_SHAKLLAR)]
    kat, ul = _tb_labirint(15, 23, shakl, rnd)
    tepa = min(y for (x, y) in kat)
    kir = min([c for c in kat if c[1] == tepa], key=lambda c: abs(c[0] - 15 / 2 + 0.5))
    return nomi, kat, ul, kir


_TB_RASM_KESH = {}


def tb_labirint_rasm(raqam, en=96):
    """Tanlash oynasi uchun kichik rasm (qora fon, kulrang devorlar, ko'k raqam)."""
    kalit = (raqam, en)
    if kalit in _TB_RASM_KESH:
        return _TB_RASM_KESH[kalit]
    _n, kat, ul, kir = tb_labirint(raqam)
    W, H = 15, 23
    bo = int(en * 1.45)
    im = Image.new("RGB", (en, bo), (17, 19, 23))
    d = ImageDraw.Draw(im)
    c = (en - 8) / W
    c = min(c, (bo - 22) / H)
    ox = (en - W * c) / 2
    oy = 16
    devor = (92, 98, 108)
    for (x, y) in kat:
        x0, y0 = ox + x * c, oy + y * c
        if (x, y - 1) not in kat or frozenset(((x, y), (x, y - 1))) not in ul:
            if not ((x, y) == kir):
                d.line([(x0, y0), (x0 + c, y0)], fill=devor)
        if (x, y + 1) not in kat or frozenset(((x, y), (x, y + 1))) not in ul:
            d.line([(x0, y0 + c), (x0 + c, y0 + c)], fill=devor)
        if (x - 1, y) not in kat or frozenset(((x, y), (x - 1, y))) not in ul:
            d.line([(x0, y0), (x0, y0 + c)], fill=devor)
        if (x + 1, y) not in kat or frozenset(((x, y), (x + 1, y))) not in ul:
            d.line([(x0 + c, y0), (x0 + c, y0 + c)], fill=devor)
    kx = ox + (kir[0] + .5) * c
    d.polygon([(kx - 14, 2), (kx + 14, 2), (kx, oy - 2)], fill=(98, 200, 244))
    _TB_RASM_KESH[kalit] = im
    return im


class _TbSahna:
    def __init__(self, raqam, uzunlik=50, til="uz", bezak=None):
        raqam = max(1, min(TB_LABIRINT_SONI, int(raqam)))
        self.raqam, self.til = raqam, til
        self.rnd = random.Random(raqam * 31 + int(uzunlik))
        self.bezak = dict(TB_BEZAK_ASL, **(bezak or {}))
        self.shakl_nomi, self.kat, self.ul, self.kir = tb_labirint(raqam)
        self.W, self.H = 15, 23
        self.c, self.w = 42, 12
        self.ox = (720 - self.W * self.c - self.w) / 2
        self.oy = 215
        # chiqish: labirint pastidagi kataklardan suv eng oxirida yetib boradigani
        p = _tb_bloklar(self.W, self.H, self.kat, self.ul, self.kir)
        fz = _TbFizika(p, (2*self.kir[0]+1, 2*self.kir[1]), None, self.c, self.w)
        nav, oq, T = fz.hisobla()
        ymax = max(y for (x, y) in self.kat)
        past = [c for c in self.kat if (c[0], c[1] + 1) not in self.kat and c[1] >= ymax - 1]
        self.ch = max(past, key=lambda c: oq.get(fz.ind[(2*c[0]+1, 2*c[1]+1)], (0,))[0])
        self.p = _tb_bloklar(self.W, self.H, self.kat, self.ul, self.kir, self.ch)
        self.kir_b = (2*self.kir[0]+1, 2*self.kir[1])
        self.ch_b = (2*self.ch[0]+1, 2*self.ch[1]+2)
        self._simulyatsiya(max(TB_UZUNLIK_MIN, min(TB_UZUNLIK_MAX, float(uzunlik))))
        self._tayyorla()

    def _simulyatsiya(self, uzunlik):
        fz = _TbFizika(self.p, self.kir_b, self.ch_b, self.c, self.w)
        self.fz = fz
        nav, oq, Tch = fz.hisobla(1.0, 0.0)
        self.tau = 0.045
        self.tau_dum = 0.02
        self.T_kirish = 1.0
        dum = oq[fz.chiqish][2] * self.tau_dum
        TOLISH = max(14.0, uzunlik - self.T_kirish - dum - 2.2 - 3.2)
        Q = Tch / TOLISH                       # hajm/soniya
        # 3.9: oqim yangi yo'ldan yetib kelguncha ko'l to'la boshlamaydi — shu kechikishlar ham hisobga olinadi
        self.tv = 0.022
        for _ in range(8):
            nav, oq, Tch = fz.hisobla(Q, self.tau)
            self._vaqtlar(nav, oq, Tch)
            jami = self.T_tola - self.T_kirish
            if abs(jami - TOLISH) < 0.8:
                break
            kech = max(0.0, jami - Tch)
            if kech > 0.3 * TOLISH and self.tv > 0.008:   # qisqa videoda oqim tezroq yuguradi
                self.tv = max(0.008, self.tv * 0.3 * TOLISH / kech)
                kech = 0.3 * TOLISH
            Q *= Tch / max(4.0, TOLISH - kech)
        self.T_bosh = self.T_tola + self.oq[fz.chiqish][2] * self.tau_dum + 2.2
        self.T_oxir = self.T_bosh + 3.2
        # har oqim bloki uchun tushish x nuqtasi: yondan kelsa shu devorga yopishib tushadi
        self.sx = {}
        en2 = _tk(3)
        for i, (ta, ota, mas) in sorted(self.oq.items(), key=lambda kv: kv[1][0]):
            r = self.blok_rect(fz.bl[i])
            if ota < 0:
                self.sx[i] = (r[0] + r[2]) / 2
                continue
            ob, b = fz.bl[ota], fz.bl[i]
            if ob[1] == b[1]:
                self.sx[i] = r[2] - en2 if ob[0] > b[0] else r[0] + en2
            else:
                self.sx[i] = min(r[2] - en2, max(r[0] + en2, self.sx.get(ota, (r[0] + r[2]) / 2)))
        self.quyilgan = sum(fz.yuza[i] for (i, _, _) in nav)
    def _vaqtlar(self, nav, oq, Tch):
        """Fizika natijasidan kadr vaqtlari: ko'llar qachon to'ladi (t_cho), oqim qaysi blokda qachon ko'rinadi (faol).
        3.9: ko'l faqat oqim unga haqiqatan yetib kelgandan keyin to'la boshlaydi (avval ba'zan suv oqib
        kelmasdan oldin chuqur to'lib qolardi)."""
        fz = self.fz
        T0 = self.T_kirish
        self.oq = {i: (T0 + t, ota, mas) for i, (t, ota, mas) in oq.items()}
        # bir qatordagi tutash bloklar bitta ko'l bo'lib birga ko'tariladi
        guruhlar = []
        for (i, tb, d) in nav:
            g_ = guruhlar[-1] if guruhlar else None
            if (g_ and fz.h[i] == fz.h[g_[0][0]] and tb <= g_[-1][1] + g_[-1][2] + 0.05
                    and any(j in fz.qosh[i] for (j, _, _) in g_)):
                g_.append((i, tb, d))
            else:
                guruhlar.append([(i, tb, d)])

        def yol(i):
            p_ = []
            while i >= 0 and i in self.oq and len(p_) < 4000:
                p_.append(i)
                i = self.oq[i][1]
            return p_[::-1]
        oynalar, oldin = [], 0.0
        for g_ in guruhlar:
            oynalar.append((oldin, g_[0][1], g_[-1][1] + g_[-1][2], g_))
            oldin = g_[-1][1] + g_[-1][2]
        oynalar.append((oldin, Tch, Tch, None))
        self.t_cho, self.faol = {}, {}
        tola = set()
        avval, sh = [], 0.0
        tv = self.tv                                 # oqim bir blokdan shuncha soniyada o'tadi
        for (s0, b0, e0, g_) in oynalar:
            s_ = T0 + s0 + sh
            tg = g_[0][0] if g_ else fz.chiqish
            P = yol(tg)
            Ps = set(P)
            k = 0
            for j in avval:                              # eski yo'l: suv kelishi to'xtaydi, dumi oqib ketadi
                if j not in Ps and self.faol[j][-1][1] is None:
                    self.faol[j][-1][1] = s_ + k * tv
                    k += 1
            k, yetadi = 0, s_
            for j in P:                                  # yangi yo'l: oqim boshidan oxirigacha yuradi
                if j in self.faol and self.faol[j][-1][1] is None:
                    continue
                self.faol.setdefault(j, []).append([s_ + k * tv, None])
                yetadi = s_ + k * tv
                if j not in tola:
                    k += 1
            yetadi += tv
            bosh = max(T0 + b0 + sh, yetadi)
            sh += bosh - (T0 + b0 + sh)
            if g_ is None:
                self.T_tola = bosh                       # chiqishga yetdi -> tepadan quyilish to'xtaydi
                break
            oxir = T0 + e0 + sh
            for (i, _, _) in g_:
                self.t_cho[i] = (bosh, oxir - bosh)
                tola.add(i)
            avval = P
        for j, iv in self.faol.items():
            if iv[-1][1] is None:
                iv[-1][1] = self.T_tola + self.oq[j][2] * self.tau_dum
        self.nav = [(i, self.t_cho[i][0], self.t_cho[i][1]) for (i, _, _) in nav]

    def blok_rect(self, b):
        def o(i, o0):
            return o0 + (i // 2) * self.c + (0 if i % 2 == 0 else self.w), (self.w if i % 2 == 0 else self.c - self.w)
        x0, wx = o(b[0], self.ox)
        y0, wy = o(b[1], self.oy)
        return (_tk(x0), _tk(y0), _tk(x0 + wx), _tk(y0 + wy))

    def markaz(self, b):
        r = self.blok_rect(b)
        return ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)

    def _tayyorla(self):
        rnd = self.rnd
        fon = Image.new("RGB", (_TB_W, _TB_H), (17, 19, 23))
        d = ImageDraw.Draw(fon)
        for y in range(0, _TB_H, 4):
            t = abs(y / _TB_H - 0.45)
            c = int(21 - 10 * t)
            d.rectangle([0, y, _TB_W, y + 3], fill=(c, c + 2, c + 6))
        devor = Image.new("L", (_TB_W, _TB_H), 0)
        dd = ImageDraw.Draw(devor)
        yolak = Image.new("L", (_TB_W, _TB_H), 0)
        dy = ImageDraw.Draw(yolak)
        kat = self.kat
        for by in range(2 * self.H + 1):
            for bx in range(2 * self.W + 1):
                b = (bx, by)
                r = self.blok_rect(b)
                r1 = (r[0], r[1], r[2] - 1, r[3] - 1)
                if b in self.p:
                    dy.rectangle(r1, fill=255); continue
                if bx % 2 == 1 and by % 2 == 1:
                    continue
                xs = [(bx-1)//2, bx//2] if bx % 2 == 0 else [(bx-1)//2]
                ys = [(by-1)//2, by//2] if by % 2 == 0 else [(by-1)//2]
                if any((x, y) in kat for x in xs for y in ys):
                    dd.rectangle(r1, fill=255)
        # chiqish ostidan ekran pastigacha yo'lak (oqim ko'rinsin)
        cr = self.blok_rect(self.ch_b)
        dy.rectangle((cr[0], cr[3], cr[2] - 1, _TB_H), fill=255)
        self.yolak = yolak
        # devor: kulrang, yuqori-chap yorug', past-o'ng soya (bo'rtma)
        img = fon.copy()
        img.paste((58, 61, 67), (0, 0), devor)
        yor = ImageChops.subtract(devor, ImageChops.offset(devor, _tk(2), _tk(2)))
        soy = ImageChops.subtract(devor, ImageChops.offset(devor, -_tk(2), -_tk(2)))
        img.paste((82, 86, 94), (0, 0), yor)
        img.paste((38, 40, 45), (0, 0), soy)
        self.fon_labirint = img
        # suv teksturasi: gradient + sekin suzuvchi yaltiroq naqsh
        sv = Image.new("RGB", (_TB_W, _TB_H))
        d2 = ImageDraw.Draw(sv)
        y0, y1 = _tk(self.oy - 150), _tk(self.oy + self.H * self.c)
        for y in range(_TB_H):
            t = min(1, max(0, (y - y0) / max(1, (y1 - y0))))
            d2.line([(0, y), (_TB_W, y)], fill=tuple(int(_TB_SUV_YUQORI[i] + (_TB_SUV_PAST[i] - _TB_SUV_YUQORI[i]) * t) for i in range(3)))
        self.suv = sv
        T = 160
        px = []
        for y in range(T):
            for x in range(T):
                a = 2 * math.pi * x / T; b = 2 * math.pi * y / T
                v = (math.sin(2 * a + 1.3 * math.sin(b)) + math.sin(3 * b + 1.1 * math.sin(2 * a)) + 0.6 * math.sin(a + 2 * b))
                px.append(int(min(255, max(0.0, v - 1.0) * 16)))
        pl = Image.new("L", (T, T)); pl.putdata(px)
        pl = pl.resize((_tk(T), _tk(T)), Image.BICUBIC).filter(ImageFilter.GaussianBlur(3))
        P = pl.size[0]
        katta = Image.new("L", (_TB_W + P, _TB_H + P))
        for yy in range(0, _TB_H + P, P):
            for xx in range(0, _TB_W + P, P):
                katta.paste(pl, (xx, yy))
        self.tolqin, self.tolqin_P = katta.convert("RGB"), P
        kx = self.markaz(self.kir_b)[0]
        self.voronka = [(_tk(360) - _tk(230), _tk(-6)), (_tk(360) + _tk(230), _tk(-6)), (kx, _tk(self.oy) - _tk(34))]
        self.vtip = self.voronka[2]
        self.rect_l = [self.blok_rect(b) for b in self.fz.bl]

    def suv_kadr(self, t):
        P = self.tolqin_P
        ox, oy = int(t * _tk(11)) % P, int(t * _tk(7)) % P
        return ImageChops.add(self.suv, self.tolqin.crop((ox, oy, ox + _TB_W, oy + _TB_H)))

    # ------------- kadrlar
    def kadrlar(self):
        for fi in range(int(self.T_oxir * _TB_FPS)):
            yield self.kadr(fi / _TB_FPS, fi)

    def kadr(self, t, fi=0):
        fz = self.fz
        n = fz.n
        sarlavha = _tb_shrift(_tk(48), serif=True)
        kichik = _tb_shrift(_tk(28))
        vt = self.voronka
        kir_r = self.blok_rect(self.kir_b)
        ich = fz.chiqish
        ch_r = self.rect_l[ich]
        tau = self.tau
        dum_ch = self.T_tola + self.oq[ich][2] * self.tau_dum
        H2 = 2
        def cho(i, t):
            v = self.t_cho.get(i)
            if v is None or t <= v[0]:
                return 0.0
            dv = max(v[1], 0.3)
            x = min(1.0, (t - v[0]) / dv)
            return x * x * (3 - 2 * x)
        if True:
            rr = random.Random(fi)
            M = Image.new("L", (_TB_W // H2, _TB_H // H2), 0)
            d = ImageDraw.Draw(M)
            tomchilar = []
            C = [cho(i, t) for i in range(n)]
            for i in range(n):
                x0, y0, x1, y1 = self.rect_l[i]
                bw, bh = x1 - x0, y1 - y0
                f = C[i]
                # --- ko'l (cho'kkan qism), to'lqinli yuza
                if f > 0.003:
                    top = y1 - f * bh
                    tepa_j = fz.ind.get((fz.bl[i][0], fz.bl[i][1] - 1), -1)
                    ochiq = f < 0.999 or tepa_j < 0 or C[tepa_j] < 0.02
                    if ochiq:
                        v = self.t_cho[i]
                        faol = max(0.0, 1 - (t - v[0] - max(v[1], 0.3)) / 2.5)
                        amp = _tk(1.0) + _tk(2.6) * faol
                        nuq = []
                        for kq in range(6):
                            x = x0 + bw * kq / 5
                            nuq.append((x / H2, (top + amp * math.sin(x / _tk(11) + t * 4.2) + amp * 0.5 * math.sin(x / _tk(5) - t * 6.1)) / H2))
                        d.polygon(nuq + [(x1 / H2, (y1 + 2) / H2), (x0 / H2, (y1 + 2) / H2)], fill=255)
                    else:
                        d.rectangle((x0 / H2, (y0 - 2) / H2, x1 / H2, (y1 + 2) / H2), fill=255)
                # --- oqim / yupqa qatlam
                o = self.oq.get(i)
                fa = self.faol.get(i)
                if o is None or fa is None or f >= 0.999:
                    continue
                _ta, ota, mas = o
                iv = None
                for a_, b_ in fa:
                    if a_ <= t <= b_ + tau:
                        iv = (a_, b_)
                        break
                if iv is None:
                    continue
                ta, dum = iv                              # oqim keladi (ta) va dumi o'tib ketadi (dum)
                g = min(1.0, (t - ta) / tau)
                gd = max(0.0, min(1.0, (t - dum) / tau))   # dum o'tib bo'lgan ulush
                pj = fz.past[i]
                tushadi = (i == ich) or (pj >= 0 and C[pj] < 0.97)
                ob = fz.bl[ota] if ota >= 0 else None
                b = fz.bl[i]
                if tushadi:
                    en = _tk(4.5) + _tk(1.0) * math.sin(t * 11 + i)
                    cx = self.sx[i] + _tk(0.8) * math.sin(t * 7 + i * 0.7)
                    yon = ob is not None and ob[1] == b[1]
                    ys = (y1 - _tk(6)) if yon else y0         # yondan kelsa: pol sathidan oshib tushadi
                    ya = ys + gd * (y1 - ys)
                    yb = ys + g * (y1 - ys)
                    if yon:
                        # pol bo'ylab devorgacha sirpanib keladi
                        xe = x1 if ob[0] > b[0] else x0
                        xa_, xb_ = sorted((xe, cx))
                        if gd < 1:
                            d.rectangle((xa_ / H2, (y1 - _tk(6)) / H2, xb_ / H2, (y1 + 2) / H2), fill=255)
                    if yb > ya:
                        d.rectangle(((cx - en / 2) / H2, ya / H2, (cx + en / 2) / H2, (yb + 2) / H2), fill=255)
                    if g >= 1 and pj >= 0 and gd == 0:
                        pr = self.rect_l[pj]
                        sy = pr[3] - C[pj] * (pr[3] - pr[1]) if C[pj] > 0.05 else None   # sachrash faqat ko'lga
                        if sy is not None:
                            for _ in range(3):
                                tomchilar.append((cx + rr.uniform(-_tk(10), _tk(10)), sy - rr.uniform(_tk(1), _tk(10)), rr.uniform(_tk(1.4), _tk(2.6))))
                else:
                    qal = _tk(5.5) + _tk(1.3) * math.sin(t * 6 + x0 / _tk(9))
                    if ob is not None and ob[1] < b[1]:
                        # 3.8: tepadan tushgan oqim polgacha / ko'l sirtigacha uzilmay yetib boradi
                        en = _tk(4.5) + _tk(1.0) * math.sin(t * 11 + i)
                        cx = self.sx[i] + _tk(0.8) * math.sin(t * 7 + i * 0.7)
                        ya, yb = y0 + gd * (y1 - y0), y0 + g * (y1 - y0)
                        if yb > ya:
                            d.rectangle(((cx - en / 2) / H2, (ya - 2) / H2, (cx + en / 2) / H2, (yb + 2) / H2), fill=255)
                        if g >= 1 and gd == 0 and f > 0.05:
                            sy = y1 - f * bh
                            for _ in range(3):
                                tomchilar.append((cx + rr.uniform(-_tk(10), _tk(10)), sy - rr.uniform(_tk(1), _tk(10)), rr.uniform(_tk(1.4), _tk(2.6))))
                    if ob is not None and ob[1] == b[1]:
                        if ob[0] < b[0]:
                            xa, xb = x0 + gd * bw, x0 + g * bw
                        else:
                            xa, xb = x1 - g * bw, x1 - gd * bw
                    else:
                        cx = self.sx[i]
                        xa = max(x0, cx - g * bw) + gd * (cx - x0)
                        xb = min(x1, cx + g * bw) - gd * (x1 - cx)
                    if xb > xa:
                        d.rectangle((xa / H2, (y1 - qal) / H2, xb / H2, (y1 + 2) / H2), fill=255)
            # --- voronka va quyilish
            tt = min(max(t, self.T_kirish), self.T_tola)
            sath = 1 - 0.85 * (tt - self.T_kirish) / max(1e-6, self.T_tola - self.T_kirish)
            ytop = vt[0][1] + (vt[2][1] - vt[0][1]) * (1 - sath) + _tk(10)
            fr = (ytop - vt[0][1]) / (vt[2][1] - vt[0][1])
            xl = vt[0][0] + (vt[2][0] - vt[0][0]) * fr
            xr = vt[1][0] + (vt[2][0] - vt[1][0]) * fr
            jon = 1.0 if t < self.T_tola else max(0.25, 1 - (t - self.T_tola) / 3)
            sirt = [(xl + (xr - xl) * q / 24, ytop + jon * (_tk(3) * math.sin(q * 0.9 + t * 2.6) + _tk(1.5) * math.sin(q * 2.3 - t * 3.9))) for q in range(25)]
            # --- chiqishdan oqim (ekran pastigacha)
            if t >= self.T_tola:
                ya = ch_r[1] + max(0.0, (t - dum_ch)) / 0.6 * (_TB_H - ch_r[1])
                yb = ch_r[1] + min(1.0, (t - self.T_tola) / 0.6) * (_TB_H - ch_r[1])
                if yb > ya:
                    en = _tk(6) + _tk(1.2) * math.sin(t * 12)
                    cx = (ch_r[0] + ch_r[2]) / 2 + _tk(1) * math.sin(t * 9)
                    d.rectangle(((cx - en / 2) / H2, ya / H2, (cx + en / 2) / H2, yb / H2), fill=255)
            # --- organik shakl
            M = M.filter(ImageFilter.GaussianBlur(1.5)).point(lambda v: 255 if v > 110 else (0 if v < 70 else (v - 70) * 6))
            M = M.resize((_TB_W, _TB_H), Image.BILINEAR)
            dM = ImageDraw.Draw(M)
            for (x, y, r) in tomchilar:
                dM.ellipse((x - r, y - r, x + r, y + r), fill=255)
            M = ImageChops.multiply(M, self.yolak)
            dM = ImageDraw.Draw(M)
            dM.polygon(sirt + [vt[2]], fill=255)
            if t >= self.T_kirish:
                yb_ = self.vtip[1] - _tk(6)
                yo = kir_r[1] + _tk(3)
                if t > self.T_tola:
                    yb_ = yb_ + (yo - yb_) * min(1.0, (t - self.T_tola) / 0.3)
                elif t < self.T_kirish + 0.25:
                    yo = yb_ + (yo - yb_) * (t - self.T_kirish) / 0.25
                if yo > yb_:
                    en = _tk(5) + _tk(1) * math.sin(t * 13)
                    cx = self.vtip[0]
                    dM.rectangle((cx - en / 2, yb_, cx + en / 2, yo), fill=255)
            img = self.fon_labirint.copy()
            img.paste(self.suv_kadr(t), (0, 0), M)
            chet = ImageChops.subtract(M, ImageChops.offset(M, 0, _tk(3)))
            img.paste(_TB_SUV_CHETI, (0, 0), chet.point(lambda v: v * 2 // 3))
            di = ImageDraw.Draw(img)
            di.line([vt[0], vt[2], vt[1]], fill=(96, 102, 112), width=_tk(3))
            img = self._bezak(img, t)
            if t > self.T_bosh:
                a = min(1.0, (t - self.T_bosh) / 0.7)
                if t > self.T_oxir - 0.5:
                    a = max(0.0, (self.T_oxir - t) / 0.5)
                qat = Image.new("RGBA", (_TB_W, _TB_H), (8, 9, 11, int(160 * a)))
                dq = ImageDraw.Draw(qat)
                matn = TB_MATN[self.til]["savol"]
                ost = TB_MATN[self.til]["yana"]
                dq.text((_TB_W // 2, _tk(600)), matn, font=sarlavha, fill=(255, 255, 255, int(255 * a)), anchor="mm")
                dq.text((_TB_W // 2, _tk(665)), ost, font=kichik, fill=_TB_SUV_CHETI + (int(220 * a),), anchor="mm")
                img = Image.alpha_composite(img.convert("RGBA"), qat).convert("RGB")
            return img

    # ------------- bezaklar: labirint raqami, kanal, obuna / layk animatsiyalari
    def _bezak(self, img, t):
        bz = self.bezak
        T = TB_MATN[self.til]
        Y0 = _tk(1150)
        qat = Image.new("RGBA", (_TB_W, _TB_H - Y0), (0, 0, 0, 0))
        d = ImageDraw.Draw(qat)
        dy = lambda y: y - Y0  # noqa: E731
        # labirint raqami (chap yuqori burchak)
        di = ImageDraw.Draw(img)
        f_r = _tb_shrift(_tk(20))
        matn_r = f"{T['labirint']} #{self.raqam}"
        en_r = di.textlength(matn_r, font=f_r)
        di.rounded_rectangle((_tk(16), _tk(16), _tk(16) + en_r + _tk(24), _tk(50)), radius=_tk(17),
                             fill=(30, 33, 40), outline=(58, 62, 70), width=2)
        di.text((_tk(28), _tk(33)), matn_r, font=f_r, fill=(150, 158, 172), anchor="lm")
        # pastki qator: kanal (logo + nomi) yoki bo'lim nomi
        cy = _tk(1252)
        f_k = _tb_shrift(_tk(21))
        if bz.get("kanal") and kanal_bor():
            nom = (KANAL["nomi"] or KANAL["user"])[:30]
            px = _tk(34)
            en_n = d.textlength(nom, font=f_k)
            x0 = (_TB_W - (px + _tk(10) + en_n)) / 2
            b_ = kanal_belgisi(px)
            qat.paste(b_, (int(x0), int(dy(cy) - px / 2)), b_)
            d.text((x0 + px + _tk(10), dy(cy)), nom, font=f_k, fill=(170, 176, 188, 255), anchor="lm")
        else:
            d.text((_TB_W // 2, dy(cy)), "Tinchlan bolajon", font=f_k, fill=(100, 106, 118, 255), anchor="mm")
        # «Obuna bo'ling» tugmasi: 2.5–7.5 s, 4.6 s da bosiladi
        if bz.get("obuna") and 2.5 <= t <= 7.6:
            kir = min(1.0, (t - 2.5) / 0.45)
            chiq = max(0.0, (t - 7.1) / 0.5)
            e = 1 - (1 - kir) ** 3
            y = _tk(1205) + (1 - e) * _tk(110) + chiq * _tk(120)
            a = int(255 * max(0.0, min(1.0, e * (1 - chiq))))
            bosildi = t >= 4.6
            pul = 1.0 + (0.06 * math.sin((t - 4.6) * 18) * max(0.0, 1 - (t - 4.6) * 3) if bosildi else 0.0)
            matn = T["obuna_ok"] if bosildi else T["obuna"]
            f_o = _tb_shrift(int(_tk(26) * pul))
            en_t = d.textlength(matn, font=f_o)
            logo = kanal_bor() and KANAL["rasm"] is not None and bz.get("kanal")
            px = _tk(54)
            w = en_t + _tk(84)
            jami = w + (px + _tk(14) if logo else 0)
            x0 = (_TB_W - jami) / 2
            if logo:
                b_ = kanal_belgisi(px).copy()
                b_.putalpha(b_.getchannel("A").point(lambda v: v * a // 255))
                qat.paste(b_, (int(x0), int(dy(y) - px / 2)), b_)
                x0 += px + _tk(14)
            h = _tk(31) * pul
            rang = (96, 100, 108, a) if bosildi else (229, 57, 53, a)
            d.rounded_rectangle((x0, dy(y) - h, x0 + w, dy(y) + h), radius=h, fill=rang)
            # qo'ng'iroqcha
            bx, by_ = x0 + _tk(30), dy(y)
            s_ = _tk(11)
            d.pieslice((bx - s_, by_ - s_ * 1.3, bx + s_, by_ + s_ * .7), 180, 360, fill=(255, 255, 255, a))
            d.polygon([(bx - s_, by_ - s_ * .3), (bx + s_, by_ - s_ * .3), (bx + s_ * 1.3, by_ + s_ * .7),
                       (bx - s_ * 1.3, by_ + s_ * .7)], fill=(255, 255, 255, a))
            d.ellipse((bx - s_ * .3, by_ + s_ * .7, bx + s_ * .3, by_ + s_ * 1.2), fill=(255, 255, 255, a))
            d.text((x0 + _tk(54), dy(y)), matn, font=f_o, fill=(255, 255, 255, a), anchor="lm")
            # bosish izi (halqa) va barmoq nuqtasi
            if 4.0 <= t <= 5.6:
                tx, ty = x0 + w * 0.62, dy(y) + _tk(6)
                if t < 4.6:
                    q = (t - 4.0) / 0.6
                    tx += (1 - q) * _tk(90); ty += (1 - q) * _tk(70)
                    d.ellipse((tx - _tk(13), ty - _tk(13), tx + _tk(13), ty + _tk(13)), fill=(255, 255, 255, 200))
                else:
                    q = (t - 4.6) / 1.0
                    r = _tk(14) + q * _tk(46)
                    d.ellipse((tx - r, ty - r, tx + r, ty + r), outline=(255, 255, 255, int(220 * (1 - q))),
                              width=_tk(3))
        # «Layk bosing»: suv chiqishga yetganda
        t0 = self.T_tola + 0.3
        if bz.get("layk") and t0 <= t <= t0 + 4.2:
            q = t - t0
            e = min(1.0, q / 0.35)
            chiq = max(0.0, (q - 3.7) / 0.5)
            a = int(255 * max(0.0, min(1.0, e * (1 - chiq))))
            bosildi = q >= 1.3
            sk = (0.6 + 0.4 * e) * (1 + (0.18 * math.sin((q - 1.3) * 16) * max(0.0, 1 - (q - 1.3) * 2.5) if bosildi else 0))
            y = dy(_tk(1205))
            matn = T["layk"]
            f_l = _tb_shrift(_tk(26))
            en_t = d.textlength(matn, font=f_l)
            w = _tk(70) + en_t + _tk(34)
            x0 = (_TB_W - w) / 2
            h = _tk(31)
            d.rounded_rectangle((x0, y - h, x0 + w, y + h), radius=h, fill=(255, 255, 255, int(a * .95)))
            # bosh barmoq (layk belgisi)
            cx, s_ = x0 + _tk(38), _tk(15) * sk
            rang = (30, 136, 229, a) if bosildi else (60, 64, 72, a)
            d.rounded_rectangle((cx - s_ * 1.1, y - s_ * .2, cx - s_ * .55, y + s_ * 1.0), radius=s_ * .15, fill=rang)
            d.rounded_rectangle((cx - s_ * .45, y - s_ * .25, cx + s_ * 1.05, y + s_ * 1.0), radius=s_ * .3, fill=rang)
            d.polygon([(cx - s_ * .45, y - s_ * .1), (cx - s_ * .05, y - s_ * 1.15), (cx + s_ * .35, y - s_ * 1.05),
                       (cx + s_ * .25, y - s_ * .25)], fill=rang)
            d.text((x0 + _tk(70), y), matn, font=f_l, fill=(40, 44, 52, a), anchor="lm")
            if bosildi:
                rr = random.Random(7)
                for j in range(7):
                    qq = (q - 1.3) * 1.1 - j * 0.06
                    if 0 < qq < 1:
                        hx = cx + rr.uniform(-_tk(40), _tk(40)) + math.sin(qq * 6 + j) * _tk(6)
                        hy = y - _tk(20) - qq * _tk(110)
                        r_ = _tk(5) + rr.uniform(0, _tk(4))
                        al = int(a * (1 - qq))
                        d.ellipse((hx - r_, hy - r_, hx, hy), fill=(239, 68, 96, al))
                        d.ellipse((hx, hy - r_, hx + r_, hy), fill=(239, 68, 96, al))
                        d.polygon([(hx - r_, hy - r_ / 2), (hx + r_, hy - r_ / 2), (hx, hy + r_ * .8)], fill=(239, 68, 96, al))
        bolak = img.crop((0, Y0, _TB_W, _TB_H)).convert("RGBA")
        img.paste(Image.alpha_composite(bolak, qat).convert("RGB"), (0, Y0))
        return img

    # ------------- ovoz: tanlangan tinch kuy + past shildirash + siyrak tomchilar
    def ovoz(self, yol, kuy=0, kuch=0.6):
        rnd = random.Random(self.raqam * 13 + 5)
        sr = _TB_SR
        n = int(self.T_oxir * sr)
        s = [0.0] * n
        kb = tinch_kuy(kuy)
        L = len(kb)
        kuch = max(0.05, min(1.0, kuch))
        for i in range(n):
            s[i] = kb[i % L] * kuch
        ich = self.fz.chiqish
        dum_ch = self.T_tola + self.oq[ich][2] * self.tau_dum
        a1 = a2 = 0.0
        g = 0.0
        for i in range(n):
            t = i / sr
            if i % 64 == 0:
                maq = 0.0
                if self.T_kirish < t < self.T_tola + 0.3: maq = 1.0
                if self.T_tola < t < dum_ch + 0.6: maq = max(maq, 0.8)
                g += 0.02 * (maq * 0.016 - g)
            x = rnd.uniform(-1, 1)
            a1 += 0.08 * (x - a1)
            a2 += 0.02 * (a1 - a2)
            s[i] += g * (a1 - a2) * 4 * (1 + 0.4 * math.sin(t * 1.7))

        def tomchi(t, f0, amp, dav=0.12, egri=0.5):
            L_ = int(dav * sr); j0 = int(t * sr)
            ph = 0.0
            for i in range(L_):
                j = j0 + i
                if j >= n: break
                x = i / L_
                ph += 2 * math.pi * f0 * (1 + egri * x) / sr
                s[j] += amp * math.sin(ph) * math.exp(-x * 5) * min(1, i / 200)
        t = 1.4
        while t < self.T_bosh:
            t += rnd.uniform(0.5, 1.4)
            tomchi(t, rnd.uniform(500, 880), rnd.uniform(0.022, 0.045))
        if self.bezak.get("obuna"):
            tomchi(4.6, 990, 0.09, 0.09, -0.3)
        if self.bezak.get("layk"):
            tomchi(self.T_tola + 1.6, 1180, 0.08, 0.09, -0.3)
        for i in range(n):
            t = i / sr
            if t < 0.6: s[i] *= t / 0.6
            if t > self.T_oxir - 1.5: s[i] *= max(0.0, (self.T_oxir - t) / 1.5)
        eng = max(1e-6, max(abs(v) for v in s))
        k_ = min(0.85 / eng, 3.0)
        wav_yoz(yol, [v * k_ for v in s], sr)


def tinch_muqova(sahna, yol):
    """Muqova: suv labirintni yarim to'ldirgan payt + katta sarlavha."""
    t = sahna.T_kirish + (sahna.T_tola - sahna.T_kirish) * 0.72
    img = sahna.kadr(t, 1).convert("RGBA")
    T = TB_MATN[sahna.til]
    qat = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(qat)
    for y in range(_tk(330)):
        d.line([(0, y), (_TB_W, y)], fill=(10, 12, 16, int(235 * (1 - y / _tk(330)) ** 0.8)))
    f1 = _tb_shrift(_tk(78))
    f2 = _tb_shrift(_tk(34))
    for dx, dy_ in ((0, _tk(5)),):
        d.text((_TB_W // 2 + dx, _tk(120) + dy_), T["muqova1"], font=f1, fill=(8, 40, 70, 255), anchor="mm")
    d.text((_TB_W // 2, _tk(120)), T["muqova1"], font=f1, fill=(120, 214, 255, 255), anchor="mm",
           stroke_width=_tk(3), stroke_fill=(10, 60, 110, 255))
    d.text((_TB_W // 2, _tk(205)), f"{T['muqova2']}  #{sahna.raqam}", font=f2, fill=(235, 240, 248, 255), anchor="mm")
    img = Image.alpha_composite(img, qat).convert("RGB")
    img.save(yol, quality=92)
    return yol


def tinch_youtube(raqam, til):
    u = f"\n\n{KANAL['user']}" if KANAL["user"] else ""
    if til == "uz":
        nomi = f"Suv labirintni to'ldiradi 💧 Tinchlantiruvchi video | Tinchlan bolajon #{raqam} #shorts"
        tavsif = ("Tinchlan bolajon 💧 Suv labirint bo'ylab sekin oqib, chuqurlarni to'ldiradi va chiqishni topadi.\n"
                  "Ko'zni dam oldiruvchi, tinchlantiruvchi video — uxlashdan oldin yoki dars oralig'ida tomosha qiling.\n"
                  f"Suv chiqishga qaysi yo'ldan borishini oldindan topa olasanmi? 👇\n\nLabirint #{raqam}\n"
                  "Musiqa va ovozlar: Bilimjon Studio (original)"
                  f"{u}\n\n#tinchlanish #suvlabirint #bolalaruchun #relax #satisfying #shorts")
        teglar = "tinchlantiruvchi video, suv labirint, bolalar uchun, relax, satisfying, water maze, uyqu oldidan"
    else:
        nomi = f"Water Fills the Maze 💧 Calm & Relaxing | Tinchlan bolajon #{raqam} #shorts"
        tavsif = ("Watch the water slowly flow through the maze, fill every pocket and find the exit 💧\n"
                  "A calm, relaxing video for kids — perfect before bedtime or between lessons.\n"
                  f"Can you guess which way the water will go? 👇\n\nMaze #{raqam}\n"
                  "Music and sounds: Bilimjon Studio (original)"
                  f"{u}\n\n#relaxing #watermaze #satisfying #calm #kids #shorts")
        teglar = "water maze, relaxing video, satisfying, calm, kids, asmr water, bedtime"
    return dict(nomi=nomi[:100], tavsif=tavsif, teglar=teglar)


def tinch_video_yarat(chiqish, raqam=1, uzunlik=50, kuy=0, til="uz", bezak=None, progress=None,
                      kanal_nomi="", kanal_user="", kanal_rasm="", musiqa=0.6):
    """Tinchlan bolajon: bitta Shorts video (suv labirint). raqam — 1..50 labirint, kuy — TINCH_KUYLAR raqami."""
    kanal_tayyorla(kanal_nomi, kanal_user, kanal_rasm)
    if til not in TB_MATN:
        til = "uz"
    if not isinstance(kuy, int) or not 0 <= kuy < len(TINCH_KUYLAR):
        kuy = random.randrange(len(TINCH_KUYLAR))
    if progress:
        progress(0, 1, "Suv yo'li hisoblanmoqda...")
    s = _TbSahna(raqam, uzunlik, til, bezak)
    if progress:
        progress(0, 1, "Musiqa va suv ovozi tayyorlanmoqda...")
    asos = os.path.splitext(chiqish)[0]
    wav = asos + "_ovoz.wav"
    s.ovoz(wav, kuy, musiqa)
    n = int(s.T_oxir * _TB_FPS)
    flags = 0x08000000 if os.name == "nt" else 0
    p = subprocess.Popen(
        [ffmpeg_topish(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{_TB_W}x{_TB_H}", "-r", str(_TB_FPS), "-i", "-", "-i", wav,
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-g", str(_TB_FPS * 2), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
         "-movflags", "+faststart", chiqish],
        stdin=subprocess.PIPE, creationflags=flags)
    try:
        for fi in range(n):
            _kadr_yoz(p, s.kadr(fi / _TB_FPS, fi).tobytes())
            if progress and fi % 30 == 0:
                progress(fi, n, f"Kadrlar {fi}/{n}")
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg videoni yoza olmadi")
    finally:
        try:
            p.stdin.close()
        except Exception:  # noqa
            pass
        try:
            os.remove(wav)
        except OSError:
            pass
    muq = tinch_muqova(s, asos + "_muqova.jpg")
    natija = [dict(yol=chiqish, turi="shorts", qism=None, davom=s.T_oxir, muqova=muq,
                   youtube=tinch_youtube(s.raqam, til))]
    if progress:
        progress(n, n, "Tayyor")
    return natija

# --- 4.6: SILLIQ SUV uslublari (Tinchlan bolajon ichida) ---
# «oval»  — oval labirint, ko'k suv tepadagi bakdan quyilib, chuqurlarni pastdan tepaga silliq to'ldiradi.
# «abc»   — to'rtburchak labirint, oltin suyuqlik; pastda A/B/C idishlar: «qaysi idishga birinchi yetadi?».
# Suv fizikasi: mayda setkada «to'ldir-to'kil» (fill-spill) tartibi — suv doim yetib boradigan eng past joyni
# to'ldiradi, bir qatordagi qo'shni kataklar birga ko'tariladi, oqim yangi joyga avval yetib boradi.
TB_USLUBLAR = [("klassik", "Klassik suv labirint", "50 ta raqamlangan labirint, suv chiqishni topadi"),
               ("oval", "Silliq suv — oval", "Suv tepadagi bakdan quyilib, labirintni pastdan tepaga to'ldiradi"),
               ("abc", "Qaysi idishga? A / B / C", "Oltin suyuqlik qaysi idishga birinchi yetishini top")]
SS_MATN = {
    "uz": dict(savol="Suyuqlik qaysi idishga\nbirinchi yetadi?", javob="Javob: {x}!\nTopdingmi?",
               muqova_oval="SUV LABIRINT", muqova_abc="QAYSI IDISH?", muqova2="Tinchlan bolajon"),
    "en": dict(savol="Which cup does it\nreach first?", javob="Answer: {x}!\nDid you get it?",
               muqova_oval="WATER MAZE", muqova_abc="WHICH CUP?", muqova2="Relax with me"),
}


class _SsSahna:
    W, H = _TB_W, _TB_H

    def __init__(self, uslub, raqam, uzunlik=45, til="uz", bezak=None):
        try:
            import numpy as np
        except ImportError:
            numpy_ornat_fonda()
            raise RuntimeError("Bu uslub uchun «numpy» kutubxonasi kerak. Dastur uni hozir o'zi o'rnatmoqda — "
                               "1-2 daqiqadan keyin qayta urinib ko'ring (internet kerak).")
        self.np = np
        self.uslub = "abc" if uslub == "abc" else "oval"
        self.raqam, self.til = int(raqam), (til if til in SS_MATN else "uz")
        self.bezak = dict(TB_BEZAK_ASL, **(bezak or {}))
        self.rnd = random.Random(self.raqam * 7919 + (17 if self.uslub == "abc" else 3))
        abc = self.uslub == "abc"
        self.MW, self.MH, self.C = (13, 16, 3) if abc else (13, 19, 3)
        self.EKS = 11 if abc else 0
        self.P = 18
        self.GW = self.MW * (self.C + 1) + 1
        self.GH = self.MH * (self.C + 1) + 1 + self.EKS
        self.OX = (self.W - self.GW * self.P) // 2
        self.OY = 300 if abc else 330
        self.tail = 5.0 if abc else 6.0
        self.SAVOL = 4.0 if abc else 0.0
        self._labirint()
        self._toldir()
        self._jadval(max(TB_UZUNLIK_MIN, min(TB_UZUNLIK_MAX, float(uzunlik))))
        self._tayyorla()

    # ---------- labirint ----------
    def _labirint(self):
        np, MW, MH, C = self.np, self.MW, self.MH, self.C
        if self.uslub == "abc":
            kat = {(i, j) for i in range(MW) for j in range(MH)}
        else:
            kat = {(i, j) for i in range(MW) for j in range(MH)
                   if ((i + .5) / MW * 2 - 1) ** 2 + ((j + .5) / MH * 2 - 1) ** 2 <= 1.08}
        kir = (MW // 2, min(j for (i, j) in kat if i == MW // 2))
        g = np.zeros((self.GH, self.GW), np.uint8)

        def och(i, j):
            x0, y0 = 1 + i * (C + 1), 1 + j * (C + 1)
            g[y0:y0 + C, x0:x0 + C] = 1
        kor, stek = {kir}, [kir]
        och(*kir)
        while stek:
            i, j = stek[-1]
            q = [(i + a, j + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))
                 if (i + a, j + b) in kat and (i + a, j + b) not in kor]
            if not q:
                stek.pop(); continue
            n = self.rnd.choice(q)
            kor.add(n); och(*n)
            x0, y0 = 1 + i * (C + 1), 1 + j * (C + 1)
            a, b = n[0] - i, n[1] - j
            if a:
                g[y0:y0 + C, (x0 + C if a > 0 else x0 - 1)] = 1
            else:
                g[(y0 + C if b > 0 else y0 - 1), x0:x0 + C] = 1
            stek.append(n)
        self.kx = 1 + kir[0] * (C + 1) + C // 2
        self.ytop = 1 + kir[1] * (C + 1)
        g[0:self.ytop, self.kx] = 1
        self.yb = MH * (C + 1)
        self.idishlar = []
        if self.uslub == "abc":
            for i in (1, MW // 2, MW - 2):
                cx = 1 + i * (C + 1) + C // 2
                g[self.yb:self.yb + 3, cx - 1:cx + 2] = 1
                g[self.yb + 3:self.yb + 9, cx - 3:cx + 4] = 1
                self.idishlar.append(cx)
        else:
            ch = (MW // 2, max(j for (i, j) in kat if i == MW // 2))
            self.chx = 1 + ch[0] * (C + 1) + C // 2
            self.chy = 1 + ch[1] * (C + 1) + C
        self.g = g

    # ---------- to'lish tartibi ----------
    def _toldir(self):
        g, GH, GW = self.g, self.GH, self.GW
        h = [list(r) for r in g.tolist()]            # 0 devor 1 bo'sh 2 suv (tez ro'yxat)
        manba = (0, self.kx)
        self.voq = []
        while True:
            ota = {manba: None}
            dq = collections.deque([manba])
            nom, eng = None, -1
            while dq:
                y, x = dq.popleft()
                hv = h[y][x]
                tay = y + 1 >= GH or h[y + 1][x] != 1
                if hv == 1 and tay and y > eng:
                    eng, nom = y, (y, x)
                qad = ((1, 0), (0, -1), (0, 1), (-1, 0)) if hv == 2 else (((1, 0), (0, -1), (0, 1)) if tay else ((1, 0),))
                for dy, dx in qad:
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < GH and 0 <= nx < GW and (ny, nx) not in ota and h[ny][nx] != 0:
                        if h[ny][nx] == 1 and dy < 0:
                            if ny > eng:
                                eng, nom = ny, (ny, nx)
                                ota[(ny, nx)] = (y, x)
                            continue
                        ota[(ny, nx)] = (y, x)
                        dq.append((ny, nx))
            if nom is None or nom[0] < self.ytop:
                break
            yo, u = [], nom
            while u is not None:
                yo.append(u); u = ota.get(u)
            yo.reverse()
            quruq = [p for p in yo if h[p[0]][p[1]] != 2]
            h[nom[0]][nom[1]] = 2
            self.voq.append((nom[0], nom[1], yo, quruq))
            if len(self.voq) % 200 == 0 and TOXTAT.is_set():
                TOXTAT.clear()
                raise Toxtatildi()
        self.golib = 0
        if self.uslub == "abc":
            for (y, x, *_r) in self.voq:
                if y >= self.yb + 1:
                    self.golib = min(range(3), key=lambda k: abs(self.idishlar[k] - x)); break

    # ---------- vaqt jadvali ----------
    def _jadval(self, uzunlik):
        V = 55.0
        bosh0 = 4.5 if self.uslub == "abc" else 3.0
        guruhlar, i, oy, ot = [], 0, [], []
        v = self.voq
        while i < len(v):
            y, x, yo, qu = v[i]
            gr = [(y, x)]
            j = i + 1
            while j < len(v) and v[j][0] == y and any(abs(v[j][1] - gx) == 1 for _, gx in gr):
                gr.append((v[j][0], v[j][1])); j += 1
            um = 0
            while um < min(len(qu), len(oy)) and qu[um] == oy[um]:
                um += 1
            uy = 0
            while uy < min(len(yo), len(ot)) and yo[uy] == ot[uy]:
                uy += 1
            yangi = len(qu) - um
            guruhlar.append((gr, yangi / V if yangi > 2 else 0.0, yo, uy))
            oy, ot = qu, yo
            i = j
        kech = sum(k for _, k, _, _ in guruhlar)
        n = sum(len(gr) for gr, *_ in guruhlar)
        dt = max(0.003, (uzunlik - self.tail - bosh0 - kech) / max(1, n))
        t, self.qat = bosh0, []
        for gr, k, yo, uy in guruhlar:
            a = t + k
            b = a + dt * len(gr)
            self.qat.append((gr, a, b, yo, t, uy))
            t = b
        self.T_tola = t
        self.T_oxir = t + self.tail
        self.idish_vaqt = {}
        if self.uslub == "abc":
            for gr, a, *_r in self.qat:
                for (y, x) in gr:
                    if y >= self.yb + 1:
                        self.idish_vaqt.setdefault(min(range(3), key=lambda q: abs(self.idishlar[q] - x)), a)

    # ---------- doimiy qatlamlar ----------
    def _tayyorla(self):
        np, W, H, P = self.np, self.W, self.H, self.P
        abc = self.uslub == "abc"
        self.suv1 = np.array((250, 196, 60) if abc else (64, 168, 240), np.float32)
        self.suv2 = np.array((214, 140, 22) if abc else (22, 104, 200), np.float32)
        self.oqim = (236, 168, 36) if abc else (52, 160, 236)
        self.yorug = (255, 236, 170) if abc else (170, 225, 255)
        yy = np.linspace(0, 1, H)[:, None, None]
        fon = np.array((14, 22, 38), np.float32) * (1 - yy) + np.array((6, 10, 20), np.float32) * yy
        fon = np.repeat(fon, W, axis=1)
        self.fon = Image.fromarray(fon.astype(np.uint8))
        g = self.g
        yaqin = np.array(Image.fromarray((g * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
        dv = (g == 0) & yaqin
        dm = Image.fromarray((dv * 255).astype(np.uint8)).resize((self.GW * P, self.GH * P), Image.NEAREST)
        dm = dm.filter(ImageFilter.GaussianBlur(3)).point(lambda v: 255 if v > 110 else 0)
        self.devor_m = Image.new("L", (W, H))
        self.devor_m.paste(dm, (self.OX, self.OY))
        nur = self.devor_m.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.35))
        self.fon.paste((120, 90, 30) if abc else (40, 90, 120), (0, 0), nur)
        yuz = np.array((70, 86, 110), np.float32) * (1 - yy) + np.array((90, 96, 116), np.float32) * yy
        self.yuz = Image.fromarray(np.repeat(yuz, W, axis=1).astype(np.uint8))
        rang = self.suv1 * (1 - yy) + self.suv2 * yy
        self.suv_rang = np.repeat(rang, W, axis=1)
        self.BX0, self.BX1, self.BY0, self.BY1 = W // 2 - 230, W // 2 + 230, 70, 250
        self.TX = self.OX + self.kx * P + P // 2

    def _maska(self, t):
        np = self.np
        m = np.zeros((self.GH * 4, self.GW * 4), np.uint8)
        for gr, a, b, *_r in self.qat:
            if t >= b:
                for (y, x) in gr:
                    m[y * 4:y * 4 + 4, x * 4:x * 4 + 4] = 255
            elif t > a:
                hh = int(round((t - a) / (b - a) * 4))
                if hh:
                    for (y, x) in gr:
                        m[y * 4 + 4 - hh:y * 4 + 4, x * 4:x * 4 + 4] = 255
                break
            else:
                break
        return m

    def _joriy(self, t):
        for gr, a, b, yo, bosh, uy in self.qat:
            if t < b:
                if t < a:
                    n = uy + int((t - bosh) / max(1e-6, a - bosh) * max(1, len(yo) - uy))
                    return yo[:max(1, n)]
                return yo
        return None

    @staticmethod
    def _silliq(nuq, k=3):
        for _ in range(k):
            if len(nuq) < 3:
                return nuq
            y_ = [nuq[0]]
            for a, b in zip(nuq, nuq[1:]):
                y_ += [(.75 * a[0] + .25 * b[0], .75 * a[1] + .25 * b[1]), (.25 * a[0] + .75 * b[0], .25 * a[1] + .75 * b[1])]
            y_.append(nuq[-1])
            nuq = y_
        return nuq

    def _yozuv(self, im, matn, alfa, yc):
        if alfa <= 0:
            return
        q = Image.new("RGBA", (self.W, self.H))
        d = ImageDraw.Draw(q)
        f = _tb_shrift(62)
        qatorlar = matn.split("\n")
        en = max(d.textlength(s_, font=f) for s_ in qatorlar)
        h_ = 74 * len(qatorlar)
        d.rounded_rectangle((self.W // 2 - en / 2 - 40, yc - 52, self.W // 2 + en / 2 + 40, yc - 52 + h_ + 30), 34,
                            fill=(10, 14, 26, int(215 * alfa)))
        for n_, s_ in enumerate(qatorlar):
            d.text((self.W // 2, yc + n_ * 74), s_, font=f, fill=(255, 255, 255, int(255 * alfa)), anchor="mm")
        im.paste(q, (0, 0), q)

    def kadr(self, t, fi=0):
        np, P, W, H = self.np, self.P, self.W, self.H
        im = self.fon.copy()
        d = ImageDraw.Draw(im)
        qol = max(0.0, 1 - t / (self.T_tola + 0.5))
        d.rounded_rectangle([self.BX0, self.BY0, self.BX1, self.BY1], 34, outline=(90, 110, 140), width=6,
                            fill=(18, 28, 46))
        if qol > 0:
            sy = self.BY1 - 8 - (self.BY1 - self.BY0 - 16) * qol
            d.rounded_rectangle([self.BX0 + 8, sy, self.BX1 - 8, self.BY1 - 8], 26, fill=self.oqim)
            d.line([(self.BX0 + 14, sy + 2), (self.BX1 - 14, sy + 2)], fill=self.yorug, width=3)
        d.rectangle([self.TX - 14, self.BY1, self.TX + 14, self.OY], fill=(58, 72, 92))
        m = self._maska(t)
        mi = Image.fromarray(m).resize((self.GW * P, self.GH * P), Image.BILINEAR)
        mi = mi.filter(ImageFilter.GaussianBlur(2.5)).point(lambda v: 255 if v > 120 else 0)
        sm = Image.new("L", (W, H))
        sm.paste(mi, (self.OX, self.OY))
        a = np.array(sm) > 0
        rang = self.suv_rang.copy()
        rang[a & ~np.roll(a, 3, axis=0)] = self.yorug
        im.paste(Image.fromarray(rang.astype(np.uint8)), (0, 0), sm)
        yo = self._joriy(t)
        if yo and qol > 0:
            g, GH = self.g, self.GH
            bolak, bolaklar = [(self.TX, self.BY1)], []
            for (y, x) in yo:
                sx, sy0 = self.OX + x * P, self.OY + y * P
                if m[y * 4 + 3, x * 4 + 2]:
                    if len(bolak) > 1:
                        bolaklar.append(bolak)
                    bolak = []
                    continue
                pas = y + 1 >= GH or g[y + 1, x] == 0 or m[min(GH * 4 - 1, y * 4 + 4), x * 4 + 2]
                if not bolak:
                    bolak = [(sx + P / 2, sy0 + P)]
                bolak.append((sx + P / 2, sy0 + (P - 4 if pas else P / 2)))
            if len(bolak) > 1:
                bolaklar.append(bolak)
            for nuq in bolaklar:
                nuq = self._silliq(nuq)
                d.line(nuq, fill=self.oqim, width=12, joint="curve")
                d.line(nuq, fill=self.yorug, width=4, joint="curve")
        im.paste(self.yuz, (0, 0), self.devor_m)
        T = SS_MATN[self.til]
        if self.uslub == "oval":
            if t > self.T_tola:
                ex, ey = self.OX + self.chx * P + P // 2, self.OY + self.chy * P
                L = min(H - ey, (t - self.T_tola) * 900)
                d.rectangle([ex - 8, ey - 2, ex + 8, ey + 2], fill=(6, 10, 20))
                d.line([(ex, ey - P), (ex, ey + L)], fill=self.oqim, width=10)
                d.line([(ex - 2, ey - P), (ex - 2, ey + L)], fill=self.yorug, width=3)
        else:
            f = _tb_shrift(60)
            for k, cx in enumerate(self.idishlar):
                x0 = self.OX + cx * P + P // 2
                y0 = self.OY + (self.yb + 10) * P + 4
                yon = k in self.idish_vaqt and t >= self.idish_vaqt[k]
                if yon:
                    nl = Image.new("L", (W, H))
                    ImageDraw.Draw(nl).rounded_rectangle([x0 - 60, y0 - 10, x0 + 60, y0 + 96], 24, fill=200)
                    im.paste((255, 200, 60), (0, 0), nl.filter(ImageFilter.GaussianBlur(22)))
                    d = ImageDraw.Draw(im)
                d.rounded_rectangle([x0 - 44, y0, x0 + 44, y0 + 84], 18, fill=(240, 175, 40) if yon else (20, 26, 40),
                                    outline=(255, 236, 170) if yon else (200, 210, 230), width=4)
                d.text((x0, y0 + 42), "ABC"[k], font=f, fill=(40, 25, 0) if yon else (235, 240, 250), anchor="mm")
            if t < self.SAVOL + 0.5:
                self._yozuv(im, T["savol"], min(1, t / 0.5, (self.SAVOL + 0.5 - t) / 0.5), 880)
            if t > self.T_tola + 0.3:
                self._yozuv(im, T["javob"].format(x="ABC"[self.golib]), min(1, (t - self.T_tola - 0.3) / 0.5), 880)
        im = _TbSahna._bezak(self, im, t)
        if t > self.T_oxir - 1.2:
            im = Image.blend(im, Image.new("RGB", (W, H)), min(1, (t - (self.T_oxir - 1.2)) / 1.2))
        return im


def silliq_youtube(uslub, raqam, til):
    if uslub != "abc":
        return tinch_youtube(raqam, til)
    u = f"\n\n{KANAL['user']}" if KANAL["user"] else ""
    if til == "uz":
        nomi = f"Suyuqlik qaysi idishga birinchi yetadi? 🍯 A, B yoki C | Tinchlan bolajon #{raqam} #shorts"
        tavsif = ("Oltin suyuqlik labirint bo'ylab oqadi. Qaysi idishga birinchi yetadi — A, B yoki C? 🤔\n"
                  "Javobingni izohda yoz, keyin videoni oxirigacha ko'r! 👇\n\n"
                  "Musiqa va ovozlar: Bilimjon Studio (original)"
                  f"{u}\n\n#labirint #topishmoq #bolalaruchun #satisfying #shorts")
        teglar = "labirint, topishmoq, bolalar uchun, satisfying, suyuqlik labirint, qaysi idish, diqqat"
    else:
        nomi = f"Which Cup Does It Reach First? 🍯 A, B or C | Tinchlan bolajon #{raqam} #shorts"
        tavsif = ("Golden liquid flows through the maze. Which cup does it reach first — A, B or C? 🤔\n"
                  "Write your guess in the comments, then watch till the end! 👇\n\n"
                  "Music and sounds: Bilimjon Studio (original)"
                  f"{u}\n\n#maze #puzzle #kids #satisfying #shorts")
        teglar = "maze, puzzle, kids, satisfying, liquid maze, which cup, brain game"
    return dict(nomi=nomi[:100], tavsif=tavsif, teglar=teglar)


def silliq_video_yarat(chiqish, uslub="oval", raqam=1, uzunlik=45, kuy=0, til="uz", bezak=None, progress=None,
                       kanal_nomi="", kanal_user="", kanal_rasm="", musiqa=0.6):
    """Tinchlan bolajon: silliq suv uslublari («oval», «abc»). raqam — labirint urug'i."""
    kanal_tayyorla(kanal_nomi, kanal_user, kanal_rasm)
    if not isinstance(kuy, int) or not 0 <= kuy < len(TINCH_KUYLAR):
        kuy = random.randrange(len(TINCH_KUYLAR))
    if progress:
        progress(0, 1, "Suv yo'li hisoblanmoqda...")
    s = _SsSahna(uslub, raqam, uzunlik, til, bezak)
    if progress:
        progress(0, 1, "Musiqa tayyorlanmoqda...")
    kuy_yol = tinch_kuy_namuna_yoli(kuy)
    n = int(s.T_oxir * _TB_FPS)
    T = s.T_oxir
    flags = 0x08000000 if os.name == "nt" else 0
    p = subprocess.Popen(
        [ffmpeg_topish(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{_TB_W}x{_TB_H}", "-r", str(_TB_FPS), "-i", "-", "-stream_loop", "-1", "-i", kuy_yol,
         "-t", f"{T:.2f}", "-af", f"volume={max(.05, musiqa):.2f},afade=t=in:d=1,afade=t=out:st={max(0, T - 2):.2f}:d=2",
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-g", str(_TB_FPS * 2), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", chiqish],
        stdin=subprocess.PIPE, creationflags=flags)
    try:
        for fi in range(n):
            _kadr_yoz(p, s.kadr(fi / _TB_FPS, fi).tobytes())
            if progress and fi % 30 == 0:
                progress(fi, n, f"Kadrlar {fi}/{n}")
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg videoni yoza olmadi")
    finally:
        try:
            p.stdin.close()
        except Exception:  # noqa
            pass
    muq = os.path.splitext(chiqish)[0] + "_muqova.jpg"
    img = s.kadr(s.T_tola * 0.62 if uslub != "abc" else s.SAVOL * 0.6, 1).convert("RGBA")
    qat = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(qat)
    M_ = SS_MATN[s.til]
    if uslub != "abc":
        d.rectangle((0, 0, _TB_W, 330), fill=(6, 10, 20, 230))
        d.text((_TB_W // 2, 140), M_["muqova_oval"], font=_tb_shrift(110), fill=(120, 214, 255, 255), anchor="mm",
               stroke_width=5, stroke_fill=(10, 60, 110, 255))
        d.text((_TB_W // 2, 250), f"{M_['muqova2']}  #{raqam}", font=_tb_shrift(50), fill=(235, 240, 248, 255),
               anchor="mm")
    img = Image.alpha_composite(img, qat).convert("RGB")
    img.save(muq, quality=92)
    natija = [dict(yol=chiqish, turi="shorts", qism=None, davom=s.T_oxir, muqova=muq,
                   youtube=silliq_youtube(uslub, raqam, s.til))]
    if progress:
        progress(n, n, "Tayyor")
    return natija


# =================================================================== TOPQIR BOLAJON
# 4.0: diqqat o'yinlari (Shorts). Ikki uslub, bir videoda bir nechta bosqich:
#   «Koptok qaysi stakanda?» — stakanlar aralashadi (oddiy, «ikki o'yin birga», 12 stakanli BOSS);
#   «Ko'zingni uzma!»       — ko'p sharchalar ichida belgilangan sharcha(lar)ni kuzatish.
# Har bir video o'z raqamidan (urug') yasaladi: ranglar, naqshlar, harakatlar, bosqichlar tartibi har safar boshqa.
# Hammasi kodda chiziladi, musiqa va ovozlar dasturda sintez qilinadi.
_QB_W, _QB_H = 1080, 1920
_QB_FPS = FPS
_QB_SR = SAMPLE_RATE
QB_USLUBLAR = [("stakan", "Koptok qaysi stakanda?", "Stakanlar aralashadi, koptokni kuzat"),
               ("sharcha", "Ko'zingni uzma!", "Sharchalar ichida belgilanganini kuzat"),
               ("aralash", "Aralash", "Ikkala o'yin navbatma-navbat"),
               ("farq", "Farqni top", "Ikki rasmdagi farqlarni 15 soniyada top")]
QB_QIYINLIK = [("oson", "Oson"), ("orta", "O'rta"), ("qiyin", "Qiyin")]
QB_BEZAK_ASL = {"obuna": True, "layk": True, "kanal": True}
QB_MATN = {
    "uz": dict(nomi="TOPQIR BOLAJON", shior="Diqqatingni sinab ko'r!", bosqich="{n}-BOSQICH", boss="BOSS BOSQICH",
               stakan_sarl="KOPTOK QAYSI STAKANDA?", sharcha_sarl="KO'ZINGNI UZMA!",
               s_oddiy="{n} ta stakan, 1 ta koptok", s_ikki="Ikkala koptokni birga kuzat",
               s_boss="{n} ta stakan, 1 ta koptok", sh_bir="{n} ta sharcha ichida belgilanganini kuzat",
               sh_ikki="Ikkita belgilangan sharchani kuzat",
               savol_s="QAYSI STAKAN?", savol_sh="QAYSI RAQAM?", savol_ikki="YUQORI? PASTKI?",
               izohga="Raqamini izohda yoz", javob_s="JAVOB: {n}-STAKAN", javob_sh="JAVOB: {n}",
               javob_ikki="YUQORI {a}  ·  PASTKI {b}", javob_ikki_sh="JAVOB: {a} VA {b}",
               topdingmi="Topdingmi?", yuqori="YUQORI", pastki="PASTKI",
               oxir1="NECHTASINI TOPDING?", oxir2="Javobingni izohda yoz!", oxir3="Yana bir bor ko'r",
               obuna="OBUNA BO'LING", obuna_ok="OBUNA BO'LINDI", layk="LAYK BOSING!",
               muqova1="TOPA OLASANMI?", muqova_s="KOPTOK QAYERDA?", muqova_sh="QAYSI SHARCHA?",
               farq_sarl="{n} TA FARQNI TOP!", vaqt_tugadi="VAQT TUGADI!", farq_topding="NECHTASINI TOPDING?",
               muqova_f="{n} TA FARQ BOR!"),
    "en": dict(nomi="TOPQIR BOLAJON", shior="Test your focus!", bosqich="LEVEL {n}", boss="BOSS LEVEL",
               stakan_sarl="WHICH CUP HAS THE BALL?", sharcha_sarl="KEEP YOUR EYES ON IT!",
               s_oddiy="{n} cups, 1 ball", s_ikki="Track both balls at once",
               s_boss="{n} cups, 1 ball", sh_bir="Track the marked one among {n}",
               sh_ikki="Track the two marked balls",
               savol_s="WHICH CUP?", savol_sh="WHICH NUMBER?", savol_ikki="TOP? BOTTOM?",
               izohga="Comment the number", javob_s="IT WAS CUP {n}", javob_sh="ANSWER: {n}",
               javob_ikki="TOP {a}  ·  BOTTOM {b}", javob_ikki_sh="ANSWER: {a} AND {b}",
               topdingmi="Did you get it?", yuqori="TOP", pastki="BOTTOM",
               oxir1="HOW MANY DID YOU GET?", oxir2="Write it in the comments!", oxir3="Watch it again",
               obuna="SUBSCRIBE", obuna_ok="SUBSCRIBED", layk="HIT LIKE!",
               muqova1="CAN YOU FIND IT?", muqova_s="WHERE IS THE BALL?", muqova_sh="WHICH BALL?",
               farq_sarl="FIND {n} DIFFERENCES!", vaqt_tugadi="TIME'S UP!", farq_topding="HOW MANY DID YOU FIND?",
               muqova_f="{n} DIFFERENCES!"),
}
# fon mavzulari: (markaz rangi, chet rangi)
_QB_FONLAR = [((112, 22, 40), (34, 6, 14)), ((18, 92, 92), (4, 28, 32)), ((84, 30, 120), (24, 8, 40)),
              ((24, 52, 120), (6, 14, 40)), ((26, 96, 52), (6, 30, 16)), ((110, 60, 18), (36, 16, 6)),
              ((40, 40, 70), (10, 10, 20)), ((120, 34, 96), (36, 8, 30)), ((14, 76, 120), (4, 20, 38))]
# stakan ranglari (asosiy rang) va naqshlari
_QB_STAKAN_RANG = [(214, 38, 48), (22, 150, 150), (240, 120, 20), (40, 100, 220), (140, 60, 210),
                   (30, 160, 70), (230, 70, 150), (220, 170, 20)]
_QB_NAQSHLAR = ["oddiy", "chiziq", "zigzag", "nuqta", "yulduz", "belbog'"]
_QB_KOPTOK = [(150, 230, 40), (255, 196, 20), (255, 90, 170), (60, 220, 255), (255, 130, 40), (255, 255, 255)]
# sharchalar: (oddiy rang, belgilangan rang)
_QB_SHARCHA = [((40, 200, 230), (255, 176, 30)), ((240, 90, 160), (120, 230, 60)), ((120, 140, 255), (255, 210, 40)),
               ((80, 220, 160), (255, 90, 90)), ((250, 250, 255), (255, 150, 30)), ((255, 140, 60), (60, 200, 255))]
# qiyinlik: stakanlar soni, harakatlar soni, bitta harakat vaqti | sharchalar soni, harakat soniyasi, tezlik
_QB_DARAJA = {
    "oson": dict(st=3, hk=6, dav=0.62, sh=12, sh_t=5.0, tez=230),
    "orta": dict(st=4, hk=9, dav=0.46, sh=18, sh_t=7.0, tez=330),
    "qiyin": dict(st=5, hk=12, dav=0.36, sh=24, sh_t=8.5, tez=430),
}


def _qb_ease(u):
    u = max(0.0, min(1.0, u))
    return 4 * u * u * u if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2


def _qb_chiq(u):
    """Tez chiqib, sekin to'xtash (ease-out back)."""
    u = max(0.0, min(1.0, u))
    c = 1.7
    return 1 + (c + 1) * (u - 1) ** 3 + c * (u - 1) ** 2


def _qb_aralash(a, b, k):
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


def _qb_och(r, k):
    return tuple(min(255, int(v + (255 - v) * k)) for v in r[:3])


def _qb_tuq(r, k):
    return tuple(int(v * (1 - k)) for v in r[:3])


def _qb_fon(markaz, chet, w=_QB_W, h=_QB_H, cy=0.42):
    """Radial gradient fon (kichik chizib kattalashtiriladi)."""
    sw, sh = 54, 96
    im = Image.new("RGB", (sw, sh))
    px = []
    for y in range(sh):
        for x in range(sw):
            dx = (x + .5) / sw - .5
            dy = ((y + .5) / sh - cy) * 1.25
            k = min(1.0, math.sqrt(dx * dx + dy * dy) * 1.55) ** 1.3
            px.append(_qb_aralash(markaz, chet, k))
    im.putdata(px)
    return im.resize((w, h), Image.BICUBIC)


_QB_SPRAYT = {}


def _qb_stakan(w, rang, naqsh):
    """Teskari qo'yilgan plastik stakan (RGBA). Balandligi ~1.08*w. Keshlanadi."""
    kalit = ("st", w, rang, naqsh)
    if kalit in _QB_SPRAYT:
        return _QB_SPRAYT[kalit]
    K = 3
    W = w * K
    H = int(w * 1.12) * K
    yt, yb = int(W * .1), int(H - W * .1)   # tepa (stakan tubi) va pastki gardish markazlari
    top_w, bot_w = W * .62, W * .98
    ety, eby = W * .09, W * .13               # ellips balandliklari (yarim)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # tana niqobi
    m = Image.new("L", (W, H), 0)
    dm = ImageDraw.Draw(m)
    dm.polygon([(W / 2 - top_w / 2, yt), (W / 2 + top_w / 2, yt), (W / 2 + bot_w / 2, yb), (W / 2 - bot_w / 2, yb)],
               fill=255)
    dm.ellipse([W / 2 - bot_w / 2, yb - eby, W / 2 + bot_w / 2, yb + eby], fill=255)
    # gorizontal yorug'lik: chapdan biroz o'ngga yaltiroq, chetlari qorong'i
    gr = Image.new("RGB", (64, 1))
    for x in range(64):
        u = (x + .5) / 64
        yaltir = math.exp(-((u - .34) / .12) ** 2)
        chet = min(1.0, abs(u - .45) * 2.1) ** 2
        k = 0.88 + 0.12 * (1 - chet) - 0.38 * chet
        c = tuple(max(0, min(255, int(v * k))) for v in rang)
        gr.putpixel((x, 0), _qb_och(c, 0.55 * yaltir))
    tana = gr.resize((W, H), Image.BILINEAR)
    # naqsh
    if naqsh != "oddiy":
        dn = ImageDraw.Draw(tana)
        och = _qb_och(rang, .78)
        if naqsh == "chiziq":
            n = 9
            for i in range(n):
                u0 = (i + .5) / n
                bx0 = W / 2 + (u0 - .5) * top_w
                bx1 = W / 2 + (u0 - .5) * bot_w * 1.02
                s0, s1 = top_w / n * .22, bot_w / n * .22
                dn.polygon([(bx0 - s0, yt), (bx0 + s0, yt), (bx1 + s1, yb + eby), (bx1 - s1, yb + eby)], fill=och)
        elif naqsh == "zigzag":
            for yy in (.42, .62):
                y0 = yt + (yb - yt) * yy
                pts = []
                for i in range(15):
                    pts.append((W * (i / 14), y0 + (W * .045 if i % 2 else -W * .045)))
                dn.line(pts, fill=(255, 214, 60), width=int(W * .03), joint="curve")
        elif naqsh == "nuqta":
            rr = random.Random(w)
            for j in range(4):
                for i in range(6):
                    x = W * (.12 + i * .16 + (j % 2) * .08)
                    y = yt + (yb - yt) * (.25 + j * .2)
                    r_ = W * .035
                    dn.ellipse([x - r_, y - r_, x + r_, y + r_], fill=och)
        elif naqsh == "yulduz":
            for j, (x, y) in enumerate(((.3, .38), (.62, .5), (.42, .72), (.75, .8), (.2, .62))):
                cx, cy, r_ = W * x, yt + (yb - yt) * y, W * .07
                dn.polygon([(cx + r_ * (1 if k % 2 == 0 else .45) * math.cos(k * math.pi / 5 - math.pi / 2),
                             cy + r_ * (1 if k % 2 == 0 else .45) * math.sin(k * math.pi / 5 - math.pi / 2))
                            for k in range(10)], fill=(255, 226, 90))
        elif naqsh == "belbog'":
            y0 = yt + (yb - yt) * .5
            dn.rectangle([0, y0 - W * .07, W, y0 + W * .07], fill=och)
            dn.rectangle([0, y0 - W * .025, W, y0 + W * .025], fill=_qb_tuq(rang, .1))
    im.paste(tana, (0, 0), m)
    d = ImageDraw.Draw(im)
    # pastki gardish (qalinroq halqa)
    d.ellipse([W / 2 - bot_w / 2, yb - eby, W / 2 + bot_w / 2, yb + eby], outline=_qb_och(rang, .35),
              width=int(W * .035))
    d.arc([W / 2 - bot_w / 2, yb - eby, W / 2 + bot_w / 2, yb + eby], 0, 180, fill=_qb_tuq(rang, .35),
          width=int(W * .03))
    # tepa (tubi): oq-och ellips
    d.ellipse([W / 2 - top_w / 2, yt - ety, W / 2 + top_w / 2, yt + ety], fill=(244, 240, 236),
              outline=_qb_och(rang, .5), width=int(W * .012))
    d.ellipse([W / 2 - top_w * .34, yt - ety * .62, W / 2 + top_w * .34, yt + ety * .62], fill=(255, 255, 255))
    im = im.resize((w, H // K), Image.LANCZOS)
    _QB_SPRAYT[kalit] = im
    return im


def _qb_shar(r, rang, nur=False):
    """Yaltiroq shar (RGBA), diametri 2r (+nur halqasi)."""
    kalit = ("sh", r, rang, nur)
    if kalit in _QB_SPRAYT:
        return _QB_SPRAYT[kalit]
    K = 4
    pad = int(r * 1.6) if nur else 2
    S = (2 * r + 2 * pad) * K
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    c = S / 2
    if nur:
        g = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        dg = ImageDraw.Draw(g)
        for i in range(14, 0, -1):
            rr = r * K * (1 + 1.5 * i / 14)
            dg.ellipse([c - rr, c - rr, c + rr, c + rr], fill=rang[:3] + (int(120 * (1 - i / 14) ** 1.6),))
        im = Image.alpha_composite(im, g.filter(ImageFilter.GaussianBlur(r * K * .25)))
    d = ImageDraw.Draw(im)
    R_ = r * K
    for i in range(24):
        k = i / 23
        rr = R_ * (1 - k * .72)
        ox, oy = -R_ * .32 * k, -R_ * .36 * k
        d.ellipse([c + ox - rr, c + oy - rr, c + ox + rr, c + oy + rr],
                  fill=_qb_och(_qb_tuq(rang, .38 * (1 - k)), .5 * k ** 2))
    hx, hy, hr = c - R_ * .38, c - R_ * .42, R_ * .2
    d.ellipse([hx - hr, hy - hr * .8, hx + hr, hy + hr * .8], fill=(255, 255, 255, 230))
    im = im.resize((S // K, S // K), Image.LANCZOS)
    _QB_SPRAYT[kalit] = im
    return im


def _qb_soya(w):
    kalit = ("soya", w)
    if kalit not in _QB_SPRAYT:
        h = max(8, int(w * .28))
        im = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse([20, 20, 20 + w, 20 + h], fill=(0, 0, 0, 120))
        _QB_SPRAYT[kalit] = im.filter(ImageFilter.GaussianBlur(9))
    return _QB_SPRAYT[kalit]


def _qb_matn(d, xy, matn, olcham, rang=(255, 255, 255), alfa=255, soya=True, chiziq=0, chiziq_rang=(0, 0, 0)):
    f = shrift(olcham)
    if soya:
        d.text((xy[0], xy[1] + max(2, olcham // 14)), matn, font=f, fill=(0, 0, 0, int(alfa * .45)), anchor="mm")
    d.text(xy, matn, font=f, fill=tuple(rang[:3]) + (alfa,), anchor="mm",
           stroke_width=chiziq, stroke_fill=tuple(chiziq_rang[:3]) + (alfa,))


def _qb_sigdir(d, matn, olcham, eng):
    """Matn eng-dan oshmasin: shrift o'lchamini kichraytiradi."""
    while olcham > 20 and d.textlength(matn, font=shrift(olcham)) > eng:
        olcham -= 2
    return olcham


# ---------------------------------------------------------------- bosqichlar
class _QbStakanBosqich:
    """Stakan o'yini: tur = 'oddiy' | 'ikki' | 'boss'."""
    def __init__(self, tur, daraja, rnd, nomer, til, bosh_t):
        self.tur, self.rnd, self.nomer, self.til = tur, rnd, nomer, til
        D = _QB_DARAJA[daraja]
        T = QB_MATN[til]
        self.bosh = bosh_t
        fon_i = rnd.sample(range(len(_QB_FONLAR)), 2)
        self.fon = _QB_FONLAR[fon_i[0]]
        self.fon2 = _QB_FONLAR[fon_i[1]]
        rang_i = rnd.sample(range(len(_QB_STAKAN_RANG)), 2)
        naqsh = rnd.sample(_QB_NAQSHLAR, 2)
        self.cups = []          # har bir stakan: dict(spr, guruh)
        self.slotlar = []       # boshlang'ich joylar
        if tur == "oddiy":
            n = D["st"]
            w = {3: 230, 4: 196, 5: 172}[n]
            gap = min(250, 960 // n) if n > 3 else 290
            y = 1010
            xs = [_QB_W / 2 + (i - (n - 1) / 2) * gap for i in range(n)]
            self.slotlar = [(x, y) for x in xs]
            guruhlar = [0] * n
            self.sarlavha2 = T["s_oddiy"].format(n=n)
            hk, dav = D["hk"], D["dav"]
        elif tur == "ikki":
            n = 6
            w = 200
            gap = 290
            self.slotlar = [(_QB_W / 2 + (i % 3 - 1) * gap, 770 if i < 3 else 1290) for i in range(6)]
            guruhlar = [0, 0, 0, 1, 1, 1]
            self.sarlavha2 = T["s_ikki"]
            hk, dav = max(6, D["hk"] - 2), D["dav"] * 1.05
        else:
            n = 12
            w = 150
            self.slotlar = [(_QB_W / 2 + (i % 3 - 1) * 250, 560 + (i // 3) * 235) for i in range(12)]
            guruhlar = [0] * 12
            self.sarlavha2 = T["s_boss"].format(n=n)
            hk, dav = 0, D["dav"] * 1.15
        self.w = w
        self.spr = [_qb_stakan(w, _QB_STAKAN_RANG[rang_i[g]], naqsh[g]) for g in (0, 1)]
        self.cups = [dict(g=g) for g in guruhlar]
        self.h = self.spr[0].height
        kop = rnd.sample(range(len(_QB_KOPTOK)), 2)
        self.koptok_rang = [_QB_KOPTOK[kop[0]], _QB_KOPTOK[kop[1]]]
        self.r = int(w * .17)
        # koptok qaysi stakan ostida (har guruhda bittadan)
        if tur == "ikki":
            self.koptok = [rnd.randrange(3), 3 + rnd.randrange(3)]
        else:
            self.koptok = [rnd.randrange(n)]
        # vaqt jadvali
        t = 0.0
        self.t_kir = (t, t + 0.5)                        # stakanlar tushib keladi
        self.t_kor = (0.7, 2.3)                          # koptok ko'rsatiladi (stakan ko'tariladi)
        self.t_sanoq = (2.4, 3.6)                        # 3-2-1
        t = 3.7
        self.segmentlar = []                              # (t0, t1, {cup: (tur, params)})
        joy = list(range(n))                              # joy[cup] = hozirgi joy raqami (slot)
        self.joy_pos = {i: self.slotlar[i] for i in range(n)}
        if tur == "boss":
            t = self._boss_harakatlar(t, dav, joy)
        else:
            t = self._oddiy_harakatlar(t, hk, dav, joy, tur)
        self.t_harakat_oxir = t
        self.t_savol = (t + 0.35, t + 0.35 + 3.6)
        self.t_javob = (self.t_savol[1], self.t_savol[1] + 2.7)
        self.davom = self.t_javob[1] + 0.3
        self.joy = joy
        # javob: stakanlar oxirgi joyiga ko'ra raqamlanadi (o'qish tartibida, har guruh alohida 1..)
        self.raqam = {}
        for g in set(guruhlar):
            cs = [c for c in range(n) if self.cups[c]["g"] == g]
            cs.sort(key=lambda c: (round(self.slotlar[joy[c]][1]), self.slotlar[joy[c]][0]))
            for i, c in enumerate(cs):
                self.raqam[c] = i + 1
        self.javob = [self.raqam[k] for k in self.koptok]
        T_ = QB_MATN[til]
        if tur == "ikki":
            self.savol = T_["savol_ikki"]
            self.javob_matn = T_["javob_ikki"].format(a=self.javob[0], b=self.javob[1])
        else:
            self.savol = T_["savol_s"]
            self.javob_matn = T_["javob_s"].format(n=self.javob[0])
        self.zarblar = [(s[0], s[1] - s[0]) for s in self.segmentlar]

    # --- harakatlar
    def _yoy(self, t0, t1, juftlar, joy, kuch=1.0):
        """juftlar: [(cup, yangi_joy, yoy_ishorasi)] — bir vaqtda harakat."""
        ish = {}
        for c, yj, ish_ in juftlar:
            x0, y0 = self.slotlar[joy[c]]
            x1, y1 = self.slotlar[yj]
            dist = math.hypot(x1 - x0, y1 - y0)
            ish[c] = ("yoy", (x0, y0, x1, y1, ish_ * (55 + dist * .28) * kuch))
        for c, yj, _ in juftlar:
            joy[c] = yj
        self.segmentlar.append((t0, t1, ish))

    def _oddiy_harakatlar(self, t, hk, dav, joy, tur):
        rnd = self.rnd
        n = len(joy)
        guruhlar = sorted(set(c["g"] for c in self.cups))
        for k in range(hk):
            juftlar = []
            for g in guruhlar:
                cs = [c for c in range(n) if self.cups[c]["g"] == g]
                if tur == "ikki" and rnd.random() < 0.18:
                    continue                                   # ba'zan faqat bitta o'yin harakatlanadi
                kop = [kk for kk in self.koptok if self.cups[kk]["g"] == g][0]
                tanlov = rnd.random()
                if len(cs) >= 3 and tanlov < 0.22:
                    uch = rnd.sample(cs, 3)
                    if kop not in uch and rnd.random() < .6:
                        uch[0] = kop
                    jj = [joy[c] for c in uch]
                    yon = 1 if rnd.random() < .5 else -1
                    for i, c in enumerate(uch):
                        juftlar.append((c, jj[(i + 1) % 3], yon * (1 if i % 2 == 0 else -1)))
                elif len(cs) >= 4 and tanlov < 0.4:
                    a, b, c_, d_ = rnd.sample(cs, 4)
                    for x, y in ((a, b), (c_, d_)):
                        s_ = 1 if rnd.random() < .5 else -1
                        jx, jy = joy[x], joy[y]
                        juftlar += [(x, jy, s_), (y, jx, -s_)]
                else:
                    a = kop if rnd.random() < .55 else rnd.choice(cs)
                    b = rnd.choice([c for c in cs if c != a])
                    s_ = 1 if rnd.random() < .5 else -1
                    ja, jb = joy[a], joy[b]
                    juftlar += [(a, jb, s_), (b, ja, -s_)]
            if not juftlar:
                continue
            d_ = dav * rnd.uniform(.9, 1.15) * (1.25 if k == 0 else 1.0)
            self._yoy(t, t + d_, juftlar, joy)
            t += d_ + rnd.uniform(.04, .16)
        return t

    def _boss_harakatlar(self, t, dav, joy):
        rnd = self.rnd
        n = 12
        cx, cy = _QB_W / 2, sum(p[1] for p in self.slotlar) / n
        rad = 360
        rejalar = ["juft", "juft", "aylana", "juft", "qator", "juft", "aylana", "juft"]
        rnd.shuffle(rejalar)
        for nom in rejalar:
            if nom == "juft":
                cs = rnd.sample(range(n), rnd.choice((4, 6)))
                if self.koptok[0] not in cs and rnd.random() < .6:
                    cs[0] = self.koptok[0]
                juftlar = []
                for i in range(0, len(cs), 2):
                    a, b = cs[i], cs[i + 1]
                    s_ = 1 if rnd.random() < .5 else -1
                    juftlar += [(a, joy[b], s_), (b, joy[a], -s_)]
                self._yoy(t, t + dav, juftlar, joy, .6)
                t += dav + .1
            elif nom == "qator":
                r_ = rnd.randrange(4)
                cs = [c for c in range(n) if joy[c] // 3 == r_]
                yon = rnd.choice((1, 2))
                self._yoy(t, t + dav * 1.1, [(c, r_ * 3 + (joy[c] % 3 + yon) % 3, 1) for c in cs], joy, .5)
                t += dav * 1.1 + .1
            else:
                # aylana: hamma stakan aylanaga chiqadi, aylanadi, qaytib joylashadi
                tartib = sorted(range(n), key=lambda c: math.atan2(self.slotlar[joy[c]][1] - cy,
                                                                    self.slotlar[joy[c]][0] - cx))
                bosh_a = {c: -math.pi + (i + .5) * 2 * math.pi / n for i, c in enumerate(tartib)}
                d1 = .75
                ish = {}
                for c in range(n):
                    x0, y0 = self.slotlar[joy[c]]
                    ish[c] = ("toʻgʻri", (x0, y0, cx + rad * math.cos(bosh_a[c]), cy + rad * .95 * math.sin(bosh_a[c])))
                self.segmentlar.append((t, t + d1, ish))
                t += d1 + .08
                qadam = rnd.choice((2, 3, 4, 5, -2, -3, -4))
                d2 = .45 + abs(qadam) * .22
                ish = {}
                for c in range(n):
                    ish[c] = ("aylana", (cx, cy, rad, bosh_a[c], bosh_a[c] + qadam * 2 * math.pi / n))
                self.segmentlar.append((t, t + d2, ish))
                t += d2 + .08
                # qaytish: aylanadagi o'rniga mos grid joyiga
                grid_tartib = sorted(range(n), key=lambda j: math.atan2(self.slotlar[j][1] - cy,
                                                                        self.slotlar[j][0] - cx))
                ish = {}
                yangi = {}
                for i, c in enumerate(tartib):
                    yi = (i + qadam) % n
                    a = bosh_a[c] + qadam * 2 * math.pi / n
                    x0, y0 = cx + rad * math.cos(a), cy + rad * .95 * math.sin(a)
                    yj = grid_tartib[yi]
                    ish[c] = ("toʻgʻri", (x0, y0) + tuple(self.slotlar[yj]))
                    yangi[c] = yj
                self.segmentlar.append((t, t + d1, ish))
                for c in yangi:
                    joy[c] = yangi[c]
                t += d1 + .12
        return t

    def pos(self, c, t):
        p = self.slotlar[c]
        for t0, t1, ish in self.segmentlar:
            if t0 > t:
                break
            if c not in ish:
                continue
            tur, pr = ish[c]
            u = _qb_ease((t - t0) / (t1 - t0)) if t < t1 else 1.0
            if tur == "yoy":
                x0, y0, x1, y1, h = pr
                dx, dy = x1 - x0, y1 - y0
                L = math.hypot(dx, dy) or 1
                nx, ny = -dy / L, dx / L
                b = math.sin(math.pi * u) * h
                p = (x0 + dx * u + nx * b, y0 + dy * u + ny * b)
            elif tur == "aylana":
                cx, cy, r, a0, a1 = pr
                a = a0 + (a1 - a0) * u
                p = (cx + r * math.cos(a), cy + r * .95 * math.sin(a))
            else:
                x0, y0, x1, y1 = pr
                p = (x0 + (x1 - x0) * u, y0 + (y1 - y0) * u)
        return p

    def asos(self):
        """Bosqich foni (sarlavhasiz)."""
        if self.tur == "ikki":
            a = _qb_fon(*self.fon, h=_QB_H, cy=.38)
            b = _qb_fon(*self.fon2, h=_QB_H, cy=.66)
            m = Image.new("L", (_QB_W, _QB_H), 0)
            ImageDraw.Draw(m).rectangle([0, 1030, _QB_W, _QB_H], fill=255)
            a.paste(b, (0, 0), m)
            d = ImageDraw.Draw(a)
            d.line([(0, 1030), (_QB_W, 1030)], fill=(255, 255, 255), width=3)
            return a
        return _qb_fon(*self.fon)

    def chiz(self, img, d, t, T):
        """t — bosqich ichidagi vaqt."""
        n = len(self.cups)
        kir = _qb_chiq((t - self.t_kir[0]) / (self.t_kir[1] - self.t_kir[0]))
        # ko'tarilish (0..1) har stakan uchun
        lift = {}
        k0, k1 = self.t_kor
        if k0 <= t <= k1:
            u = (t - k0) / (k1 - k0)
            l_ = _qb_ease(u / .3) if u < .3 else (1.0 if u < .7 else 1 - _qb_ease((u - .7) / .3))
            for k in self.koptok:
                lift[k] = l_
        j0, j1 = self.t_javob
        if t >= j0:
            l_ = _qb_ease((t - j0) / .45)
            for k in self.koptok:
                lift[k] = l_
        pozlar = []
        for c in range(n):
            x, y = self.pos(c, t)
            pozlar.append((y, c, x))
        pozlar.sort()
        # soyalar
        for y, c, x in pozlar:
            s_ = _qb_soya(int(self.w * 1.02))
            img.paste(s_, (int(x - s_.width / 2), int(y + self.h * .42 - s_.height / 2)), s_)
        # koptoklar (stakan ostida; faqat ko'tarilganda ko'rinadi)
        for gi, k in enumerate(self.koptok):
            if lift.get(k, 0) > 0.02:
                x, y = self.pos(k, t)
                nur = t >= j0
                sh = _qb_shar(self.r, self.koptok_rang[gi], nur=nur)
                img.paste(sh, (int(x - sh.width / 2), int(y + self.h * .5 - self.r * 1.05 - sh.height / 2)), sh)
        for y, c, x in pozlar:
            spr = self.spr[self.cups[c]["g"]]
            dy = -lift.get(c, 0) * self.h * .62 - (1 - kir) * (_QB_H * .5 + c * 40)
            if kir < 1:
                pass
            img.paste(spr, (int(x - spr.width / 2), int(y - spr.height / 2 + dy)), spr)
        # savol: stakanlarda raqam
        s0, s1 = self.t_savol
        if t >= s0:
            for y, c, x in pozlar:
                a = min(1.0, (t - s0 - c * .04) / .25)
                if a <= 0:
                    continue
                dy = -lift.get(c, 0) * self.h * .62
                sk = _qb_chiq(a)
                _qb_matn(d, (x, y + dy + self.h * .12), str(self.raqam[c]), int(self.w * .3 * (.6 + .4 * sk)),
                         rang=(255, 255, 255), alfa=int(255 * a), soya=False, chiziq=max(3, self.w // 40),
                         chiziq_rang=(30, 20, 30))
        if self.tur == "ikki":
            for yy, nom in ((560, T["yuqori"]), (1090, T["pastki"])):
                d.rounded_rectangle([40, yy - 26, 40 + d.textlength(nom, font=shrift(30)) + 36, yy + 26], radius=26,
                                    fill=(0, 0, 0, 90))
                d.text((58, yy), nom, font=shrift(30), fill=(255, 255, 255, 200), anchor="lm")

    def joy_y_past(self):
        return max(p[1] for p in self.slotlar) + self.h * .6


class _QbSharchaBosqich:
    """«Ko'zingni uzma!»: tur = 'bir' (bitta nishon) | 'ikki' (ikkita nishon)."""
    def __init__(self, tur, daraja, rnd, nomer, til, bosh_t, boss=False):
        self.tur, self.rnd, self.til = tur, rnd, til
        D = _QB_DARAJA[daraja]
        T = QB_MATN[til]
        self.bosh = bosh_t
        self.fon = rnd.choice(_QB_FONLAR)
        self.fon = (_qb_tuq(self.fon[0], .55), _qb_tuq(self.fon[1], .6))
        self.rang, self.nrang = rnd.choice(_QB_SHARCHA)
        n = D["sh"] + (8 if boss else 0)
        if tur == "ikki":
            n = max(n, 16)
        self.n = n
        self.shakl = rnd.choice(("kvadrat", "kvadrat", "doira"))
        self.qx0, self.qy0, self.qx1, self.qy1 = 90, 470, _QB_W - 90, 1370
        self.r = 30 if n <= 14 else 27 if n <= 22 else 24
        self.sarlavha2 = T["sh_ikki"] if tur == "ikki" else T["sh_bir"].format(n=n)
        # boshlang'ich panjara
        cols = int(math.ceil(math.sqrt(n)))
        rows = int(math.ceil(n / cols))
        cx, cy = (self.qx0 + self.qx1) / 2, (self.qy0 + self.qy1) / 2
        qad = min((self.qx1 - self.qx0) / (cols + .6), (self.qy1 - self.qy0) / (rows + .6), 150)
        if self.shakl == "doira":
            qad *= .78
        p = []
        for i in range(n):
            rr, cc = divmod(i, cols)
            qator_n = min(cols, n - rr * cols)
            p.append([cx + (cc - (qator_n - 1) / 2) * qad, cy + (rr - (rows - 1) / 2) * qad])
        self.nishon = rnd.sample(range(n), 2 if tur == "ikki" else 1)
        self.t_kor = (0.3, 2.9)
        self.t_sanoq = (1.6, 2.9)
        hv = D["sh_t"] + (1.5 if boss else 0)
        self.t_harakat = (3.0, 3.0 + hv)
        self.t_savol = (self.t_harakat[1] + .3, self.t_harakat[1] + .3 + 3.6)
        self.t_javob = (self.t_savol[1], self.t_savol[1] + 2.7)
        self.davom = self.t_javob[1] + .3
        # harakatni oldindan hisoblash (60 kadr/s)
        tez = D["tez"] * (1.12 if boss else 1.0)
        v = []
        for i in range(n):
            a = rnd.uniform(0, 2 * math.pi)
            v.append([math.cos(a) * tez, math.sin(a) * tez])
        dt = 1 / _QB_FPS
        kadrlar = int(hv * _QB_FPS) + 2
        self.yollar = []
        r2 = (2 * self.r + 2) ** 2
        for f in range(kadrlar):
            u = f / max(1, kadrlar - 1)
            kk = min(1.0, u / .12) * min(1.0, (1 - u) / .12)     # sekin boshlanib, sekin to'xtaydi
            kk = kk * kk * (3 - 2 * kk)
            for i in range(n):
                if rnd.random() < .02:                            # ba'zan yo'nalishini biroz o'zgartiradi
                    a = math.atan2(v[i][1], v[i][0]) + rnd.uniform(-.8, .8)
                    s_ = math.hypot(*v[i])
                    v[i] = [math.cos(a) * s_, math.sin(a) * s_]
                p[i][0] += v[i][0] * dt * kk
                p[i][1] += v[i][1] * dt * kk
                self._devor(p[i], v[i])
            for i in range(n):
                for j in range(i + 1, n):
                    dx, dy = p[j][0] - p[i][0], p[j][1] - p[i][1]
                    q = dx * dx + dy * dy
                    if 1e-6 < q < r2:
                        L = math.sqrt(q)
                        nx, ny = dx / L, dy / L
                        ust = (2 * self.r + 2 - L) / 2
                        p[i][0] -= nx * ust; p[i][1] -= ny * ust
                        p[j][0] += nx * ust; p[j][1] += ny * ust
                        vi = v[i][0] * nx + v[i][1] * ny
                        vj = v[j][0] * nx + v[j][1] * ny
                        if vi - vj > 0:
                            v[i][0] += (vj - vi) * nx; v[i][1] += (vj - vi) * ny
                            v[j][0] += (vi - vj) * nx; v[j][1] += (vi - vj) * ny
            self.yollar.append([tuple(q_) for q_ in p])
        # raqamlash: o'qish tartibida (qatorlar bo'yicha)
        oxir = self.yollar[-1]
        qat_h = self.r * 3
        tartib = sorted(range(n), key=lambda i: (int((oxir[i][1] - self.qy0) // qat_h), oxir[i][0]))
        self.raqam = {i: k + 1 for k, i in enumerate(tartib)}
        self.javob = sorted(self.raqam[i] for i in self.nishon)
        if tur == "ikki":
            self.savol = T["savol_sh"]
            self.javob_matn = T["javob_ikki_sh"].format(a=self.javob[0], b=self.javob[1])
        else:
            self.savol = T["savol_sh"]
            self.javob_matn = T["javob_sh"].format(n=self.javob[0])
        self.zarblar = []

    def _devor(self, p, v):
        r = self.r
        if self.shakl == "doira":
            cx, cy = (self.qx0 + self.qx1) / 2, (self.qy0 + self.qy1) / 2
            R_ = (self.qx1 - self.qx0) / 2 - r
            dx, dy = p[0] - cx, p[1] - cy
            L = math.hypot(dx, dy)
            if L > R_:
                nx, ny = dx / L, dy / L
                p[0], p[1] = cx + nx * R_, cy + ny * R_
                vn = v[0] * nx + v[1] * ny
                if vn > 0:
                    v[0] -= 2 * vn * nx; v[1] -= 2 * vn * ny
            return
        if p[0] < self.qx0 + r: p[0] = self.qx0 + r; v[0] = abs(v[0])
        if p[0] > self.qx1 - r: p[0] = self.qx1 - r; v[0] = -abs(v[0])
        if p[1] < self.qy0 + r: p[1] = self.qy0 + r; v[1] = abs(v[1])
        if p[1] > self.qy1 - r: p[1] = self.qy1 - r; v[1] = -abs(v[1])

    def pozlar(self, t):
        h0, h1 = self.t_harakat
        if t <= h0:
            return self.yollar[0]
        f = min(len(self.yollar) - 1, int((t - h0) * _QB_FPS))
        return self.yollar[f]

    def asos(self):
        im = _qb_fon(*self.fon)
        d = ImageDraw.Draw(im)
        chiz_r = _qb_och(self.rang, .1)
        if self.shakl == "doira":
            d.ellipse([self.qx0, self.qy0, self.qx1, self.qy1], outline=chiz_r + (0,), width=3)
            d.ellipse([self.qx0, self.qy0, self.qx1, self.qy1], outline=_qb_tuq(chiz_r, .45), width=3)
        else:
            d.rectangle([self.qx0, self.qy0, self.qx1, self.qy1], outline=_qb_tuq(chiz_r, .45), width=3)
            for x, y in ((self.qx0, self.qy0), (self.qx1, self.qy0), (self.qx0, self.qy1), (self.qx1, self.qy1)):
                d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=_qb_och(chiz_r, .3))
        return im

    def chiz(self, img, d, t, T):
        P = self.pozlar(t)
        k0, k1 = self.t_kor
        korsat = k0 <= t <= self.t_harakat[0] + .15
        javob = t >= self.t_javob[0]
        kir = min(1.0, t / .35)
        for i, (x, y) in enumerate(P):
            nishon = i in self.nishon
            a_ = min(1.0, max(0.0, (t - i * .015) / .3))
            if a_ <= 0:
                continue
            if nishon and (korsat or javob):
                sh = _qb_shar(self.r, self.nrang, nur=True)
            else:
                sh = _qb_shar(self.r, self.rang)
            img.paste(sh, (int(x - sh.width / 2), int(y - sh.height / 2 + (1 - _qb_chiq(a_)) * 40)), sh)
            if nishon and (korsat or javob):
                pul = 1 + .12 * math.sin(t * 9)
                rr = self.r * 1.45 * pul
                d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=self.nrang + (230,), width=4)
        s0 = self.t_savol[0]
        if t >= s0:
            for i, (x, y) in enumerate(P):
                a = min(1.0, (t - s0 - self.raqam[i] * .02) / .25)
                if a > 0:
                    d.text((x, y + 1), str(self.raqam[i]), font=shrift(int(self.r * .95)),
                           fill=(20, 24, 40, int(255 * a)), anchor="mm")
        del kir

    def joy_y_past(self):
        return self.qy1 + 10


# ---------------------------------------------------------------- «Farqni top» (4.1)
# Ikki rasm (tepada va pastda), ular orasida 4–6 ta farq. 15 soniyada topish kerak, keyin farqlar doira bilan
# birma-bir ko'rsatiladi. Rasmlar har safar kodda yangidan yig'iladi: 6 ta mavzu (bog', dengiz tubi, koinot,
# shahar, oshxona, qish); ob'ektlar joyi, rangi, detallari va qaysi farq bo'lishi video raqamidan (urug') tanlanadi.
_FQ_PW, _FQ_PH = 1000, 640                 # bitta rasm o'lchami
_FQ_K = 2                                  # sifat uchun 2 baravar katta chizib, keyin kichraytiriladi
_FQ_X0 = (_QB_W - _FQ_PW) // 2
_FQ_YA, _FQ_YB = 335, 995                  # tepa va pastki rasmlar
_FQ_VAQT = 15.0                            # topish uchun vaqt (soniya)
_FQ_CHIZ = (52, 38, 56)                    # kontur rangi
_FQ_RANGLAR = [(232, 60, 70), (247, 140, 40), (252, 206, 40), (80, 180, 80), (30, 175, 160), (60, 130, 230),
               (150, 90, 210), (240, 110, 170), (150, 95, 55), (250, 250, 250)]
_FQ_YASHIL = [(80, 180, 80), (60, 160, 90), (110, 190, 70), (240, 150, 40), (200, 80, 60)]
FQ_MAVZULAR = ["bog", "dengiz", "koinot", "shahar", "oshxona", "qish"]


def _fq_gradient(w, h, yuqori, past):
    g = Image.new("RGB", (1, 128))
    g.putdata([_qb_aralash(yuqori, past, i / 127) for i in range(128)])
    return g.resize((w, h), Image.BILINEAR)


def _fq_yulduz(cx, cy, R, r, n=5, a0=-math.pi / 2):
    return [(cx + (R if i % 2 == 0 else r) * math.cos(a0 + i * math.pi / n),
             cy + (R if i % 2 == 0 else r) * math.sin(a0 + i * math.pi / n)) for i in range(2 * n)]


def _fq_oy_nuqta(cx, cy, R, yon=1):
    """Yarim oy shakli (ikki doira farqi) nuqtalari."""
    r, dx = R * .85, R * .55
    x = (R * R - r * r + dx * dx) / (2 * dx)
    y = math.sqrt(max(0.0, R * R - x * x))
    t1, f1 = math.atan2(y, x), math.atan2(y, x - dx)
    pts = [(R * math.cos(t1 + (2 * math.pi - 2 * t1) * i / 40), R * math.sin(t1 + (2 * math.pi - 2 * t1) * i / 40))
           for i in range(41)]
    pts += [(dx + r * math.cos(2 * math.pi - f1 - (2 * math.pi - 2 * f1) * i / 40),
             r * math.sin(2 * math.pi - f1 - (2 * math.pi - 2 * f1) * i / 40)) for i in range(41)]
    return [(cx + yon * px, cy - py) for px, py in pts]


class _FqQalam:
    """Mantiqiy koordinatalarda (1000x640) chizadi, rasm esa k marta katta."""
    def __init__(self, im, k):
        self.im, self.k = im, k
        self.d = ImageDraw.Draw(im)
        self.w = 3

    def _kw(self, fill, kontur):
        if kontur:
            return dict(fill=fill, outline=_FQ_CHIZ if kontur is True else kontur, width=max(1, round(self.w * self.k)))
        return dict(fill=fill)

    def _b(self, cx, cy, rx, ry):
        k = self.k
        return [(cx - rx) * k, (cy - ry) * k, (cx + rx) * k, (cy + ry) * k]

    def ell(self, cx, cy, rx, ry, fill, kontur=True):
        self.d.ellipse(self._b(cx, cy, rx, ry), **self._kw(fill, kontur))

    def doira(self, cx, cy, r, fill, kontur=True):
        self.ell(cx, cy, r, r, fill, kontur)

    def rect(self, x0, y0, x1, y1, fill, r=0, kontur=True):
        k = self.k
        xy = [x0 * k, y0 * k, x1 * k, y1 * k]
        if r:
            self.d.rounded_rectangle(xy, radius=r * k, **self._kw(fill, kontur))
        else:
            self.d.rectangle(xy, **self._kw(fill, kontur))

    def poly(self, pts, fill, kontur=True):
        self.d.polygon([(x * self.k, y * self.k) for x, y in pts], **self._kw(fill, kontur))

    def chiziq(self, pts, rang, w):
        self.d.line([(x * self.k, y * self.k) for x, y in pts], fill=rang, width=max(1, round(w * self.k)),
                    joint="curve")

    def yoy(self, cx, cy, rx, ry, a0, a1, rang, w):
        self.d.arc(self._b(cx, cy, rx, ry), a0, a1, fill=rang, width=max(1, round(w * self.k)))

    def tilim(self, cx, cy, rx, ry, a0, a1, fill, kontur=True):
        self.d.pieslice(self._b(cx, cy, rx, ry), a0, a1, **self._kw(fill, kontur))

    def kesma(self, cx, cy, rx, ry, a0, a1, fill, kontur=True):
        self.d.chord(self._b(cx, cy, rx, ry), a0, a1, **self._kw(fill, kontur))

    def bulut(self, doiralar, fill, kontur=True):
        """Bir-biriga yopishgan doiralar (ichki konturlarsiz)."""
        for x, y, r in doiralar:
            self.doira(x, y, r, fill, kontur)
        for x, y, r in doiralar:
            self.doira(x, y, r - self.w * .95, fill, False)


# ---- ob'ektlar (x, y — langar nuqta; s — kattalik)
def _fq_quyosh(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    R = 40 * s
    if o["nur"]:
        for i in range(12):
            a = i * math.pi / 6 + .13
            q.poly([(x + (R + 4 * s) * math.cos(a - .17), y + (R + 4 * s) * math.sin(a - .17)),
                    (x + (R + 28 * s) * math.cos(a), y + (R + 28 * s) * math.sin(a)),
                    (x + (R + 4 * s) * math.cos(a + .17), y + (R + 4 * s) * math.sin(a + .17))], _qb_och(c, .25))
    q.doira(x, y, R, c)
    if o["yuz"]:
        for sx in (-1, 1):
            q.ell(x + sx * 13 * s, y - 8 * s, 4.5 * s, 6.5 * s, _FQ_CHIZ, False)
            q.doira(x + sx * 25 * s, y + 8 * s, 6 * s, (255, 150, 120), False)
        q.yoy(x, y + 2 * s, 16 * s, 14 * s, 25, 155, _FQ_CHIZ, 3.5 * s)


def _fq_bulut(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    dd = ([(-40, 8, 28), (0, -10, 38), (40, 8, 28)] if o["n"] == 3 else
          [(-54, 8, 25), (-20, -10, 33), (18, -14, 36), (54, 6, 26)])
    q.bulut([(x + a * s, y + b * s, r * s) for a, b, r in dd], o["rang"], kontur=(150, 165, 190))


def _fq_daraxt(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    q.rect(x - 11 * s, y - 84 * s, x + 11 * s, y, (140, 90, 50), r=4 * s)
    q.bulut([(x + a * s, y + b * s, r * s) for a, b, r in
             [(0, -130, 46), (-38, -102, 36), (38, -102, 36), (0, -94, 38)]], o["rang"])
    for i in range(o["meva"]):
        a, b = [(-22, -120), (20, -136), (30, -98), (-32, -92), (2, -104)][i]
        q.doira(x + a * s, y + b * s, 8 * s, o["meva_rang"])


def _fq_archa(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    q.rect(x - 9 * s, y - 32 * s, x + 9 * s, y, (130, 85, 50))
    for w, y0, y1 in ((62, -30, -92), (50, -72, -128), (36, -110, -160)):
        q.poly([(x - w * s, y + y0 * s), (x + w * s, y + y0 * s), (x, y + y1 * s)], o["rang"])
        if o["qor"]:
            k = .42
            q.poly([(x - w * k * s, y + (y1 + (y0 - y1) * k) * s), (x + w * k * s, y + (y1 + (y0 - y1) * k) * s),
                    (x, y + y1 * s)], (245, 250, 255), kontur=False)
    if o["shar"]:
        for a, b, c in ((-30, -48, (232, 60, 70)), (26, -58, (60, 130, 230)), (-12, -96, (252, 206, 40)),
                        (16, -112, (240, 110, 170))):
            q.doira(x + a * s, y + b * s, 6 * s, c)
    if o["yulduz"]:
        q.poly(_fq_yulduz(x, y - 164 * s, 16 * s, 7 * s), (252, 206, 40))


def _fq_uy(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    w, h = 74 * s, 104 * s
    if o["mori"]:
        q.rect(x + 28 * s, y - h - 78 * s, x + 50 * s, y - h - 20 * s, (170, 80, 60))
    q.rect(x - w, y - h, x + w, y, o["rang"])
    q.poly([(x - w - 16 * s, y - h + 2 * s), (x + w + 16 * s, y - h + 2 * s), (x, y - h - 82 * s)], o["tom"])
    if o["qor"]:
        k = .45
        q.poly([(x - (w + 16 * s) * k, y - h - 82 * s * (1 - k)), (x + (w + 16 * s) * k, y - h - 82 * s * (1 - k)),
                (x, y - h - 82 * s)], (245, 250, 255), kontur=False)
    q.rect(x - 17 * s, y - 58 * s, x + 17 * s, y, o["eshik"], r=4 * s)
    q.doira(x + 9 * s, y - 28 * s, 2.8 * s, (252, 206, 40), False)
    for a in ((-46, 46) if o["oyna"] == 2 else (46,)):
        b = -66
        q.rect(x + (a - 17) * s, y + (b - 17) * s, x + (a + 17) * s, y + (b + 17) * s, (170, 220, 255))
        q.chiziq([(x + a * s, y + (b - 17) * s), (x + a * s, y + (b + 17) * s)], _FQ_CHIZ, 2.5)
        q.chiziq([(x + (a - 17) * s, y + b * s), (x + (a + 17) * s, y + b * s)], _FQ_CHIZ, 2.5)


def _fq_gul(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    hy = y - 74 * s
    q.chiziq([(x, y), (x + 3 * s, y - 40 * s), (x, hy)], (60, 140, 60), 5 * s)
    if o["barg"]:
        q.poly([(x + 2 * s, y - 30 * s), (x + 18 * s, y - 48 * s), (x + 36 * s, y - 46 * s), (x + 22 * s, y - 30 * s)],
               (90, 180, 80))
    n = o["n"]
    for i in range(n):
        a = i * 2 * math.pi / n - math.pi / 2
        q.doira(x + 15 * s * math.cos(a), hy + 15 * s * math.sin(a), 12 * s, c)
    q.doira(x, hy, 10 * s, (252, 206, 40))


def _fq_kapalak(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    for sx in (-1, 1):
        q.chiziq([(x + sx * 2 * s, y - 20 * s), (x + sx * 13 * s, y - 40 * s)], _FQ_CHIZ, 2.5)
        q.doira(x + sx * 13 * s, y - 41 * s, 3.5 * s, _FQ_CHIZ, False)
        q.ell(x + sx * 16 * s, y + 14 * s, 14 * s, 12 * s, _qb_tuq(c, .15))
        q.ell(x + sx * 22 * s, y - 10 * s, 22 * s, 18 * s, c)
        if o["nuqta"]:
            q.doira(x + sx * 24 * s, y - 12 * s, 6.5 * s, (255, 255, 255), False)
    q.ell(x, y, 5 * s, 24 * s, _FQ_CHIZ, False)


def _fq_shar(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    q.chiziq([(x, y + 42 * s), (x - 8 * s, y + 68 * s), (x + 6 * s, y + 94 * s), (x - 2 * s, y + 116 * s)],
             (90, 90, 100), 2.5)
    q.poly([(x - 7 * s, y + 46 * s), (x + 7 * s, y + 46 * s), (x, y + 34 * s)], _qb_tuq(c, .1))
    q.ell(x, y, 31 * s, 39 * s, c)
    q.ell(x - 11 * s, y - 15 * s, 7 * s, 11 * s, _qb_och(c, .6), False)


def _fq_qush(q, o):
    x, y, s, c, yon = o["x"], o["y"], o["s"], o["rang"], o["yon"]
    q.poly([(x - yon * 20 * s, y), (x - yon * 46 * s, y - 14 * s), (x - yon * 44 * s, y + 10 * s)], _qb_tuq(c, .2))
    q.ell(x, y, 27 * s, 19 * s, c)
    q.poly([(x + yon * 34 * s, y - 20 * s), (x + yon * 52 * s, y - 13 * s), (x + yon * 34 * s, y - 6 * s)],
           (250, 170, 40))
    q.doira(x + yon * 24 * s, y - 14 * s, 14 * s, c)
    q.doira(x + yon * 28 * s, y - 17 * s, 3.5 * s, _FQ_CHIZ, False)
    q.ell(x - yon * 4 * s, y + 2 * s, 15 * s, 9 * s, _qb_tuq(c, .18))


def _fq_qoziqorin(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    q.rect(x - 11 * s, y - 34 * s, x + 11 * s, y, (245, 232, 205), r=6 * s)
    q.tilim(x, y - 30 * s, 38 * s, 34 * s, 180, 360, o["rang"])
    if o["nuqta"]:
        for a, b, r in ((-20, -42, 6), (2, -54, 7), (20, -40, 5)):
            q.doira(x + a * s, y + b * s, r * s, (255, 255, 255), False)


def _fq_baliq(q, o):
    x, y, s, c, yon = o["x"], o["y"], o["s"], o["rang"], o["yon"]
    q.poly([(x - yon * 36 * s, y), (x - yon * 70 * s, y - 26 * s), (x - yon * 70 * s, y + 26 * s)], _qb_tuq(c, .15))
    q.poly([(x - yon * 12 * s, y - 22 * s), (x + yon * 4 * s, y - 42 * s), (x + yon * 20 * s, y - 22 * s)],
           _qb_tuq(c, .15))
    q.ell(x, y, 46 * s, 28 * s, c)
    if o["chiziq"]:
        for dx, hh in ((-6, 24), (-24, 20)):
            q.chiziq([(x + yon * dx * s, y - hh * s), (x + yon * dx * s, y + hh * s)], _qb_och(c, .6), 7 * s)
    q.doira(x + yon * 26 * s, y - 6 * s, 8 * s, (255, 255, 255))
    q.doira(x + yon * 28 * s, y - 6 * s, 3.8 * s, _FQ_CHIZ, False)


def _fq_suvoti(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    for k in range(o["n"]):
        dx = (k - (o["n"] - 1) / 2) * 15 * s
        hh = o["h"] * s * (1 - .16 * (k % 2))
        pts = [(x + dx + 9 * s * math.sin(i * .9 + k * 1.7), y - hh * i / 8) for i in range(9)]
        q.chiziq(pts, _qb_tuq(c, .4), 14 * s)
        q.chiziq(pts, c, 8 * s)


def _fq_chiganoq(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    q.tilim(x, y - 6 * s, 38 * s, 38 * s, 180, 360, c)
    for i in range(1, 6):
        a = math.pi + i * math.pi / 6
        q.chiziq([(x, y - 6 * s), (x + 34 * s * math.cos(a), y - 6 * s + 34 * s * math.sin(a))], _qb_tuq(c, .3), 2.5)
    q.rect(x - 11 * s, y - 10 * s, x + 11 * s, y, _qb_tuq(c, .1), r=3 * s)


def _fq_dyulduz(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    a0 = o["burchak"]
    q.poly(_fq_yulduz(x, y, 34 * s, 15 * s, a0=a0), c)
    if o["nuqta"]:
        for i in range(5):
            a = a0 + i * 2 * math.pi / 5
            q.doira(x + 18 * s * math.cos(a), y + 18 * s * math.sin(a), 3.5 * s, _qb_och(c, .6), False)


def _fq_pufak(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    for a, b, r in ((0, 0, 13), (10, -26, 9), (-4, -46, 6)):
        q.doira(x + a * s, y + b * s, r * s, (190, 230, 250), kontur=(80, 150, 200))
        q.doira(x + (a - r * .35) * s, y + (b - r * .35) * s, r * .3 * s, (255, 255, 255), False)


def _fq_sandiq(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    q.rect(x - 44 * s, y - 48 * s, x + 44 * s, y, c, r=4 * s)
    q.rect(x - 46 * s, y - 72 * s, x + 46 * s, y - 46 * s, _qb_och(c, .12), r=12 * s)
    for dx in (-30, 30):
        q.rect(x + (dx - 5) * s, y - 72 * s, x + (dx + 5) * s, y, (230, 180, 40))
    if o["qulf"]:
        q.rect(x - 10 * s, y - 58 * s, x + 10 * s, y - 36 * s, (252, 206, 40), r=3 * s)
        q.doira(x, y - 47 * s, 3 * s, _FQ_CHIZ, False)


def _fq_tosh(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    q.poly([(x + a * s, y + b * s) for a, b in ((-42, 0), (-38, -22), (-16, -36), (12, -34), (34, -20), (42, 0))],
           o["rang"])
    q.ell(x - 12 * s, y - 22 * s, 9 * s, 5 * s, _qb_och(o["rang"], .3), False)


def _fq_qisqichbaqa(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    for sx in (-1, 1):
        for i in range(3):
            q.chiziq([(x + sx * 18 * s, y - 14 * s + i * 5 * s), (x + sx * 40 * s, y - 6 * s + i * 6 * s),
                      (x + sx * 46 * s, y + 4 * s + i * 4 * s)], _qb_tuq(c, .25), 4 * s)
        if o["qisqich"]:
            q.chiziq([(x + sx * 24 * s, y - 24 * s), (x + sx * 40 * s, y - 42 * s)], _qb_tuq(c, .25), 5 * s)
            q.tilim(x + sx * 44 * s, y - 50 * s, 14 * s, 13 * s, -60, 240, c)
        q.chiziq([(x + sx * 9 * s, y - 30 * s), (x + sx * 12 * s, y - 44 * s)], _FQ_CHIZ, 3)
        q.doira(x + sx * 12 * s, y - 47 * s, 5.5 * s, (255, 255, 255))
        q.doira(x + sx * 12 * s, y - 47 * s, 2.5 * s, _FQ_CHIZ, False)
    q.ell(x, y - 18 * s, 30 * s, 20 * s, c)


def _fq_sayyora(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    R = o["r"] * s
    if o["halqa"]:
        q.yoy(x, y, R * 1.75, R * .45, 180, 360, _FQ_CHIZ, 11 * s)
        q.yoy(x, y, R * 1.75, R * .45, 180, 360, o["halqa_rang"], 6 * s)
    q.doira(x, y, R, c)
    q.ell(x - R * .3, y - R * .15, R * .34, R * .18, _qb_tuq(c, .15), False)
    q.doira(x + R * .38, y + R * .36, R * .17, _qb_tuq(c, .15), False)
    if o["halqa"]:
        q.yoy(x, y, R * 1.75, R * .45, 0, 180, _FQ_CHIZ, 11 * s)
        q.yoy(x, y, R * 1.75, R * .45, 0, 180, o["halqa_rang"], 6 * s)


def _fq_raketa(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    if o["olov"]:
        q.poly([(x - 14 * s, y + 46 * s), (x + 14 * s, y + 46 * s), (x, y + 92 * s)], (250, 150, 40))
        q.poly([(x - 7 * s, y + 48 * s), (x + 7 * s, y + 48 * s), (x, y + 72 * s)], (252, 226, 80), False)
    for sx in (-1, 1):
        q.poly([(x + sx * 20 * s, y + 6 * s), (x + sx * 46 * s, y + 52 * s), (x + sx * 16 * s, y + 44 * s)], c)
    q.ell(x, y, 24 * s, 58 * s, (240, 240, 245))
    q.kesma(x, y, 24 * s, 58 * s, 232, 308, c)
    if o["oyna"]:
        q.doira(x, y - 6 * s, 12 * s, (120, 200, 250))
        q.doira(x - 4 * s, y - 10 * s, 3.5 * s, (255, 255, 255), False)


def _fq_oy(q, o):
    x, y, s, yon = o["x"], o["y"], o["s"], o["yon"]
    q.poly(_fq_oy_nuqta(x, y, 40 * s, yon), o["rang"])
    if o["yuz"]:
        q.yoy(x - yon * 24 * s, y - 8 * s, 6 * s, 5 * s, 0, 180, _FQ_CHIZ, 3)
        q.yoy(x - yon * 22 * s, y + 10 * s, 7 * s, 6 * s, 0, 180, _FQ_CHIZ, 3)


def _fq_yulduzcha(q, o):
    q.poly(_fq_yulduz(o["x"], o["y"], 19 * o["s"], 8.5 * o["s"]), o["rang"])


def _fq_likopcha(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    if o["nur"]:
        q.poly([(x - 20 * s, y + 10 * s), (x + 20 * s, y + 10 * s), (x + 48 * s, y + 96 * s), (x - 48 * s, y + 96 * s)],
               (250, 240, 160), kontur=False)
    q.tilim(x, y - 8 * s, 28 * s, 26 * s, 180, 360, (170, 225, 250))
    q.ell(x, y, 66 * s, 18 * s, c)
    q.ell(x, y - 4 * s, 40 * s, 7 * s, _qb_och(c, .3), False)
    if o["chiroq"]:
        for dx, cc in ((-44, (252, 206, 40)), (-15, (240, 110, 170)), (15, (90, 220, 120)), (44, (90, 200, 240))):
            q.doira(x + dx * s, y + 6 * s, 5 * s, cc, False)


def _fq_bino(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    w, h = o["w"] * s / 2, o["h"] * s
    if o["antenna"]:
        q.chiziq([(x + w * .4, y - h), (x + w * .4, y - h - 42 * s)], (90, 90, 100), 4 * s)
        q.doira(x + w * .4, y - h - 44 * s, 6 * s, (232, 60, 70))
    q.rect(x - w, y - h, x + w, y, c)
    q.rect(x - w - 4 * s, y - h - 8 * s, x + w + 4 * s, y - h + 4 * s, _qb_tuq(c, .25))
    cols = o["ustun"]
    rows = max(1, int((h - 70 * s) // (38 * s)))
    gx = 2 * w / cols
    for r_ in range(rows):
        for cc in range(cols):
            wx, wy = x - w + gx * (cc + .5), y - h + 30 * s + r_ * 38 * s
            yor = o["yorug"][(r_ * 5 + cc) % len(o["yorug"])]
            q.rect(wx - 10 * s, wy - 11 * s, wx + 10 * s, wy + 11 * s, (252, 226, 120) if yor else (150, 190, 230))
    q.rect(x - 13 * s, y - 32 * s, x + 13 * s, y, _qb_tuq(c, .45), r=3 * s)


def _fq_mashina(q, o):
    x, y, s, c, yon = o["x"], o["y"], o["s"], o["rang"], o["yon"]

    def P(a, b):
        return (x + yon * a * s, y + b * s)
    if o["chiroq"]:
        q.rect(x - 12 * s, y - 90 * s, x + 12 * s, y - 76 * s, (252, 206, 40), r=3 * s)
    q.poly([P(-42, -46), P(-28, -78), P(22, -78), P(44, -46)], c)
    q.poly([P(-32, -48), P(-23, -70), P(-5, -70), P(-5, -48)], (170, 220, 255))
    q.poly([P(3, -48), P(3, -70), P(18, -70), P(34, -48)], (170, 220, 255))
    q.rect(x - 72 * s, y - 50 * s, x + 72 * s, y - 16 * s, c, r=10 * s)
    q.doira(*P(64, -38), 6 * s, (252, 226, 80))
    q.rect(min(P(-72, 0)[0], P(-64, 0)[0]), y - 42 * s, max(P(-72, 0)[0], P(-64, 0)[0]), y - 32 * s, (232, 60, 70),
           kontur=False)
    for dx in (-42, 42):
        q.doira(x + dx * s, y - 14 * s, 16 * s, (50, 50, 60))
        q.doira(x + dx * s, y - 14 * s, 6 * s, (190, 190, 200), False)


def _fq_svetofor(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    q.rect(x - 5 * s, y - 150 * s, x + 5 * s, y, (110, 115, 125))
    q.rect(x - 21 * s, y - 238 * s, x + 21 * s, y - 146 * s, (50, 55, 65), r=8 * s)
    for i, (nom, rang) in enumerate((("qizil", (240, 60, 60)), ("sariq", (252, 206, 40)), ("yashil", (80, 210, 90)))):
        yy = y - 220 * s + i * 28 * s
        q.doira(x, yy, 10 * s, rang if o["yonik"] == nom else _qb_tuq(rang, .7), kontur=False)


def _fq_olma(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    q.chiziq([(x, y - 38 * s), (x + 3 * s, y - 54 * s)], (110, 70, 40), 4 * s)
    if o["barg"]:
        q.poly([(x + 3 * s, y - 50 * s), (x + 18 * s, y - 62 * s), (x + 27 * s, y - 55 * s), (x + 12 * s, y - 46 * s)],
               (90, 180, 80))
    q.ell(x, y - 22 * s, 24 * s, 22 * s, c)
    q.ell(x - 9 * s, y - 29 * s, 5 * s, 7 * s, _qb_och(c, .6), False)


def _fq_piyola(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    if o["likop"]:
        q.ell(x, y - 3 * s, 46 * s, 9 * s, (245, 245, 250))
    if o["dasta"]:
        q.yoy(x + 30 * s, y - 32 * s, 15 * s, 14 * s, -90, 90, _FQ_CHIZ, 10 * s)
        q.yoy(x + 30 * s, y - 32 * s, 15 * s, 14 * s, -88, 88, c, 5 * s)
    q.poly([(x - 32 * s, y - 56 * s), (x + 32 * s, y - 56 * s), (x + 22 * s, y - 5 * s), (x - 22 * s, y - 5 * s)], c)
    q.ell(x, y - 56 * s, 32 * s, 6 * s, _qb_tuq(c, .3))
    if o["naqsh"]:
        q.doira(x, y - 30 * s, 8 * s, _qb_och(c, .65), False)
    if o["bug"]:
        for dx in (-10, 10):
            q.chiziq([(x + dx * s, y - 68 * s), (x + (dx + 6) * s, y - 80 * s), (x + dx * s, y - 92 * s),
                      (x + (dx + 6) * s, y - 104 * s)], (205, 210, 220), 4 * s)


def _fq_choynak(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    q.poly([(x + 36 * s, y - 40 * s), (x + 66 * s, y - 70 * s), (x + 74 * s, y - 66 * s), (x + 44 * s, y - 20 * s)], c)
    q.yoy(x - 46 * s, y - 40 * s, 18 * s, 21 * s, 90, 270, _FQ_CHIZ, 10 * s)
    q.yoy(x - 46 * s, y - 40 * s, 18 * s, 21 * s, 92, 268, c, 5 * s)
    q.ell(x, y - 36 * s, 48 * s, 36 * s, c)
    q.tilim(x, y - 66 * s, 24 * s, 12 * s, 180, 360, _qb_och(c, .15))
    if o["tutqich"]:
        q.doira(x, y - 83 * s, 7 * s, _qb_och(c, .2))
    if o["nuqta"]:
        for a, b in ((-22, -40), (0, -26), (22, -40), (0, -48)):
            q.doira(x + a * s, y + b * s, 5 * s, _qb_och(c, .65), False)


def _fq_tort(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    q.ell(x, y - 3 * s, 62 * s, 10 * s, (245, 245, 250))
    q.rect(x - 50 * s, y - 44 * s, x + 50 * s, y - 6 * s, c, r=6 * s)
    q.rect(x - 38 * s, y - 78 * s, x + 38 * s, y - 44 * s, _qb_och(c, .3), r=6 * s)
    for i in range(7):
        q.doira(x - 36 * s + i * 12 * s, y - 78 * s, 6.5 * s, (255, 255, 255), False)
    if o["sham"]:
        q.rect(x - 4 * s, y - 110 * s, x + 4 * s, y - 82 * s, (90, 170, 240))
        q.ell(x, y - 118 * s, 5 * s, 9 * s, (252, 190, 40))
    if o["gilos"]:
        q.doira(x + 22 * s, y - 88 * s, 8 * s, (220, 40, 60))


def _fq_likop(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    q.ell(x, y - 8 * s, 56 * s, 14 * s, (245, 245, 250))
    pos = [(-26, -22), (0, -30), (26, -22)] if o["n"] == 3 else [(-15, -24), (15, -26)]
    for a, b in pos:
        q.doira(x + a * s, y + b * s, 16 * s, (205, 145, 75))
        for c_, d_ in ((-5, -4), (5, 2), (-1, 7)):
            q.doira(x + (a + c_) * s, y + (b + d_) * s, 2.5 * s, (100, 60, 30), False)


def _fq_guldon(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    for a, b in ((-22, -120), (0, -136), (22, -116))[:o["n"]] if o["n"] == 3 else ((-14, -124), (14, -130)):
        q.chiziq([(x, y - 60 * s), (x + a * s, y + b * s)], (60, 140, 60), 4 * s)
        for i in range(5):
            an = i * 2 * math.pi / 5
            q.doira(x + a * s + 9 * s * math.cos(an), y + b * s + 9 * s * math.sin(an), 8 * s, o["gul"])
        q.doira(x + a * s, y + b * s, 6 * s, (252, 206, 40))
    q.poly([(x - 20 * s, y - 64 * s), (x + 20 * s, y - 64 * s), (x + 30 * s, y - 30 * s), (x + 18 * s, y),
            (x - 18 * s, y), (x - 30 * s, y - 30 * s)], c)


def _fq_soat(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    R = 40 * s
    q.doira(x, y, R + 7 * s, o["rang"])
    q.doira(x, y, R, (255, 255, 255))
    for i in range(12):
        a = i * math.pi / 6
        q.chiziq([(x + R * .78 * math.cos(a), y + R * .78 * math.sin(a)), (x + R * .9 * math.cos(a),
                                                                            y + R * .9 * math.sin(a))], _FQ_CHIZ, 2.5)
    a = (o["soat"] % 12) / 12 * 2 * math.pi - math.pi / 2
    q.chiziq([(x, y), (x + R * .5 * math.cos(a), y + R * .5 * math.sin(a))], _FQ_CHIZ, 5 * s)
    q.chiziq([(x, y), (x, y - R * .75)], _FQ_CHIZ, 3.5 * s)
    q.doira(x, y, 4 * s, (232, 60, 70), False)


def _fq_ramka(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    q.rect(x - 52 * s, y - 40 * s, x + 52 * s, y + 40 * s, o["rang"])
    q.rect(x - 40 * s, y - 28 * s, x + 40 * s, y + 28 * s, (170, 220, 250))
    q.tilim(x + 4 * s, y + 28 * s, 36 * s, 26 * s, 180, 360, (90, 180, 90), False)
    if o["quyosh"]:
        q.doira(x + 24 * s, y - 12 * s, 8 * s, (252, 206, 40), False)


def _fq_qorbobo(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    oq, kn = (250, 252, 255), (120, 140, 175)
    if o["qol"]:
        for sx in (-1, 1):
            q.chiziq([(x + sx * 24 * s, y - 106 * s), (x + sx * 60 * s, y - 130 * s)], (120, 80, 50), 4 * s)
            q.chiziq([(x + sx * 48 * s, y - 122 * s), (x + sx * 52 * s, y - 140 * s)], (120, 80, 50), 3 * s)
    q.doira(x, y - 40 * s, 40 * s, oq, kontur=kn)
    q.doira(x, y - 104 * s, 30 * s, oq, kontur=kn)
    q.doira(x, y - 152 * s, 22 * s, oq, kontur=kn)
    if o["sharf"]:
        q.rect(x - 25 * s, y - 136 * s, x + 25 * s, y - 125 * s, o["sharf_rang"], r=4 * s)
        q.rect(x + 8 * s, y - 132 * s, x + 20 * s, y - 106 * s, o["sharf_rang"], r=4 * s)
    for sx in (-1, 1):
        q.doira(x + sx * 8 * s, y - 158 * s, 3 * s, _FQ_CHIZ, False)
    if o["burun"]:
        q.poly([(x, y - 153 * s), (x + 22 * s, y - 149 * s), (x, y - 145 * s)], (250, 140, 40), kontur=False)
    if o["tugma"]:
        for b in (-112, -96, -58, -36):
            q.doira(x, y + b * s, 3.5 * s, _FQ_CHIZ, False)
    if o["shlyapa"]:
        q.rect(x - 25 * s, y - 176 * s, x + 25 * s, y - 169 * s, (40, 40, 50))
        q.rect(x - 15 * s, y - 206 * s, x + 15 * s, y - 172 * s, (40, 40, 50))
        q.rect(x - 15 * s, y - 182 * s, x + 15 * s, y - 176 * s, o["sharf_rang"], kontur=False)


def _fq_qor_parcha(q, o):
    x, y, s = o["x"], o["y"], o["s"]
    for rang, w in (((120, 150, 200), 6.5), (o["rang"], 3.2)):
        for i in range(6):
            a = i * math.pi / 3 + .2
            ex, ey = x + 22 * s * math.cos(a), y + 22 * s * math.sin(a)
            q.chiziq([(x, y), (ex, ey)], rang, w * s)
            mx, my = x + 13 * s * math.cos(a), y + 13 * s * math.sin(a)
            for da in (-.7, .7):
                q.chiziq([(mx, my), (mx + 7 * s * math.cos(a + da), my + 7 * s * math.sin(a + da))], rang, w * .8 * s)


def _fq_chana(q, o):
    x, y, s, c = o["x"], o["y"], o["s"], o["rang"]
    q.chiziq([(x - 46 * s, y - 4 * s), (x + 40 * s, y - 4 * s), (x + 52 * s, y - 18 * s)], (90, 70, 60), 5 * s)
    for dx in (-30, 24):
        q.chiziq([(x + dx * s, y - 4 * s), (x + dx * s, y - 22 * s)], (90, 70, 60), 4 * s)
    q.rect(x - 44 * s, y - 34 * s, x + 40 * s, y - 20 * s, c, r=4 * s)


# tur -> chizish, quti (langar atrofida, s=1 da), o'zgaradigan ranglar, detallar, yo'nalish
_FQ_TUR = {
    "quyosh": dict(chiz=_fq_quyosh, quti=(-70, -70, 70, 70), detal={"nur": [True, False], "yuz": [True, False]}),
    "bulut": dict(chiz=_fq_bulut, quti=(-82, -52, 82, 38), detal={"n": [3, 4]}),
    "daraxt": dict(chiz=_fq_daraxt, quti=(-76, -178, 76, 0), rang={"rang": _FQ_YASHIL,
                   "meva_rang": [(232, 60, 70), (247, 140, 40), (252, 206, 40)]}, detal={"meva": [0, 3, 4, 5]}),
    "archa": dict(chiz=_fq_archa, quti=(-64, -182, 64, 0), detal={"yulduz": [True, False], "shar": [True, False]}),
    "uy": dict(chiz=_fq_uy, quti=(-92, -188, 92, 0),
               rang={"rang": [(255, 220, 150), (250, 180, 170), (190, 220, 250), (230, 200, 250), (200, 240, 190)],
                     "tom": [(220, 70, 60), (70, 110, 200), (150, 95, 55), (90, 160, 90), (150, 90, 210)],
                     "eshik": [(150, 95, 55), (60, 120, 200), (232, 60, 70), (80, 180, 80)]},
               detal={"mori": [True, False], "oyna": [1, 2]}),
    "gul": dict(chiz=_fq_gul, quti=(-30, -104, 40, 0), rang={"rang": _FQ_RANGLAR}, detal={"barg": [True, False],
                                                                                          "n": [5, 6, 8]}),
    "kapalak": dict(chiz=_fq_kapalak, quti=(-46, -46, 46, 28), rang={"rang": _FQ_RANGLAR[:8]},
                    detal={"nuqta": [True, False]}),
    "shar": dict(chiz=_fq_shar, quti=(-33, -41, 33, 118), rang={"rang": _FQ_RANGLAR[:8]}),
    "qush": dict(chiz=_fq_qush, quti=(-54, -32, 54, 22), rang={"rang": [(232, 60, 70), (60, 130, 230),
                 (252, 206, 40), (150, 90, 210), (80, 180, 80)]}, yon=True),
    "qoziqorin": dict(chiz=_fq_qoziqorin, quti=(-40, -66, 40, 0),
                      rang={"rang": [(220, 50, 50), (247, 140, 40), (150, 95, 55), (60, 130, 230)]},
                      detal={"nuqta": [True, False]}),
    "baliq": dict(chiz=_fq_baliq, quti=(-72, -44, 72, 30), rang={"rang": _FQ_RANGLAR[:8]},
                  detal={"chiziq": [True, False]}, yon=True),
    "suvoti": dict(chiz=_fq_suvoti, quti=lambda o: (-32, -o["h"] - 8, 32, 6), detal={"n": [2, 3]},
                   rang={"rang": [(60, 170, 90), (110, 200, 70), (40, 140, 130), (200, 90, 120)]}),
    "chiganoq": dict(chiz=_fq_chiganoq, quti=(-40, -46, 40, 0),
                     rang={"rang": [(250, 190, 180), (252, 226, 150), (200, 170, 240), (150, 220, 240)]}),
    "dyulduz": dict(chiz=_fq_dyulduz, quti=(-36, -36, 36, 36),
                    rang={"rang": [(250, 140, 60), (240, 90, 120), (252, 206, 40), (150, 90, 210)]},
                    detal={"nuqta": [True, False]}),
    "pufak": dict(chiz=_fq_pufak, quti=(-16, -54, 20, 16)),
    "sandiq": dict(chiz=_fq_sandiq, quti=(-48, -74, 48, 0), rang={"rang": [(150, 95, 55), (180, 60, 50),
                                                                           (60, 110, 170)]},
                   detal={"qulf": [True, False]}),
    "tosh": dict(chiz=_fq_tosh, quti=(-44, -38, 44, 2)),
    "qisqichbaqa": dict(chiz=_fq_qisqichbaqa, quti=(-60, -66, 60, 16),
                        rang={"rang": [(232, 80, 60), (247, 160, 50), (150, 90, 210)]},
                        detal={"qisqich": [True, False]}),
    "sayyora": dict(chiz=_fq_sayyora, quti=lambda o: (-o["r"] * 1.8, -o["r"] - 4, o["r"] * 1.8, o["r"] + 4),
                    rang={"rang": _FQ_RANGLAR[:8]}, detal={"halqa": [True, False]}),
    "raketa": dict(chiz=_fq_raketa, quti=(-48, -60, 48, 94), rang={"rang": [(232, 60, 70), (60, 130, 230),
                                                                            (150, 90, 210), (80, 180, 80)]},
                   detal={"oyna": [True, False], "olov": [True, False]}),
    "oy": dict(chiz=_fq_oy, quti=(-42, -42, 42, 42), detal={"yuz": [True, False]}, yon=True),
    "yulduzcha": dict(chiz=_fq_yulduzcha, quti=(-20, -20, 20, 20), rang={"rang": [(252, 226, 80), (240, 110, 170),
                                                                                  (90, 200, 240)]}),
    "likopcha": dict(chiz=_fq_likopcha, quti=lambda o: (-68, -36, 68, 98 if o["nur"] else 20),
                     rang={"rang": [(170, 175, 190), (120, 200, 150), (200, 160, 230), (247, 140, 40)]},
                     detal={"chiroq": [True, False], "nur": [True, False]}),
    "bino": dict(chiz=_fq_bino, quti=lambda o: (-o["w"] / 2 - 6, -o["h"] - 52, o["w"] / 2 + 6, 0),
                 detal={"antenna": [True, False], "ustun": [2, 3]}),
    "mashina": dict(chiz=_fq_mashina, quti=(-76, -92, 76, 2), rang={"rang": [(232, 60, 70), (60, 130, 230),
                    (252, 206, 40), (80, 180, 80), (150, 90, 210)]}, detal={"chiroq": [True, False]}, yon=True),
    "svetofor": dict(chiz=_fq_svetofor, quti=(-24, -240, 24, 0), detal={"yonik": ["qizil", "sariq", "yashil"]}),
    "olma": dict(chiz=_fq_olma, quti=(-26, -64, 30, 0), rang={"rang": [(220, 40, 50), (120, 200, 60),
                                                                      (252, 200, 40)]}, detal={"barg": [True, False]}),
    "piyola": dict(chiz=_fq_piyola, quti=(-48, -106, 50, 0), rang={"rang": _FQ_RANGLAR[:8]},
                   detal={"dasta": [True, False], "likop": [True, False], "bug": [True, False],
                          "naqsh": [True, False]}),
    "choynak": dict(chiz=_fq_choynak, quti=(-68, -92, 78, 0), rang={"rang": _FQ_RANGLAR[:8]},
                    detal={"tutqich": [True, False], "nuqta": [True, False]}),
    "tort": dict(chiz=_fq_tort, quti=(-64, -128, 64, 0), rang={"rang": [(240, 150, 180), (170, 110, 70),
                                                                       (250, 220, 150), (150, 200, 240)]},
                 detal={"sham": [True, False], "gilos": [True, False]}),
    "likop": dict(chiz=_fq_likop, quti=(-58, -48, 58, 0), detal={"n": [2, 3]}),
    "guldon": dict(chiz=_fq_guldon, quti=(-36, -148, 36, 0), rang={"rang": _FQ_RANGLAR[:8], "gul": _FQ_RANGLAR[:8]},
                   detal={"n": [2, 3]}),
    "soat": dict(chiz=_fq_soat, quti=(-48, -48, 48, 48), rang={"rang": _FQ_RANGLAR[:8]},
                 detal={"soat": [2, 3, 4, 5, 7, 8, 9, 10]}),
    "ramka": dict(chiz=_fq_ramka, quti=(-52, -40, 52, 40), rang={"rang": [(150, 95, 55), (232, 180, 60),
                                                                         (60, 130, 230), (232, 60, 70)]},
                  detal={"quyosh": [True, False]}),
    "qorbobo": dict(chiz=_fq_qorbobo, quti=(-64, -208, 64, 0), rang={"sharf_rang": _FQ_RANGLAR[:8]},
                    detal={"shlyapa": [True, False], "burun": [True, False], "tugma": [True, False],
                           "qol": [True, False], "sharf": [True, False]}),
    "qor_parcha": dict(chiz=_fq_qor_parcha, quti=(-25, -25, 25, 25)),
    "chana": dict(chiz=_fq_chana, quti=(-48, -36, 56, 0), rang={"rang": [(232, 60, 70), (60, 130, 230),
                                                                        (150, 95, 55)]}),
}


def _fq_asl(tur, rnd):
    """Ob'ektning boshlang'ich (tasodifiy) ko'rinishi."""
    ch, b = rnd.choice, lambda p=.5: rnd.random() < p
    R8 = _FQ_RANGLAR[:8]
    return {
        "quyosh": lambda: dict(rang=ch([(252, 206, 40), (250, 180, 40)]), nur=b(.8), yuz=b(.6)),
        "bulut": lambda: dict(rang=(255, 255, 255), n=ch([3, 4])),
        "daraxt": lambda: dict(rang=ch(_FQ_YASHIL[:3]), meva=ch([0, 3, 4, 4, 5]), meva_rang=ch([(232, 60, 70),
                                                                                              (247, 140, 40)])),
        "archa": lambda: dict(rang=ch([(40, 140, 80), (30, 120, 90), (60, 150, 70)]), qor=False, yulduz=b(.5),
                              shar=b(.5)),
        "uy": lambda: dict(rang=ch(_FQ_TUR["uy"]["rang"]["rang"]), tom=ch(_FQ_TUR["uy"]["rang"]["tom"]),
                           eshik=ch(_FQ_TUR["uy"]["rang"]["eshik"]), mori=b(.7), oyna=ch([1, 2, 2]), qor=False),
        "gul": lambda: dict(rang=ch([(232, 60, 70), (240, 110, 170), (150, 90, 210), (252, 206, 40), (247, 140, 40),
                                     (60, 130, 230), (250, 250, 250)]), n=ch([5, 6]), barg=b(.7)),
        "kapalak": lambda: dict(rang=ch(R8), nuqta=b(.7)),
        "shar": lambda: dict(rang=ch(R8)),
        "qush": lambda: dict(rang=ch(_FQ_TUR["qush"]["rang"]["rang"]), yon=ch([-1, 1])),
        "qoziqorin": lambda: dict(rang=ch([(220, 50, 50), (247, 140, 40)]), nuqta=b(.8)),
        "baliq": lambda: dict(rang=ch(R8), chiziq=b(.6), yon=ch([-1, 1])),
        "suvoti": lambda: dict(rang=ch([(60, 170, 90), (110, 200, 70), (40, 140, 130)]), h=rnd.uniform(110, 190),
                               n=ch([2, 3])),
        "chiganoq": lambda: dict(rang=ch(_FQ_TUR["chiganoq"]["rang"]["rang"])),
        "dyulduz": lambda: dict(rang=ch(_FQ_TUR["dyulduz"]["rang"]["rang"]), nuqta=b(.6),
                                burchak=-math.pi / 2 + rnd.uniform(-.35, .35)),
        "pufak": lambda: dict(),
        "sandiq": lambda: dict(rang=(150, 95, 55), qulf=b(.8)),
        "tosh": lambda: dict(rang=ch([(150, 150, 160), (130, 120, 115), (170, 160, 150)])),
        "qisqichbaqa": lambda: dict(rang=ch([(232, 80, 60), (247, 160, 50)]), qisqich=True),
        "sayyora": lambda: dict(rang=ch(R8), r=rnd.uniform(28, 48), halqa=b(.5),
                                halqa_rang=ch([(252, 206, 40), (240, 200, 150), (200, 220, 255)])),
        "raketa": lambda: dict(rang=ch(_FQ_TUR["raketa"]["rang"]["rang"]), oyna=True, olov=b(.75)),
        "oy": lambda: dict(rang=(252, 226, 120), yon=ch([-1, 1]), yuz=b(.6)),
        "yulduzcha": lambda: dict(rang=(252, 226, 80)),
        "likopcha": lambda: dict(rang=ch(_FQ_TUR["likopcha"]["rang"]["rang"]), chiroq=b(.8), nur=b(.4)),
        "bino": lambda: dict(rang=ch([(200, 120, 90), (120, 150, 200), (230, 200, 140), (160, 170, 180),
                                      (190, 140, 190), (120, 180, 160)]), w=rnd.uniform(96, 130),
                             h=rnd.uniform(200, 300), ustun=ch([2, 3]), antenna=b(.4),
                             yorug=[b(.4) for _ in range(17)]),
        "mashina": lambda: dict(rang=ch(_FQ_TUR["mashina"]["rang"]["rang"]), yon=ch([-1, 1]), chiroq=b(.3)),
        "svetofor": lambda: dict(yonik=ch(["qizil", "sariq", "yashil"])),
        "olma": lambda: dict(rang=ch(_FQ_TUR["olma"]["rang"]["rang"]), barg=b(.75)),
        "piyola": lambda: dict(rang=ch(R8), dasta=True, likop=b(.6), bug=b(.5), naqsh=b(.5)),
        "choynak": lambda: dict(rang=ch(R8), tutqich=True, nuqta=b(.6)),
        "tort": lambda: dict(rang=ch(_FQ_TUR["tort"]["rang"]["rang"]), sham=b(.7), gilos=b(.6)),
        "likop": lambda: dict(n=ch([2, 3])),
        "guldon": lambda: dict(rang=ch(R8), gul=ch(R8), n=ch([2, 3])),
        "soat": lambda: dict(rang=ch(R8), soat=ch([1, 2, 3, 4, 5, 7, 8, 9, 10, 11])),
        "ramka": lambda: dict(rang=ch(_FQ_TUR["ramka"]["rang"]["rang"]), quyosh=b(.8)),
        "qorbobo": lambda: dict(sharf_rang=ch(R8), shlyapa=b(.7), burun=True, tugma=b(.8), qol=b(.8), sharf=b(.8)),
        "qor_parcha": lambda: dict(rang=(255, 255, 255)),
        "chana": lambda: dict(rang=ch(_FQ_TUR["chana"]["rang"]["rang"])),
    }[tur]()


def _fq_quti(o):
    q = _FQ_TUR[o["tur"]]["quti"]
    if callable(q):
        q = q(o)
    s = o["s"]
    return (o["x"] + q[0] * s, o["y"] + q[1] * s, o["x"] + q[2] * s, o["y"] + q[3] * s)


def _fq_kesish(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / max(1.0, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))


class _FqJoy:
    """Ob'ektlarni bir-birining ustiga tushmaydigan qilib joylaydi."""
    def __init__(self, rnd):
        self.rnd, self.qutilar, self.obj = rnd, [], []

    def qoy(self, tur, xr, yr, sr, qat=1, ust=.1, **par):
        rnd = self.rnd
        for _ in range(60):
            o = dict(tur=tur, x=rnd.uniform(*xr), y=rnd.uniform(*yr), s=rnd.uniform(*sr), qat=qat)
            o.update(_fq_asl(tur, rnd))
            o.update(par)
            b = _fq_quti(o)
            if b[0] < 8 or b[2] > _FQ_PW - 8 or b[1] < 8 or b[3] > _FQ_PH - 4:
                continue
            if all(_fq_kesish(b, q) <= ust for q in self.qutilar):
                self.qutilar.append(b)
                self.obj.append(o)
                return o
        return None

    def kop(self, tur, n, *a, **k):
        for _ in range(n):
            self.qoy(tur, *a, **k)


# ---- mavzular: har biri (fon chizuvchi funksiya, ob'ektlar) qaytaradi
def _fq_m_bog(rnd):
    osmon = rnd.choice([((110, 185, 255), (205, 235, 255)), ((255, 180, 150), (255, 232, 200)),
                        ((150, 165, 255), (225, 215, 255)), ((90, 200, 230), (210, 245, 240))])
    yer = rnd.choice([((120, 200, 90), (80, 160, 70)), ((150, 210, 90), (100, 170, 60))])
    t1, t2 = rnd.uniform(150, 350), rnd.uniform(600, 850)
    yol = rnd.random() < .6
    yx = rnd.uniform(300, 700)

    def fon(k):
        im = _fq_gradient(_FQ_PW * k, _FQ_PH * k, *osmon)
        q = _FqQalam(im, k)
        q.ell(t1, 470, 400, 140, _qb_och(yer[0], .25), kontur=False)
        q.ell(t2, 480, 430, 150, _qb_och(yer[0], .12), kontur=False)
        im.paste(_fq_gradient(_FQ_PW * k, 200 * k, *yer), (0, 440 * k))
        if yol:
            q.poly([(yx - 30, 440), (yx + 30, 440), (yx + 120, 640), (yx - 120, 640)], (236, 214, 170), kontur=False)
        return im
    j = _FqJoy(rnd)
    j.qoy("uy", (130, 870), (450, 500), (.95, 1.15), qat=2)
    j.kop("daraxt", rnd.randint(2, 3), (80, 920), (450, 560), (.8, 1.05), qat=2)
    j.qoy(rnd.choice(["quyosh", "quyosh", "oy"]), (70, 930), (60, 120), (.9, 1.1), qat=0)
    j.kop("bulut", rnd.randint(2, 3), (90, 910), (50, 170), (.75, 1.15), qat=0)
    j.kop("qush", rnd.randint(1, 2), (70, 930), (110, 280), (.75, .95), qat=0)
    j.kop("shar", rnd.randint(0, 2), (60, 940), (80, 260), (.8, 1.0), qat=0)
    j.kop("kapalak", rnd.randint(1, 2), (60, 940), (300, 430), (.75, .95))
    j.kop("gul", rnd.randint(3, 5), (40, 960), (530, 628), (.8, 1.05), qat=2)
    j.kop("qoziqorin", rnd.randint(1, 2), (50, 950), (550, 628), (.8, 1.0), qat=2)
    return fon, j.obj


def _fq_m_dengiz(rnd):
    suv = rnd.choice([((60, 170, 225), (12, 70, 130)), ((40, 185, 195), (10, 85, 115)),
                      ((80, 140, 230), (25, 45, 120))])
    qum = rnd.choice([(238, 214, 156), (232, 200, 150), (244, 224, 180)])
    nurlar = [(rnd.uniform(0, 1000), rnd.uniform(40, 90)) for _ in range(4)]
    tosh = [(rnd.uniform(0, 1000), rnd.uniform(575, 630), rnd.uniform(4, 9)) for _ in range(14)]

    def fon(k):
        im = _fq_gradient(_FQ_PW * k, _FQ_PH * k, *suv)
        q = _FqQalam(im, k)
        for x, w in nurlar:
            q.poly([(x - w / 2, 0), (x + w / 2, 0), (x + w * 1.6 - 150, 520), (x - 150, 520)],
                   _qb_aralash(suv[0], (255, 255, 255), .12), kontur=False)
        q.poly([(0, 545)] + [(i * 50, 540 + 14 * math.sin(i * .9)) for i in range(21)] + [(1000, 640), (0, 640)],
               qum, kontur=False)
        for x, y, r in tosh:
            q.ell(x, y, r * 1.4, r, _qb_tuq(qum, .12), kontur=False)
        return im
    j = _FqJoy(rnd)
    j.qoy("sandiq", (100, 900), (590, 630), (.95, 1.15), qat=2) if rnd.random() < .7 else None
    j.kop("suvoti", rnd.randint(2, 3), (60, 940), (585, 630), (.9, 1.1), qat=1)
    j.kop("baliq", rnd.randint(4, 5), (90, 910), (80, 440), (.7, 1.05))
    j.qoy("qisqichbaqa", (80, 920), (595, 625), (.85, 1.0), qat=2) if rnd.random() < .7 else None
    j.kop("chiganoq", rnd.randint(1, 2), (60, 940), (590, 628), (.8, 1.0), qat=2)
    j.kop("dyulduz", rnd.randint(1, 2), (60, 940), (560, 600), (.8, 1.0), qat=2)
    j.kop("tosh", rnd.randint(1, 2), (60, 940), (590, 630), (.8, 1.1), qat=2)
    j.kop("pufak", rnd.randint(2, 3), (40, 960), (80, 480), (.9, 1.2))
    return fon, j.obj


def _fq_m_koinot(rnd):
    osmon = rnd.choice([((14, 16, 52), (52, 24, 86)), ((8, 28, 62), (30, 62, 104)), ((40, 10, 52), (86, 32, 96))])
    yulduzlar = [(rnd.uniform(0, 1000), rnd.uniform(0, 640), rnd.uniform(1, 2.6)) for _ in range(110)]
    tuman = [(rnd.uniform(100, 900), rnd.uniform(100, 540), rnd.uniform(140, 260)) for _ in range(2)]

    def fon(k):
        im = _fq_gradient(_FQ_PW * k, _FQ_PH * k, *osmon)
        kich = Image.new("RGB", (250, 160), (0, 0, 0))
        dk = ImageDraw.Draw(kich)
        for x, y, r in tuman:
            dk.ellipse([(x - r) / 4, (y - r * .6) / 4, (x + r) / 4, (y + r * .6) / 4], fill=(70, 40, 110))
        kich = kich.filter(ImageFilter.GaussianBlur(10)).resize(im.size, Image.BILINEAR)
        im = ImageChops.add(im, kich)
        q = _FqQalam(im, k)
        for x, y, r in yulduzlar:
            q.doira(x, y, r, (255, 255, 240), kontur=False)
        return im
    j = _FqJoy(rnd)
    j.kop("sayyora", rnd.randint(3, 4), (90, 910), (80, 560), (.8, 1.1))
    j.qoy("raketa", (80, 920), (90, 500), (.9, 1.1))
    j.qoy("oy", (60, 940), (60, 580), (.9, 1.1))
    j.qoy("likopcha", (90, 910), (60, 500), (.85, 1.05))
    j.kop("tosh", rnd.randint(1, 2), (60, 940), (60, 620), (.5, .7), rang=(140, 130, 140))
    j.qoy("raketa", (80, 920), (90, 500), (.7, .85)) if rnd.random() < .4 else None
    j.kop("yulduzcha", rnd.randint(6, 9), (30, 970), (30, 610), (.9, 1.3))
    return fon, j.obj


def _fq_m_shahar(rnd):
    osmon = rnd.choice([((110, 185, 255), (210, 235, 255)), ((255, 170, 130), (255, 225, 190)),
                        ((170, 200, 255), (235, 240, 255))])
    uzoq = [(rnd.uniform(0, 1000), rnd.uniform(60, 120), rnd.uniform(120, 240)) for _ in range(9)]
    chiziqlar = rnd.uniform(0, 80)

    def fon(k):
        im = _fq_gradient(_FQ_PW * k, _FQ_PH * k, *osmon)
        q = _FqQalam(im, k)
        for x, w, h in uzoq:
            q.rect(x - w / 2, 522 - h, x + w / 2, 522, _qb_aralash(osmon[1], (120, 130, 160), .35), kontur=False)
        q.rect(0, 518, 1000, 548, (205, 205, 210), kontur=False)
        q.rect(0, 548, 1000, 640, (90, 92, 100), kontur=False)
        for i in range(-1, 9):
            x = chiziqlar + i * 130
            q.rect(x, 590, x + 70, 598, (245, 245, 245), kontur=False)
        return im
    j = _FqJoy(rnd)
    for i in range(rnd.randint(3, 4)):
        j.qoy("bino", (70, 930), (522, 522), (1, 1), ust=.18)
    j.qoy(rnd.choice(["quyosh", "bulut"]), (70, 930), (55, 110), (.8, 1.0), qat=0)
    j.kop("bulut", rnd.randint(1, 2), (90, 910), (45, 130), (.7, 1.0), qat=0)
    j.qoy("svetofor", (40, 960), (538, 545), (.85, .9), qat=2, ust=.25)
    j.kop("daraxt", rnd.randint(1, 2), (60, 940), (535, 545), (.7, .8), qat=2, ust=.25)
    j.kop("mashina", 2, (90, 910), (600, 632), (.9, 1.05), qat=3)
    j.qoy("qush", (70, 930), (40, 160), (.7, .85), qat=0)
    return fon, j.obj


def _fq_m_oshxona(rnd):
    devor = rnd.choice([(255, 236, 210), (220, 240, 228), (230, 228, 255), (255, 224, 230)])
    stol = rnd.choice([(196, 136, 84), (170, 110, 70), (210, 160, 110)])
    oyna_x = rnd.uniform(380, 620)

    def fon(k):
        im = Image.new("RGB", (_FQ_PW * k, _FQ_PH * k), devor)
        q = _FqQalam(im, k)
        for i in range(0, 1000, 50):
            q.rect(i, 300, i + 50, 440, _qb_tuq(devor, .04) if (i // 50) % 2 else _qb_och(devor, .3), kontur=False)
        q.rect(oyna_x - 90, 40, oyna_x + 90, 220, (170, 220, 250), kontur=(150, 120, 90))
        q.rect(oyna_x - 4, 40, oyna_x + 4, 220, (150, 120, 90), kontur=False)
        q.rect(0, 440, 1000, 640, stol, kontur=False)
        q.rect(0, 432, 1000, 452, _qb_och(stol, .2), kontur=False)
        return im
    j = _FqJoy(rnd)
    j.qutilar.append((oyna_x - 96, 34, oyna_x + 96, 226))
    j.qoy("soat", (60, 940), (70, 230), (.9, 1.1), qat=0)
    j.qoy("ramka", (60, 940), (70, 240), (.9, 1.1), qat=0)
    j.qoy("choynak", (90, 910), (500, 600), (.95, 1.1), qat=2)
    j.qoy("tort", (90, 910), (500, 610), (.9, 1.05), qat=2)
    j.qoy("guldon", (60, 940), (470, 560), (.9, 1.05), qat=2)
    j.kop("piyola", rnd.randint(1, 2), (60, 940), (500, 620), (.9, 1.05), qat=2)
    j.qoy("likop", (70, 930), (520, 625), (.9, 1.05), qat=2)
    j.kop("olma", rnd.randint(3, 4), (40, 960), (520, 628), (.9, 1.1), qat=2)
    j.qoy("ramka", (60, 940), (70, 240), (.75, .9), qat=0)
    return fon, j.obj


def _fq_m_qish(rnd):
    osmon = rnd.choice([((140, 195, 240), (225, 240, 255)), ((110, 120, 190), (215, 195, 230)),
                        ((60, 70, 130), (140, 130, 190))])
    qorlar = [(rnd.uniform(0, 1000), rnd.uniform(0, 440), rnd.uniform(2, 4.5)) for _ in range(70)]
    t1, t2 = rnd.uniform(150, 400), rnd.uniform(550, 850)

    def fon(k):
        im = _fq_gradient(_FQ_PW * k, _FQ_PH * k, *osmon)
        q = _FqQalam(im, k)
        q.ell(t1, 470, 420, 140, (225, 235, 250), kontur=False)
        q.ell(t2, 480, 440, 150, (235, 242, 252), kontur=False)
        im.paste(_fq_gradient(_FQ_PW * k, 200 * k, (248, 251, 255), (215, 228, 245)), (0, 440 * k))
        for x, y, r in qorlar:
            q.doira(x, y, r, (255, 255, 255), kontur=False)
        return im
    j = _FqJoy(rnd)
    j.qoy("uy", (130, 870), (450, 500), (.95, 1.1), qat=2, qor=True)
    j.kop("archa", rnd.randint(3, 4), (60, 940), (450, 580), (.75, 1.05), qat=2, qor=True)
    j.kop("qorbobo", rnd.randint(1, 2), (70, 930), (500, 628), (.85, 1.0), qat=2)
    j.qoy("chana", (70, 930), (560, 628), (.9, 1.05), qat=2)
    j.qoy(rnd.choice(["quyosh", "oy"]), (70, 930), (60, 120), (.85, 1.0), qat=0)
    j.kop("bulut", rnd.randint(1, 2), (90, 910), (50, 160), (.75, 1.05), qat=0)
    j.kop("qor_parcha", rnd.randint(3, 5), (40, 960), (40, 330), (.9, 1.2), qat=0)
    j.qoy("qush", (70, 930), (120, 300), (.7, .85), qat=0) if rnd.random() < .6 else None
    return fon, j.obj


_FQ_MAVZU_FN = {"bog": _fq_m_bog, "dengiz": _fq_m_dengiz, "koinot": _fq_m_koinot, "shahar": _fq_m_shahar,
                "oshxona": _fq_m_oshxona, "qish": _fq_m_qish}


def _fq_rasm(fon, objlar, k):
    im = fon.copy()
    q = _FqQalam(im, k)
    for o in objlar:
        if not o.get("yoq"):
            _FQ_TUR[o["tur"]]["chiz"](q, o)
    return im


def _fq_rang_masofa(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _fq_ozgartir(o, tur, rnd):
    """Bitta ob'ektni o'zgartirish (farq). None — bu ob'ektda bunday farq qilib bo'lmaydi."""
    info = _FQ_TUR[o["tur"]]
    o2 = dict(o)
    if tur == "yoq":
        o2["yoq"] = True
    elif tur == "yon":
        o2["yon"] = -o["yon"]
    elif tur == "katta":
        o2["s"] = o["s"] * rnd.choice([1.3, .72])
    elif tur.startswith("rang:"):
        kalit = tur[5:]
        var = [c for c in info["rang"][kalit] if _fq_rang_masofa(c, o[kalit]) > 120]
        if not var:
            return None
        o2[kalit] = rnd.choice(var)
    elif tur.startswith("detal:"):
        kalit = tur[6:]
        var = [v for v in info["detal"][kalit] if v != o[kalit]]
        if not var:
            return None
        o2[kalit] = rnd.choice(var)
    return o2


# qiyinlik: farq turlari og'irligi, farq eng kamida necha piksel o'zgartirishi kerak
_FQ_DARAJA = {
    "oson": dict(vazn={"yoq": 4, "rang": 3, "detal": 1, "yon": 1}, min_px=1400),
    "orta": dict(vazn={"yoq": 1.6, "rang": 2, "detal": 2.4, "yon": 1}, min_px=650),
    "qiyin": dict(vazn={"yoq": 1, "rang": 1, "detal": 3, "yon": 1, "katta": 1}, min_px=300),
}


def _fq_juftlik(mavzu, rnd, n, daraja):
    """Ikki rasm va farqlar: (rasm_A, rasm_B, [(x0, y0, x1, y1), ...]) — farqlar rasm koordinatalarida."""
    D = _FQ_DARAJA.get(daraja, _FQ_DARAJA["orta"])
    eng_yaxshi = None
    for _urinish in range(6):
        fon_fn, objlar = _FQ_MAVZU_FN[mavzu](rnd)
        objlar.sort(key=lambda o: (o.get("qat", 1), o["y"]))
        fon1 = fon_fn(1)
        asos1 = _fq_rasm(fon1, objlar, 1)
        nomzod = []
        for i, o in enumerate(objlar):
            info = _FQ_TUR[o["tur"]]
            turlar = [("yoq", D["vazn"]["yoq"])]
            for kl in info.get("rang", {}):
                turlar.append(("rang:" + kl, D["vazn"]["rang"]))
            for kl in info.get("detal", {}):
                turlar.append(("detal:" + kl, D["vazn"]["detal"]))
            if info.get("yon"):
                turlar.append(("yon", D["vazn"]["yon"]))
            if "katta" in D["vazn"]:
                turlar.append(("katta", D["vazn"]["katta"]))
            for t_, v_ in turlar:
                nomzod.append((rnd.random() ** (1.0 / v_), i, t_))
        nomzod.sort(reverse=True)
        tanlangan, band = [], set()
        for _, i, t_ in nomzod:
            if i in band:
                continue
            o2 = _fq_ozgartir(objlar[i], t_, rnd)
            if o2 is None:
                continue
            sinov = list(objlar)
            sinov[i] = o2
            farq = ImageChops.difference(asos1, _fq_rasm(fon1, sinov, 1)).convert("L").point(
                lambda v: 255 if v > 40 else 0)
            bb = farq.getbbox()
            if not bb:
                continue
            px = farq.histogram()[255]
            w, h = bb[2] - bb[0], bb[3] - bb[1]
            if px < D["min_px"] or w > 300 or h > 260 or min(w, h) < 14:
                continue
            kb = (bb[0] - 22, bb[1] - 22, bb[2] + 22, bb[3] + 22)
            if any(not (kb[2] < b[0] or kb[0] > b[2] or kb[3] < b[1] or kb[1] > b[3]) for _, _, _, b in tanlangan):
                continue
            tanlangan.append((i, o2, rnd.choice("AB"), bb))
            band.add(i)
            if len(tanlangan) >= n:
                break
        if eng_yaxshi is None or len(tanlangan) > len(eng_yaxshi[2]):
            eng_yaxshi = (fon_fn, objlar, tanlangan)
        if len(tanlangan) >= n:
            break
    fon_fn, objlar, tanlangan = eng_yaxshi
    A, B = list(objlar), list(objlar)
    for i, o2, tomon, _ in tanlangan:
        (A if tomon == "A" else B)[i] = o2
    fon2 = fon_fn(_FQ_K)
    rA = _fq_rasm(fon2, A, _FQ_K).resize((_FQ_PW, _FQ_PH), Image.LANCZOS)
    rB = _fq_rasm(fon2, B, _FQ_K).resize((_FQ_PW, _FQ_PH), Image.LANCZOS)
    farqlar = sorted((bb for *_, bb in tanlangan), key=lambda b: ((b[1] + b[3]) // 160, (b[0] + b[2]) / 2))
    return rA, rB, farqlar


def _fq_lupa(d, x, y, r, alfa=255):
    """Lupa (kattalashtiruvchi oyna) belgisi."""
    a = math.radians(45)
    x1, y1 = x + r * math.cos(a), y + r * math.sin(a)
    d.line([(x1, y1), (x1 + r * .95, y1 + r * .95)], fill=(60, 40, 30, alfa), width=int(r * .42))
    d.line([(x1 + r * .2, y1 + r * .2), (x1 + r * .9, y1 + r * .9)], fill=(150, 95, 55, alfa), width=int(r * .3))
    d.ellipse([x - r, y - r, x + r, y + r], fill=(200, 235, 255, int(alfa * .35)), outline=(60, 40, 30, alfa),
              width=int(r * .2))
    d.ellipse([x - r * .82, y - r * .82, x + r * .82, y + r * .82], outline=(250, 250, 250, alfa), width=int(r * .08))
    d.arc([x - r * .6, y - r * .6, x + r * .6, y + r * .6], 200, 260, fill=(255, 255, 255, alfa), width=int(r * .1))


class _QbFarqBosqich:
    """«Farqni top»: tepada va pastda ikki rasm, n ta farq, 15 soniya."""
    turi = "farq"

    def __init__(self, tur, daraja, rnd, nomer, til, bosh_t, boss=False, ishlatilgan=None):
        self.tur, self.rnd, self.til, self.daraja = tur, rnd, til, daraja
        T = QB_MATN[til]
        self.bosh = bosh_t
        self.fon = rnd.choice(_QB_FONLAR)
        self.n = 6 if boss else (4 if daraja == "oson" else 5)
        band = ishlatilgan if ishlatilgan is not None else []
        bosh_ = [m for m in FQ_MAVZULAR if m not in band] or list(FQ_MAVZULAR)
        if len(bosh_) == len(FQ_MAVZULAR):
            band.clear()
        self.mavzu = rnd.choice(bosh_)
        band.append(self.mavzu)
        self.urug = rnd.random()
        self.vaqt = _FQ_VAQT
        self.t_kor = (0.0, 1.0)
        self.t_izla = (1.0, 1.0 + self.vaqt)
        self.t_sanoq = (self.t_izla[1] - 3, self.t_izla[1])
        self.t_savol = self.t_izla
        self.ochish = [self.t_izla[1] + .8 + k * .65 for k in range(self.n)]
        self.t_javob = (self.ochish[-1] + .5, self.ochish[-1] + 2.6)
        self.davom = self.t_javob[1]
        self.javob = [self.n]
        self.savol = T["farq_sarl"].format(n=self.n)
        self.javob_matn = T["farq_topding"]
        self.sarlavha2 = ""
        self.zarblar = []
        self._tayyor = None

    def tayyorla(self):
        if self._tayyor is None:
            r = random.Random(self.urug)
            A, B, farqlar = _fq_juftlik(self.mavzu, r, self.n, self.daraja)
            self._tayyor = (A, B, farqlar)
            if len(farqlar) != self.n:          # kamdan-kam: farqlar kamroq topilsa
                self.n = len(farqlar)
                self.javob = [self.n]
                self.ochish = self.ochish[:self.n]
                if hasattr(self, "sarlavha_osti"):
                    self.sarlavha_osti = QB_MATN[self.til]["farq_sarl"].format(n=self.n)
        return self._tayyor

    def asos(self):
        A, B, _ = self.tayyorla()
        im = _qb_fon(*self.fon)
        d = ImageDraw.Draw(im, "RGBA")
        for y in (_FQ_YA, _FQ_YB):
            d.rounded_rectangle([_FQ_X0 - 8, y - 8 + 8, _FQ_X0 + _FQ_PW + 8, y + _FQ_PH + 8 + 8], radius=22,
                                fill=(0, 0, 0, 90))
            d.rounded_rectangle([_FQ_X0 - 8, y - 8, _FQ_X0 + _FQ_PW + 8, y + _FQ_PH + 8], radius=22,
                                fill=(255, 255, 255))
        m = Image.new("L", (_FQ_PW, _FQ_PH), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, _FQ_PW - 1, _FQ_PH - 1], radius=16, fill=255)
        im.paste(A, (_FQ_X0, _FQ_YA), m)
        im.paste(B, (_FQ_X0, _FQ_YB), m)
        return im

    def chiz(self, img, d, t, T):
        _, _, farqlar = self.tayyorla()
        # vaqt chizig'i
        i0, i1 = self.t_izla
        bx0, bx1, by = 200, 860, 290
        if t < i1 + .8:
            qol = max(0.0, min(self.vaqt, i1 - t))
            u = qol / self.vaqt
            oxir = qol <= 3.0 and t >= i0
            rang = (255, 80, 80) if oxir else (255, 214, 64)
            d.rounded_rectangle([bx0, by - 12, bx1, by + 12], radius=12, fill=(0, 0, 0, 110))
            if u > 0:
                d.rounded_rectangle([bx0 + 3, by - 9, bx0 + 3 + max(18, (bx1 - bx0 - 6) * u), by + 9], radius=9,
                                    fill=rang + (255,))
            son = str(int(math.ceil(qol))) if t >= i0 else str(int(self.vaqt))
            pul = 1 + (.18 * max(0.0, 1 - ((i1 - t) % 1) * 3) if oxir and qol > 0 else 0)
            d.ellipse([bx1 + 22, by - 40, bx1 + 102, by + 40], fill=(0, 0, 0, 120), outline=rang + (255,), width=5)
            _qb_matn(d, (bx1 + 62, by + 2), son, int(46 * pul), rang=(255, 255, 255), soya=False)
            _fq_lupa(d, bx0 - 62, by - 6, 30)
        else:
            topildi = sum(1 for tt in self.ochish if t >= tt)
            _qb_matn(d, (_QB_W / 2, by), f"{topildi} / {self.n}", 54, rang=(140, 240, 90), chiziq=3,
                     chiziq_rang=(10, 40, 10))
        # «Vaqt tugadi!»
        if i1 <= t < i1 + 1.2:
            u = (t - i1) / 1.2
            a = int(255 * min(1.0, u * 5) * min(1.0, (1 - u) * 4))
            sk = _qb_chiq(min(1.0, u * 3))
            o_ = _qb_sigdir(d, T["vaqt_tugadi"], 96, _QB_W - 120)
            d.rounded_rectangle([90, _FQ_YB - 95, _QB_W - 90, _FQ_YB + 75], radius=40, fill=(200, 30, 50, int(a * .9)))
            _qb_matn(d, (_QB_W / 2, _FQ_YB - 10), T["vaqt_tugadi"], int(o_ * (.6 + .4 * sk)), rang=(255, 255, 255),
                     alfa=a, chiziq=3, chiziq_rang=(80, 10, 20))
        # farqlarni doira bilan ko'rsatish
        for k, (bb, tt) in enumerate(zip(farqlar, self.ochish)):
            if t < tt:
                continue
            sk = max(.05, _qb_chiq(min(1.0, (t - tt) / .35)))
            cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            rx = max(38, (bb[2] - bb[0]) / 2 + 20) * sk
            ry = max(38, (bb[3] - bb[1]) / 2 + 20) * sk
            for py in (_FQ_YA, _FQ_YB):
                x, y = _FQ_X0 + cx, py + cy
                d.ellipse([x - rx, y - ry, x + rx, y + ry], outline=(255, 255, 255, 230), width=12)
                d.ellipse([x - rx, y - ry, x + rx, y + ry], outline=(235, 30, 50, 255), width=7)
                if sk > .9:
                    nx, ny = x + rx * .72, y - ry * .72
                    d.ellipse([nx - 19, ny - 19, nx + 19, ny + 19], fill=(235, 30, 50, 255),
                              outline=(255, 255, 255, 255), width=3)
                    d.text((nx, ny + 1), str(k + 1), font=shrift(22), fill=(255, 255, 255, 255), anchor="mm")
        # «Nechtasini topding?»
        j0 = self.t_javob[0]
        if t >= j0:
            a = int(255 * min(1.0, (t - j0) / .3))
            sk = _qb_chiq(min(1.0, (t - j0) / .4))
            o_ = _qb_sigdir(d, T["farq_topding"], 60, _QB_W - 100)
            _qb_matn(d, (_QB_W / 2, 1712), T["farq_topding"], int(o_ * (.7 + .3 * sk)), rang=(255, 214, 64),
                     alfa=a, chiziq=3, chiziq_rang=(60, 20, 10))
            rr = random.Random(int(self.bosh * 100))
            q = t - j0
            for k in range(36):
                x0 = rr.uniform(80, _QB_W - 80)
                x = x0 + rr.uniform(-160, 160) * q
                y = 1680 + rr.uniform(-1100, -600) * q + 900 * q * q
                if y > _QB_H or q > 2.2:
                    continue
                c = rr.choice(((255, 214, 64), (140, 240, 90), (255, 110, 160), (90, 200, 255)))
                s_ = rr.uniform(7, 13)
                d.rectangle([x - s_, y - s_ / 2, x + s_, y + s_ / 2], fill=c + (int(255 * max(0, 1 - q / 2.2)),))

    def joy_y_past(self):
        return _FQ_YB + _FQ_PH


# ---------------------------------------------------------------- sahna
class _QbSahna:
    def __init__(self, raqam, uslub, daraja, bosqichlar, boss, til, bezak):
        self.raqam = int(raqam)
        self.til = til if til in QB_MATN else "uz"
        self.bezak = dict(QB_BEZAK_ASL, **(bezak or {}))
        self.uslub = uslub if uslub in ("stakan", "sharcha", "aralash", "farq") else "aralash"
        daraja = daraja if daraja in _QB_DARAJA else "orta"
        rnd = random.Random(self.raqam * 7919 + {"stakan": 1, "sharcha": 2, "aralash": 3, "farq": 4}[self.uslub] * 104729
                            + {"oson": 0, "orta": 11, "qiyin": 23}[daraja])
        self.rnd = rnd
        T = QB_MATN[self.til]
        n = max(1, min(5, int(bosqichlar)))
        darajalar = ["oson", "orta", "qiyin"]
        di = darajalar.index(daraja)
        # bosqichlar rejasi
        reja = []
        for i in range(n):
            oxirgi = i == n - 1
            bs = boss and oxirgi and n >= 1
            if self.uslub == "farq":
                tur_ = "farq"
            elif self.uslub == "stakan":
                tur_ = "stakan"
            elif self.uslub == "sharcha":
                tur_ = "sharcha"
            else:
                tur_ = ("stakan", "sharcha")[(i + rnd.randrange(2) * 0) % 2] if i else rnd.choice(("stakan", "sharcha"))
                if i and reja:
                    tur_ = "sharcha" if reja[-1][0] == "stakan" else "stakan"
            # qiyinlik oxiriga qarab biroz oshadi
            dd = darajalar[min(2, di + (1 if (n >= 3 and i >= n - 1 and not bs) else 0))]
            if tur_ == "farq":
                v = "boss" if bs else "oddiy"
            elif tur_ == "stakan":
                if bs:
                    v = "boss"
                else:
                    v = "ikki" if (i >= 1 and rnd.random() < .45) else "oddiy"
            else:
                v = "ikki" if bs else "bir"
            reja.append((tur_, v, dd, bs))
        # ketma-ket ikkita bir xil ko'rinish bo'lmasin
        for i in range(1, len(reja)):
            if reja[i][:2] == reja[i - 1][:2] and not reja[i][3] and reja[i][0] != "farq":
                t_, v_, dd_, bs_ = reja[i]
                alt = {"oddiy": "ikki", "ikki": "oddiy", "bir": "ikki"}[v_]
                reja[i] = (t_, alt, dd_, bs_)
        self.T_kirish = 2.0
        t = self.T_kirish
        self.bosqichlar = []
        mavzular = []
        for i, (tur_, v, dd, bs) in enumerate(reja):
            if tur_ == "farq":
                b = _QbFarqBosqich(v, dd, random.Random(rnd.random()), i + 1, self.til, t, boss=bs,
                                   ishlatilgan=mavzular)
            elif tur_ == "stakan":
                b = _QbStakanBosqich(v, dd, random.Random(rnd.random()), i + 1, self.til, t)
            else:
                b = _QbSharchaBosqich(v, dd, random.Random(rnd.random()), i + 1, self.til, t, boss=bs)
            b.turi = tur_
            b.boss = bs
            b.sarlavha = T["boss"] if bs else T["bosqich"].format(n=i + 1)
            b.sarlavha_osti = (T["farq_sarl"].format(n=b.n) if tur_ == "farq" else
                               T["stakan_sarl"] if tur_ == "stakan" else T["sharcha_sarl"])
            self.bosqichlar.append(b)
            t += b.davom + .5
        self.T_oxir_bosh = t
        self.T_oxir = t + 3.6
        self._asos_kesh = {}
        self.kirish_fon = _qb_fon(*self.bosqichlar[0].fon)

    # --- fon + sarlavha (bosqich uchun bir marta)
    def _asos(self, i):
        if i in self._asos_kesh:
            return self._asos_kesh[i]
        b = self.bosqichlar[i]
        im = b.asos().convert("RGB")
        d = ImageDraw.Draw(im, "RGBA")
        sar = b.sarlavha
        rang = (255, 214, 64) if b.boss else (255, 255, 255)
        _qb_matn(d, (_QB_W / 2, 150), sar, 84, rang=rang, chiziq=3, chiziq_rang=(40, 10, 20))
        ost = b.sarlavha_osti
        o_ = _qb_sigdir(d, ost, 40, _QB_W - 120)
        _qb_matn(d, (_QB_W / 2, 232), ost, o_, rang=(255, 255, 255))
        o2 = _qb_sigdir(d, b.sarlavha2, 34, _QB_W - 140)
        _qb_matn(d, (_QB_W / 2, 290), b.sarlavha2, o2, rang=(200, 210, 225))
        # video raqami (chap yuqori)
        f_ = shrift(26)
        m_ = f"#{self.raqam}"
        d.rounded_rectangle([24, 24, 24 + d.textlength(m_, font=f_) + 30, 66], radius=21, fill=(0, 0, 0, 90))
        d.text((39, 45), m_, font=f_, fill=(255, 255, 255, 170), anchor="lm")
        # bosqich nuqtalari (o'ng yuqori)
        N = len(self.bosqichlar)
        for k in range(N):
            x = _QB_W - 40 - (N - 1 - k) * 34
            r_ = 10
            fill = (255, 214, 64, 255) if k == i else (255, 255, 255, 150 if k < i else 60)
            d.ellipse([x - r_, 45 - r_, x + r_, 45 + r_], fill=fill)
        self._asos_kesh = {i: im}
        return im

    def bosqich_va_vaqt(self, t):
        for i, b in enumerate(self.bosqichlar):
            if b.bosh <= t < b.bosh + b.davom + .5:
                return i, t - b.bosh
        return None, 0.0

    def kadr(self, t):
        T = QB_MATN[self.til]
        if t < self.T_kirish:
            return self._kirish(t)
        if t >= self.T_oxir_bosh:
            return self._oxir(t - self.T_oxir_bosh)
        i, tl = self.bosqich_va_vaqt(t)
        if i is None:
            return self._oxir(0)
        b = self.bosqichlar[i]
        img = self._asos(i).copy()
        d = ImageDraw.Draw(img, "RGBA")
        b.chiz(img, d, tl, T)
        self._bosqich_matnlari(img, d, b, tl, T)
        # bosqichlar orasida yumshoq o'tish (qorong'ilashib-yorishish)
        q = 0.0
        if tl < .3:
            q = 1 - tl / .3
        elif tl > b.davom + .2:
            q = min(1.0, (tl - b.davom - .2) / .3)
        if q > 0:
            img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), q * .85)
        return self._bezak(img, t)

    def _bosqich_matnlari(self, img, d, b, tl, T):
        if b.turi == "farq":                       # «Farqni top» o'z matnlarini o'zi chizadi
            return
        # 3-2-1 sanoq
        s0, s1 = b.t_sanoq
        if s0 <= tl < s1:
            k = int((tl - s0) / ((s1 - s0) / 3))
            u = ((tl - s0) % ((s1 - s0) / 3)) / ((s1 - s0) / 3)
            son = str(3 - min(2, k))
            y = b.joy_y_past() + 110 if b.turi == "stakan" and b.tur != "ikki" else 1500
            if b.tur == "ikki" and b.turi == "stakan":
                y = 1030
            a = int(255 * (1 - u) ** .7)
            _qb_matn(d, (_QB_W / 2, y), son, int(120 * (1.25 - .25 * _qb_chiq(min(1, u * 3)))),
                     rang=(255, 255, 255), alfa=max(0, a))
        # sharchalar harakatida qolgan vaqt
        if b.turi == "sharcha":
            h0, h1 = b.t_harakat
            if h0 <= tl < h1:
                qol = int(math.ceil(h1 - tl))
                _qb_matn(d, (_QB_W / 2, 395), str(qol), 52, rang=_qb_och(b.rang, .3))
        # savol + vaqt chizig'i
        s0, s1 = b.t_savol
        y0 = 1530 if not (b.turi == "stakan" and b.tur == "ikki") else 1540
        if s0 <= tl < s1:
            a = min(1.0, (tl - s0) / .3)
            _qb_matn(d, (_QB_W / 2, y0), b.savol, 64, rang=(255, 255, 255), alfa=int(255 * a), chiziq=2,
                     chiziq_rang=(20, 20, 30))
            _qb_matn(d, (_QB_W / 2, y0 + 62), T["izohga"], 34, rang=(210, 215, 228), alfa=int(255 * a))
            u = (tl - s0) / (s1 - s0)
            bw = 300
            d.rounded_rectangle([_QB_W / 2 - bw / 2, y0 + 104, _QB_W / 2 + bw / 2, y0 + 116], radius=6,
                                fill=(255, 255, 255, int(60 * a)))
            d.rounded_rectangle([_QB_W / 2 - bw / 2, y0 + 104, _QB_W / 2 - bw / 2 + bw * (1 - u), y0 + 116],
                                radius=6, fill=(255, 214, 64, int(255 * a)))
        j0 = b.t_javob[0]
        if tl >= j0:
            a = min(1.0, (tl - j0) / .3)
            sk = _qb_chiq(min(1.0, (tl - j0) / .4))
            o_ = _qb_sigdir(d, b.javob_matn, 66, _QB_W - 80)
            _qb_matn(d, (_QB_W / 2, y0), b.javob_matn, int(o_ * (.7 + .3 * sk)), rang=(140, 240, 90),
                     alfa=int(255 * a), chiziq=3, chiziq_rang=(10, 40, 10))
            _qb_matn(d, (_QB_W / 2, y0 + 66), T["topdingmi"], 38, rang=(235, 238, 245), alfa=int(255 * a))
            # konfetti
            rr = random.Random(int(b.bosh * 100))
            q = tl - j0
            for k in range(40):
                x0 = rr.uniform(80, _QB_W - 80)
                vx = rr.uniform(-160, 160)
                vy = rr.uniform(-900, -500)
                x = x0 + vx * q
                y = y0 - 40 + vy * q + 900 * q * q
                if y > _QB_H or q > 2.2:
                    continue
                c = rr.choice(((255, 214, 64), (140, 240, 90), (255, 110, 160), (90, 200, 255)))
                s_ = rr.uniform(7, 13)
                d.rectangle([x - s_, y - s_ / 2, x + s_, y + s_ / 2], fill=c + (int(255 * max(0, 1 - q / 2.2)),))

    def _kirish(self, t):
        T = QB_MATN[self.til]
        img = self.kirish_fon.copy()
        d = ImageDraw.Draw(img, "RGBA")
        u = _qb_chiq(min(1.0, t / .6))
        # aylanuvchi nurlar
        cx, cy = _QB_W / 2, 820
        for k in range(16):
            a = k * math.pi / 8 + t * .5
            d.polygon([(cx, cy), (cx + 1500 * math.cos(a - .09), cy + 1500 * math.sin(a - .09)),
                       (cx + 1500 * math.cos(a + .09), cy + 1500 * math.sin(a + .09))], fill=(255, 255, 255, 14))
        # bir nechta stakan / sharcha bezak
        b = self.bosqichlar[0]
        if self.uslub == "farq":
            A, B, _ = b.tayyorla()
            for k, (rasm, x, burchak) in enumerate(((A, 300, 6), (B, 780, -6))):
                kich = rasm.resize((400, 256), Image.LANCZOS)
                ram = Image.new("RGBA", (416, 272), (255, 255, 255, 255))
                ram.paste(kich, (8, 8))
                ram = ram.rotate(burchak + 2 * math.sin(t * 2 + k), expand=True, resample=Image.BICUBIC)
                yy = 1200 + (1 - _qb_chiq(min(1.0, max(0.0, (t - .15 - k * .15) / .5)))) * 900
                img.paste(ram, (int(x - ram.width / 2), int(yy - ram.height / 2)), ram)
            _fq_lupa(d, 540 + 330 * math.sin(t * 2.2), 1210 + 60 * math.cos(t * 3.1), 70)
        else:
            spr = _qb_stakan(150, _QB_STAKAN_RANG[self.raqam % len(_QB_STAKAN_RANG)], _QB_NAQSHLAR[self.raqam % 6])
            for k, x in enumerate((250, 540, 830)):
                yy = 1180 + 30 * math.sin(t * 4 + k)
                yy += (1 - _qb_chiq(min(1.0, max(0.0, (t - .2 - k * .12) / .5)))) * 900
                img.paste(spr, (int(x - spr.width / 2), int(yy - spr.height / 2)), spr)
            sh = _qb_shar(26, _QB_KOPTOK[self.raqam % len(_QB_KOPTOK)], nur=True)
            img.paste(sh, (int(540 - sh.width / 2 + 290 * math.sin(t * 3)), int(1330 - sh.height / 2)), sh)
        o_ = _qb_sigdir(d, T["nomi"], 104, _QB_W - 80)
        _qb_matn(d, (_QB_W / 2, 640 - (1 - u) * 300), T["nomi"], int(o_ * (.6 + .4 * u)), rang=(255, 214, 64),
                 chiziq=5, chiziq_rang=(60, 20, 10))
        a = int(255 * min(1.0, max(0.0, (t - .4) / .4)))
        _qb_matn(d, (_QB_W / 2, 760), T["shior"], 48, rang=(255, 255, 255), alfa=a)
        _qb_matn(d, (_QB_W / 2, 850), f"#{self.raqam}", 40, rang=(255, 255, 255), alfa=int(a * .7))
        if t > self.T_kirish - .3:
            img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), (t - self.T_kirish + .3) / .3 * .85)
        del b
        return self._bezak(img, t)

    def _oxir(self, q):
        T = QB_MATN[self.til]
        img = self.kirish_fon.copy()
        d = ImageDraw.Draw(img, "RGBA")
        u = _qb_chiq(min(1.0, q / .5))
        o_ = _qb_sigdir(d, T["oxir1"], 78, _QB_W - 80)
        _qb_matn(d, (_QB_W / 2, 560), T["oxir1"], int(o_ * (.6 + .4 * u)), rang=(255, 214, 64), chiziq=4,
                 chiziq_rang=(60, 20, 10))
        N = len(self.bosqichlar)
        for k, b in enumerate(self.bosqichlar):
            x = _QB_W / 2 + (k - (N - 1) / 2) * 170
            a = min(1.0, max(0.0, (q - .3 - k * .2) / .3))
            if a <= 0:
                continue
            y = 800
            d.rounded_rectangle([x - 70, y - 70, x + 70, y + 70], radius=30, fill=(255, 255, 255, int(40 * a)),
                                outline=(255, 255, 255, int(120 * a)), width=3)
            jm = " · ".join(str(j) for j in b.javob)
            o2 = _qb_sigdir(d, jm, 54, 130)
            _qb_matn(d, (x, y), jm, o2, rang=(140, 240, 90), alfa=int(255 * a))
            _qb_matn(d, (x, y + 100), str(k + 1), 30, rang=(220, 225, 235), alfa=int(200 * a))
        a = int(255 * min(1.0, max(0.0, (q - .9) / .4)))
        _qb_matn(d, (_QB_W / 2, 1060), T["oxir2"], 48, rang=(255, 255, 255), alfa=a)
        _qb_matn(d, (_QB_W / 2, 1140), T["oxir3"], 36, rang=(200, 210, 225), alfa=int(a * .8))
        if q > 3.0:
            img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), min(1.0, (q - 3.0) / .6))
        return self._bezak(img, self.T_oxir_bosh + q)

    # --- bezak: pastda kanal nomi, «Obuna bo'ling» (boshida), «Layk bosing» (oxirida)
    def _bezak(self, img, t):
        bz = self.bezak
        T = QB_MATN[self.til]
        Y0 = 1660
        qat = Image.new("RGBA", (_QB_W, _QB_H - Y0), (0, 0, 0, 0))
        d = ImageDraw.Draw(qat)
        dy = lambda y: y - Y0  # noqa: E731
        cy = 1870
        f_k = shrift(30)
        if bz.get("kanal") and kanal_bor():
            nom = (KANAL["nomi"] or KANAL["user"])[:30]
            px = 50
            en_n = d.textlength(nom, font=f_k)
            x0 = (_QB_W - (px + 14 + en_n)) / 2
            b_ = kanal_belgisi(px)
            qat.paste(b_, (int(x0), int(dy(cy) - px / 2)), b_)
            d.text((x0 + px + 14, dy(cy)), nom, font=f_k, fill=(220, 224, 232, 200), anchor="lm")
        else:
            d.text((_QB_W // 2, dy(cy)), "Topqir bolajon", font=f_k, fill=(255, 255, 255, 110), anchor="mm")
        yb = 1770
        if bz.get("obuna") and 2.6 <= t <= 7.8:
            kir = min(1.0, (t - 2.6) / .45)
            chiq = max(0.0, (t - 7.3) / .5)
            e = 1 - (1 - kir) ** 3
            y = yb + (1 - e) * 120 + chiq * 130
            a = int(255 * max(0.0, min(1.0, e * (1 - chiq))))
            bosildi = t >= 4.8
            pul = 1.0 + (0.06 * math.sin((t - 4.8) * 18) * max(0.0, 1 - (t - 4.8) * 3) if bosildi else 0.0)
            matn = T["obuna_ok"] if bosildi else T["obuna"]
            f_o = shrift(int(36 * pul))
            en_t = d.textlength(matn, font=f_o)
            w = en_t + 120
            x0 = (_QB_W - w) / 2
            h = 44 * pul
            d.rounded_rectangle((x0, dy(y) - h, x0 + w, dy(y) + h), radius=h,
                                fill=(96, 100, 108, a) if bosildi else (229, 57, 53, a))
            bx, by_, s_ = x0 + 44, dy(y), 16
            d.pieslice((bx - s_, by_ - s_ * 1.3, bx + s_, by_ + s_ * .7), 180, 360, fill=(255, 255, 255, a))
            d.polygon([(bx - s_, by_ - s_ * .3), (bx + s_, by_ - s_ * .3), (bx + s_ * 1.3, by_ + s_ * .7),
                       (bx - s_ * 1.3, by_ + s_ * .7)], fill=(255, 255, 255, a))
            d.ellipse((bx - s_ * .3, by_ + s_ * .7, bx + s_ * .3, by_ + s_ * 1.2), fill=(255, 255, 255, a))
            d.text((x0 + 80, dy(y)), matn, font=f_o, fill=(255, 255, 255, a), anchor="lm")
            if 4.2 <= t <= 5.8:
                tx, ty = x0 + w * .62, dy(y) + 8
                if t < 4.8:
                    qq = (t - 4.2) / .6
                    tx += (1 - qq) * 130; ty += (1 - qq) * 100
                    d.ellipse((tx - 19, ty - 19, tx + 19, ty + 19), fill=(255, 255, 255, 200))
                else:
                    qq = (t - 4.8) / 1.0
                    r = 20 + qq * 70
                    d.ellipse((tx - r, ty - r, tx + r, ty + r), outline=(255, 255, 255, int(220 * (1 - qq))), width=4)
        t0 = self.T_oxir_bosh + .4
        if bz.get("layk") and t0 <= t <= t0 + 3.4:
            q = t - t0
            e = min(1.0, q / .35)
            chiq = max(0.0, (q - 2.9) / .5)
            a = int(255 * max(0.0, min(1.0, e * (1 - chiq))))
            bosildi = q >= 1.2
            sk = (.6 + .4 * e) * (1 + (.18 * math.sin((q - 1.2) * 16) * max(0.0, 1 - (q - 1.2) * 2.5) if bosildi else 0))
            y = dy(yb)
            matn = T["layk"]
            f_l = shrift(36)
            en_t = d.textlength(matn, font=f_l)
            w = 100 + en_t + 50
            x0 = (_QB_W - w) / 2
            h = 44
            d.rounded_rectangle((x0, y - h, x0 + w, y + h), radius=h, fill=(255, 255, 255, int(a * .95)))
            cx, s_ = x0 + 54, 22 * sk
            rang = (30, 136, 229, a) if bosildi else (60, 64, 72, a)
            d.rounded_rectangle((cx - s_ * 1.1, y - s_ * .2, cx - s_ * .55, y + s_ * 1.0), radius=s_ * .15, fill=rang)
            d.rounded_rectangle((cx - s_ * .45, y - s_ * .25, cx + s_ * 1.05, y + s_ * 1.0), radius=s_ * .3, fill=rang)
            d.polygon([(cx - s_ * .45, y - s_ * .1), (cx - s_ * .05, y - s_ * 1.15), (cx + s_ * .35, y - s_ * 1.05),
                       (cx + s_ * .25, y - s_ * .25)], fill=rang)
            d.text((x0 + 100, y), matn, font=f_l, fill=(40, 44, 52, a), anchor="lm")
        bolak = img.crop((0, Y0, _QB_W, _QB_H)).convert("RGBA")
        img.paste(Image.alpha_composite(bolak, qat).convert("RGB"), (0, Y0))
        return img

    # --- ovoz: tanlangan kuy (past) + effektlar
    def ovoz(self, yol, kuy=-1, kuch=0.5):
        sr = _QB_SR
        n = int(self.T_oxir * sr) + sr
        s = [0.0] * n
        rnd = random.Random(self.raqam * 31 + 7)
        if kuy is None or not isinstance(kuy, int) or not 0 <= kuy < len(MUSIQALAR):
            kuy = rnd.randrange(len(MUSIQALAR))
        self.kuy = kuy
        kb = musiqa_trek(kuy)
        L = len(kb)
        kuch = max(0.0, min(1.0, kuch)) * .55
        if kuch > 0:
            for i in range(n):
                s[i] = kb[i % L] * kuch

        def ton(t, f0, dav, amp, f1=None, garm=.3):
            j0 = int(t * sr)
            N = int(dav * sr)
            ph = 0.0
            for i in range(N):
                j = j0 + i
                if j >= n:
                    break
                x = i / N
                f = f0 if f1 is None else f0 + (f1 - f0) * x
                ph += 2 * math.pi * f / sr
                env = min(1.0, i / 150) * math.exp(-x * 4)
                s[j] += amp * env * (math.sin(ph) + garm * math.sin(2 * ph))

        def shuv(t, dav, amp):
            j0 = int(t * sr)
            N = int(dav * sr)
            a1 = a2 = 0.0
            r_ = random.Random(int(t * 1000))
            for i in range(N):
                j = j0 + i
                if j >= n:
                    break
                x = i / N
                k = .02 + .2 * math.sin(math.pi * x)
                a1 += k * (r_.uniform(-1, 1) - a1)
                a2 += .5 * (a1 - a2)
                s[j] += amp * math.sin(math.pi * x) ** 1.5 * a2 * 3

        ton(0.15, 330, .5, .12, 660)
        for b in self.bosqichlar:
            b0 = b.bosh
            ton(b0 + .05, 520, .25, .08, 780)
            if b.turi == "farq":
                i0, i1 = b.t_izla
                ton(b0 + i0, 880, .35, .07, 1320)
                for k in range(1, int(i1 - i0)):
                    tt = i0 + k
                    oxirgi = i1 - tt <= 3.01
                    ton(b0 + tt, 1500 if k % 2 else 1200, .12 if oxirgi else .05, .08 if oxirgi else .03, garm=0)
                ton(b0 + i1, 620, .55, .09, 310)                       # vaqt tugadi
                for k, tt in enumerate(b.ochish):                      # har bir farq — ding
                    ton(b0 + tt, 660 * 2 ** (k * 2 / 12), .35, .08)
                j0 = b0 + b.t_javob[0]
                for k, f in enumerate((523, 659, 784, 1047)):
                    ton(j0 + k * .09, f, .5, .07)
                continue
            if b.turi == "stakan":
                ton(b0 + b.t_kor[0] + .1, 660, .35, .07)
                for t0, d_ in b.zarblar:
                    shuv(b0 + t0, max(.18, d_), .09)
            else:
                ton(b0 + b.t_kor[0], 880, .4, .07)
                h0, h1 = b.t_harakat
                tt = h0
                while tt < h1 - .2:                     # tik-tak
                    ton(b0 + tt, 1500 if int(tt * 2) % 2 == 0 else 1200, .05, .035, garm=0)
                    tt += .5
            s0, s1 = b.t_sanoq
            for k in range(3):
                ton(b0 + s0 + k * (s1 - s0) / 3, 700 + k * 120, .12, .09, garm=0)
            q0, q1 = b.t_savol
            tt = q0
            while tt < q1 - .1:
                ton(b0 + tt, 1100, .04, .03, garm=0)
                tt += .45
            j0 = b0 + b.t_javob[0]
            for k, f in enumerate((523, 659, 784, 1047)):
                ton(j0 + k * .09, f, .5, .07)
        o0 = self.T_oxir_bosh
        for k, f in enumerate((392, 523, 659, 784)):
            ton(o0 + .2 + k * .12, f, .7, .07)
        if self.bezak.get("obuna"):
            ton(4.8, 990, .1, .1, 700, garm=0)
        if self.bezak.get("layk"):
            ton(o0 + 1.6, 1180, .1, .1, 850, garm=0)
        oxir = self.T_oxir
        for i in range(n):
            t = i / sr
            if t < .4:
                s[i] *= t / .4
            if t > oxir - 1.2:
                s[i] *= max(0.0, (oxir - t) / 1.2)
        eng = max(1e-6, max(abs(v) for v in s))
        k_ = min(.88 / eng, 3.0)
        wav_yoz(yol, [v * k_ for v in s], sr)


def topqir_muqova(sahna, yol):
    """Muqova: eng qiziq bosqichning savol payti + katta «TOPA OLASANMI?»."""
    T = QB_MATN[sahna.til]
    i = max(range(len(sahna.bosqichlar)), key=lambda k: (sahna.bosqichlar[k].boss,
                                                         sahna.bosqichlar[k].turi == "stakan", k))
    b = sahna.bosqichlar[i]
    t = b.bosh + (b.t_kor[0] + b.t_kor[1]) / 2 if b.turi == "stakan" else b.bosh + 1.2
    img = b.asos().convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    b.chiz(img, d, t - b.bosh, T)
    img = img.convert("RGBA")
    qat = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(qat)
    d.rectangle([0, 0, _QB_W, 330], fill=(0, 0, 0, 235 if b.turi == "farq" else 150))
    m1 = T["muqova1"]
    o_ = _qb_sigdir(d, m1, 120, _QB_W - 60)
    _qb_matn(d, (_QB_W / 2, 120), m1, o_, rang=(255, 214, 64), chiziq=6, chiziq_rang=(80, 20, 10))
    m2 = (T["muqova_f"].format(n=b.n) if b.turi == "farq" else
          T["muqova_s"] if b.turi == "stakan" else T["muqova_sh"])
    _qb_matn(d, (_QB_W / 2, 250), m2, _qb_sigdir(d, m2, 64, _QB_W - 80), rang=(255, 255, 255), chiziq=3,
             chiziq_rang=(20, 20, 30))
    # katta savol belgisi
    _qb_matn(d, (_QB_W - 150, 1520), "?", 300, rang=(255, 214, 64), chiziq=8, chiziq_rang=(80, 20, 10))
    d.rounded_rectangle([40, 1690, 40 + d.textlength(f"#{sahna.raqam}", font=shrift(44)) + 50, 1770], radius=40,
                        fill=(0, 0, 0, 140))
    d.text((65, 1730), f"#{sahna.raqam}", font=shrift(44), fill=(255, 255, 255, 230), anchor="lm")
    img = Image.alpha_composite(img, qat).convert("RGB")
    img.save(yol, quality=92)
    return yol


def topqir_youtube(sahna):
    u = f"\n\n{KANAL['user']}" if KANAL["user"] else ""
    raqam, til = sahna.raqam, sahna.til
    turlar = set(b.turi for b in sahna.bosqichlar)
    boss = any(b.boss for b in sahna.bosqichlar)
    javoblar = "\n".join(f"{k + 1}) " + ", ".join(str(j) for j in b.javob) for k, b in enumerate(sahna.bosqichlar))
    if turlar == {"farq"}:
        nlar = ", ".join(str(b.n) for b in sahna.bosqichlar)
        if til == "uz":
            nomi = (f"Farqni top! 🔍 {int(_FQ_VAQT)} soniyada top" + (" | BOSS bosqich" if boss else "")
                    + f" | Topqir bolajon #{raqam} #shorts")
            tavsif = ("Topqir bolajon 🧠 Farqni top!\n"
                      f"Ikki rasm orasidagi farqlarni {int(_FQ_VAQT)} soniyada topa olasanmi? Diqqat bilan qara 👀\n"
                      f"Har bosqichdagi farqlar soni: {nlar}\nNechtasini topding? Izohda yoz 👇\n\n"
                      "Rasmlar, musiqa va ovozlar: Bilimjon Studio (original)"
                      f"{u}\n\n#farqnitop #topqirbolajon #diqqat #bolalaruchun #boshqotirma #shorts")
            teglar = "farqni top, farqlarni top, diqqat o'yini, bolalar uchun, boshqotirma, rasm o'yini, shorts"
        else:
            nomi = (f"Spot the Difference! 🔍 {int(_FQ_VAQT)} Seconds" + (" | BOSS LEVEL" if boss else "")
                    + f" | Topqir bolajon #{raqam} #shorts")
            tavsif = ("Spot the difference for kids 🧠\n"
                      f"Can you find all the differences between the two pictures in {int(_FQ_VAQT)} seconds? 👀\n"
                      f"Differences per level: {nlar}\nHow many did you find? Comment below 👇\n\n"
                      "Pictures, music and sounds: Bilimjon Studio (original)"
                      f"{u}\n\n#spotthedifference #findthedifference #kids #brainteaser #shorts")
            teglar = "spot the difference, find the difference, focus test, kids games, brain teaser, puzzle, shorts"
        return dict(nomi=nomi[:100], tavsif=tavsif, teglar=teglar)
    if til == "uz":
        if turlar == {"stakan"}:
            nomi = "Koptok qaysi stakanda? 🔴 Diqqatingni sinab ko'r"
        elif turlar == {"sharcha"}:
            nomi = "Ko'zingni uzma! 👀 Sariq sharchani kuzat"
        else:
            nomi = "Topa olasanmi? 👀 Koptok va sharchalar"
        nomi += (" | BOSS bosqich" if boss else "") + f" | Topqir bolajon #{raqam} #shorts"
        tavsif = ("Topqir bolajon 🧠 Diqqat va xotirani charxlovchi o'yin!\n"
                  "Stakanlar aralashadi, sharchalar yuguradi — ko'zingni uzmasdan kuzat va javobni izohda yoz 👇\n\n"
                  f"Bosqichlar: {len(sahna.bosqichlar)}\nJavoblar (avval o'zing top!):\n{javoblar}\n\n"
                  "Musiqa va ovozlar: Bilimjon Studio (original)"
                  f"{u}\n\n#topqirbolajon #diqqat #bolalaruchun #boshqotirma #shorts")
        teglar = "diqqat o'yini, koptok qaysi stakanda, bolalar uchun, boshqotirma, mantiq, xotira, shorts"
    else:
        if turlar == {"stakan"}:
            nomi = "Which Cup Has the Ball? 🔴 Test Your Focus"
        elif turlar == {"sharcha"}:
            nomi = "Keep Your Eyes On It! 👀 Track the Gold Ball"
        else:
            nomi = "Can You Find It? 👀 Cups & Balls Challenge"
        nomi += (" | BOSS LEVEL" if boss else "") + f" | Topqir bolajon #{raqam} #shorts"
        tavsif = ("A fun focus and memory game for kids 🧠\n"
                  "Cups shuffle, balls bounce — keep your eyes on it and write your answer in the comments 👇\n\n"
                  f"Levels: {len(sahna.bosqichlar)}\nAnswers (try first!):\n{javoblar}\n\n"
                  "Music and sounds: Bilimjon Studio (original)"
                  f"{u}\n\n#focus #shellgame #kids #brainteaser #shorts")
        teglar = "shell game, which cup, focus test, kids games, brain teaser, memory game, shorts"
    return dict(nomi=nomi[:100], tavsif=tavsif, teglar=teglar)


def topqir_davomiyligi(uslub, daraja, bosqichlar, boss, raqam=1):
    """Taxminiy video uzunligi (soniya) — oynada ko'rsatish uchun."""
    try:
        s = _QbSahna(raqam, uslub, daraja, bosqichlar, boss, "uz", None)
        return s.T_oxir
    except Exception:  # noqa
        return 15.0 * bosqichlar + 6


def topqir_video_yarat(chiqish, raqam=1, uslub="aralash", daraja="orta", bosqichlar=3, boss=True, kuy=-1,
                       til="uz", bezak=None, progress=None, kanal_nomi="", kanal_user="", kanal_rasm="",
                       musiqa=0.5):
    """Topqir bolajon: bitta Shorts video. raqam — video raqami (urug'), kuy — MUSIQALAR raqami yoki -1 (tasodifiy)."""
    kanal_tayyorla(kanal_nomi, kanal_user, kanal_rasm)
    if progress:
        progress(0, 1, "Bosqichlar tayyorlanmoqda...")
    s = _QbSahna(raqam, uslub, daraja, bosqichlar, boss, til, bezak)
    if progress:
        progress(0, 1, "Musiqa va ovozlar tayyorlanmoqda...")
    asos = os.path.splitext(chiqish)[0]
    wav = asos + "_ovoz.wav"
    s.ovoz(wav, kuy, musiqa)
    n = int(s.T_oxir * _QB_FPS)
    flags = 0x08000000 if os.name == "nt" else 0
    p = subprocess.Popen(
        [ffmpeg_topish(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", f"{_QB_W}x{_QB_H}", "-r", str(_QB_FPS), "-i", "-", "-i", wav,
         "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-g", str(_QB_FPS * 2), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest",
         "-movflags", "+faststart", chiqish],
        stdin=subprocess.PIPE, creationflags=flags)
    try:
        for fi in range(n):
            _kadr_yoz(p, s.kadr(fi / _QB_FPS).tobytes())
            if progress and fi % 30 == 0:
                progress(fi, n, f"Kadrlar {fi}/{n}")
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg videoni yoza olmadi")
    finally:
        try:
            p.stdin.close()
        except Exception:  # noqa
            pass
        try:
            os.remove(wav)
        except OSError:
            pass
    muq = topqir_muqova(s, asos + "_muqova.jpg")
    natija = [dict(yol=chiqish, turi="shorts", qism=None, davom=s.T_oxir, muqova=muq,
                   youtube=topqir_youtube(s))]
    if progress:
        progress(n, n, "Tayyor")
    return natija

# =================================================================== PAPKA
# 3.6: tayyor videolar Ish stolidagi «Bilimjon Studio videolari» papkasiga joylanadi.
# Har bir video o'z papkasida: video.mp4, muqova.jpg, youtube_matni.txt (nomi, tavsif, teglar).
VIDEOLAR_PAPKASI = "Bilimjon Studio videolari"


def ish_stoli():
    """Ish stoli (Desktop) papkasi. Windows'da OneDrive'ga ko'chirilgan bo'lsa ham to'g'ri topadi."""
    if os.name == "nt":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and os.path.isdir(buf.value):
                return buf.value
        except Exception:  # noqa
            pass
    for d in (os.path.join(os.path.expanduser("~"), "Desktop"),
              os.path.join(os.path.expanduser("~"), "Рабочий стол")):
        if os.path.isdir(d):
            return d
    return os.path.expanduser("~")


def videolar_papkasi():
    """Asosiy papka: Ish stoli / Bilimjon Studio videolari (yo'q bo'lsa yaratadi)."""
    p = os.path.join(ish_stoli(), VIDEOLAR_PAPKASI)
    os.makedirs(p, exist_ok=True)
    return p


def vaqtincha_chiqish(fayl_nomi):
    """Video yaratilayotganda vaqtincha joy (asosiy papka ichida, keyin har video o'z papkasiga ko'chadi)."""
    import time
    p = os.path.join(videolar_papkasi(), f".tayyorlanmoqda_{int(time.time() * 1000)}")
    os.makedirs(p, exist_ok=True)
    return os.path.join(p, fayl_nomi)


def _papka_nomi_toza(s):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", s).strip(" .")
    return s or "video"


def papkalarga_joyla(natija, bolim, qoshimcha=""):
    """
    video_yarat/bayroq_video_yarat/... natijasini asosiy papkaga joylaydi:
    har bir video uchun «2026-12-06 15-30 Bayroqjon Long» kabi papka, ichida
    video.mp4, muqova.jpg va youtube_matni.txt. natija dagi 'yol', 'muqova' yangilanadi, 'papka' qo'shiladi.
    """
    import time
    if not natija:
        return natija
    asosiy = videolar_papkasi()
    sana = time.strftime("%Y-%m-%d %H-%M")
    eski_papkalar = set()
    for n in natija:
        turi = "Shorts" if n.get("turi") == "shorts" else "Long"
        if n.get("qism"):
            turi += f" {n['qism']}-qism"
        nom = _papka_nomi_toza(" ".join(x for x in (sana, bolim, qoshimcha, turi) if x))
        papka, k = os.path.join(asosiy, nom), 2
        while os.path.exists(papka):
            papka, k = os.path.join(asosiy, f"{nom} ({k})"), k + 1
        os.makedirs(papka)
        eski_papkalar.add(os.path.dirname(os.path.abspath(n["yol"])))
        video = os.path.join(papka, "video.mp4")
        shutil.move(n["yol"], video)
        n["yol"] = video
        if n.get("muqova") and os.path.isfile(n["muqova"]):
            muq = os.path.join(papka, "muqova" + (os.path.splitext(n["muqova"])[1] or ".jpg"))
            shutil.move(n["muqova"], muq)
            n["muqova"] = muq
        yt = n.get("youtube") or {}
        with open(os.path.join(papka, "youtube_matni.txt"), "w", encoding="utf-8") as f:
            f.write("NOMI:\n" + yt.get("nomi", "") + "\n\n")
            f.write("TAVSIF:\n" + yt.get("tavsif", "") + "\n\n")
            f.write("TEGLAR:\n" + yt.get("teglar", "") + "\n")
        n["papka"] = papka
    # vaqtincha papkani tozalash (umumiy _youtube.txt endi kerak emas)
    for p in eski_papkalar:
        if os.path.basename(p).startswith(".tayyorlanmoqda_"):
            shutil.rmtree(p, ignore_errors=True)
    return natija


def vaqtincha_tozala(yol):
    """Xato bo'lsa yarim tayyor vaqtincha papkani o'chiradi."""
    p = os.path.dirname(os.path.abspath(yol))
    if os.path.basename(p).startswith(".tayyorlanmoqda_"):
        shutil.rmtree(p, ignore_errors=True)


# =================================================================== GPT
SOZLAMA_FAYL = os.path.join(os.path.expanduser("~"), ".matematika_video.json")


def sozlama_oqi():
    try:
        with open(SOZLAMA_FAYL, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def sozlama_yoz(s):
    try:
        with open(SOZLAMA_FAYL, "w", encoding="utf-8") as f:
            json.dump(s, f)
    except OSError:
        pass


AI_TIZIM = ("Sen bolalar uchun matematika o'qituvchisisan. Foydalanuvchi buyrug'iga ko'ra "
             "misollar tuz. Faqat JSON qaytar: {\"misollar\": [\"3+4\", \"12-5\", \"6*7\", \"18/3\"]}. "
             "Faqat butun musbat sonlar va + - * / amallari. Javoblar butun va manfiy emas "
             "bo'lsin. Agar boshqacha aytilmasa, misollarni osondan qiyinga tartibla.")
AI_PROVAYDER = {
    "openai": dict(nom="OpenAI (GPT)", model="gpt-4o-mini", kalit_boshi=("sk-",),
                   sayt="https://platform.openai.com/api-keys"),
    "gemini": dict(nom="Google Gemini (bepul)", model="", kalit_boshi=("AIza", "AQ."),
                   sayt="https://aistudio.google.com/apikey"),
}


def _misollar_json(matn_):
    matn_ = matn_.strip()
    if matn_.startswith("```"):
        matn_ = matn_.strip("`")
        matn_ = matn_[matn_.find("{"):]
    return [str(m) for m in json.loads(matn_[matn_.find("{"):matn_.rfind("}") + 1]).get("misollar", [])]


GEMINI_TANLANGAN = [None]   # oxirgi muvaffaqiyatli ishlatilgan model (oyna model maydonini yangilaydi)


def _gemini_sorov(url, api_kalit, data=None):
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                          "x-goog-api-key": api_kalit})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)


def _gemini_versiya(nom):
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", nom)
    return float(m.group(1)) if m else 0.0


def gemini_model_tanla(api_kalit, chetla=()):
    """Google'dan mavjud modellar ro'yxatini olib, matn uchun eng mos «flash» modelini tanlaydi."""
    modellar, sahifa = [], ""
    for _ in range(5):
        url = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200" + (
            f"&pageToken={sahifa}" if sahifa else "")
        j = _gemini_sorov(url, api_kalit)
        modellar += j.get("models", [])
        sahifa = j.get("nextPageToken")
        if not sahifa:
            break
    nomlar = [m["name"].split("/", 1)[-1] for m in modellar
              if "generateContent" in m.get("supportedGenerationMethods", []) and "gemini" in m.get("name", "")]
    nomlar = [n for n in nomlar if n not in chetla] or nomlar
    yomon = ("image", "tts", "audio", "live", "embedding", "vision", "robotics", "computer", "thinking", "exp")

    def baho(n):
        return (("flash" in n) * 4 + ("lite" not in n) * 2 + ("preview" not in n) * 1 - any(y in n for y in yomon) * 10,
                _gemini_versiya(n), "latest" in n)
    if not nomlar:
        raise RuntimeError("Gemini kalitingiz uchun birorta ham matn modeli topilmadi.")
    return max(nomlar, key=baho)


def gemini_misollar(buyruq, api_kalit, model=""):
    so_rov = json.dumps({
        "systemInstruction": {"parts": [{"text": AI_TIZIM}]},
        "contents": [{"role": "user", "parts": [{"text": buyruq}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }).encode()
    sinalgan = set()
    band = 0
    for _ in range(6):
        if not model:
            try:
                model = gemini_model_tanla(api_kalit, sinalgan)
            except urllib.error.HTTPError as e:
                if e.code in (400, 401, 403):
                    raise RuntimeError("Gemini kalitni qabul qilmadi (xato " + str(e.code) + ").\n"
                                       "aistudio.google.com/apikey sahifasida kalitni qaytadan nusxalab, «📋 Qo'yish» ni bosing.")
                raise RuntimeError(f"Gemini modellar ro'yxatini olib bo'lmadi (xato {e.code}).")
            except urllib.error.URLError as e:
                raise RuntimeError(f"Internetga ulanib bo'lmadi: {e.reason}")
            if model in sinalgan:
                break
        sinalgan.add(model)
        try:
            javob = _gemini_sorov(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  api_kalit, so_rov)
        except urllib.error.HTTPError as e:
            xabar = e.read().decode(errors="ignore")
            if e.code == 404:          # model eskirgan/yo'q — mavjud modellardan o'zi tanlaydi
                model = ""
                continue
            if e.code in (500, 502, 503, 504):   # Google serveri band — kutib, keyin boshqa model
                band += 1
                time.sleep(min(2 * band, 6))
                if band % 2 == 0:
                    model = ""
                else:
                    sinalgan.discard(model)
                continue
            if e.code in (400, 401, 403):
                raise RuntimeError("Gemini kalitni qabul qilmadi (xato " + str(e.code) + ").\n"
                                   "aistudio.google.com/apikey sahifasida kalitni qaytadan nusxalab, «📋 Qo'yish» ni bosing.\n\n"
                                   + xabar[:300])
            if e.code == 429:
                raise RuntimeError("Gemini bepul cheklovi tugadi. Biroz kutib (yoki ertaga) qayta urinib ko'ring.")
            raise RuntimeError(f"Gemini xatosi {e.code}: {xabar[:300]}")
        except urllib.error.URLError as e:
            raise RuntimeError(f"Internetga ulanib bo'lmadi: {e.reason}")
        try:
            matn_ = "".join(q.get("text", "") for q in javob["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError):
            raise RuntimeError("Gemini javob bermadi (so'rov bloklangan bo'lishi mumkin). Buyruqni o'zgartirib ko'ring.")
        GEMINI_TANLANGAN[0] = model
        return _misollar_json(matn_)
    if band:
        raise RuntimeError("Google Gemini serverlari hozir juda band (bu dasturda emas, Google tomonida).\n"
                           "5-10 daqiqadan keyin tugmani yana bosing.")
    raise RuntimeError("Mos Gemini modeli topilmadi. Keyinroq qayta urinib ko'ring.")


def ai_misollar(provayder, buyruq, api_kalit, model):
    if provayder == "gemini":
        return gemini_misollar(buyruq, api_kalit, model)
    return gpt_misollar(buyruq, api_kalit, model or AI_PROVAYDER["openai"]["model"])


def gpt_misollar(buyruq, api_kalit, model="gpt-4o-mini"):
    tizim = AI_TIZIM
    so_rov = json.dumps({
        "model": model,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": tizim},
                     {"role": "user", "content": buyruq}],
    }).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions", data=so_rov,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_kalit}"})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            javob = json.load(r)
    except urllib.error.HTTPError as e:
        xabar = e.read().decode(errors="ignore")
        if e.code == 401:
            raise RuntimeError("API kalit noto'g'ri (401).")
        raise RuntimeError(f"OpenAI xatosi {e.code}: {xabar[:300]}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Internetga ulanib bo'lmadi: {e.reason}")
    return _misollar_json(javob["choices"][0]["message"]["content"])


# =================================================================== YANGILANISH
# Yangi versiyalar GitHub'dagi loyihadan olinadi.
YANGILANISH_MANZIL = os.environ.get(
    "MATEMATIKA_YANGILANISH",
    "https://raw.githubusercontent.com/muzaffar1301/matematika-video/main/")


def _versiya_son(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v)))


def _yuklab_ol(nom, timeout=20):
    url = YANGILANISH_MANZIL + nom
    req = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def yangilanish_tekshir():
    """Yangi versiya bo'lsa {'versiya', 'izoh'} qaytaradi, aks holda None."""
    malumot = json.loads(_yuklab_ol("versiya.json").decode("utf-8"))
    if _versiya_son(malumot.get("versiya", "0")) > _versiya_son(VERSIYA):
        return malumot
    return None


def yangilanish_ornat():
    """Yangi kodni yuklab oladi, tekshiradi va joriy faylni almashtiradi (eskisi zaxiraga)."""
    kod = _yuklab_ol("MatematikaVideo.py", timeout=60)
    matn_ = kod.decode("utf-8")
    compile(matn_, "MatematikaVideo.py", "exec")          # buzuq fayl o'rnatilmasin
    if "VERSIYA =" not in matn_ or "def video_yarat" not in matn_:
        raise RuntimeError("Yuklangan fayl dastur fayliga o'xshamaydi.")
    joriy = os.path.abspath(__file__)
    zaxira = os.path.splitext(joriy)[0] + f"_eski_{VERSIYA}.py"
    shutil.copy2(joriy, zaxira)
    vaqtinchalik = joriy + ".yangi"
    with open(vaqtinchalik, "wb") as f:
        f.write(kod)
    os.replace(vaqtinchalik, joriy)
    # Yangi versiya haqiqatan ochilishini sinab ko'ramiz; ochilmasa — eskisini qaytaramiz
    py = sys.executable
    if os.path.basename(py).lower() == "pythonw.exe" and os.path.isfile(os.path.join(os.path.dirname(py), "python.exe")):
        py = os.path.join(os.path.dirname(py), "python.exe")
    try:
        r = subprocess.run([py, joriy, "--sinov"], timeout=120, capture_output=True, text=True,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        ok, xabar = r.returncode == 0, (r.stderr or r.stdout)[-800:]
    except subprocess.TimeoutExpired:
        ok, xabar = False, "sinov vaqti tugadi"
    if not ok:
        shutil.copy2(zaxira, joriy)
        try:
            with open(XATO_LOG, "a", encoding="utf-8") as f:
                f.write(f"\n===== yangilanish sinovdan o'tmadi\n{xabar}\n")
        except OSError:
            pass
        raise RuntimeError("Yangi versiya kompyuteringizda ishga tushmadi, shuning uchun o'rnatilmadi.\n"
                           "Eski versiya o'z joyida. Xato tafsiloti: xatolar.log")
    return zaxira


# =================================================================== BELGI (IKONKA)
IKONKA_NOMI = "bilimjon_studio_v1.ico"


def ikonka_rasm(px=256):
    """Raqamjon belgisi: ko'k-binafsha fon, oq kartada "1+2" va sariq yulduzcha."""
    K = 4
    s = px * K
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    fon = Image.new("RGB", (s, s))
    g = ImageDraw.Draw(fon)
    a, b = (37, 99, 235), (124, 58, 237)
    for y in range(s):
        t = y / s
        g.line([(0, y), (s, y)], fill=tuple(int(a[k] * (1 - t) + b[k] * t) for k in range(3)))
    niqob = Image.new("L", (s, s), 0)
    ImageDraw.Draw(niqob).rounded_rectangle([s * .04, s * .04, s * .96, s * .96], radius=s * .24, fill=255)
    img.paste(fon, (0, 0), niqob)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([s * .12, s * .27, s * .88, s * .80], radius=s * .12, fill=(255, 255, 255))
    d.text((s * .5, s * .54), "1+2", font=shrift(int(s * .29)), fill=(30, 41, 59), anchor="mm")
    cx, cy, r = s * .79, s * .2, s * .15
    nuqta = [(cx + (r if i % 2 == 0 else r * .45) * math.cos(-math.pi / 2 + i * math.pi / 5),
              cy + (r if i % 2 == 0 else r * .45) * math.sin(-math.pi / 2 + i * math.pi / 5))
             for i in range(10)]
    d.polygon(nuqta, fill=(250, 204, 21), outline=(217, 119, 6), width=int(s * .015))
    return img.resize((px, px), Image.LANCZOS)


def dastur_ikonka_rasm(px=256):
    """Bilimjon Studio belgisi: ko'k-binafsha fon, oq ekranda to'q sariq "play" va sariq yulduzcha.
    (Raqamjon bo'limi o'z belgisi — ikonka_rasm — bilan qoladi.)"""
    K = 4
    s = px * K
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    fon = Image.new("RGB", (s, s))
    g = ImageDraw.Draw(fon)
    a, b = (79, 70, 229), (219, 39, 119)
    for y in range(s):
        t = y / s
        g.line([(0, y), (s, y)], fill=tuple(int(a[k] * (1 - t) + b[k] * t) for k in range(3)))
    niqob = Image.new("L", (s, s), 0)
    ImageDraw.Draw(niqob).rounded_rectangle([s * .04, s * .04, s * .96, s * .96], radius=s * .24, fill=255)
    img.paste(fon, (0, 0), niqob)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([s * .13, s * .28, s * .87, s * .78], radius=s * .1, fill=(255, 255, 255))
    d.polygon([(s * .41, s * .39), (s * .41, s * .67), (s * .65, s * .53)], fill=(249, 115, 22))
    d.rectangle([s * .4, s * .78, s * .6, s * .84], fill=(255, 255, 255))
    d.rounded_rectangle([s * .28, s * .83, s * .72, s * .88], radius=s * .02, fill=(255, 255, 255))
    cx, cy, r = s * .8, s * .2, s * .14
    nuqta = [(cx + (r if i % 2 == 0 else r * .45) * math.cos(-math.pi / 2 + i * math.pi / 5),
              cy + (r if i % 2 == 0 else r * .45) * math.sin(-math.pi / 2 + i * math.pi / 5))
             for i in range(10)]
    d.polygon(nuqta, fill=(250, 204, 21), outline=(217, 119, 6), width=int(s * .015))
    return img.resize((px, px), Image.LANCZOS)


def ikonka_yoli():
    """Belgi faylini (.ico) dastur yonida yaratadi (yo'q bo'lsa) va yo'lini qaytaradi."""
    yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), IKONKA_NOMI)
    if not os.path.isfile(yol):
        dastur_ikonka_rasm(256).save(yol, sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                                          (64, 64), (128, 128), (256, 256)])
    return yol


def ish_stoli_yorligi():
    """
    Windows ish stolida "Bilimjon Studio" yorlig'ini yangi belgi bilan yaratadi
    va eski "Matematika Video" / "Raqamjon" yorliqlarini o'chiradi.
    """
    if os.name != "nt":
        return False
    ico = ikonka_yoli()
    skript = os.path.abspath(__file__)
    pyw = sys.executable
    if pyw.lower().endswith("python.exe"):
        w = pyw[:-len("python.exe")] + "pythonw.exe"
        if os.path.isfile(w):
            pyw = w
    q = lambda x: x.replace("'", "''")  # PowerShell uchun
    ps = (
        "$d=[Environment]::GetFolderPath('Desktop');"
        "foreach($n in @('Matematika Video.lnk','Raqamjon.lnk')){$old=Join-Path $d $n;"
        "if(Test-Path $old){Remove-Item $old -Force}};"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Bilimjon Studio.lnk'));"
        f"$s.TargetPath='{q(pyw)}';"
        f"$s.Arguments='\"{q(skript)}\"';"
        f"$s.WorkingDirectory='{q(os.path.dirname(skript))}';"
        f"$s.IconLocation='{q(ico)},0';"
        "$s.Description='Bilimjon Studio - bolalar uchun bilim videolari';"
        "$s.Save()"
    )
    import base64
    kod = base64.b64encode(ps.encode("utf-16-le")).decode("ascii")  # qo'shtirnoq muammosiz
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-EncodedCommand", kod],
                       creationflags=0x08000000, capture_output=True, timeout=30)
    return r.returncode == 0


# =================================================================== OYNA
def oyna(sinov=False):
    import tkinter as tk
    from tkinter import ttk, messagebox, filedialog

    s = sozlama_oqi()
    root = tk.Tk()
    if sinov:
        root.withdraw()
    root.title(f"{DASTUR_NOMI} {VERSIYA} — bolalar uchun bilim videolari")
    balandlik = min(940, root.winfo_screenheight() - 80)
    root.geometry(f"{min(1080, root.winfo_screenwidth() - 40)}x{balandlik}")
    root.minsize(700, 640)
    try:
        root.tk.call("tk", "scaling", 1.3)
    except tk.TclError:
        pass
    # Oyna belgisi
    try:
        if os.name == "nt":
            root.iconbitmap(ikonka_yoli())
        else:
            from PIL import ImageTk
            root._belgi = ImageTk.PhotoImage(dastur_ikonka_rasm(64))
            root.iconphoto(True, root._belgi)
    except Exception:  # noqa
        pass
    # Ish stoli yorlig'ini bir marta yangilaymiz (yangi nom va belgi)
    if s.get("yorliq_belgi") != IKONKA_NOMI:
        def _yorliq():
            try:
                if ish_stoli_yorligi():
                    s["yorliq_belgi"] = IKONKA_NOMI
                    sozlama_yoz({**sozlama_oqi(), "yorliq_belgi": IKONKA_NOMI})
            except Exception:  # noqa
                pass
        threading.Thread(target=_yorliq, daemon=True).start()

    # ================================================================ USLUB (dizayn)
    FON_R, OQ_R, CHIZIQ = "#eef2f7", "#ffffff", "#e2e8f0"
    MATN_R, XIRA_R, OCH_R = "#1e293b", "#64748b", "#94a3b8"
    KOK, BINAFSHA, SARIQ_R, YASHIL_R = "#2563eb", "#7c3aed", "#ea580c", "#16a34a"
    SHRIFT = "Segoe UI" if os.name == "nt" else "DejaVu Sans"
    root.configure(bg=FON_R)

    uslub = ttk.Style()
    uslub.theme_use("clam")
    uslub.configure(".", background=OQ_R, foreground=MATN_R, font=(SHRIFT, 10),
                    bordercolor=CHIZIQ, lightcolor=CHIZIQ, darkcolor=CHIZIQ, focuscolor=OQ_R)
    uslub.configure("TFrame", background=OQ_R)
    uslub.configure("Fon.TFrame", background=FON_R)
    uslub.configure("TLabel", background=OQ_R, foreground=MATN_R)
    uslub.configure("Yorliq.TLabel", foreground="#475569", font=(SHRIFT, 10, "bold"))
    uslub.configure("Izoh.TLabel", foreground=OCH_R, font=(SHRIFT, 9))
    for nom in ("TEntry", "TSpinbox"):
        uslub.configure(nom, fieldbackground="#f8fafc", bordercolor="#cbd5e1", lightcolor="#f8fafc",
                        darkcolor="#f8fafc", padding=7, arrowcolor=XIRA_R)
        uslub.map(nom, bordercolor=[("focus", KOK)], lightcolor=[("focus", KOK)])

    def tugma_uslubi(nom, fon, rang, faol, chegara=None, shrift=(SHRIFT, 10, "bold"), padding=(14, 8)):
        uslub.configure(nom, background=fon, foreground=rang, bordercolor=chegara or fon,
                        lightcolor=fon, darkcolor=fon, font=shrift, padding=padding, relief="flat")
        uslub.map(nom, background=[("disabled", "#cbd5e1"), ("pressed", faol), ("active", faol)],
                  lightcolor=[("active", faol)], darkcolor=[("active", faol)],
                  foreground=[("disabled", "#f8fafc")])
    tugma_uslubi("TButton", "#f1f5f9", "#334155", "#e2e8f0", CHIZIQ)
    tugma_uslubi("Kok.TButton", KOK, "#ffffff", "#1d4ed8")
    tugma_uslubi("Binafsha.TButton", BINAFSHA, "#ffffff", "#6d28d9")
    tugma_uslubi("Sariq.TButton", "#fff7ed", "#c2410c", "#ffedd5", "#fed7aa")
    tugma_uslubi("Katta.TButton", YASHIL_R, "#ffffff", "#15803d", shrift=(SHRIFT, 15, "bold"),
                 padding=(20, 14))
    tugma_uslubi("Sarlavha.TButton", "#f1f5f9", "#334155", "#e2e8f0", CHIZIQ, padding=(12, 7))

    # Tanlov "chip" tugmalari (til, format) va yoqish/o'chirish tugmachalari
    uslub.configure("Chip.Toolbutton", background=OQ_R, foreground="#475569", bordercolor=CHIZIQ,
                    lightcolor=OQ_R, darkcolor=OQ_R, padding=(14, 6), font=(SHRIFT, 10, "bold"))
    uslub.map("Chip.Toolbutton", background=[("selected", "#eff6ff"), ("active", "#f8fafc")],
              foreground=[("selected", "#1d4ed8")], bordercolor=[("selected", KOK)],
              lightcolor=[("selected", "#eff6ff")], darkcolor=[("selected", "#eff6ff")])
    uslub.configure("Tog.Toolbutton", background="#f1f5f9", foreground=XIRA_R, bordercolor=CHIZIQ,
                    lightcolor="#f1f5f9", darkcolor="#f1f5f9", padding=(12, 5), font=(SHRIFT, 10, "bold"))
    uslub.map("Tog.Toolbutton", background=[("selected", YASHIL_R)], foreground=[("selected", "#ffffff")],
              bordercolor=[("selected", YASHIL_R)], lightcolor=[("selected", YASHIL_R)],
              darkcolor=[("selected", YASHIL_R)])
    uslub.configure("Horizontal.TScale", background=YASHIL_R, troughcolor=CHIZIQ, bordercolor=OQ_R,
                    lightcolor=YASHIL_R, darkcolor=YASHIL_R, sliderthickness=18)
    uslub.configure("Horizontal.TProgressbar", background=KOK, troughcolor=CHIZIQ, bordercolor=FON_R,
                    lightcolor=KOK, darkcolor=KOK, thickness=10)
    uslub.configure("TScrollbar", background="#f1f5f9", troughcolor=OQ_R, bordercolor=OQ_R,
                    arrowcolor=OCH_R, lightcolor="#f1f5f9", darkcolor="#f1f5f9")
    uslub.configure("TNotebook", background=OQ_R, bordercolor=CHIZIQ)
    uslub.configure("TNotebook.Tab", padding=(14, 6), font=(SHRIFT, 10, "bold"))

    # Fondagi jarayonlar oynaga faqat shu navbat orqali xabar beradi
    navbat = queue.Queue()

    def navbatni_tekshir():
        while True:
            try:
                f = navbat.get_nowait()
            except queue.Empty:
                break
            f()
        root.after(100, navbatni_tekshir)
    root.after(100, navbatni_tekshir)

    def keyin(f, *a):
        navbat.put(lambda: f(*a))

    from PIL import ImageTk
    root._rasmlar = []   # Tk rasmlari o'chib ketmasligi uchun

    def tk_rasm(pil):
        r = ImageTk.PhotoImage(pil)
        root._rasmlar.append(r)
        return r

    # ================================================================ SARLAVHA QATORI
    sarlavha_q = tk.Frame(root, bg=OQ_R, highlightthickness=0)
    sarlavha_q.pack(fill="x")
    tk.Frame(root, bg=CHIZIQ, height=1).pack(fill="x")
    ichki = tk.Frame(sarlavha_q, bg=OQ_R)
    ichki.pack(fill="x", padx=22, pady=12)
    orqaga = ttk.Button(ichki, text="←  Bosh sahifa", style="Sarlavha.TButton")
    tk.Label(ichki, image=tk_rasm(dastur_ikonka_rasm(46)), bg=OQ_R).pack(side="left")
    nq = tk.Frame(ichki, bg=OQ_R)
    nq.pack(side="left", padx=12)
    nq1 = tk.Frame(nq, bg=OQ_R)
    nq1.pack(anchor="w")
    tk.Label(nq1, text=DASTUR_NOMI, font=(SHRIFT, 20, "bold"), fg=KOK, bg=OQ_R).pack(side="left")
    tk.Label(nq1, text=f" v{VERSIYA} ", font=(SHRIFT, 9, "bold"), fg="#4f46e5", bg="#eef2ff").pack(
        side="left", padx=8, pady=(6, 0))
    tk.Label(nq, text="Bolalar uchun bilim videolari: matematika, bayroqlar va boshqalar", font=(SHRIFT, 10), fg=XIRA_R,
             bg=OQ_R).pack(anchor="w")
    yang_tugma = ttk.Button(ichki, text="🔄  Yangilanishni tekshirish", style="Sarlavha.TButton")
    yang_tugma.pack(side="right")
    yang_xabar = ttk.Label(ichki, text="", foreground=YASHIL_R, font=(SHRIFT, 10, "bold"))
    yang_xabar.pack(side="right", padx=12)

    def yangilash_tekshir(jim=False):
        yang_tugma.state(["disabled"])
        if not jim:
            yang_xabar.config(text="Tekshirilmoqda...", foreground=XIRA_R)

        def ish():
            try:
                keyin(yangilash_natija, yangilanish_tekshir(), None, jim)
            except Exception as e:  # noqa
                xato_yoz()
                keyin(yangilash_natija, None, str(e), jim)
        threading.Thread(target=ish, daemon=True).start()

    def yangilash_natija(m, xato, jim):
        yang_tugma.state(["!disabled"])
        if xato:
            yang_xabar.config(text="" if jim else "Internetga ulanib bo'lmadi.", foreground="#dc2626")
            return
        if not m:
            yang_xabar.config(text="" if jim else "✓ Sizda eng yangi versiya", foreground=YASHIL_R)
            return
        yang_xabar.config(text=f"🆕 {m['versiya']} versiya chiqdi!", foreground=KOK)
        izoh = m.get("izoh", "")
        if messagebox.askyesno(
                "Yangilanish bor",
                f"Yangi versiya: {m['versiya']}  (sizda: {VERSIYA})\n\n{izoh}\n\nHozir yangilaymi?"):
            yang_tugma.state(["disabled"])
            yang_xabar.config(text="Yuklanmoqda...", foreground=XIRA_R)

            def ish():
                try:
                    yangilanish_ornat()
                    keyin(ornatildi, None)
                except Exception as e:  # noqa
                    xato_yoz()
                    keyin(ornatildi, str(e))
            threading.Thread(target=ish, daemon=True).start()

    def ornatildi(xato):
        yang_tugma.state(["!disabled"])
        if xato:
            yang_xabar.config(text="Yangilashda xato.", foreground="#dc2626")
            messagebox.showerror("Xato", f"Yangilab bo'lmadi:\n{xato}\n\nEski versiya o'z joyida qoldi.")
            return
        messagebox.showinfo(DASTUR_NOMI, f"{DASTUR_NOMI} yangilandi! Endi qayta ochiladi.")
        saqla()
        subprocess.Popen([sys.executable, os.path.abspath(__file__)],
                         cwd=os.path.dirname(os.path.abspath(__file__)))
        root.destroy()
    yang_tugma.config(command=yangilash_tekshir)
    if not sinov:
        root.after(2500, lambda: yangilash_tekshir(jim=True))   # ochilganda jimgina tekshiradi
        numpy_ornat_fonda()

    def _tk_xato(*_a):
        xato_yoz("oyna")
        messagebox.showerror("Xato", "Kutilmagan xato yuz berdi. Tafsiloti dastur papkasidagi xatolar.log faylida.")
    root.report_callback_exception = _tk_xato

    # Video yaratilayotganda sarlavhada «To'xtatish» tugmasi chiqadi (hamma bo'limlar uchun)
    toxtat_tugma = ttk.Button(yang_tugma.master, text="⏹  Videoni to'xtatish", style="Sarlavha.TButton",
                              command=lambda: (TOXTAT.set(), toxtat_tugma.config(text="To'xtatilmoqda...")))
    toxtat_korinadi = [False]

    def toxtat_kuzat():
        import time as _t
        faol = _t.time() - OXIRGI_KADR[0] < 2.0
        if faol and not toxtat_korinadi[0]:
            toxtat_tugma.config(text="⏹  Videoni to'xtatish")
            toxtat_tugma.pack(side="right", padx=(0, 12), before=yang_tugma)
        elif not faol and toxtat_korinadi[0]:
            toxtat_tugma.pack_forget()
            TOXTAT.clear()
        toxtat_korinadi[0] = faol
        root.after(400, toxtat_kuzat)
    root.after(400, toxtat_kuzat)

    # ================================================================ YORDAMCHI: KARTA
    def doira_raqam(ota, raqam, rang, fon=OQ_R):
        c = tk.Canvas(ota, width=30, height=30, bg=fon, highlightthickness=0)
        c.create_oval(1, 1, 29, 29, fill=rang, outline=rang)
        c.create_text(15, 15, text=str(raqam), fill="#ffffff", font=(SHRIFT, 11, "bold"))
        return c

    def karta_(ota, raqam, nom, rang, izoh=""):
        """Oq karta: rangli raqam + sarlavha; ichki (tana) ramkani qaytaradi."""
        k = tk.Frame(ota, bg=OQ_R, highlightthickness=1, highlightbackground=CHIZIQ)
        bosh = tk.Frame(k, bg=OQ_R)
        bosh.pack(fill="x", padx=16, pady=(12, 10))
        doira_raqam(bosh, raqam, rang).pack(side="left")
        tk.Label(bosh, text=nom, font=(SHRIFT, 13, "bold"), fg=MATN_R, bg=OQ_R).pack(side="left", padx=10)
        if izoh:
            tk.Label(bosh, text=izoh, font=(SHRIFT, 9), fg=OCH_R, bg=OQ_R).pack(side="right")
        tk.Frame(k, bg="#f1f5f9", height=1).pack(fill="x")
        tana = ttk.Frame(k, padding=(16, 12, 16, 14))
        tana.pack(fill="both", expand=True)
        return k, tana

    # ================================================================ SAHIFALAR
    sahifalar = tk.Frame(root, bg=FON_R)
    sahifalar.pack(fill="both", expand=True)
    bosh_sahifa = tk.Frame(sahifalar, bg=FON_R)
    raqamjon_sahifa = tk.Frame(sahifalar, bg=FON_R)
    bayroq_sahifa = tk.Frame(sahifalar, bg=FON_R)
    himoya_sahifa = tk.Frame(sahifalar, bg=FON_R)
    tanlov_sahifa = tk.Frame(sahifalar, bg=FON_R)
    b_tanlov_sahifa = tk.Frame(sahifalar, bg=FON_R)
    tinch_sahifa = tk.Frame(sahifalar, bg=FON_R)
    t_tanlov_sahifa = tk.Frame(sahifalar, bg=FON_R)
    topqir_sahifa = tk.Frame(sahifalar, bg=FON_R)
    q_tanlov_sahifa = tk.Frame(sahifalar, bg=FON_R)

    def sahifa_och(nom):
        for f in (bosh_sahifa, raqamjon_sahifa, bayroq_sahifa, himoya_sahifa, tanlov_sahifa, b_tanlov_sahifa,
                  tinch_sahifa, t_tanlov_sahifa, topqir_sahifa, q_tanlov_sahifa):
            f.pack_forget()
        if nom in ("tanlov", "b_tanlov", "t_tanlov", "q_tanlov"):
            orqaga.pack(side="right", padx=(12, 0))
            root._tanlovlar[nom]()
            if nom == "b_tanlov" and hasattr(root, "_bayroq_yukla"):
                root._bayroq_yukla()
            {"tanlov": tanlov_sahifa, "b_tanlov": b_tanlov_sahifa, "t_tanlov": t_tanlov_sahifa,
             "q_tanlov": q_tanlov_sahifa}[nom].pack(
                fill="both", expand=True)
            return
        if nom == "bosh":
            orqaga.pack_forget()
            bosh_sahifa.pack(fill="both", expand=True)
        else:
            orqaga.pack(side="right", padx=(12, 0))
            {"bayroq": bayroq_sahifa, "himoya": himoya_sahifa, "tinch": tinch_sahifa,
             "topqir": topqir_sahifa}.get(nom, raqamjon_sahifa).pack(
                fill="both", expand=True)
    orqaga.config(command=lambda: sahifa_och("bosh"))

    # ---------------------------------------------------------------- BOSH SAHIFA
    bi = tk.Frame(bosh_sahifa, bg=FON_R)
    bi.place(relx=0.5, rely=0.45, anchor="center")
    tk.Label(bi, text="Bo'limni tanlang", font=(SHRIFT, 22, "bold"), fg=MATN_R, bg=FON_R).pack()
    tk.Label(bi, text="Qaysi turdagi video yaratamiz?", font=(SHRIFT, 11), fg=XIRA_R,
             bg=FON_R).pack(pady=(4, 24))
    kq = tk.Frame(bi, bg=FON_R)
    kq.pack()

    def bolim_kartasi(ota, raqam, nom, izoh, rasm, rang, faol, belgi=None, buyruq_=None):
        fon = OQ_R if faol else "#f1f5f9"
        k = tk.Frame(ota, bg=fon, highlightthickness=2 if faol else 1,
                     highlightbackground=rang if faol else "#cbd5e1", width=200, height=380)
        k.pack_propagate(False)
        bq = tk.Frame(k, bg=fon)
        bq.pack(fill="x", padx=16, pady=(18, 0))
        doira_raqam(bq, raqam, rang if faol else "#94a3b8", fon).pack(side="left")
        if belgi:
            tk.Label(bq, text=belgi, font=(SHRIFT, 9, "bold"), fg="#92400e", bg="#fef3c7",
                     padx=8, pady=2).pack(side="right")
        tk.Label(k, image=rasm, bg=fon).pack(pady=(16, 10))
        tk.Label(k, text=nom, font=(SHRIFT, 14 if len(nom) > 15 else 16 if len(nom) > 12 else 18, "bold"), fg=MATN_R if faol else OCH_R,
                 bg=fon).pack()
        tk.Label(k, text=izoh, font=(SHRIFT, 10), fg=XIRA_R if faol else OCH_R, bg=fon,
                 wraplength=180, justify="center").pack(pady=(6, 14))
        t = ttk.Button(k, text="Ochish  →" if faol else "Tez kunda", style="Kok.TButton",
                       command=buyruq_)
        if not faol:
            t.state(["disabled"])
        t.pack(side="bottom", pady=(0, 22), ipadx=30)
        if faol:
            for w in [k] + list(k.winfo_children()):
                if not isinstance(w, ttk.Button):
                    w.bind("<Button-1>", lambda e: buyruq_())
                    w.configure(cursor="hand2")
        return k

    def bog_rasm(px=110):
        """2-bo'lim uchun kulrang belgi (bog' va gul)."""
        K = 4
        s_ = px * K
        im = Image.new("RGBA", (s_, s_), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([s_ * .04, s_ * .04, s_ * .96, s_ * .96], radius=s_ * .24, fill=(203, 213, 225))
        d.rectangle([s_ * .04, s_ * .68, s_ * .96, s_ * .96], fill=(148, 163, 184))
        d.rounded_rectangle([s_ * .04, s_ * .04, s_ * .96, s_ * .96], radius=s_ * .24, outline=(203, 213, 225),
                            width=int(s_ * .02))
        d.line([(s_ * .5, s_ * .7), (s_ * .5, s_ * .42)], fill=(100, 116, 139), width=int(s_ * .05))
        d.ellipse([s_ * .5, s_ * .5, s_ * .7, s_ * .6], fill=(100, 116, 139))
        for k_ in range(6):
            a = k_ * math.pi / 3
            x, y = s_ * .5 + s_ * .12 * math.cos(a), s_ * .32 + s_ * .12 * math.sin(a)
            d.ellipse([x - s_ * .09, y - s_ * .09, x + s_ * .09, y + s_ * .09], fill=(255, 255, 255))
        d.ellipse([s_ * .42, s_ * .24, s_ * .58, s_ * .40], fill=(148, 163, 184))
        return im.resize((px, px), Image.LANCZOS)

    bolim_kartasi(kq, 1, "Raqamli bolajon", "Matematika misollari videosi:\nvariantlar, taymer va tushuntirish",
                  tk_rasm(ikonka_rasm(110)), KOK, True,
                  buyruq_=lambda: sahifa_och("tanlov")).pack(side="left", padx=5)

    def bayroq_belgi(px=110):
        im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
        m = Image.new("L", (px * 4, px * 4), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, px * 4 - 1, px * 4 - 1], radius=px, fill=255)
        rejim(False)
        fon = Image.new("RGB", (px * 4, px * 4))
        d = ImageDraw.Draw(fon)
        for y in range(px * 4):
            t = y / (px * 4)
            d.line([(0, y), (px * 4, y)], fill=(int(124 + (219 - 124) * t), int(58 - 19 * t), int(237 - 118 * t)))
        b = bayroq_rasm("uz", px * 3, px * 2)
        fon.paste(b, ((px * 4 - b.width) // 2, px * 4 // 2 - b.height // 2 - px // 3))
        d.ellipse([px * 2.4, px * 2.4, px * 3.6, px * 3.6], fill=(255, 214, 10))
        d.text((px * 3, px * 3.02), "?", font=shrift(px * .9), fill=(30, 27, 75), anchor="mm")
        im.paste(fon.resize((px, px), Image.LANCZOS), (0, 0), m.resize((px, px), Image.LANCZOS))
        return im
    bolim_kartasi(kq, 2, "Bayroqli bolajon", "Davlatlar bayroqlari viktorinasi:\n3 ta javob, taymer, poytaxt",
                  tk_rasm(bayroq_belgi(110)), BINAFSHA, True,
                  buyruq_=lambda: sahifa_och("b_tanlov")).pack(side="left", padx=5)
    def himoya_belgi(px=110):
        K = 4
        im = Image.new("RGBA", (px * K, px * K), (0, 0, 0, 0))
        m_ = Image.new("L", im.size, 0)
        ImageDraw.Draw(m_).rounded_rectangle([0, 0, px * K - 1, px * K - 1], radius=px * K // 4, fill=255)
        fon = Image.new("RGB", im.size, (124, 204, 84))
        d = ImageDraw.Draw(fon)
        d.rectangle([0, 0, px * K, px * K * .34], fill=(96, 190, 255))
        d.rectangle([0, px * K * .67, px * K, px * K], fill=(104, 186, 70))
        im.paste(fon, (0, 0), m_)
        a, anc, _ = askar_sprayt("robot", (22, 163, 74), px * K / 175, 1)
        im.paste(a, (int(px * K * .42 - anc[0]), int(px * K * .9 - anc[1])), a)
        d = ImageDraw.Draw(im)
        d.polygon([(px * K * .72 + px * K * .16 * math.cos(k * math.pi / 5 - math.pi / 2) * (1 if k % 2 == 0 else .45),
                    px * K * .24 + px * K * .16 * math.sin(k * math.pi / 5 - math.pi / 2) * (1 if k % 2 == 0 else .45))
                   for k in range(10)], fill=(255, 221, 0), outline=(25, 20, 70), width=K * 2)
        return im.resize((px, px), Image.LANCZOS)
    bolim_kartasi(kq, 3, "Raqamjon himoyada", "Raqamlar jangi: askarlar misolni\nyechib maxluqlarni yengadi (5 daraja)",
                  tk_rasm(himoya_belgi(110)), "#16a34a", True,
                  buyruq_=lambda: sahifa_och("himoya")).pack(side="left", padx=5)

    def tinch_belgi(px=110):
        K = 4
        s_ = px * K
        im = Image.new("RGBA", (s_, s_), (0, 0, 0, 0))
        m_ = Image.new("L", im.size, 0)
        ImageDraw.Draw(m_).rounded_rectangle([0, 0, s_ - 1, s_ - 1], radius=s_ // 4, fill=255)
        fon = Image.new("RGB", im.size, (20, 24, 32))
        d = ImageDraw.Draw(fon)
        lb = tb_labirint_rasm(7, 66).resize((int(s_ * .62), int(s_ * .62 * 1.45)), Image.NEAREST)
        lb = lb.crop((0, 0, lb.width, int(s_ * .72)))
        fon.paste(lb, (int(s_ * .19), int(s_ * .2)))
        d.polygon([(s_ * .5, s_ * .06), (s_ * .66, s_ * .32), (s_ * .5, s_ * .42), (s_ * .34, s_ * .32)],
                  fill=(98, 200, 244))
        d.ellipse([s_ * .34, s_ * .2, s_ * .66, s_ * .44], fill=(98, 200, 244))
        d.ellipse([s_ * .41, s_ * .26, s_ * .47, s_ * .32], fill=(220, 244, 255))
        d.rectangle([s_ * .19, s_ * .7, s_ * .81, s_ * .92], fill=(24, 128, 206))
        im.paste(fon, (0, 0), m_)
        return im.resize((px, px), Image.LANCZOS)
    bolim_kartasi(kq, 4, "Tinchlan bolajon", "Suv labirint: tinchlantiruvchi\nShorts, 50 ta labirint, 15 ta kuy",
                  tk_rasm(tinch_belgi(110)), "#0ea5e9", True,
                  buyruq_=lambda: sahifa_och("t_tanlov")).pack(side="left", padx=5)

    def topqir_belgi(px=110):
        K = 4
        s_ = px * K
        im = Image.new("RGBA", (s_, s_), (0, 0, 0, 0))
        m_ = Image.new("L", im.size, 0)
        ImageDraw.Draw(m_).rounded_rectangle([0, 0, s_ - 1, s_ - 1], radius=s_ // 4, fill=255)
        fon = _qb_fon((112, 22, 40), (34, 6, 14), s_, s_, .5).convert("RGBA")
        sp = _qb_stakan(int(s_ * .3), (214, 38, 48), "oddiy")
        for k_, x_ in enumerate((.2, .5, .8)):
            if k_ == 2:
                sh_ = _qb_shar(int(s_ * .05), (150, 230, 40), nur=True)
                fon.paste(sh_, (int(s_ * x_ - sh_.width / 2), int(s_ * .78 - sh_.height / 2)), sh_)
            fon.paste(sp, (int(s_ * x_ - sp.width / 2), int(s_ * (.42 if k_ == 2 else .6) - sp.height / 2)), sp)
        d = ImageDraw.Draw(fon)
        d.text((s_ * .5, s_ * .2), "?", font=shrift(s_ * .3), fill=(255, 214, 64), anchor="mm",
               stroke_width=K * 3, stroke_fill=(80, 20, 10))
        im.paste(fon, (0, 0), m_)
        return im.resize((px, px), Image.LANCZOS)
    bolim_kartasi(kq, 5, "Topqir bolajon", "Diqqat o'yinlari: koptok qaysi\nstakanda va «Ko'zingni uzma!»",
                  tk_rasm(topqir_belgi(110)), "#f59e0b", True, belgi="YANGI",
                  buyruq_=lambda: sahifa_och("q_tanlov")).pack(side="left", padx=5)

    # ---------------------------------------------------------------- RAQAMJON SAHIFASI
    tana_r = tk.Frame(raqamjon_sahifa, bg=FON_R)
    tana_r.pack(fill="both", expand=True, padx=22, pady=(16, 0))
    tana_r.columnconfigure(0, weight=5, uniform="u")
    tana_r.columnconfigure(1, weight=4, uniform="u")
    tana_r.rowconfigure(1, weight=1)

    # --- 1. GPT
    k1, gpt = karta_(tana_r, 1, "Sun'iy intellekt", BINAFSHA, "ixtiyoriy")
    k1.grid(row=0, column=0, sticky="nsew", padx=(0, 10), pady=(0, 14))
    ttk.Label(gpt, text="Xizmat", style="Yorliq.TLabel", width=12).grid(row=0, column=0, sticky="w")
    provayder = tk.StringVar(value=s.get("provayder", "gemini"))
    pq = ttk.Frame(gpt)
    pq.grid(row=0, column=1, columnspan=2, sticky="w", pady=4)
    ai_kalitlar = {"openai": s.get("api_kalit", ""), "gemini": s.get("gemini_kalit", "")}
    ai_modellar = {"openai": s.get("model", "gpt-4o-mini"), "gemini": s.get("gemini_model", "gemini-2.5-flash")}
    joriy_p = [provayder.get()]

    def provayder_ozgardi():
        eski, yangi = joriy_p[0], provayder.get()
        ai_kalitlar[eski], ai_modellar[eski] = kalit.get().strip(), model.get().strip()
        kalit.delete(0, "end"); kalit.insert(0, ai_kalitlar[yangi])
        model.delete(0, "end"); model.insert(0, ai_modellar[yangi] or AI_PROVAYDER[yangi]["model"])
        joriy_p[0] = yangi
        gpt_tugma.config(text="🤖  Gemini misollarni yozsin" if yangi == "gemini" else "🤖  GPT misollarni yozsin")
    for kod, nom_ in (("gemini", "✨ Gemini (bepul)"), ("openai", "🤖 OpenAI GPT")):
        ttk.Radiobutton(pq, text=nom_, value=kod, variable=provayder, style="Chip.Toolbutton",
                        command=provayder_ozgardi).pack(side="left", padx=(0, 8))
    ttk.Label(gpt, text="Buyruq", style="Yorliq.TLabel").grid(row=1, column=0, sticky="w")
    buyruq = ttk.Entry(gpt)
    buyruq.insert(0, s.get("buyruq", "1-sinf uchun 15 ta qo'shish va ayirish misoli, 20 gacha"))
    buyruq.grid(row=1, column=1, columnspan=2, sticky="ew", pady=4)
    ttk.Label(gpt, text="API kalit", style="Yorliq.TLabel").grid(row=2, column=0, sticky="w")
    kalit = ttk.Entry(gpt, show="•")
    kalit.insert(0, ai_kalitlar[provayder.get()])
    kalit.grid(row=2, column=1, sticky="ew", pady=4)

    def kalit_qoy():
        try:
            k_ = root.clipboard_get().strip()
        except tk.TclError:
            messagebox.showinfo("API kalit", "Avval kalitni nusxalang:\n" + AI_PROVAYDER[provayder.get()]["sayt"])
            return
        k_ = "".join(k_.split())          # nusxalashda tushib qolgan bo'shliq/qator belgilarini olib tashlaymiz
        kalit.delete(0, "end"); kalit.insert(0, k_); saqla()
        boshlar = AI_PROVAYDER[provayder.get()]["kalit_boshi"]
        if k_.startswith(boshlar):
            messagebox.showinfo("API kalit", "Kalit joylandi va saqlandi ✓\nEndi «misollarni yozsin» tugmasini bosing.")
        else:
            messagebox.showwarning("API kalit", "Kalit joylandi, lekin unga o'xshamaydi.\n"
                                   f"Bu xizmat kaliti odatda «{' yoki '.join(boshlar)}» bilan boshlanadi.\n"
                                   "Saytda «Copy key» tugmasini bosib, qaytadan «📋 Qo'yish» ni bosing.")
    ttk.Button(gpt, text="📋 Qo'yish", command=kalit_qoy).grid(row=3, column=2, sticky="w", padx=(8, 0), pady=(8, 0))
    model = ttk.Entry(gpt, width=16)
    model.insert(0, ai_modellar[provayder.get()])
    model.grid(row=2, column=2, sticky="w", padx=(8, 0))
    gpt_tugma = ttk.Button(gpt, text="🤖  Gemini misollarni yozsin" if provayder.get() == "gemini"
                           else "🤖  GPT misollarni yozsin", style="Binafsha.TButton")
    gpt_tugma.grid(row=3, column=1, sticky="w", pady=(8, 0))
    gpt.columnconfigure(1, weight=1)

    # --- 2. Misollar
    k2, mb = karta_(tana_r, 2, "Misollar", KOK, "har qatorda bittadan: 3+4, 12-5, 6*7, 18:3")
    k2.grid(row=1, column=0, sticky="nsew", padx=(0, 10), pady=(0, 14))
    yon = ttk.Frame(mb)
    yon.pack(side="right", fill="y", padx=(12, 0))
    matn = tk.Text(mb, font=("Consolas", 15), height=6, undo=True, bg="#f8fafc", fg=MATN_R,
                   relief="flat", highlightthickness=1, highlightbackground="#cbd5e1",
                   highlightcolor=KOK, padx=14, pady=10, insertbackground=KOK, spacing1=2)
    sb = ttk.Scrollbar(mb, command=matn.yview)
    matn.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    matn.pack(side="left", fill="both", expand=True)
    matn.insert("1.0", s.get("misollar", "3+4\n5+2\n9-3\n8+7\n15-6\n6*7\n24:4"))

    ttk.Label(yon, text="Tasodifiy misollar", style="Izoh.TLabel").pack(anchor="w")
    son = tk.IntVar(value=12)
    ttk.Spinbox(yon, from_=1, to=100, textvariable=son, width=8).pack(fill="x", pady=(2, 6))

    def tasodifiy():
        matn.delete("1.0", "end")
        matn.insert("1.0", "\n".join(tasodifiy_royxat(max(1, son.get()))))
        sanoq_yangila()
    ttk.Button(yon, text="🎲  Yaratish", style="Kok.TButton", command=tasodifiy).pack(fill="x", pady=3)

    def tartibla():
        try:
            royxat = tekshir()
        except ValueError as e:
            messagebox.showerror("Xato", str(e)); return
        qatorlar = [q.strip() for q in matn.get("1.0", "end").splitlines() if q.strip()]
        juft = sorted(zip(royxat, qatorlar), key=lambda x: (qiyinlik(*x[0]), x[0][1]))
        matn.delete("1.0", "end")
        matn.insert("1.0", "\n".join(q for _, q in juft))
    ttk.Button(yon, text="↕  Osondan qiyinga", command=tartibla).pack(fill="x", pady=3)
    def baza_och():
        if not os.path.isfile(BAZA_FAYL):
            baza_yarat()
        och(BAZA_FAYL)
    ttk.Button(yon, text="📂  Misollar bazasi", command=baza_och).pack(fill="x", pady=3)
    ttk.Button(yon, text="🗑  Tozalash",
               command=lambda: (matn.delete("1.0", "end"), sanoq_yangila())).pack(fill="x", pady=3)
    sanoq = ttk.Label(yon, text="", style="Izoh.TLabel")
    sanoq.pack(anchor="w", pady=(10, 0))

    def sanoq_yangila(_e=None):
        togri, xato_ = 0, 0
        for q in matn.get("1.0", "end").splitlines():
            try:
                if misolni_tahlil(q):
                    togri += 1
            except ValueError:
                xato_ += 1
        sanoq.config(text=f"{togri} ta misol ✓" + (f"\n{xato_} ta xato qator ⚠" if xato_ else ""),
                     foreground=YASHIL_R if togri and not xato_ else ("#dc2626" if xato_ else OCH_R))
    matn.bind("<KeyRelease>", sanoq_yangila)
    sanoq_yangila()

    # --- 3. Kanal
    k3, kb = karta_(tana_r, 3, "Kanal", SARIQ_R, "videoda ko'rinadi")
    k3.grid(row=0, column=1, sticky="nsew", padx=(10, 0), pady=(0, 14))
    ttk.Label(kb, text="Kanal nomi", style="Yorliq.TLabel", width=13).grid(row=0, column=0, sticky="w")
    kanal_nomi = ttk.Entry(kb)
    kanal_nomi.insert(0, s.get("kanal_nomi", ""))
    kanal_nomi.grid(row=0, column=1, sticky="ew", pady=4)
    ttk.Label(kb, text="@username", style="Yorliq.TLabel").grid(row=1, column=0, sticky="w")
    kanal_user = ttk.Entry(kb)
    kanal_user.insert(0, s.get("kanal_user", ""))
    kanal_user.grid(row=1, column=1, sticky="ew", pady=4)
    kb.columnconfigure(1, weight=1)

    ttk.Label(kb, text="Kanal rasmi", style="Yorliq.TLabel").grid(row=2, column=0, sticky="w")
    rasm_yoli = tk.StringVar(value=s.get("kanal_rasm", ""))
    rq = ttk.Frame(kb)
    rq.grid(row=2, column=1, sticky="ew", pady=(6, 0))
    rasm_korinish = ttk.Label(rq)
    rasm_korinish.pack(side="left", padx=(0, 10))
    rasm_nomi = ttk.Label(kb, style="Izoh.TLabel")

    def rasm_yangila():
        y = rasm_yoli.get()
        kanal_tayyorla(kanal_nomi.get(), kanal_user.get(), y if y and os.path.isfile(y) else "")
        try:
            rasm_korinish.img = ImageTk.PhotoImage(kanal_belgisi(40))
            rasm_korinish.config(image=rasm_korinish.img)
        except Exception:  # noqa
            pass
        if y and os.path.isfile(y):
            rasm_nomi.config(text=os.path.basename(y))
        else:
            rasm_nomi.config(text="Rasm tanlanmagan — nomning bosh harfi ishlatiladi")

    def rasm_tanla():
        y = filedialog.askopenfilename(
            title="Kanal rasmini tanlang",
            filetypes=[("Rasmlar", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("Hammasi", "*.*")])
        if y:
            rasm_yoli.set(y); rasm_yangila()

    def rasm_ochir():
        rasm_yoli.set(""); rasm_yangila()
    ttk.Button(rq, text="🖼  Tanlash...", style="Sariq.TButton", command=rasm_tanla).pack(side="left")
    ttk.Button(rq, text="O'chirish", command=rasm_ochir).pack(side="left", padx=6)
    rasm_nomi.grid(row=3, column=1, sticky="w", pady=(4, 0))
    kanal_nomi.bind("<KeyRelease>", lambda e: rasm_yangila())
    rasm_yangila()

    # --- 4. Video sozlamalari
    k4, pb = karta_(tana_r, 4, "Video sozlamalari", YASHIL_R)
    k4.grid(row=1, column=1, sticky="nsew", padx=(10, 0), pady=(0, 14))
    pb.columnconfigure(1, weight=1)
    ttk.Label(pb, text="Sarlavha", style="Yorliq.TLabel", width=13).grid(row=0, column=0, sticky="w")
    sarlavha = ttk.Entry(pb)
    sarlavha.insert(0, s.get("sarlavha", "Keling, sanaymiz!"))
    sarlavha.grid(row=0, column=1, sticky="ew", pady=4)

    ttk.Label(pb, text="Har misolga", style="Yorliq.TLabel").grid(row=1, column=0, sticky="w")
    vq = ttk.Frame(pb)
    vq.grid(row=1, column=1, sticky="w", pady=4)
    vaqt = tk.DoubleVar(value=s.get("vaqt", 5))
    ttk.Spinbox(vq, from_=2, to=30, increment=1, textvariable=vaqt, width=6).pack(side="left")
    ttk.Label(vq, text="soniya", style="Izoh.TLabel").pack(side="left", padx=8)

    til = tk.StringVar(value=s.get("til", "uz"))
    standart_sarlavhalar = {v["sarlavha"] for v in TILLAR.values()}

    def til_ozgardi():
        # Sarlavha o'zgartirilmagan bo'lsa, uni ham yangi tilga o'tkazamiz
        if sarlavha.get().strip() in standart_sarlavhalar or not sarlavha.get().strip():
            sarlavha.delete(0, "end")
            sarlavha.insert(0, TILLAR[til.get()]["sarlavha"])
    fmt = tk.StringVar(value=s.get("format", "long"))
    musiqa_bor = tk.BooleanVar(value=s.get("musiqa_bor", True))
    musiqa_kuch = tk.DoubleVar(value=s.get("musiqa_kuch", 50))
    diktor_bor = tk.BooleanVar(value=s.get("diktor_bor", False))
    diktor = tk.IntVar(value=s.get("diktor", 0))
    musiqa_trek = tk.IntVar(value=s.get("musiqa_trek", -1))
    fon_mavzu = tk.StringVar(value=s.get("fon_mavzu", "tasodifiy"))

    def yoqish_tugmasi(ota, var):
        t = ttk.Checkbutton(ota, variable=var, style="Tog.Toolbutton")
        yangi = lambda *_: t.config(text="●  Yoqilgan" if var.get() else "○  O'chiq")
        var.trace_add("write", yangi)
        yangi()
        return t

    ttk.Label(pb, text="Tanlovlar", style="Yorliq.TLabel").grid(row=2, column=0, sticky="nw", pady=6)
    tanlov_q = ttk.Frame(pb)
    tanlov_q.grid(row=2, column=1, rowspan=3, sticky="nsew", pady=6)
    tanlov_xulosa = tk.Label(tanlov_q, text="", font=(SHRIFT, 10), fg="#334155", bg="#f8fafc", justify="left",
                             anchor="w", padx=10, pady=8, highlightthickness=1, highlightbackground=CHIZIQ)
    tanlov_xulosa.pack(fill="x")
    ttk.Button(tanlov_q, text="✏  Tanlovlarni o'zgartirish", style="Sariq.TButton",
               command=lambda: sahifa_och("tanlov")).pack(anchor="w", pady=(8, 0))

    ttk.Label(pb, text="Rasmli misollar", style="Yorliq.TLabel").grid(row=5, column=0, sticky="w")
    rq2 = ttk.Frame(pb)
    rq2.grid(row=5, column=1, sticky="w", pady=6)
    rasmli = tk.BooleanVar(value=s.get("rasmli", True))
    yoqish_tugmasi(rq2, rasmli).pack(side="left")
    ttk.Label(rq2, text="10 gacha qo'shish va ayirish", style="Izoh.TLabel").pack(side="left", padx=10)

    # --- Pastki qism: katta tugma, jarayon, holat
    past = tk.Frame(raqamjon_sahifa, bg=FON_R)
    past.pack(fill="x", padx=22, pady=(0, 16))
    yarat_tugma = ttk.Button(past, text="🎬   VIDEO YARATISH", style="Katta.TButton")
    yarat_tugma.pack(fill="x")
    jarayon = ttk.Progressbar(past, mode="determinate")
    jarayon.pack(fill="x", pady=(10, 0))
    holat = tk.Label(past, text="Tayyor.", font=(SHRIFT, 10), fg="#475569", bg=FON_R, anchor="w")
    holat.pack(fill="x", pady=(6, 0))

    # ---------------------------------------------------------------- RAQAMJON: TANLOVLAR (qadamma-qadam)
    # Raqamjonga kirganda avval shu oyna chiqadi: format -> til -> diktor ovozi -> musiqa -> fon rangi.
    uslub.configure("KChip.Toolbutton", background=OQ_R, foreground="#334155", bordercolor="#cbd5e1",
                    lightcolor=OQ_R, darkcolor=OQ_R, padding=(26, 18), font=(SHRIFT, 13, "bold"),
                    relief="solid", borderwidth=1)
    uslub.map("KChip.Toolbutton", background=[("selected", "#eff6ff"), ("active", "#f8fafc")],
              foreground=[("selected", "#1d4ed8")], bordercolor=[("selected", KOK)],
              lightcolor=[("selected", "#eff6ff")], darkcolor=[("selected", "#eff6ff")])
    uslub.configure("Ovoz.TRadiobutton", background=OQ_R, font=(SHRIFT, 10, "bold"), foreground=MATN_R)
    uslub.map("Ovoz.TRadiobutton", foreground=[("selected", "#1d4ed8")], background=[("active", "#f8fafc")])
    uslub.configure("Tingla.TButton", padding=(8, 3), font=(SHRIFT, 9, "bold"))

    def tanlov_qur(sahifa, v, fon_tanlovlari, fon_izoh, QADAM_MATNI, tayyor_matn, keyingi_sahifa, xulosa_lbl,
                   bosh_qadam=None, til_formatda=False, kuylar=None, kuy_namuna=None, kuy_izoh=None):
        """Qadamma-qadam tanlovlar oynasi (format, til, diktor, musiqa, fon). Raqamjon va Bayroqjon uchun.
        v — tk o'zgaruvchilari: fmt, til, diktor_bor, diktor, musiqa_bor, musiqa_kuch, musiqa_trek, fon.
        Boshlash funksiyasini qaytaradi."""
        fmt, til, diktor_bor, diktor = v["fmt"], v["til"], v["diktor_bor"], v["diktor"]
        musiqa_bor, musiqa_kuch, musiqa_trek, fon_mavzu = v["musiqa_bor"], v["musiqa_kuch"], v["musiqa_trek"], v["fon"]
        # kuylar — boshqa kuylar ro'yxati (ixtiyoriy; berilsa musiqa doim yoqiq)
        kuy_royxat = kuylar or [(mz[0], mz[1]) for mz in MUSIQALAR]
        kuy_namuna = kuy_namuna or musiqa_namuna_yoli
        # bosh_qadam — ixtiyoriy qo'shimcha 1-qadam: dict(nom, qur(ramka, yangila), xulosa() -> str, tekshir() -> xato|None)
        o = 1 if bosh_qadam else 0
        # til_formatda — til va format bitta qadamda
        QADAMLAR = ([bosh_qadam["nom"]] if bosh_qadam else []) + \
            (["Til va format"] if til_formatda else ["Format", "Til"]) + ["Diktor ovozi", "Musiqa", "Fon rangi"]
        i_t = o if til_formatda else o + 1
        i_d, i_m, i_fn = i_t + 1, i_t + 2, i_t + 3
        qadam = tk.IntVar(value=0)
        if bosh_qadam:
            root._b_qadam = qadam.get
        tw = tk.Frame(sahifa, bg=FON_R)
        tw.pack(fill="both", expand=True, padx=22, pady=(14, 0))
        # qadamlar chizig'i
        qator_q = tk.Frame(tw, bg=FON_R)
        qator_q.pack(fill="x", pady=(0, 12))
        qadam_belgilar = []
        for i_, nom_ in enumerate(QADAMLAR):
            f_ = tk.Frame(qator_q, bg=FON_R)
            f_.pack(side="left", expand=True)
            c_ = tk.Canvas(f_, width=34, height=34, bg=FON_R, highlightthickness=0)
            c_.pack(side="left")
            l_ = tk.Label(f_, text=nom_, font=(SHRIFT, 10, "bold"), bg=FON_R)
            l_.pack(side="left", padx=6)
            qadam_belgilar.append((c_, l_))

        t_karta = tk.Frame(tw, bg=OQ_R, highlightthickness=1, highlightbackground=CHIZIQ)
        t_karta.pack(fill="both", expand=True)
        t_sarlavha = tk.Label(t_karta, text="", font=(SHRIFT, 17, "bold"), fg=MATN_R, bg=OQ_R)
        t_sarlavha.pack(anchor="w", padx=24, pady=(18, 0))
        t_izoh = tk.Label(t_karta, text="", font=(SHRIFT, 10), fg=XIRA_R, bg=OQ_R, justify="left", wraplength=900)
        t_izoh.pack(anchor="w", padx=24, pady=(4, 10))
        t_tana = tk.Frame(t_karta, bg=OQ_R)
        t_tana.pack(fill="both", expand=True, padx=24, pady=(0, 16))
        qadam_ramkalari = [ttk.Frame(t_tana) for _ in QADAMLAR]

        t_past = tk.Frame(sahifa, bg=FON_R)
        t_past.pack(fill="x", padx=22, pady=12)
        t_orqaga = ttk.Button(t_past, text="←  Orqaga")
        t_orqaga.pack(side="left")
        t_keyingi = ttk.Button(t_past, text="Keyingi  →", style="Kok.TButton")
        t_keyingi.pack(side="right", ipadx=20)
        t_holat = tk.Label(t_past, text="", font=(SHRIFT, 10, "bold"), fg=KOK, bg=FON_R)
        t_holat.pack(side="left", padx=16)

        # --- 1. Format
        f1 = qadam_ramkalari[0 + o]
        if til_formatda:
            tk.Label(f1, text="Video formati", font=(SHRIFT, 12, "bold"), fg=MATN_R, bg=OQ_R).pack(anchor="w")
        f1q = ttk.Frame(f1)
        f1q.pack(anchor="w")
        for kod, nom_ in (("long", "📺  Long\n16:9 — oddiy YouTube video"),
                          ("shorts", "📱  Shorts\n9:16 — telefon uchun, 3 daqiqagacha"),
                          ("ikkalasi", "📺 + 📱  Ikkalasi\nbir yo'la ikkala format")):
            ttk.Radiobutton(f1q, text=nom_, value=kod, variable=fmt, style="KChip.Toolbutton").pack(
                side="left", anchor="n", padx=(0, 14), pady=10)

        # --- 2. Til
        f2 = qadam_ramkalari[i_t]
        if til_formatda:
            tk.Label(f2, text="Video tili", font=(SHRIFT, 12, "bold"), fg=MATN_R, bg=OQ_R).pack(anchor="w", pady=(14, 0))
        f2q = ttk.Frame(f2)
        f2q.pack(anchor="w")
        for kod, nom_ in (("uz", "🇺🇿  O'zbekcha"), ("en", "🇬🇧  English")):
            ttk.Radiobutton(f2q, text=nom_, value=kod, variable=til, style="KChip.Toolbutton").pack(
                side="left", anchor="n", padx=(0, 14), pady=10)

        # --- eshitib ko'rish (fon oqimida tayyorlanadi, oynaga navbat orqali)
        ijro_raqam = [0]

        def eshit(tayyorla, nom_):
            ijro_raqam[0] += 1
            r_ = ijro_raqam[0]
            ovoz_ijro(None)
            t_holat.config(text=f"⏳ «{nom_}» tayyorlanmoqda...", fg=XIRA_R)

            def xabar_(x):
                keyin(lambda: t_holat.config(text="⏳ " + x, fg=XIRA_R))

            def ish():
                try:
                    yol_ = tayyorla(xabar_)
                    keyin(ijro_tayyor, r_, yol_, nom_, None)
                except Exception as e:  # noqa
                    xato_yoz()
                    keyin(ijro_tayyor, r_, None, nom_, str(e))
            threading.Thread(target=ish, daemon=True).start()

        def ijro_tayyor(r_, yol_, nom_, xato):
            if xato:
                t_holat.config(text="⚠ Eshittirib bo'lmadi", fg="#dc2626")
                messagebox.showerror("Ovoz", xato)
                return
            if r_ != ijro_raqam[0]:
                return          # foydalanuvchi bu orada boshqasini bosdi
            ovoz_ijro(yol_)
            t_holat.config(text=f"🔊 Eshitilmoqda: {nom_}", fg=KOK)

        def toxtat():
            ijro_raqam[0] += 1
            ovoz_ijro(None)
            t_holat.config(text="")

        # --- 3. Diktor ovozi
        f3 = qadam_ramkalari[i_d]
        tk.Label(f3, text="Videodagi matnni ustoz kabi ovoz chiqarib o'qib bersinmi?", font=(SHRIFT, 12, "bold"),
                 fg=MATN_R, bg=OQ_R).pack(anchor="w")
        hq_ = ttk.Frame(f3)
        hq_.pack(anchor="w", pady=(8, 12))
        # ovozlar ko'p — ro'yxat aylantiriladi, izoh va tugmalar pastda doim ko'rinadi
        diktor_quti = ttk.Frame(f3)
        d_past = ttk.Frame(diktor_quti)
        d_past.pack(side="bottom", fill="x", pady=(8, 0))
        d_kanva = tk.Canvas(diktor_quti, bg=OQ_R, highlightthickness=0, height=200)
        d_sb = ttk.Scrollbar(diktor_quti, command=d_kanva.yview)
        d_kanva.configure(yscrollcommand=d_sb.set)
        d_sb.pack(side="right", fill="y")
        d_kanva.pack(side="left", fill="both", expand=True)
        diktor_royxat = ttk.Frame(d_kanva)
        d_kanva.create_window((0, 0), window=diktor_royxat, anchor="nw")
        diktor_royxat.bind("<Configure>", lambda e: d_kanva.configure(scrollregion=d_kanva.bbox("all")))

        def d_aylantir(e):
            if diktor_royxat.winfo_reqheight() > d_kanva.winfo_height():
                yon = -1 if (e.num == 4 or e.delta > 0) else 1
                d_kanva.yview_scroll(yon * 3, "units")
            return "break"

        def d_gildirak(w):
            for hodisa in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                w.bind(hodisa, d_aylantir)
            for c in w.winfo_children():
                d_gildirak(c)

        def diktor_korinish(*_):
            if diktor_bor.get():
                diktor_quti.pack(fill="both", expand=True)
            else:
                diktor_quti.pack_forget()
                toxtat()
            xulosa_yangila()
        for kod, nom_ in ((True, "✅  Ha, ovoz qo'shilsin"), (False, "🔇  Yo'q, ovozsiz")):
            ttk.Radiobutton(hq_, text=nom_, value=kod, variable=diktor_bor, style="KChip.Toolbutton",
                            command=diktor_korinish).pack(side="left", padx=(0, 14))

        def diktorlarni_chiz():
            for w in diktor_royxat.winfo_children() + d_past.winfo_children():
                w.destroy()
            d_kanva.yview_moveto(0)
            til_ = til.get()
            royxat = DIKTORLAR.get(til_, DIKTORLAR["uz"])
            for ustun, (jins, sarl) in enumerate((("q", "👧  Qizlar ovozi"), ("o", "👦  O'g'il bolalar ovozi"))):
                u_ = ttk.Frame(diktor_royxat)
                u_.grid(row=0, column=ustun, sticky="nw", padx=(0, 40))
                tk.Label(u_, text=sarl, font=(SHRIFT, 11, "bold"), fg="#475569", bg=OQ_R).pack(anchor="w", pady=(0, 4))
                for n_, (ism, j_, _o, _t, _b, tavsif) in enumerate(royxat):
                    if j_ != jins:
                        continue
                    r_ = ttk.Frame(u_)
                    r_.pack(fill="x", pady=3)
                    ttk.Button(r_, text="▶ Eshitish", style="Tingla.TButton",
                               command=lambda n_=n_, ism=ism: eshit(
                                   lambda x, n_=n_: diktor_namuna_yoli(til.get(), n_, x), ism)).pack(side="left")
                    ttk.Radiobutton(r_, text=f"{ism}", value=n_, variable=diktor, style="Ovoz.TRadiobutton",
                                    command=lambda: xulosa_yangila()).pack(side="left", padx=(10, 4))
                    ttk.Label(r_, text=f"— {tavsif}", style="Izoh.TLabel").pack(side="left")
            iz = ("🌐 Ovozlar Microsoft Edge neyron ovozlari (bepul). Internet kerak. Birinchi marta ovoz kutubxonasi "
                  "o'rnatiladi (1–2 daqiqa), keyin eshitilgan gaplar kompyuterda saqlanadi.")
            if til_ == "uz":
                iz += ("\nO'zbek tilida Microsoft'da 2 ta asl ovoz bor (Madina va Sardor); qolganlari ularning "
                       "balandligi va tezligi o'zgartirilgan variantlari.")
            d_gildirak(diktor_royxat)
            d_gildirak(d_kanva)
            p_ = ttk.Frame(d_past)
            p_.pack(anchor="w")
            ttk.Label(p_, text=iz, style="Izoh.TLabel", wraplength=820, justify="left").pack(anchor="w")
            t2_ = ttk.Frame(p_)
            t2_.pack(anchor="w", pady=(6, 0))
            ttk.Button(t2_, text="⏹ To'xtatish", style="Tingla.TButton", command=toxtat).pack(side="left")

            def kutubxona_yangila():
                eshit(lambda x: (tts_yangila(x), diktor_namuna_yoli(til.get(), diktor.get(), x))[1],
                      "kutubxona yangilandi")
            ttk.Button(t2_, text="🔧 Ovoz kutubxonasini yangilash", style="Tingla.TButton",
                       command=kutubxona_yangila).pack(side="left", padx=8)
        til.trace_add("write", lambda *_: diktorlarni_chiz())
        diktorlarni_chiz()

        # --- 4. Musiqa
        f4 = qadam_ramkalari[i_m]
        mq_ = ttk.Frame(f4)
        mq_.pack(fill="x", pady=(0, 8))
        ttk.Label(mq_, text="Fon musiqasi" if not kuylar else "Zarbli kuy", style="Yorliq.TLabel").pack(side="left")
        if not kuylar:
            yoqish_tugmasi(mq_, musiqa_bor).pack(side="left", padx=10)
        ttk.Label(mq_, text="Balandligi", style="Izoh.TLabel").pack(side="left", padx=(16, 6))
        ttk.Scale(mq_, from_=10, to=100, variable=musiqa_kuch, length=200).pack(side="left")
        ttk.Button(mq_, text="⏹ To'xtatish", style="Tingla.TButton", command=toxtat).pack(side="right")
        m_kanva = tk.Canvas(f4, bg=OQ_R, highlightthickness=0, height=330)
        m_sb = ttk.Scrollbar(f4, command=m_kanva.yview)
        m_kanva.configure(yscrollcommand=m_sb.set)
        m_sb.pack(side="right", fill="y")
        m_kanva.pack(side="left", fill="both", expand=True)
        m_ichki = ttk.Frame(m_kanva)
        m_kanva.create_window((0, 0), window=m_ichki, anchor="nw")
        m_ichki.bind("<Configure>", lambda e: m_kanva.configure(scrollregion=m_kanva.bbox("all")))
        m_kanva.bind_all("<MouseWheel>", lambda e: m_kanva.yview_scroll(-e.delta // 120, "units")
                         if str(sahifa) in str(e.widget) and qadam.get() == i_m else None, add="+")
        ttk.Radiobutton(m_ichki, text="🎲  Har safar boshqa kuy (tasodifiy)", value=-1, variable=musiqa_trek,
                        style="Ovoz.TRadiobutton", command=lambda: xulosa_yangila()).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        for n_, mz in enumerate(kuy_royxat):
            r_ = ttk.Frame(m_ichki)
            r_.grid(row=1 + n_ // 3, column=n_ % 3, sticky="w", padx=(0, 26), pady=3)
            ttk.Button(r_, text="▶", width=3, style="Tingla.TButton",
                       command=lambda n_=n_, nm=mz[0]: eshit(lambda x, n_=n_: kuy_namuna(n_), nm)).pack(
                side="left")
            ttk.Radiobutton(r_, text=f"{n_ + 1}. {mz[0]}", value=n_, variable=musiqa_trek, style="Ovoz.TRadiobutton",
                            command=lambda: xulosa_yangila()).pack(side="left", padx=(8, 4))
            ttk.Label(r_, text=mz[1], style="Izoh.TLabel").pack(side="left")
        ttk.Label(m_ichki, text=kuy_izoh or "🎵 Hamma 30 kuyni dastur o'zi yaratadi (begona musiqa yo'q) — YouTube'da "
                                "mualliflik da'vosi bo'lmaydi. Birinchi eshitishda 1–2 soniya tayyorlanadi.",
                  style="Izoh.TLabel", wraplength=820, justify="left").grid(row=12, column=0, columnspan=3,
                                                                            sticky="w", pady=(12, 0))

        # --- 5. Fon rangi
        f5 = qadam_ramkalari[i_fn]
        fq_ = ttk.Frame(f5)
        fq_.pack(anchor="w")
        for n_, (k_, nom_, rasm_) in enumerate(fon_tanlovlari):
            kw_ = dict(image=rasm_, compound="top") if rasm_ else {}
            ttk.Radiobutton(fq_, text=nom_, value=k_, variable=fon_mavzu, style="Chip.Toolbutton",
                            command=lambda: xulosa_yangila(), **kw_).grid(
                row=n_ // 4, column=n_ % 4, padx=(0, 12), pady=8, sticky="nsew")
        ttk.Label(f5, text=fon_izoh, style="Izoh.TLabel").pack(anchor="w", pady=(10, 0))

        def qadam_och(n):
            qadam.set(n)
            for i_, f_ in enumerate(qadam_ramkalari):
                if i_ == n:
                    f_.pack(fill="both", expand=True)
                else:
                    f_.pack_forget()
            for i_, (c_, l_) in enumerate(qadam_belgilar):
                c_.delete("all")
                rang_ = YASHIL_R if i_ < n else KOK if i_ == n else "#cbd5e1"
                c_.create_oval(2, 2, 32, 32, fill=rang_, outline=rang_)
                c_.create_text(17, 17, text="✓" if i_ < n else str(i_ + 1), fill="#ffffff", font=(SHRIFT, 11, "bold"))
                l_.config(fg=MATN_R if i_ <= n else OCH_R)
            t_sarlavha.config(text=QADAM_MATNI[n][0])
            t_izoh.config(text=QADAM_MATNI[n][1])
            t_orqaga.config(text="←  Orqaga" if n else "←  Bosh sahifa")
            t_keyingi.config(text=tayyor_matn if n == len(QADAMLAR) - 1 else "Keyingi  →")
            if n == i_d:
                diktor_korinish()

        def t_oldinga():
            n = qadam.get()
            if bosh_qadam and n == 0:
                xato_ = bosh_qadam["tekshir"]()
                if xato_:
                    messagebox.showwarning(bosh_qadam["nom"], xato_)
                    return
            if n < len(QADAMLAR) - 1:
                qadam_och(n + 1)
            else:
                toxtat()
                saqla()
                xulosa_yangila()
                sahifa_och(keyingi_sahifa)

        def t_ortga():
            n = qadam.get()
            if n:
                qadam_och(n - 1)
            else:
                toxtat()
                sahifa_och("bosh")
        t_keyingi.config(command=t_oldinga)
        t_orqaga.config(command=t_ortga)

        def xulosa_yangila(*_):
            f_ = {"long": "📺 Long", "shorts": "📱 Shorts", "ikkalasi": "📺 Long + 📱 Shorts"}.get(fmt.get(), fmt.get())
            t_ = "🇺🇿 O'zbekcha" if til.get() == "uz" else "🇬🇧 English"
            if diktor_bor.get():
                ism = _diktor(til.get(), diktor.get())[0]
                d_ = f"🎙 Diktor: {ism}"
            else:
                d_ = "🔇 Diktorsiz"
            if not musiqa_bor.get() and not kuylar:
                m_ = "🎵 Musiqa: o'chiq"
            elif 0 <= musiqa_trek.get() < len(kuy_royxat):
                m_ = f"🎵 {musiqa_trek.get() + 1}. {kuy_royxat[musiqa_trek.get()][0]}"
            else:
                m_ = "🎵 Har safar boshqa kuy"
            fon_nomlari = {k_: nom_ for k_, nom_, _r in fon_tanlovlari}
            fn_ = "🎨 Fon: " + fon_nomlari.get(fon_mavzu.get(), fon_nomlari["tasodifiy"]).replace("🎲 ", "").lower()
            bq_ = (bosh_qadam["xulosa"]() + "\n") if bosh_qadam else ""
            xulosa_lbl.config(text=f"{bq_}{f_}   •   {t_}\n{d_}\n{m_}\n{fn_}")
        for v_ in (fmt, til, musiqa_bor):
            v_.trace_add("write", xulosa_yangila)
        if bosh_qadam:
            bosh_qadam["qur"](qadam_ramkalari[0], xulosa_yangila)
        xulosa_yangila()
        return lambda: qadam_och(0)

    til.trace_add("write", lambda *_: til_ozgardi())
    root._tanlovlar = {}
    root._tanlovlar["tanlov"] = tanlov_qur(
        tanlov_sahifa,
        dict(fmt=fmt, til=til, diktor_bor=diktor_bor, diktor=diktor, musiqa_bor=musiqa_bor,
             musiqa_kuch=musiqa_kuch, musiqa_trek=musiqa_trek, fon=fon_mavzu),
        [("tasodifiy", "🎲 Har safar boshqacha", None)] +
        [(k_, m_["nomi"], tk_rasm(fon_namuna(k_, 176, 99))) for k_, m_ in FON_MAVZULARI.items()],
        "Hamma fonlar mayin, ko'zga yoqimli pastel ranglarda — misol va javoblar aniq ko'rinadi.",
        [("1. Video formati", "Qaysi formatda video yaratamiz?"),
         ("2. Video tili", "Videodagi yozuvlar, diktor ovozi va YouTube matni shu tilda bo'ladi."),
         ("3. Diktor ovozi", "Ustoz kabi o'qib beradi: sarlavha, har bir misol va to'g'ri javob. "
                             "▶ Eshitish tugmasi bilan namunani tinglab tanlang."),
         ("4. Fon musiqasi", "30 ta kuydan birini tanlang. ▶ bosib eshitib ko'ring."),
         ("5. Fon rangi", "Misollar orqasidagi mayin rang. Har safar boshqacha bo'lsa, videolar bir xil "
                          "ko'rinmaydi.")],
        "✓  Tayyor — misollarga o'tish", "raqamjon", tanlov_xulosa)

    # ---------------------------------------------------------------- BAYROQNI TOP SAHIFASI
    bt_tana = tk.Frame(bayroq_sahifa, bg=FON_R)
    bt_tana.pack(fill="both", expand=True, padx=22, pady=(16, 0))
    kb1, bb = karta_(bt_tana, 1, "Bayroqli bolajon — sozlamalar", BINAFSHA, "kanal nomi va logosi — Raqamli bolajon sozlamalaridan")
    kb1.pack(fill="x")
    bb.columnconfigure(1, weight=1)
    b_toplam = tk.StringVar(value=s.get("b_toplam", "mashhur"))
    b_soni = tk.IntVar(value=s.get("b_soni", 20))
    b_vaqt = tk.DoubleVar(value=s.get("b_vaqt", 5))
    b_til = tk.StringVar(value=s.get("b_til", "uz"))
    b_fmt = tk.StringVar(value=s.get("b_format", "long"))
    b_diktor_bor = tk.BooleanVar(value=s.get("b_diktor_bor", False))
    b_diktor = tk.IntVar(value=s.get("b_diktor", 0))
    b_musiqa_bor = tk.BooleanVar(value=s.get("b_musiqa_bor", s.get("musiqa_bor", True)))
    b_musiqa_kuch = tk.DoubleVar(value=s.get("b_musiqa_kuch", s.get("musiqa_kuch", 50)))
    b_musiqa_trek = tk.IntVar(value=s.get("b_musiqa_trek", -1))
    b_fon = tk.StringVar(value=s.get("b_fon", "tasodifiy"))
    b_tanlash = tk.StringVar(value=s.get("b_tanlash", "ixtiyoriy"))
    b_tanlangan = [k for k in s.get("b_tanlangan", []) if k in BAYROQ]
    ttk.Label(bb, text="Tanlovlar", style="Yorliq.TLabel", width=14).grid(row=3, column=0, sticky="nw", pady=6)
    btq_ = ttk.Frame(bb)
    btq_.grid(row=3, column=1, sticky="nsew", pady=6)
    b_xulosa = tk.Label(btq_, text="", font=(SHRIFT, 10), fg="#334155", bg="#f8fafc", justify="left",
                        anchor="w", padx=10, pady=8, highlightthickness=1, highlightbackground=CHIZIQ)
    b_xulosa.pack(fill="x")
    ttk.Button(btq_, text="✏  Tanlovlarni o'zgartirish", style="Sariq.TButton",
               command=lambda: sahifa_och("b_tanlov")).pack(anchor="w", pady=(8, 0))
    ttk.Label(bb, text="Har savolda boshqacha o'tish animatsiyasi, ovoz effekti va taymer uslubi. "
                       "Bayroqlarni tanlash, soniyalar, til va format — «✏ Tanlovlarni o'zgartirish» da.",
              style="Izoh.TLabel", wraplength=700).grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 0))

    b_past = tk.Frame(bayroq_sahifa, bg=FON_R)
    b_past.pack(fill="x", padx=22, pady=(0, 16), side="bottom")
    b_tugma = ttk.Button(b_past, text="🎬   BAYROQ VIDEOSINI YARATISH", style="Katta.TButton")
    b_tugma.pack(fill="x")
    b_jarayon = ttk.Progressbar(b_past, mode="determinate")
    b_jarayon.pack(fill="x", pady=(10, 0))
    b_holat = tk.Label(b_past, text="Tayyor.", font=(SHRIFT, 10), fg="#475569", bg=FON_R, anchor="w")
    b_holat.pack(fill="x", pady=(6, 0))

    def bayroq_yaratish():
        try:
            soni_, t_ = int(b_soni.get()), float(b_vaqt.get())
        except (ValueError, tk.TclError):
            messagebox.showerror("Xato", "Son noto'g'ri kiritilgan."); return
        try:
            yol = vaqtincha_chiqish("bayroqni_top.mp4")
        except OSError as e:
            messagebox.showerror("Xato", f"Ish stolida papka yaratib bo'lmadi:\n{e}"); return
        saqla()
        b_tugma.state(["disabled"]); yarat_tugma.state(["disabled"])
        mus = 0.36 * b_musiqa_kuch.get() / 100 if b_musiqa_bor.get() else 0.0
        if b_tanlash.get() == "ozim" and b_tanlangan:
            soni_ = len(b_tanlangan)
        b_jarayon.config(maximum=soni_ * (2 if b_fmt.get() == "ikkalasi" else 1), value=0)

        def prog(i, n, m):
            keyin(lambda: (b_jarayon.config(maximum=n, value=i), b_holat.config(text=f"Yaratilmoqda {i}/{n}:  {m}")))

        def ish():
            try:
                natija = bayroq_video_yarat(yol, b_toplam.get(), soni_, t_, b_til.get(), prog,
                                            kanal_nomi.get(), kanal_user.get(), rasm_yoli.get(), mus, b_fmt.get(),
                                            diktor=b_diktor.get() if b_diktor_bor.get() else None,
                                            musiqa_trek=b_musiqa_trek.get(), fon=b_fon.get(),
                                            tanlangan=list(b_tanlangan) if b_tanlash.get() == "ozim" else None)
                keyin(b_tayyor, papkalarga_joyla(natija, "Bayroqli bolajon"), None)
            except Exception as e:  # noqa
                if not isinstance(e, Toxtatildi):
                    xato_yoz()
                vaqtincha_tozala(yol)
                keyin(b_tayyor, None, str(e))
        threading.Thread(target=ish, daemon=True).start()

    def b_tayyor(natija, xato):
        b_tugma.state(["!disabled"]); yarat_tugma.state(["!disabled"])
        if xato:
            b_holat.config(text="Xato."); messagebox.showerror("Xato", xato); return
        b_holat.config(text=f"✅ Tayyor: {len(natija)} ta video yaratildi")
        youtube_oynasi(natija)
    b_tugma.config(command=bayroq_yaratish)
    root._bayroq_saqla = lambda: {"b_toplam": b_toplam.get(), "b_soni": b_soni.get(), "b_vaqt": b_vaqt.get(),
                                  "b_til": b_til.get(), "b_format": b_fmt.get(),
                                  "b_diktor_bor": b_diktor_bor.get(), "b_diktor": b_diktor.get(),
                                  "b_musiqa_bor": b_musiqa_bor.get(), "b_musiqa_kuch": b_musiqa_kuch.get(),
                                  "b_musiqa_trek": b_musiqa_trek.get(), "b_fon": b_fon.get(),
                                  "b_tanlash": b_tanlash.get(), "b_tanlangan": list(b_tanlangan)}
    # --- Bayroqjon tanlovlarining 1-qadami: dunyo bayroqlari ro'yxati (raqam bilan tanlash yoki ixtiyoriy)
    B_TARTIB = bayroq_tartibi()
    B_RAQAM = {k: n for n, k in B_TARTIB}
    B_KALIT = {n: k for n, k in B_TARTIB}

    def bayroq_tanlash_qur(f0, yangila):
        yuqori = ttk.Frame(f0)
        yuqori.pack(fill="x")
        for kod, nom_ in (("ixtiyoriy", "🎲  Ixtiyoriy\ndastur o'zi tanlaydi (osondan qiyinga)"),
                          ("ozim", "✋  O'zim tanlayman\nraqamini yozaman yoki bayroqni bosaman")):
            ttk.Radiobutton(yuqori, text=nom_, value=kod, variable=b_tanlash, style="KChip.Toolbutton",
                            command=lambda: korinish()).pack(side="left", padx=(0, 14), pady=(0, 8))
        hisob = tk.Label(yuqori, text="", font=(SHRIFT, 12, "bold"), fg=KOK, bg=OQ_R)
        hisob.pack(side="right", padx=8)
        yuk_holat = tk.Label(yuqori, text="", font=(SHRIFT, 9), fg=XIRA_R, bg=OQ_R)
        yuk_holat.pack(side="right", padx=8)
        # soniyalar (ikkala holatda ham) + ixtiyoriy uchun to'plam va soni
        s_ = ttk.Frame(f0)
        s_.pack(fill="x", pady=(0, 6))
        ttk.Label(s_, text="⏱ Har bir bayroqqa:", style="Yorliq.TLabel").pack(side="left")
        ttk.Spinbox(s_, from_=2, to=30, increment=1, textvariable=b_vaqt, width=5,
                    command=lambda: yangila()).pack(side="left", padx=6)
        ttk.Label(s_, text="soniya", style="Izoh.TLabel").pack(side="left", padx=(0, 30))
        ixt_ = ttk.Frame(s_)
        ttk.Label(ixt_, text="Nechta:", style="Yorliq.TLabel").pack(side="left")
        ttk.Spinbox(ixt_, from_=3, to=len(BAYROQLAR), textvariable=b_soni, width=5,
                    command=lambda: yangila()).pack(side="left", padx=6)
        for kod, (nom_, _e, f_) in TOPLAMLAR.items():
            n_ = sum(1 for b in BAYROQLAR if f_(b))
            ttk.Radiobutton(ixt_, text=f"{nom_} ({n_})", value=kod, variable=b_toplam, style="Chip.Toolbutton",
                            command=lambda: yangila()).pack(side="left", padx=(8, 0))
        q_ = ttk.Frame(f0)
        ttk.Label(q_, text="Raqamlar:", style="Yorliq.TLabel").pack(side="left")
        kirit = ttk.Entry(q_, width=46)
        kirit.pack(side="left", padx=8)
        ttk.Label(q_, text="masalan: 1, 5, 12-20", style="Izoh.TLabel").pack(side="left")
        ttk.Button(q_, text="✅ Hammasini tanlash", style="Tingla.TButton",
                   command=lambda: (b_tanlash.set("ozim"), b_tanlangan.__setitem__(slice(None), [k for _n, k in B_TARTIB]),
                                    yoz_kirit(), korinish())).pack(side="left", padx=(8, 0))
        ttk.Button(q_, text="Tozalash", style="Tingla.TButton",
                   command=lambda: (b_tanlangan.clear(), yoz_kirit(), korinish())).pack(side="left", padx=8)
        izla = ttk.Entry(q_, width=16)
        izla.pack(side="right")
        ttk.Label(q_, text="🔍 Qidirish:", style="Izoh.TLabel").pack(side="right", padx=6)

        kv_ramka = ttk.Frame(f0)
        kv_ramka.pack(fill="both", expand=True)
        kv = tk.Canvas(kv_ramka, bg=OQ_R, highlightthickness=0, height=330)
        sb_ = ttk.Scrollbar(kv_ramka, command=kv.yview)
        kv.configure(yscrollcommand=sb_.set)
        sb_.pack(side="right", fill="y")
        kv.pack(side="left", fill="both", expand=True)
        ichki = tk.Frame(kv, bg=OQ_R)
        kv.create_window((0, 0), window=ichki, anchor="nw")
        ichki.bind("<Configure>", lambda e: kv.configure(scrollregion=kv.bbox("all")))
        kv.bind_all("<MouseWheel>", lambda e: kv.yview_scroll(-e.delta // 120, "units")
                    if str(b_tanlov_sahifa) in str(e.widget) and b_qadam_n() == 0 else None, add="+")
        kataklar = {}
        USTUN = 7

        def bos(k):
            b_tanlash.set("ozim")
            if k in b_tanlangan:
                b_tanlangan.remove(k)
            else:
                b_tanlangan.append(k)
            yoz_kirit()
            korinish()

        for n, k in B_TARTIB:
            b = BAYROQ[k]
            kt = tk.Frame(ichki, bg=OQ_R, highlightthickness=2, highlightbackground=OQ_R, cursor="hand2")
            rs = tk.Label(kt, image=tk_rasm(bayroq_rasm(k, 84, 52)), bg=OQ_R, cursor="hand2")
            rs.pack(padx=6, pady=(6, 2))
            yz = tk.Label(kt, text=f"{n}. {b[1]}", font=(SHRIFT, 9, "bold"), fg=MATN_R, bg=OQ_R, cursor="hand2",
                          width=18, wraplength=128, justify="center")
            yz.pack(padx=4, pady=(0, 6))
            for w_ in (kt, rs, yz):
                w_.bind("<Button-1>", lambda e, k=k: bos(k))
            kataklar[k] = (kt, rs, yz)

        def joyla(*_):
            soz = izla.get().strip().lower()
            i = 0
            for n, k in B_TARTIB:
                kt = kataklar[k][0]
                b = BAYROQ[k]
                if soz and not (b[1].lower().startswith(soz) or b[2].lower().startswith(soz) or soz == str(n)):
                    kt.grid_remove()
                    continue
                kt.grid(row=i // USTUN, column=i % USTUN, padx=4, pady=4, sticky="nsew")
                i += 1
            kv.yview_moveto(0)

        def yoz_kirit():
            kirit.delete(0, "end")
            sonlar, qism = [B_RAQAM[k] for k in b_tanlangan], []
            i = 0
            while i < len(sonlar):                        # ketma-ket raqamlar «10-14» bo'lib yoziladi
                j = i
                while j + 1 < len(sonlar) and sonlar[j + 1] == sonlar[j] + 1:
                    j += 1
                qism.append(f"{sonlar[i]}-{sonlar[j]}" if j - i >= 2 else ", ".join(map(str, sonlar[i:j + 1])))
                i = j + 1
            kirit.insert(0, ", ".join(qism))

        def kirit_ozgardi(_e=None):
            b_tanlangan[:] = [B_KALIT[n] for n in raqamlarni_oqi(kirit.get(), len(B_TARTIB))]
            if b_tanlangan:
                b_tanlash.set("ozim")
            korinish()

        def belgila():
            for k, (kt, rs, yz) in kataklar.items():
                ha = b_tanlash.get() == "ozim" and k in b_tanlangan
                rang = "#eff6ff" if ha else OQ_R
                kt.config(bg=rang, highlightbackground=KOK if ha else OQ_R)
                rs.config(bg=rang)
                yz.config(bg=rang, fg="#1d4ed8" if ha else MATN_R,
                          text=(f"✓ {B_RAQAM[k]}. {BAYROQ[k][1]}" if ha else f"{B_RAQAM[k]}. {BAYROQ[k][1]}"))

        def korinish():
            if b_tanlash.get() == "ozim":
                hisob.config(text=f"Tanlandi: {len(b_tanlangan)} ta bayroq")
                ixt_.pack_forget()
                q_.pack(fill="x", pady=(0, 6), before=kv_ramka)
            else:
                hisob.config(text=f"Jami: {len(B_TARTIB)} ta bayroq")
                ixt_.pack(side="left")
                q_.pack_forget()
            belgila()
            yangila()
        # --- yuklanmagan bayroq rasmlari: fonda yuklab, kataklardagi rasmni yangilaymiz
        yuklanmoqda = [False]

        def rasm_yangila(k):
            kataklar[k][1].config(image=tk_rasm(bayroq_rasm(k, 84, 52)))

        def yukla_tugadi(xato):
            yuklanmoqda[0] = False
            for k in BAYROQ:
                if BAYROQ[k][6] is None and bayroq_bor(k) and not kataklar[k][1].__dict__.get("_tayyor"):
                    kataklar[k][1]._tayyor = True
                    rasm_yangila(k)
            if xato:
                yuk_holat.config(text=f"⚠ {len(xato)} ta bayroq rasmi yuklanmadi — internetni tekshiring", fg="#dc2626")
            else:
                yuk_holat.config(text="")

        def yukla():
            if yuklanmoqda[0] or all(bayroq_bor(k) for k in BAYROQ):
                return
            yuklanmoqda[0] = True
            yuk_holat.config(text="⏳ Bayroq rasmlari yuklanmoqda (bir marta)...", fg=XIRA_R)

            def ish():
                try:
                    xato = bayroqlar_yukla(None, lambda i, n: keyin(
                        lambda: yuk_holat.config(text=f"⏳ Bayroq rasmlari yuklanmoqda {i}/{n} (bir marta)...")))
                except Exception:  # noqa
                    xato = ["?"]
                keyin(yukla_tugadi, xato)
            threading.Thread(target=ish, daemon=True).start()
        root._bayroq_yukla = yukla
        for k in BAYROQ:
            kataklar[k][1]._tayyor = bayroq_bor(k)
        kirit.bind("<KeyRelease>", kirit_ozgardi)
        izla.bind("<KeyRelease>", joyla)
        yoz_kirit()
        joyla()
        korinish()

    def bayroq_tanlash_xulosa():
        try:
            sek = f"{float(b_vaqt.get()):g}"
        except (ValueError, tk.TclError):
            sek = "?"
        if b_tanlash.get() == "ozim" and b_tanlangan:
            return f"🏳 Bayroqlar: o'zim tanlaganlar — {len(b_tanlangan)} ta   •   ⏱ har biriga {sek} soniya"
        try:
            soni_ = int(b_soni.get())
        except (ValueError, tk.TclError):
            soni_ = "?"
        return (f"🏳 Bayroqlar: ixtiyoriy — {soni_} ta, {TOPLAMLAR[b_toplam.get()][0].lower()}   •   "
                f"⏱ har biriga {sek} soniya")

    def bayroq_tanlash_tekshir():
        try:
            if not 2 <= float(b_vaqt.get()) <= 60 or int(b_soni.get()) < 1:
                raise ValueError
        except (ValueError, tk.TclError):
            return "Soniya yoki bayroqlar soni noto'g'ri yozilgan."
        if b_tanlash.get() == "ozim" and not b_tanlangan:
            return "Hech qaysi bayroq tanlanmadi.\nRaqamlarni yozing yoki bayroqlarni bosing — yoki «Ixtiyoriy» ni tanlang."
        return None

    def b_qadam_n():
        return getattr(root, "_b_qadam", lambda: -1)()

    # Bayroqjonga kirganda ham avval qadamma-qadam tanlovlar oynasi chiqadi
    root._tanlovlar["b_tanlov"] = tanlov_qur(
        b_tanlov_sahifa,
        dict(fmt=b_fmt, til=b_til, diktor_bor=b_diktor_bor, diktor=b_diktor, musiqa_bor=b_musiqa_bor,
             musiqa_kuch=b_musiqa_kuch, musiqa_trek=b_musiqa_trek, fon=b_fon),
        [("tasodifiy", "🎲 Har 5 savolda boshqa", None)] +
        [(k_, nom_, tk_rasm(bayroq_fon_namuna(k_, 176, 99))) for k_, (nom_, _i) in BAYROQ_FONLARI.items()],
        "Bayroqlar oq kartada turadi — har qanday fonda aniq ko'rinadi.",
        [("1. Bayroqlar", "Videoga qaysi bayroqlar tushsin va har biriga necha soniya? «Ixtiyoriy» — dastur o'zi "
                          "tanlaydi. «O'zim tanlayman» — raqamlarni yozing (1, 5, 12-20), bayroqlarni bosing yoki "
                          "«Hammasini tanlash»; videoda siz yozgan tartibda chiqadi."),
         ("2. Til va format", "Videodagi yozuvlar, davlat nomlari, diktor ovozi va YouTube matni shu tilda bo'ladi."),
         ("3. Diktor ovozi", "Ustoz kabi o'qib beradi: «Bu qaysi davlat bayrog'i?» va to'g'ri javob — "
                             "davlat nomi va poytaxti. ▶ Eshitish bilan namunani tinglab tanlang."),
         ("4. Fon musiqasi", "30 ta kuydan birini tanlang. ▶ bosib eshitib ko'ring."),
         ("5. Fon rangi", "Bayroqlar orqasidagi yorqin rang. «Har 5 savolda boshqa» — video davomida rang "
                          "almashib turadi.")],
        "✓  Tayyor — bayroq sozlamalariga o'tish", "bayroq", b_xulosa,
        bosh_qadam=dict(nom="Bayroqlar", qur=bayroq_tanlash_qur, xulosa=bayroq_tanlash_xulosa,
                        tekshir=bayroq_tanlash_tekshir), til_formatda=True)

    # ---------------------------------------------------------------- RAQAMJON HIMOYADA SAHIFASI
    h_tana = tk.Frame(himoya_sahifa, bg=FON_R)
    h_tana.pack(fill="both", expand=True, padx=22, pady=(16, 0))
    kh1, hb = karta_(h_tana, 1, "Raqamjon himoyada — Raqamlar jangi", "#16a34a",
                     "kanal va musiqa — Raqamli bolajon sozlamalaridan")
    kh1.pack(fill="x")
    hb.columnconfigure(1, weight=1)
    ttk.Label(hb, text="Har darajada", style="Yorliq.TLabel", width=14).grid(row=0, column=0, sticky="w")
    hq1 = ttk.Frame(hb)
    hq1.grid(row=0, column=1, sticky="w", pady=6)
    h_soni = tk.IntVar(value=s.get("h_soni", 4))
    ttk.Spinbox(hq1, from_=2, to=8, textvariable=h_soni, width=6).pack(side="left")
    ttk.Label(hq1, text="ta misol  (5 daraja, har darajaning oxirgisi — BOSS)", style="Izoh.TLabel").pack(
        side="left", padx=8)
    ttk.Label(hb, text="Har misolga", style="Yorliq.TLabel").grid(row=1, column=0, sticky="w")
    hq2 = ttk.Frame(hb)
    hq2.grid(row=1, column=1, sticky="w", pady=6)
    h_vaqt = tk.DoubleVar(value=s.get("h_vaqt", 5))
    ttk.Spinbox(hq2, from_=2, to=15, textvariable=h_vaqt, width=6).pack(side="left")
    ttk.Label(hq2, text="soniya", style="Izoh.TLabel").pack(side="left", padx=8)
    ttk.Label(hb, text="Qiyinlik", style="Yorliq.TLabel").grid(row=2, column=0, sticky="w")
    h_qiyin = tk.StringVar(value=s.get("h_qiyin", "orta"))
    hq3 = ttk.Frame(hb)
    hq3.grid(row=2, column=1, sticky="w", pady=6)
    for kod, nom_ in (("oson", "🌱 Oson (4–6 yosh)"), ("orta", "⚔️ O'rta (1–3-sinf)"), ("qiyin", "🔥 Qiyin")):
        ttk.Radiobutton(hq3, text=nom_, value=kod, variable=h_qiyin, style="Chip.Toolbutton").pack(
            side="left", padx=(0, 8))
    ttk.Label(hb, text="Video tili", style="Yorliq.TLabel").grid(row=3, column=0, sticky="w")
    h_til = tk.StringVar(value=s.get("h_til", "uz"))
    hq4 = ttk.Frame(hb)
    hq4.grid(row=3, column=1, sticky="w", pady=6)
    for kod, nom_ in (("uz", "🇺🇿 O'zbekcha"), ("en", "🇬🇧 English")):
        ttk.Radiobutton(hq4, text=nom_, value=kod, variable=h_til, style="Chip.Toolbutton").pack(side="left", padx=(0, 8))
    ttk.Label(hb, text="Format", style="Yorliq.TLabel").grid(row=4, column=0, sticky="w")
    h_fmt = tk.StringVar(value=s.get("h_format", "long"))
    hq5 = ttk.Frame(hb)
    hq5.grid(row=4, column=1, sticky="w", pady=6)
    for kod, nom_ in (("long", "📺 Long"), ("shorts", "📱 Shorts"), ("ikkalasi", "Ikkalasi")):
        ttk.Radiobutton(hq5, text=nom_, value=kod, variable=h_fmt, style="Chip.Toolbutton").pack(side="left", padx=(0, 8))
    ttk.Label(hb, text="Seriya raqami", style="Yorliq.TLabel").grid(row=5, column=0, sticky="w")
    hq6 = ttk.Frame(hb)
    hq6.grid(row=5, column=1, sticky="w", pady=6)
    h_seriya = tk.IntVar(value=s.get("h_seriya", 1))
    ttk.Spinbox(hq6, from_=1, to=9999, textvariable=h_seriya, width=6).pack(side="left")
    ttk.Label(hq6, text="«Raqamlar jangi #N» — har videodan keyin o'zi 1 taga oshadi", style="Izoh.TLabel").pack(
        side="left", padx=8)
    ttk.Label(hb, text="Har safar yangi: askarlar safi, maxluqlar (rangi, shakli, ko'zlari), maydon fasli va misollar. "
                       "Hammasi dastur ichida chiziladi, musiqa va ovozlar ham dasturning o'zida yaratiladi.",
              style="Izoh.TLabel", wraplength=700).grid(row=6, column=0, columnspan=2, sticky="w", pady=(10, 0))

    h_past = tk.Frame(himoya_sahifa, bg=FON_R)
    h_past.pack(fill="x", padx=22, pady=(0, 16), side="bottom")
    h_tugma = ttk.Button(h_past, text="🎬   JANG VIDEOSINI YARATISH", style="Katta.TButton")
    h_tugma.pack(fill="x")
    h_jarayon = ttk.Progressbar(h_past, mode="determinate")
    h_jarayon.pack(fill="x", pady=(10, 0))
    h_holat = tk.Label(h_past, text="Tayyor.", font=(SHRIFT, 10), fg="#475569", bg=FON_R, anchor="w")
    h_holat.pack(fill="x", pady=(6, 0))

    def himoya_yaratish():
        try:
            soni_, t_, ser_ = int(h_soni.get()), float(h_vaqt.get()), int(h_seriya.get())
        except (ValueError, tk.TclError):
            messagebox.showerror("Xato", "Son noto'g'ri kiritilgan."); return
        try:
            yol = vaqtincha_chiqish(f"raqamlar_jangi_{ser_}.mp4")
        except OSError as e:
            messagebox.showerror("Xato", f"Ish stolida papka yaratib bo'lmadi:\n{e}"); return
        saqla()
        for t__ in (h_tugma, b_tugma, yarat_tugma):
            t__.state(["disabled"])
        mus = 0.36 * musiqa_kuch.get() / 100 if musiqa_bor.get() else 0.0
        h_jarayon.config(maximum=soni_ * 5 * (2 if h_fmt.get() == "ikkalasi" else 1), value=0)

        def prog(i, n, m):
            keyin(lambda: (h_jarayon.config(maximum=n, value=i), h_holat.config(text=f"Yaratilmoqda {i}/{n}:  {m}")))

        def ish():
            try:
                natija = himoya_video_yarat(yol, soni_, t_, h_til.get(), prog, kanal_nomi.get(), kanal_user.get(),
                                            rasm_yoli.get(), mus, h_fmt.get(), h_qiyin.get(), ser_)
                keyin(h_tayyor, papkalarga_joyla(natija, "Raqamlar jangi", f"#{ser_}"), None)
            except Exception as e:  # noqa
                if not isinstance(e, Toxtatildi):
                    xato_yoz()
                vaqtincha_tozala(yol)
                keyin(h_tayyor, None, str(e))
        threading.Thread(target=ish, daemon=True).start()

    def h_tayyor(natija, xato):
        for t__ in (h_tugma, b_tugma, yarat_tugma):
            t__.state(["!disabled"])
        if xato:
            h_holat.config(text="Xato."); messagebox.showerror("Xato", xato); return
        h_holat.config(text=f"✅ Tayyor: {len(natija)} ta video yaratildi")
        try:
            h_seriya.set(int(h_seriya.get()) + 1)
        except (ValueError, tk.TclError):
            pass
        saqla()
        youtube_oynasi(natija)
    h_tugma.config(command=himoya_yaratish)
    root._himoya_saqla = lambda: {"h_soni": h_soni.get(), "h_vaqt": h_vaqt.get(), "h_qiyin": h_qiyin.get(),
                                  "h_til": h_til.get(), "h_format": h_fmt.get(), "h_seriya": h_seriya.get()}

    # ---------------------------------------------------------------- TINCHLAN BOLAJON SAHIFASI
    t_raqam = tk.IntVar(value=max(1, min(TB_LABIRINT_SONI, int(s.get("t_raqam", 1)))))
    t_uzunlik = tk.IntVar(value=max(TB_UZUNLIK_MIN, min(TB_UZUNLIK_MAX, int(s.get("t_uzunlik", 45)))))
    t_kuy = tk.IntVar(value=s.get("t_kuy", 0))
    t_kuch = tk.DoubleVar(value=s.get("t_kuch", 60))
    t_til = tk.StringVar(value=s.get("t_til", "uz"))
    t_obuna = tk.BooleanVar(value=s.get("t_obuna", True))
    t_layk = tk.BooleanVar(value=s.get("t_layk", True))
    t_kanal = tk.BooleanVar(value=s.get("t_kanal", True))
    t_ishlatilgan = set(int(x) for x in s.get("t_ishlatilgan", []) if str(x).isdigit())
    t_uslub = tk.StringVar(value=s.get("t_uslub", "klassik") if s.get("t_uslub") in [u[0] for u in TB_USLUBLAR]
                           else "klassik")

    t_tana = tk.Frame(tinch_sahifa, bg=FON_R)
    t_tana.pack(fill="both", expand=True, padx=22, pady=(16, 0))
    kt1, tb_ = karta_(t_tana, 1, "Tinchlan bolajon — suv labirint", "#0ea5e9", "faqat Shorts")
    kt1.pack(fill="x")
    tb_.columnconfigure(1, weight=1)
    ttk.Label(tb_, text="Tanlovlar", style="Yorliq.TLabel", width=14).grid(row=0, column=0, sticky="nw", pady=6)
    ttq_ = ttk.Frame(tb_)
    ttq_.grid(row=0, column=1, sticky="nsew", pady=6)
    t_xulosa = tk.Label(ttq_, text="", font=(SHRIFT, 10), fg="#334155", bg="#f8fafc", justify="left",
                        anchor="w", padx=10, pady=8, highlightthickness=1, highlightbackground=CHIZIQ)
    t_xulosa.pack(fill="x")
    ttk.Button(ttq_, text="✏  Tanlovlarni o'zgartirish", style="Sariq.TButton",
               command=lambda: sahifa_och("t_tanlov")).pack(anchor="w", pady=(8, 0))
    ttk.Label(tb_, text="Suv voronkadan labirintga quyiladi: pol bo'ylab oqadi, chuqurlarni to'ldiradi va pastdagi "
                        "chiqishga yetganda quyilish to'xtaydi. Har bir labirintning o'z raqami bor — video yasalgach "
                        "keyingi labirint o'zi tanlanadi, shuning uchun videolar takrorlanmaydi.",
              style="Izoh.TLabel", wraplength=700).grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
    t_past = tk.Frame(tinch_sahifa, bg=FON_R)
    t_past.pack(fill="x", padx=22, pady=(0, 16), side="bottom")
    t_tugma = ttk.Button(t_past, text="🎬   TINCHLAN BOLAJON VIDEOSINI YARATISH", style="Katta.TButton")
    t_tugma.pack(fill="x")
    t_jarayon = ttk.Progressbar(t_past, mode="determinate")
    t_jarayon.pack(fill="x", pady=(10, 0))
    t_holat = tk.Label(t_past, text="Tayyor.", font=(SHRIFT, 10), fg="#475569", bg=FON_R, anchor="w")
    t_holat.pack(fill="x", pady=(6, 0))

    def t_xulosa_yangila(*_):
        n_ = t_raqam.get()
        kuy_ = t_kuy.get()
        kuy_m = f"{kuy_ + 1}. {TINCH_KUYLAR[kuy_][0]}" if 0 <= kuy_ < len(TINCH_KUYLAR) else "har safar boshqa"
        bz_ = [nm for v_, nm in ((t_obuna, "obuna"), (t_layk, "layk"), (t_kanal, "kanal logosi")) if v_.get()]
        us_n = {u[0]: u[1] for u in TB_USLUBLAR}[t_uslub.get()]
        t_xulosa.config(text=f"🎨 {us_n}   •   🌀 Labirint #{n_}" + ("  (oldin ishlatilgan)" if n_ in t_ishlatilgan else "") +
                        f"   •   ⏱ {t_uzunlik.get()} soniya   •   📱 Shorts\n🎵 {kuy_m}\n"
                        f"{'🇺🇿 Ozbekcha' if t_til.get() == 'uz' else '🇬🇧 English'}   •   "
                        f"✨ Bezak: {', '.join(bz_) if bz_ else 'yoq'}".replace("Ozbekcha", "O'zbekcha")
                        .replace("yoq", "yo'q"))

    def keyingi_raqam(n_):
        for k_ in range(1, TB_LABIRINT_SONI + 1):
            m_ = (n_ - 1 + k_) % TB_LABIRINT_SONI + 1
            if m_ not in t_ishlatilgan:
                return m_
        return n_ % TB_LABIRINT_SONI + 1

    def tinch_yaratish():
        try:
            yol = vaqtincha_chiqish(f"tinchlan_{t_raqam.get()}.mp4")
        except OSError as e:
            messagebox.showerror("Xato", f"Ish stolida papka yaratib bo'lmadi:\n{e}"); return
        saqla()
        for t__ in (t_tugma, b_tugma, yarat_tugma, h_tugma):
            t__.state(["disabled"])
        raqam_ = t_raqam.get()

        def prog(i, n, m):
            keyin(lambda: (t_jarayon.config(maximum=max(1, n), value=i),
                           t_holat.config(text=f"Yaratilmoqda:  {m}")))

        def ish():
            try:
                if t_uslub.get() != "klassik":
                    natija = silliq_video_yarat(
                        yol, t_uslub.get(), raqam_, t_uzunlik.get(), t_kuy.get(), t_til.get(),
                        dict(obuna=t_obuna.get(), layk=t_layk.get(), kanal=t_kanal.get()), prog,
                        kanal_nomi.get(), kanal_user.get(), rasm_yoli.get(), max(.05, t_kuch.get() / 100))
                else:
                  natija = tinch_video_yarat(
                    yol, raqam_, t_uzunlik.get(), t_kuy.get(), t_til.get(),
                    dict(obuna=t_obuna.get(), layk=t_layk.get(), kanal=t_kanal.get()), prog,
                    kanal_nomi.get(), kanal_user.get(), rasm_yoli.get(), max(.05, t_kuch.get() / 100))
                keyin(t_tayyor, papkalarga_joyla(natija, "Tinchlan bolajon", f"#{raqam_}"), None, raqam_)
            except Exception as e:  # noqa
                if not isinstance(e, Toxtatildi):
                    xato_yoz()
                vaqtincha_tozala(yol)
                keyin(t_tayyor, None, str(e), raqam_)
        threading.Thread(target=ish, daemon=True).start()

    def t_tayyor(natija, xato, raqam_):
        for t__ in (t_tugma, b_tugma, yarat_tugma, h_tugma):
            t__.state(["!disabled"])
        if xato:
            t_holat.config(text="Xato."); messagebox.showerror("Xato", xato); return
        t_ishlatilgan.add(raqam_)
        t_raqam.set(keyingi_raqam(raqam_))           # labirint har safar almashadi
        t_holat.config(text=f"✅ Tayyor: Labirint #{raqam_}. Keyingi video uchun #{t_raqam.get()} tanlandi.")
        t_xulosa_yangila()
        saqla()
        youtube_oynasi(natija)
    t_tugma.config(command=tinch_yaratish)
    root._tinch_saqla = lambda: {"t_raqam": t_raqam.get(), "t_uzunlik": t_uzunlik.get(), "t_kuy": t_kuy.get(),
                                 "t_kuch": t_kuch.get(), "t_til": t_til.get(), "t_obuna": t_obuna.get(),
                                 "t_layk": t_layk.get(), "t_kanal": t_kanal.get(),
                                 "t_ishlatilgan": sorted(t_ishlatilgan), "t_uslub": t_uslub.get()}

    # --- Tinchlan bolajon tanlovlar oynasi (5 qadam)
    T_QADAMLAR = ["Uslub va labirint", "Uzunlik", "Musiqa", "Til", "Bezak"]
    T_MATNLAR = [("1. Uslub va labirint", "Avval uslubni tanlang. Klassik uslubda 50 ta labirint, har birining raqami bor (videoda ham ko'rinadi). ✓ — oldin "
                                           "video yasalganlari. Video yasalgach keyingisi o'zi tanlanadi."),
                 ("2. Video uzunligi", "30 soniyadan 1 daqiqa 10 soniyagacha. Suv tezligi shunga moslashadi."),
                 ("3. Tinchlantiruvchi musiqa", "15 ta sokin kuydan birini tanlang. ▶ bosib eshitib ko'ring."),
                 ("4. Video tili", "Yakundagi yozuv, obuna/layk yozuvlari va YouTube matni shu tilda bo'ladi."),
                 ("5. Bezak", "Videoni bezash: obuna bo'ling va layk animatsiyalari, pastda kanal logosi va nomi.")]
    tq_qadam = tk.IntVar(value=0)
    tw_ = tk.Frame(t_tanlov_sahifa, bg=FON_R)
    tw_.pack(fill="both", expand=True, padx=22, pady=(14, 0))
    tq_chiziq = tk.Frame(tw_, bg=FON_R)
    tq_chiziq.pack(fill="x", pady=(0, 12))
    tq_belgilar = []
    for i_, nom_ in enumerate(T_QADAMLAR):
        f_ = tk.Frame(tq_chiziq, bg=FON_R)
        f_.pack(side="left", expand=True)
        c_ = tk.Canvas(f_, width=34, height=34, bg=FON_R, highlightthickness=0)
        c_.pack(side="left")
        l_ = tk.Label(f_, text=nom_, font=(SHRIFT, 10, "bold"), bg=FON_R)
        l_.pack(side="left", padx=6)
        tq_belgilar.append((c_, l_))
    tq_karta = tk.Frame(tw_, bg=OQ_R, highlightthickness=1, highlightbackground=CHIZIQ)
    tq_karta.pack(fill="both", expand=True)
    tq_sarl = tk.Label(tq_karta, text="", font=(SHRIFT, 17, "bold"), fg=MATN_R, bg=OQ_R)
    tq_sarl.pack(anchor="w", padx=24, pady=(18, 0))
    tq_izoh = tk.Label(tq_karta, text="", font=(SHRIFT, 10), fg=XIRA_R, bg=OQ_R, justify="left", wraplength=900)
    tq_izoh.pack(anchor="w", padx=24, pady=(4, 10))
    tq_tana = tk.Frame(tq_karta, bg=OQ_R)
    tq_tana.pack(fill="both", expand=True, padx=24, pady=(0, 16))
    tq_ramka = [ttk.Frame(tq_tana) for _ in T_QADAMLAR]
    tq_past = tk.Frame(t_tanlov_sahifa, bg=FON_R)
    tq_past.pack(fill="x", padx=22, pady=12)
    tq_orqaga = ttk.Button(tq_past, text="←  Orqaga")
    tq_orqaga.pack(side="left")
    tq_keyingi = ttk.Button(tq_past, text="Keyingi  →", style="Kok.TButton")
    tq_keyingi.pack(side="right", ipadx=20)
    tq_holat = tk.Label(tq_past, text="", font=(SHRIFT, 10, "bold"), fg=KOK, bg=FON_R)
    tq_holat.pack(side="left", padx=16)

    # 1. Labirint: 50 ta kichik rasm (aylantiriladigan ro'yxat)
    f_l = tq_ramka[0]
    usq_ = ttk.Frame(f_l)
    usq_.pack(fill="x", pady=(0, 10))
    us_izoh = ttk.Label(f_l, text="", style="Izoh.TLabel", wraplength=860)

    def us_tanlandi():
        u_ = t_uslub.get()
        us_izoh.config(text={a: c for a, b, c in TB_USLUBLAR}[u_] + (
            "" if u_ == "klassik" else ".  Bu uslubda raqam — labirint naqshi: har raqamda labirint boshqacha chiziladi."))
        if u_ == "klassik":
            l_sb.pack(side="right", fill="y"); l_kanva.pack(side="left", fill="both", expand=True)
        else:
            l_sb.pack_forget(); l_kanva.pack_forget()
        t_xulosa_yangila()
    for kod_, nm_, _iz in TB_USLUBLAR:
        ttk.Radiobutton(usq_, text=nm_, value=kod_, variable=t_uslub, style="Chip.Toolbutton",
                        command=us_tanlandi).pack(side="left", padx=(0, 10))
    us_izoh.pack(anchor="w", pady=(0, 10))
    lq_ = ttk.Frame(f_l)
    lq_.pack(fill="x", pady=(0, 8))
    ttk.Label(lq_, text="Raqam bilan:", style="Yorliq.TLabel").pack(side="left")
    ttk.Spinbox(lq_, from_=1, to=TB_LABIRINT_SONI, textvariable=t_raqam, width=5,
                command=lambda: l_belgila()).pack(side="left", padx=8)
    ttk.Button(lq_, text="⏭  Keyingi ishlatilmagan", style="Tingla.TButton",
               command=lambda: (t_raqam.set(keyingi_raqam(t_raqam.get() - 1 if t_raqam.get() not in t_ishlatilgan
                                                         else t_raqam.get())), l_belgila())).pack(side="left", padx=8)
    l_sanoq = ttk.Label(lq_, text="", style="Izoh.TLabel")
    l_sanoq.pack(side="right")
    l_kanva = tk.Canvas(f_l, bg=OQ_R, highlightthickness=0, height=380)
    l_sb = ttk.Scrollbar(f_l, command=l_kanva.yview)
    l_kanva.configure(yscrollcommand=l_sb.set)
    l_sb.pack(side="right", fill="y")
    l_kanva.pack(side="left", fill="both", expand=True)
    l_ichki = tk.Frame(l_kanva, bg=OQ_R)
    l_kanva.create_window((0, 0), window=l_ichki, anchor="nw")
    l_ichki.bind("<Configure>", lambda e: l_kanva.configure(scrollregion=l_kanva.bbox("all")))
    l_kanva.bind_all("<MouseWheel>", lambda e: l_kanva.yview_scroll(-e.delta // 120, "units")
                     if str(t_tanlov_sahifa) in str(e.widget) and tq_qadam.get() == 0 else None, add="+")
    l_kataklar = {}

    def l_belgila(*_):
        try:
            n_ = int(t_raqam.get())
        except (ValueError, tk.TclError):
            return
        for k_, (fr_, lb_) in l_kataklar.items():
            tanlangan = k_ == n_
            fr_.config(highlightbackground=KOK if tanlangan else ("#cbd5e1" if k_ not in t_ishlatilgan else "#86efac"),
                       highlightthickness=3 if tanlangan else 1)
            lb_.config(text=f"#{k_}" + ("  ✓" if k_ in t_ishlatilgan else ""),
                       fg=KOK if tanlangan else (YASHIL_R if k_ in t_ishlatilgan else MATN_R))
        l_sanoq.config(text=f"Ishlatilgan: {len(t_ishlatilgan)} / {TB_LABIRINT_SONI}")
        t_xulosa_yangila()

    def l_qur():
        if l_kataklar:
            l_belgila(); return
        for k_ in range(1, TB_LABIRINT_SONI + 1):
            fr_ = tk.Frame(l_ichki, bg=OQ_R, highlightthickness=1, highlightbackground="#cbd5e1", cursor="hand2")
            fr_.grid(row=(k_ - 1) // 10, column=(k_ - 1) % 10, padx=5, pady=5)
            im_ = tk_rasm(tb_labirint_rasm(k_, 66))
            li_ = tk.Label(fr_, image=im_, bg="#111317", cursor="hand2")
            li_.image = im_
            li_.pack()
            lb_ = tk.Label(fr_, text=f"#{k_}", font=(SHRIFT, 10, "bold"), bg=OQ_R, cursor="hand2")
            lb_.pack(fill="x")
            for w_ in (fr_, li_, lb_):
                w_.bind("<Button-1>", lambda e, k_=k_: (t_raqam.set(k_), l_belgila()))
            l_kataklar[k_] = (fr_, lb_)
        l_belgila()
    t_raqam.trace_add("write", lambda *_: l_belgila() if l_kataklar else None)

    # 2. Uzunlik
    f_u = tq_ramka[1]
    uq_ = ttk.Frame(f_u)
    uq_.pack(anchor="w", pady=(6, 10))
    for v_, nm_ in ((30, "⚡ 30 s"), (45, "45 s"), (60, "1 daqiqa"), (70, "1:10")):
        ttk.Radiobutton(uq_, text=nm_, value=v_, variable=t_uzunlik, style="Chip.Toolbutton",
                        command=lambda: t_xulosa_yangila()).pack(side="left", padx=(0, 10))
    us_ = ttk.Frame(f_u)
    us_.pack(anchor="w", pady=(10, 0))
    ttk.Label(us_, text="Aniq:", style="Yorliq.TLabel").pack(side="left")
    u_sl = ttk.Scale(us_, from_=TB_UZUNLIK_MIN, to=TB_UZUNLIK_MAX, length=360,
                     command=lambda v: (t_uzunlik.set(int(float(v))), t_xulosa_yangila()))
    u_sl.set(t_uzunlik.get())
    u_sl.pack(side="left", padx=10)
    u_lbl = ttk.Label(us_, text="", style="Yorliq.TLabel")
    u_lbl.pack(side="left")
    t_uzunlik.trace_add("write", lambda *_: (u_lbl.config(text=f"{t_uzunlik.get()} soniya"),
                                             u_sl.set(t_uzunlik.get()) if abs(u_sl.get() - t_uzunlik.get()) >= 1 else None))
    u_lbl.config(text=f"{t_uzunlik.get()} soniya")
    ttk.Label(f_u, text="Video oxirida 3 soniyalik «Tinchlandingmi?» yozuvi bor. Kompyuter tezligiga qarab "
                        "1 daqiqalik video 3–6 daqiqada tayyor bo'ladi.",
              style="Izoh.TLabel", wraplength=820).pack(anchor="w", pady=(16, 0))

    # 3. Musiqa
    f_m = tq_ramka[2]
    ijro_r = [0]

    def t_eshit(n_):
        ijro_r[0] += 1
        r_ = ijro_r[0]
        ovoz_ijro(None)
        tq_holat.config(text=f"⏳ «{TINCH_KUYLAR[n_][0]}» tayyorlanmoqda...", fg=XIRA_R)

        def ish():
            try:
                yol_ = tinch_kuy_namuna_yoli(n_)
                keyin(t_ijro, r_, yol_, n_, None)
            except Exception as e:  # noqa
                xato_yoz()
                keyin(t_ijro, r_, None, n_, str(e))
        threading.Thread(target=ish, daemon=True).start()

    def t_ijro(r_, yol_, n_, xato):
        if xato:
            tq_holat.config(text="⚠ Eshittirib bo'lmadi", fg="#dc2626"); return
        if r_ != ijro_r[0]:
            return
        ovoz_ijro(yol_)
        tq_holat.config(text=f"🔊 Eshitilmoqda: {TINCH_KUYLAR[n_][0]}", fg=KOK)

    def t_toxtat():
        ijro_r[0] += 1
        ovoz_ijro(None)
        tq_holat.config(text="")
    mq_ = ttk.Frame(f_m)
    mq_.pack(fill="x", pady=(0, 8))
    ttk.Label(mq_, text="Musiqa balandligi", style="Yorliq.TLabel").pack(side="left")
    ttk.Scale(mq_, from_=10, to=100, variable=t_kuch, length=220).pack(side="left", padx=10)
    ttk.Button(mq_, text="⏹ To'xtatish", style="Tingla.TButton", command=t_toxtat).pack(side="right")
    mi_ = ttk.Frame(f_m)
    mi_.pack(fill="x")
    ttk.Radiobutton(mi_, text="🎲  Har safar boshqa kuy (tasodifiy)", value=-1, variable=t_kuy,
                    style="Ovoz.TRadiobutton", command=lambda: t_xulosa_yangila()).grid(
        row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
    for n_, kz in enumerate(TINCH_KUYLAR):
        r_ = ttk.Frame(mi_)
        r_.grid(row=1 + n_ // 3, column=n_ % 3, sticky="w", padx=(0, 26), pady=3)
        ttk.Button(r_, text="▶", width=3, style="Tingla.TButton", command=lambda n_=n_: t_eshit(n_)).pack(side="left")
        ttk.Radiobutton(r_, text=f"{n_ + 1}. {kz[0]}", value=n_, variable=t_kuy, style="Ovoz.TRadiobutton",
                        command=lambda: t_xulosa_yangila()).pack(side="left", padx=(8, 4))
        ttk.Label(r_, text=kz[1], style="Izoh.TLabel").pack(side="left")
    ttk.Label(f_m, text="🎵 Hamma kuylarni dastur o'zi yaratadi (begona musiqa yo'q). Suv shildirashi va tomchilar "
                        "ovozi musiqa ustiga sekin qo'shiladi. Birinchi eshitishda 5–20 soniya tayyorlanadi.",
              style="Izoh.TLabel", wraplength=820, justify="left").pack(anchor="w", pady=(14, 0))

    # 4. Til
    f_t = tq_ramka[3]
    tlq_ = ttk.Frame(f_t)
    tlq_.pack(anchor="w")
    for kod, nom_ in (("uz", "🇺🇿  O'zbekcha"), ("en", "🇬🇧  English")):
        ttk.Radiobutton(tlq_, text=nom_, value=kod, variable=t_til, style="KChip.Toolbutton",
                        command=lambda: t_xulosa_yangila()).pack(side="left", anchor="n", padx=(0, 14), pady=10)

    # 5. Bezak
    f_b = tq_ramka[4]
    for v_, nm_ in ((t_obuna, "🔔  «Obuna bo'ling» tugmasi — boshida chiqadi va bosiladi"),
                    (t_layk, "👍  «Layk bosing» — suv chiqishga yetganda"),
                    (t_kanal, "🖼  Pastda kanal logosi va nomi")):
        ttk.Checkbutton(f_b, text=nm_, variable=v_, command=lambda: t_xulosa_yangila()).pack(anchor="w", pady=5)
    kq_ = ttk.Frame(f_b)
    kq_.pack(anchor="w", pady=(14, 0))
    ttk.Label(kq_, text="Kanal nomi", style="Yorliq.TLabel", width=12).grid(row=0, column=0, sticky="w")
    t_kn = ttk.Entry(kq_, width=32)
    t_kn.grid(row=0, column=1, sticky="w", pady=4)

    def t_kn_yoz(*_):
        kanal_nomi.delete(0, "end"); kanal_nomi.insert(0, t_kn.get()); rasm_yangila(); t_logo_yangila()
    t_kn.bind("<KeyRelease>", t_kn_yoz)
    ttk.Label(kq_, text="Kanal rasmi", style="Yorliq.TLabel").grid(row=1, column=0, sticky="w")
    kr_ = ttk.Frame(kq_)
    kr_.grid(row=1, column=1, sticky="w", pady=4)
    t_logo = ttk.Label(kr_)
    t_logo.pack(side="left", padx=(0, 10))

    def t_logo_yangila():
        try:
            t_logo.img = ImageTk.PhotoImage(kanal_belgisi(40))
            t_logo.config(image=t_logo.img)
        except Exception:  # noqa
            pass
    ttk.Button(kr_, text="🖼  Tanlash...", style="Sariq.TButton",
               command=lambda: (rasm_tanla(), t_logo_yangila())).pack(side="left")
    ttk.Label(f_b, text="Animatsiyalar dasturning o'zida chiziladi. Kanal nomi va rasmi boshqa bo'limlar bilan "
                        "umumiy (Raqamli bolajon sahifasidagi «Kanal» bilan bir xil).",
              style="Izoh.TLabel", wraplength=820).pack(anchor="w", pady=(14, 0))

    def tq_och(n):
        tq_qadam.set(n)
        if n != 2:
            t_toxtat()
        for i_, f_ in enumerate(tq_ramka):
            if i_ == n:
                f_.pack(fill="both", expand=True)
            else:
                f_.pack_forget()
        for i_, (c_, l_) in enumerate(tq_belgilar):
            c_.delete("all")
            rang_ = YASHIL_R if i_ < n else KOK if i_ == n else "#cbd5e1"
            c_.create_oval(2, 2, 32, 32, fill=rang_, outline=rang_)
            c_.create_text(17, 17, text="✓" if i_ < n else str(i_ + 1), fill="#ffffff", font=(SHRIFT, 11, "bold"))
            l_.config(fg=MATN_R if i_ <= n else OCH_R)
        tq_sarl.config(text=T_MATNLAR[n][0])
        tq_izoh.config(text=T_MATNLAR[n][1])
        tq_orqaga.config(text="←  Orqaga" if n else "←  Bosh sahifa")
        tq_keyingi.config(text="✓  Tayyor — Tinchlan bolajon sahifasiga o'tish" if n == len(T_QADAMLAR) - 1
                          else "Keyingi  →")
        if n == 0:
            l_qur(); us_tanlandi()
        if n == 4:
            t_kn.delete(0, "end"); t_kn.insert(0, kanal_nomi.get()); t_logo_yangila()

    def tq_oldinga():
        n = tq_qadam.get()
        if n < len(T_QADAMLAR) - 1:
            tq_och(n + 1)
        else:
            t_toxtat(); saqla(); t_xulosa_yangila(); sahifa_och("tinch")

    def tq_ortga():
        n = tq_qadam.get()
        if n:
            tq_och(n - 1)
        else:
            t_toxtat(); sahifa_och("bosh")
    tq_keyingi.config(command=tq_oldinga)
    tq_orqaga.config(command=tq_ortga)
    root._tanlovlar["t_tanlov"] = lambda: tq_och(0)
    t_xulosa_yangila()

    # ---------------------------------------------------------------- TOPQIR BOLAJON SAHIFASI
    q_raqam = tk.IntVar(value=max(1, int(s.get("q_raqam", 1) or 1)))
    q_uslub = tk.StringVar(value=s.get("q_uslub", "aralash"))
    q_daraja = tk.StringVar(value=s.get("q_daraja", "orta"))
    q_bosqich = tk.IntVar(value=max(1, min(5, int(s.get("q_bosqich", 3) or 3))))
    q_boss = tk.BooleanVar(value=s.get("q_boss", True))
    q_kuy = tk.IntVar(value=s.get("q_kuy", -1))
    q_kuch = tk.DoubleVar(value=s.get("q_kuch", 45))
    q_til = tk.StringVar(value=s.get("q_til", "uz"))
    q_obuna = tk.BooleanVar(value=s.get("q_obuna", True))
    q_layk = tk.BooleanVar(value=s.get("q_layk", True))
    q_kanal = tk.BooleanVar(value=s.get("q_kanal", True))

    q_tana = tk.Frame(topqir_sahifa, bg=FON_R)
    q_tana.pack(fill="both", expand=True, padx=22, pady=(16, 0))
    kq1, qb_ = karta_(q_tana, 1, "Topqir bolajon — diqqat o'yinlari", "#f59e0b", "faqat Shorts")
    kq1.pack(fill="x")
    qb_.columnconfigure(1, weight=1)
    ttk.Label(qb_, text="Tanlovlar", style="Yorliq.TLabel", width=14).grid(row=0, column=0, sticky="nw", pady=6)
    qtq_ = ttk.Frame(qb_)
    qtq_.grid(row=0, column=1, sticky="nsew", pady=6)
    q_xulosa = tk.Label(qtq_, text="", font=(SHRIFT, 10), fg="#334155", bg="#f8fafc", justify="left",
                        anchor="w", padx=10, pady=8, highlightthickness=1, highlightbackground=CHIZIQ)
    q_xulosa.pack(fill="x")
    ttk.Button(qtq_, text="✏  Tanlovlarni o'zgartirish", style="Sariq.TButton",
               command=lambda: sahifa_och("q_tanlov")).pack(anchor="w", pady=(8, 0))
    ttk.Label(qb_, text="«Koptok qaysi stakanda?» — stakanlar aralashadi, bola koptokni kuzatadi (oddiy, ikki o'yin "
                        "birga, 12 stakanli BOSS). «Ko'zingni uzma!» — sharchalar yuguradi, bola belgilanganini "
                        "kuzatadi. Har videoning o'z raqami bor: ranglar, naqshlar va harakatlar shu raqamdan "
                        "yasaladi, video yasalgach raqam o'zi bittaga oshadi — videolar takrorlanmaydi.",
              style="Izoh.TLabel", wraplength=700).grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
    ttk.Label(qb_, text="«Farqni top» — tepada va pastda ikki rasm, ular orasida 4–6 ta farq. Bola 15 soniyada "
                        "topadi, keyin farqlar qizil doira bilan birma-bir ko'rsatiladi. Rasmlar har safar dasturda "
                        "yangidan chiziladi (bog', dengiz tubi, koinot, shahar, oshxona, qish).",
              style="Izoh.TLabel", wraplength=700).grid(row=2, column=0, columnspan=2, sticky="w", pady=(6, 0))
    q_past = tk.Frame(topqir_sahifa, bg=FON_R)
    q_past.pack(fill="x", padx=22, pady=(0, 16), side="bottom")
    q_tugma = ttk.Button(q_past, text="🎬   TOPQIR BOLAJON VIDEOSINI YARATISH", style="Katta.TButton")
    q_tugma.pack(fill="x")
    q_jarayon = ttk.Progressbar(q_past, mode="determinate")
    q_jarayon.pack(fill="x", pady=(10, 0))
    q_holat = tk.Label(q_past, text="Tayyor.", font=(SHRIFT, 10), fg="#475569", bg=FON_R, anchor="w")
    q_holat.pack(fill="x", pady=(6, 0))
    q_uzun = {}

    def q_xulosa_yangila(*_):
        try:
            q_raqam.get(); q_bosqich.get()
        except (tk.TclError, ValueError):
            return
        usl = {k: n for k, n, _ in QB_USLUBLAR}.get(q_uslub.get(), "Aralash")
        dar = dict(QB_QIYINLIK).get(q_daraja.get(), "O'rta")
        kuy_ = q_kuy.get()
        kuy_m = f"{kuy_ + 1}. {MUSIQALAR[kuy_][0]}" if 0 <= kuy_ < len(MUSIQALAR) else "har safar boshqa"
        bz_ = [nm for v_, nm in ((q_obuna, "obuna"), (q_layk, "layk"), (q_kanal, "kanal logosi")) if v_.get()]
        kalit_ = (q_raqam.get(), q_uslub.get(), q_daraja.get(), q_bosqich.get(), q_boss.get())
        if kalit_ not in q_uzun:
            q_uzun[kalit_] = topqir_davomiyligi(q_uslub.get(), q_daraja.get(), q_bosqich.get(), q_boss.get(),
                                                q_raqam.get())
        sek = int(round(q_uzun[kalit_]))
        q_xulosa.config(text=f"🧠 Video #{q_raqam.get()}   •   {usl}   •   {dar}   •   {q_bosqich.get()} bosqich"
                             + ("  (oxirida BOSS)" if q_boss.get() else "") +
                             f"\n⏱ ~{sek // 60}:{sek % 60:02d}   •   📱 Shorts   •   🎵 {kuy_m}\n"
                             f"{'🇺🇿 O`zbekcha' if q_til.get() == 'uz' else '🇬🇧 English'}   •   "
                             f"✨ Bezak: {', '.join(bz_) if bz_ else 'yoq'}".replace("O`zbekcha", "O'zbekcha")
                        .replace("yoq", "yo'q"))

    def topqir_yaratish():
        try:
            yol = vaqtincha_chiqish(f"topqir_{q_raqam.get()}.mp4")
        except OSError as e:
            messagebox.showerror("Xato", f"Ish stolida papka yaratib bo'lmadi:\n{e}"); return
        saqla()
        for t__ in (q_tugma, t_tugma, b_tugma, yarat_tugma, h_tugma):
            t__.state(["disabled"])
        raqam_ = q_raqam.get()

        def prog(i, n, m):
            keyin(lambda: (q_jarayon.config(maximum=max(1, n), value=i),
                           q_holat.config(text=f"Yaratilmoqda:  {m}")))

        def ish():
            try:
                natija = topqir_video_yarat(
                    yol, raqam_, q_uslub.get(), q_daraja.get(), q_bosqich.get(), q_boss.get(), q_kuy.get(),
                    q_til.get(), dict(obuna=q_obuna.get(), layk=q_layk.get(), kanal=q_kanal.get()), prog,
                    kanal_nomi.get(), kanal_user.get(), rasm_yoli.get(), max(0.0, q_kuch.get() / 100))
                keyin(q_tayyor, papkalarga_joyla(natija, "Topqir bolajon", f"#{raqam_}"), None, raqam_)
            except Exception as e:  # noqa
                if not isinstance(e, Toxtatildi):
                    xato_yoz()
                vaqtincha_tozala(yol)
                keyin(q_tayyor, None, str(e), raqam_)
        threading.Thread(target=ish, daemon=True).start()

    def q_tayyor(natija, xato, raqam_):
        for t__ in (q_tugma, t_tugma, b_tugma, yarat_tugma, h_tugma):
            t__.state(["!disabled"])
        if xato:
            q_holat.config(text="Xato."); messagebox.showerror("Xato", xato); return
        q_raqam.set(raqam_ + 1)                       # keyingi video boshqacha bo'ladi
        q_holat.config(text=f"✅ Tayyor: Video #{raqam_}. Keyingi video uchun #{q_raqam.get()} tanlandi.")
        q_xulosa_yangila()
        saqla()
        youtube_oynasi(natija)
    q_tugma.config(command=topqir_yaratish)
    root._topqir_saqla = lambda: {"q_raqam": q_raqam.get(), "q_uslub": q_uslub.get(), "q_daraja": q_daraja.get(),
                                  "q_bosqich": q_bosqich.get(), "q_boss": q_boss.get(), "q_kuy": q_kuy.get(),
                                  "q_kuch": q_kuch.get(), "q_til": q_til.get(), "q_obuna": q_obuna.get(),
                                  "q_layk": q_layk.get(), "q_kanal": q_kanal.get()}

    # --- Topqir bolajon tanlovlar oynasi (5 qadam)
    Q_QADAMLAR = ["Uslub", "Bosqichlar", "Musiqa", "Til", "Bezak"]
    Q_MATNLAR = [("1. O'yin uslubi", "Qaysi o'yin bo'lsin? «Aralash» tanlansa, stakan va sharcha bosqichlari "
                                     "navbatma-navbat almashadi. «Farqni top» — ikki rasm, 15 soniyada farqlarni top."),
                 ("2. Qiyinlik va bosqichlar", "Bitta videoda 1–5 ta bosqich. Oxirgi bosqich BOSS bo'lishi mumkin "
                                               "(12 ta stakan yoki ko'p sharcha va 2 ta nishon; «Farqni top»da "
                                               "6 ta farq). Farqni top: oson — 4 ta farq, o'rta va qiyin — 5 ta."),
                 ("3. Fon musiqasi", "30 ta kuydan birini tanlang yoki har safar boshqasi. ▶ bosib eshitib ko'ring."),
                 ("4. Video tili", "Sarlavhalar, savol, javob va YouTube matni shu tilda bo'ladi."),
                 ("5. Bezak", "Obuna bo'ling va layk animatsiyalari, pastda kanal logosi va nomi.")]
    qq_qadam = tk.IntVar(value=0)
    qw_ = tk.Frame(q_tanlov_sahifa, bg=FON_R)
    qw_.pack(fill="both", expand=True, padx=22, pady=(14, 0))
    qq_chiziq = tk.Frame(qw_, bg=FON_R)
    qq_chiziq.pack(fill="x", pady=(0, 12))
    qq_belgilar = []
    for i_, nom_ in enumerate(Q_QADAMLAR):
        f_ = tk.Frame(qq_chiziq, bg=FON_R)
        f_.pack(side="left", expand=True)
        c_ = tk.Canvas(f_, width=34, height=34, bg=FON_R, highlightthickness=0)
        c_.pack(side="left")
        l_ = tk.Label(f_, text=nom_, font=(SHRIFT, 10, "bold"), bg=FON_R)
        l_.pack(side="left", padx=6)
        qq_belgilar.append((c_, l_))
    qq_karta = tk.Frame(qw_, bg=OQ_R, highlightthickness=1, highlightbackground=CHIZIQ)
    qq_karta.pack(fill="both", expand=True)
    qq_sarl = tk.Label(qq_karta, text="", font=(SHRIFT, 17, "bold"), fg=MATN_R, bg=OQ_R)
    qq_sarl.pack(anchor="w", padx=24, pady=(18, 0))
    qq_izoh = tk.Label(qq_karta, text="", font=(SHRIFT, 10), fg=XIRA_R, bg=OQ_R, justify="left", wraplength=900)
    qq_izoh.pack(anchor="w", padx=24, pady=(4, 10))
    qq_tana = tk.Frame(qq_karta, bg=OQ_R)
    qq_tana.pack(fill="both", expand=True, padx=24, pady=(0, 16))
    qq_ramka = [ttk.Frame(qq_tana) for _ in Q_QADAMLAR]
    qq_past = tk.Frame(q_tanlov_sahifa, bg=FON_R)
    qq_past.pack(fill="x", padx=22, pady=12)
    qq_orqaga = ttk.Button(qq_past, text="←  Orqaga")
    qq_orqaga.pack(side="left")
    qq_keyingi = ttk.Button(qq_past, text="Keyingi  →", style="Kok.TButton")
    qq_keyingi.pack(side="right", ipadx=20)
    qq_holat = tk.Label(qq_past, text="", font=(SHRIFT, 10, "bold"), fg=KOK, bg=FON_R)
    qq_holat.pack(side="left", padx=16)

    # 1. Uslub: 3 ta katta karta (rasm bilan)
    def q_uslub_rasm(kod, px=150):
        im = Image.new("RGB", (px * 2, px * 2), (0, 0, 0))
        if kod in ("stakan", "aralash"):
            im = _qb_fon((112, 22, 40), (34, 6, 14), px * 2, px * 2, .45)
        else:
            im = _qb_fon((18, 60, 70), (4, 16, 20), px * 2, px * 2, .45)
        if kod == "stakan":
            sp = _qb_stakan(int(px * .52), (214, 38, 48), "oddiy")
            for k_, x_ in enumerate((.22, .5, .78)):
                dy_ = -int(px * .35) if k_ == 1 else 0
                if k_ == 1:
                    sh_ = _qb_shar(int(px * .09), (150, 230, 40), nur=True)
                    im.paste(sh_, (int(px * 2 * x_ - sh_.width / 2), int(px * 1.28 - sh_.height / 2)), sh_)
                im.paste(sp, (int(px * 2 * x_ - sp.width / 2), int(px * 1.0 - sp.height / 2 + dy_)), sp)
        elif kod == "sharcha":
            rr_ = random.Random(3)
            for k_ in range(14):
                sh_ = _qb_shar(int(px * .085), (255, 176, 30) if k_ == 5 else (40, 200, 230), nur=k_ == 5)
                x_, y_ = rr_.uniform(.25, 1.75) * px, rr_.uniform(.3, 1.7) * px
                im.paste(sh_, (int(x_ - sh_.width / 2), int(y_ - sh_.height / 2)), sh_)
        elif kod == "farq":
            im = _qb_fon((30, 90, 60), (8, 30, 20), px * 2, px * 2, .45)
            for k_, py_ in enumerate((.1, 1.02)):
                pan = Image.new("RGB", (int(px * 1.8), int(px * .86)), (150, 205, 255))
                q_ = _FqQalam(pan, 1)
                sc_ = px * .9 / 640
                q_.w = 1.5
                q_.rect(0, pan.height * .62, pan.width, pan.height, (110, 190, 80), kontur=False)
                _fq_uy(q_, dict(x=pan.width * .3, y=pan.height * .94, s=sc_ * 2.2, rang=(255, 220, 150),
                                tom=(220, 70, 60), eshik=(150, 95, 55), mori=k_ == 0, oyna=2, qor=False))
                _fq_daraxt(q_, dict(x=pan.width * .68, y=pan.height * .97, s=sc_ * 2.6, rang=(80, 180, 80),
                                    meva=4 if k_ == 0 else 0, meva_rang=(232, 60, 70)))
                _fq_quyosh(q_, dict(x=pan.width * .9, y=pan.height * .2, s=sc_ * 1.2,
                                    rang=(252, 206, 40) if k_ == 0 else (250, 130, 40), nur=True, yuz=False))
                im.paste(pan, (int(px * .1), int(px * py_)))
            d_ = ImageDraw.Draw(im, "RGBA")
            for py_ in (.1, 1.02):
                x_, y_ = px * .1 + px * 1.8 * .68, px * py_ + px * .86 * .97 - 112 * px * .9 / 640 * 2.6
                d_.ellipse([x_ - px * .36, y_ - px * .3, x_ + px * .36, y_ + px * .3], outline=(235, 30, 50), width=6)
            _fq_lupa(d_, px * .5, px * 1.5, int(px * .24))
        else:
            sp = _qb_stakan(int(px * .45), (22, 150, 150), "zigzag")
            for x_ in (.25, .55):
                im.paste(sp, (int(px * 2 * x_ - sp.width / 2), int(px * .7 - sp.height / 2)), sp)
            for k_, (x_, y_) in enumerate(((.5, 1.4), (.9, 1.55), (1.3, 1.35), (1.6, 1.6), (1.45, .7), (1.7, 1.0))):
                sh_ = _qb_shar(int(px * .085), (255, 176, 30) if k_ == 2 else (240, 90, 160), nur=k_ == 2)
                im.paste(sh_, (int(x_ * px - sh_.width / 2), int(y_ * px - sh_.height / 2)), sh_)
        return im.resize((px, px), Image.LANCZOS)

    f_us = qq_ramka[0]
    usq_ = tk.Frame(f_us, bg=OQ_R)
    usq_.pack(anchor="w", pady=(4, 0))
    q_us_kartalar = {}

    def q_us_belgila():
        for k_, fr_ in q_us_kartalar.items():
            tan_ = k_ == q_uslub.get()
            fr_.config(highlightbackground="#f59e0b" if tan_ else "#cbd5e1", highlightthickness=3 if tan_ else 1)
        q_xulosa_yangila()
    for kod, nom_, iz_ in QB_USLUBLAR:
        fr_ = tk.Frame(usq_, bg=OQ_R, highlightthickness=1, highlightbackground="#cbd5e1", cursor="hand2")
        fr_.pack(side="left", padx=(0, 16))
        im_ = tk_rasm(q_uslub_rasm(kod))
        li_ = tk.Label(fr_, image=im_, bg=OQ_R, cursor="hand2")
        li_.image = im_
        li_.pack(padx=10, pady=(10, 6))
        l1_ = tk.Label(fr_, text=nom_, font=(SHRIFT, 12, "bold"), fg=MATN_R, bg=OQ_R, cursor="hand2")
        l1_.pack()
        l2_ = tk.Label(fr_, text=iz_, font=(SHRIFT, 9), fg=XIRA_R, bg=OQ_R, wraplength=180, cursor="hand2")
        l2_.pack(pady=(2, 10))
        for w_ in (fr_, li_, l1_, l2_):
            w_.bind("<Button-1>", lambda e, kod=kod: (q_uslub.set(kod), q_us_belgila()))
        q_us_kartalar[kod] = fr_

    # 2. Qiyinlik, bosqichlar, BOSS, video raqami
    f_bq = qq_ramka[1]
    bq1 = ttk.Frame(f_bq)
    bq1.pack(anchor="w", pady=(4, 10))
    ttk.Label(bq1, text="Qiyinlik", style="Yorliq.TLabel", width=16).pack(side="left")
    for kod, nom_ in QB_QIYINLIK:
        ttk.Radiobutton(bq1, text=nom_, value=kod, variable=q_daraja, style="Chip.Toolbutton",
                        command=lambda: q_xulosa_yangila()).pack(side="left", padx=(0, 10))
    bq2 = ttk.Frame(f_bq)
    bq2.pack(anchor="w", pady=10)
    ttk.Label(bq2, text="Bosqichlar soni", style="Yorliq.TLabel", width=16).pack(side="left")
    for k_ in range(1, 6):
        ttk.Radiobutton(bq2, text=str(k_), value=k_, variable=q_bosqich, style="Chip.Toolbutton",
                        command=lambda: q_xulosa_yangila()).pack(side="left", padx=(0, 10))
    ttk.Checkbutton(f_bq, text="👑  Oxirgi bosqich BOSS bo'lsin (12 ta stakan / ko'p sharcha, 2 ta nishon)",
                    variable=q_boss, command=lambda: q_xulosa_yangila()).pack(anchor="w", pady=10)
    bq3 = ttk.Frame(f_bq)
    bq3.pack(anchor="w", pady=10)
    ttk.Label(bq3, text="Video raqami", style="Yorliq.TLabel", width=16).pack(side="left")
    ttk.Spinbox(bq3, from_=1, to=99999, textvariable=q_raqam, width=7,
                command=lambda: q_xulosa_yangila()).pack(side="left")
    ttk.Label(bq3, text="   har video yasalganda o'zi bittaga oshadi", style="Izoh.TLabel").pack(side="left")
    q_uz_lbl = ttk.Label(f_bq, text="", style="Yorliq.TLabel")
    q_uz_lbl.pack(anchor="w", pady=(12, 0))
    ttk.Label(f_bq, text="Bir bosqich ~15–20 soniya. Har bosqich oxirida «Qaysi stakan?» savoli va 3,5 soniya o'ylash "
                         "vaqti, keyin javob ko'rsatiladi. Kompyuter tezligiga qarab 1 daqiqalik video 2–5 daqiqada "
                         "tayyor bo'ladi.", style="Izoh.TLabel", wraplength=820).pack(anchor="w", pady=(8, 0))

    def q_uz_yangila(*_):
        try:
            k_ = (q_raqam.get(), q_uslub.get(), q_daraja.get(), q_bosqich.get(), q_boss.get())
        except (tk.TclError, ValueError):
            return
        q_xulosa_yangila()
        sek = int(round(q_uzun.get(k_, 0)))
        q_uz_lbl.config(text=f"⏱ Video uzunligi: ~{sek // 60}:{sek % 60:02d}")
    for v_ in (q_daraja, q_bosqich, q_boss, q_raqam, q_uslub):
        v_.trace_add("write", q_uz_yangila)

    # 3. Musiqa (Raqamli bolajonning 30 ta kuyi)
    f_qm = qq_ramka[2]
    q_ijro = [0]

    def q_eshit(n_):
        q_ijro[0] += 1
        r_ = q_ijro[0]
        ovoz_ijro(None)
        qq_holat.config(text=f"⏳ «{MUSIQALAR[n_][0]}» tayyorlanmoqda...", fg=XIRA_R)

        def ish():
            try:
                keyin(q_ijro_bosh, r_, musiqa_namuna_yoli(n_), n_, None)
            except Exception as e:  # noqa
                xato_yoz()
                keyin(q_ijro_bosh, r_, None, n_, str(e))
        threading.Thread(target=ish, daemon=True).start()

    def q_ijro_bosh(r_, yol_, n_, xato):
        if xato:
            qq_holat.config(text="⚠ Eshittirib bo'lmadi", fg="#dc2626"); return
        if r_ != q_ijro[0]:
            return
        ovoz_ijro(yol_)
        qq_holat.config(text=f"🔊 Eshitilmoqda: {MUSIQALAR[n_][0]}", fg=KOK)

    def q_toxtat():
        q_ijro[0] += 1
        ovoz_ijro(None)
        qq_holat.config(text="")
    qmq_ = ttk.Frame(f_qm)
    qmq_.pack(fill="x", pady=(0, 8))
    ttk.Label(qmq_, text="Musiqa balandligi", style="Yorliq.TLabel").pack(side="left")
    ttk.Scale(qmq_, from_=0, to=100, variable=q_kuch, length=220).pack(side="left", padx=10)
    ttk.Button(qmq_, text="⏹ To'xtatish", style="Tingla.TButton", command=q_toxtat).pack(side="right")
    qm_kanva = tk.Canvas(f_qm, bg=OQ_R, highlightthickness=0, height=330)
    qm_sb = ttk.Scrollbar(f_qm, command=qm_kanva.yview)
    qm_kanva.configure(yscrollcommand=qm_sb.set)
    qm_sb.pack(side="right", fill="y")
    qm_kanva.pack(side="left", fill="both", expand=True)
    qm_ichki = ttk.Frame(qm_kanva)
    qm_kanva.create_window((0, 0), window=qm_ichki, anchor="nw")
    qm_ichki.bind("<Configure>", lambda e: qm_kanva.configure(scrollregion=qm_kanva.bbox("all")))
    qm_kanva.bind_all("<MouseWheel>", lambda e: qm_kanva.yview_scroll(-e.delta // 120, "units")
                      if str(q_tanlov_sahifa) in str(e.widget) and qq_qadam.get() == 2 else None, add="+")
    ttk.Radiobutton(qm_ichki, text="🎲  Har safar boshqa kuy (tasodifiy)", value=-1, variable=q_kuy,
                    style="Ovoz.TRadiobutton", command=lambda: q_xulosa_yangila()).grid(
        row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
    for n_, mz in enumerate(MUSIQALAR):
        r_ = ttk.Frame(qm_ichki)
        r_.grid(row=1 + n_ // 3, column=n_ % 3, sticky="w", padx=(0, 26), pady=3)
        ttk.Button(r_, text="▶", width=3, style="Tingla.TButton", command=lambda n_=n_: q_eshit(n_)).pack(side="left")
        ttk.Radiobutton(r_, text=f"{n_ + 1}. {mz[0]}", value=n_, variable=q_kuy, style="Ovoz.TRadiobutton",
                        command=lambda: q_xulosa_yangila()).pack(side="left", padx=(8, 4))
    ttk.Label(qm_ichki, text="🎵 Kuylarni dastur o'zi yaratadi (begona musiqa yo'q). Stakan shuvillashi, tik-tak va "
                             "javob jiringlashi musiqa ustiga qo'shiladi.",
              style="Izoh.TLabel", wraplength=820, justify="left").grid(row=12, column=0, columnspan=3,
                                                                        sticky="w", pady=(12, 0))

    # 4. Til
    f_qt = qq_ramka[3]
    qtl_ = ttk.Frame(f_qt)
    qtl_.pack(anchor="w")
    for kod, nom_ in (("uz", "🇺🇿  O'zbekcha"), ("en", "🇬🇧  English")):
        ttk.Radiobutton(qtl_, text=nom_, value=kod, variable=q_til, style="KChip.Toolbutton",
                        command=lambda: q_xulosa_yangila()).pack(side="left", anchor="n", padx=(0, 14), pady=10)

    # 5. Bezak
    f_qb = qq_ramka[4]
    for v_, nm_ in ((q_obuna, "🔔  «Obuna bo'ling» tugmasi — boshida chiqadi va bosiladi"),
                    (q_layk, "👍  «Layk bosing» — oxirida"),
                    (q_kanal, "🖼  Pastda kanal logosi va nomi")):
        ttk.Checkbutton(f_qb, text=nm_, variable=v_, command=lambda: q_xulosa_yangila()).pack(anchor="w", pady=5)
    qkq_ = ttk.Frame(f_qb)
    qkq_.pack(anchor="w", pady=(14, 0))
    ttk.Label(qkq_, text="Kanal nomi", style="Yorliq.TLabel", width=12).grid(row=0, column=0, sticky="w")
    q_kn = ttk.Entry(qkq_, width=32)
    q_kn.grid(row=0, column=1, sticky="w", pady=4)

    def q_kn_yoz(*_):
        kanal_nomi.delete(0, "end"); kanal_nomi.insert(0, q_kn.get()); rasm_yangila(); q_logo_yangila()
    q_kn.bind("<KeyRelease>", q_kn_yoz)
    ttk.Label(qkq_, text="Kanal rasmi", style="Yorliq.TLabel").grid(row=1, column=0, sticky="w")
    qkr_ = ttk.Frame(qkq_)
    qkr_.grid(row=1, column=1, sticky="w", pady=4)
    q_logo = ttk.Label(qkr_)
    q_logo.pack(side="left", padx=(0, 10))

    def q_logo_yangila():
        try:
            q_logo.img = ImageTk.PhotoImage(kanal_belgisi(40))
            q_logo.config(image=q_logo.img)
        except Exception:  # noqa
            pass
    ttk.Button(qkr_, text="🖼  Tanlash...", style="Sariq.TButton",
               command=lambda: (rasm_tanla(), q_logo_yangila())).pack(side="left")
    ttk.Label(f_qb, text="Kanal nomi va rasmi boshqa bo'limlar bilan umumiy.",
              style="Izoh.TLabel", wraplength=820).pack(anchor="w", pady=(14, 0))

    def qq_och(n):
        qq_qadam.set(n)
        if n != 2:
            q_toxtat()
        for i_, f_ in enumerate(qq_ramka):
            if i_ == n:
                f_.pack(fill="both", expand=True)
            else:
                f_.pack_forget()
        for i_, (c_, l_) in enumerate(qq_belgilar):
            c_.delete("all")
            rang_ = YASHIL_R if i_ < n else KOK if i_ == n else "#cbd5e1"
            c_.create_oval(2, 2, 32, 32, fill=rang_, outline=rang_)
            c_.create_text(17, 17, text="✓" if i_ < n else str(i_ + 1), fill="#ffffff", font=(SHRIFT, 11, "bold"))
            l_.config(fg=MATN_R if i_ <= n else OCH_R)
        qq_sarl.config(text=Q_MATNLAR[n][0])
        qq_izoh.config(text=Q_MATNLAR[n][1])
        qq_orqaga.config(text="←  Orqaga" if n else "←  Bosh sahifa")
        qq_keyingi.config(text="✓  Tayyor — Topqir bolajon sahifasiga o'tish" if n == len(Q_QADAMLAR) - 1
                          else "Keyingi  →")
        if n == 0:
            q_us_belgila()
        if n == 1:
            q_uz_yangila()
        if n == 4:
            q_kn.delete(0, "end"); q_kn.insert(0, kanal_nomi.get()); q_logo_yangila()

    def qq_oldinga():
        n = qq_qadam.get()
        if n < len(Q_QADAMLAR) - 1:
            qq_och(n + 1)
        else:
            q_toxtat(); saqla(); q_xulosa_yangila(); sahifa_och("topqir")

    def qq_ortga():
        n = qq_qadam.get()
        if n:
            qq_och(n - 1)
        else:
            q_toxtat(); sahifa_och("bosh")
    qq_keyingi.config(command=qq_oldinga)
    qq_orqaga.config(command=qq_ortga)
    root._tanlovlar["q_tanlov"] = lambda: qq_och(0)
    q_xulosa_yangila()

    root._sah = sahifa_och

    # Ctrl+V/C/X/A klaviatura qaysi tilda bo'lsa ham ishlasin, o'ng tugmada menyu
    def _tugma(e):
        if e.keycode == 86: e.widget.event_generate("<<Paste>>"); return "break"
        if e.keycode == 67: e.widget.event_generate("<<Copy>>"); return "break"
        if e.keycode == 88: e.widget.event_generate("<<Cut>>"); return "break"
        if e.keycode == 65:
            w = e.widget
            try: w.tag_add("sel", "1.0", "end")
            except Exception: w.select_range(0, "end")  # noqa
            return "break"
    menyu = tk.Menu(root, tearoff=0)
    for nom_, h in (("Qo'yish  (Ctrl+V)", "<<Paste>>"), ("Nusxa olish", "<<Copy>>"), ("Kesish", "<<Cut>>")):
        menyu.add_command(label=nom_, command=lambda h=h: root.focus_get().event_generate(h))

    def _menyu(e):
        e.widget.focus_set(); menyu.tk_popup(e.x_root, e.y_root)
    for sinf in ("TEntry", "Entry", "Text", "TSpinbox"):
        if os.name == "nt":
            root.bind_class(sinf, "<Control-KeyPress>", _tugma, add="+")
        root.bind_class(sinf, "<Button-3>", _menyu, add="+")
    sahifa_och("bosh")


    def saqla():
        sozlama_yoz({"yorliq_belgi": s.get("yorliq_belgi"),
                     "buyruq": buyruq.get(), "provayder": provayder.get(),
                     "api_kalit": kalit.get().strip() if provayder.get() == "openai" else ai_kalitlar["openai"],
                     "gemini_kalit": kalit.get().strip() if provayder.get() == "gemini" else ai_kalitlar["gemini"],
                     "model": model.get().strip() if provayder.get() == "openai" else ai_modellar["openai"],
                     "gemini_model": model.get().strip() if provayder.get() == "gemini" else ai_modellar["gemini"],
                     "misollar": matn.get("1.0", "end").strip(), "sarlavha": sarlavha.get(),
                     "vaqt": vaqt.get(), "til": til.get(),
                     "kanal_nomi": kanal_nomi.get(), "kanal_user": kanal_user.get(),
                     "kanal_rasm": rasm_yoli.get(), "musiqa_bor": musiqa_bor.get(),
                     "musiqa_kuch": musiqa_kuch.get(), "format": fmt.get(),
                     "rasmli": rasmli.get(), "diktor_bor": diktor_bor.get(), "diktor": diktor.get(),
                     "musiqa_trek": musiqa_trek.get(), "fon_mavzu": fon_mavzu.get(),
                     **root._bayroq_saqla(), **root._himoya_saqla(), **root._tinch_saqla(),
                     **root._topqir_saqla()})

    def tekshir():
        royxat = []
        for q in matn.get("1.0", "end").splitlines():
            r = misolni_tahlil(q)
            if r:
                royxat.append(r)
        if not royxat:
            raise ValueError("Hech qanday misol yozilmagan.")
        return royxat

    def band(ha):
        for t in (yarat_tugma, gpt_tugma):
            t.state(["disabled"] if ha else ["!disabled"])

    # GPT
    def gpt_ishla():
        pv = provayder.get()
        if not kalit.get().strip():
            if pv == "gemini":
                messagebox.showinfo("Gemini kaliti kerak",
                                    "Bepul Gemini kaliti:\n1) aistudio.google.com/apikey saytiga Google akkaunt bilan kiring\n"
                                    "2) «Create API key» ni bosing va kalitni nusxalang\n3) «📋 Qo'yish» tugmasini bosing")
            else:
                messagebox.showinfo("API kalit kerak", "OpenAI API kalitini kiriting.\n\nKalitni bu yerdan olasiz:\n"
                                    "https://platform.openai.com/api-keys")
            return
        band(True); holat.config(text="🤖 Sun'iy intellekt misollarni yozmoqda...")
        jarayon.config(mode="indeterminate"); jarayon.start(12)

        def ish():
            try:
                royxat = ai_misollar(pv, buyruq.get(), kalit.get().strip(), model.get().strip())
                togri = []
                for m in royxat:
                    try:
                        if misolni_tahlil(m):
                            togri.append(m)
                    except ValueError:
                        pass
                keyin(gpt_tayyor, togri, None)
            except Exception as e:  # noqa
                xato_yoz("sun'iy intellekt")
                keyin(gpt_tayyor, None, str(e))
        threading.Thread(target=ish, daemon=True).start()

    def gpt_tayyor(royxat, xato):
        jarayon.stop(); jarayon.config(mode="determinate", value=0); band(False)
        if xato:
            holat.config(text="Xato."); messagebox.showerror("Sun'iy intellekt xatosi", xato); return
        if not royxat:
            holat.config(text="Sun'iy intellekt yaroqli misol qaytarmadi."); return
        if provayder.get() == "gemini" and GEMINI_TANLANGAN[0] and model.get().strip() != GEMINI_TANLANGAN[0]:
            model.delete(0, "end"); model.insert(0, GEMINI_TANLANGAN[0])   # topilgan model eslab qolinadi
        matn.delete("1.0", "end")
        matn.insert("1.0", "\n".join(royxat))
        holat.config(text=f"Sun'iy intellekt {len(royxat)} ta misol yozdi. Endi «Video yaratish» ni bosing.")
        saqla()
    gpt_tugma.config(command=gpt_ishla)

    # Video
    def yaratish():
        try:
            royxat = tekshir()
            t = float(vaqt.get())
        except (ValueError, tk.TclError) as e:
            messagebox.showerror("Xato", str(e)); return
        try:
            yol = vaqtincha_chiqish("matematika.mp4")
        except OSError as e:
            messagebox.showerror("Xato", f"Ish stolida papka yaratib bo'lmadi:\n{e}"); return
        saqla(); band(True)
        jarayon.config(maximum=len(royxat), value=0)
        # 50% balandlik = 0.18 (taymer ovozlarini bosib ketmaydi)
        mus = 0.36 * musiqa_kuch.get() / 100 if musiqa_bor.get() else 0.0
        kanal = dict(kanal_nomi=kanal_nomi.get(), kanal_user=kanal_user.get(),
                     kanal_rasm=rasm_yoli.get(), musiqa=mus, format=fmt.get(),
                     rasmli=rasmli.get(), diktor=diktor.get() if diktor_bor.get() else None,
                     musiqa_trek=musiqa_trek.get(), fon=fon_mavzu.get())
        jarayon.config(maximum=len(royxat) * (2 if fmt.get() == "ikkalasi" else 1))

        def prog(i, n, m):
            keyin(lambda: (jarayon.config(maximum=n, value=i),
                                   holat.config(text=f"Yaratilmoqda {i}/{n}:  {m}")))

        def ish():
            try:
                natija = video_yarat(royxat, yol, t, sarlavha.get().strip() or None, til.get(), prog,
                                   **kanal)
                keyin(tayyor, papkalarga_joyla(natija, "Raqamli bolajon"), None)
            except Exception as e:  # noqa
                if not isinstance(e, Toxtatildi):
                    xato_yoz()
                vaqtincha_tozala(yol)
                keyin(tayyor, None, str(e))
        threading.Thread(target=ish, daemon=True).start()

    def och(yol):
        if os.name == "nt":
            os.startfile(yol)
        else:
            subprocess.Popen(["xdg-open", yol])

    def nusxala(s_):
        root.clipboard_clear()
        root.clipboard_append(s_)
        holat.config(text="📋 Nusxalandi.")

    def youtube_oynasi(natija):
        """Har bir video uchun YouTube nomi, tavsifi va teglari — nusxalash tugmalari bilan."""
        o = tk.Toplevel(root)
        o.title("YouTube uchun matn")
        o.geometry("760x640")
        o.transient(root)
        ttk.Label(o, text="✅ Video tayyor! YouTube'ga qo'yish uchun matnni nusxalang:",
                  font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=12, pady=(12, 6))
        nb = ttk.Notebook(o)
        nb.pack(fill="both", expand=True, padx=12)
        for n in natija:
            yt = n["youtube"]
            sarl = ("📱 Shorts" + (f" {n['qism']}" if n["qism"] else "")) if n["turi"] == "shorts" \
                else "📺 Long"
            f = ttk.Frame(nb, padding=10)
            nb.add(f, text=sarl)
            f.columnconfigure(0, weight=1)
            ttk.Label(f, text=f"Papka: {os.path.basename(n.get('papka') or os.path.dirname(n['yol']))}"
                              f"   ({n['davom']:.0f} soniya)",
                      foreground="#64748b").grid(row=0, column=0, columnspan=2, sticky="w")

            ttk.Label(f, text="Nomi:").grid(row=1, column=0, sticky="w", pady=(8, 2))
            e = ttk.Entry(f)
            e.insert(0, yt["nomi"])
            e.grid(row=2, column=0, sticky="ew")
            ttk.Button(f, text="📋 Nusxalash", command=lambda e=e: nusxala(e.get())).grid(
                row=2, column=1, padx=(6, 0))

            ttk.Label(f, text="Tavsif:").grid(row=3, column=0, sticky="w", pady=(8, 2))
            t = tk.Text(f, height=12, wrap="word", font=("Segoe UI", 10))
            t.insert("1.0", yt["tavsif"])
            t.grid(row=4, column=0, sticky="nsew")
            f.rowconfigure(4, weight=1)
            ttk.Button(f, text="📋 Nusxalash",
                       command=lambda t=t: nusxala(t.get("1.0", "end").strip())).grid(
                row=4, column=1, padx=(6, 0), sticky="n")

            ttk.Label(f, text="Teglar:").grid(row=5, column=0, sticky="w", pady=(8, 2))
            e2 = ttk.Entry(f)
            e2.insert(0, yt["teglar"])
            e2.grid(row=6, column=0, sticky="ew")
            ttk.Button(f, text="📋 Nusxalash", command=lambda e=e2: nusxala(e.get())).grid(
                row=6, column=1, padx=(6, 0))

            tq_ = ttk.Frame(f)
            tq_.grid(row=7, column=0, columnspan=2, sticky="w", pady=(12, 0))
            ttk.Button(tq_, text="▶ Videoni ochish", command=lambda y=n["yol"]: och(y)).pack(side="left")
            ttk.Button(tq_, text="🖼 Muqovani ochish",
                       command=lambda y=n["muqova"]: och(y)).pack(side="left", padx=6)
            ttk.Button(tq_, text="📂 Papkani ochish",
                       command=lambda y=n["yol"]: och(os.path.dirname(os.path.abspath(y)))).pack(side="left")
        pastki = ttk.Frame(o)
        pastki.pack(fill="x", padx=12, pady=8)
        ttk.Label(pastki, text=f"Hammasi Ish stolidagi «{VIDEOLAR_PAPKASI}» papkasida: har video o'z papkasida\n"
                               "(video.mp4, muqova.jpg, youtube_matni.txt).",
                  foreground="#64748b").pack(side="left")
        ttk.Button(pastki, text="📁 Asosiy papkani ochish",
                   command=lambda: och(videolar_papkasi())).pack(side="right")

    def tayyor(natija, xato):
        band(False)
        if xato:
            holat.config(text="Xato."); messagebox.showerror("Xato", xato); return
        holat.config(text=f"✅ Tayyor: {len(natija)} ta video yaratildi")
        youtube_oynasi(natija)
    yarat_tugma.config(command=yaratish)

    root.protocol("WM_DELETE_WINDOW", lambda: (saqla(), root.destroy()))
    if sinov:   # yangilanish sinovi: hamma sahifalar ochiladi, kadrlar chiziladi
        for nom_ in ("raqamjon", "bayroq", "himoya", "tinch", "topqir", "bosh"):
            sahifa_och(nom_); root.update()
        rejim(False)
        m_, j_ = misolni_tahlil("3+4")
        kadr(dict(til="uz", raqam=1, jami=1, matn=m_, javob=j_, vars=variantlar(j_), rasm=None,
                  izoh=tushuntirish(m_, j_, "uz"), maqtov="A'lo!", izohga=False, izohga_matn=""),
             dict(taymer=5, qolgan=5, ochiq=True, ochiq_t=1, kirish=1, chiqish=0))
        root.destroy()
        return
    root.mainloop()


# =================================================================== KIRISH
if __name__ == "__main__":
    # Buyruq qatori: python MatematikaVideo.py misollar.txt video.mp4
    if len(sys.argv) >= 3 and sys.argv[1] == "--himoya":
        # python MatematikaVideo.py --himoya jang.mp4 [long|shorts|ikkalasi] [har_daraja] [soniya]
        a_ = sys.argv
        for n in himoya_video_yarat(a_[2], int(a_[4]) if len(a_) > 4 else 4, float(a_[5]) if len(a_) > 5 else 5,
                                    progress=lambda i, n, m: print(i, n, m),
                                    format=a_[3] if len(a_) > 3 else "long", musiqa=.18):
            print(n["yol"], f"{n['davom']:.0f} s", n["muqova"])
    elif len(sys.argv) >= 3:
        with open(sys.argv[1], encoding="utf-8") as f:
            ms = [r for r in (misolni_tahlil(q) for q in f) if r]
        fmt = sys.argv[3] if len(sys.argv) > 3 else "long"
        for n in video_yarat(ms, sys.argv[2], progress=lambda i, n, m: print(i, n, m), format=fmt):
            print(n["yol"], f"{n['davom']:.0f} s")
    elif "--sinov" in sys.argv:
        oyna(sinov=True)
    else:
        try:
            oyna()
        except Exception:  # noqa
            xato_yoz("ishga tushish")
            raise
