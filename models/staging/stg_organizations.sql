select
    organization_id,
    trim(business_unit)   as business_unit,
    trim(department)      as department_name,
    trim("function")      as function_name,
    trim(location)        as city,
    trim(country)         as country,
    trim(cost_center)     as cost_center

from {{ source('raw', 'raw_organizations') }}
