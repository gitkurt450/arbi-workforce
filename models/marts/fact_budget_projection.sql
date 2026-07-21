{{ config(materialized='table') }}

-- GRAIN: satu baris = satu tahun rencana
--
-- Proyeksi anggaran kompensasi berdasarkan rencana rekrutmen.
-- Memakai gaji rata-rata organisasi saat ini sebagai dasar — TIDAK
-- memperhitungkan kenaikan gaji, inflasi, atau perbedaan gaji antar peran.
-- Ketiganya asumsi penyederhanaan yang harus disadari.
with dasar as (
    select
        sum(total_kompensasi_eur)                        as payroll_sekarang,
        sum(gaji_rata_eur * karyawan) / sum(karyawan)    as gaji_rata_eur
    from {{ ref('fact_payroll') }}
),

asumsi as (
    select max(case when parameter = 'cost_per_hire' then nilai end) as biaya_rekrut
    from {{ ref('stg_asumsi_biaya') }}
)

select
    h.tahun,
    h.posisi_baru,
    h.perkiraan_penggantian,
    h.total_kebutuhan_rekrut,

    cast(round(d.payroll_sekarang) as bigint)                        as payroll_sekarang_eur,

    -- tambahan payroll dari posisi BARU saja (penggantian sudah ada di payroll)
    cast(round(h.posisi_baru * d.gaji_rata_eur) as bigint)           as tambahan_payroll_eur,

    -- biaya rekrutmen untuk SELURUH kebutuhan (baru + penggantian)
    cast(round(h.total_kebutuhan_rekrut * a.biaya_rekrut) as bigint) as biaya_rekrutmen_eur,

    cast(round(d.payroll_sekarang + h.posisi_baru * d.gaji_rata_eur) as bigint)
                                                                     as proyeksi_payroll_eur

from {{ ref('fact_hiring_plan') }} h
cross join dasar d
cross join asumsi a
order by h.tahun
