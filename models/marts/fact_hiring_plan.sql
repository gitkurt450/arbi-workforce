{{ config(materialized='table') }}

-- GRAIN: satu baris = satu tahun rencana
--
-- KOREKSI PEMBINGKAIAN:
-- Versi pertama membandingkan `required_headcount` dengan TOTAL karyawan aktif,
-- lalu menyimpulkan "kelebihan 2.882 orang". Itu keliru — pemeriksaan sebaran
-- menunjukkan angka rencana hanya 1-35 per peran sementara karyawan nyata
-- 4-201 per peran. Artinya `required_headcount` adalah POSISI TAMBAHAN yang
-- dibutuhkan, bukan total headcount peran tersebut.
--
-- Pembingkaian yang benar: kebutuhan rekrutmen total =
--     posisi baru (rencana)  +  penggantian mereka yang keluar (attrition)
-- lalu dibandingkan dengan KAPASITAS rekrutmen historis.
with rencana as (
    select tahun, sum(headcount_dibutuhkan) as posisi_baru
    from {{ ref('stg_workforce_demand') }}
    group by tahun
),

dasar as (
    select
        countif(is_active)                     as headcount_aktif,
        countif(is_voluntary_exit)             as keluar_historis,
        count(*)                                              as total_pernah
    from {{ ref('stg_employees') }}
),

kapasitas as (
    -- kapasitas rekrutmen historis: lowongan yang berhasil ditutup
    select count(*) as lowongan_terisi
    from {{ ref('stg_job_requisitions') }}
    where not masih_terbuka
)

select
    r.tahun,
    r.posisi_baru,

    -- perkiraan penggantian: rasio attrition historis x headcount aktif
    cast(round(d.headcount_aktif
               * (d.keluar_historis * 1.0 / nullif(d.total_pernah, 0))) as int64)
                                                              as perkiraan_penggantian,

    cast(round(r.posisi_baru
               + d.headcount_aktif
                 * (d.keluar_historis * 1.0 / nullif(d.total_pernah, 0))) as int64)
                                                              as total_kebutuhan_rekrut,

    k.lowongan_terisi                                         as kapasitas_historis,

    round((r.posisi_baru
           + d.headcount_aktif * (d.keluar_historis * 1.0 / nullif(d.total_pernah, 0)))
          / nullif(k.lowongan_terisi, 0), 2)                  as tahun_kapasitas_dibutuhkan

from rencana r
cross join dasar d
cross join kapasitas k
order by r.tahun
