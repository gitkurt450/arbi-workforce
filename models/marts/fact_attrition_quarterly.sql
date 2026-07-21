{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen per kuartal
--
-- Kuartalan, BUKAN bulanan. Pemeriksaan volume menunjukkan bulanan per
-- departemen menghasilkan 49% sel kosong (rata-rata 1,52 keluar per sel) —
-- terlalu tipis untuk ditafsirkan. Kuartalan memberi ~4-5 per sel.
--
-- Untuk deteksi dini di tingkat organisasi, gunakan fact_attrition_monthly.
with keluar as (
    select
        dk.department_key,
        {{ awal_kuartal('e.termination_date') }}          as kuartal,
        count(*)                                          as keluar_sukarela
    from {{ ref('stg_employees') }} e
    join {{ ref('stg_organizations') }}  o  using (organization_id)
    join {{ ref('int_department_key') }} dk using (department_name)
    where e.is_voluntary_exit
      and e.termination_date >= date '2022-01-01'
    group by 1, 2
),

-- headcount departemen pada akhir tiap kuartal
periode as (
    select distinct kuartal from keluar
),

headcount as (
    select
        dk.department_key,
        p.kuartal,
        countif(e.hire_date <= p.kuartal
                and (e.termination_date is null or e.termination_date > p.kuartal))
                                                          as headcount_aktif
    from periode p
    cross join {{ ref('stg_employees') }} e
    join {{ ref('stg_organizations') }}  o  using (organization_id)
    join {{ ref('int_department_key') }} dk using (department_name)
    group by 1, 2
)

select
    h.department_key,
    h.kuartal,
    extract(year from h.kuartal)                          as tahun,
    extract(quarter from h.kuartal)                       as nomor_kuartal,
    h.headcount_aktif,
    coalesce(k.keluar_sukarela, 0)                        as keluar_sukarela,

    round(coalesce(k.keluar_sukarela, 0) * 1.0
          / nullif(h.headcount_aktif, 0), 5)              as attrition_kuartal,

    -- disetahunkan agar sebanding dengan angka tahunan
    round(coalesce(k.keluar_sukarela, 0) * 4.0
          / nullif(h.headcount_aktif, 0), 4)              as attrition_disetahunkan,

    -- penanda kehati-hatian: sel bervolume kecil tidak layak ditafsirkan sendiri
    coalesce(k.keluar_sukarela, 0) < 3                    as volume_terlalu_kecil

from headcount h
left join keluar k using (department_key, kuartal)
order by h.kuartal, h.department_key
