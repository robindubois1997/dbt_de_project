with rates as (
    select
        rate_date,
        currency,
        eur_per_unit,
        lag(eur_per_unit) over (
            partition by currency
            order by rate_date
        ) as prior_eur_per_unit
    from {{ ref('stg_finance__ecb_exchange_rates') }}
),

returns as (
    select
        rate_date,
        currency,
        eur_per_unit,
        safe_divide(eur_per_unit - prior_eur_per_unit, prior_eur_per_unit) * 100 as daily_pct_change,
        avg(eur_per_unit) over (
            partition by currency
            order by rate_date
            rows between 6 preceding and current row
        ) as rolling_avg_7d
    from rates
)

select
    rate_date,
    currency,
    eur_per_unit,
    daily_pct_change,
    rolling_avg_7d,
    stddev_pop(daily_pct_change) over (
        partition by currency
        order by rate_date
        rows between 29 preceding and current row
    ) as volatility_30d_pct
from returns
