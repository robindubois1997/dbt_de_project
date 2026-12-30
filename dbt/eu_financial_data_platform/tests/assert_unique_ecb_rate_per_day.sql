select
    rate_date,
    currency
from {{ ref('stg_finance__ecb_exchange_rates') }}
group by rate_date, currency
having count(*) > 1
