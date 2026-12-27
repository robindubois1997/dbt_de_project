select
    event_id,
    current_timestamp() as dbt_loaded_at
from {{ ref('int_events_enriched') }}