-- GRAIN: satu baris = satu kandidat
select
    candidate_id,
    cast(technical_score   as {{ tipe_pecahan() }}) as technical_score,
    cast(competency_score  as {{ tipe_pecahan() }}) as competency_score,
    cast(cultural_fit_score as {{ tipe_pecahan() }}) as cultural_fit_score

from {{ source('raw', 'raw_interview_results') }}
