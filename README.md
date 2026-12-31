# EuroScope: EU Financial Analytics Platform

An analytics-engineering portfolio project using dbt Core, BigQuery, public ECB data, and Streamlit. It brings together exchange rates, bank lending rates, and bank balance-sheet loan stocks.

## Run it in Windows PowerShell

In VS Code, open **Terminal → New Terminal** (or press **Ctrl+`**) and select **PowerShell**. Run the commands below in that terminal panel from the repository root; they should keep their output there. If `.venv` already exists, skip the first command.

### 1. Create and activate the Python environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dashboard.txt
```

`requirements.txt` installs dbt and its BigQuery adapter. `requirements-dashboard.txt` installs Streamlit and the charting/BigQuery libraries.

After activation, you can check which dbt executable the terminal will use:

```powershell
Get-Command dbt
```

It should point inside this repository's `.venv\Scripts` folder. If a separate Command Prompt still opens, the command is being launched through an external-terminal or “Run Code” action rather than typed into the integrated terminal.

### 2. Configure dbt to find its profile

The dbt profile is in `dbt\profiles.yml`, rather than the usual user-level `.dbt` folder. Point dbt at it in this terminal:

```powershell
$env:DBT_PROFILES_DIR = (Resolve-Path .\dbt).Path
```

Open `dbt\profiles.yml` and confirm the `project` value is your Google Cloud project and the `eu_financial_data_platform` profile is present. The configured location is `EU`.

If you have not authenticated Google Cloud on this machine, run this once and complete the browser sign-in:

```powershell
gcloud auth application-default login
```

Your account also needs permission to use BigQuery in that project. If you only want to open the dashboard’s local ECB CSV mode, you can skip GCP authentication and the dbt build steps.

### 3. Optionally refresh the ECB data

The repository already has a recent ECB CSV snapshot. To download a fresh year of rates first, run this from the repository root:

```powershell
python scripts\fetch_ecb_fx.py
```

This needs internet access and replaces `dbt\eu_financial_data_platform\seeds\ecb_exchange_rates.csv` with public ECB data.

Refresh the ECB lending-rate (MIR) and balance-sheet (BSI) snapshots with:

```powershell
python scripts\fetch_ecb_banking.py
```

By default this downloads monthly observations from January 2015 for ten selected euro-area countries. To start later, pass a month such as `2020-01`:

```powershell
python scripts\fetch_ecb_banking.py --start-period 2020-01
```

Both scripts use the ECB Data Portal's public API and replace their corresponding CSV snapshots in `dbt\eu_financial_data_platform\seeds`.

### 4. Check the connection and build the dbt project

```powershell
Set-Location .\dbt\eu_financial_data_platform
dbt debug
dbt build
```

`dbt debug` checks the profile and BigQuery connection. `dbt build` loads all three ECB CSV seeds, builds staging/intermediate/mart models, and runs the dbt tests. It creates or updates BigQuery tables, so it requires working credentials and permissions.

### 5. Start the dashboard

After the build, return to the repository root and start Streamlit:

```powershell
Set-Location ..\..
streamlit run dashboard\app.py
```

Streamlit prints a local URL (usually `http://localhost:8501`) and may open it in your browser. Press **Ctrl+C** in the terminal to stop the app.

In the sidebar, choose:

- **ECB CSV files** to use checked-in public ECB data. This works without GCP credentials or a dbt build.
- **BigQuery marts** to read the dbt-built FX, lending-rate, and bank-credit tables. Enter the same Google Cloud project ID used in `dbt\profiles.yml`; the default dataset is `eu_financial_data_platform_dev_marts`.

## What the dashboard shows

- ECB exchange rates, expressed as EUR per one unit of GBP, USD, or CHF
- Daily percentage moves
- A seven-observation rolling average
- Rolling 30-observation volatility
- ECB MFI loan rates for households and corporations, including their rate spread
- ECB MFI loan stocks to euro-area non-MFIs, normalized to EUR and compared year over year
- Country and date filters for the financial views

The ECB FX series is quoted as foreign-currency units per EUR, so the refresh script inverts each rate to show EUR per one unit of currency. The BSI figures are loans by MFIs in each reporting country to non-MFIs across the euro area, not domestic-only lending. These are public statistical series, not individual-bank records.

## Project files

- `dbt\eu_financial_data_platform\`: dbt project, seed data, models, and tests
- `dashboard\app.py`: Streamlit dashboard
- `scripts\fetch_ecb_fx.py`: refreshes the ECB CSV from the public ECB Data Portal
- `scripts\fetch_ecb_banking.py`: refreshes selected ECB MIR and BSI data
- `dbt\profiles.yml`: local BigQuery connection settings
