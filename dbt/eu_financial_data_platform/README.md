# EU FX Analytics Platform

This dbt project models public ECB daily exchange rates into currency-level returns and rolling-volatility marts.

## Build from the repository root

1. Activate the repository Python environment and install `requirements.txt`.
2. Set dbt's profile directory and authenticate to Google Cloud if needed:

   ```powershell
   $env:DBT_PROFILES_DIR = (Resolve-Path .\dbt).Path
   gcloud auth application-default login
   ```

3. Build the project:

   ```powershell
   Set-Location .\dbt\eu_financial_data_platform
   dbt debug
   dbt build
   ```

`dbt build` loads the `ecb_exchange_rates` seed, builds the models, and runs the tests. The dbt profile is `eu_financial_data_platform` in `dbt\profiles.yml`.

The Streamlit app can read the checked-in ECB CSV directly or query the BigQuery `mart_fx_daily_analysis` table. For complete setup steps, see the repository [README](../../README.md).
