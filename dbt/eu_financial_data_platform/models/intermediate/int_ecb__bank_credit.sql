with current_observations as (
    select
        observation_month,
        country_code,
        loan_stock,
        unit,
        unit_multiplier,
        series_key
    from {{ ref('stg_finance__ecb_bsi_loans') }}
),

prior_year_observations as (
    select
        observation_month,
        country_code,
        loan_stock,
        unit_multiplier
    from {{ ref('stg_finance__ecb_bsi_loans') }}
)

select
    current_observations.observation_month,
    current_observations.country_code,
    current_observations.unit,
    current_observations.series_key,
    current_observations.loan_stock
    * cast(pow(10, current_observations.unit_multiplier) as numeric)
        as loan_stock_eur,
    safe_divide(
        current_observations.loan_stock
        * cast(pow(10, current_observations.unit_multiplier) as numeric)
        - prior_year_observations.loan_stock
        * cast(pow(10, prior_year_observations.unit_multiplier) as numeric),
        prior_year_observations.loan_stock
        * cast(pow(10, prior_year_observations.unit_multiplier) as numeric)
    ) * 100 as loan_stock_change_yoy_pct
from current_observations
left join prior_year_observations
    on
        current_observations.country_code = prior_year_observations.country_code
        and prior_year_observations.observation_month = date_sub(
            current_observations.observation_month,
            interval 1 year
        )
