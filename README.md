A ML pipeline that predicts the Nepal Premier League(NPL) Season 3 champion from the data of seasons 1-3(source Wikipedia).
- Setup: 'python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt'
- Run: 'python src/scrape_wikipedia.py && python src/validate_data.py'
- Output: 'data/processed matches.csv' 
        > (next) EDA notebook > model > champion probabilities in 'reports/'.
