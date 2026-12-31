select
    observation_month,
    country_code
from {{ ref('mart_eu_bank_credit') }}
group by observation_month, country_code
having count(*) > 1
