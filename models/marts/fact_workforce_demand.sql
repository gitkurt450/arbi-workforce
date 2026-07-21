{{ config(materialized='table') }}

-- GRAIN: satu baris = satu peran per tahun rencana
-- Sisi PERMINTAAN tenaga kerja. Sebelumnya platform hanya punya sisi pasokan.
select
    d.tahun,
    d.job_role_id,
    r.job_title                        as nama_peran,
    d.headcount_dibutuhkan

from {{ ref('stg_workforce_demand') }} d
left join {{ ref('stg_job_roles') }}  r using (job_role_id)
