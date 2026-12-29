{{
  config(
    materialized='table',
    partition_by={
      'field': 'start_date',
      'data_type': 'timestamp',
      'granularity': 'day'
    }
  )
}}

with trips as (
    select * from {{ ref('stg_london_bicycles__cycle_hire') }}
    order by start_date
    {% if target.name == 'dev' %}
        limit 10000
    {% endif %}
),

stations as (
    select * from {{ ref('stg_london_bicycles__cycle_stations') }}
)

select
    trips.rental_id,
    trips.bike_id,
    trips.start_date,
    trips.end_date,
    trips.duration_seconds,
    start_st.station_name as start_station_name,
    end_st.station_name as end_station_name,
    (trips.end_date is not null and trips.duration_seconds is not null) as is_completed_trip
from trips
left join stations as start_st
    on trips.start_station_id = start_st.station_id
left join stations as end_st
    on trips.end_station_id = end_st.station_id
