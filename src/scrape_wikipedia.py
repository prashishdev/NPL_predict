""" Fetch NPL season pages from Wikipedia and store the raw HTML in data/raw/."""

import argparse
import sys
from pathlib import Path
import requests

import re
from bs4 import BeautifulSoup
import pandas as pd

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

# same franchise, renamed between seasons — one canonical name for the model
TEAM_FIXES = {"Kathmandu Gurkhas": "Kathmandu Gorkhas"}


def fix_team(name: str | None) -> str | None:
    if name is None:
        return None
    return TEAM_FIXES.get(name, name)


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


def html_to_text(fragment: str) -> str:
    soup = BeautifulSoup(fragment, "lxml")
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = soup.get_text(separator=" ")
    text = re.sub(r"\[\d+\]", "", text)       # drop citation markers like [50]
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_match_block(season: int, match_no: int, fragment: str) -> dict | None:
    text = html_to_text(fragment)

    # date: "26 October 2026"
    date_m = re.search(r"(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})", text)
    if not date_m:
        return None
    date = pd.to_datetime(date_m.group(1), format="%d %B %Y")

    # score table is always TeamA | v | TeamB — the "v" cell uniquely identifies it
    soup = BeautifulSoup(fragment, "lxml")
    team_a = team_b = score_a = score_b = None
    for table in soup.find_all("table"):
        cells = table.find_all("td")
        if len(cells) >= 3 and cells[1].get_text(strip=True).lower() == "v":
            def pull(td):
                bold = td.find("b")
                name = bold.get_text(strip=True) if bold else None
                full = td.get_text(" ", strip=True)
                score = full.replace(name or "", "", 1).strip()
                return name, score
            team_a, score_a = pull(cells[0])
            team_b, score_b = pull(cells[2])
            break
    if not (team_a and team_b):
        return None
    team_a, team_b = fix_team(team_a), fix_team(team_b)

    # result: win / abandoned / tied / upcoming (fixture exists, not yet played)
    if "Match abandoned" in text or re.search(r"no result", text, re.I):
        result_type, winner, margin = "no_result", "", ""
    elif "Match tied" in text:
        so = re.search(r"([A-Za-z][A-Za-z' ]+?)\s+won the Super Over", text)
        result_type = "win"
        winner = so.group(1).strip() if so else ""
        margin = "tie/super over"
    else:
        result_m = re.search(
            r"([A-Za-z][A-Za-z' ]+?)\s+won by\s+([^U]{3,60}?)(?:\s+Umpires|\s+Player of|\s+Tribhuvan|\s*$)",
            text,
        )
        if result_m:
            result_type = "win"
            winner = fix_team(result_m.group(1).strip())
            margin = result_m.group(2).strip().rstrip(".")
        elif not score_a and not score_b:
            result_type, winner, margin = "upcoming", "", ""   # e.g. Final with TBD
        else:
            result_type, winner, margin = "unknown", "", ""

    toss_m = re.search(r"([A-Za-z][A-Za-z' ]+?)\s+won the toss", text)
    toss_winner = fix_team(toss_m.group(1).strip()) if toss_m else ""
    venue = "TU Ground, Kirtipur" if "Tribhuvan University" in text else ""

    return {
        "season": season,
        "match_id": f"{season}-{match_no:02d}",
        "match_no": match_no,
        "date": date,
        "stage": "league" if match_no <= 28 else "playoff",
        "team_a": team_a,
        "team_b": team_b,
        "score_a": score_a,
        "score_b": score_b,
        "winner": winner if result_type == "win" else "",
        "result_type": result_type,
        "margin": margin,
        "toss_winner": toss_winner,
        "venue": venue,
    }


def parse_season(season: int, html_path: Path) -> list[dict]:
    html = html_path.read_text(encoding="utf-8")
    # split on match anchors; captured group keeps the match number
    parts = re.split(r'id="match(\d+)"', html)
    rows = []
    for i in range(1, len(parts) - 1, 2):
        match_no = int(parts[i])
        row = parse_match_block(season, match_no, parts[i + 1])
        if row is None:
            print(f"  WARN: could not parse {season} match {match_no}")
            continue
        rows.append(row)

    # Wikipedia reuses an anchor number for two playoff matches on the same day
    # (e.g. 2024 match 29) — disambiguate the id without losing match_no ordering
    seen: dict[int, int] = {}
    for row in rows:
        n = row["match_no"]
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            row["match_id"] = f"{row['season']}-{n:02d}{chr(96 + seen[n])}"
    return rows


def build_csv(years: list[int]) -> Path:
    all_rows: list[dict] = []
    for year in years:
        path = RAW_DIR / f"npl_{year}.html"
        if not path.exists():
            print(f"missing {path} — run without --skip-fetch first")
            continue
        rows = parse_season(year, path)
        print(f"{year}: parsed {len(rows)} matches")
        all_rows.extend(rows)

    df = pd.DataFrame(all_rows)
    df = df.sort_values(["season", "match_no"]).reset_index(drop=True)

    out_dir = Path(__file__).resolve().parent.parent / "data" / "processed"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "matches.csv"
    df.to_csv(out, index=False)
    print(f"wrote {out}  shape={df.shape}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape + parse NPL season pages")
    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        default=[2024, 2025, 2026],
        help="Season years (default: 2024 2025 2026)",
    )
    parser.add_argument(
        "--skip-fetch",
        action="store_true",
        help="Parse already-saved HTML only (no network)",
    )
    args = parser.parse_args()

    if not args.skip_fetch:
        for year in args.years:
            if year in SEASON_URLS:
                fetch_season(year)

    build_csv(args.years)


if __name__ == "__main__":
    main()
