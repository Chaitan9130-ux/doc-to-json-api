"""FastAPI application entrypoint for Document-to-JSON Extraction Service."""

from __future__ import annotations

from fastapi import FastAPI, File, Form, HTTPException, UploadFile

from app.extractor import run_extraction
from app.parser import UnsupportedFileError, extract_text_from_bytes
from app.schemas import SCHEMA_MODELS, ExtractionResponse, SchemaType

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

app = FastAPI(
    title="Document-to-JSON Extraction API",
    description="Upload PDF, TXT, Markdown, or image files and extract Pydantic-validated JSON.",
    version="1.0.0",
)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe endpoint."""
    return {"status": "ok"}


@app.get("/schemas")
def list_schemas() -> dict[str, dict]:
    """Return JSON schemas for all supported extraction targets."""
    return {st.value: model.model_json_schema() for st, model in SCHEMA_MODELS.items()}


@app.post("/extract", response_model=ExtractionResponse)
async def extract_document(
    file: UploadFile = File(...),
    schema_type: SchemaType = Form(SchemaType.GENERAL),
    use_gemini: bool = Form(False),
) -> ExtractionResponse:
    """Parse an uploaded document and extract structured JSON matching schema_type."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 10 MB upload limit.")

    try:
        text, parse_warnings = extract_text_from_bytes(file.filename or "upload.txt", content)
    except UnsupportedFileError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    if not text:
        raise HTTPException(
            status_code=422,
            detail=parse_warnings[0] if parse_warnings else "No readable text found in document.",
        )

    extracted, mode, extract_warnings = run_extraction(text, schema_type, use_gemini=use_gemini)
    return ExtractionResponse(
        schema_type=schema_type,
        mode=mode,
        filename=file.filename or "upload",
        char_count=len(text),
        data=extracted.model_dump(),
        warnings=parse_warnings + extract_warnings,
    )
