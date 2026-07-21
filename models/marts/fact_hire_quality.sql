{{ config(materialized='table') }}

-- GRAIN: satu baris = satu perekrutan
--
-- Menggabungkan FITUR PRA-HIRE (yang diketahui saat merekrut) dengan
-- LABEL PASCA-HIRE (quality_of_hire_score yang baru diketahui kemudian).
-- Inilah bentuk yang dibutuhkan model Quality of Hire.
with lamaran as (
    -- satu kandidat bisa melamar beberapa kali; ambil yang berstatus Hired
    select candidate_id, source_channel, application_date
    from {{ ref('stg_applications') }}
    where status = 'Hired'
    qualify row_number() over (
        partition by candidate_id order by application_date desc
    ) = 1
)

select
    h.candidate_id                       as hire_key,
    h.employee_key,
    h.hire_date,

    -- ---- FITUR PRA-HIRE (tersedia SAAT keputusan rekrut) ----
    c.experience_years,
    c.education_rank,
    i.technical_score,
    i.competency_score,
    i.cultural_fit_score,
    l.source_channel,

    -- ---- LABEL PASCA-HIRE (baru diketahui setelah bekerja) ----
    h.quality_of_hire_score,
    h.quality_of_hire_score >= 60        as is_good_hire

from {{ ref('stg_hires') }} h
left join {{ ref('stg_candidates') }}         c using (candidate_id)
left join {{ ref('stg_interview_results') }}  i using (candidate_id)
left join lamaran l                             using (candidate_id)
