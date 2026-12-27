with staged as (
    select
        event_id
    from {{ ref('stg_events') }}
),

deduped as (
    select
        event_id,
        row_number() over (partition by event_id order by event_id) as row_num
    from staged
)

select
    event_id
from deduped
where row_num = 1