-- rasio_kesiapan harus berada di [0, 1], dan kekurangan tidak boleh negatif.
select skill_name, rasio_kesiapan, kekurangan
from {{ ref('fact_future_skill_readiness') }}
where rasio_kesiapan < 0 or rasio_kesiapan > 1 or kekurangan < 0
