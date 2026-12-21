# Bilimjon Studio — yangilanishlar rejasi

## Hozirgi versiya: 4.7
- 4.7: har tilda 20 ta diktor ovozi (ro'yxat aylantiriladi); ovoz taxminan -14 LUFS ga ko'tariladi (`ovoz_filtri`);
  Raqamjon videosi tez boshlanadi; Raqamjon muqovasida katta qahramon va sekundomer
- 4.4: Gemini modeli o'zi tanlanadi (Google'dagi mavjud modellar ro'yxatidan eng yangi «flash»); eski nom ishlamasa o'zi almashtiradi
- 4.3: Google'ning yangi turdagi Gemini kaliti («AQ.» bilan boshlanadi) ham qabul qilinadi; kalit xatosida aniq xabar
- Long va Shorts (Full HD 1080p, 60 FPS), o'zbekcha / inglizcha
- Javob tushuntirishi, rasmli misollar, maqtov so'zlari, fon musiqasi, 5 xil taymer ovozi
- Kanal nomi, @username, kanal rasmi; YouTube uchun nom, tavsif, teglar va muqova
- Dastur ichidan yangilanish (🔄), Raqamjon belgisi
- 2.4: yangi rangli dizayn, bosh sahifa (1. Raqamjon, 2. Raqamjon bog'i — ishlovda)
- 2.5: API kalit uchun "📋 Qo'yish", Ctrl+V har qanday klaviatura tilida
- 4.2: ✨ bepul Gemini; ⏹ «Videoni to'xtatish» (hamma bo'limlarda); 🛡 yangilanish o'zini sinaydi va buzuq
  bo'lsa eski versiyani qaytaradi; xatolar.log; ovoz qismi tezroq (numpy); Bayroqjon ✓ belgisi; `9:0` xatosi
- 3.6: Tayyor videolar Ish stolidagi **«Bilimjon Studio videolari»** papkasiga avtomatik saqlanadi; har video o'z papkasida (`video.mp4`, `muqova.jpg`, `youtube_matni.txt`).
- 3.5: **Ritmjon** — «Zarbda ayt!» ritm o'yini (bosh sahifada 4-bo'lim). 8 ta katak (Long 4×2, Shorts 2×4), har zarbda
  bitta katak yonadi; 5 LEVEL (tezlik ×1.0…×1.25, har xil rasmlar soni 2→8, 3-leveldan javob keyin chiqadi).
  Mavzular: bayroqlar, sanash 1–10, misollar. 10 ta zarbli kuy (`RITMLAR`, `ritm_trek(n, bpm)`) — kodda sintez.
  Tanlovlar oynasi `tanlov_qur(..., kuylar=, kuy_namuna=)` bilan. Kod: `ritm_video_yarat`, `_ritm_bitta`, `ritm_muqova`.
- 3.4: Bayroqjon — dunyoning 195 bayrog'i (62 tasi kodda chiziladi, 133 tasi `bayroqlar/*.png` dan bir marta
  yuklanadi, `BAYROQLAR_YUKLANADI`, `bayroqlar_yukla()`); tanlovlar oynasi (5 qadam): 1) bayroqlar — raqam bilan tanlash /
  «Hammasini tanlash» / ixtiyoriy + har biriga soniya, 2) til va format, 3) diktor, 4) musiqa, 5) fon (`BAYROQ_FONLARI`).
  Oyna kodi umumiy: `tanlov_qur()`
- 3.3: dastur nomi «Bilimjon Studio» bo'ldi (bo'limlar: Raqamjon, Bayroqjon, Raqamjon himoyada — o'zgarmadi),
  yangi dastur belgisi (play + yulduzcha), ish stolidagi yorliq «Bilimjon Studio» ga almashadi
- 3.2: Raqamjonga kirishda tanlovlar oynasi (5 qadam): format, til, diktor ovozi (Microsoft Edge neyron ovozlari,
  `edge-tts` birinchi ishlatilganda `raqamjon_kesh/kutubxona` ga o'rnatiladi; uz: Madina/Sardor + balandlik/tezlik
  variantlari = 5 qiz + 5 o'g'il; en: 10 ta alohida ovoz), 30 ta fon musiqasi (dastur ichida sintez, `MUSIQALAR`,
  `raqamjon_kesh/musiqa` ga keshlanadi), 7 ta mayin pastel fon (`FON_MAVZULARI`). Diktor gapirganda musiqa pasayadi.
- 3.1: «Raqamjon himoyada» (Raqamlar jangi) — 5 qatorli maydon, 5 daraja (oxirida BOSS), 6 xil askar
  (robot, ritsar, ninja-mushuk, sehrgar, kosmonavt, ayiqcha), har safar yangi maxluqlar (Xatojonlar) va fasl,
  javobdan keyin askar o'q uzadi; jang musiqasi; muqova va YouTube nomi «RAQAMLAR JANGI #N» (seriya raqami)
- 3.0: muqova viktorina uslubida — pushti ramka, ko'k nurlar, sariq 3D sarlavha, «N ta davlat/misol»,
  chapda katta bayroq yoki misol, o'ngda A/B/C javoblar (Bayroqjon va Raqamjon)
- 2.9: yangi yorqin muqova (abloshka) — quyosh nurlari, katta 3D misol, «?» portlashi,
  hayratlangan Raqamjon qahramoni, «YECHA OLASANMI?» lentasi, sekundomer; Bayroqjon muqovasi ham
- 2.8: bo'lim nomi «Bayroqjon»
- 2.7: «Bayroqni top» bo'limi (62 bayroq kod ichida chizilgan, 7 xil o'tish, 5 xil taymer, ovoz effektlari)
- 2.6: misollar bazasi `misollar_bazasi.txt` (7 500+ misol, 10 daraja)

## Keyingi qadamlar
- **Ritmjon**: harflar va so'zlar mavzusi (A — Anor, B — Baliq...) — har so'zga kodda rasm chizish kerak;
  o'zim tanlagan bayroqlar bilan Ritmjon video
- **Tanlovlar oynasini Raqamjon himoyada bo'limiga ham qo'shish** (diktor, musiqa, fon) — Raqamjon (3.2) va Bayroqjon (3.4) da bor;
  `tanlov_qur()` bilan uchinchi nusxa yaratiladi
0. **Muqova (abloshka)** — 3.0 da viktorina uslubiga o'tdi. Keyin: YouTube'dagi ko'rishlar (CTR) ga qarab
   bir nechta muqova variantini tanlash imkoni (2–3 xil uslub, foydalanuvchi o'zi tanlaydi)
2. **Raqamjon himoyada** — 3.1 da video ko'rinishida chiqdi. Keyin: yangi askar va maxluq turlari,
   boss uchun maxsus hujum animatsiyasi, A/B/C variantli rejim (ixtiyoriy).
   Hech qanday begona o'yin nomi, qahramoni, rasmi yoki musiqasi ishlatilmaydi (o'simlik-askarlar ham yo'q).

## «Bayroqni top» (2.7 da chiqdi; qolgani: ovozli o'qish — TTS, davlat shakli rejimi)
- Kirish ekrani: sarlavha «Davlatni bayrog'idan topa olasizmi?», ostida «N ta bayroq • har biriga X soniya»;
  4 ta namuna bayroq, har birining ostida «?» belgisi; matn: «Har bir bayroq qaysi davlatniki? Topib ko'ring!»
- Har savol: bitta bayroq + 3 javob (A/B/C davlat nomi) + taymer; to'g'ri javob yashil + qisqa ma'lumot (poytaxt)
- Osondan qiyinga; Long/Shorts, uz/en, kanal, musiqa, YouTube matni va muqova — Raqamjondagidek
- Bayroqlar: Wikimedia ochiq fayllari, birinchi ishlatilganda yuklab olinib saqlanadi
- Savoldan savolga o'tish: 8 xil animatsiya (surilish chap/o'ng, aylanib kirish, kattalashib-kichrayish,
  parda, bayroq hilpirab kirish, yulduzcha portlash, sakrab tushish, yumshoq so'nish) — tasodifiy, ketma-ket
  ikki marta bir xili takrorlanmaydi
- Har animatsiyaga mos ovoz effekti (dastur ichida sintez: "vush", "dzin", "pop", arfa, qo'ng'iroq, ...),
  baland-pastligi va tembri har safar biroz o'zgaradi — bir xil eshitilmaydi
- To'g'ri javob ovozi ham bir necha xil (qisqa g'alaba kuylari)
- Shu animatsiya va ovozlar keyinchalik Raqamjon matematika videolariga ham qo'shiladi
- Savol tartibi: ovoz "N-bayroq qaysi davlatniki? A — ..., B — ..., yoki C — ...?" -> ovoz tugagach taymer
  (5 s) -> taymer tugagach to'g'ri javob (yashil) + ovoz "To'g'ri javob — C, Kanada!" + poytaxt
- Ovoz: o'zbekcha va inglizcha nutq (TTS: Microsoft Edge neyron ovozlari uz-UZ Madina/Sardor, en-US),
  foydalanuvchi kompyuterida yaratiladi va saqlanadi; muqobil — o'z ovozingizni yozib qo'yish
- Taymer har savolda boshqa uslubda (6+ xil): suyuqlik to'ladigan chiziq, aylana halqa, qum soati,
  kamayib boruvchi nuqtalar, raketa yo'li, katta sakrovchi raqamlar; ovozi ham uslubga mos
- Fon: uyg'un rang juftliklari (binafsha-pushti, moviy-firuza, yashil-limon, quyosh-to'q sariq,
  tun-indigo), yumshoq gradient + sekin harakatlanuvchi naqsh; matn va kartalar har doim aniq o'qiladi
- Dizayn Raqamjonniki bo'ladi, boshqa kanallar dizayni ko'chirilmaydi

## Ma'lum kamchiliklar (hali tuzatilmagan)
- OpenAI/Gemini kalitlari `~/.matematika_video.json` da ochiq holda saqlanadi
- 🔄 yangilanish kodni imzo/xesh tekshiruvisiz yuklaydi
- Musiqa sintezi sof Python'da (ovozni aralashtirish 4.2 dan numpy bilan tez)
- Videoni chizish faqat 1 ta protsessor yadrosida; videokarta ishlatilmaydi
- Diktor ovozlari foydalanuvchi kompyuterida (internet bilan) to'liq sinalmagan

## Ochiq takliflar (hali tasdiqlanmagan)
- "Javobingni izohda yoz!" → "Javobni ovoz chiqarib ayt!"
  (YouTube'da "Made for kids" videolarda izohlar o'chiq bo'ladi)

## «Kubjon» — 3D kubik + misol Shorts (beta qoralama)
- Qoralama: `hujjatlar/qoralamalar/kubjon_bolimi_qoralama.py` (dasturga hali ulanmagan).
- Keyingi qadam: foydalanuvchi fikri, so'ng bosh sahifaga 5-bo'lim + tanlovlar oynasi.

## Bo'limlar yangi nomlari (foydalanuvchi qarori, 2026-12-09) — 3.7 da bajarildi
- «Raqamjon» bo'limi → **Raqamli bolajon**, «Bayroqjon» → **Bayroqli bolajon** (faqat oynadagi bo'lim nomlari;
  video ichidagi Raqamjon qahramoni qoladi).
- **Ritmjon olib tashlanadi** (foydalanuvchiga yoqmadi).
- Yangi bo'limlar: **Tinchlan bolajon** (pastda), **Topqir bolajon** (keyin).
- «Raqamjon himoyada» haqida qaror aytilmagan — hozircha qoladi.

## «Tinchlan bolajon» — suv labirint, tinchlantiruvchi Shorts — 3.7 da dasturga qo'shildi
- Qoralama: `hujjatlar/qoralamalar/tinchlan_bolajon_qoralama.py`. Namuna videolar: loyiha fayllari `tinchlan_bolajon/`.
- Foydalanuvchi talablari bajarilgan: moviy suv (namunadagidek), qora fon, kulrang devor; suv tabiiy oqadi
  (pol bo'ylab sirpanadi, devorga yopishib tushadi, chuqurga yig'iladi, chayqaladi, sachraydi);
  pastda chiqish — suv yetganda tepadan quyilish to'xtaydi, chuqurlarda suv qoladi; ovoz past va tinch.
- 3.7: 4-bo'lim, faqat **Shorts**, tanlovlar oynasi 5 qadam (sahifalar `t_tanlov`, `tinch`, sozlamalar `t_*`):
  1. **Labirint**: 50 ta raqamlangan labirint (raqam → doimiy urug'; shakl va devorlar shu raqamdan).
     Raqam videoda ko'rinadi (masalan «#12»), foydalanuvchi qaysilarini ishlatganini kuzatadi;
     video yasalgach keyingi ishlatilmagan raqam avtomatik tanlansin («labirint har doim almashsin»).
  2. **Uzunlik**: 30 soniyadan 1:10 gacha.
  3. **Musiqa**: 15 ta tinchlantiruvchi kuy (kodda sintez, ▶ bilan eshitib tanlanadi).
  4. **Til**: o'zbekcha / inglizcha (yakun yozuvi, YouTube matni).
  5. **Bezak**: kodda chizilgan «Obuna bo'ling» / «Layk» animatsiyalari, kanal rasmi (logo) va nomi.
- Eslatma: 50 ta rasmni tez chizish uchun labirint tanlashda fizika ishlatilmasin (chiqish faqat video yasashda).
  Video yasash bulutda ~200 s (50 s video) — foydalanuvchi kompyuterida sekinroq bo'lishi mumkin.
- 3.8: foydalanuvchi «kuylar bir-biriga o'xshash» dedi — 15 kuy butunlay qayta yaratildi (`TINCH_KUYLAR` endi
  (nomi, tavsif, uslub); har uslub alohida funksiya `_tk_kuy_<uslub>`: musiqa qutisi, pianino, yomg'ir, dengiz,
  qo'ng'iroqlar, kosmos, o'rmon qushlari, fleyta, arfa/gitara (Karplus-Strong), kosa, torlar, beshik, qor, kalimba).
  Jadval-sintez (`_tk_nota`) + zal aks-sadosi (`_tk_aks`), kesh fayllari `tinch_NN_v2.wav`. Begona musiqa yo'q.
- 3.8 suv: oqim faqat hozir to'layotgan joyga boradigan yo'lda (`self.faol` oraliqlari), tushgan oqim ko'lga uzilmay
  yetadi, bir qatordagi tutash bloklar birga to'ladi (`_simulyatsiya` dagi guruhlar).
- 3.9 suv: ko'l oqim unga yetib kelgandan keyingina to'ladi (`_TbSahna._vaqtlar`: yo'l almashganda kechikish
  qo'shiladi, `self.tv` — oqimning blokdan o'tish vaqti, qisqa videoda tezlashadi).

## «Topqir bolajon» — diqqat o'yinlari, Shorts — 4.0 da dasturga qo'shildi
- Foydalanuvchi 3 ta namuna video yubordi (2026-12-09). 2026-12-10 qaror: **ikkala uslub birga** bitta bo'limda.
  1. **«Koptok qaysi stakanda?»** — `_QbStakanBosqich`: turlar `oddiy` (3–5 stakan, qiyinlikka qarab),
     `ikki` (yuqori/pastki ikki o'yin birga, 2 koptok), `boss` (12 stakan 3x4, juft almashish, qator surilishi,
     aylana bo'lib aylanish).
  2. **«Ko'zingni uzma!»** — `_QbSharchaBosqich`: kvadrat yoki doira ichida 12–32 sharcha, belgilangan 1 yoki 2 ta
     (BOSS). Harakat oldindan hisoblanadi (devorga va bir-biriga urilish).
- `_QbSahna(raqam, uslub, daraja, bosqichlar, boss, til, bezak)`: kirish, 1–5 bosqich, yakun («Nechtasini topding?»
  + javoblar). Video raqami = urug' (ranglar, naqshlar, fon, harakatlar), video yasalgach `q_raqam` +1.
- Tanlovlar oynasi `q_tanlov` (5 qadam: uslub, qiyinlik+bosqichlar+BOSS+raqam, musiqa (`MUSIQALAR` 30 ta), til,
  bezak), sahifa `topqir`, sozlamalar `q_*`. Bosh sahifada 5-karta (kartalar 200 px ga torroq qilindi).
- Ovoz: tanlangan kuy + shuvillash (har harakat), tik-tak, 3-2-1, javob jiringlashi — hammasi sintez.
- 4.1 (2026-12-15): **«Farqni top»** uslubi (`uslub="farq"`, `_QbFarqBosqich`). Tepada/pastda ikki rasm
  (1000x640), oson 4 / o'rta-qiyin 5 / BOSS 6 farq, 15 soniya (`_FQ_VAQT`), keyin farqlar doira bilan birma-bir.
  Rasmlar kodda yig'iladi: 6 mavzu (`FQ_MAVZULAR`, `_fq_m_*`), ~37 xil ob'ekt (`_FQ_TUR`: chizish, quti, rang,
  detal, yo'nalish). Farqlar `_fq_juftlik` da tanlanadi: har nomzod o'zgarish alohida chizilib, piksel farqi
  bilan tekshiriladi (ko'rinadimi, boshqa farq bilan ustma-ust emasmi). Bitta videoda mavzular takrorlanmaydi.
- Keyingi g'oyalar: diktor ovozi (edge-tts) bilan «Qaysi stakan?» deyish, yangi o'yinlar (masalan, rang/shakl
  xotirasi), Long format.

- 4.5: Gemini 503 (server band) — kutib qayta urinish va boshqa modelga o'tish.

- 4.6: Tinchlan bolajon — «Silliq suv — oval» va «Qaysi idishga? A/B/C» uslublari (foydalanuvchi namunalarni ma'qulladi).
