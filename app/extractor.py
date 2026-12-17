"""Structured extraction into Pydantic schemas (offline heuristic + optional Gemini REST)."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Literal

from pydantic import BaseModel

from app.schemas import (
    SCHEMA_MODELS,
    GeneralDocumentData,
    InvoiceData,
    LineItem,
    ResumeData,
    SchemaType,
)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"https?://[^\s)>\]\"']+")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4}")
DATE_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b",
    re.I,
)

KNOWN_SKILLS = [
    "Python", "FastAPI", "Streamlit", "Pydantic", "Docker", "SQL", "PostgreSQL",
    "SQLite", "PyPDF2", "pypdf", "Tesseract", "OCR", "NLP", "Machine Learning",
    "Generative AI", "LLM", "llama.cpp", "TF-IDF", "FAISS", "ChromaDB", "Git",
    "GitHub", "pytest", "Pandas", "NumPy", "REST API",
]


def _extract_invoice(text: str) -> InvoiceData:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    vendor = lines[0][:80] if lines else None

    inv_m = re.search(r"(?:invoice|inv|bill)\s*(?:no\.?|#|number)?\s*[:\-]?\s*([A-Z0-9\-/]+)", text, re.I)
    date_m = DATE_RE.search(text)

    currency = None
    for sym, code in [("$", "USD"), ("₹", "INR"), ("INR", "INR"), ("USD", "USD"), ("EUR", "EUR"), ("€", "EUR")]:
        if sym in text:
            currency = code
            break

    total_m = re.search(r"(?:grand\s+total|total\s+due|total)\s*[:\-]?\s*[$₹€]?\s*([\d,]+(?:\.\d{1,2})?)", text, re.I)
    total_amount = float(total_m.group(1).replace(",", "")) if total_m else None

    items: list[LineItem] = []
    item_re = re.compile(r"^(.{3,60}?)\s+(\d+(?:\.\d+)?)\s+[$₹€]?([\d,]+(?:\.\d{1,2})?)\s+[$₹€]?([\d,]+(?:\.\d{1,2})?)$")
    for ln in lines:
        m = item_re.match(ln)
        if m:
            items.append(
                LineItem(
                    description=m.group(1).strip(),
                    quantity=float(m.group(2)),
                    unit_price=float(m.group(3).replace(",", "")),
                    amount=float(m.group(4).replace(",", "")),
                )
            )

    return InvoiceData(
        vendor_name=vendor,
        invoice_number=inv_m.group(1) if inv_m else None,
        invoice_date=date_m.group(0) if date_m else None,
        currency=currency,
        total_amount=total_amount,
        line_items=items,
    )


def _extract_resume(text: str) -> ResumeData:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    full_name = lines[0][:80] if lines and len(lines[0].split()) <= 5 else None
    email_m = EMAIL_RE.search(text)
    phone_m = PHONE_RE.search(text)
    links = list(dict.fromkeys(URL_RE.findall(text)))

    lowered = text.lower()
    skills = [sk for sk in KNOWN_SKILLS if re.search(rf"\b{re.escape(sk.lower())}\b", lowered)]

    summary_lines = [ln for ln in lines[1:8] if "@" not in ln and "http" not in ln.lower()]
    summary = " ".join(summary_lines)[:320] if summary_lines else None

    return ResumeData(
        full_name=full_name,
        email=email_m.group(0) if email_m else None,
        phone=phone_m.group(0).strip() if phone_m else None,
        skills=skills,
        links=links,
        summary=summary,
    )


def _extract_general(text: str) -> GeneralDocumentData:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    title = lines[0][:100] if lines else None
    entities = list(
        dict.fromkeys(
            EMAIL_RE.findall(text) + URL_RE.findall(text) + DATE_RE.findall(text)
        )
    )[:15]
    key_points = [ln.lstrip("-•* ").strip() for ln in lines[1:6] if len(ln) > 10]
    return GeneralDocumentData(
        title=title,
        key_entities=entities,
        key_points=key_points,
        word_count=len(text.split()),
    )


def extract_heuristic(text: str, schema_type: SchemaType) -> BaseModel:
    """Deterministically extract structured fields without any external API call."""
    if schema_type == SchemaType.INVOICE:
        return _extract_invoice(text)
    if schema_type == SchemaType.RESUME:
        return _extract_resume(text)
    return _extract_general(text)


def extract_with_gemini(
    text: str,
    schema_type: SchemaType,
    api_key: str,
    model: str = "gemini-2.5-flash",
) -> BaseModel:
    """Call Gemini generateContent REST API with structured JSON output (stdlib only)."""
    target_model = SCHEMA_MODELS[schema_type]
    prompt = (
        f"Extract structured fields matching the '{schema_type.value}' schema from the document below. "
        "Return ONLY valid JSON matching the schema. Use null for missing scalar fields and [] for missing lists.\n\n"
        f"DOCUMENT:\n{text[:15000]}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
            "responseJsonSchema": target_model.model_json_schema(),
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    raw_json = body["candidates"][0]["content"]["parts"][0]["text"]
    return target_model.model_validate_json(raw_json)


def run_extraction(
    text: str,
    schema_type: SchemaType,
    use_gemini: bool = False,
) -> tuple[BaseModel, Literal["heuristic", "gemini"], list[str]]:
    """Run Gemini extraction when requested and configured, else fall back to heuristic."""
    warnings: list[str] = []
    if use_gemini:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
        if not api_key:
            warnings.append("GEMINI_API_KEY not set; fell back to offline heuristic extraction.")
        else:
            try:
                return extract_with_gemini(text, schema_type, api_key, model), "gemini", warnings
            except (urllib.error.URLError, KeyError, ValueError, json.JSONDecodeError) as exc:
                warnings.append(f"Gemini extraction failed ({type(exc).__name__}); fell back to heuristic.")

    return extract_heuristic(text, schema_type), "heuristic", warnings
