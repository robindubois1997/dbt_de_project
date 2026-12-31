# EU Financial Analytics Platform

This dbt project models public ECB exchange rates, MFI lending rates (MIR), and bank balance-sheet loan stocks (BSI).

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

`dbt build` loads three ECB seeds, builds the staging/intermediate/mart models, and runs the tests. Refresh the banking snapshots from the repository root with `python scripts\fetch_ecb_banking.py`; refresh FX with `python scripts\fetch_ecb_fx.py`.

The MIR models compare monthly rates on outstanding loans to households and corporations. The BSI model normalizes loan stocks using the ECB unit multiplier and calculates year-over-year change. BSI counterparties are euro-area non-MFIs across the area, not domestic-only borrowers. The Streamlit app can read the checked-in ECB CSV files directly or query the BigQuery marts. For complete setup steps, see the repository [README](../../README.md).
