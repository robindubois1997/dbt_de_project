"""Refresh selected ECB MIR and BSI monthly observations."""

from __future__ import annotations

import argparse
import csv
import io
import urllib.request
from decimal import Decimal
from pathlib import Path


COUNTRIES = ("AT", "BE", "DE", "ES", "FI", "FR", "IE", "IT", "NL", "PT")
START_PERIOD = "2015-01"
SEEDS_DIR = (
    Path(__file__).resolve().parents[1]
    / "dbt"
    / "eu_financial_data_platform"
    / "seeds"
)
MIR_OUTPUT = SEEDS_DIR / "ecb_mir_interest_rates.csv"
BSI_OUTPUT = SEEDS_DIR / "ecb_bsi_loans.csv"
MIR_FIELDS = [
    "observation_month",
    "country_code",
    "borrower_sector",
    "interest_rate_pct",
    "observation_status",
    "series_key",
    "series_title",
]
BSI_FIELDS = [
    "observation_month",
    "country_code",
    "loan_stock",
    "unit",
    "unit_multiplier",
    "observation_status",
    "series_key",
    "series_title",
]
ECB_BASE_URL = "https://data-api.ecb.europa.eu/service/data"


def fetch_csv(dataset: str, series_key: str, start_period: str) -> list[dict[str, str]]:
    url = (
        f"{ECB_BASE_URL}/{dataset}/{series_key}"
        f"?startPeriod={start_period}&format=csvdata"
    )
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "eu-financial-data-platform/1.0"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        content = response.read().decode("utf-8")
    return list(csv.DictReader(io.StringIO(content)))


def month_start(value: str) -> str:
    if len(value) != 7 or value[4] != "-":
        raise ValueError(f"Unexpected monthly ECB period: {value!r}")
    return f"{value}-01"


def fetch_mir(start_period: str) -> list[dict[str, str]]:
    areas = "+".join(COUNTRIES)
    series_key = f"M.{areas}.B.A20.A.R.A.2240+2250.EUR.O"
    rows = fetch_csv("MIR", series_key, start_period)
    result = []
    for row in rows:
        if not row.get("OBS_VALUE"):
            continue
        borrower_sectors = {"2240": "corporations", "2250": "households"}
        sector_code = row["BS_COUNT_SECTOR"]
        if sector_code not in borrower_sectors:
            raise ValueError(f"Unexpected MIR borrower sector: {sector_code}")
        result.append(
            {
                "observation_month": month_start(row["TIME_PERIOD"]),
                "country_code": row["REF_AREA"],
                "borrower_sector": borrower_sectors[sector_code],
                "interest_rate_pct": row["OBS_VALUE"],
                "observation_status": row.get("OBS_STATUS", ""),
                "series_key": row["KEY"],
                "series_title": row.get("TITLE", ""),
            }
        )
    return result


def fetch_bsi(start_period: str) -> list[dict[str, str]]:
    areas = "+".join(COUNTRIES)
    series_key = f"M.{areas}.N.A.A20.A.1.U2.2000.Z01.E"
    rows = fetch_csv("BSI", series_key, start_period)
    result = []
    for row in rows:
        if not row.get("OBS_VALUE"):
            continue
        decimal_places = int(row["DECIMALS"])
        if decimal_places < 0:
            raise ValueError(f"Unexpected BSI decimal precision: {decimal_places}")
        quantum = Decimal(1).scaleb(-decimal_places)
        loan_stock = format(Decimal(row["OBS_VALUE"]).quantize(quantum), "f")
        result.append(
            {
                "observation_month": month_start(row["TIME_PERIOD"]),
                "country_code": row["REF_AREA"],
                "loan_stock": loan_stock,
                "unit": row.get("UNIT", ""),
                "unit_multiplier": row.get("UNIT_MULT", ""),
                "observation_status": row.get("OBS_STATUS", ""),
                "series_key": row["KEY"],
                "series_title": row.get("TITLE", ""),
            }
        )
    return result


def write_seed(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    if not rows:
        raise ValueError(f"ECB returned no usable observations for {path.name}")
    unique_keys = {
        (row["series_key"], row["observation_month"])
        for row in rows
    }
    if len(unique_keys) != len(rows):
        raise ValueError(f"ECB returned duplicate series/month rows for {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--start-period",
        default=START_PERIOD,
        help="First month to fetch in YYYY-MM format (default: %(default)s).",
    )
    args = parser.parse_args()
    if (
        len(args.start_period) != 7
        or args.start_period[4] != "-"
        or not args.start_period[:4].isdigit()
        or not args.start_period[5:].isdigit()
        or not 1 <= int(args.start_period[5:]) <= 12
    ):
        parser.error("--start-period must be a valid YYYY-MM value")

    mir_rows = fetch_mir(args.start_period)
    bsi_rows = fetch_bsi(args.start_period)
    write_seed(MIR_OUTPUT, MIR_FIELDS, mir_rows)
    write_seed(BSI_OUTPUT, BSI_FIELDS, bsi_rows)
    print(f"Wrote {len(mir_rows)} MIR observations to {MIR_OUTPUT}")
    print(f"Wrote {len(bsi_rows)} BSI observations to {BSI_OUTPUT}")


if __name__ == "__main__":
    main()
