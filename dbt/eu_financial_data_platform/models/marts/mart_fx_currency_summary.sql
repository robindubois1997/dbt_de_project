with ranked_rates as (
    select
        currency,
        rate_date,
        eur_per_unit,
        volatility_30d_pct,
        row_number() over (
            partition by currency
            order by rate_date desc
        ) as latest_rank,
        row_number() over (
            partition by currency
            order by rate_date
        ) as earliest_rank
    from {{ ref('int_fx__daily_metrics') }}
)

select
    currency,
    count(*) as observation_count,
    min(rate_date) as first_rate_date,
    max(rate_date) as latest_rate_date,
    min(eur_per_unit) as period_low_eur_per_unit,
    max(eur_per_unit) as period_high_eur_per_unit,
    avg(eur_per_unit) as period_avg_eur_per_unit,
    max(if(latest_rank = 1, eur_per_unit, null)) as latest_eur_per_unit,
    safe_divide(
        max(if(latest_rank = 1, eur_per_unit, null))
        - max(if(earliest_rank = 1, eur_per_unit, null)),
        max(if(earliest_rank = 1, eur_per_unit, null))
    ) * 100 as period_change_pct,
    max(if(latest_rank = 1, volatility_30d_pct, null)) as latest_volatility_30d_pct
from ranked_rates
group by currency
