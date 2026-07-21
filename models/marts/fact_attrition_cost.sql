{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen
--
-- Biaya pengunduran diri sukarela. SELURUH komponen biaya berasal dari ASUMSI
-- di seeds/asumsi_biaya.csv — tidak satu pun terukur di data sumber.
--
-- Komponen:
--   biaya_penggantian  = gaji rata-rata x persentase asumsi (default 75%)
--   biaya_rekrut       = jumlah keluar x biaya rekrut per orang
--   produktivitas_hilang = gaji bulanan x bulan sampai produktif penuh
with asumsi as (
    select
        max(case when parameter = 'replacement_cost_pct'      then nilai end) as pct_penggantian,
        max(case when parameter = 'cost_per_hire'     then nilai end) as biaya_rekrut,
        max(case when parameter = 'lost_productivity_months' then nilai end) as bulan_hilang
    from {{ ref('stg_asumsi_biaya') }}
),

keluar as (
    select
        dk.department_key,
        count(*) as jumlah_keluar
    from {{ ref('stg_employees') }} e
    join {{ ref('stg_organizations') }}  o  using (organization_id)
    join {{ ref('int_department_key') }} dk using (department_name)
    where e.is_voluntary_exit
    group by dk.department_key
)

select
    k.department_key,
    k.jumlah_keluar,
    p.gaji_rata_eur,

    cast(round(k.jumlah_keluar * p.gaji_rata_eur * a.pct_penggantian) as bigint)
                                                            as biaya_penggantian_eur,
    cast(round(k.jumlah_keluar * a.biaya_rekrut) as bigint)  as biaya_rekrut_eur,
    cast(round(k.jumlah_keluar * p.gaji_rata_eur / 12 * a.bulan_hilang) as bigint)
                                                            as produktivitas_hilang_eur,

    cast(round(
        k.jumlah_keluar * p.gaji_rata_eur * a.pct_penggantian
      + k.jumlah_keluar * a.biaya_rekrut
      + k.jumlah_keluar * p.gaji_rata_eur / 12 * a.bulan_hilang
    ) as bigint)                                            as total_biaya_eur

from keluar k
join {{ ref('fact_payroll') }} p using (department_key)
cross join asumsi a
