# Document-to-JSON Extraction API

FastAPI service that accepts `.pdf`, `.txt`, `.md`, or image uploads and extracts **Pydantic-validated JSON** matching `invoice`, `resume`, or `general` schemas.

## Features
- **Offline heuristic mode (default):** Deterministic regex and keyword extraction—works with zero API keys.
- **Optional Gemini REST mode:** Calls Google's `generateContent` REST API with `responseJsonSchema` using Python's standard library (no SDK dependency), with automatic fallback on error.
- **Interactive Swagger UI:** Auto-generated at `/docs`.
- **Docker + `pytest`:** Ready to containerize and covered by automated endpoint and parser tests.

## Quickstart (Local)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Endpoints
- `GET /health` — Liveness check
- `GET /schemas` — JSON schemas for `invoice`, `resume`, and `general`
- `POST /extract` — Multipart upload (`file`, `schema_type`, `use_gemini`)

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Docker

```bash
docker build -t doc-to-json-api .
docker run -p 8000:8000 doc-to-json-api
```
