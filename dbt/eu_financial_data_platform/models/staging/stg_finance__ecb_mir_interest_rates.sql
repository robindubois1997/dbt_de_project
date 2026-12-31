select
    cast(observation_month as date) as observation_month,
    country_code,
    borrower_sector,
    cast(interest_rate_pct as numeric) as interest_rate_pct,
    observation_status,
    series_key,
    series_title
from {{ ref('ecb_mir_interest_rates') }}
where
    observation_month is not null
    and country_code is not null
    and borrower_sector in ('households', 'corporations')
    and interest_rate_pct is not null
