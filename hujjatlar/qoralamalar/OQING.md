# Qoralamalar (dasturga hali qo'shilmagan)

Bu papkadagi fayllar `MatematikaVideo.py` ga ulanmagan, 🔄 yangilanish ularni yuklamaydi.

- `kubjon_bolimi_qoralama.py` — «Kubjon» (Qaysi shakl sig'adi? / kubik + misol, 3D) bo'limi beta qoralamasi
  (2026-12-06). O'z 3D chizg'ichi (Pillow): kamera, yorug'lik, soya, plitka zaminlar, porlovchi teshiklar.
  Kubik yuzida misol, teshiklar yonida javoblar; kubik dumalab to'g'ri javobli teshikka tushadi. Faqat Shorts.
  `MatematikaVideo.py` ichidagi yordamchilarga (shriftlar, ovoz, diktor, ffmpeg) tayanadi — alohida ishlamaydi.
  Holat: foydalanuvchi namuna videoni ko'rib fikr bildirishi kutilmoqda; keyin 5-bo'lim + tanlovlar oynasi qo'shiladi.

- `tinchlan_bolajon_qoralama.py` — «Tinchlan bolajon» (suv labirint, tinchlantiruvchi Shorts) qoralamasi (2026-12-09).
  Foydalanuvchi 4-sinov videosini ma'qulladi. Alohida ishlaydi (Pillow + imageio-ffmpeg), sinov uchun:
  `python tinchlan_bolajon_qoralama.py chiqish.mp4 12 uz` (12 — urug', `sim` qo'shilsa faqat fizika hisoblanadi).
  Dasturga qo'shish rejasi — `REJA.md` dagi «Tinchlan bolajon» bo'limida.
