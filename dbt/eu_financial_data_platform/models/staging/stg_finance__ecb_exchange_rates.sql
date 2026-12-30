select
    rate_date,
    currency,
    eur_per_unit
from {{ ref('ecb_exchange_rates') }}
where
    rate_date is not null
    and currency is not null
    and eur_per_unit > 0
