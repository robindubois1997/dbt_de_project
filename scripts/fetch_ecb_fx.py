"""Refresh the dbt FX seed from the ECB Data Portal's reference rates."""

from __future__ import annotations

import csv
import io
import urllib.request
from datetime import date, timedelta
from pathlib import Path


ECB_SERIES = "D.GBP+USD+CHF.EUR.SP00.A"
OUTPUT = (
    Path(__file__).resolve().parents[1]
    / "dbt"
    / "eu_financial_data_platform"
    / "seeds"
    / "ecb_exchange_rates.csv"
)


def fetch_rates(start_date: date, end_date: date) -> list[dict[str, str]]:
    """Fetch ECB reference rates and return EUR value per currency unit."""
    url = (
        "https://data-api.ecb.europa.eu/service/data/EXR/"
        f"{ECB_SERIES}?startPeriod={start_date.isoformat()}"
        f"&endPeriod={end_date.isoformat()}&format=csvdata"
    )
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "eu-financial-risk-platform/1.0"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read().decode("utf-8")

    foreign_currency_rates = [
        {"rate_date": row["TIME_PERIOD"], "currency": row["CURRENCY"],
         "eur_per_unit": f"{1 / float(row['OBS_VALUE']):.8f}"}
        for row in csv.DictReader(io.StringIO(content))
        if row.get("OBS_VALUE") and float(row["OBS_VALUE"]) > 0
    ]
    eur_rates = [
        {"rate_date": rate_date, "currency": "EUR", "eur_per_unit": "1.00000000"}
        for rate_date in sorted({row["rate_date"] for row in foreign_currency_rates})
    ]
    rates = foreign_currency_rates + eur_rates
    if not rates:
        raise ValueError(f"ECB returned no usable FX rates for {start_date} through {end_date}")
    return sorted(rates, key=lambda row: (row["rate_date"], row["currency"]))


def main() -> None:
    end_date = date.today()
    start_date = end_date - timedelta(days=365)
    rates = fetch_rates(start_date, end_date)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=["rate_date", "currency", "eur_per_unit"])
        writer.writeheader()
        writer.writerows(rates)
    print(f"Wrote {len(rates)} ECB rates to {OUTPUT}")


if __name__ == "__main__":
    main()
