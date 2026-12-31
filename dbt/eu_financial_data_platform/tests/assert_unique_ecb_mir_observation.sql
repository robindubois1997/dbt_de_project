select
    series_key,
    observation_month
from {{ ref('stg_finance__ecb_mir_interest_rates') }}
group by series_key, observation_month
having count(*) > 1
