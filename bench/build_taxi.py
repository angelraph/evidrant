"""Turns the raw taxi files into the small daily totals the app ships with (data/taxi).

    python -m bench.get_taxi      # first
    python -m bench.build_taxi

Cleaning rules, each counted in data/taxi/cleaning.json:
  - the pickup date must fall inside the file's own month
  - the amount must be above $0 (negative rows are voids and refunds)
  - the amount must be at most $1,000 (one January 2025 trip is recorded at $863,380.37)

check.json holds the city's fee total for January 2025, summed straight from the trips, to test the answer afterwards.
"""
import json

import duckdb
import pandas as pd

from evidrant.intake import save
from evidrant.dataset import Dataset

from .get_taxi import RAW

OUT = RAW.parent / "taxi"
# Taxi zones in Manhattan south of 60th Street.
BELOW_60 = (4, 12, 13, 45, 48, 50, 68, 79, 87, 88, 90, 100, 107, 113, 114, 125, 137, 144, 148, 158, 161, 162, 163, 164, 170, 186, 209, 211,
            224, 229, 230, 231, 232, 233, 234, 246, 249, 261)
AIRPORTS = (1, 132, 138)
NOTE = ("Real trips: yellow taxis in New York City, from public city records. Amounts are what passengers were charged, without cash tips. "
        "Trips at $0 or less, or above $1,000, are left out. Weather data by Open-Meteo.com (CC BY 4.0).")


def main() -> None:
    db = duckdb.connect()
    db.execute("SET threads=2; SET memory_limit='1500MB'")
    db.execute(f"""CREATE VIEW t AS SELECT tpep_pickup_datetime::DATE AS d, total_amount AS amt, PULocationID AS p, DOLocationID AS q, payment_type AS pay,
        cbd_congestion_fee AS fee, (regexp_extract(filename, '(20..-..)[.]parquet', 1) || '-01')::DATE AS m
        FROM read_parquet('{RAW.as_posix()}/yellow_*.parquet', union_by_name=true, filename=true)""")
    ok_date, ok_amt = "date_trunc('month', d) = m", "amt > 0 AND amt <= 1000"
    cleaning = db.execute(f"""SELECT strftime(m, '%Y-%m') AS month, count(*) AS trips, count(*) FILTER (NOT {ok_date}) AS wrong_month,
        count(*) FILTER (amt <= 0) AS zero_or_negative, round(sum(amt) FILTER (amt <= 0), 2) AS zero_or_negative_usd,
        count(*) FILTER (amt > 1000) AS above_1000, round(coalesce(sum(amt) FILTER (amt > 1000), 0), 2) AS above_1000_usd
        FROM t GROUP BY 1 ORDER BY 1""").df()
    db.execute(f"""CREATE TABLE c AS SELECT d AS date,
        CASE WHEN p IN {AIRPORTS} OR q IN {AIRPORTS} THEN 'Airport trips' WHEN p IN {BELOW_60} OR q IN {BELOW_60} THEN 'Manhattan below 60th St'
             ELSE 'Everywhere else' END AS area,
        CASE pay WHEN 0 THEN 'Flex Fare (app)' WHEN 1 THEN 'Card' WHEN 2 THEN 'Cash' ELSE 'Other' END AS payment,
        count(*) AS n, CAST(sum(round(amt * 100)) AS BIGINT) AS cents, count(*) FILTER (fee > 0) AS fee_n, CAST(sum(round(coalesce(fee, 0) * 100)) AS BIGINT) AS fee_cents
        FROM t WHERE {ok_date} AND {ok_amt} GROUP BY ALL ORDER BY ALL""")
    rows = db.execute("SELECT date, area, payment, n, cents, fee_cents AS fee FROM c ORDER BY ALL").df()
    w = json.loads((RAW / "weather.json").read_text(encoding="utf-8"))["daily"]
    drv = pd.DataFrame({"rain and snow (mm)": w["precipitation_sum"], "snowfall (cm)": w["snowfall_sum"], "temperature (C)": w["temperature_2m_mean"]},
                       index=pd.to_datetime(w["time"]))
    assert not drv.isna().any().any()
    save(Dataset(rows, ["area", "payment"], drv, name="New York yellow taxis", unit="trip", note=NOTE, fee_name="Manhattan congestion fee"), OUT)
    (OUT / "cleaning.json").write_text(cleaning.to_json(orient="records", indent=1), encoding="utf-8")
    fee = db.execute("""SELECT area, payment, sum(n)::BIGINT AS trips, sum(fee_n)::BIGINT AS trips_with_fee, sum(fee_cents)::BIGINT AS fee_cents
        FROM c WHERE date BETWEEN '2025-01-01' AND '2025-01-31' GROUP BY ALL ORDER BY ALL""").df()
    (OUT / "check.json").write_text(json.dumps({"what": "The city's congestion fee in January 2025, summed from the trips", "rows": fee.to_dict("records")}, indent=1), encoding="utf-8")
    print(cleaning.to_string(), fee.to_string(), len(rows), sep="\n")


if __name__ == "__main__":
    main()
