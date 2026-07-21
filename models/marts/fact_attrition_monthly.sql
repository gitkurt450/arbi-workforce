{{ config(materialized='table') }}

-- GRAIN: satu baris = satu bulan (tingkat ORGANISASI)
--
-- MENGAPA BULANAN HANYA DI TINGKAT ORGANISASI:
-- Pemeriksaan volume menunjukkan rata-rata 13,3 pengunduran diri per bulan di
-- tingkat organisasi — cukup untuk mendeteksi pergeseran. Namun bila dipecah
-- per departemen, 49% sel menjadi KOSONG dengan rata-rata 1,52 per sel:
-- departemen yang naik dari 1 ke 2 tampak +100% padahal itu derau.
--
-- Karena itu bulanan disediakan di tingkat organisasi (deteksi dini), dan
-- per departemen disediakan kuartalan (lihat fact_attrition_quarterly).
with bulan as (
    select
        {{ awal_kuartal("date '2025-01-01'") }} as batas_akhir
),

keluar as (
    select
        {{ awal_bulan('termination_date') }}            as bulan,
        count(*)                                          as keluar_sukarela
    from {{ ref('stg_employees') }}
    where is_voluntary_exit
      and termination_date is not null
      and termination_date >= date '2022-01-01'
    group by 1
),

-- headcount aktif pada akhir tiap bulan, direkonstruksi dari tanggal masuk/keluar
kalender as (
    select distinct {{ awal_bulan('termination_date') }} as bulan
    from {{ ref('stg_employees') }}
    where termination_date >= date '2022-01-01'
),

headcount as (
    select
        k.bulan,
        countif(e.hire_date <= k.bulan
                and (e.termination_date is null or e.termination_date > k.bulan))
                                                          as headcount_aktif
    from kalender k
    cross join {{ ref('stg_employees') }} e
    group by k.bulan
),

digabung as (
    select
        h.bulan,
        h.headcount_aktif,
        coalesce(x.keluar_sukarela, 0)                    as keluar_sukarela
    from headcount h
    left join keluar x using (bulan)
)

select
    bulan,
    extract(year from bulan)                              as tahun,
    extract(month from bulan)                             as nomor_bulan,
    headcount_aktif,
    keluar_sukarela,

    -- attrition bulanan (belum disetahunkan)
    round(keluar_sukarela * 1.0 / nullif(headcount_aktif, 0), 5)
                                                          as attrition_bulanan,

    -- rata-rata bergerak 3 bulan: meredam derau bulanan tanpa menghilangkan sinyal
    round(avg(keluar_sukarela) over (
        order by bulan rows between 2 preceding and current row
    ), 1)                                                 as keluar_rata_3bulan,

    -- disetahunkan dari rata-rata bergerak, agar sebanding dengan angka tahunan
    round(avg(keluar_sukarela) over (
        order by bulan rows between 2 preceding and current row
    ) * 12 / nullif(headcount_aktif, 0), 4)               as attrition_disetahunkan

from digabung
order by bulan
