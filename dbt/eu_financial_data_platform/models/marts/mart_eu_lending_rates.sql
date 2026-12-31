select
    observation_month,
    country_code,
    max(if(borrower_sector = 'households', interest_rate_pct, null))
        as household_loan_rate_pct,
    max(if(borrower_sector = 'corporations', interest_rate_pct, null))
        as corporate_loan_rate_pct,
    max(if(borrower_sector = 'households', rate_change_yoy_percentage_points, null))
        as household_rate_change_yoy_pp,
    max(if(borrower_sector = 'corporations', rate_change_yoy_percentage_points, null))
        as corporate_rate_change_yoy_pp,
    max(if(borrower_sector = 'households', interest_rate_pct, null))
    - max(if(borrower_sector = 'corporations', interest_rate_pct, null))
        as household_corporate_rate_spread_pp
from {{ ref('int_ecb__mfi_lending_rates') }}
group by observation_month, country_code
