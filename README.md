# Dropre

Predicts the probability of a rainfall drought for each of Rwanda's 30 districts,
for Seasons A and B, and shows it on a map-first planning dashboard. Decision
support, not an official warning.

- `frontend/` - Next.js dashboard
- `backend/` - FastAPI API serving the precomputed forecast files
- `pipeline/` - data download, training and forecasting, run as a scheduled job;
  writes forecasts to `data/forecasts/`

Run the web app with `docker compose up --build` (frontend http://localhost:3000,
backend http://localhost:8000). See `AGENTS.md` for per-service commands and
`pipeline/README.md` for the pipeline.
