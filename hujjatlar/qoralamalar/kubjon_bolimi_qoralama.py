# =================================================================== SHAKLJON (3D)
# «Qaysi shakl sig'adi?»: tosh plitkalar ustida teshik va bir nechta 3D shakl. Bola o'ylaydi, keyin to'g'ri shakl
# sakrab-aylanib teshikka "chiq" etib tushadi. 3D chizgich shu yerda (Pillow): kamera, yorug'lik, soya, tuman.
# Har video boshqacha: kamera burchagi, zamin, ranglar, shakllar, savollar soni, kuy, diktor gaplari tasodifiy.

STIL = {
    "uz": dict(nom="KUBJON", savol="Qaysi teshikka tushadi?", barakalla=["Barakalla!", "Zo'r!", "Ofarin!", "Qoyil!",
                                                                          "A'lo!", "Ajoyib!"],
               sigmadi="Sig'madi!", oxiri="Barakalla!", oxiri2="Hamma shakllarni topding!",
               obuna="Obuna bo'l: {u}", shior="Qaysi shakl sig'adi?", izohga="Nechtasini topding? Izohda yoz!"),
    "en": dict(nom="CUBE DROP", savol="Which hole will it drop in?", barakalla=["Great job!", "Well done!", "Awesome!", "Super!",
                                                                       "Excellent!", "Amazing!"],
               sigmadi="Doesn't fit!", oxiri="Well done!", oxiri2="You found every shape!",
               obuna="Subscribe: {u}", shior="Which shape fits?", izohga="How many did you get? Tell us!"),
}
# shakl: (uz nomi, en nomi, burchaklar soni yoki None, uz bilim, en bilim)
SHAKLLAR = {
    "kvadrat": ("Kvadrat", "Square", 4, "Kvadratning 4 ta teng tomoni bor.", "A square has 4 equal sides."),
    "uchburchak": ("Uchburchak", "Triangle", 3, "Uchburchakning 3 ta burchagi bor.", "A triangle has 3 corners."),
    "doira": ("Doira", "Circle", 0, "Doiraning burchagi yo'q, u yumaloq.", "A circle has no corners. It is round."),
    "yulduz": ("Yulduz", "Star", 5, "Bu yulduzning 5 ta uchi bor.", "This star has 5 points."),
    "oltiburchak": ("Oltiburchak", "Hexagon", 6, "Oltiburchakning 6 ta burchagi bor. Ari uyasi shunday!",
                    "A hexagon has 6 corners, like a honeycomb!"),
    "yurak": ("Yurak", "Heart", None, "Yurak — mehr belgisi.", "A heart is a sign of love."),
    "plus": ("Plus", "Plus", 12, "Plus belgisi — qo'shish belgisi.", "The plus sign means add."),
    "tortburchak": ("To'rtburchak", "Rectangle", 4, "To'rtburchakning 2 ta uzun, 2 ta qisqa tomoni bor.",
                    "A rectangle has 2 long and 2 short sides."),
    "romb": ("Romb", "Rhombus", 4, "Romb — qiyshaygan kvadratga o'xshaydi.", "A rhombus looks like a tilted square."),
    "beshburchak": ("Beshburchak", "Pentagon", 5, "Beshburchakning 5 ta burchagi bor.", "A pentagon has 5 corners."),
    "oy": ("Yarim oy", "Crescent", None, "Yarim oy osmonda tunda ko'rinadi.", "You can see a crescent moon at night."),
    "tomchi": ("Tomchi", "Drop", None, "Tomchi — suv tomchisi shakli.", "This is the shape of a water drop."),
}
# o'xshash shakllar — qiyin savollarda birga chiqadi
_SH_OXSHASH = [("kvadrat", "romb", "tortburchak"), ("doira", "oltiburchak", "beshburchak"),
               ("yulduz", "plus", "beshburchak"), ("uchburchak", "tomchi", "romb"), ("yurak", "doira", "oy"),
               ("oy", "doira", "tomchi")]
_SH_RANGLAR = [(239, 68, 68), (249, 115, 22), (234, 179, 8), (34, 197, 94), (6, 182, 212), (59, 130, 246),
               (139, 92, 246), (236, 72, 153), (20, 184, 166), (244, 63, 94)]
# zamin: (nomi, plitka, oraliq, osmon tepa, osmon past (tuman), teshik nuri, donadorlik)
SHAKL_ZAMINLARI = {
    "tosh": ("Tosh plitka", (150, 132, 150), (40, 30, 45), (126, 104, 140), (196, 178, 200), (40, 120, 255), 1.0),
    "qum": ("Qumtosh", (214, 178, 128), (88, 60, 36), (250, 170, 95), (255, 222, 180), (255, 140, 30), .8),
    "muz": ("Muz", (200, 222, 240), (70, 100, 140), (96, 150, 220), (220, 236, 252), (0, 200, 255), .45),
    "yashil": ("Yashil bog'", (122, 168, 98), (34, 62, 30), (110, 190, 240), (214, 240, 220), (255, 220, 40), .7),
    "tun": ("Tungi plitka", (78, 84, 120), (14, 14, 30), (18, 20, 52), (70, 70, 120), (170, 90, 255), .9),
    "marmar": ("Oq marmar", (226, 222, 230), (110, 100, 120), (240, 150, 190), (252, 228, 238), (255, 60, 150), .35),
}
_SH_H = 0.8            # shakl balandligi
_SH_KUB = 1.3          # kubik qirrasi
_SH_PLITKA = 2.6       # plitka o'lchami (2 ta kubik)


def _sh_kontur(tur):
    """Shaklning ostki izi (x, z), soat strelkasiga teskari, markazi (0, 0)."""
    def doira_(r, n, b=0.0):
        return [(r * math.cos(b + 2 * math.pi * k / n), r * math.sin(b + 2 * math.pi * k / n)) for k in range(n)]
    if tur == "kub":
        a = _SH_KUB / 2
        return [(-a, -a), (a, -a), (a, a), (-a, a)]
    if tur == "kvadrat":
        return [(-.66, -.66), (.66, -.66), (.66, .66), (-.66, .66)]
    if tur == "tortburchak":
        return [(-.9, -.45), (.9, -.45), (.9, .45), (-.9, .45)]
    if tur == "romb":
        return [(0, -.95), (.62, 0), (0, .95), (-.62, 0)]
    if tur == "uchburchak":
        return doira_(.98, 3, math.pi / 2)
    if tur == "doira":
        return doira_(.74, 36)
    if tur == "oltiburchak":
        return doira_(.8, 6)
    if tur == "beshburchak":
        return doira_(.84, 5, math.pi / 2)
    if tur == "yulduz":
        return [((.98 if k % 2 == 0 else .42) * math.cos(math.pi / 2 + k * math.pi / 5),
                 (.98 if k % 2 == 0 else .42) * math.sin(math.pi / 2 + k * math.pi / 5)) for k in range(10)]
    if tur == "plus":
        a, b = .28, .88
        return [(a, -b), (a, -a), (b, -a), (b, a), (a, a), (a, b), (-a, b), (-a, a), (-b, a), (-b, -a), (-a, -a),
                (-a, -b)]
    if tur == "yurak":
        n = 40
        p = []
        for k in range(n):
            t = 2 * math.pi * k / n
            x = 16 * math.sin(t) ** 3
            y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
            p.append((x * .055, (y + 2.5) * .055))
        return p[::-1]
    if tur == "oy":
        p = []
        for k in range(25):              # tashqi yoy
            a = math.pi * .2 + k * math.pi * 1.6 / 24
            p.append((.85 * math.cos(a), .85 * math.sin(a)))
        for k in range(25):              # ichki yoy (teskari)
            a = math.pi * 1.62 - k * math.pi * 1.24 / 24
            p.append((.32 + .62 * math.cos(a), .62 * math.sin(a)))
        return [(x - .05, y) for x, y in p]
    if tur == "tomchi":
        p = []
        for k in range(32):
            t = 2 * math.pi * k / 32
            r = .62
            x, y = r * math.cos(t), r * math.sin(t) - .18
            if y > -.18:                 # tepasi uchli
                kk = (y + .18) / r
                x *= (1 - kk) ** .9 * (1 + .15 * kk)
                y = -.18 + (y + .18) * 1.75
            p.append((x, y))
        return p
    return [(-.66, -.66), (.66, -.66), (.66, .66), (-.66, .66)]


def _sh_maydon(p):
    return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p))) / 2


# --- vektorlar
def _v_ayir(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_nuqta(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _v_kop(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _v_norm(a):
    l_ = math.sqrt(_v_nuqta(a, a)) or 1.0
    return (a[0] / l_, a[1] / l_, a[2] / l_)


def _v_aylan(p, oq, b):
    """p ni birlik oq atrofida b radianga aylantirish (Rodrig)."""
    c, s = math.cos(b), math.sin(b)
    kx = _v_kop(oq, p)
    d = _v_nuqta(oq, p) * (1 - c)
    return (p[0] * c + kx[0] * s + oq[0] * d, p[1] * c + kx[1] * s + oq[1] * d, p[2] * c + kx[2] * s + oq[2] * d)


class _ShKamera:
    def __init__(self, joy, nishon, f, W, H, cy=.5):
        self.c = joy
        self.fw = _v_norm(_v_ayir(nishon, joy))
        self.ong = _v_norm(_v_kop((0, 1, 0), self.fw))
        self.tepa = _v_kop(self.fw, self.ong)
        self.f, self.W, self.H, self.cy = f, W, H, cy

    def p(self, q):
        d = _v_ayir(q, self.c)
        zz = max(.05, _v_nuqta(d, self.fw))
        return (self.W / 2 + self.f * _v_nuqta(d, self.ong) / zz, self.H * self.cy - self.f * _v_nuqta(d, self.tepa) / zz)

    def chuqurlik(self, q):
        return _v_nuqta(_v_ayir(q, self.c), self.fw)


_SH_NUR = _v_norm((-.55, 1.0, -.5))       # yorug'lik qayerdan tushadi


def _sh_rang(asos, n, kam, q, yaltiroq=.35, amb=.5):
    """Yuz rangi: diffuz + yaltirash (Blinn)."""
    d = max(0.0, _v_nuqta(n, _SH_NUR))
    v = _v_norm(_v_ayir(kam.c, q))
    h_ = _v_norm((_SH_NUR[0] + v[0], _SH_NUR[1] + v[1], _SH_NUR[2] + v[2]))
    sp = yaltiroq * max(0.0, _v_nuqta(n, h_)) ** 24 * 255
    k = amb + (1 - amb) * 1.05 * d
    return tuple(int(max(0, min(255, c * k + sp))) for c in asos)


def _sh_aralash(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _sh_kesish(pol, yuqori=True):
    """3D ko'pburchakni y=0 tekisligi bilan kesish (Sutherland-Hodgman)."""
    chiq = []
    n = len(pol)
    for i in range(n):
        a, b = pol[i], pol[(i + 1) % n]
        ai = a[1] >= -1e-6 if yuqori else a[1] <= 1e-6
        bi = b[1] >= -1e-6 if yuqori else b[1] <= 1e-6
        if ai:
            chiq.append(a)
        if ai != bi:
            t = a[1] / (a[1] - b[1])
            chiq.append((a[0] + (b[0] - a[0]) * t, 0.0, a[2] + (b[2] - a[2]) * t))
    return chiq if len(chiq) >= 3 else None


_SH_KONTUR_KESH = {}


def _sh_bal(tur):
    return _SH_KUB if tur == "kub" else _SH_H


def _sh_jism(tur):
    """Prizma: [(lokal nuqtalar, lokal normal, tur)], markazi (0,0,0)."""
    if tur in _SH_KONTUR_KESH:
        return _SH_KONTUR_KESH[tur]
    h = _sh_bal(tur)
    k = _sh_kontur(tur)
    if _sh_maydon(k) < 0:
        k = k[::-1]
    yuz = []
    yuz.append(([(x, h / 2, zz) for x, zz in k][::-1], (0, 1, 0), "tepa"))
    yuz.append(([(x, -h / 2, zz) for x, zz in k], (0, -1, 0), "ost"))
    n = len(k)
    for i in range(n):
        (x0, z0), (x1, z1) = k[i], k[(i + 1) % n]
        nx, nz = z1 - z0, -(x1 - x0)          # CCW (x,z) uchun tashqi normal
        l_ = math.hypot(nx, nz) or 1
        yuz.append(([(x0, -h / 2, z0), (x1, -h / 2, z1), (x1, h / 2, z1), (x0, h / 2, z0)],
                    (nx / l_, 0, nz / l_), "yon"))
    _SH_KONTUR_KESH[tur] = (k, yuz)
    return k, yuz


# --- 3x3 burilish matritsalari
_M_BIR = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _m_oq(oq, b):
    """Birlik oq atrofida b radian burilish matritsasi."""
    x, y, zz = oq
    c, s = math.cos(b), math.sin(b)
    t = 1 - c
    return ((t * x * x + c, t * x * y - s * zz, t * x * zz + s * y),
            (t * x * y + s * zz, t * y * y + c, t * y * zz - s * x),
            (t * x * zz - s * y, t * y * zz + s * x, t * zz * zz + c))


def _m_kop(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _m_v(m, p):
    return (m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2],
            m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2],
            m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2])


def _sh_mat(ob):
    if "mat" in ob:
        return ob["mat"]
    m = _m_oq((0, 1, 0), -ob.get("yaw", 0.0))
    if ob.get("flip"):
        m = _m_kop(_m_oq(ob.get("oq", (1, 0, 0)), ob["flip"]), m)
    return m


def _sh_perspektiv(dst, src):
    """Image.transform(PERSPECTIVE) koeffitsiyentlari: dst (ekran) nuqtalari -> src (tekstura) nuqtalari."""
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); B.append(v)
    n = 8
    for c in range(n):                       # Gauss usuli
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[p], B[c], B[p] = A[p], A[c], B[p], B[c]
        if abs(A[c][c]) < 1e-12:
            return None
        for r in range(n):
            if r != c:
                k = A[r][c] / A[c][c]
                if k:
                    A[r] = [A[r][j] - k * A[c][j] for j in range(n)]
                    B[r] -= k * B[c]
    return [B[i] / A[i][i] for i in range(n)]


def _sh_yuzlar(ob, kam):
    """Obyekt yuzlarini dunyoga o'tkazadi: [(3d nuqtalar, rang, chuqurlik, tur, tekstura burchaklari)]."""
    _k, yuz = _sh_jism(ob["tur"])
    m = _sh_mat(ob)
    pos = ob["pos"]
    chiq = []
    for pts, n, t_ in yuz:
        w = [_m_v(m, q) for q in pts]
        nn = _m_v(m, n)
        w = [(q[0] + pos[0], q[1] + pos[1], q[2] + pos[2]) for q in w]
        mm = (sum(q[0] for q in w) / len(w), sum(q[1] for q in w) / len(w), sum(q[2] for q in w) / len(w))
        if _v_nuqta(nn, _v_ayir(kam.c, mm)) <= 0:
            continue
        rang = _sh_rang(ob["rang"], nn, kam, mm, .45 if t_ == "tepa" else .3, .42)
        tb = None
        if ob.get("tekstura") is not None and len(w) == 4:
            tb = (w[0], w[1], w[2], w[3]) if t_ == "tepa" else (w[3], w[2], w[1], w[0])
        chiq.append((w, rang, kam.chuqurlik(mm), t_, tb))
    chiq.sort(key=lambda x: -x[2])
    return chiq


# ------------------------------------------------------------------ zamin (har savolda bir marta chiziladi)
_SH_DON_KESH = {}


def _sh_don(W, H, kuch):
    kal = (W, H, round(kuch, 2))
    if kal not in _SH_DON_KESH:
        if len(_SH_DON_KESH) > 3:
            _SH_DON_KESH.clear()
        sh = Image.effect_noise((W // 2, H // 2), 60).resize((W, H), Image.BICUBIC)
        mayda = Image.effect_noise((W, H), 90)
        a = sh.point(lambda v: int(255 - kuch * max(0, 150 - v) * .35))
        b = mayda.point(lambda v: 255 if v < 215 else int(255 - kuch * 70) if v < 240 else int(255 - kuch * 120))
        c = mayda.point(lambda v: 255 if v > 30 else int(255 - kuch * 40))
        _SH_DON_KESH[kal] = ImageChops.multiply(ImageChops.multiply(a, b), c).convert("RGB")
    return _SH_DON_KESH[kal]


def _sh_yozuv_rasm(s, px, fon=None, chegara=(30, 27, 75), rang=(255, 255, 255), doira=False):
    """Kvadrat tekstura: matn (kubik yuzi yoki yerga chizilgan raqam uchun)."""
    im = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if fon is not None:
        if doira:
            d.ellipse([px * .04, px * .04, px * .96, px * .96], fill=fon + (255,), outline=(255, 255, 255, 255),
                      width=max(2, px // 22))
        else:
            d.rounded_rectangle([px * .07, px * .07, px * .93, px * .93], radius=px * .12,
                                outline=(255, 255, 255, 120), width=max(2, px // 40))
    ol = int(px * (.62 if len(s) <= 2 else .46 if len(s) <= 3 else .36 if len(s) <= 5 else .28))
    while ol > 10 and d.textlength(s, font=shrift(ol)) > px * .84:
        ol -= 2
    d.text((px / 2, px / 2), s, font=shrift(ol), fill=rang, anchor="mm", stroke_width=max(2, ol // 10),
           stroke_fill=chegara)
    return im


def _sh_yerga_yoz(qatlam, kam2, cx, cz, r, tekstura):
    """Teksturani yerga (y=0) yotqizib chizadi (perspektiva bilan)."""
    burchak = [(cx - r, 0, cz + r), (cx + r, 0, cz + r), (cx + r, 0, cz - r), (cx - r, 0, cz - r)]
    xy = [kam2.p(q) for q in burchak]
    x0, y0 = int(min(p[0] for p in xy)) - 2, int(min(p[1] for p in xy)) - 2
    x1, y1 = int(max(p[0] for p in xy)) + 3, int(max(p[1] for p in xy)) + 3
    w, h = tekstura.size
    k = _sh_perspektiv([(x - x0, y - y0) for x, y in xy], [(0, 0), (w, 0), (w, h), (0, h)])
    if k is None or x1 <= x0 or y1 <= y0:
        return
    t = tekstura.transform((x1 - x0, y1 - y0), Image.PERSPECTIVE, k, Image.BICUBIC)
    qatlam.paste(t, (x0, y0), t)


def _sh_sahna(savol, zamin, kam_t):
    """Savol sahnasi: kamera, zamin rasmi (plitkalar, teshiklar, raqamlar), teshik og'zi niqoblari."""
    W, H = R.W, R.H
    zm = SHAKL_ZAMINLARI[zamin]
    hz = savol["teshik_z"]
    bal, uz_, yon, f_k = kam_t           # kamera — har videoda biroz boshqa burchak
    joy = (yon, bal, hz - uz_)
    nishon = (yon * .3, 0.0, hz + savol.get("nishon", 1.2))
    f = W * .92 * f_k
    cy = savol.get("cy", .56)
    kam = _ShKamera(joy, nishon, f, W, H, cy)
    # muhim joylar (raqamlar, teshiklar) kadrdan chiqib ketmasin
    for _ in range(30):
        xs_ = [kam.p(q)[0] for q in savol.get("korinsin", [])]
        if not xs_ or (min(xs_) >= W * .03 and max(xs_) <= W * .97):
            break
        f *= .96
        kam = _ShKamera(joy, nishon, f, W, H, cy)
    S = 2                                   # 2x chizib kichraytiramiz (silliq qirralar)
    kam2 = _ShKamera(joy, nishon, f * S, W * S, H * S, cy)
    osmon = Image.new("RGB", (1, 256))
    for y in range(256):
        osmon.putpixel((0, y), _sh_aralash(zm[3], zm[4], (y / 255) ** .8))
    img = osmon.resize((W * S, H * S), Image.BILINEAR)
    plit = Image.new("RGB", (W * S, H * S), zm[2])
    niq = Image.new("L", (W * S, H * S), 0)
    dp, dn = ImageDraw.Draw(plit), ImageDraw.Draw(niq)
    P = _SH_PLITKA
    rnd = random.Random(savol["urug"])
    pl = [(i * P, hz + j * P) for j in range(-2, 20) for i in range(-9, 10)]
    pl.sort(key=lambda q: -kam.chuqurlik((q[0], 0, q[1])))
    g, b, hh = .05, .13, .5             # oraliq, qiya qirra, plitka qalinligi
    tuman = zm[4]
    # ufqdan pasti — plitkalar orasidagi chuqur tub (osmon ko'rinib qolmasin)
    ufq = kam2.p((kam.c[0] + kam.fw[0] * 400, 0, kam.c[2] + kam.fw[2] * 400))[1]
    dp.rectangle([0, ufq, W * S, H * S], fill=_sh_aralash(zm[2], tuman, .85))
    dn.rectangle([0, ufq, W * S, H * S], fill=255)
    for cx, cz in pl:
        d_ = kam.chuqurlik((cx, 0, cz))
        if d_ < .2:
            continue
        tum = min(1.0, max(0.0, (d_ - 10) / 26)) ** 1.1
        k_ = rnd.uniform(.9, 1.07)
        asos = tuple(int(max(0, min(255, c * k_))) for c in zm[1])
        x0, x1, z0, z1 = cx - P / 2 + g, cx + P / 2 - g, cz - P / 2 + g, cz + P / 2 - g
        tx0, tx1, tz0, tz1 = x0 + b, x1 - b, z0 + b, z1 - b
        T = [(tx0, 0, tz0), (tx1, 0, tz0), (tx1, 0, tz1), (tx0, 0, tz1)]
        B = [(x0, -b * .7, z0), (x1, -b * .7, z0), (x1, -b * .7, z1), (x0, -b * .7, z1)]
        Q = [(x0, -hh, z0), (x1, -hh, z0), (x1, -hh, z1), (x0, -hh, z1)]
        yuzlar = []
        for a_, c_, n in ((0, 1, (0, 0, -1)), (1, 2, (1, 0, 0)), (2, 3, (0, 0, 1)), (3, 0, (-1, 0, 0))):
            yuzlar.append(([B[a_], B[c_], Q[c_], Q[a_]], n))
        yuzlar.append(([T[0], T[1], B[1], B[0]], _v_norm((0, 1, -1))))
        yuzlar.append(([T[1], T[2], B[2], B[1]], _v_norm((1, 1, 0))))
        yuzlar.append(([T[2], T[3], B[3], B[2]], _v_norm((0, 1, 1))))
        yuzlar.append(([T[3], T[0], B[0], B[3]], _v_norm((-1, 1, 0))))
        yuzlar.append((T, (0, 1, 0)))
        for pts, n in yuzlar:
            m = tuple(sum(q[k] for q in pts) / len(pts) for k in range(3))
            if _v_nuqta(n, _v_ayir(kam.c, m)) <= 0:
                continue
            r_ = _sh_aralash(_sh_rang(asos, n, kam, m, .12, .55), tuman, tum)
            xy = [kam2.p(q) for q in pts]
            dp.polygon(xy, fill=r_)
            dn.polygon(xy, fill=255)
    # yerga bo'yalgan raqamlar (teshiklar oldida)
    for x_, z_, s_, rang_ in savol.get("yozuvlar", []):
        _sh_yerga_yoz(plit, kam2, x_, z_, .82, _sh_yozuv_rasm(s_, 360, rang_, doira=True))
    plit = ImageChops.multiply(plit, _sh_don(W * S, H * S, zm[6]))
    img.paste(plit, (0, 0), niq)
    ogizlar = []
    for th in savol["teshiklar"]:
        ogizlar.append(_sh_teshik_chiz(img, th, kam2, zm))
    img = img.resize((W, H), Image.LANCZOS)
    ogizlar = [o.resize((W, H), Image.LANCZOS) for o in ogizlar]
    ogiz = ogizlar[0]
    for o in ogizlar[1:]:
        ogiz = ImageChops.lighter(ogiz, o)
    return dict(kam=kam, fon=img, ogiz=ogiz, ogizlar=ogizlar, zm=zm, savol=savol)


def _sh_teshik_nuqtalar(th, kengay=1.04):
    hx, hz, yaw, tur = th
    k, _ = _sh_jism(tur)
    cy_, sy_ = math.cos(yaw), math.sin(yaw)
    return [(hx + (x * cy_ - zz * sy_) * kengay, 0.0, hz + (x * sy_ + zz * cy_) * kengay) for x, zz in k]


def _sh_teshik_chiz(img, th, kam2, zm):
    """Teshik ichi (devorlar + nurli tub) — img ga chizadi, og'iz niqobini qaytaradi."""
    W2, H2 = img.size
    ust = _sh_teshik_nuqtalar(th)
    chuq = _sh_bal(th[3]) + .05
    ost = [(x, -chuq, zz) for x, _y, zz in ust]
    nur = zm[5]
    ogiz = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(ogiz).polygon([kam2.p(q) for q in ust], fill=255)
    bb = ogiz.getbbox()
    if not bb:
        return ogiz
    ich = Image.new("RGB", (W2, H2), (0, 0, 0))
    d = ImageDraw.Draw(ich)
    d.polygon([kam2.p(q) for q in ost], fill=_sh_aralash(nur, (255, 255, 255), .45))
    n = len(ust)
    mx = sum(q[0] for q in ust) / n
    mz = sum(q[2] for q in ust) / n
    devor = []
    for i in range(n):
        a, b = ust[i], ust[(i + 1) % n]
        q = [a, b, ost[(i + 1) % n], ost[i]]
        nx, nz = -(b[2] - a[2]), (b[0] - a[0])
        m = ((a[0] + b[0]) / 2, -chuq / 2, (a[2] + b[2]) / 2)
        if nx * (mx - m[0]) + nz * (mz - m[2]) < 0:
            nx, nz = -nx, -nz
        nn = _v_norm((nx, 0, nz))
        if _v_nuqta(nn, _v_ayir(kam2.c, m)) <= 0:
            continue
        devor.append((kam2.chuqurlik(m), q, nn))
    devor.sort(key=lambda x: -x[0])
    for _d, q, nn in devor:
        yorug = .5 + .5 * max(0.0, _v_nuqta(nn, _v_norm((0.3, .2, -1))))
        r_ = _sh_aralash(_sh_aralash(zm[1], (20, 20, 30), .55), nur, .55)
        d.polygon([kam2.p(p_) for p_ in q], fill=tuple(int(c * yorug) for c in r_))
    nurq = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(nurq).polygon([kam2.p(q) for q in ost], fill=255)
    nurq = nurq.filter(ImageFilter.GaussianBlur(W2 / 60))
    ich = Image.composite(Image.new("RGB", (W2, H2), _sh_aralash(nur, (255, 255, 255), .25)), ich,
                          nurq.point(lambda v: int(v * .7)))
    ich = ImageChops.multiply(ich, _sh_don(W2, H2, .5))
    img.paste(ich, (0, 0), ogiz)
    halo = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(halo).line([kam2.p(q) for q in ust + ust[:1]], fill=255, width=max(2, W2 // 300))
    halo = halo.filter(ImageFilter.GaussianBlur(W2 / 180))
    img.paste(_sh_aralash(nur, (255, 255, 255), .5), (0, 0), halo.point(lambda v: int(v * .55)))
    return ogiz


# ------------------------------------------------------------------ kadr
def _sh_soya(img, obyektlar, kam):
    """Shakllar soyasi: yuzlar yerga yorug'lik yo'nalishida proyeksiya qilinadi (1/4 o'lchamda, xira)."""
    W, H = img.size
    q = 4
    L = _SH_NUR
    hamma = []
    for ob in obyektlar:
        if ob.get("yashir"):
            continue
        k, _ = _sh_jism(ob["tur"])
        hb = _sh_bal(ob["tur"]) / 2
        m = _sh_mat(ob)
        pos = ob["pos"]
        qatlam = []
        for yy in (-hb, hb):
            qq = []
            for x, zz in k:
                p_ = _m_v(m, (x, yy, zz))
                p_ = (p_[0] + pos[0], max(0.0, p_[1] + pos[1]), p_[2] + pos[2])
                s = p_[1] / L[1]
                sx, sy = kam.p((p_[0] - L[0] * s, 0.0, p_[2] - L[2] * s))
                qq.append((sx / q, sy / q))
            qatlam.append(qq)
        alfa = int(150 * max(.35, 1 - max(0.0, pos[1] - hb) / 4))
        hamma.append((qatlam, alfa))
    if not hamma:
        return
    xs = [p[0] for qt, _a in hamma for qq in qt for p in qq]
    ys = [p[1] for qt, _a in hamma for qq in qt for p in qq]
    pad = W / q / 40
    x0, y0 = max(0, int(min(xs) - pad)), max(0, int(min(ys) - pad))
    x1, y1 = min(W // q, int(max(xs) + pad) + 1), min(H // q, int(max(ys) + pad) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    m_ = Image.new("L", (x1 - x0, y1 - y0), 0)
    d = ImageDraw.Draw(m_)
    for qatlam, alfa in hamma:
        qatlam = [[(x - x0, y - y0) for x, y in qq] for qq in qatlam]
        for qq in qatlam:
            d.polygon(qq, fill=alfa)
        n = len(qatlam[0])
        for i in range(n):
            j = (i + 1) % n
            d.polygon([qatlam[0][i], qatlam[0][j], qatlam[1][j], qatlam[1][i]], fill=alfa)
    m_ = m_.filter(ImageFilter.GaussianBlur(W / q / 150)).resize(((x1 - x0) * q, (y1 - y0) * q), Image.BILINEAR)
    img.paste((10, 8, 25), (x0 * q, y0 * q), m_)


def _sh_obyekt_chiz(img, ob, kam, ogiz):
    """Bitta shaklni 2x silliqlab chizadi; yerdan pastki qismi faqat teshik og'zidan ko'rinadi."""
    yuzlar = _sh_yuzlar(ob, kam)
    ust, past = [], []
    for w, rang, dd, t_, tb in yuzlar:
        if min(q[1] for q in w) >= -1e-6:
            ust.append((w, rang, t_, tb))
        elif max(q[1] for q in w) <= 1e-6:
            past.append((w, rang, t_, tb))
        else:
            a = _sh_kesish(w, True)
            b_ = _sh_kesish(w, False)
            if a:
                ust.append((a, rang, t_, tb))
            if b_:
                past.append((b_, rang, t_, tb))
    tek = ob.get("tekstura")
    for qism, niqob in ((past, ogiz), (ust, None)):
        if not qism:
            continue
        xy_hammasi = [[kam.p(q) for q in w] for w, _r, _t, _b in qism]
        xs = [p[0] for pp in xy_hammasi for p in pp]
        ys = [p[1] for pp in xy_hammasi for p in pp]
        x0, y0 = max(0, int(min(xs)) - 4), max(0, int(min(ys)) - 4)
        x1, y1 = min(img.width, int(max(xs)) + 5), min(img.height, int(max(ys)) + 5)
        if x1 <= x0 or y1 <= y0:
            continue
        S = 2
        q_ = Image.new("RGBA", ((x1 - x0) * S, (y1 - y0) * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(q_)
        for (w, rang, t_, tb), xy in zip(qism, xy_hammasi):
            pp = [((x - x0) * S, (y - y0) * S) for x, y in xy]
            d.polygon(pp, fill=rang + (255,))
            if tek is not None and tb is not None:
                bp = [((x - x0) * S, (y - y0) * S) for x, y in (kam.p(q) for q in tb)]
                tw, th_ = tek.size
                k = _sh_perspektiv(bp, [(0, 0), (tw, 0), (tw, th_), (0, th_)])
                if k:
                    bx0, by0 = max(0, int(min(p[0] for p in pp))), max(0, int(min(p[1] for p in pp)))
                    bx1 = min(q_.width, int(max(p[0] for p in pp)) + 2)
                    by1 = min(q_.height, int(max(p[1] for p in pp)) + 2)
                    if bx1 > bx0 and by1 > by0:
                        # koordinatani bo'lak boshiga siljitamiz
                        a_, b2, c_, d2, e_, f_, g_, h_ = k
                        k2 = (a_, b2, c_ + a_ * bx0 + b2 * by0, d2, e_, f_ + d2 * bx0 + e_ * by0, g_, h_)
                        den = 1 + g_ * bx0 + h_ * by0
                        k2 = [k2[0] / den, k2[1] / den, k2[2] / den, k2[3] / den, k2[4] / den, k2[5] / den,
                              g_ / den, h_ / den]
                        t_im = tek.transform((bx1 - bx0, by1 - by0), Image.PERSPECTIVE, k2, Image.BILINEAR)
                        mk = Image.new("L", t_im.size, 0)
                        ImageDraw.Draw(mk).polygon([(x - bx0, y - by0) for x, y in pp], fill=255)
                        al = ImageChops.multiply(t_im.getchannel("A"), mk)
                        # yorug'likka qarab xiralashtirish
                        yor = sum(rang) / (sum(ob["rang"]) + 1)
                        if yor < .95:
                            t_im = Image.eval(t_im, lambda v, y_=max(.45, yor): int(v * y_))
                        q_.paste(t_im, (bx0, by0), al)
            if t_ == "tepa" or tek is not None:
                d.line(pp + pp[:1], fill=_sh_aralash(rang, (255, 255, 255), .3) + (255,), width=S * 2,
                       joint="curve")
        q_ = q_.resize((x1 - x0, y1 - y0), Image.LANCZOS)
        if niqob is not None:
            q_.putalpha(ImageChops.multiply(q_.getchannel("A"), niqob.crop((x0, y0, x1, y1))))
        img.paste(q_, (x0, y0), q_)


def _sh_kadr(sah, obyektlar, porlash=0.0, porlash_i=None):
    img = sah["fon"].copy()
    kam = sah["kam"]
    _sh_soya(img, obyektlar, kam)
    if porlash > 0:
        kal = f"_nur{porlash_i}"
        nur = sah.get(kal)
        if nur is None:
            o_ = sah["ogiz"] if porlash_i is None else sah["ogizlar"][porlash_i]
            bb = o_.getbbox()
            pad = img.width // 12
            bb = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(img.width, bb[2] + pad), min(img.height, bb[3] + pad))
            nur = (bb, o_.crop(bb).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(img.width / 50)))
            sah[kal] = nur
        bb, nm = nur
        img.paste(_sh_aralash(sah["zm"][5], (255, 255, 255), .55), bb,
                  nm.point(lambda v, p=porlash: int(v * min(1.0, p))))
    tartib_ = sorted([o for o in obyektlar if not o.get("yashir")], key=lambda o: -kam.chuqurlik(o["pos"]))
    for ob in tartib_:
        _sh_obyekt_chiz(img, ob, kam, sah["ogiz"])
    return img


# ------------------------------------------------------------------ misolli kubik: yo'l va animatsiya
def _sh_ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def _sh_yol(rnd, x0, xt, oldinga=3):
    """Kubik yo'li: oldinga (-z) va yon (±x) dumalashlar. Oxirida doim to'g'ri teshik ortida turadi."""
    P2 = _SH_KUB
    harakat = []
    x = x0
    # oldinga yurish orasida chalg'itish uchun yonga chiqib qaytish
    oldinga_l = ["o"] * oldinga
    yonlar = []
    if rnd.random() < .6:
        d = rnd.choice([-1, 1])
        if abs(x0 + d * P2 * 2) <= _SH_PLITKA + .01:
            yonlar = [d, d, -d, -d] if rnd.random() < .5 else [d, -d]
    seq = []
    for i in range(oldinga):
        seq.append("o")
        if i == 0 and yonlar:
            seq += yonlar
    for s in seq:
        if s == "o":
            harakat.append((0.0, -1.0))
        else:
            harakat.append((float(s), 0.0))
            x += s * P2
    kerak = round((xt - x) / P2)
    for _ in range(abs(kerak)):
        harakat.append((1.0 if kerak > 0 else -1.0, 0.0))
    return harakat


def _sh_dumalash(pos, mat, yon, t):
    """Kubikni pastki qirrasi atrofida t (0..1) qismiga, 90° gacha dumalatish."""
    a = _SH_KUB / 2
    d = (yon[0], 0.0, yon[1])
    pivot = (pos[0] + d[0] * a, 0.0, pos[2] + d[2] * a)
    oq = _v_kop((0, 1, 0), d)
    m = _m_oq(oq, t * math.pi / 2)
    c = _m_v(m, _v_ayir(pos, pivot))
    return (pivot[0] + c[0], pivot[1] + c[1], pivot[2] + c[2]), _m_kop(m, mat)


def _sh_ovoz_dumalash(p=1.0):
    return _aralash((0, _ton(.14, 120 * p, .55, 28, 70 * p)), (0, _shovqin_sweep(.07, 1400 * p, 300 * p, .12)))


def _sh_ovoz_tushish():
    return _aralash((0, _shovqin_sweep(.3, 2400, 300, .14)), (.28, _ton(.3, 95, .75, 14, 45)),
                    (.3, _ton(.06, 2600, .18, 60)), (.42, galaba_ovozi(random.randrange(5))))


def _sh_uchqunlar(img, cx, cy, t, rnd_urug, rang, r0):
    """Teshikdan otilib chiqadigan yulduzchalar (2D)."""
    if t <= 0 or t >= 1.2:
        return
    rnd = random.Random(rnd_urug)
    d = ImageDraw.Draw(img)
    for _ in range(18):
        a = rnd.uniform(-math.pi * .95, -math.pi * .05)
        v = rnd.uniform(.6, 1.2) * r0 * 2.6
        x = cx + math.cos(a) * v * t
        y = cy + math.sin(a) * v * t + r0 * 2.2 * t * t
        s = r0 * .09 * (1 - t / 1.2) * rnd.uniform(.6, 1.3)
        if s < 1:
            continue
        rr = rnd.choice([rang, (255, 255, 255), (255, 214, 10)])
        d.polygon([(x + s * (1 if k % 2 == 0 else .4) * math.cos(k * math.pi / 5 - math.pi / 2),
                    y + s * (1 if k % 2 == 0 else .4) * math.sin(k * math.pi / 5 - math.pi / 2)) for k in range(10)],
                  fill=rr)


def _sh_sarlavha(img, m, alfa, til, t_pop):
    """Tepadagi oq yozuv: misol va «Qaysi teshikka tushadi?»."""
    q = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(q)
    s = 1.0 if t_pop >= 1 else .6 + .4 * sakrash(t_pop)
    yuqori = f"{m} = ?"
    ol = 96 * s
    w_ = d.textlength(yuqori, font=F(ol)) / R.K
    cx, cy = R.LW / 2, 210
    d.rounded_rectangle([z(cx - w_ / 2 - 46 * s), z(cy - 74 * s), z(cx + w_ / 2 + 46 * s), z(cy + 74 * s)],
                        radius=z(40 * s), fill=(255, 255, 255, 245))
    d.text((z(cx), z(cy + 4 * s)), yuqori, font=F(ol), fill=(17, 17, 24), anchor="mm")
    past = STIL[til]["savol"]
    ol2 = sigdir(d, past, 46, R.LW - 120) * s
    w2 = d.textlength(past, font=F(ol2)) / R.K
    d.rounded_rectangle([z(cx - w2 / 2 - 30), z(cy + 96 * s), z(cx + w2 / 2 + 30), z(cy + 96 * s + 74 * s)],
                        radius=z(37 * s), fill=(17, 17, 24, 225))
    d.text((z(cx), z(cy + 96 * s + 38 * s)), past, font=F(ol2), fill=(255, 214, 10), anchor="mm")
    if alfa < 1:
        q.putalpha(q.getchannel("A").point(lambda v: int(v * alfa)))
    img.paste(q, (0, 0), q)


def _sh_reja(rnd, javoblar_x, xt, x0):
    """Animatsiya rejasi: [(tur, davom, ma'lumot)]."""
    reja = [("tush", .55, None), ("sakra", .2, None), ("kut", rnd.uniform(.45, .7), None)]
    tez = rnd.uniform(.29, .35)
    for h in _sh_yol(rnd, x0, xt):
        reja.append(("dum", tez * rnd.uniform(.95, 1.08), h))
        reja.append(("kut", rnd.uniform(.03, .09), None))
    return reja


def kub_kadrlari(sah, savol, reja, tek, rang, m, til, start):
    """Generator: (vaqt, kadr, ovoz voqeasi yoki None) — FPS bo'yicha."""
    hz = savol["teshik_z"]
    a = _SH_KUB / 2
    pos = (start[0], a, start[1])
    mat = start[2]
    tx = savol["togri_x"]
    ti = savol["togri_i"]
    t0 = 0.0
    ob = dict(tur="kub", pos=pos, mat=mat, rang=rang, tekstura=tek)

    def kadr(ob_, porlash=0.0, uchqun=None, yashir=False):
        img = _sh_kadr(sah, [] if yashir else [ob_], porlash, ti)
        if uchqun is not None:
            cx, cy = sah["kam"].p((tx, 0, hz))
            _sh_uchqunlar(img, cx, cy, uchqun, savol["urug"], rang, img.width / 5)
        _sh_sarlavha(img, m, 1.0, til, 1.0)
        return img

    for tur, dav, mal in reja:
        n = max(1, round(dav * FPS))
        for f in range(n):
            t = (f + 1) / n
            ovoz = None
            if tur == "tush":
                y = a + 9 * (1 - t * t)
                ob["pos"] = (pos[0], y, pos[2])
                if f == n - 1:
                    ovoz = _sh_ovoz_dumalash(.8)
            elif tur == "sakra":
                ob["pos"] = (pos[0], a + .35 * math.sin(math.pi * t), pos[2])
                if f == n - 1:
                    ovoz = [v * .6 for v in _sh_ovoz_dumalash(1.1)]
            elif tur == "dum":
                p_, m_ = _sh_dumalash(pos, mat, mal, _sh_ease(t) if t < 1 else 1.0)
                ob["pos"], ob["mat"] = p_, m_
                if f == n - 1:
                    pos, mat = (round(p_[0] / a) * a, a, round(p_[2] / a) * a), m_
                    ob["pos"] = pos
                    ovoz = _sh_ovoz_dumalash(random.uniform(.9, 1.15))
            else:
                ob["pos"], ob["mat"] = pos, mat
            yield t0 + (f + 1) / FPS, kadr(ob), ovoz
        t0 += n / FPS
    # --- teshikka tushish: oldinga og'ib, keyin pastga sirg'anadi
    n = round(.75 * FPS)
    p_tip = None
    for f in range(n):
        t = (f + 1) / n
        tt = min(1.0, t / .45)
        p_, m_ = _sh_dumalash(pos, mat, (0.0, -1.0), _sh_ease(tt) if tt < 1 else 1.0)
        tush = max(0.0, (t - .25) / .75)
        dy = _SH_KUB * (tush ** 2) * (1 if tush < 1 else 1)
        ob["pos"], ob["mat"] = (p_[0], p_[1] - dy, p_[2]), m_
        ovoz = _sh_ovoz_tushish() if f == 0 else None
        yield t0 + (f + 1) / FPS, kadr(ob, porlash=max(0.0, tush - .6) * 2.5), ovoz
        p_tip = (p_, m_)
    t0 += n / FPS
    p_, m_ = p_tip
    ob["pos"], ob["mat"] = (tx, -a, hz), m_
    # --- porlash va uchqunlar
    n = round(1.5 * FPS)
    for f in range(n):
        t = (f + 1) / FPS
        por = 1.0 + .4 * math.sin(t * 9) * math.exp(-t * 2)
        yield t0 + t, kadr(ob, porlash=max(0.0, por * (1 - max(0.0, t - 1.1) / .4)), uchqun=t), None
    t0 += n / FPS


def kub_video(chiqish, m, javob, til="uz", musiqa=.55, musiqa_n=None, zamin=None, diktor=None, progress=None,
              urug=None):
    """Bitta Shorts: misolli kubik dumalab to'g'ri javobli teshikka tushadi."""
    rnd = random.Random(urug)
    rejim(True)
    zamin = zamin if zamin in SHAKL_ZAMINLARI else rnd.choice(list(SHAKL_ZAMINLARI))
    hz = 2.6
    xs = [-_SH_PLITKA, 0.0, _SH_PLITKA]
    vars_ = variantlar(javob)
    ti = vars_.index(javob)
    ranglar = rnd.sample(_SH_RANGLAR, 4)
    savol = dict(teshik_z=hz, urug=rnd.randrange(10 ** 6), nishon=rnd.uniform(1.0, 1.5),
                 teshiklar=[(x, hz, 0.0, "kub") for x in xs],
                 yozuvlar=[(x, hz - 1.95, str(v), ranglar[i]) for i, (x, v) in enumerate(zip(xs, vars_))],
                 togri_x=xs[ti], togri_i=ti)
    savol["cy"] = rnd.uniform(.6, .62)
    savol["nishon"] = rnd.uniform(.4, .8)
    savol["korinsin"] = [(sx * (_SH_PLITKA + .85), 0, hz - 1.95 + dz) for sx in (-1, 1) for dz in (-.85, .85)]
    kam_t = (rnd.uniform(5.4, 6.6), rnd.uniform(4.2, 4.8), rnd.uniform(-.5, .5), rnd.uniform(1.05, 1.15))
    if progress:
        progress(0, 100, "3D sahna chizilmoqda...")
    sah = _sh_sahna(savol, zamin, kam_t)
    # boshlanish: noto'g'ri teshik ortida (chalg'itish) yoki tasodifiy
    xlar = [x for x in (-_SH_PLITKA, -_SH_KUB, 0.0, _SH_KUB, _SH_PLITKA)]
    notogri = [x for i, x in enumerate(xs) if i != ti]
    x0 = rnd.choice(notogri) if rnd.random() < .7 else rnd.choice(xlar)
    start = (x0, hz + _SH_KUB * 4, _m_oq((0, 1, 0), rnd.choice([0, 1, 2, 3]) * math.pi / 2))
    reja = _sh_reja(rnd, xs, xs[ti], x0)
    tek = _sh_yozuv_rasm(m.replace(" ", ""), 300, (0, 0, 0))
    rang = ranglar[3]
    # diktor (ixtiyoriy)
    voqealar, nutq = [], []
    if diktor is not None:
        try:
            (_g, yol_), = tts_fayllar([misol_oqish(m, til)], til, diktor)
            d_ = _ffmpeg_dekod(yol_)
            voqealar.append((.15, d_))
            nutq.append((.15, .15 + len(d_) / SAMPLE_RATE))
            reja[2] = ("kut", max(reja[2][1], len(d_) / SAMPLE_RATE - .5), None)
        except Exception:  # noqa — internet bo'lmasa diktorsiz davom etamiz
            pass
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
    try:
        bosh_kadr = _sh_kadr(sah, [], 0.0)
        _sh_sarlavha(bosh_kadr, m, 1.0, til, 1.0)
        jami_taxmin = sum(r_[1] for r_ in reja) + 2.3
        oxirgi = None
        vaqt = 0.0
        for vaqt, img, ovoz in kub_kadrlari(sah, savol, reja, tek, rang, m, til, start):
            if ovoz:
                voqealar.append((vaqt, ovoz))
            p.stdin.write(img.convert("RGB").tobytes())
            oxirgi = img
            if progress and round(vaqt * FPS) % 15 == 0:
                progress(min(99, int(vaqt / jami_taxmin * 100)), 100, "Kadrlar chizilmoqda...")
        # halqa: oxiri boshiga silliq ulanadi
        n = round(.3 * FPS)
        for f in range(n):
            p.stdin.write(Image.blend(oxirgi.convert("RGB"), bosh_kadr.convert("RGB"), (f + 1) / n).tobytes())
        vaqt += n / FPS
        p.stdin.close(); p.wait()
        if p.returncode:
            raise RuntimeError("Video kodlashda xato (ffmpeg).")
        mt = musiqa_n if isinstance(musiqa_n, int) and 0 <= musiqa_n < len(MUSIQALAR) else rnd.randrange(len(MUSIQALAR))
        ovoz_yoz(a_yol, voqealar, vaqt, musiqa, mt, nutq)
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", v_yol, "-i", a_yol,
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
                        "-movflags", "+faststart", "-shortest", chiqish], check=True, creationflags=flags)
    finally:
        if p.poll() is None:
            p.kill()
        shutil.rmtree(tmp, ignore_errors=True)
    return dict(davom=vaqt, javob=javob, variantlar=vars_, zamin=zamin)
