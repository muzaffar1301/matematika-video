# -*- coding: utf-8 -*-
"""«Tinchlan bolajon» — suv labirint (tinchlantiruvchi Shorts). QORALAMA, MatematikaVideo.py ga hali ulanmagan.

Har videoda: shakl (qum soati, olmos, yurak, doira, kubok, to'rtburchak) va labirint tasodifiy.
Suv voronkadan quyiladi; fizika (Fizika.hisobla): qiyalik bo'ylab oqim, polda yupqa qatlam, devorga
yopishib tushish, chuqurga yig'ilish, ko'l bo'lib ko'tarilish va chetidan to'kilish. Pastdagi chiqishga
yetganda quyilish to'xtaydi, oqimlar chiqib ketadi, chuqurlarda suv qoladi. Yuza chayqaladi, sachrashlar bor.
Ovoz: past shildirash + siyrak tomchilar + yumshoq akkordlar (hammasi kodda sintez).

Alohida ishlaydi (faqat Pillow + imageio-ffmpeg):
    python tinchlan_bolajon_qoralama.py chiqish.mp4 [urug'] [uz|en]
"""
import heapq, math, random, struct, subprocess, sys, wave, os
from array import array

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageFilter

K = 1.5                      # mantiqiy 720x1280 -> 1080x1920
W_, H_ = 1080, 1920
FPS = 60
SR = 48000

def k(v):
    return int(round(v * K))

def shrift(olcham, serif=False):
    nomlar = (["DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
               "georgiab.ttf", "C:/Windows/Fonts/georgiab.ttf"] if serif else
              ["DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
               "arialbd.ttf", "C:/Windows/Fonts/arialbd.ttf"])
    for n in nomlar:
        try:
            return ImageFont.truetype(n, olcham)
        except OSError:
            pass
    return ImageFont.load_default()

# ---------------------------------------------------------------- shakllar
def _sh_qum_soati(u, v):  return abs(u) <= 0.30 + 0.70 * abs(2 * v - 1)
def _sh_olmos(u, v):      return abs(u) <= 1.02 - 0.82 * abs(2 * v - 1)
def _sh_doira(u, v):      return u * u + (2 * v - 1) ** 2 <= 1.0
def _sh_tortburchak(u, v): return True
def _sh_kubok(u, v):
    if v < 0.55:  return abs(u) <= 1.0 - 0.55 * (v / 0.55) ** 2
    if v < 0.80:  return abs(u) <= 0.28
    return abs(u) <= 0.30 + 0.70 * (v - 0.80) / 0.20
def _sh_yurak(u, v):
    x, y = u * 1.25, (0.55 - v) * 2.6
    return (x * x + y * y - 1) ** 3 - x * x * y ** 3 <= 0

SHAKLLAR = [
    ("qum soati", _sh_qum_soati), ("olmos", _sh_olmos), ("yurak", _sh_yurak),
    ("doira", _sh_doira), ("kubok", _sh_kubok), ("to'rtburchak", _sh_tortburchak),
]

# suv ranglari: (yuqori, past, oqim)
RANGLAR = [
    ((110, 214, 255), (14, 116, 214), (190, 236, 255)),   # moviy
    ((112, 240, 200), (8, 150, 130), (200, 255, 236)),    # zumrad
    ((196, 160, 255), (110, 60, 220), (232, 214, 255)),   # binafsha
    ((255, 160, 200), (214, 50, 120), (255, 214, 232)),   # pushti
    ((255, 206, 110), (230, 110, 20), (255, 236, 190)),   # oltin
]

# ---------------------------------------------------------------- labirint
def labirint(W, H, shakl, rnd):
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

# ---------------------------------------------------------------- suv simulyatsiyasi
def bloklar(W, H, kataklar, ulanish, kirish, chiqish=None):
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

def toldirish(p, boshlash, toxtash=None):
    """Priority-flood: suv eng past yetib boriladigan joyni oldin to'ldiradi.
    Qaytaradi: [(blok, ota)] ketma-ketlik."""
    h = lambda b: -b[1]
    uyum = [(h(boshlash), h(boshlash), 0, boshlash, None)]
    hol, tartib, n = set(), [], 1
    while uyum:
        kalit, _, _, b, ota = heapq.heappop(uyum)
        if b in hol:
            continue
        hol.add(b)
        tartib.append((b, ota))
        if b == toxtash:
            break
        for nb in ((b[0]+1, b[1]), (b[0]-1, b[1]), (b[0], b[1]+1), (b[0], b[1]-1)):
            if nb in p and nb not in hol:
                kk = max(h(nb), kalit)
                heapq.heappush(uyum, (kk, h(nb), n, nb, b)); n += 1
    return tartib


# ---------------------------------------------------------------- to'lish-to'kilish fizikasi
class Fizika:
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


# ---------------------------------------------------------------- sahna
SUV_YUQORI, SUV_PAST = (98, 200, 244), (24, 128, 206)
SUV_CHETI = (178, 232, 255)

class Sahna:
    def __init__(self, urug, til="uz"):
        rnd = random.Random(urug)
        self.rnd, self.til = rnd, til
        self.shakl_nomi, shakl = rnd.choice(SHAKLLAR)
        self.W, self.H = 15, 23
        self.c, self.w = 42, 12
        self.ox = (720 - self.W * self.c - self.w) / 2
        self.oy = 215
        eng = None
        for _ in range(12):
            kat, ul = labirint(self.W, self.H, shakl, rnd)
            tepa = min(y for (x, y) in kat)
            kir = min([c for c in kat if c[1] == tepa], key=lambda c: abs(c[0] - self.W / 2 + 0.5))
            p = bloklar(self.W, self.H, kat, ul, kir)
            fz = Fizika(p, (2*kir[0]+1, 2*kir[1]), None, self.c, self.w)
            nav, oq, T = fz.hisobla()
            ymax = max(y for (x, y) in kat)
            past = [c for c in kat if (c[0], c[1] + 1) not in kat and c[1] >= ymax - 1]
            ch = max(past, key=lambda c: oq.get(fz.ind[(2*c[0]+1, 2*c[1]+1)], (0,))[0])
            nisbat = oq[fz.ind[(2*ch[0]+1, 2*ch[1]+1)]][0] / T
            if eng is None or nisbat > eng[0]:
                eng = (nisbat, kat, ul, kir, ch)
            if nisbat > 0.8:
                break
        _, self.kat, self.ul, self.kir, self.ch = eng
        self.p = bloklar(self.W, self.H, self.kat, self.ul, self.kir, self.ch)
        self.kir_b = (2*self.kir[0]+1, 2*self.kir[1])
        self.ch_b = (2*self.ch[0]+1, 2*self.ch[1]+2)
        self._simulyatsiya()
        self._tayyorla()

    def _simulyatsiya(self):
        fz = Fizika(self.p, self.kir_b, self.ch_b, self.c, self.w)
        self.fz = fz
        nav, oq, Tch = fz.hisobla(1.0, 0.0)
        TOLISH = 38.0
        Q = Tch / TOLISH                       # hajm/soniya: chiqishga ~38 s da yetsin
        self.T_kirish = 1.0
        for _ in range(3):
            nav, oq, Tch = fz.hisobla(Q, 0.045)
            if abs(Tch - TOLISH) < 1.5:
                break
            Q *= Tch / TOLISH
        self.T_tola = self.T_kirish + Tch      # chiqishga yetdi -> tepadan quyilish to'xtaydi
        self.nav = [(i, self.T_kirish + t, d) for (i, t, d) in nav]
        self.oq = {i: (self.T_kirish + t, ota, mas) for i, (t, ota, mas) in oq.items()}
        self.t_cho = {i: (t, d) for (i, t, d) in self.nav}
        self.maxmas = max(m for (_, _, m) in self.oq.values()) + 1
        self.tau = 0.045
        self.tau_dum = 0.02
        self.T_bosh = self.T_tola + self.oq[fz.chiqish][2] * self.tau_dum + 2.2
        self.T_oxir = self.T_bosh + 3.2
        # har oqim bloki uchun tushish x nuqtasi: yondan kelsa shu devorga yopishib tushadi
        self.sx = {}
        en2 = k(3)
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
    def blok_rect(self, b):
        def o(i, o0):
            return o0 + (i // 2) * self.c + (0 if i % 2 == 0 else self.w), (self.w if i % 2 == 0 else self.c - self.w)
        x0, wx = o(b[0], self.ox)
        y0, wy = o(b[1], self.oy)
        return (k(x0), k(y0), k(x0 + wx), k(y0 + wy))

    def markaz(self, b):
        r = self.blok_rect(b)
        return ((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)

    def _tayyorla(self):
        rnd = self.rnd
        fon = Image.new("RGB", (W_, H_), (17, 19, 23))
        d = ImageDraw.Draw(fon)
        for y in range(0, H_, 4):
            t = abs(y / H_ - 0.45)
            c = int(21 - 10 * t)
            d.rectangle([0, y, W_, y + 3], fill=(c, c + 2, c + 6))
        devor = Image.new("L", (W_, H_), 0)
        dd = ImageDraw.Draw(devor)
        yolak = Image.new("L", (W_, H_), 0)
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
        dy.rectangle((cr[0], cr[3], cr[2] - 1, H_), fill=255)
        self.yolak = yolak
        # devor: kulrang, yuqori-chap yorug', past-o'ng soya (bo'rtma)
        img = fon.copy()
        img.paste((58, 61, 67), (0, 0), devor)
        yor = ImageChops.subtract(devor, ImageChops.offset(devor, k(2), k(2)))
        soy = ImageChops.subtract(devor, ImageChops.offset(devor, -k(2), -k(2)))
        img.paste((82, 86, 94), (0, 0), yor)
        img.paste((38, 40, 45), (0, 0), soy)
        self.fon_labirint = img
        # suv teksturasi: gradient + sekin suzuvchi yaltiroq naqsh
        sv = Image.new("RGB", (W_, H_))
        d2 = ImageDraw.Draw(sv)
        y0, y1 = k(self.oy - 150), k(self.oy + self.H * self.c)
        for y in range(H_):
            t = min(1, max(0, (y - y0) / max(1, (y1 - y0))))
            d2.line([(0, y), (W_, y)], fill=tuple(int(SUV_YUQORI[i] + (SUV_PAST[i] - SUV_YUQORI[i]) * t) for i in range(3)))
        self.suv = sv
        T = 160
        px = []
        for y in range(T):
            for x in range(T):
                a = 2 * math.pi * x / T; b = 2 * math.pi * y / T
                v = (math.sin(2 * a + 1.3 * math.sin(b)) + math.sin(3 * b + 1.1 * math.sin(2 * a)) + 0.6 * math.sin(a + 2 * b))
                px.append(int(min(255, max(0.0, v - 1.0) * 16)))
        pl = Image.new("L", (T, T)); pl.putdata(px)
        pl = pl.resize((k(T), k(T)), Image.BICUBIC).filter(ImageFilter.GaussianBlur(3))
        P = pl.size[0]
        katta = Image.new("L", (W_ + P, H_ + P))
        for yy in range(0, H_ + P, P):
            for xx in range(0, W_ + P, P):
                katta.paste(pl, (xx, yy))
        self.tolqin, self.tolqin_P = katta.convert("RGB"), P
        kx = self.markaz(self.kir_b)[0]
        self.voronka = [(k(360) - k(230), k(-6)), (k(360) + k(230), k(-6)), (kx, k(self.oy) - k(34))]
        self.vtip = self.voronka[2]
        self.rect_l = [self.blok_rect(b) for b in self.fz.bl]

    def suv_kadr(self, t):
        P = self.tolqin_P
        ox, oy = int(t * k(11)) % P, int(t * k(7)) % P
        return ImageChops.add(self.suv, self.tolqin.crop((ox, oy, ox + W_, oy + H_)))

    # ------------- kadrlar
    def kadrlar(self):
        fz = self.fz
        n = fz.n
        n_kadr = int(self.T_oxir * FPS)
        sarlavha = shrift(k(48), serif=True)
        kichik = shrift(k(28))
        belgi = shrift(k(22))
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
        for fi in range(n_kadr):
            t = fi / FPS
            rr = random.Random(fi)
            M = Image.new("L", (W_ // H2, H_ // H2), 0)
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
                        amp = k(1.0) + k(2.6) * faol
                        nuq = []
                        for kq in range(6):
                            x = x0 + bw * kq / 5
                            nuq.append((x / H2, (top + amp * math.sin(x / k(11) + t * 4.2) + amp * 0.5 * math.sin(x / k(5) - t * 6.1)) / H2))
                        d.polygon(nuq + [(x1 / H2, (y1 + 2) / H2), (x0 / H2, (y1 + 2) / H2)], fill=255)
                    else:
                        d.rectangle((x0 / H2, (y0 - 2) / H2, x1 / H2, (y1 + 2) / H2), fill=255)
                # --- oqim / yupqa qatlam
                o = self.oq.get(i)
                if o is None or f >= 0.999:
                    continue
                ta, ota, mas = o
                if t < ta:
                    continue
                dum = self.T_tola + mas * self.tau_dum   # quyilish to'xtagach oqim dumi
                if t > dum + tau:
                    continue
                g = min(1.0, (t - ta) / tau)
                gd = max(0.0, min(1.0, (t - dum) / tau))   # dum o'tib bo'lgan ulush
                pj = fz.past[i]
                tushadi = (i == ich) or (pj >= 0 and C[pj] < 0.97)
                ob = fz.bl[ota] if ota >= 0 else None
                b = fz.bl[i]
                if tushadi:
                    en = k(4.5) + k(1.0) * math.sin(t * 11 + i)
                    cx = self.sx[i] + k(0.8) * math.sin(t * 7 + i * 0.7)
                    yon = ob is not None and ob[1] == b[1]
                    ys = (y1 - k(6)) if yon else y0         # yondan kelsa: pol sathidan oshib tushadi
                    ya = ys + gd * (y1 - ys)
                    yb = ys + g * (y1 - ys)
                    if yon:
                        # pol bo'ylab devorgacha sirpanib keladi
                        xe = x1 if ob[0] > b[0] else x0
                        xa_, xb_ = sorted((xe, cx))
                        if gd < 1:
                            d.rectangle((xa_ / H2, (y1 - k(6)) / H2, xb_ / H2, (y1 + 2) / H2), fill=255)
                    if yb > ya:
                        d.rectangle(((cx - en / 2) / H2, ya / H2, (cx + en / 2) / H2, (yb + 2) / H2), fill=255)
                    if g >= 1 and pj >= 0 and gd == 0:
                        pr = self.rect_l[pj]
                        if C[pj] > 0.05:
                            sy = pr[3] - C[pj] * (pr[3] - pr[1])
                        elif fz.past[pj] < 0:
                            sy = pr[3]
                        else:
                            sy = None
                        if sy is not None:
                            for _ in range(3):
                                tomchilar.append((cx + rr.uniform(-k(10), k(10)), sy - rr.uniform(k(1), k(10)), rr.uniform(k(1.4), k(2.6))))
                else:
                    qal = k(5.5) + k(1.3) * math.sin(t * 6 + x0 / k(9))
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
            ytop = vt[0][1] + (vt[2][1] - vt[0][1]) * (1 - sath) + k(10)
            fr = (ytop - vt[0][1]) / (vt[2][1] - vt[0][1])
            xl = vt[0][0] + (vt[2][0] - vt[0][0]) * fr
            xr = vt[1][0] + (vt[2][0] - vt[1][0]) * fr
            jon = 1.0 if t < self.T_tola else max(0.25, 1 - (t - self.T_tola) / 3)
            sirt = [(xl + (xr - xl) * q / 24, ytop + jon * (k(3) * math.sin(q * 0.9 + t * 2.6) + k(1.5) * math.sin(q * 2.3 - t * 3.9))) for q in range(25)]
            # --- chiqishdan oqim (ekran pastigacha)
            if t >= self.T_tola:
                ya = ch_r[1] + max(0.0, (t - dum_ch)) / 0.6 * (H_ - ch_r[1])
                yb = ch_r[1] + min(1.0, (t - self.T_tola) / 0.6) * (H_ - ch_r[1])
                if yb > ya:
                    en = k(6) + k(1.2) * math.sin(t * 12)
                    cx = (ch_r[0] + ch_r[2]) / 2 + k(1) * math.sin(t * 9)
                    d.rectangle(((cx - en / 2) / H2, ya / H2, (cx + en / 2) / H2, yb / H2), fill=255)
            # --- organik shakl
            M = M.filter(ImageFilter.GaussianBlur(1.5)).point(lambda v: 255 if v > 110 else (0 if v < 70 else (v - 70) * 6))
            M = M.resize((W_, H_), Image.BILINEAR)
            dM = ImageDraw.Draw(M)
            for (x, y, r) in tomchilar:
                dM.ellipse((x - r, y - r, x + r, y + r), fill=255)
            M = ImageChops.multiply(M, self.yolak)
            dM = ImageDraw.Draw(M)
            dM.polygon(sirt + [vt[2]], fill=255)
            if t >= self.T_kirish:
                yb_ = self.vtip[1] - k(6)
                yo = kir_r[1] + k(3)
                if t > self.T_tola:
                    yb_ = yb_ + (yo - yb_) * min(1.0, (t - self.T_tola) / 0.3)
                elif t < self.T_kirish + 0.25:
                    yo = yb_ + (yo - yb_) * (t - self.T_kirish) / 0.25
                if yo > yb_:
                    en = k(5) + k(1) * math.sin(t * 13)
                    cx = self.vtip[0]
                    dM.rectangle((cx - en / 2, yb_, cx + en / 2, yo), fill=255)
            img = self.fon_labirint.copy()
            img.paste(self.suv_kadr(t), (0, 0), M)
            chet = ImageChops.subtract(M, ImageChops.offset(M, 0, k(3)))
            img.paste(SUV_CHETI, (0, 0), chet.point(lambda v: v * 2 // 3))
            di = ImageDraw.Draw(img)
            di.line([vt[0], vt[2], vt[1]], fill=(96, 102, 112), width=k(3))
            di.text((W_ // 2, H_ - k(60)), "Tinchlan bolajon", font=belgi, fill=(100, 106, 118), anchor="mm")
            if t > self.T_bosh:
                a = min(1.0, (t - self.T_bosh) / 0.7)
                if t > self.T_oxir - 0.5:
                    a = max(0.0, (self.T_oxir - t) / 0.5)
                qat = Image.new("RGBA", (W_, H_), (8, 9, 11, int(160 * a)))
                dq = ImageDraw.Draw(qat)
                matn = "Tinchlandingmi?" if self.til == "uz" else "Do you feel calmer?"
                ost = "Yana bir bor tomosha qil" if self.til == "uz" else "Watch it once more"
                dq.text((W_ // 2, k(600)), matn, font=sarlavha, fill=(255, 255, 255, int(255 * a)), anchor="mm")
                dq.text((W_ // 2, k(665)), ost, font=kichik, fill=SUV_CHETI + (int(220 * a),), anchor="mm")
                img = Image.alpha_composite(img.convert("RGBA"), qat).convert("RGB")
            yield img

    # ------------- ovoz: tinch, past
    def ovoz(self, yol):
        rnd = random.Random(self.rnd.random())
        n = int(self.T_oxir * SR)
        s = [0.0] * n
        AKK = [[261.6, 329.6, 392.0, 493.9], [220.0, 261.6, 329.6, 392.0],
               [174.6, 220.0, 261.6, 329.6], [196.0, 246.9, 293.7, 392.0]]
        uz = 6.0
        for ai in range(int(self.T_oxir / uz) + 1):
            akk = AKK[ai % 4]
            t0 = int(ai * uz * SR)
            L = int((uz + 1.5) * SR)
            for fi, fq in enumerate(akk + [akk[0] / 2]):
                amp = 0.05 if fi < 4 else 0.06
                w = 2 * math.pi * fq / SR
                for i in range(L):
                    j = t0 + i
                    if j >= n: break
                    tt = i / SR
                    env = min(1.0, tt / 2.0) * min(1.0, max(0.0, (uz + 1.5 - tt) / 2.0))
                    s[j] += amp * env * math.sin(w * i)
        # yumshoq shildirash (juda past), faqat suv quyilayotganda / chiqayotganda
        ich = self.fz.chiqish
        dum_ch = self.T_tola + self.oq[ich][2] * self.tau_dum
        a1 = a2 = 0.0
        g = 0.0
        for i in range(n):
            t = i / SR
            if i % 64 == 0:
                maq = 0.0
                if self.T_kirish < t < self.T_tola + 0.3: maq = 1.0
                if self.T_tola < t < dum_ch + 0.6: maq = max(maq, 0.8)
                g += 0.02 * (maq * 0.016 - g)
            x = rnd.uniform(-1, 1)
            a1 += 0.08 * (x - a1)
            a2 += 0.02 * (a1 - a2)
            s[i] += g * (a1 - a2) * 4 * (1 + 0.4 * math.sin(t * 1.7))
        # siyrak, yumshoq tomchi ovozlari
        t = 1.4
        while t < self.T_bosh:
            t += rnd.uniform(0.5, 1.4)
            f0 = rnd.uniform(500, 880)
            L = int(0.12 * SR); j0 = int(t * SR); amp = rnd.uniform(0.022, 0.045)
            ph = 0.0
            for i in range(L):
                j = j0 + i
                if j >= n: break
                x = i / L
                ph += 2 * math.pi * f0 * (1 + 0.5 * x) / SR
                s[j] += amp * math.sin(ph) * math.exp(-x * 5) * min(1, i / 200)
        for i in range(n):
            t = i / SR
            if t < 0.5: s[i] *= t / 0.5
            if t > self.T_oxir - 1.5: s[i] *= max(0.0, (self.T_oxir - t) / 1.5)
        eng = max(1e-6, max(abs(v) for v in s))
        kuch = 0.5 / eng
        with wave.open(yol, "wb") as wv:
            wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(SR)
            wv.writeframes(b"".join(struct.pack("<h", int(v * kuch * 32000)) for v in s))
def ffmpeg_yol():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"

def video_yarat(chiqish, urug=None, til="uz"):
    if urug is None:
        urug = random.randrange(10**9)
    s = Sahna(urug, til)
    wav = chiqish + ".wav"
    s.ovoz(wav)
    pr = subprocess.Popen([ffmpeg_yol(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W_}x{H_}", "-r", str(FPS), "-i", "-", "-i", wav,
                           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", chiqish],
                          stdin=subprocess.PIPE)
    for img in s.kadrlar():
        pr.stdin.write(img.tobytes())
    pr.stdin.close(); pr.wait()
    os.remove(wav)
    return s

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "suv_labirint.mp4"
    urug = int(sys.argv[2]) if len(sys.argv) > 2 else None
    til = sys.argv[3] if len(sys.argv) > 3 else "uz"
    import time
    t0 = time.time()
    if len(sys.argv) > 4 and sys.argv[4] == "sim":
        s = Sahna(urug, til)
        print("sim", round(time.time() - t0, 1), "s; tola", round(s.T_tola, 1), "bosh", round(s.T_bosh, 1),
              "shakl", s.shakl_nomi)
        sys.exit()
    s = video_yarat(out, urug, til)
    print("shakl:", s.shakl_nomi, "urug':", urug, "uzunlik:", round(s.T_oxir, 1), "s", round(time.time() - t0), "s")
