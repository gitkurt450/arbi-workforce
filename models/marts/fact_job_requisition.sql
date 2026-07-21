{{ config(materialized='table') }}

-- GRAIN: satu baris = satu lowongan
--
-- Lowongan SUNGGUHAN, menggantikan metrik `open_vacancies` lama yang keliru
-- menghitung jumlah perekrutan SELESAI (316) sebagai lowongan terbuka.
select
    q.requisition_id,
    q.job_role_id,
    r.job_title                                        as nama_peran,
    q.department_name,
    q.prioritas,
    q.tanggal_buka,
    q.tanggal_tutup,
    q.masih_terbuka,

    case when q.tanggal_tutup is not null
         then {{ selisih_hari('q.tanggal_buka', 'q.tanggal_tutup') }}
    end                                                as hari_terisi,

    case when q.masih_terbuka
         then {{ selisih_hari('q.tanggal_buka', "date '2025-01-01'") }}
    end                                                as umur_hari

from {{ ref('stg_job_requisitions') }} q
left join {{ ref('stg_job_roles') }} r using (job_role_id)
