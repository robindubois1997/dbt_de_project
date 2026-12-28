Welcome to your new dbt project!

### Using the starter project

Try running the following commands:
- dbt run
- dbt test


### Resources:
- Learn more about dbt [in the docs](https://docs.getdbt.com/docs/introduction)
- Check out [Discourse](https://discourse.getdbt.com/) for commonly asked questions and answers
- Join the [chat](https://community.getdbt.com/) on Slack for live discussions and support
- Find [dbt events](https://events.getdbt.com) near you
- Check out [the blog](https://blog.getdbt.com/) for the latest news on dbt's development and best practices



## Environment & BigQuery Sandbox Notes
- **60-day expiration constraint:** BigQuery Sandbox enforces a 60-day default expiration policy on datasets without billing enabled and blocks modifying `default_partition_expiration_ms` / `default_table_expiration_ms`. Historical `london_bicycles` trips (2015–2023) fall outside that window, so `dev` gates partitioning off while `prod`/CI retains daily partitioning on `start_date`.