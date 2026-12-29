with source as (
    select * from {{ source('london_bicycles', 'cycle_hire') }}
)

select
    rental_id,
    bike_id,
    start_station_id,
    end_station_id,
    start_date,
    end_date,
    duration as duration_seconds
from source
where rental_id is not null
