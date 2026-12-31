select
    cast(observation_month as date) as observation_month,
    country_code,
    cast(loan_stock as numeric) as loan_stock,
    unit,
    cast(unit_multiplier as int64) as unit_multiplier,
    observation_status,
    series_key,
    series_title
from {{ ref('ecb_bsi_loans') }}
where
    observation_month is not null
    and country_code is not null
    and loan_stock is not null
    and unit_multiplier is not null
