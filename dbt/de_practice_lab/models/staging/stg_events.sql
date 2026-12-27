with source as (
    select *
    from {{ source('dbt_dev_source', 'my_second_dbt_model') }}
),

renamed as (
    select
        id as event_id
    from source
    where id is not null
)

select * from renamed