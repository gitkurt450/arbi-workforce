{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen
--
-- 'exits' = pengunduran diri SUKARELA. Involuntary tidak dihitung, karena
-- metrik voluntary_attrition memang mengukur kepergian atas kemauan sendiri.
--
-- PENYEBUT: KARYAWAN AKTIF.
--
-- Versi sebelumnya membagi dengan SELURUH yang pernah tercatat di departemen
-- itu — termasuk yang sudah keluar. Kesalahan yang sama sudah ditemukan dan
-- diperbaiki di tingkat organisasi, tetapi tidak pernah diperbaiki di sini,
-- sehingga dua metrik memberi jawaban berbeda untuk departemen yang sama:
--
--     IT Internal   15,7%  (exits / seluruh yang pernah ada)
--     IT Internal   20,0%  (exits / karyawan aktif)
--
-- Angka kedua yang benar. Yang pertama menjawab pertanyaan berbeda —
-- "berapa persen dari semua yang pernah bekerja di sini pergi atas kemauan
-- sendiri" — dan itu bukan attrition.
select
    dk.department_key,
    countif(e.is_voluntary_exit)                      as exits,
    countif(e.is_active)                              as headcount_aktif,
    count(*)                                          as pernah_tercatat,

    round(countif(e.is_voluntary_exit) * 1.0
          / nullif(countif(e.is_active), 0), 3)       as attrition

from {{ ref('stg_employees') }} e
join {{ ref('stg_organizations') }}  o  using (organization_id)
join {{ ref('int_department_key') }} dk using (department_name)
group by dk.department_key
