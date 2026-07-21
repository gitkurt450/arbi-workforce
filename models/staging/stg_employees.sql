with source as (

    select * from {{ source('raw', 'raw_employees') }}

),

cleaned as (

    select
        employee_id                                        as employee_key,
        department_id                                      as organization_id,
        trim(country)                                      as country,
        trim(location)                                     as city,
        cast(hire_date as date)                            as hire_date,
        {{ cast_aman('termination_date', 'date') }}        as termination_date,
        trim(employment_status)                            as employment_status,
        trim(employment_type)                              as employment_type,
        job_role_id,
        manager_id,
        nullif(trim(termination_reason), '')               as termination_reason,

        -- turunan
        employment_status = 'Active'                       as is_active,
        lower(coalesce(termination_reason,'')) = 'voluntary' as is_voluntary_exit

        -- CATATAN ETIKA: kolom `gender` dan `age` SENGAJA TIDAK diambil.
        -- Keduanya atribut terlindungi; hanya boleh dipakai untuk mengevaluasi
        -- bias, tidak boleh masuk fitur model atau keputusan kepegawaian.
    from source

),

final as (

    select
        *,
        -- masa kerja: sampai tanggal keluar, atau sampai tanggal snapshot
        round(
            {{ selisih_hari('hire_date', "coalesce(termination_date, date '2025-01-01')") }}
            / 365.25
        , 1)                                               as tenure_years
    from cleaned

)

select * from final
