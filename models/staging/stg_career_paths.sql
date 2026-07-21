select
    trim(from_role)              as from_role,          -- berisi job_role_id (mis. JR001)
    trim(to_role)                as to_role,            -- berisi job_role_id
    trim(required_readiness)     as required_readiness, -- teks bertingkat: 'High' / 'Medium'
    trim(expected_time)          as expected_time

from {{ source('raw', 'raw_career_paths') }}
