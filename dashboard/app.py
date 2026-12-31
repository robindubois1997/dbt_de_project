from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import DefaultCredentialsError


FX_COLUMNS = [
    "rate_date",
    "currency",
    "eur_per_unit",
    "daily_pct_change",
    "rolling_avg_7d",
    "volatility_30d_pct",
]
MIR_COLUMNS = [
    "observation_month",
    "country_code",
    "household_loan_rate_pct",
    "corporate_loan_rate_pct",
    "household_rate_change_yoy_pp",
    "corporate_rate_change_yoy_pp",
    "household_corporate_rate_spread_pp",
]
BSI_COLUMNS = [
    "observation_month",
    "country_code",
    "unit",
    "loan_stock_eur",
    "loan_stock_change_yoy_pct",
    "loan_stock_eur_billions",
]
SEEDS_DIR = (
    Path(__file__).resolve().parents[1]
    / "dbt"
    / "eu_financial_data_platform"
    / "seeds"
)


def add_fx_metrics(rates: pd.DataFrame) -> pd.DataFrame:
    required = {"rate_date", "currency", "eur_per_unit"}
    missing = required.difference(rates.columns)
    if missing:
        raise ValueError(f"ECB data is missing required columns: {', '.join(sorted(missing))}")

    frame = rates.copy()
    frame["rate_date"] = pd.to_datetime(frame["rate_date"])
    frame["currency"] = frame["currency"].str.upper()
    frame["eur_per_unit"] = pd.to_numeric(frame["eur_per_unit"], errors="raise")
    frame = frame.sort_values(["currency", "rate_date"]).reset_index(drop=True)
    grouped = frame.groupby("currency")["eur_per_unit"]
    frame["daily_pct_change"] = grouped.pct_change() * 100
    frame["rolling_avg_7d"] = grouped.transform(
        lambda values: values.rolling(window=7, min_periods=1).mean()
    )
    frame["volatility_30d_pct"] = frame.groupby("currency")["daily_pct_change"].transform(
        lambda values: values.rolling(window=30, min_periods=2).std(ddof=0)
    )
    return frame


def add_lending_metrics(observations: pd.DataFrame) -> pd.DataFrame:
    frame = observations.copy()
    frame["observation_month"] = pd.to_datetime(frame["observation_month"])
    frame["interest_rate_pct"] = pd.to_numeric(frame["interest_rate_pct"], errors="raise")
    rates = frame.pivot_table(
        index=["observation_month", "country_code"],
        columns="borrower_sector",
        values="interest_rate_pct",
        aggfunc="first",
    ).reset_index()
    rates.columns.name = None
    rates = rates.rename(
        columns={
            "households": "household_loan_rate_pct",
            "corporations": "corporate_loan_rate_pct",
        }
    )
    for column in ("household_loan_rate_pct", "corporate_loan_rate_pct"):
        if column not in rates:
            rates[column] = pd.NA
        rates[column] = pd.to_numeric(rates[column], errors="coerce")

    rates["household_corporate_rate_spread_pp"] = (
        rates["household_loan_rate_pct"] - rates["corporate_loan_rate_pct"]
    )
    for source, target in (
        ("household_loan_rate_pct", "household_rate_change_yoy_pp"),
        ("corporate_loan_rate_pct", "corporate_rate_change_yoy_pp"),
    ):
        prior = rates[["observation_month", "country_code", source]].copy()
        prior["observation_month"] += pd.DateOffset(years=1)
        prior = prior.rename(columns={source: "prior_rate"})
        rates = rates.merge(prior, on=["observation_month", "country_code"], how="left")
        rates[target] = rates[source] - rates.pop("prior_rate")
    return rates[MIR_COLUMNS].sort_values(["country_code", "observation_month"])


def add_bsi_metrics(observations: pd.DataFrame) -> pd.DataFrame:
    frame = observations.copy()
    frame["observation_month"] = pd.to_datetime(frame["observation_month"])
    frame["loan_stock"] = pd.to_numeric(frame["loan_stock"], errors="raise")
    frame["unit_multiplier"] = pd.to_numeric(frame["unit_multiplier"], errors="raise")
    frame["loan_stock_eur"] = frame["loan_stock"] * (10**frame["unit_multiplier"])

    prior = frame[["observation_month", "country_code", "loan_stock_eur"]].copy()
    prior["observation_month"] += pd.DateOffset(years=1)
    prior = prior.rename(columns={"loan_stock_eur": "prior_loan_stock_eur"})
    frame = frame.merge(prior, on=["observation_month", "country_code"], how="left")
    frame["loan_stock_change_yoy_pct"] = (
        (frame["loan_stock_eur"] - frame["prior_loan_stock_eur"])
        / frame["prior_loan_stock_eur"]
        * 100
    )
    frame["loan_stock_eur_billions"] = frame["loan_stock_eur"] / 1_000_000_000
    return frame[BSI_COLUMNS].sort_values(["country_code", "observation_month"])


def selected_date_bounds(
    selected_dates: date | tuple[date, ...],
    minimum: date,
    maximum: date,
) -> tuple[date, date]:
    if isinstance(selected_dates, tuple):
        if len(selected_dates) == 2:
            return selected_dates[0], selected_dates[1]
        if len(selected_dates) == 1:
            return selected_dates[0], selected_dates[0]
        return minimum, maximum
    return selected_dates, selected_dates


@st.cache_data(ttl=300)
def local_ecb_data() -> pd.DataFrame:
    path = SEEDS_DIR / "ecb_exchange_rates.csv"
    if not path.is_file():
        raise FileNotFoundError(f"ECB seed not found at {path}.")
    return add_fx_metrics(pd.read_csv(path))


@st.cache_data(ttl=300)
def local_mir_data() -> pd.DataFrame:
    path = SEEDS_DIR / "ecb_mir_interest_rates.csv"
    if not path.is_file():
        raise FileNotFoundError(
            f"ECB MIR seed not found at {path}. Run `python scripts/fetch_ecb_banking.py` first."
        )
    return add_lending_metrics(pd.read_csv(path))


@st.cache_data(ttl=300)
def local_bsi_data() -> pd.DataFrame:
    path = SEEDS_DIR / "ecb_bsi_loans.csv"
    if not path.is_file():
        raise FileNotFoundError(
            f"ECB BSI seed not found at {path}. Run `python scripts/fetch_ecb_banking.py` first."
        )
    return add_bsi_metrics(pd.read_csv(path))


@st.cache_data(ttl=300)
def bigquery_mart_data(
    project_id: str,
    dataset_id: str,
    table_name: str,
    columns: list[str],
) -> pd.DataFrame:
    from google.cloud import bigquery

    if not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project_id):
        raise ValueError("Enter a valid Google Cloud project ID.")
    if not re.fullmatch(r"[A-Za-z0-9_]+", dataset_id):
        raise ValueError("Dataset must contain only letters, numbers, and underscores.")

    order_by = "rate_date, currency" if table_name == "mart_fx_daily_analysis" else "observation_month"
    query = f"""
        SELECT {", ".join(columns)}
        FROM `{project_id}.{dataset_id}.{table_name}`
        ORDER BY {order_by}
    """
    client = bigquery.Client(project=project_id)
    frame = client.query(query).to_dataframe()
    if frame.empty:
        raise ValueError(f"The {table_name} mart has no rows. Run `dbt seed` and `dbt build` first.")
    for date_column in ("rate_date", "observation_month"):
        if date_column in frame:
            frame[date_column] = pd.to_datetime(frame[date_column])
    return frame


def render_fx_tab(data: pd.DataFrame) -> None:
    st.subheader("FX reference rates")
    available = sorted(data["currency"].dropna().unique().tolist())
    defaults = [currency for currency in ["GBP", "USD", "CHF"] if currency in available]
    if not defaults:
        defaults = available
    selected = st.multiselect("Currencies", available, default=defaults, key="fx_currencies")
    if not selected:
        st.warning("Select at least one currency.")
        return
    focus_currency = st.selectbox("Focus currency", selected, key="fx_focus")
    min_date = data["rate_date"].min().date()
    max_date = data["rate_date"].max().date()
    dates = st.date_input(
        "Rate period",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        key="fx_date_range",
    )
    start, end = selected_date_bounds(dates, min_date, max_date)
    filtered = data[
        data["currency"].isin(selected)
        & data["rate_date"].between(pd.Timestamp(start), pd.Timestamp(end))
    ].sort_values(["currency", "rate_date"])
    if filtered.empty:
        st.warning("No ECB observations match these filters.")
        return

    focus = filtered[filtered["currency"] == focus_currency].sort_values("rate_date")
    latest = focus.iloc[-1]
    period_change = (float(latest["eur_per_unit"]) / float(focus.iloc[0]["eur_per_unit"]) - 1) * 100
    metrics = st.columns(4)
    metrics[0].metric(f"Latest EUR per 1 {focus_currency}", f"€{latest['eur_per_unit']:.4f}")
    metrics[1].metric("Period change", f"{period_change:+.2f}%")
    volatility = latest["volatility_30d_pct"]
    metrics[2].metric(
        "30-observation volatility",
        f"{volatility:.3f}%" if pd.notna(volatility) else "Not enough observations",
    )
    metrics[3].metric("Latest ECB rate date", latest["rate_date"].strftime("%d %b %Y"))

    rate_col, movement_col = st.columns([1.4, 1])
    with rate_col:
        st.subheader("EUR value of each currency")
        chart = px.line(
            filtered,
            x="rate_date",
            y="eur_per_unit",
            color="currency",
            labels={"rate_date": "", "eur_per_unit": "EUR per currency unit", "currency": ""},
            template="plotly_dark",
        )
        st.plotly_chart(chart, width="stretch")
    with movement_col:
        st.subheader(f"Daily move: {focus_currency}")
        focus = focus.copy()
        focus["direction"] = focus["daily_pct_change"].ge(0).map({True: "Up", False: "Down"})
        chart = px.bar(
            focus.dropna(subset=["daily_pct_change"]),
            x="rate_date",
            y="daily_pct_change",
            color="direction",
            color_discrete_map={"Up": "#42d3c5", "Down": "#ff6b81"},
            labels={"rate_date": "", "daily_pct_change": "Change (%)", "direction": ""},
            template="plotly_dark",
        )
        st.plotly_chart(chart, width="stretch")

    st.subheader("Rolling 30-observation volatility")
    chart = px.line(
        filtered,
        x="rate_date",
        y="volatility_30d_pct",
        color="currency",
        labels={"rate_date": "", "volatility_30d_pct": "Volatility (%)", "currency": ""},
        template="plotly_dark",
    )
    st.plotly_chart(chart, width="stretch")
    st.dataframe(
        filtered[FX_COLUMNS].sort_values(["rate_date", "currency"], ascending=[False, True]),
        width="stretch",
        hide_index=True,
    )
    st.caption("ECB reference-rate analysis; not a trading recommendation or financial advice.")


def render_lending_tab(data: pd.DataFrame) -> None:
    st.subheader("Bank lending rates")
    st.caption(
        "ECB monthly rates on outstanding loans to households and corporations, "
        "shown as annualised percentages."
    )
    countries = sorted(data["country_code"].dropna().unique().tolist())
    defaults = [country for country in ["DE", "FR", "IT", "ES", "NL"] if country in countries]
    selected = st.multiselect("Countries", countries, default=defaults or countries, key="mir_countries")
    if not selected:
        st.warning("Select at least one country.")
        return
    min_date = data["observation_month"].min().date()
    max_date = data["observation_month"].max().date()
    dates = st.date_input(
        "Observation period",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        key="mir_date_range",
    )
    start, end = selected_date_bounds(dates, min_date, max_date)
    filtered = data[
        data["country_code"].isin(selected)
        & data["observation_month"].between(pd.Timestamp(start), pd.Timestamp(end))
    ].sort_values(["country_code", "observation_month"])
    if filtered.empty:
        st.warning("No ECB MIR observations match these filters.")
        return

    latest_month = filtered["observation_month"].max()
    latest = filtered[filtered["observation_month"] == latest_month]
    metrics = st.columns(3)
    metrics[0].metric("Latest month", latest_month.strftime("%b %Y"))
    metrics[1].metric(
        "Median household loan rate",
        f"{latest['household_loan_rate_pct'].median():.2f}%",
    )
    metrics[2].metric(
        "Median corporate loan rate",
        f"{latest['corporate_loan_rate_pct'].median():.2f}%",
    )

    long_rates = filtered.melt(
        id_vars=["observation_month", "country_code"],
        value_vars=["household_loan_rate_pct", "corporate_loan_rate_pct"],
        var_name="borrower_sector",
        value_name="interest_rate_pct",
    ).dropna(subset=["interest_rate_pct"])
    long_rates["borrower_sector"] = long_rates["borrower_sector"].map(
        {
            "household_loan_rate_pct": "Households",
            "corporate_loan_rate_pct": "Corporations",
        }
    )
    chart = px.line(
        long_rates,
        x="observation_month",
        y="interest_rate_pct",
        color="country_code",
        line_dash="borrower_sector",
        labels={
            "observation_month": "",
            "interest_rate_pct": "Annualised rate (%)",
            "country_code": "Country",
            "borrower_sector": "Borrower",
        },
        template="plotly_dark",
    )
    st.plotly_chart(chart, width="stretch")

    latest_spreads = latest.dropna(subset=["household_corporate_rate_spread_pp"]).sort_values(
        "household_corporate_rate_spread_pp"
    )
    chart = px.bar(
        latest_spreads,
        x="country_code",
        y="household_corporate_rate_spread_pp",
        color="household_corporate_rate_spread_pp",
        color_continuous_scale="Tealrose",
        labels={
            "country_code": "Country",
            "household_corporate_rate_spread_pp": "Household minus corporate rate (pp)",
        },
        template="plotly_dark",
    )
    st.subheader("Household vs corporate rate spread")
    st.plotly_chart(chart, width="stretch")
    st.dataframe(
        filtered.sort_values(["observation_month", "country_code"], ascending=[False, True]),
        width="stretch",
        hide_index=True,
    )


def render_credit_tab(data: pd.DataFrame) -> None:
    st.subheader("Bank credit to euro-area non-MFIs")
    st.caption(
        "BSI stocks are reported by MFIs in each country and cover counterparties "
        "across the euro area; they are not domestic-only lending totals."
    )
    countries = sorted(data["country_code"].dropna().unique().tolist())
    defaults = [country for country in ["DE", "FR", "IT", "ES", "NL"] if country in countries]
    selected = st.multiselect("Reporting countries", countries, default=defaults or countries, key="bsi_countries")
    if not selected:
        st.warning("Select at least one country.")
        return
    min_date = data["observation_month"].min().date()
    max_date = data["observation_month"].max().date()
    dates = st.date_input(
        "Observation period",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        key="bsi_date_range",
    )
    start, end = selected_date_bounds(dates, min_date, max_date)
    filtered = data[
        data["country_code"].isin(selected)
        & data["observation_month"].between(pd.Timestamp(start), pd.Timestamp(end))
    ].sort_values(["country_code", "observation_month"])
    if filtered.empty:
        st.warning("No ECB BSI observations match these filters.")
        return

    latest_month = filtered["observation_month"].max()
    latest = filtered[filtered["observation_month"] == latest_month]
    metrics = st.columns(3)
    metrics[0].metric("Latest month", latest_month.strftime("%b %Y"))
    metrics[1].metric(
        "Combined reported loan stock",
        f"€{latest['loan_stock_eur_billions'].sum():,.0f}bn",
    )
    metrics[2].metric(
        "Median year-over-year change",
        f"{latest['loan_stock_change_yoy_pct'].median():+.2f}%",
    )
    chart = px.line(
        filtered,
        x="observation_month",
        y="loan_stock_eur_billions",
        color="country_code",
        labels={
            "observation_month": "",
            "loan_stock_eur_billions": "Loan stock (EUR billions)",
            "country_code": "Reporting country",
        },
        template="plotly_dark",
    )
    st.plotly_chart(chart, width="stretch")

    latest_growth = latest.dropna(subset=["loan_stock_change_yoy_pct"]).sort_values(
        "loan_stock_change_yoy_pct"
    )
    chart = px.bar(
        latest_growth,
        x="country_code",
        y="loan_stock_change_yoy_pct",
        color="loan_stock_change_yoy_pct",
        color_continuous_scale="Tealrose",
        labels={
            "country_code": "Reporting country",
            "loan_stock_change_yoy_pct": "Year-over-year change (%)",
        },
        template="plotly_dark",
    )
    st.subheader("Latest year-over-year credit change")
    st.plotly_chart(chart, width="stretch")
    st.dataframe(
        filtered.sort_values(["observation_month", "country_code"], ascending=[False, True]),
        width="stretch",
        hide_index=True,
    )


def main() -> None:
    st.set_page_config(
        page_title="EuroScope | EU Financial Analytics",
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.title("EuroScope")
    st.caption("ECB FX, lending-rate, and bank balance-sheet analytics")

    with st.sidebar:
        st.header("Data connection")
        source = st.radio("Data source", ["ECB CSV files", "BigQuery marts"])
        project_id = st.text_input(
            "Google Cloud project ID",
            value=os.getenv("BIGQUERY_PROJECT_ID", ""),
            disabled=source != "BigQuery marts",
        )
        dataset_id = st.text_input(
            "dbt marts dataset",
            value=os.getenv("BIGQUERY_DATASET", "eu_financial_data_platform_dev_marts"),
            disabled=source != "BigQuery marts",
        )

    try:
        if source == "ECB CSV files":
            fx_data = local_ecb_data()
            mir_data = local_mir_data()
            bsi_data = local_bsi_data()
            st.info(
                "Showing checked-in ECB CSV snapshots. Refresh FX with "
                "`python scripts/fetch_ecb_fx.py` and banking data with "
                "`python scripts/fetch_ecb_banking.py`."
            )
        else:
            fx_data = bigquery_mart_data(
                project_id.strip(), dataset_id.strip(), "mart_fx_daily_analysis", FX_COLUMNS
            )
            mir_data = bigquery_mart_data(
                project_id.strip(), dataset_id.strip(), "mart_eu_lending_rates", MIR_COLUMNS
            )
            bsi_data = bigquery_mart_data(
                project_id.strip(), dataset_id.strip(), "mart_eu_bank_credit", BSI_COLUMNS
            )
    except ValueError as error:
        st.error(str(error))
        st.stop()
    except FileNotFoundError as error:
        st.error(str(error))
        st.stop()
    except ImportError as error:
        st.error(f"Install the dashboard dependencies before using BigQuery: {error}")
        st.stop()
    except (DefaultCredentialsError, GoogleAPIError, OSError) as error:
        st.error(f"Could not load the selected data: {error}")
        st.stop()

    fx_tab, lending_tab, credit_tab = st.tabs(
        ["FX analytics", "Lending rates", "Bank credit"]
    )
    with fx_tab:
        render_fx_tab(fx_data)
    with lending_tab:
        render_lending_tab(mir_data)
    with credit_tab:
        render_credit_tab(bsi_data)


if __name__ == "__main__":
    main()
