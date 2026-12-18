# Bilimjon Studio (avval «Raqamjon») — loyiha xotirasi (Claude uchun)

- 3.3 dan dastur nomi **Bilimjon Studio** (`DASTUR_NOMI`). «Raqamjon» endi faqat 1-bo'lim va qahramon nomi.
  Dastur belgisi `dastur_ikonka_rasm` (`bilimjon_studio_v1.ico`), Raqamjon bo'limi belgisi `ikonka_rasm`.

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
  5 daraja, oxirida BOSS, qahramonlar PIL bilan kodda chiziladi; o'simlik-askar yoki begona o'yinga o'xshash narsa qo'shilmaydi),
  4 "Tinchlan bolajon" (3.7, suv labirint Shorts: `tinch_video_yarat`, `TINCH_KUYLAR`, sahifalar `tinch` / `t_tanlov`;
  3.5 dagi Ritmjon olib tashlangan), 5 "Topqir bolajon" (4.0, diqqat o'yinlari Shorts: `topqir_video_yarat`,
  `_QbSahna`, sahifalar `topqir` / `q_tanlov`; 4.1 dan «Farqni top» uslubi: `_QbFarqBosqich`, `_fq_juftlik`). 3.7 dan bosh sahifada 1-2 bo'lim nomi «Raqamli bolajon», «Bayroqli bolajon». Bayroqlar: 195 ta (BMT 193 + Vatikan + Falastin). 62 tasi PIL bilan kodda chiziladi, 133 tasi `bayroqlar/*.png`
  (jamoat mulki) — dastur `bayroqlar_yukla()` bilan bir marta yuklaydi (`BAYROQLAR_YUKLANADI`).
- Raqamjon va Bayroqjonga kirishda tanlovlar oynasi (`tanlov_qur()`, sahifalar `tanlov` va `b_tanlov`, 5 qadam: format, til, diktor, musiqa, fon).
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
  (masalan ikonka `raqamjon_v1.ico`, `misollar_bazasi.txt`). Istisno: `bayroqlar/*.png` — dastur o'zi main'dan yuklaydi.
- `REJA.md` ni ham yangilab bor.

## Sinash (Linux, oynasiz)
- Tkinter kerak: `uv run --managed-python --python 3.12 --with pillow,imageio-ffmpeg python ...`
- Oynani ko'rish: `xvfb-run` + `tk.Tk.mainloop` ni almashtirib, `PIL.ImageGrab` bilan skrinshot.
- Video: `python MatematikaVideo.py misollar.txt chiqish.mp4 [long|shorts|ikkalasi]`.

## Windows paketi (yangi o'rnatish uchun)
`bash paket/yig.sh` -> `dist/Raqamjon_<versiya>_Windows.zip`
(portable Python + Pillow + imageio-ffmpeg + dastur + `paket/shablon/` dagi .bat/.vbs/OQING.txt).
Odatda kerak emas — o'rnatilgan dastur 🔄 orqali yangilanadi.

---

# HANDOFF (English) — continuing this project in a new Claude account / cloud

Everything needed to continue lives in this repo. Connect `muzaffar1301/matematika-video` and read this file,
`REJA.md` (roadmap, Uzbek) and `versiya.json` (current version + changelog shown to the user).

## Who the user is
- xasanboy (GitHub `muzaffar1301`) runs a YouTube channel for kids. **Not a developer.** Writes in Uzbek
  (often caps, informal). Reply in short, simple Uzbek; give "press this button" steps, never terminal commands.
- The user does not merge PRs. Claude opens a PR, then **merges it into `main` itself** after the user agrees
  (ask once, e.g. "main'ga birlashtiraymi?"), checks `versiya.json` on `main`, and tells the user
  "~5 daqiqadan keyin dasturdagi 🔄 tugmasini bosing".
- On the user's Windows PC the app lives in `C:\MatematikaVideo\ilova\` (portable Python 3.12 in `ilova\python`,
  started by `DASTURNI OCHISH.bat`). In this repo the same file is at the repo root: `MatematikaVideo.py`.

## Hard rules
- Everything original: no third-party game/cartoon names, characters, art or music (e.g. nothing resembling
  Plants vs. Zombies — no plant-soldiers). Characters, flags and UI are drawn in code with PIL; music and SFX are
  synthesized in code. Only free/royalty-free resources (edge-tts voices are free, need internet).
- The app produces **videos only** (+ YouTube title/description/tags/thumbnail). No PDFs, certificates, etc.
- Only `MatematikaVideo.py` is shipped by the updater. Any extra file must be generated by the code at runtime.
  Exception (3.4): 133 flag PNGs in `bayroqlar/` (rendered at 1280px from the public-domain SVGs of
  github.com/hampusborgos/country-flags) are downloaded once by `bayroqlar_yukla()` from raw.githubusercontent main
  into `raqamjon_kesh/bayroqlar`. flagcdn/wikimedia are blocked from the cloud sandbox; GitHub raw is not.

## Architecture (MatematikaVideo.py, ~6,280 lines, sections marked `# ==== NAME`; line numbers as of 3.4)
- VIDEO (~43): theme/fonts, problem parsing (`misolni_tahlil`), problem bank (`baza_yarat`,
  `tasodifiy_royxat`), frame drawing, backgrounds `FON_MAVZULARI`, audio synthesis (sine-tone music `musiqa_trek(n)`,
  30 tracks `MUSIQALAR`, SFX), TTS (`DIKTORLAR`, `tts_fayllar` via edge-tts installed by pip into
  `raqamjon_kesh/kutubxona`), thumbnails, `video_yarat` (Pillow frames -> raw RGB -> ffmpeg libx264 crf18, 60 fps, AAC).
- BAYROQNI TOP (~2059): "Bayroqjon" flag quiz — `BAYROQLAR` (62 drawn) + `BAYROQLAR_YUKLANADI` (133 downloaded),
  tuple = (code, uz name, en name, uz capital, en capital, difficulty 1-3, draw fn or None, aspect, group).
  `bayroq_rasm`, `bayroq_bor`, `bayroqlar_yukla`, `bayroq_tartibi` (alphabetical numbering used in the picker),
  `raqamlarni_oqi` ("1, 5, 12-20"), `bayroq_savollari(..., tanlangan)`, `_bayroq_gaplari` (narrator),
  `BAYROQ_FONLARI` (6 vivid backgrounds), `bayroq_video_yarat(..., diktor, musiqa_trek, fon, tanlangan)`.
- RAQAMJON HIMOYADA (~3326): "Raqamlar jangi" lane-defense style math video — `himoya_video_yarat`, `_HSahna`,
  `askar_sprayt`, `maxluq_sprayt`; 5 levels, BOSS at the end, 6 original heroes, "Xatojon" monsters.
- GPT (~4613): optional OpenAI problem generation (`gpt_misollar`, gpt-4o-mini).
- YANGILANISH (~4661): self-updater (`YANGILANISH_MANZIL` = raw.githubusercontent main; `_yuklab_ol(nom)` also
  used for flag PNGs).
- BELGI (~4704): app icon `dastur_ikonka_rasm` (`bilimjon_studio_v1.ico`), Raqamjon icon `ikonka_rasm`, desktop shortcut.
- OYNA (~4805): Tkinter GUI. Home page: 1 Raqamjon, 2 Bayroqjon, 3 Raqamjon himoyada. Raqamjon and Bayroqjon open
  a step wizard built by `tanlov_qur(sahifa, vars, fon_tanlovlari, ..., bosh_qadam=None, til_formatda=False)`:
  Raqamjon (page `tanlov`): format, language, narrator, music, background.
  Bayroqjon (page `b_tanlov`): 1 flags (`bayroq_tanlash_qur`: random count/collection or own picks + seconds),
  2 language+format, 3 narrator, 4 music, 5 background. Settings keys `b_*` saved by `saqla()`.
- (removed in 3.7) RITMJON (3.5): "Say it on the beat" rhythm game. 8 cells (Long 4x2, Shorts 2x4); one cell lights
  per beat (2 beats per cell for flags/math), kid says it aloud. 5 levels: tempo x1.0..x1.25 (`_R_LEVEL_TEZ`),
  distinct items 2..8 (`_R_XIL`), from level 3 labels appear only after the cell lights. Topics `RITM_MAVZULARI`:
  bayroq / raqam (count dots 1-10) / misol. Timeline is built in bars (`_r_reja`), audio is assembled bar by bar from
  `ritm_trek(n, bpm)` (10 synthesized beat tracks `RITMLAR`) so frames stay on the beat (`_r_ovoz_yoz`).
  GUI: home card 4, wizard `r_tanlov` via `tanlov_qur(..., kuylar=, kuy_namuna=, kuy_izoh=)`, page `ritm`, settings `r_*`.
- KIRISH (end of file): CLI entry point.
- `hujjatlar/asboblar/bayroq_svg_png.js`: how the 133 flag PNGs were rendered (Playwright/Chromium).

## Run / test (Linux cloud container)
```
uv run --managed-python --python 3.12 --with pillow,imageio-ffmpeg python -m py_compile MatematikaVideo.py
uv run --managed-python --python 3.12 --with pillow,imageio-ffmpeg python MatematikaVideo.py misollar.txt out.mp4 long
```
GUI screenshots: `xvfb-run`, patch `tk.Tk.mainloop`, grab with `PIL.ImageGrab`. Sample screenshots/thumbnails
from past work are in `hujjatlar/namunalar/` (videos/mp3 not stored — regenerate them).

## Release process
1. Bump `VERSIYA = "X.Y"` in `MatematikaVideo.py`.
2. Update `versiya.json` (`versiya`, `izoh` in Uzbek, lines start with "• ") and `REJA.md`.
3. `py_compile` must pass, AND `xvfb-run ... python MatematikaVideo.py --sinov` must exit 0. Since 4.2 the
   in-app updater runs the new file with `--sinov` after installing it and restores the old file if it fails.
4. PR -> merge to `main`. GitHub raw cache: 🔄 sees it after ~5 min. Docs-only changes need no version bump.

## Version history
- ≤2.6: Long/Shorts 1080p60, uz/en, timer, music, explanations, GPT, in-app updater, problem bank (10 levels).
- 2.7–2.8: "Bayroqni top" flag quiz section, renamed "Bayroqjon".
- 2.9 (PR #1): new bright thumbnail (sun rays, 3D problem, surprised Raqamjon, "YECHA OLASANMI?").
- 3.0 (PR #2): quiz-style thumbnail — pink frame, blue rays, yellow 3D title, A/B/C answers.
- 3.1 (PR #3): "Raqamjon himoyada" / Raqamlar jangi defense mode (series number "RAQAMLAR JANGI #N").
- 3.3: app renamed to "Bilimjon Studio" (user: section and app both named Raqamjon was confusing). New app icon
  `dastur_ikonka_rasm`; desktop shortcut becomes `Bilimjon Studio.lnk` (old `Raqamjon.lnk` removed). Folder/file names
  (`MatematikaVideo.py`, `raqamjon_kesh`, settings json) intentionally unchanged so updates keep working.
- 3.2 (PR #4): Raqamjon setup wizard; 7 pastel backgrounds (`FON_MAVZULARI`); 10 narrator voices via edge-tts
  (Uzbek has only 2 real Microsoft voices, Madina/Sardor — the other uz voices are pitch/rate variants;
  English has 10 distinct voices); 30 synthesized music tracks (`MUSIQALAR`); music ducks under the narrator.
- 3.4: Bayroqjon: all 195 countries (UN 193 + VA + PS; 62 drawn in code, 133 downloaded — see above; Israel/Palestine
  capitals left empty on purpose). Wizard GUI refactored into `tanlov_qur(...)` with optional `bosh_qadam` (flag picker:
  numbers like "1, 5, 12-20", click, select-all, random + seconds) and `til_formatda` (language+format in one step).
  Pages `tanlov` / `b_tanlov`; backgrounds `BAYROQ_FONLARI`; narrator lines `_bayroq_gaplari`.

- 3.5: "Ritmjon" section (user named it; modeled on the generic "say the word on beat" trend — no third-party assets).
  Topics: flags, counting, math. Letter/word topic planned later (needs code-drawn pictures).
- 3.6: no save dialog any more — section PAPKA (`papkalarga_joyla`, `vaqtincha_chiqish`, `ish_stoli` via SHGetFolderPathW so OneDrive Desktop works): each rendered video goes to Desktop/«Bilimjon Studio videolari»/«<date time> <section> <Long|Shorts>»/ with `video.mp4`, `muqova.jpg`, `youtube_matni.txt`. Rendering happens in a hidden `.tayyorlanmoqda_*` staging folder first.

- 3.7: section TINCHLAN BOLAJON (replaces RITMJON, which was removed at the user's request): calm water-maze Shorts.
  `tinch_video_yarat(chiqish, raqam, uzunlik, kuy, til, bezak, ...)`, `_TbSahna` (frames `kadr(t)`, decorations
  `_bezak`, audio `ovoz`), fill-spill physics `_TbFizika`, 50 fixed mazes `tb_labirint(n)` (seeds `_TB_URUGLAR` were
  pre-chosen so the water reaches the exit late), thumbnails `tb_labirint_rasm`, 15 calm tracks `TINCH_KUYLAR` /
  `tinch_kuy(n)`. GUI: home card 4, custom 5-step wizard page `t_tanlov` (maze grid, length 30-70 s, music, language,
  subscribe/like/logo), page `tinch`, settings `t_*` incl. `t_ishlatilgan` (used mazes; next unused is auto-selected).
  Home cards renamed "Raqamli bolajon", "Bayroqli bolajon" (output folder names too).
- 3.8: the 15 calm tracks were rebuilt (user: "they all sound alike"). `TINCH_KUYLAR` = (name, desc, style); each style
  is its own composer `_tk_kuy_<style>` (music box, piano, rain, sea, wind chimes, space pad, forest birds, flute,
  harp, guitar, singing bowl, strings, 6/8 lullaby, snow glockenspiel, kalimba). Wavetable synth `_tk_nota`,
  Karplus-Strong `_tk_tor`, loop-aware reverb `_tk_aks`; still pure Python (~4-8 s per track), cache `tinch_NN_v2.wav`.
  Water fixes (user screenshot): streams only along the active path to the currently filling pool (`_TbSahna.faol`
  intervals, old branches drain), falling streams reach the pool surface, same-row connected blocks rise together.
- 3.9: pools no longer fill before the stream reaches them (user screenshot). `_TbSahna._vaqtlar` replays the physics
  queue and delays each pool's fill until the visual stream (`self.tv` s per block) has travelled the new path; the
  length calibration loop in `_simulyatsiya` accounts for those delays.
- 4.0: section TOPQIR BOLAJON (home card 5): attention-game Shorts, both reference styles in one section
  (user choice 2026-12-10). Cups («Koptok qaysi stakanda?», `_QbStakanBosqich`: oddiy / ikki (two games at once) /
  boss (12 cups, circle rotation)) and balls («Ko'zingni uzma!», `_QbSharchaBosqich`, precomputed bouncing motion).
  `_QbSahna` builds intro + 1-5 levels + outro from the video number (seed) so every video differs; `q_raqam`
  auto-increments. `topqir_video_yarat`, `topqir_muqova`, `topqir_youtube`; wizard page `q_tanlov`, page `topqir`,
  settings `q_*`. Cup/ball sprites drawn with PIL (`_qb_stakan`, `_qb_shar`), music reuses `MUSIQALAR`.
- 4.1: Topqir bolajon gets a 4th style «Farqni top» (spot the difference; user request 2026-12-14, approved sample).
  `_QbFarqBosqich` (two stacked 1000x640 pictures, 4/5/6 differences, 15 s timer, circles revealed one by one).
  Pictures are composed in code: 6 themes `FQ_MAVZULAR` (`_fq_m_bog` ... `_fq_m_qish`), object catalogue `_FQ_TUR`
  (draw fn, bbox, mutable colours/details/direction), `_fq_juftlik` picks differences by rendering each candidate
  mutation and checking pixel diff (visible, not overlapping). «Aralash» still = cups + balls only.
- 2026-12-09 (before 3.7): user decided new section names — Raqamjon section -> "Raqamli bolajon", Bayroqjon ->
  "Bayroqli bolajon" (GUI labels only), remove Ritmjon entirely, new sections "Tinchlan bolajon" and later
  "Topqir bolajon". Tinchlan bolajon = calming water-maze Shorts; approved draft in
  `hujjatlar/qoralamalar/tinchlan_bolajon_qoralama.py` (own fill-spill water physics `Fizika`, not yet in the app).
  Integration spec (5-step wizard: 50 numbered mazes, 30-70 s length, 15 synthesized calm tracks, uz/en,
  subscribe/like/logo decorations) is in REJA.md.

- 4.2: free Google Gemini option in the AI card (`ai_misollar`, default provider); updater self-test (`--sinov`)
  with automatic rollback; global "⏹ Videoni to'xtatish" header button (all renders go through `_kadr_yoz`,
  which raises `Toxtatildi` when `TOXTAT` is set); `xatolar.log` (`xato_yoz`); numpy audio mixing; Bayroqjon ✓
  drawn as lines (Arial on Windows lacks U+2713); `9:0` gives a friendly ValueError.

- 4.3: Gemini keys may start with `AIza` (classic) or `AQ.` (new Google auth keys) — both accepted; pasted key is
  stripped of whitespace; clearer Gemini 400/401/403 message.

- 4.4: Gemini model auto-discovery (`gemini_model_tanla`: ListModels, prefers newest non-lite `flash` with
  generateContent, skips image/tts/embedding/preview). Empty model or 404 -> auto-pick and retry; the chosen name is
  written back to the GUI field (`GEMINI_TANLANGAN`). `gemini-2.5-flash` returned 404 for the user on 2026-12-17.

- 4.5: Gemini 500/502/503/504 ("high demand") -> wait and retry, then switch to another model (`gemini_model_tanla(kalit, chetla)`); friendly Uzbek message if all are busy.
- 4.6: Tinchlan bolajon styles `TB_USLUBLAR` (klassik / oval / abc), setting `t_uslub`, chosen in wizard step 1.
  New styles: `_SsSahna`, `silliq_video_yarat`, `silliq_youtube`, `SS_MATN` — fine-grid fill-spill order (BFS to the lowest
  reachable supported cell), same-row neighbours rise together, stream head travels before a pool fills.
  `abc` = rectangle maze, 3 cups A/B/C under the maze, winner = first cup reached. Needs numpy (friendly error otherwise).

## Known issues (not fixed yet)
- Bayroqjon: very long country names (e.g. "Sent-Vinsent va Grenadinlar") get a small font on answer buttons;
  Nepal (non-rectangular) shows a frame around its transparent area.
- OpenAI/Gemini API keys are stored in plaintext in `~/.matematika_video.json`.
- Updater downloads and runs code from GitHub without a signature/hash check (only `compile()` + sanity strings).
- Music track synthesis is still pure Python (cached in `raqamjon_kesh/musiqa`); `ovoz_yoz` mixing uses numpy
  when available (since 4.2; app pip-installs numpy in the background, pure-Python fallback must keep working).
- Narrator voices were not tested end-to-end against the Microsoft service from the cloud (needs internet on the PC).

## Next steps (see REJA.md)
- Apply the setup wizard to Raqamjon himoyada too (Raqamjon 3.2 and Bayroqjon 3.4 have it; reuse `tanlov_qur()`)
  (user: "start with Raqamjon, others later").
- Thumbnail style variants, free Gemini as GPT alternative, more heroes/monsters for Raqamlar jangi.
