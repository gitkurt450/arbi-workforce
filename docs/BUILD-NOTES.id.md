# Catatan Pembangunan (Bahasa Indonesia)

> Dokumen ini adalah catatan pembangunan berurutan selama project dikerjakan.
> Untuk gambaran umum berbahasa Inggris, lihat [README.md](../README.md).
> Untuk katalog bug beserta perbaikannya, lihat
> [ENGINEERING-LOG.md](../ENGINEERING-LOG.md).

---

# Helios Platform — dbt

Project dbt yang mengubah **24 CSV dataset Helios asli** menjadi **11 tabel star
schema** yang dikonsumsi Semantic Layer → ML → Evidence Engine → Digital Twin →
aplikasi Streamlit.

Ini bukan latihan terpisah: **inilah fondasi data project Anda.**

Status verifikasi: `dbt build` → **77 PASS, 0 ERROR** (25 model + 52 tes) ·
kontrak Semantic Layer **16/16 metrik berjalan**.

---

## 1. Posisinya dalam rantai project

```
data/  24 CSV asli  (4.000 karyawan · 25.896 skill · 11.030 review)
   │
   ├─ scripts/load_raw.py ──▶ 24 tabel raw_*          ← LAPISAN RAW (EL)
   │
   ├─ models/staging/     ──▶ 12 view stg_*           ← DIBERSIHKAN
   │
   └─ models/marts/       ──▶ 11 tabel star schema    ← SIAP PAKAI
                                   │
                                   ▼
                    Semantic Layer (16 metrik)
                                   ▼
                    BigQuery ML (5 model) → prediction store
                                   ▼
                    Evidence Engine → Digital Twin → Decision Intelligence
                                   ▼
                            Streamlit
```

**Sebelas tabel yang dihasilkan** (persis yang dituntut `semantic.py`):

| Dimensi | Fakta |
|---|---|
| `dim_employee` · `dim_department` | `fact_attrition` · `fact_workforce_snapshot` |
| `dim_location` · `dim_date` | `fact_recruitment_funnel` · `fact_learning` |
| | `fact_compensation` · `fact_engagement` · `fact_succession` |

---

## 2. Cara menjalankan

```bash
# 1) lingkungan
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2) koneksi
cp profiles.example.yml profiles.yml
export DBT_PROFILES_DIR=$(pwd)       # Windows: $env:DBT_PROFILES_DIR = $PWD

# 3) muat data mentah (24 CSV → tabel raw_*)
python scripts/load_raw.py

# 4) bangun staging + mart + jalankan semua tes
dbt build

#    CATATAN: jangan pakai `dbt build --select staging` — lihat bagian 6.6.
#    Bila ingin memeriksa staging dulu: dbt run --select staging

# 5) buktikan mart memenuhi kontrak Semantic Layer
python scripts/verifikasi_kontrak.py                 # DuckDB lokal
python scripts/verifikasi_kontrak.py --target prod   # BigQuery
```

Keluaran yang diharapkan:

```
dbt build   →  Done. PASS=77 WARN=0 ERROR=0
verifikasi  →  16/16 metrik berjalan. KONTRAK TERPENUHI
```

---

## 3. Angka yang dihasilkan (terverifikasi)

| Metrik | Nilai | Keterangan |
|---|---|---|
| `headcount` | **3.360** | karyawan aktif — sesuai angka headline platform |
| `voluntary_attrition` | **0,131** | 441 pengunduran diri sukarela ÷ 3.360 aktif |
| `open_vacancies` (Hired) | 316 | dari funnel rekrutmen |
| `succession_coverage` | 1,0 | seluruh peran target punya kandidat siap |
| departemen | 17 | dari 22 unit organisasi |
| negara | 4 | Singapura, AS, Belanda, Jerman |
| tren headcount | 12 kuartal | Q2-22 (3.278) → Q1-25 (3.360) |

---

## 4. ⚠️ Temuan penting: penyebut `voluntary_attrition`

Saat membangun ini, ditemukan **ketidakcocokan pada definisi metrik di
Semantic Layer**. Rumus yang ada sekarang:

```sql
-- backend/data_platform/semantic.py
"voluntary_attrition":
    "SELECT ROUND(SUM(exits)*1.0/(SELECT COUNT(*) FROM dim_employee),3) ..."
```

`dim_employee` berisi **semua** karyawan (4.000), termasuk yang sudah keluar —
sebagaimana mestinya sebuah dimensi, agar analisis historis tetap benar.
Akibatnya rumus di atas menghasilkan:

```
441 / 4.000 = 0,110      ← bukan angka yang dimaksud
441 / 3.360 = 0,131      ← angka headline platform (karyawan AKTIF)
```

**Perbaikan satu baris** yang perlu diterapkan di `semantic.py`:

```sql
"SELECT ROUND(SUM(exits)*1.0/
   (SELECT COUNT(*) FROM dim_employee WHERE is_active),3) AS value
 FROM fact_attrition"
```

Ini persis jenis kesalahan yang dibahas di Modul A3 (soal penyebut) dan modul
Semantic Layer: rumusnya benar secara sintaks, hasilnya valid, tetapi menjawab
pertanyaan yang **berbeda** — dan tidak ada error yang muncul.

`scripts/verifikasi_kontrak.py` sudah memakai versi yang diperbaiki.

---

## 5. Keputusan desain yang perlu Anda ketahui

### 5.1 `dim_employee` memuat karyawan yang sudah keluar

**Keputusan:** 4.000 baris (semua), bukan 3.360 (hanya aktif).

**Alasan:** dimensi harus memuat seluruh entitas agar fakta historis bisa
di-join dengan benar. Bila hanya berisi karyawan aktif, analisis "attrition
tahun lalu per departemen" akan kehilangan justru orang-orang yang keluar.
Penyaringan aktif dilakukan di metrik (`WHERE is_active`), bukan di dimensi.

### 5.2 `is_high_risk` adalah heuristik, bukan prediksi

**Definisi saat ini:** karyawan aktif yang engagement-nya di kuartil terbawah
**dan** dibayar di bawah pasar → **153 orang**.

**Ini bukan hasil model ML.** Platform menyebut angka 527 yang berasal dari
model attrition (BigQuery ML). Kolom ini adalah **penanda sementara** agar
lapisan atas punya sesuatu untuk dibaca sebelum prediction store tersedia.

Setelah Anda menjalankan Panduan 5 Model ML, ganti sumbernya ke tabel
`prediction_attrition`. Angkanya akan berubah — dan itu memang seharusnya.

### 5.3 Atribut terlindungi tidak diambil

Kolom `gender` dan `age` ada di `employees.csv` tetapi **sengaja tidak
disertakan** di `stg_employees`. Keduanya hanya boleh dipakai untuk
**mengevaluasi bias**, tidak boleh masuk ke fitur model atau keputusan
kepegawaian. Bila Anda memerlukannya untuk analisis keadilan, buat model
terpisah dengan akses terbatas.

### 5.4 `dim_date` dibatasi 12 kuartal

Tanggal masuk karyawan terlama mundur sampai 1995. Tanpa pembatasan, kalender
menghasilkan 120 kuartal yang sebagian besar kosong. Jendela analisis
ditetapkan 12 kuartal terakhir sampai `2025-01-01` (variabel di `dim_date.sql`).

### 5.5 Grain dijaga di staging, bukan di mart

Tiga sumber punya banyak baris per karyawan (`compensation` 10.614,
`engagement_survey` 11.030, `performance_reviews` 11.030). Semuanya diringkas
ke **satu baris per karyawan** di lapisan staging memakai
`QUALIFY ROW_NUMBER() ... = 1`.

Tanpa ini, join di mart menyebabkan **fan-out** dan seluruh agregasi menggelembung.
Tes `assert_tidak_ada_fanout_mart.sql` menjaga agar hal itu tidak terjadi.

---

## 6. Tes kualitas (52 tes)

**Tes bawaan** — `unique`, `not_null`, dan `relationships` pada semua kunci
dimensi dan fakta (integritas referensial).

**Tes kustom** — 4 tes di `tests/`:

| File | Yang diuji |
|---|---|
| `assert_headcount_konsisten.sql` | headcount dari `dim_employee`, `dim_department`, dan `dim_location` harus sama |
| `assert_tidak_ada_fanout_mart.sql` | jumlah baris `dim_employee` = `stg_employees` |
| `assert_rasio_dalam_rentang.sql` | semua kolom rasio berada di [0, 1] |
| `assert_funnel_menurun.sql` | funnel rekrutmen harus menurun antar tahap |

> Tes kustom lulus bila query **tidak mengembalikan baris**. Polanya: tulis
> query yang mencari data yang SALAH.

---


### 6.1 Menjalankan sebagian project (`--select`)

Perintah `dbt build --select staging` akan **gagal** dengan pesan:

```
Catalog Error: Table with name dim_employee does not exist!
```

**Ini bukan kesalahan Anda.** Tes `assert_tidak_ada_fanout_mart` membandingkan
`stg_employees` dengan `dim_employee`. Karena `stg_employees` termasuk dalam
pilihan `staging`, dbt ikut menyertakan tes itu — padahal `dim_employee` (mart)
belum dibangun. Perilaku ini disebut *indirect selection*: secara default dbt
menyertakan sebuah tes bila **salah satu** tabel yang dirujuknya terpilih.

Tiga cara menanganinya (ketiganya sudah diuji):

| Perintah | Hasil |
|---|---|
| `dbt build` | **77 PASS** — paling sederhana, bangun semuanya |
| `dbt run --select staging` | **12 PASS** — model staging saja, tanpa tes |
| `dbt build --select staging --indirect-selection=cautious` | **23 PASS** — hanya tes yang SEMUA induknya terpilih |

Urutan yang disarankan saat belajar:

```bash
dbt run --select staging      # periksa staging dulu
dbt build                     # lalu bangun semuanya + 77 tes
```

### 6.2 Peringatan deprecation di dbt 1.12

Bila memakai dbt 1.12 atau lebih baru, format lama tes `relationships`
memunculkan peringatan:

```
[WARNING][MissingArgumentsPropertyInGenericTestDeprecation]
Arguments to generic tests should be nested under the `arguments` property.
```

Project ini **sudah memakai format baru**, sehingga peringatan itu tidak muncul:

```yaml
- relationships:
    arguments:                       # <- format dbt 1.12
      to: ref('dim_department')
      field: department_key
```

Format ini terverifikasi bekerja di dbt **1.11 maupun 1.12**.

## 7. Berpindah ke BigQuery

Model tidak perlu diubah. Langkahnya:

1. Muat 24 CSV ke dataset BigQuery sebagai tabel `raw_*`
   (`bq load`, atau adaptasi `scripts/load_raw.py`).
2. `pip install dbt-bigquery`
3. Aktifkan blok `prod:` di `profiles.yml`, isi project/dataset/kredensial.
4. `dbt build --target prod`

`_sources.yml` memakai `schema: "{{ target.schema }}"` sehingga otomatis
mengikuti target yang aktif.

**Catatan portabilitas:** beberapa fungsi dipakai di sini karena didukung
DuckDB **dan** BigQuery: `QUALIFY`, `COUNT(*) FILTER (WHERE ...)`,
`APPROX_QUANTILE`. Yang perlu disesuaikan bila pindah:
`date_diff`, `generate_series`, dan `median()` — padanannya ada di BigQuery
dengan nama sedikit berbeda.

---

## 8. Struktur file

```
helios_platform_dbt/
├── README.md
├── dbt_project.yml
├── profiles.example.yml
├── requirements.txt · .gitignore
│
├── data/                          24 CSV dataset Helios asli
│
├── scripts/
│   ├── load_raw.py                24 CSV → tabel raw_* (lapisan RAW)
│   └── verifikasi_kontrak.py      uji 16 metrik Semantic Layer
│
├── models/
│   ├── staging/                   12 model + _sources.yml + _schema.yml
│   │   stg_employees · stg_organizations · stg_compensation
│   │   stg_engagement · stg_performance · stg_learning · stg_skills
│   │   stg_applications · stg_hires · stg_job_roles
│   │   stg_career_paths · stg_risk_factors
│   │
│   └── marts/                     11 tabel + 2 intermediate + _schema.yml
│       int_department_key · int_location_key
│       dim_employee · dim_department · dim_location · dim_date
│       fact_attrition · fact_workforce_snapshot · fact_recruitment_funnel
│       fact_learning · fact_compensation · fact_engagement · fact_succession
│
└── tests/                         4 tes kustom
```

---

## 9. Latihan yang disarankan

1. **Rusak dengan sengaja.** Hapus `QUALIFY ... = 1` dari `stg_compensation.sql`
   lalu `dbt build`. Tes fan-out akan gagal, dan `avg_salary` akan berubah —
   inilah gunanya menjaga grain di staging.

2. **Telusuri satu angka.** Ambil `voluntary_attrition = 0,131`. Telusuri mundur:
   metrik → `fact_attrition` → `stg_employees` → `raw_employees` →
   `employees.csv`. Anda harus bisa menunjuk 441 baris yang menyebabkannya.

3. **Lihat silsilahnya.** `dbt docs generate && dbt docs serve`, lalu telusuri
   dari CSV sampai mart.

4. **Ganti heuristik dengan ML.** Setelah menjalankan Panduan 5 Model ML,
   ubah `is_high_risk` di `dim_employee.sql` agar membaca dari
   `prediction_attrition`.

---

## 10. Catatan jujur

- **Diverifikasi dengan DuckDB**, bukan BigQuery. Struktur dan SQL dirancang
  portabel, tetapi jalur BigQuery perlu Anda verifikasi sendiri.
- **`fact_succession` memakai definisi coverage yang sederhana** (1 bila ada
  minimal satu kandidat siap). Definisi yang lebih ketat — misalnya menuntut
  dua kandidat siap untuk peran kritis — bisa Anda sesuaikan; itu keputusan
  kebijakan, bukan teknis.
- **`enps` adalah proxy**, dihitung dari ambang skor engagement (≥80 promoter,
  ≤60 detractor). eNPS sungguhan memakai pertanyaan survei khusus yang tidak
  ada di dataset ini.
- **`compa_ratio` memakai median perusahaan sebagai acuan**, bukan data pasar
  eksternal. Untuk pemakaian nyata, acuannya harus survei gaji pasar.
- **Belum memakai incremental & snapshot.** Keduanya dibahas di Modul B2;
  untuk dataset sebesar ini (25 ribu baris) belum diperlukan.

## 11. Tabel tambahan untuk lapisan ML

Selain 11 tabel inti, project ini menghasilkan **3 tabel lagi** yang dibutuhkan
model Quality of Hire dan Skill Gap:

| Tabel | Grain | Dipakai model |
|---|---|---|
| `dim_skill` | satu skill | Skill Gap (bobot kritikalitas) |
| `fact_skill_gap` | satu karyawan per skill dituntut | Skill Gap |
| `fact_hire_quality` | satu perekrutan | Quality of Hire |

**Angka yang dihasilkan (terverifikasi):**

- `fact_skill_gap`: 19.244 baris · 3.360 karyawan · total weighted gap **8.798**
- Gap terbesar: Generative AI (Critical, 1.059) · Stakeholder Management (850) · Python (534)
- `fact_hire_quality`: 196 perekrutan · rata-rata QoH 59,1 · 87 good hire

**Catatan penting tentang `fact_hire_quality`:** tabel ini sengaja memisahkan
FITUR PRA-HIRE (experience, skor wawancara, sumber rekrut — yang diketahui saat
keputusan rekrut) dari LABEL PASCA-HIRE (`quality_of_hire_score` — baru diketahui
setelah bekerja). Pemisahan ini mencegah **kebocoran data**: memasukkan informasi
pasca-hire sebagai fitur akan membuat model tampak sangat akurat tetapi tidak
berguna di dunia nyata.

Dengan ketiga tabel ini, **kelima model ML siap dijalankan** (terverifikasi).

## 12. Lapisan 2 — BigQuery ML

Folder `ml/` berisi SQL siap-jalan untuk membangun lapisan prediktif:

| File | Isi |
|---|---|
| `ml/01_feature_tables.sql` | 3 tabel fitur |
| `ml/02_train_models.sql` | melatih 4 model |
| `ml/03_evaluate.sql` | evaluasi (periksa, jangan lewati) |
| `ml/04_prediction_store.sql` | 6 tabel prediksi |
| `ml/05_verifikasi.sql` | verifikasi + evaluasi keadilan |

Penjelasan lengkap tiap langkah: **`Panduan_5_Model_ML.docx`**.
Petunjuk ringkas: `ml/README.md`.

## 13. Lapisan 3 — Semantic Layer

Folder `backend/` berisi lapisan semantik: **satu-satunya tempat SQL metrik ditulis**.
Repository, service, Evidence Engine, dan UI memanggil metrik lewat nama —
tidak pernah menulis SQL sendiri.

```
backend/
├── config/settings.py            # konfigurasi dari environment variable
├── data_platform/
│   ├── connection.py             # DuckDB atau BigQuery (BQ_ENABLED=1)
│   └── semantic.py               # 24 metrik + metadata governance
├── exceptions.py
└── tests/test_semantic.py        # 14 tes
```

### Menjalankan

```bash
# verifikasi seluruh metrik
python scripts/verifikasi_semantic.py                  # DuckDB lokal
python scripts/verifikasi_semantic.py --target prod    # BigQuery

# lihat katalog metrik + metadata
python scripts/verifikasi_semantic.py --katalog

# tes — WAJIB pakai `python -m pytest`, bukan `pytest`
python -m pytest backend/tests/ -v
```

> **Penting di Windows:** perintah `pytest` sering resolve ke Python sistem,
> bukan ke virtual environment — sehingga `duckdb` tidak ditemukan meski
> `(.venv)` aktif. `python -m pytest` selalu memakai Python yang sedang aktif.
>
> Tes yang membutuhkan database akan **dilewati** (bukan gagal) bila DuckDB
> tidak tersedia. Delapan tes struktur tetap berjalan.

### 24 metrik: 16 dari mart + 8 dari prediction store

| Sumber | Contoh |
|---|---|
| **Mart** (Lapisan 1) | `headcount` · `voluntary_attrition` · `attrition_by_department` · `succession_coverage` |
| **Prediction store** (Lapisan 2) | `attrition_risk_avg` · `high_risk_count_ml` · `skill_gap_total` · `headcount_forecast` · `quality_of_hire_avg` |

### Empat perbaikan dari versi sebelumnya

**1. Nama tabel terkualifikasi.** SQL memakai placeholder `{p}` yang diisi
sesuai mesin: kosong untuk DuckDB, `` `project.dataset`. `` untuk BigQuery.
Tanpa ini, metrik gagal di BigQuery dengan `Table not found`.

**2. Penyebut `voluntary_attrition` diperbaiki.** Versi lama membagi dengan
seluruh `dim_employee` (4.000 termasuk yang sudah keluar) → 0,110. Kini
dibatasi karyawan aktif (3.360) → **0,131**, sesuai angka headline.

**3. Sintaks portabel.** `FILTER (WHERE ...)` diganti `CASE WHEN` —
BigQuery tidak mendukung klausa FILTER. Ada tes otomatis yang menjaga ini.

**4. Metadata governance.** Setiap metrik kini punya `description`, `grain`,
`additivity`, `source`, dan `catatan`. Inilah yang membedakan semantic layer
dari sekadar kamus SQL — dan yang mencegah metrik dipakai salah.

Contoh metadata yang mencegah kesalahan:

```
attrition_by_department
    grain: departemen · aditif: non-additive
    catatan: JANGAN dirata-ratakan untuk angka perusahaan —
             gunakan SUM(exits)/SUM(headcount aktif).
```

## 14. Lapisan 4 — Repository & Service

```
backend/
├── repositories/repositories.py   # 7 repository domain
├── services/services.py           # 5 service: komposisi + cache + validasi
├── data_platform/
│   ├── cache.py                   # TTL cache
│   └── validation.py              # menolak nilai mustahil
└── tests/test_services.py         # 27 tes (13 tanpa database)
```

### Menjalankan

```bash
python scripts/demo_services.py                  # DuckDB lokal
python scripts/demo_services.py --target prod    # BigQuery
python -m pytest backend/tests/ -v
```

### Apa yang ditambahkan di atas Semantic Layer

**1. Komposisi.** `executive.kpi()` mengambil tujuh metrik dalam satu panggilan.
Sebelumnya UI harus tahu nama tiap metrik dan memanggilnya satu per satu.

**2. Caching.** Terbukti: panggilan pertama **1.818 ms**, panggilan kedua
**0,0 ms**. BigQuery menagih per byte — cache menghemat biaya nyata, bukan
hanya waktu.

**3. Validasi.** Nilai mustahil ditolak sebelum sampai ke pengguna:
attrition di luar [0,1], headcount nol, seri kosong.

**4. Wawasan turunan.** Dihitung sekali di service, bukan diulang di tiap halaman:

| Wawasan | Contoh dari data Anda |
|---|---|
| Proporsi berisiko | 369 / 3.360 = **11,0%** |
| Konversi antar tahap funnel | Applied → Hired = **4,0%** |
| Kebocoran funnel terbesar | tahap **Hired** (hanya 34% lolos dari Offered) |
| Prioritas reskilling | peringkat skill menurut total gap |

### Tahan banting terhadap prediction store

Metrik dari Lapisan 2 bersifat **opsional**. Bila belum ada, service tetap
berjalan dan mengembalikan `None` untuk metrik itu — bukan gagal total.
Ini penting: pengembangan lokal sering dilakukan sebelum model dilatih.

```
total_skill_gap        (tidak tersedia)
kualitas_rekrutan      (tidak tersedia)
headcount              3360              <- metrik mart tetap jalan
```

### Rantai lengkap sekarang

```
BigQuery mart + prediction store
        ↓  connection.py      (satu-satunya tempat query dieksekusi)
        ↓  semantic.py        (satu-satunya tempat SQL metrik ditulis)
        ↓  repositories.py    (metrik → konsep domain)
        ↓  services.py        (komposisi + cache + validasi + wawasan)
        ↓  Evidence Engine · Digital Twin · Streamlit
```

Setiap lapisan hanya boleh memanggil lapisan tepat di bawahnya. UI tidak akan
pernah melihat SQL, dan tidak perlu tahu apakah datanya dari DuckDB atau BigQuery.

## 15. Lapisan 5 — Evidence Engine

```
backend/evidence/
├── evidence.py      # Evidence & EvidencePackage + validasi
└── engine.py        # klasifikasi maksud + perakit bukti
backend/tests/test_evidence.py   # 23 tes
```

### Menjalankan

```bash
python scripts/demo_evidence.py
python scripts/demo_evidence.py --target prod
python scripts/demo_evidence.py --tanya "Skill apa yang perlu dilatih?" --prompt
python -m pytest backend/tests/ -v
```

### Gagasan intinya

Angka mentah tidak cukup untuk mengambil keputusan. "Attrition 13,1%" bermakna
hanya bila disertai: dari mana asalnya, pada grain apa, dan **apa yang TIDAK
boleh dilakukan dengannya**.

`Evidence` membungkus angka bersama seluruh konteks itu. `EvidencePackage`
mengumpulkan beberapa bukti menjadi satu berkas tervalidasi.

### Contoh keluaran

```
TANYA : Di mana funnel rekrutmen kita bocor?
MAKSUD: rekrutmen · keyakinan 0.9 · lapisan mart, turunan

  E1   Funnel rekrutmen = [Applied=7978, Screened=4037, ...]
       sumber: recruitment_funnel (mart) · grain: tahap funnel · aditif: non-additive
  E3   Tahap dengan kebocoran terbesar = Hired (34% lolos)
       sumber: funnel_turunan (turunan)

  PERINGATAN PEMAKAIAN:
    ! JANGAN dijumlahkan antar tahap — kandidat yang sama melewati
      beberapa tahap dan akan terhitung berkali-kali.

  SUMBER TIDAK TERSEDIA:
    - quality_of_hire_avg (prediction store belum ada)
```

### Empat prinsip yang dijaga

**1. LLM tidak pernah menyentuh database.** Ia hanya menerima paket bukti yang
sudah dirakit dan divalidasi. Ada tes yang membuktikan prompt tidak memuat SQL.

**2. Setiap angka membawa sitasinya.** Format `[E1: voluntary_attrition · mart]`
memungkinkan setiap kalimat jawaban ditelusuri ke sumbernya — dan halusinasi
terdeteksi, karena angka yang tidak ada di paket berarti dikarang.

**3. Peringatan pemakaian naik otomatis.** Catatan `additivity` dari Semantic
Layer mengalir ke paket bukti dan masuk ke prompt LLM. Rantai governance-nya
utuh dari definisi metrik sampai kalimat jawaban.

**4. Paket pincang terlihat pincang.** Sumber yang tidak tersedia dicatat, bukan
disembunyikan, dan skor keyakinan turun. Tanpa ini, jawaban berbasis setengah
bukti akan terlihat sama meyakinkannya dengan jawaban lengkap.

### Klasifikasi maksud

Delapan maksud dikenali dari kata kunci: `retensi` · `perencanaan` ·
`rekrutmen` · `skill` · `organisasi` · `suksesi` · `kompensasi` · `ikhtisar`.

Aturannya sengaja eksplisit dan dapat dibaca — bukan model tersembunyi. Untuk
sistem yang keputusannya harus dipertanggungjawabkan, aturan terbuka lebih
mudah diaudit daripada klasifikasi berbasis LLM.

## 16. Lapisan 6 — Decision Intelligence & Digital Twin

```
backend/decision/
├── decision.py       # bukti → opsi keputusan (A/B/C) + asumsi
└── digital_twin.py   # simulasi skenario deterministik
backend/tests/test_decision.py   # 21 tes
```

### Menjalankan

```bash
python scripts/demo_decision.py
python scripts/demo_decision.py --target prod
python -m pytest backend/tests/ -v
```

### Batas yang dijaga: opsi, bukan prediksi

Lapisan ini **tidak** memprediksi hasil intervensi. Ia menyusun opsi beserta
ASUMSI yang dinyatakan terbuka, lalu menghitung konsekuensinya bila asumsi itu
benar.

| | |
|---|---|
| **Prediksi** (tidak dilakukan) | "menaikkan gaji 5% akan menurunkan attrition 2 poin" |
| **Opsi** (yang dilakukan) | "JIKA attrition turun 2 poin (asumsi, keyakinan 55%), maka headcount setahun lagi 3.303 alih-alih 3.236" |

Yang pertama mengklaim pengetahuan yang tidak kita punya. Yang kedua jujur —
dan lebih berguna, karena asumsinya bisa diperdebatkan dan diganti.

### Setiap opsi wajib menyatakan asumsinya

```
[B] Perbaikan struktural pada unit terburuk    keyakinan 40%
    ASUMSI:
      - Kesehatan organisasi rendah berkontribusi pada attrition
        (dasar: korelasi health-turnover di data ini hanya 0,006 —
         hubungan itu TIDAK terlihat; keyakinan 30%)
    catatan: asumsi pertama LEMAH pada data ini. Bila diambil,
             perlakukan sebagai eksperimen, bukan solusi pasti.
```

Ada tes yang menolak opsi tanpa asumsi, dan tes yang memastikan opsi
berasumsi lemah mendapat keyakinan lebih rendah.

### Digital Twin — temuan struktural dari data Anda

```
Keadaan: headcount 3.360 · attrition 13,1% · keluar 440/tahun · rekrut 316/tahun

  Skenario                    headcount   selisih   attrition
  Tanpa intervensi                3.236      -124      13,1%
  Retensi berhasil sedang         3.303       -57      11,1%
  Retensi berhasil kuat           3.370       +10       9,1%
  Rekrutmen ditingkatkan 30%      3.331       -29      13,1%
  Attrition memburuk              3.169      -191      15,1%

  ! Perekrutan (316/tahun) lebih kecil daripada yang keluar (440/tahun)
    — defisit 124 orang per tahun bahkan tanpa perubahan apa pun.
```

Simulasi mengungkap **defisit struktural**: Helios kehilangan 440 orang per
tahun tetapi hanya merekrut 316. Ini konsisten dengan tren historis yang
tercatat (3.600 → 3.360), sehingga garis dasarnya dapat dipercaya.

Yang juga terlihat: menaikkan rekrutmen 30% (+95 orang) memberi dampak lebih
kecil daripada menurunkan attrition 2 poin (+67 orang yang bertahan) — karena
mencegah kepergian lebih murah daripada mengganti.

### Analisis sensitivitas

```
  perubahan attrition    headcount setahun lagi
        -4%                     3.370
        -2%                     3.303
        +0%                     3.236  <- tanpa intervensi
        +2%                     3.169
```

Rentang lebih jujur daripada satu angka: ia memperlihatkan seberapa besar
hasil bergantung pada asumsi yang belum tentu benar.

### Simulasi bersifat deterministik — dan itu disengaja

Rumusnya sederhana dan dapat diperiksa manual. Model yang rumit akan terasa
lebih meyakinkan tanpa benar-benar lebih benar. Yang tidak pasti di sini adalah
**asumsinya**, bukan perhitungannya — karena itu asumsi selalu ditampilkan
bersama hasilnya, dan ada tes yang memastikan simulasi menghasilkan keluaran
identik untuk masukan yang sama.

## 17. Lapisan 4 — Knowledge Graph

```
backend/knowledge/graph.py       # graf in-process (NetworkX)
backend/tests/test_graph.py      # 17 tes
scripts/demo_graph.py
```

### Menjalankan

```bash
python scripts/demo_graph.py
python scripts/demo_graph.py --target prod
python scripts/demo_graph.py --peran JR005
```

### Graf dari data nyata Anda

| Node | Jumlah | Edge | Jumlah |
|---|---|---|---|
| Karyawan | 4.000 | Karyawan →PUNYA_SKILL→ Skill | 25.896 |
| Peran | 70 | Karyawan →DI_DEPARTEMEN→ Departemen | 4.000 |
| Skill | 27 | Karyawan →MELAPOR_KE→ Karyawan | 3.999 |
| Departemen | 17 | Peran →MENUNTUT→ Skill | 430 |
| | | Peran →JALUR_KE→ Peran | 59 |

**4.114 node · 38.384 edge**, dibangun dalam 0,2 detik. Tidak ada data karangan.

### Yang dijawab graf, sulit dengan SQL

| Pertanyaan | Jalur |
|---|---|
| Siapa bisa menggantikan peran X, skill apa yang kurang? | Peran →MENUNTUT→ Skill ←PUNYA_SKILL← Karyawan |
| Manajer mana rentang kendalinya menyimpang? | traversal MELAPOR_KE |
| Berapa tingkat hierarki organisasi? | penelusuran rekursif ke atas |
| Siapa titik kegagalan tunggal? | kelangkaan skill × kritikalitas |

### Temuan dari data Anda

```
Kedalaman hierarki: 7 tingkat

Rentang kendali menyimpang:
  EMP03627: 89 bawahan langsung, sementara 90% manajer lain
            memiliki 2 atau kurang (median 1)

Skill dengan pemegang paling sedikit:
  Java                    114    Frontend Engineering    125
  Prompt Engineering      143    Data Visualization      201
```

### NetworkX, bukan Neo4j

Graf ini 4.100 node dan 38.000 edge — muat di memori, dibangun ulang dalam
hitungan detik. Neo4j menambah server yang harus dipasang, diamankan, dan
dirawat tanpa memberi kemampuan tambahan pada skala ini. Neo4j baru masuk akal
bila graf tumbuh ke jutaan node atau diakses banyak aplikasi sekaligus.

### Kelangkaan diukur RELATIF

Versi pertama memakai ambang tetap ("skill dengan kurang dari 30 pemegang").
Pada data nyata, skill terlangka dipegang **114 orang** — sehingga ambang itu
menyaring habis semuanya dan hasilnya selalu kosong.

Kini ambang diturunkan dari persentil sebaran. Ini pelajaran yang sama dengan
perbaikan `org_risk` di Lapisan 2: **ambang harus datang dari data, bukan
ditebak**. Ada tes regresi yang menjaganya.

### Graf sebagai sumber bukti ke-9

Evidence Engine kini mengenali lapisan `graph` di samping `mart`, `ml`, dan
`turunan`. Pertanyaan tentang suksesi menghasilkan paket bukti campuran:

```
E1 [mart ] Cakupan suksesi keseluruhan      = 1.0
E2 [mart ] Cakupan suksesi per peran        = 59 item
E3 [graph] Manajer rentang kendali menyimpang = 1 item
E4 [graph] Kedalaman hierarki organisasi    = 7
E5 [graph] Karyawan pemegang skill terlangka = 5 item
```

## 18. Perluasan Mart — Perencanaan Strategis & Perbaikan Metrik

Audit menemukan **6 dari 24 CSV belum tersentuh sama sekali** — dan justru yang
paling strategis. Perluasan ini menggarapnya.

### Tujuh mart baru

| Tabel | Isi |
|---|---|
| `fact_workforce_demand` | Rencana kebutuhan tenaga kerja per peran per tahun |
| `fact_hiring_plan` | Kebutuhan rekrutmen vs kapasitas historis |
| `fact_role_hiring_need` | Posisi baru per peran, dengan konteks headcount |
| `fact_future_skill_readiness` | Kesiapan terhadap tuntutan skill MASA DEPAN |
| `fact_job_requisition` | Lowongan sungguhan, dengan prioritas dan umur |
| `fact_internal_mobility` | Promosi & transfer per tahun |
| `fact_talent_pool` | Kandidat eksternal vs gap internal → arahan bangun/beli |

Plus seed `kurs_mata_uang` sebagai asumsi terbuka untuk lapisan biaya.

`dbt build`: **96 → 127 PASS**. Metrik: **24 → 33**.

### Temuan: rencana rekrutmen 3-4x di atas kapasitas

| Tahun | Posisi baru | Penggantian | Total butuh | Kapasitas historis | Tahun kapasitas |
|---|---|---|---|---|---|
| 2025 | 478 | 370 | 848 | 261 | **3,25x** |
| 2026 | 577 | 370 | 947 | 261 | **3,63x** |
| 2027 | 702 | 370 | 1.072 | 261 | **4,11x** |

Rencana tenaga kerja Helios menuntut kapasitas rekrutmen 3-4 kali lipat dari
yang pernah dicapai. Ini temuan yang tidak mungkin muncul sebelum sisi
permintaan digarap.

### Temuan: kesiapan skill masa depan sangat rendah

| Skill | Kepentingan | Dituntut | Menguasai | Kesiapan |
|---|---|---|---|---|
| Automation / RPA | High | 3.046 | 230 | **7,6%** |
| AI Governance | Critical | 3.027 | 236 | **7,8%** |
| Generative AI | Critical | 3.121 | 481 | **15,4%** |

Berbeda dari `skill_gap_by_skill` yang mengukur tuntutan SEKARANG, metrik ini
memakai `future_skill_requirements`.

### Bug yang ditemukan: `open_vacancies` salah nama

```
Definisi lama : MAX(CASE WHEN stage='Hired' ...) = 316
Yang dihitung : perekrutan SELESAI, bukan lowongan terbuka
Lowongan nyata: 59 terbuka (26 prioritas High, rata-rata umur 352 hari)
```

Kesalahan ini sudah menyebar ke Evidence Engine dan Decision Intelligence.
Perbaikan: metrik lama diganti nama menjadi `completed_hires` (sesuai yang
benar-benar dihitung), dan ditambahkan `open_requisitions` yang benar.

### Dua kesalahan saya yang tertangkap saat menguji

**1. Salah menafsirkan `required_headcount`.** Versi pertama membandingkannya
dengan total karyawan aktif, lalu menyimpulkan "kelebihan 2.882 orang".
Pemeriksaan sebaran menunjukkan angka rencana hanya 1-35 per peran sementara
karyawan nyata 4-201 — artinya itu **posisi tambahan**, bukan total.
Pembingkaian diperbaiki menjadi rencana rekrutmen.

**2. Ambang bangun-beli salah kalibrasi.** Versi pertama memakai ambang tetap
(>= 50 kandidat) padahal seluruh skill punya 153-230 kandidat, sehingga semua
jatuh ke satu kategori. Diganti dengan persentil sebaran — kini terbagi
merata 8/8/8.

Ini kali ketiga pelajaran yang sama muncul: **ambang harus datang dari data,
bukan ditebak.** Sebelumnya terjadi pada `org_risk` (Lapisan 2) dan kelangkaan
skill (Knowledge Graph).

### Regresi portabilitas — dan penjagaan barunya

Perluasan mart ini sempat **gagal di BigQuery** meski lolos di DuckDB. Tiga
model memakai `FILTER (WHERE ...)` dan `approx_quantile` — sintaks khas DuckDB.

```
Syntax error: Expected ")" but got "(" at [36:25]
  fact_hiring_plan · fact_future_skill_readiness · fact_talent_pool
```

Ironisnya, semantic layer SUDAH punya tes yang melarang `FILTER (WHERE ...)` —
tetapi model dbt tidak dijaga apa pun.

**Perbaikan:** `backend/tests/test_portabilitas.py` kini memindai seluruh file
`.sql` di `models/` dan menolak delapan pola yang hanya didukung DuckDB:

| Pola terlarang | Pengganti portabel |
|---|---|
| `FILTER (WHERE ...)` | `countif(x)` atau `count(distinct case when ... end)` |
| `try_cast(...)` | `{{ cast_aman(kolom, tipe) }}` |
| `approx_quantile(...)` | `{{ persentil(kolom, p) }}` |
| `median(...)` | `{{ median_dari(kolom) }}` |
| `as double)` | `{{ tipe_pecahan() }}` |
| `date_diff('...')` | `{{ selisih_hari(awal, akhir) }}` |
| `date_trunc('...')` | `{{ awal_kuartal(tanggal) }}` |
| `unnest(generate_series(...))` | `{{ deret_kuartal(...) }}` |

Tes ini terbukti menangkap: menyisipkan `FILTER` kembali langsung menggagalkan
suite. Aturan portabilitas kini ditegakkan mesin, bukan sekadar niat baik.

### Tes yang tahu kapan harus dilewati

Tes yang membutuhkan database lokal sebelumnya hanya memeriksa apakah file
`helios.duckdb` **ada**. Padahal file itu bisa ada tetapi **usang** — dibangun
sebelum model baru ditambahkan. Akibatnya tes GAGAL dengan pesan membingungkan:

```
CatalogException: Table with name dim_skill does not exist!
```

Padahal yang benar adalah **dilewati** — memang belum ada yang bisa diuji.

`backend/tests/conftest.py` kini memeriksa keberadaan **tabel yang dibutuhkan**,
bukan sekadar keberadaan file:

```python
butuh_db = butuh_tabel("dim_skill", "stg_employee_skills", "stg_job_roles")
```

Hasilnya, pesan skip langsung memberi tahu cara memperbaikinya:

```
SKIPPED: database lokal belum siap. Jalankan:
    python scripts/load_raw.py && dbt build
(tabel yang dibutuhkan: dim_skill, stg_employee_skills, stg_job_roles)
```

| Kondisi | Hasil |
|---|---|
| Database lokal lengkap | **98 passed** |
| Database lokal belum/usang | **87 passed, 11 skipped** — bukan gagal |

Catatan: bila Anda bekerja langsung ke BigQuery (`--target prod`), database
lokal memang tidak diperlukan. Sebelas tes itu dilewati, dan 87 tes struktur
tetap berjalan.

## 19. Lapisan Biaya — dari jumlah orang menjadi angka rupiah

```
seeds/kurs_mata_uang.csv      # kurs — ASUMSI TERBUKA
seeds/asumsi_biaya.csv        # 4 parameter biaya — ASUMSI TERBUKA
models/marts/
├── dim_kurs.sql
├── fact_payroll.sql              # payroll per departemen, dikonversi EUR
├── fact_attrition_cost.sql       # biaya pengunduran diri
└── fact_budget_projection.sql    # proyeksi anggaran dari rencana rekrutmen
backend/tests/test_biaya.py       # 8 tes
```

`dbt build`: **127 → 146 PASS**. Metrik: **33 → 39**. Tes backend: **98 → 106**.

### Mengapa konversi mata uang wajib

Data kompensasi memakai **tiga mata uang**:

| Mata uang | Karyawan | Gaji |
|---|---|---|
| SGD | 1.251 | 172,9 jt |
| EUR | 1.311 | 126,8 jt |
| USD | 798 | 90,7 jt |

Menjumlahkannya langsung menghasilkan **EUR 436,3 juta** — angka yang **tidak
sah** karena mencampur tiga satuan berbeda. Setelah konversi: **EUR 367,8 juta**.
Selisihnya **EUR 68,5 juta (16%)**.

Ada tes regresi yang membandingkan keduanya, dan tes yang menolak bila ada mata
uang di data kompensasi yang tidak punya kurs — tanpa itu, konversi akan
diam-diam membuang baris.

### Seluruh asumsi dinyatakan terbuka

`seeds/asumsi_biaya.csv` — tidak satu pun angka ini terukur di data sumber:

| Parameter | Nilai | Keyakinan | Dasar |
|---|---|---|---|
| Biaya penggantian | 75% gaji tahunan | sedang | Rentang lazim industri 50–200% |
| Biaya rekrut per orang | EUR 8.500 | rendah | Iklan + agen + waktu perekrut |
| Biaya pelatihan per jam | EUR 45 | rendah | Penyelenggaraan per peserta |
| Produktivitas hilang | 3 bulan | sedang | Lama sampai pengganti produktif |

Ada tes yang **menolak asumsi tanpa dasar** dan memastikan setiap parameter
menyatakan bahwa nilainya tidak terukur di data.

### Hasilnya: biaya attrition EUR 46,9 juta

| Departemen | Keluar | Penggantian | Rekrut | Produktivitas | Total |
|---|---|---|---|---|---|
| Project Delivery | 46 | 3,34 jt | 0,39 jt | 1,11 jt | **4,85 jt** |
| Cloud & Infrastructure | 45 | 3,13 jt | 0,38 jt | 1,04 jt | **4,56 jt** |

**Total: 441 pengunduran diri = EUR 46,9 juta — 12,8% dari payroll.**

### Digital Twin kini berbicara rupiah

```
Skenario                    headcount   biaya attrition     penghematan
Tanpa intervensi                3.236        46.900.318              +0
Retensi -2 poin                 3.303        39.739.964      +7.160.354
Retensi -4 poin                 3.370        32.579.610     +14.320.708
Memburuk +2 poin                3.169        54.060.672      -7.160.354
```

Inilah yang mengubah rekomendasi dari abstrak menjadi dapat diputuskan.
"Turunkan attrition 2 poin" sulit dinilai; **"hemat EUR 7,2 juta per tahun"**
bisa dibandingkan dengan biaya intervensinya.

### Proyeksi anggaran

| Tahun | Posisi baru | Payroll sekarang | Tambahan | Biaya rekrut | Proyeksi |
|---|---|---|---|---|---|
| 2025 | 478 | 367,8 jt | 46,9 jt | 7,2 jt | **414,7 jt** |
| 2027 | 702 | 367,8 jt | 68,9 jt | 9,1 jt | **436,6 jt** |

Batasan yang harus disadari: memakai gaji rata-rata organisasi saat ini, tanpa
memperhitungkan kenaikan gaji, inflasi, atau perbedaan gaji antar peran.

### Turun kelas dengan anggun

Bila lapisan biaya belum dibangun, `KeadaanSekarang` memakai nilai biaya nol
dan Digital Twin melewatkan perhitungan biaya — simulasi headcount tetap
berjalan. Ada tes khusus untuk perilaku ini.

### Syarat lewati yang menurunkan sendiri

Penambahan tabel biaya sempat menggagalkan satu tes lokal: `test_semua_metrik_mart_berjalan`
menjalankan **seluruh** metrik mart, tetapi syarat lewatinya hanya memeriksa dua
tabel lama. Database lokal yang belum punya tabel biaya pun tetap dicoba,
lalu gagal.

Ini kelemahan yang akan terulang setiap kali mart baru ditambahkan. Perbaikannya:
syarat lewati kini **menurunkan sendiri** daftar tabel dari SQL metriknya.

```python
def tabel_yang_dirujuk(*nama_metrik):
    """Kumpulkan tabel yang dirujuk metrik, dengan membaca SQL-nya."""
    for nama in (nama_metrik or METRICS):
        tabel |= set(re.findall(r"\{p\}(\w+)", METRICS[nama].sql))
    return tabel

@butuh_semua_mart()          # memeriksa SELURUH tabel mart otomatis
def test_semua_metrik_mart_berjalan(sl): ...
```

Pesannya pun menyebutkan tabel mana yang kurang:

```
SKIPPED: database lokal belum lengkap. Jalankan:
    python scripts/load_raw.py && dbt build
(tabel yang belum ada: fact_attrition_cost, fact_budget_projection, fact_payroll)
```

| Kondisi database lokal | Hasil |
|---|---|
| Lengkap | **106 passed** |
| Sebagian (tanpa tabel biaya) | **102 passed, 4 skipped** |
| Tidak ada | **92 passed, 14 skipped** |

Tidak ada lagi kegagalan yang sebenarnya hanya berarti "belum ada yang bisa diuji".

## 20. Lineage & Data Quality — menjawab "angka ini dari mana?"

```
backend/governance/
├── lineage.py    # metrik → mart → staging → raw → berkas CSV
└── quality.py    # hasil tes dbt, kesegaran, cakupan
backend/tests/test_governance.py   # 16 tes
scripts/demo_governance.py
```

`dbt build` tetap 146 PASS. Tes backend: **106 → 122**.

### Menjalankan

```bash
python scripts/demo_governance.py
python scripts/demo_governance.py --metrik total_payroll_eur
python scripts/demo_governance.py --dampak stg_employees
```

### Silsilah sampai berkas asal

```
[metrik]       voluntary_attrition
  └─ [mart]         fact_attrition
    └─ [staging]      stg_employees
      └─ [raw]          raw_employees
        └─ [berkas]       data/employees.csv
    └─ [staging]      stg_organizations
      └─ [raw]          raw_organizations
        └─ [berkas]       data/organizations.csv
```

Untuk metrik biaya, silsilah **menandai seed sebagai asumsi**:

```
[metrik]       total_payroll_eur
  └─ [mart]         fact_payroll
    └─ [mart]         dim_kurs
      └─ [staging]      stg_kurs
        └─ [seed]         kurs_mata_uang
          └─ [berkas]       seeds/kurs_mata_uang.csv
```

Ini penting: pembaca langsung melihat bahwa angka payroll bergantung pada
kurs yang **ditetapkan manual**, bukan diukur.

### Status kualitas dari artefak dbt

```
Build terakhir : 2026-07-20T18:59:41  (0.1 jam lalu)
Model          : 51 sukses, 0 gagal
Tes            : 93 lulus, 0 gagal
Cakupan tes    : 59% tabel punya minimal satu tes
```

**Temuan: 21 tabel belum punya tes** — sebagian besar model staging dan
intermediate. Cakupan 59% ini sendiri adalah informasi yang berguna, dan
tidak akan terlihat tanpa modul ini.

### Analisis dampak

```
Bila stg_employees berubah, 13 model hilir terpengaruh:
  dim_employee · dim_location · fact_attrition · fact_attrition_cost
  fact_compensation · fact_engagement · fact_future_skill_readiness
  fact_hiring_plan · fact_payroll · fact_skill_gap · ...
```

Pertanyaan ini harus dijawab **sebelum** mengubah sebuah model — dan mustahil
dijawab tanpa grafik ketergantungan.

### Drill-down: angka menjadi baris

Lima metrik kunci kini menyediakan `sql_rincian`:

| Metrik | Data dasar |
|---|---|
| `voluntary_attrition` | **441 baris** karyawan yang benar-benar keluar |
| `high_risk_count` | daftar karyawan berisiko + skornya |
| `open_requisitions` | 59 lowongan + umur & prioritas |
| `total_payroll_eur` | payroll per departemen |
| `attrition_cost_total` | rincian biaya per departemen |

Angka tanpa cara memeriksanya menuntut kepercayaan buta. Dengan drill-down,
"attrition 13,1%" dapat ditelusuri sampai ke 441 orang yang mendasarinya.

### Provenance ikut ke Evidence Engine

Setiap bukti kini membawa asal-usulnya:

```
E1 Rasio pengunduran diri sukarela
   nilai    : 0.131
   kualitas : 13 tes lulus pada 2 tabel sumber
   berasal  : data/employees.csv, data/engagement_survey.csv, ...
   drill-down tersedia: True
```

Status kualitas juga masuk ke prompt LLM, sehingga lapisan penalaran tahu
seberapa layak sebuah angka dipercaya.

### Tidak ada yang dipelihara terpisah

Seluruh informasi dibaca dari **artefak yang sudah dihasilkan dbt**
(`target/manifest.json` dan `target/run_results.json`). Dengan begitu silsilah
dan status kualitas selalu mencerminkan build terakhir — tidak bisa basi tanpa
ketahuan, dan tidak ada dokumentasi terpisah yang harus disinkronkan.

Ketiadaan artefak pun ditangani dengan anggun: `_provenance()` dibungkus
try/except sehingga perakitan bukti tetap berjalan, hanya tanpa informasi
silsilah. Ada tes khusus untuk perilaku ini.

## 21. LLM Gateway — jawaban naratif yang divalidasi

```
backend/reasoning/
├── gateway.py     # abstraksi penyedia: mock · ollama
└── validator.py   # deteksi halusinasi terhadap paket bukti
backend/tests/test_reasoning.py   # 23 tes
scripts/demo_llm.py
```

Tes backend: **122 → 145**.

### Menjalankan

```bash
python scripts/demo_llm.py                        # mode mock, tanpa setup apa pun
python scripts/demo_llm.py --uji-halusinasi       # bukti validator bekerja
python scripts/demo_llm.py --prompt               # lihat prompt yang dikirim
python scripts/demo_llm.py --provider ollama      # jawaban naratif
```

### Bagian terpentingnya bukan pemanggilan model

Karena LLM **hanya** menerima EvidencePackage, setiap angka di jawabannya
harus dapat ditemukan di paket itu. Angka yang tidak ada berarti dikarang —
dan itu dapat dideteksi secara mekanis.

```
[DITERIMA] Jujur — seluruh angka dari bukti
[DITOLAK ] Halusinasi — angka dikarang
           angka dikarang: 24,7%, 892, 19,3%
[DITOLAK ] Halusinasi — sitasi tidak ada
           sitasi E99 tidak ada di paket bukti
[DITOLAK ] Tanpa sitasi — tidak dapat ditelusuri
```

Inilah yang membedakan sistem yang dapat dipertanggungjawabkan dari sistem
yang sekadar menempelkan LLM di atas basis data: **bukan berharap model tidak
berhalusinasi, melainkan memeriksa apakah ia berhalusinasi.**

### Tiga pemeriksaan

| Pemeriksaan | Menolak bila |
|---|---|
| **Sitasi** | menyebut `[E#]` yang tidak ada, atau tidak menyitir sama sekali |
| **Angka** | ada angka yang tidak dapat ditelusuri ke nilai bukti |
| **Larangan** | ukuran non-additive tampak dijumlah atau dirata-ratakan |

Toleransi 2% menampung pembulatan; rasio 0,131 sah disebut "13,1%"; bilangan
kecil dan tahun diabaikan; bagian "Perlu diperhatikan" tidak divalidasi karena
mengutip metadata, bukan menyatakan klaim.

### Mode mock berguna sungguhan

Mode bawaan `mock` menyusun jawaban **secara deterministik dari bukti**, tanpa
LLM apa pun. Bukan sekadar tempelan — bagi banyak pertanyaan, ringkasan
terstruktur sudah cukup, dan ia punya keunggulan yang tidak dimiliki LLM mana
pun: **tidak mungkin berhalusinasi**, karena setiap angka disalin langsung
dari paket bukti.

Platform karena itu berjalan penuh tanpa menyiapkan apa pun.

### Ollama untuk jawaban naratif

```bash
ollama serve
ollama pull llama3.1
export LLM_PROVIDER=ollama       # Windows: $env:LLM_PROVIDER="ollama"
python scripts/demo_llm.py --provider ollama
```

Gratis, dan data tidak keluar dari mesin Anda. Bila Ollama tidak berjalan,
gateway **turun kelas ke mock** dan mencatat alasannya — permintaan tidak
pernah gagal total. Ada tes khusus untuk perilaku ini.

### Dua bug yang tertangkap saat menguji

**1. Normalisasi angka salah.** Pola pemisah ribuan `\d{1,3}\.\d{3}` ikut
mencocoki desimal: `0.157` dibaca sebagai **157**, sehingga validator menolak
angka yang sebenarnya ada di bukti. Diperbaiki menjadi `[1-9]\d{0,2}\.\d{3}`
— bagian depan tidak boleh nol. Ada tes regresi khusus.

**2. Bagian peringatan ikut divalidasi.** Kutipan metadata seperti "memakai
seluruh 4.000 karyawan menghasilkan 0,110" berisi angka yang memang tidak ada
di bukti — tetapi itu kutipan, bukan klaim. Bagian setelah "Perlu
diperhatikan:" kini dikecualikan.

### Satu aturan yang saya perketat

Jawaban **tanpa sitasi sama sekali** semula hanya diberi peringatan. Untuk
sistem yang seluruh nilainya pada ketertelusuran, itu terlalu longgar —
pembaca tidak punya cara memeriksa dari mana angkanya berasal. Kini ditolak.

## 22. Kurs periodik — dikunci per periode, bukan harian

```
seeds/kurs_mata_uang.csv       # riwayat kurs per periode
models/marts/dim_kurs.sql      # memilih periode aktif
scripts/perbarui_kurs.py       # ambil dari ECB, tambahkan periode baru
backend/tests/test_kurs.py     # 14 tes
```

Tes backend: **145 → 159**.

### Mengapa periodik, bukan real-time

Kurs harian membuat angka payroll **berubah setiap hari** tanpa ada perubahan
pada data tenaga kerja — laporan bulan lalu tidak lagi dapat direproduksi.

Praktik lazim pelaporan adalah mengunci satu kurs untuk seluruh periode,
biasanya rata-rata bulan sebelumnya. Itu memberi kestabilan sekaligus tetap
mengikuti pasar.

### Periode dinyatakan eksplisit

```bash
dbt build                                    # periode TERBARU yang tersedia
dbt build --vars 'periode_kurs: 2024-11'     # periode tertentu
```

Terverifikasi — periode berbeda menghasilkan angka berbeda, dan masing-masing
dapat direproduksi:

| Periode | SGD | USD | Total payroll |
|---|---|---|---|
| 2024-11 | 0,6950 | 0,9280 | **EUR 369.551.410** |
| 2024-12 | 0,6900 | 0,9200 | **EUR 367.771.509** |

### Memperbarui kurs

```bash
python scripts/perbarui_kurs.py --periode 2025-01 --dry-run
python scripts/perbarui_kurs.py --periode 2025-01
dbt build --vars 'periode_kurs: 2025-01'
```

Skrip mengambil kurs **rata-rata satu bulan** dari Frankfurter (data European
Central Bank, tanpa kunci API), lalu **menambahkannya sebagai periode baru**.

Tiga penjagaan:

| Penjagaan | Perilaku |
|---|---|
| Periode sudah ada | ditolak, kecuali `--timpa` dinyatakan eksplisit |
| Perubahan > 10% | ditandai `PERIKSA` untuk ditinjau manusia |
| Jaringan gagal | gagal terang-terangan; `--mock` untuk kurs cadangan |

Penjagaan pertama yang terpenting: **mengubah periode lama akan membuat
laporan lama tidak dapat direproduksi**, jadi harus disengaja.

### Dua hal yang tertangkap saat menguji

**1. Fan-out di `dim_kurs`.** Versi pertama menuliskan
`select '<periode>' as periode_aktif from stg_kurs` tanpa agregasi — satu baris
per baris seed (6), lalu `cross join` menggandakan hasilnya enam kali lipat.

**Tes `unique` pada `dim_kurs.currency` yang menangkapnya** — persis fungsi
tes semacam itu. Diperbaiki dengan `max()`.

**2. Pengambilan kurs tidak dapat diuji dari lingkungan pembuatan.** API
Frankfurter terblokir dari sandbox tempat kode ini disusun, sehingga fungsi
`ambil_kurs()` **belum pernah dijalankan terhadap API sungguhan**.

Yang sudah diuji: perhitungan rentang bulan (termasuk kabisat dan pergantian
tahun), pembentukan baris seed, seluruh penjagaan, dan mode `--mock`. Yang
belum: pemanggilan HTTP dan bentuk respons API. Jalankan `--dry-run` lebih
dulu saat pertama memakainya.

### Dua kegagalan saat dipakai sungguhan — dan perbaikannya

**1. Seed CRLF menggagalkan SELURUH build.**

```
Invalid Input Error: Error when sniffing file kurs_mata_uang.csv
It was not possible to automatically detect the CSV parsing dialect
```

Modul `csv` Python menulis akhir baris CRLF secara bawaan. Setelah melewati
transfer ke Windows, akhir baris menjadi ganda dan DuckDB gagal mengenali
dialek CSV — sehingga `dbt build` gagal di **langkah seed**, jauh sebelum
menyentuh model kurs.

Diperbaiki dengan `newline="\n"` dan `lineterminator="\n"`. Teks sumber juga
dibersihkan dari koma agar tidak menghasilkan field terkutip.

Tiga tes penjagaan ditambahkan — salah satunya menolak seed yang memuat
`\r\n`, terbukti menangkap saat sengaja dikembalikan ke CRLF.

**2. API menolak dengan HTTP 403.**

Frankfurter menolak permintaan tanpa `User-Agent`. Ditambahkan, beserta pesan
gagal yang menyebutkan tiga pilihan: isi manual, pakai `--mock`, atau tunjuk
penyedia lain.

Perlu ditegaskan: pengambilan kurs **tetap belum teruji terhadap API
sungguhan** — sandbox tempat kode ini disusun memblokir domainnya. Yang sudah
teruji adalah seluruh logika di sekitarnya.

### Kegagalan ketiga: arah kurs terbalik

Saat dijalankan terhadap API sungguhan, penjagaan >10% berbunyi:

```
SGD      0.6900 ->   1.4095  (+104.28%)
       PERIKSA: perubahan lebih dari 10%
```

Frankfurter mengembalikan **1 EUR = 1,4095 SGD**. Tetapi kolom `kurs_ke_eur`
dipakai sebagai `gaji × kurs`, sehingga yang dibutuhkan adalah
**1 SGD = 0,7095 EUR** — kebalikannya.

Memakai angka yang salah arah akan membuat gaji Singapura tampak **dua kali
lipat**, bukan 0,7 kali. Total payroll akan melonjak sekitar EUR 100 juta
tanpa ada yang berubah pada data.

**Tiga perbaikan:**

**1. Pembalikan** — `kurs_ke_eur = 1 / rata_rata_api`, dengan komentar yang
menjelaskan arahnya agar tidak terulang.

**2. Penjagaan yang benar-benar bekerja.** Versi pertama memeriksa rentang
0,3–3,0. Uji saya sendiri menunjukkan itu **tidak cukup**: SGD 1,4095 lolos
rentang tersebut. Yang mengungkap kekeliruan adalah **membandingkan dengan
periode sebelumnya** — mata uang utama tidak bergerak 104% dalam sebulan.

Kini perubahan >15% **ditolak**, bukan sekadar diperingatkan:

```
Perubahan kurs melampaui batas wajar (15% dari periode 2024-12):
  SGD: 0.6900 -> 1.4095 (+104.3%)

Penyebab paling lazim: ARAH KURS TERBALIK — pastikan nilainya
menyatakan berapa EUR untuk 1 unit mata uang asing.

Bila memang benar, jalankan ulang dengan --paksa.
```

**3. Tes arah** — menolak seed yang memuat kurs SGD atau USD di atas 1,0.

### Penulisan CSV kini manual

Modul `csv` menambahkan pengutipan dan akhir baris menurut aturannya sendiri;
keduanya sempat membuat DuckDB gagal mengenali dialek CSV — dan kegagalan itu
menghentikan **seluruh** `dbt build` di langkah seed.

Kini seed ditulis sebagai byte langsung, lalu **dibaca kembali untuk
diverifikasi** bahwa tidak ada `\r` maupun tanda kutip.

## 23. Deret waktu — melihat tren, bukan hanya potret

```
models/staging/stg_engagement_riwayat.sql   # SELURUH tahun survei
models/marts/
├── fact_attrition_monthly.sql       # organisasi, bulanan
├── fact_attrition_quarterly.sql     # departemen, kuartalan
├── fact_engagement_yearly.sql       # departemen per tahun
└── fact_compensation_yearly.sql     # perkembangan gaji
```

`dbt build`: **146 → 163 PASS**. Metrik: **39 → 45**.

### Masalah yang diselesaikan

Sebelumnya hanya **4 dari 13 mart** punya dimensi waktu. Sisanya potret satu
titik (2025-01-01). Filter tahun global akan menyesatkan — seolah bisa melihat
"attrition Q2 2024" padahal datanya tidak mendukung.

Padahal data sumbernya **mampu** — hanya dibuang demi menjaga grain.
`stg_engagement` menyimpan survei terakhir saja, membuang dua dari tiga tahun.

### Granularitas mengikuti volume, bukan keinginan

| Tingkat | Granularitas | Alasan |
|---|---|---|
| Organisasi | **bulanan** | rata-rata 13,3 keluar/bulan — cukup untuk deteksi dini |
| Departemen | **kuartalan** | bulanan menghasilkan **49% sel kosong**, rata-rata 1,52/sel |

Departemen yang naik dari 1 ke 2 pengunduran diri tampak +100% — itu derau,
bukan sinyal. Karena itu bulanan hanya di tingkat organisasi.

Kolom `volume_terlalu_kecil` menandai sel dengan kurang dari 3 pengunduran
diri, dan metrik `attrition_quarterly_by_department` mengecualikannya.

### Yang langsung terlihat setelah ditambahkan

**Attrition bulanan** — memuncak lalu menurun, pola yang sebelumnya tak terlihat:

```
2024-04  17 keluar   4,75% disetahunkan
2024-05  16          5,36%
2024-06  18          5,85%   <- puncak
2024-09  11          4,56%
2024-12  10          3,55%
```

Memakai **rata-rata bergerak 3 bulan** untuk meredam derau tanpa menghilangkan
sinyal.

**Tren keterikatan** — tiga tahun, sebelumnya sama sekali tak terlihat:

| Tahun | Responden | Rata-rata | eNPS |
|---|---|---|---|
| 2022 | 3.675 | 60,1 | −42 |
| 2023 | 3.770 | 60,4 | −41 |
| 2024 | 3.585 | 61,0 | −39 |

**Perkembangan gaji** — rata-rata EUR 80.115 (2022) → EUR 93.903 (2025).

### Dua keputusan yang perlu dijelaskan

**1. Kurs sama untuk seluruh tahun.** `fact_compensation_yearly` memakai kurs
periode aktif untuk semua tahun. Disengaja: perubahan yang terlihat berasal
dari **gaji**, bukan dari pergerakan kurs. Bila memakai kurs masing-masing
tahun, kenaikan gaji dan pelemahan mata uang akan tercampur.

**2. Cakupan 2022 tipis.** Hanya 394 karyawan punya catatan kompensasi berlaku
pada 2022. Dinyatakan di metadata metrik agar tidak ditafsirkan sebagai
penurunan headcount.

### Tes portabilitas bekerja lagi

`fact_attrition_monthly` sempat memakai `date_trunc('month', ...)` — sintaks
DuckDB yang gagal di BigQuery. Tes portabilitas menangkapnya sebelum sempat
dijalankan ke produksi.

Macro `awal_bulan()` ditambahkan, dan daftar macro wajib di tes diperbarui
menjadi sembilan.

### Celah penjagaan portabilitas: folder `tests/` luput

Dua tes kustom deret waktu gagal di BigQuery meski lolos di DuckDB:

```
Type not found: varchar at [14:43]
Aggregations of aggregations are not allowed at [18:12]
```

**Penyebab pertama:** BigQuery tidak mengenal tipe `VARCHAR` — hanya `STRING`.

**Penyebab kedua:** alias `sum(responden) as responden` membuat
`having sum(responden)` merujuk ke alias yang sudah teragregasi, sehingga
menjadi `sum(sum(...))`. DuckDB memaafkannya; BigQuery tidak.

**Celahnya:** `test_portabilitas.py` hanya memindai `models/`. Tes kustom di
`tests/` tidak pernah diperiksa — padahal ia juga SQL yang dijalankan dbt.

Kini pemindaian mencakup **kedua folder**, dan pola `as varchar)` ditambahkan
ke daftar terlarang. Ada pula tes yang memastikan pemindaian benar-benar
mencakup `tests/`, agar celah ini tidak terbuka lagi.

Ini kali keempat penjagaan portabilitas menangkap sesuatu — dan kali pertama
ia menangkap **kelemahan pada dirinya sendiri**.

