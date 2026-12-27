"""Downloads the public files behind the New York taxi example (about 1 GB) into data/raw, which Git ignores.

    python -m bench.get_taxi
"""
import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
TAXI = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_{}.parquet"
MONTHS = [f"{y}-{m:02}" for y in (2023, 2024, 2025) for m in range(1, 13) if "2023-10" <= f"{y}-{m:02}" <= "2025-03"]
WEATHER = ("https://archive-api.open-meteo.com/v1/archive?latitude=40.7794&longitude=-73.9692&start_date=2023-10-01&end_date=2025-03-31"
           "&daily=precipitation_sum,snowfall_sum,temperature_2m_mean&timezone=America%2FNew_York")


def get(month: str) -> str:
    url, out = TAXI.format(month), RAW / f"yellow_{month}.parquet"
    with urllib.request.urlopen(url, timeout=60) as r:
        size = int(r.headers["Content-Length"])
        if out.exists() and out.stat().st_size == size:
            return f"{month} already here"
        part = out.with_suffix(".part")
        with open(part, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
    if part.stat().st_size != size:
        raise OSError(f"{month} is incomplete")
    with open(part, "rb") as f:
        head = f.read(4)
        f.seek(-4, 2)
        if head != b"PAR1" or f.read() != b"PAR1":
            raise OSError(f"{month} is not a Parquet file")
    part.replace(out)
    return f"{month} {size / 1e6:.0f} MB"


def retry(month: str) -> str:
    for n in range(4):
        try:
            return get(month)
        except OSError as e:
            err = e
    return f"{month} FAILED: {err}"


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(WEATHER, timeout=60) as r:
        w = json.load(r)
    (RAW / "weather.json").write_text(json.dumps(w), encoding="utf-8")
    print("weather", len(w["daily"]["time"]), "days", flush=True)
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(retry, MONTHS):
            print(line, flush=True)
