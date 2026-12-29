select
    rental_id,
    duration_seconds
from {{ ref('fct_cycle_trips') }}
where duration_seconds < 0
