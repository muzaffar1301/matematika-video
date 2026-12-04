# Raqamjon — loyiha xotirasi (Claude uchun)

## Muloqot
- Foydalanuvchi bilan **doim o'zbek tilida** gaplash (sodda, qisqa). U dasturchi emas:
  terminal buyruqlari emas, "🔄 tugmasini bosing" kabi aniq qadamlar ber.
- Loyiha maqsadi: yosh bolalarning **aqliy savodxonligini oshirish**, yaxshilikka xizmat.
  O'quvchilar faqat YouTube'da video ko'radi — dastur faqat **video** (va YouTube matni/muqovasi) yaratadi.
  PDF, sertifikat kabi video tashqarisidagi narsalar kerak emas.
- **Mualliflik huquqi buzilmasin**: begona o'yin/multfilm nomlari, qahramonlari, rasmlari, musiqasi ishlatilmaydi.
  Musiqa va ovozlar dastur ichida sintez qilinadi (sinus tonlar) — shunday qolsin.

## Dastur
- Bitta fayl: `MatematikaVideo.py` (Python 3.12, Tkinter oyna + Pillow + imageio-ffmpeg).
  Bo'limlar: VIDEO (kadrlar, ovoz, ffmpeg), GPT, YANGILANISH, BELGI (ikonka, yorliq), OYNA (GUI), KIRISH (CLI).
- Video: Pillow kadr chizadi -> xom RGB ffmpeg'ga (libx264 crf18, 1080p, 60 FPS, AAC 48k).
  Long 1920x1080, Shorts 1080x1920 (3 daqiqadan uzun bo'lsa qismlarga bo'linadi).
  Mantiqiy koordinatalar (1280x720 / 720x1280) K=1.5 ga ko'paytiriladi.
- Til: `TILLAR` (uz/en) — video matni va YouTube matni tanlangan tilda.
- Misollar: `misollar_bazasi.txt` (dastur yonida, birinchi ochilishda `baza_yarat()` yaratadi,
  `[1]`..`[10]` darajalar). `tasodifiy_royxat()` shu bazadan osondan qiyinga tanlaydi.
- GUI: fon oqimlari oynaga faqat `navbat` (queue.Queue) + `keyin()` orqali xabar beradi
  (`root.after` ni oqimdan chaqirma). Bosh sahifa: 1 "Raqamjon", 2 "Bayroqjon" (BAYROQNI TOP bo'limi: `BAYROQLAR`, `bayroq_video_yarat`),
  3 "Raqamjon himoyada" (RAQAMLAR JANGI bo'limi: `himoya_video_yarat`, `_HSahna`, `askar_sprayt`, `maxluq_sprayt`;
  5 daraja, oxirida BOSS, qahramonlar PIL bilan kodda chiziladi; o'simlik-askar yoki begona o'yinga o'xshash narsa qo'shilmaydi). Bayroqlar PIL bilan kodda chiziladi (gerbli murakkab bayroqlar qo'shilmaydi).
- Raqamjonga kirishda tanlovlar oynasi (`tanlov_sahifa`, 5 qadam: format, til, diktor, musiqa, fon).
  Diktor: `DIKTORLAR`, `tts_fayllar` (edge-tts, `raqamjon_kesh/kutubxona` ga pip bilan o'rnatiladi, internet kerak).
  Musiqa: `MUSIQALAR` (30 ta, `musiqa_trek(n)` sintez qiladi). Fon: `FON_MAVZULARI`, `mavzu_tanla()`.
- Sozlamalar: `~/.matematika_video.json` (`saqla()` hamma maydonlarni, jumladan `yorliq_belgi` ni yozadi).

## Yangilanish berish (MUHIM — foydalanuvchi shu yo'l bilan oladi)
Foydalanuvchi kompyuterida dastur ichidagi 🔄 tugmasi
`https://raw.githubusercontent.com/muzaffar1301/matematika-video/main/` dan
`versiya.json` va `MatematikaVideo.py` ni yuklaydi, tekshiradi va almashtiradi. Shuning uchun:
1. `MatematikaVideo.py` da `VERSIYA = "X.Y"` ni oshir.
2. `versiya.json` da `versiya` va `izoh` (o'zbekcha, "• " bilan qatorlar) ni yangila.
3. `python3 -m py_compile MatematikaVideo.py` — sintaksis xatosi bo'lsa yangilanish o'rnatilmaydi.
4. Commit va `main` ga push. GitHub raw keshi tufayli ~5 daqiqadan keyin 🔄 ishlaydi.
- Faqat `MatematikaVideo.py` yangilanadi: yangi fayl kerak bo'lsa, uni kod ichidan yaratadigan qil
  (masalan ikonka `raqamjon_v1.ico`, `misollar_bazasi.txt`).
- `REJA.md` ni ham yangilab bor.

## Sinash (Linux, oynasiz)
- Tkinter kerak: `uv run --managed-python --python 3.12 --with pillow,imageio-ffmpeg python ...`
- Oynani ko'rish: `xvfb-run` + `tk.Tk.mainloop` ni almashtirib, `PIL.ImageGrab` bilan skrinshot.
- Video: `python MatematikaVideo.py misollar.txt chiqish.mp4 [long|shorts|ikkalasi]`.

## Windows paketi (yangi o'rnatish uchun)
`bash paket/yig.sh` -> `dist/Raqamjon_<versiya>_Windows.zip`
(portable Python + Pillow + imageio-ffmpeg + dastur + `paket/shablon/` dagi .bat/.vbs/OQING.txt).
Odatda kerak emas — o'rnatilgan dastur 🔄 orqali yangilanadi.
