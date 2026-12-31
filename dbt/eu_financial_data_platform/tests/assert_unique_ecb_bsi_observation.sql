select
    series_key,
    observation_month
from {{ ref('stg_finance__ecb_bsi_loans') }}
group by series_key, observation_month
having count(*) > 1
