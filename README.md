# Buzz vs. Build

Is a technology hype or real? See whether developer activity backs up the talk.

Buzz vs. Build compares how much Hacker News talks about a topic with how much
GitHub is building it, month by month.

## Run the app

    source .venv/bin/activate
    pip install -r requirements.txt
    set -a; source .env; set +a     # optional: loads ANTHROPIC_API_KEY for ✦ Suggest terms
    python -m streamlit run app/streamlit_app.py

Without `ANTHROPIC_API_KEY`, the app works as usual and the ✦ Suggest terms
button is hidden. Put the key in `.env` as `ANTHROPIC_API_KEY=sk-ant-...`.
