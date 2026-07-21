-- GRAIN: satu baris = satu mata uang per periode
--
-- KURS DIKUNCI PER PERIODE, bukan diambil harian.
--
-- Alasannya: kurs harian membuat angka payroll berubah setiap hari tanpa ada
-- perubahan pada data tenaga kerja — laporan bulan lalu tidak lagi dapat
-- direproduksi. Praktik lazim pelaporan adalah mengunci kurs satu periode
-- (biasanya rata-rata bulan sebelumnya) untuk seluruh laporan periode itu.
--
-- Periode pelaporan ditentukan variabel `periode_kurs`. Bila tidak diisi,
-- dipakai periode TERBARU yang tersedia.
select
    trim(periode)                                 as periode,
    trim(currency)                                as currency,
    cast(kurs_ke_eur as {{ tipe_pecahan() }})     as kurs_ke_eur,
    trim(sumber)                                  as sumber,
    cast(diambil_pada as date)                    as diambil_pada

from {{ ref('kurs_mata_uang') }}
