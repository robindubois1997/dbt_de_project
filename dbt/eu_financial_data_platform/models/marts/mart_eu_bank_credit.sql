select
    observation_month,
    country_code,
    unit,
    loan_stock_eur,
    loan_stock_change_yoy_pct,
    series_key,
    loan_stock_eur / 1000000000 as loan_stock_eur_billions
from {{ ref('int_ecb__bank_credit') }}
