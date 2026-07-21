-- GRAIN: satu baris = satu kandidat
select
    candidate_id,
    cast(experience_years as {{ tipe_pecahan() }}) as experience_years,
    trim(location)                                 as location,
    trim(education)                                as education,
    trim(current_role)                             as current_role,

    -- pendidikan diubah ke peringkat numerik agar bisa dipakai model
    case upper(trim(education))
        when 'PHD'         then 4
        when 'MASTER'      then 3
        when 'BACHELOR'    then 2
        when 'HIGH SCHOOL' then 1
        else 0
    end                                            as education_rank

from {{ source('raw', 'raw_candidates') }}
