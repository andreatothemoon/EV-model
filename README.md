# ev-backlog

A full-stack MVP for prioritizing a backlog with a weighted multiplicative EV model (log-space) and server-side scoring.

## One-command local run

```bash
docker-compose up --build
```

- Backend: http://localhost:8000
- Frontend: http://localhost:5173

## EV model

EV is computed server-side using a weighted multiplicative model in log-space:

```
EV = exp(sum(weight_i * ln(score_i))) / effort
```

- Scores: 1–5
- Effort: 1–5
- Weights are fixed per model version and must sum to 1.0.

## API highlights

- Models: `GET /models`, `POST /models`, `POST /models/{id}/activate`
- Features: CRUD at `/features`
- Scores: bulk upsert via `POST /scores/bulk`
- EV breakdown: `GET /features/{id}/ev`
- CSV import: `POST /csv/import/preview`, `POST /csv/import/commit`
- CSV export: `GET /csv/export`

## Tests

```bash
cd backend
pytest
```
