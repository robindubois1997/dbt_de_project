select
    rate_date,
    currency,
    eur_per_unit,
    daily_pct_change,
    rolling_avg_7d,
    volatility_30d_pct
from {{ ref('int_fx__daily_metrics') }}
