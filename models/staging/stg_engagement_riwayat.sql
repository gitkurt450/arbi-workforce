-- GRAIN: satu baris = satu karyawan per tahun survei
--
-- BERBEDA dari stg_engagement yang hanya menyimpan survei TERAKHIR per
-- karyawan. Model itu tepat untuk mart yang bergrain karyawan (mencegah
-- fan-out), tetapi membuang riwayat — sehingga tren antar-tahun tak terlihat.
--
-- Model ini menyimpan SELURUH tahun, khusus untuk analisis tren.
select
    employee_id                                    as employee_key,
    cast(survey_year as int64)                     as tahun,
    cast(engagement_score as {{ tipe_pecahan() }}) as engagement_score,
    cast(leadership_score as {{ tipe_pecahan() }}) as leadership_score,
    cast(collaboration_score as {{ tipe_pecahan() }}) as collaboration_score

from {{ source('raw', 'raw_engagement_survey') }}
