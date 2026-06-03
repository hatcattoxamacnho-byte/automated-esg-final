# Perbandingan Metode & Evaluasi — Deteksi GRI Disclosure → Section

Dokumen ini membandingkan metode yang kami bangun untuk menemukan tiap GRI
disclosure di laporan keberlanjutan, dan menjelaskan kenapa nilai F1 sangat
bergantung pada **rezim evaluasi** — termasuk perbandingan setara (apple-to-apple)
dengan pipeline berbasis Gemini yang melaporkan ~0,9.

Semua angka adalah **Section F1** pada laporan ESG Cathay 2022–2024, dibandingkan
ground truth di `data/ground_truth_new/<tahun>_appendix.json`.

---

## 1. Task & ground truth (sama untuk semua)

- **Task:** untuk tiap GRI disclosure (mis. `2-9`, `305-1`), prediksi **section**
  mana di laporan yang melaporkannya (nomor halaman diambil dari section map).
- **Ground truth:** **GRI Content Index appendix** milik laporan itu sendiri
  (tabel resmi `kode → corresponding section` yang diterbitkan), yang kami baca
  dan koreksi halamannya.
- **Aturan anti-curang:** halaman appendix GRI Index **dibuang** dari korpus yang
  dicari, supaya metode tidak bisa membaca "kunci jawaban" yang sudah jadi.
- **Metrik:** micro precision / recall / F1 atas pasangan `(disclosure → section)`;
  section dicocokkan lewat key kanonik (nomor bab.section, atau section bernama).

---

## 2. Tiga metode kami (setting jujur: tag GRI inline dibuang, GT penuh)

| Metode | 2024 | 2023 | 2022 | Mean F1 |
|--------|-----:|-----:|-----:|--------:|
| Non-LLM hybrid (BM25 + embedding lokal `bge-base`) | 0,453 | 0,435 | 0,410 | **0,433** |
| RAG + LLM verifier (DeepSeek, kandidat top-k) | 0,495 | 0,480 | 0,451 | **0,475** |
| **Long-context** (DeepSeek 1M, seluruh body sekali jalan) | 0,784 | 0,712 | 0,662 | **0,719** |

Long-context menang karena menghapus **plafon recall retrieval**: retrieval
BM25/embedding hanya memuat section yang benar ~77% (recall@6), jadi RAG (yang
hanya bisa memilih dari kandidat hasil retrieval) terbatas; mengirim seluruh body
membuat model melihat **semua** section.

Model DeepSeek = `deepseek-chat` (seri V3). Sekarang mendukung **konteks 1 juta
token**, jadi laporan ~200K token muat dalam 1 panggilan (tak butuh Gemini; kode
provider-agnostic, bisa juga Gemini/OpenAI lewat env var).

---

## 3. Kenapa F1 berayun tergantung rezim evaluasi

Dua pilihan evaluasi sangat menggeser angka:

1. **Tag GRI inline.** Body laporan menandai section dengan kode GRI
   (mis. "GRI：2-12、2-13…" — 17 halaman body di laporan 2024). Membacanya =
   menyalin label, bukan mendeteksi. Kami **strip** secara default
   (`strip_gri_tags`, hanya membuang daftar `GRI <kode>`, tetap menjaga nama
   "GRI 305:" dan "Table 10-3").
2. **Cakupan ground truth.** GT kami menyimpan **semua** pemetaan appendix
   termasuk kasus sulit (tabel data, "About Cathay FHC", "Message from the
   Chairman", multi-section). Membatasi hanya ke **section bernomor** membuang
   kasus sulit → angka naik.

Long-context DeepSeek lintas rezim (mean F1):

| Rezim | Mean F1 | Precision |
|-------|--------:|----------:|
| **Jujur** — tag dibuang, GT penuh (paling rigor) | **0,719** | 0,70 |
| Tag dipertahankan, GT penuh | 0,877 | 0,94 |
| Tag dipertahankan + GT hanya section bernomor | **0,907** | 0,94 |

Tuning yang membuka recall (precision masih lega di ~0,9): prompt inklusif
multi-section, `max_sections=6`, konteks per-section 25K karakter.

### Uji integritas: PDF yang dibersihkan secara fisik

Angka jujur 0,72 bergantung pada `strip_gri_tags` (membuang anotasi inline saat
ekstraksi) dan `index_range` (mengecualikan halaman GRI-index). Untuk membuktikan
ini sahih (bukan kebocoran sisa), `scripts/clean_reports.py` membuat salinan di
`data/reports_clean/` yang kunci-jawabannya **dihapus fisik dari PDF**: tag
`GRI <kode>` inline di-true-redact, dan halaman GRI Content Index dihapus
(auto-deteksi anchor+grow; cocok persis dengan rentang index ground-truth untuk
2022–2024). Menjalankan ulang DeepSeek long-context pada PDF bersih itu
(`scripts/run_clean_eval.py`, yang me-remap start-page section ke layout baru):

| Tahun | F1 (PDF bersih) | P | R |
|-------|----------------:|--:|--:|
| 2024 | 0,706 | 0,667 | 0,750 |
| 2023 | 0,700 | 0,667 | 0,737 |
| 2022 | 0,702 | 0,708 | 0,697 |
| **Mean** | **0,703** | | |

**0,703 ≈ headline 0,72** (dalam variasi run ±0,04), mengonfirmasi skornya berasal
dari pemahaman konten, bukan sisa teks kunci-jawaban.

---

## 4. Perbandingan antar-provider long-context (biaya + akurasi)

Metode long-context bersifat provider-agnostic (API kompatibel OpenAI). Kami
menjalankan prompt, korpus, dan konfigurasi yang **identik** (`max_sections=6`,
konteks per-section 25K karakter, tag inline dibuang, GT penuh) pada tiga
provider, 2022–2024:

| Provider / model | Mean F1 | Precision | Recall | Biaya (3 laporan) |
|------------------|--------:|----------:|-------:|-------------------|
| **DeepSeek** `deepseek-chat` (1M ctx) | **0,724** | ~0,70 | ~0,76 | ~$0,10 |
| OpenAI `gpt-5.4` (penuh) | 0,547 | 0,46 | 0,67 | gratis* / ~$0,30 |
| OpenAI `gpt-5.4-mini` | 0,514 | 0,40 | 0,73 | gratis* |
| OpenAI `gpt-5-mini` | 0,511 | 0,38 | 0,77 | gratis* / ~$0,28 |
| Gemini `2.5-flash` (free) | ~0,49** | 0,38 | 0,70 | $0 |

\* Dengan **data-sharing** OpenAI aktif, akun dapat kuota gratis harian (2,5 juta
token/hari untuk tier mini termasuk `gpt-5.4-mini`/`gpt-5-mini`; 250K/hari untuk
tier penuh termasuk `gpt-5.4`/`gpt-5`). Run 3-laporan kami memakai ~350K token
input + ~3K output, jadi run mini efektif **$0**; tarif berbayar ~$0,28
(`gpt-5-mini` @ $0,75/$4,50 per 1M).
\*\* Free tier Gemini kena rate-limit: hanya 2022 selesai (F1 0,49); 2024/2023
balik kosong (429) → bukan angka 3-tahun yang adil.

**Pemakaian OpenAI terukur:** ~119K token input/tahun (seluruh body muat dalam 1
batch), ~800–1600 token output/tahun. Dengan `reasoning_effort` low/minimal,
token reasoning ~0, menekan biaya.

### Varian model DeepSeek (deepseek-chat vs v4-flash vs v4-pro)

API DeepSeek kini mendaftarkan dua model eksplisit, `deepseek-v4-flash` dan
`deepseek-v4-pro` (keduanya konteks 1M). Nama `deepseek-chat` yang kami pakai di
produksi adalah alias terpisah dan, pada task ini, skornya **lebih tinggi**
daripada memanggil v4-flash langsung. Config jujur yang sama, mean section F1
3-tahun:

| Model DeepSeek | Mean F1 | Kecepatan (3thn) | Catatan |
|----------------|--------:|------------------|---------|
| **`deepseek-chat`** (alias produksi) | **0,68–0,72** | ~77 dtk | cepat, non-thinking, JSON tak terpotong — **pilihan kami** |
| `deepseek-v4-flash` (eksplisit) | 0,611 | ~211 dtk | lebih rendah dari alias |
| `deepseek-v4-pro` | n/a (tak andal) | ~1065 dtk+ | **model thinking**: ~5–14× lebih lambat & token reasoning-nya melampaui budget output → JSON terpotong (recall anjlok di 2/3 tahun) — tidak sepadan di sini |

Harga (per 1M token, cache-miss): v4-flash $0,14 in / $0,28 out;
v4-pro $0,435 in / $0,87 out (~3,1× lebih mahal). `deepseek-chat` paling akurat
**sekaligus** tercepat, jadi kami pertahankan (override lewat env `LLM_MODEL`).
F1 antar-run bervariasi ~±0,04 pada temperature 0 (nondeterminisme LLM).

### Kenapa OpenAI kalah di sini — soal precision, bukan modelnya

Semua model OpenAI (mini *maupun* penuh) menunjukkan pola sama: **recall tinggi,
precision rendah** — ia memetakan tiap disclosure ke *lebih banyak* section
daripada yang diakui appendix (FP 44–77/tahun), sedangkan DeepSeek jauh lebih
selektif (precision 0,66–0,72 vs 0,40–0,46). Dua lever yang kami uji nyaris tak
menggeser:

| Eksperimen OpenAI | Mean F1 |
|-------------------|--------:|
| `gpt-5.4-mini`, `max_sections=6` (baseline) | 0,514 |
| `gpt-5.4-mini`, `max_sections=3` (lever precision) | 0,530 |
| `gpt-5.4` penuh, `max_sections=6` (lever model) | 0,547 |

Mempersempit `max_sections` atau naik ke model penuh masing-masing hanya menambah
~0,02–0,03 dan tak pernah menutup gap ~0,17 ke DeepSeek — jadi ini **karakter
model** (pemetaan terlalu inklusif vs appendix), bukan artefak tuning.

**Intinya:** untuk task ini **DeepSeek paling akurat sekaligus paling murah**.
Nilai jual OpenAI di sini adalah **gratis** (kuota harian) dan **recall tertinggi**
(berguna jika ingin kumpulan kandidat untuk ditinjau manusia); chat OpenAI jalan
lewat `chat.completions` (API `responses` yang lebih baru opsional). Jalankan
dengan `python scripts/run_section_eval.py --longcontext --openai`
(set `OPENAI_API_KEY`; model default `gpt-5.4-mini`).

---

## 5. Perbandingan dengan pipeline Gemini eksternal (lapor ~0,9)

Sebuah proyek pembanding memakai Gemini dengan pipeline berlapis (retrieval
vector-DB → query expansion → validasi berbasis aturan → Gemini verifier) dan
melaporkan ~0,9 F1. Kami memeriksa kodenya:

- **Sumber ground truth SAMA** — dibangun dari tabel GRI appendix yang sama, jadi
  bukan GT karangan AI / sirkular.
- **Framing per-section** (section → daftar kode disclosure) — kebalikan (transpose)
  dari kami; secara matematis micro-F1 setara untuk himpunan pasangan yang sama.
- **Perbedaan yang menaikkan angkanya (bukan karena model):**
  1. **GT lebih kecil & bersih** — hanya disclosure yang cocok ke section
     *bernomor* yang disimpan (2024: 34 pasang vs 70 milik kami); kasus
     About/Message/tabel-saja dibuang → set ujian lebih mudah.
  2. **Tag GRI inline tidak di-strip** — retrieval & Gemini mereka membaca teks
     halaman beserta tag-nya (kebocoran label yang sama yang kami buang).
  3. **Standard-scope filtering** — prediksi dibatasi ke GRI standard yang berlaku
     untuk tahun laporan, memangkas false positive (retrieval mentah mereka
     memprediksi ~659 dengan precision 0,04; filtering inilah yang menaikkannya).
  4. **Tuning berlapis yang berat** pada laporan-laporan ini.

**Setara (apple-to-apple):** pada rezim yang sama (tag dipertahankan + GT hanya
section bernomor), long-context **DeepSeek** kami mencapai **F1 ≈ 0,91** — menyamai
~0,9 itu. Jadi selisihnya ada di **setup evaluasi**, bukan Gemini-vs-DeepSeek.

---

## 6. Kesimpulan

- **Hasil headline (jujur): F1 ≈ 0,72** untuk DeepSeek long-context dengan tag
  inline dibuang dan ground truth penuh yang lebih sulit.
- Angka "~0,9" bisa dicapai, tapi sensitif terhadap (a) kebocoran tag GRI,
  (b) cakupan ground truth, (c) scope/stage filtering — metode kami juga mencapai
  ~0,91 pada rezim tersebut.
- **Pilihan model (DeepSeek vs Gemini) BUKAN faktor pembeda** untuk task ini; yang
  menentukan adalah **arsitektur** (long-context vs retrieval yang terbatas plafon)
  dan **protokol evaluasi**.
- **Di antara provider long-context, DeepSeek terbaik *sekaligus* termurah**
  (0,72 @ ~$0,10); OpenAI `gpt-5.4`/`gpt-5.4-mini` mentok ~0,51–0,55 (over-predict
  → precision rendah) tapi **gratis** lewat kuota harian dan recall tertinggi;
  free tier Gemini kena rate-limit. Lihat §4.

Reproduksi perbandingan rezim: `scripts/compare_eval_regimes.py`; angka per-metode
(jujur): `python scripts/run_section_eval.py [--llm | --longcontext]`.
