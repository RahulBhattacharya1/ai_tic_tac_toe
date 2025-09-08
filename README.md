# Tic Tac Toe

A minimal Tic Tac Toe with perfect-play offline AI (minimax) and optional OpenAI moves.  

## Features
- Offline perfect AI via minimax
- Optional OpenAI mode (returns `{"move": 0..8}` JSON)
- Guardrails: cooldown, daily limit, hourly cap, daily budget
- Remote config: fetches `budget.py` via `BUDGET_URL` (env-overridable)

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mkdir -p .streamlit && printf 'OPENAI_API_KEY = "sk-..."\n' > .streamlit/secrets.toml  # optional
streamlit run app.py
