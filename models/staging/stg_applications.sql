select
    candidate_id,
    requisition_id,
    cast(application_date as date)  as application_date,
    trim(status)                    as status,
    trim(source)                    as source_channel

from {{ source('raw', 'raw_applications') }}
