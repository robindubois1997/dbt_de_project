with source as (
    select * from {{ source('london_bicycles', 'cycle_stations') }}
)

select
    id as station_id,
    name as station_name,
    docks_count,
    latitude,
    longitude
from source
where id is not null
