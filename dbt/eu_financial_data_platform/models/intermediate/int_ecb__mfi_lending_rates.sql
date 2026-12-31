with current_rates as (
    select
        observation_month,
        country_code,
        borrower_sector,
        interest_rate_pct,
        series_key
    from {{ ref('stg_finance__ecb_mir_interest_rates') }}
),

prior_year_rates as (
    select
        observation_month,
        country_code,
        borrower_sector,
        interest_rate_pct
    from {{ ref('stg_finance__ecb_mir_interest_rates') }}
)

select
    current_rates.observation_month,
    current_rates.country_code,
    current_rates.borrower_sector,
    current_rates.interest_rate_pct,
    current_rates.series_key,
    current_rates.interest_rate_pct - prior_year_rates.interest_rate_pct
        as rate_change_yoy_percentage_points
from current_rates
left join prior_year_rates
    on
        current_rates.country_code = prior_year_rates.country_code
        and current_rates.borrower_sector = prior_year_rates.borrower_sector
        and prior_year_rates.observation_month = date_sub(
            current_rates.observation_month,
            interval 1 year
        )
