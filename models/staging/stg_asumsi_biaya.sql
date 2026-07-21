-- GRAIN: satu baris = satu parameter asumsi
--
-- SELURUH nilai di sini adalah ASUMSI, bukan data terukur. Tidak satu pun
-- berasal dari 24 CSV sumber. Nilainya dinyatakan terbuka di
-- seeds/asumsi_biaya.csv agar dapat diperdebatkan dan diganti tanpa
-- menyentuh kode.
select
    trim(parameter)                                  as parameter,
    cast(nilai as {{ tipe_pecahan() }})              as nilai,
    trim(satuan)                                     as satuan,
    trim(dasar_asumsi)                               as dasar_asumsi,
    trim(keyakinan)                                  as keyakinan

from {{ ref('asumsi_biaya') }}
