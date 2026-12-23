# AAMASON – E-commerce demo for QA portfolio

Flask + SQLite REST API with a vanilla HTML/CSS/JS frontend, built for practising manual, API and automation testing.

## Run locally
```bash
cd backend
python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
- Website: http://127.0.0.1:5000
- Swagger UI: http://127.0.0.1:5000/docs  (raw spec: /api/openapi.json)
- The SQLite file `backend/aamason.db` is created and seeded with 17 products on first start. Delete it to reset.

## Folders
| Folder | Purpose |
|---|---|
| `backend/app.py` | All REST endpoints, validation, SQLite schema and seed data |
| `backend/openapi.py` | OpenAPI 3 spec shown in Swagger UI |
| `frontend/` | `index.html` (shell), `styles.css`, `app.js` (pages + API calls) |
| `testing/` | Selenium, Playwright, Postman (Stage 2) |
| `docs/` | Test case and bug report templates (Stage 2) |

## Built-in test hooks
- Out-of-stock product: **PulseFit Smartwatch** (stock 0). Low stock: **Cozy Fleece Blanket** (stock 3).
- Cart quantity limit per product: 1–10 (boundary testing). Password: 8+ chars with a letter and a number.
- Every key element has a stable `id` or `data-testid` for locators.

## Status codes used
200 OK · 201 Created · 400 validation · 401 not logged in/bad credentials · 404 not found · 409 duplicate or insufficient stock.
