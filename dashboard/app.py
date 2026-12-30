from __future__ import annotations

import os
import re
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
ECB_SEED = (
    Path(__file__).resolve().parents[1]
    / "dbt"
    / "eu_financial_data_platform"
    / "seeds"
    / "ecb_exchange_rates.csv"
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


@st.cache_data(ttl=300)
def local_ecb_data() -> pd.DataFrame:
    if not ECB_SEED.is_file():
        raise FileNotFoundError(
            f"ECB seed not found at {ECB_SEED}. Run `python scripts/fetch_ecb_fx.py` first."
        )
    return add_fx_metrics(pd.read_csv(ECB_SEED))


@st.cache_data(ttl=300)
def bigquery_data(project_id: str, dataset_id: str) -> pd.DataFrame:
    from google.cloud import bigquery

    if not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project_id):
        raise ValueError("Enter a valid Google Cloud project ID.")
    if not re.fullmatch(r"[A-Za-z0-9_]+", dataset_id):
        raise ValueError("Dataset must contain only letters, numbers, and underscores.")

    query = f"""
        SELECT {", ".join(FX_COLUMNS)}
        FROM `{project_id}.{dataset_id}.mart_fx_daily_analysis`
        ORDER BY currency, rate_date
    """
    client = bigquery.Client(project=project_id)
    frame = client.query(query).to_dataframe()
    if frame.empty:
        raise ValueError("The FX mart has no rows. Run `dbt seed` and `dbt build` first.")
    frame["rate_date"] = pd.to_datetime(frame["rate_date"])
    return frame


def main() -> None:
    st.set_page_config(
        page_title="EuroScope | FX Analytics",
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.title("EuroScope")
    st.caption("ECB reference exchange rates, currency moves, and rolling volatility")

    with st.sidebar:
        st.header("Data and filters")
        source = st.radio("Data source", ["ECB rates (local CSV)", "BigQuery marts"])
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
        if source == "ECB rates (local CSV)":
            data = local_ecb_data()
            st.info(
                "Showing public ECB reference rates from the checked-in CSV. "
                "Refresh them with `python scripts/fetch_ecb_fx.py`."
            )
        else:
            data = bigquery_data(project_id.strip(), dataset_id.strip())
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

    available_currencies = sorted(data["currency"].dropna().unique().tolist())
    default_currencies = [currency for currency in ["GBP", "USD", "CHF"] if currency in available_currencies]
    if not default_currencies:
        default_currencies = available_currencies

    with st.sidebar:
        selected_currencies = st.multiselect(
            "Currencies",
            options=available_currencies,
            default=default_currencies,
        )
        if not selected_currencies:
            st.warning("Select at least one currency.")
            st.stop()
        focus_currency = st.selectbox("Focus currency", options=selected_currencies)
        date_range = st.date_input(
            "Rate period",
            value=(data["rate_date"].min().date(), data["rate_date"].max().date()),
            min_value=data["rate_date"].min().date(),
            max_value=data["rate_date"].max().date(),
        )

    if isinstance(date_range, tuple) and len(date_range) == 2:
        start, end = date_range
    elif isinstance(date_range, tuple) and date_range:
        start = end = date_range[0]
    else:
        start = end = data["rate_date"].max().date()
    start = pd.Timestamp(start or data["rate_date"].min().date())
    end = pd.Timestamp(end or data["rate_date"].max().date())
    filtered = data[
        data["currency"].isin(selected_currencies)
        & data["rate_date"].between(start, end)
    ].sort_values(["currency", "rate_date"])
    if filtered.empty:
        st.warning("No ECB observations match these filters.")
        st.stop()

    focus = filtered[filtered["currency"] == focus_currency].sort_values("rate_date")
    first_rate = float(focus.iloc[0]["eur_per_unit"])
    latest = focus.iloc[-1]
    latest_rate = float(latest["eur_per_unit"])
    period_change = (latest_rate / first_rate - 1) * 100
    latest_volatility = latest["volatility_30d_pct"]

    kpis = st.columns(4)
    kpis[0].metric(f"Latest EUR per 1 {focus_currency}", f"€{latest_rate:.4f}")
    kpis[1].metric("Period change", f"{period_change:+.2f}%")
    kpis[2].metric(
        "30-observation volatility",
        f"{latest_volatility:.3f}%" if pd.notna(latest_volatility) else "Not enough observations",
    )
    kpis[3].metric("Latest ECB rate date", latest["rate_date"].strftime("%d %b %Y"))

    rate_col, movement_col = st.columns([1.4, 1])
    with rate_col:
        st.subheader("EUR value of each currency")
        rate_chart = px.line(
            filtered,
            x="rate_date",
            y="eur_per_unit",
            color="currency",
            labels={"rate_date": "", "eur_per_unit": "EUR per currency unit", "currency": ""},
            template="plotly_dark",
        )
        rate_chart.update_layout(legend=dict(orientation="h", y=1.08), margin=dict(l=12, r=12, t=22, b=12))
        st.plotly_chart(rate_chart, width="stretch")

    with movement_col:
        st.subheader(f"Daily move: {focus_currency}")
        focus["direction"] = focus["daily_pct_change"].ge(0).map({True: "Up", False: "Down"})
        movement_chart = px.bar(
            focus.dropna(subset=["daily_pct_change"]),
            x="rate_date",
            y="daily_pct_change",
            color="direction",
            color_discrete_map={"Up": "#42d3c5", "Down": "#ff6b81"},
            labels={"rate_date": "", "daily_pct_change": "Change (%)", "direction": ""},
            template="plotly_dark",
        )
        movement_chart.update_layout(showlegend=False, margin=dict(l=12, r=12, t=22, b=12))
        st.plotly_chart(movement_chart, width="stretch")

    st.subheader("Rolling 30-observation volatility")
    volatility_chart = px.line(
        filtered,
        x="rate_date",
        y="volatility_30d_pct",
        color="currency",
        labels={"rate_date": "", "volatility_30d_pct": "Volatility (%)", "currency": ""},
        template="plotly_dark",
    )
    volatility_chart.update_layout(legend=dict(orientation="h", y=1.08), margin=dict(l=12, r=12, t=22, b=12))
    st.plotly_chart(volatility_chart, width="stretch")

    st.subheader("ECB observations")
    st.dataframe(
        filtered[FX_COLUMNS].sort_values(["rate_date", "currency"], ascending=[False, True]),
        width="stretch",
        hide_index=True,
    )
    st.caption("Reference-rate analysis only; not a trading recommendation or financial advice.")


if __name__ == "__main__":
    main()
