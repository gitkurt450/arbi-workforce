# Lapisan 2 — BigQuery ML

Skrip SQL untuk membangun lapisan prediktif di atas mart Anda.
Penjelasan lengkap tiap langkah ada di **`Panduan_5_Model_ML.docx`**.

## Prasyarat

```bash
dbt build --target prod              # HARUS 96 PASS, 0 ERROR
python scripts/verifikasi_kontrak.py --target prod   # HARUS 16/16
```

## Urutan menjalankan

| File | Isi | Perkiraan waktu |
|---|---|---|
| `01_feature_tables.sql` | 3 tabel fitur | detik |
| `02_train_models.sql` | melatih 4 model | 1–3 menit |
| `03_evaluate.sql` | periksa metrik | detik |
| `04_prediction_store.sql` | 6 tabel prediksi | detik |
| `05_verifikasi.sql` | verifikasi + evaluasi bias | detik |

**Cara menjalankan** — pilih salah satu:

### A. Runner Python (disarankan, jalan di semua OS)

```bash
pip install google-cloud-bigquery

python ml/run_ml.py --dry-run      # lihat rencana dulu
python ml/run_ml.py 01             # satu tahap
python ml/run_ml.py 01 02 03       # beberapa tahap
python ml/run_ml.py                # semua tahap
```

Runner melaporkan hasil per-statement, jadi Anda tahu persis bagian mana yang
gagal — dan menampilkan hasil query (evaluasi model, verifikasi) langsung di
terminal.

### B. BigQuery Console

Salin isi file ke SQL editor, jalankan per blok. Paling nyaman untuk membaca
hasil evaluasi model.

### C. CLI `bq`

```bash
# macOS / Linux
bq query --use_legacy_sql=false < ml/01_feature_tables.sql

# Windows PowerShell — operator `<` TIDAK didukung, gunakan:
Get-Content ml/01_feature_tables.sql | bq query --use_legacy_sql=false
```

## Yang harus Anda periksa, bukan lewati

**Setelah `03_evaluate.sql`:**

- **Attrition** — lihat `recall` dan `roc_auc`, **bukan** `accuracy`.
  Dengan 11% label positif, menebak "tidak keluar" terus sudah 89% akurat.
- **Quality of Hire** — bila `r2_score` sangat tinggi, **curigai kebocoran data**
  lebih dulu. Dengan hanya 196 baris, itu juga bisa berarti overfitting.
- **Forecast** — selang kepercayaan akan lebar. Itu wajar dengan 12 titik data,
  dan harus dilaporkan apa adanya.

**Setelah `05_verifikasi.sql`:** jalankan query evaluasi keadilan dan catat
hasilnya. Ini bukan formalitas — sistem HR umumnya masuk kategori berisiko
tinggi dalam kerangka regulasi.

## Setelah selesai

Ganti heuristik `is_high_risk` di mart agar membaca dari model:

```sql
-- di models/marts/dim_employee.sql, ganti blok heuristik menjadi:
--   left join prediction_attrition p using (employee_key)
--   ... p.attrition_risk > 0.5 as is_high_risk
```

Angkanya akan berubah dari ~155 (heuristik) menjadi hasil model — dan itu
memang seharusnya.

## Catatan jujur

SQL di folder ini **belum dijalankan di BigQuery** oleh penulisnya (tidak ada
akses cloud dari lingkungan pembuatan). Yang sudah diverifikasi: seluruh tabel
sumber ada dengan kolom yang tepat, dan semua query fitur berjalan di DuckDB
atas mart yang sama. Sintaks BQML mengikuti dokumentasi resmi.

Bila ada error, kirim pesannya — polanya biasanya mudah dikenali.

## Temuan dari eksekusi nyata (Juli 2026)

Setelah dijalankan di BigQuery dengan data sungguhan, ada satu koreksi penting.

### Organization Risk: dari model menjadi aturan

Versi terlatih menghasilkan skor **sempurna** — precision, recall, accuracy,
dan roc_auc semuanya **1,0**. Itu bukan keberhasilan, melainkan **target leakage**:

```
label at_risk = health < median(health)
fitur         = ..., health, ...          <- health ada di KEDUANYA
```

Model hanya menghafal ambang 60,1. Membuang `health` dari fitur pun tidak cukup:
`engagement` berkorelasi **0,76** dengannya dan `enps` **0,66**. Sementara
`turnover` justru hampir tidak berkorelasi (**0,006**) — artinya pada 17
departemen ini memang tidak ada sinyal yang bisa dipelajari.

**Keputusan:** jadikan aturan deterministik, seperti Skill Gap. Hasilnya tetap
mengisi `prediction_org_risk` dengan bentuk yang sama, tetapi transparan dan
dapat dijelaskan. Kini yang dilatih tinggal **3 model**, bukan 4.

### Hasil evaluasi tiga model terlatih

| Model | Metrik utama | Penilaian |
|---|---|---|
| Attrition | roc_auc **0,899** · recall **0,745** | **Bagus** — pakai |
| Quality of Hire | r2 **0,182** · MAE **9,4** | Lemah, tetapi jujur (tanpa kebocoran) |
| Forecast | ARIMA (1,0,1) · AIC 133 | Bekerja; tanpa musiman (wajar, 12 titik) |

**Catatan tentang accuracy attrition (0,850):** angka ini LEBIH RENDAH dari
tebakan naif (0,890 bila selalu menebak "tidak keluar"). Itu bukan kegagalan —
itu efek `auto_class_weights`, yang mengorbankan akurasi demi menaikkan recall
dari 0 menjadi 0,745. Untuk kasus retensi, ini pertukaran yang benar.

### Hasil eksekusi Lapisan 2 (terverifikasi di BigQuery)

Kelima prediction store terisi tepat: attrition 4.000 · quality_of_hire 196 ·
org_risk 17 · forecast 4 · skill_gap 3.360.

**Evaluasi keadilan — hasil baik.** Tidak ada disparitas berarti antar gender:

| Gender | n | Rata skor risiko | Proporsi ditandai |
|---|---|---|---|
| Female | 1.710 | 0,277 | 22,0% |
| Male | 2.178 | 0,275 | 20,3% |
| Non-binary | 112 | 0,277 | 22,3% |

Selisih rata-rata skor hanya 0,002 dan proporsi ditandai 2 poin persentase —
dalam batas wajar. Model tidak menunjukkan bias gender.

### Dua koreksi setelah eksekusi

**1. Kolom `karyawan_terdampak` menyesatkan.** Versi awal menghitung SEMUA
karyawan yang dituntut punya skill tersebut, termasuk yang levelnya sudah
memadai. Untuk Generative AI: 1.574 (dituntut) vs **333** (benar-benar kurang).
Kini dipecah menjadi dua kolom: `karyawan_kurang` dan `karyawan_dituntut`.

**2. Angka "berisiko tinggi" perlu disaring ke karyawan aktif.**
`prediction_attrition` mencakup seluruh 4.000 karyawan, termasuk 441 yang sudah
keluar. Untuk daftar retensi yang bisa ditindaklanjuti, saring `is_active`.
Query di `05_verifikasi.sql` kini menampilkan kedua populasi.

## Langkah terakhir: alihkan `is_high_risk` ke prediksi model

Setelah `prediction_attrition` terisi, `dim_employee` bisa beralih dari
heuristik ke prediksi model.

### Mengapa memakai flag, bukan langsung membaca prediksi

Ada ketergantungan **melingkar**:

```
dim_employee ──> ml_features_employee ──> attrition_model ──> prediction_attrition
      ^                                                                  │
      └──────────────────────────────────────────────────────────────────┘
```

`dim_employee` adalah sumber fitur model, tetapi juga ingin memakai hasilnya.
Karena itu peralihan dikendalikan variabel eksplisit — bukan otomatis.

### Urutan yang benar

```bash
# 1. bangun mart dengan HEURISTIK (prediction_attrition belum ada)
dbt build --target prod

# 2. latih model & tulis prediksi
python ml/run_ml.py 01
python ml/run_ml.py 02
python ml/run_ml.py 03          # periksa metriknya
python ml/run_ml.py 04

# 3. bangun ulang mart, kini memakai PREDIKSI MODEL
dbt build --target prod --vars 'pakai_prediksi_ml: true'

# 4. verifikasi
python scripts/verifikasi_kontrak.py --target prod
python ml/run_ml.py 05
```

### Apa yang berubah di `dim_employee`

| | Heuristik (default) | Prediksi ML (`--vars`) |
|---|---|---|
| `is_high_risk` | engagement kuartil terbawah **dan** dibayar di bawah pasar | `attrition_risk > 0.5` **dan** karyawan aktif |
| `attrition_risk` | NULL | skor 0–1 dari model |

Karyawan yang **sudah keluar tidak pernah ditandai berisiko** pada mode
prediksi — mereka tidak relevan untuk retensi. (Terverifikasi: 0 dari 441.)

### Setelah beralih

Jalankan `dbt build --target prod` **tanpa** `--vars` akan mengembalikan
`dim_employee` ke heuristik. Bila Anda ingin prediksi ML menjadi default
permanen, tambahkan ke `dbt_project.yml`:

```yaml
vars:
  pakai_prediksi_ml: true
```

