{{ config(materialized='table') }}

-- GRAIN: satu baris = satu peran per tahun
-- Posisi baru yang direncanakan per peran, disandingkan dengan headcount
-- yang ada sekarang sebagai KONTEKS (bukan sebagai selisih).
with sekarang as (
    select job_role_id, count(*) as headcount_sekarang
    from {{ ref('stg_employees') }}
    where is_active
    group by job_role_id
)

select
    d.tahun,
    d.job_role_id,
    d.nama_peran,
    d.headcount_dibutuhkan                       as posisi_baru,
    coalesce(s.headcount_sekarang, 0)            as headcount_sekarang,

    -- pertumbuhan relatif: posisi baru terhadap ukuran peran saat ini
    round(d.headcount_dibutuhkan * 1.0
          / nullif(s.headcount_sekarang, 0), 3)  as pertumbuhan_relatif

from {{ ref('fact_workforce_demand') }} d
left join sekarang s using (job_role_id)
