{{ config(materialized='table') }}

-- GRAIN: satu baris = satu skill
--
-- Ketersediaan skill di kolam kandidat EKSTERNAL, disandingkan dengan
-- kesenjangan internal. Menjawab pertanyaan "bangun atau beli": bila gap
-- internal besar tetapi kandidat mahir di pasar banyak, merekrut bisa lebih
-- cepat daripada melatih.
with kandidat as (
    select
        skill_id,
        count(distinct candidate_id)                                    as kandidat_punya,
        count(distinct case when proficiency_level >= 4 then candidate_id end)
                                                                        as kandidat_mahir
    from {{ ref('stg_candidate_skills') }}
    group by skill_id
),

gap as (
    select skill_key, sum(weighted_gap) as total_gap
    from {{ ref('fact_skill_gap') }}
    group by skill_key
),

digabung as (
    select
        k.skill_key,
        k.skill_name,
        k.strategic_importance,
        coalesce(c.kandidat_punya, 0)   as kandidat_punya,
        coalesce(c.kandidat_mahir, 0)   as kandidat_mahir,
        g.total_gap                     as gap_internal,

        -- berapa kandidat mahir tersedia per satu satuan gap internal
        round(coalesce(c.kandidat_mahir, 0) * 1.0
              / nullif(g.total_gap, 0), 4)  as rasio_ketersediaan

    from {{ ref('dim_skill') }} k
    left join kandidat c on c.skill_id = k.skill_key
    left join gap      g on g.skill_key = k.skill_key
),

-- Ambang RELATIF terhadap sebaran, dihitung SEKALI di CTE tersendiri.
-- Versi pertama memakai ambang tetap (>= 50 kandidat) padahal seluruh skill
-- punya 153-230 kandidat, sehingga semuanya jatuh ke satu kategori.
ambang as (
    select
        {{ persentil('rasio_ketersediaan', 0.33) }} as batas_bawah,
        {{ persentil('rasio_ketersediaan', 0.66) }} as batas_atas
    from digabung
    where rasio_ketersediaan is not null
)

select
    d.skill_key,
    d.skill_name,
    d.strategic_importance,
    d.kandidat_punya,
    d.kandidat_mahir,
    d.gap_internal,
    d.rasio_ketersediaan,

    case
        when d.gap_internal is null or d.gap_internal = 0 then 'no gap'
        when d.rasio_ketersediaan >= a.batas_atas        then 'recruiting is faster'
        when d.rasio_ketersediaan >= a.batas_bawah       then 'mix of training and hiring'
        else 'train internally'
    end                                                  as arahan_bangun_beli

from digabung d
cross join ambang a
