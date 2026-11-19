"""Quality checks for the scraped match data. Run after scrape_wikipedia.py."""

from pathlib import Path

import pandas as pd

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "processed" / "matches.csv"

REAL_TEAMS = {
    "Biratnagar Kings",
    "Chitwan Rhinos",
    "Janakpur Bolts",
    "Karnali Yaks",
    "Kathmandu Gorkhas",
    "Lumbini Lions",
    "Pokhara Avengers",
    "Sudurpaschim Royals",
}


def load() -> pd.DataFrame:
    if not CSV_PATH.exists():
        raise SystemExit(f"missing {CSV_PATH} — run scrape_wikipedia.py first")
    return pd.read_csv(CSV_PATH, parse_dates=["date"])


def check(df: pd.DataFrame) -> None:
    # 1. complete scrape: 32 matches per season
    counts = df.groupby("season").size().to_dict()
    assert counts == {2024: 32, 2025: 32, 2026: 32}, f"match counts: {counts}"

    # 2. exactly the 8 expected franchises; TBD allowed only as future placeholder
    teams = set(df.team_a.dropna()) | set(df.team_b.dropna())
    assert teams - {"TBD"} == REAL_TEAMS, f"team set: {teams}"
    bad_tbd = df[(df.team_a == "TBD") | (df.team_b == "TBD")]
    assert (bad_tbd.result_type == "upcoming").all(), "TBD outside upcoming fixtures"

    # 3. no unclassified results
    unknown = df[df.result_type == "unknown"]
    assert unknown.empty, f"unknown results: {unknown.match_id.tolist()}"

    # 4. every decided match names a winner that actually played
    wins = df[df.result_type == "win"]
    assert ((wins.winner == wins.team_a) | (wins.winner == wins.team_b)).all(), "winner not a participant"
    assert wins.winner.notna().all(), "win missing in a decided match"

    # 5. dates in season, valid stage labels, unique match ids
    assert df.date.dt.year.between(2024, 2026).all(), "date year out of range"
    assert set(df.stage.unique()) == {"league", "playoff"}, f"stages: {df.stage.unique()}"
    assert df.match_id.is_unique, "duplicate match_id"


def main() -> None:
    df = load()
    check(df)
    print(f"OK — {len(df)} matches, {df.season.nunique()} seasons, "
          f"{len(REAL_TEAMS)} teams, {df.result_type.value_counts().to_dict()}")


if __name__ == "__main__":
    main()
