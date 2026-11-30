.PHONY: up down install ingest enrich app test eval
up:       ; docker compose up -d
down:     ; docker compose down
install:  ; pip install -r requirements.txt
ingest:   ; python -m scripts.ingest 2000
enrich:   ; python -m scripts.enrich 300
app:      ; streamlit run app.py
test:     ; pytest -q
eval:     ; python -m scripts.evaluate 20
