-- GRAIN: satu baris = satu kandidat per skill
-- Kolam talenta EKSTERNAL — untuk menjawab "bisakah gap ditutup lewat rekrutmen?"
select
    candidate_id,
    skill_id,
    cast(proficiency_level as int64)     as proficiency_level

from {{ source('raw', 'raw_candidate_skills') }}
