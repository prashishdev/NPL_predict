""" Fetch NPL season pages from Wikipedia and store the raw HTML in data/raw/."""

import argparse
import sys
from pathlib import Path
import requests

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

# Wikipedia blocks default Python user agents, so we need to set a custom one.
HEADERS = {
    "User-Agent": "NPL-Predict/1.0 (prediction project; contact:student@example.com)"
}

SEASON_URLS = {
    2024: "https://en.wikipedia.org/wiki/2024_Nepal_Premier_League",
    2025: "https://en.wikipedia.org/wiki/2025_Nepal_Premier_League",
    2026: "https://en.wikipedia.org/wiki/2026_Nepal_Premier_League",
}


def fetch_season(year: int) -> Path:
    # Download one season page from Wikipedia and save it. Returns the file path of the saved HTML file.
    url = SEASON_URLS[year]
    print(f"Getting {url}...")
    resp = requests.get(url, headers=HEADERS, timeout=30)
    if resp.status_code != 200:
        raise SystemExit(f"Failed to fetch {url} -> HTTP {resp.status_code}")
    if len(resp.content) < 50_000:
        raise SystemExit(f"FAILED {url} -> only {len(resp.content)} bytes (suspicious)")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = RAW_DIR / f"npl_{year}.html"
    out.write_bytes(resp.content)      # bytes, not text(str)-> safe for any encoding
    print(f"Saved {out} ({len(resp.content):,} bytes)")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape NPL season pages from Wikipedia")
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=[2024, 2025, 2026],
        help="Season years to scrape (default: 2024, 2025, 2026)",
    )
    args = parser.parse_args()

    for year in args.years:
        if year not in SEASON_URLS:
            print(f"Skipping unknown year {year}: no URL defined", file=sys.stderr)
            continue
        fetch_season(year)
    print("Done.")


if __name__ == "__main__":
    main()
