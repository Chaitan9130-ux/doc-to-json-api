"""Automated tests for Document-to-JSON Extraction API."""

from __future__ import annotations

import io
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def _make_minimal_pdf(text: str) -> bytes:
    """Build a minimal valid single-page PDF containing the given ASCII text."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 50 750 Td ({safe}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return buf.getvalue()


def test_health_and_schemas() -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    s = client.get("/schemas")
    assert s.status_code == 200
    body = s.json()
    assert set(body.keys()) == {"invoice", "resume", "general"}


def test_extract_invoice_txt() -> None:
    invoice = (
        "Acme Cloud Services\n"
        "Invoice No: INV-2026-042\n"
        "Date: 2026-12-01\n"
        "GPU Compute Hours 10 $12.50 $125.00\n"
        "Total: $125.00\n"
    ).encode("utf-8")

    r = client.post(
        "/extract",
        files={"file": ("invoice.txt", invoice, "text/plain")},
        data={"schema_type": "invoice"},
    )
    assert r.status_code == 200
    res = r.json()
    assert res["mode"] == "heuristic"
    assert res["data"]["vendor_name"] == "Acme Cloud Services"
    assert res["data"]["invoice_number"] == "INV-2026-042"
    assert res["data"]["currency"] == "USD"
    assert res["data"]["total_amount"] == 125.0
    assert len(res["data"]["line_items"]) == 1


def test_extract_resume_markdown() -> None:
    resume = (
        "Chaitanya Harinkhede\n"
        "Email: herenkhede9130@gmail.com | https://github.com/Chaitan9130-ux\n"
        "Skills: Python, FastAPI, Streamlit, Pydantic, Docker, pytest\n"
    ).encode("utf-8")

    r = client.post(
        "/extract",
        files={"file": ("resume.md", resume, "text/markdown")},
        data={"schema_type": "resume"},
    )
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["full_name"] == "Chaitanya Harinkhede"
    assert data["email"] == "herenkhede9130@gmail.com"
    assert "Python" in data["skills"]
    assert "FastAPI" in data["skills"]
    assert "https://github.com/Chaitan9130-ux" in data["links"]


def test_extract_pdf_general() -> None:
    pdf_bytes = _make_minimal_pdf("Quarterly Engineering Summary 2026-12-07")
    r = client.post(
        "/extract",
        files={"file": ("report.pdf", pdf_bytes, "application/pdf")},
        data={"schema_type": "general"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["schema_type"] == "general"
    assert "Quarterly Engineering Summary" in body["data"]["title"]


def test_gemini_fallback_when_key_missing(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r = client.post(
        "/extract",
        files={"file": ("note.txt", b"Project Kickoff\nWe ship FastAPI on 2026-12-10.", "text/plain")},
        data={"schema_type": "general", "use_gemini": "true"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "heuristic"
    assert any("GEMINI_API_KEY" in w for w in body["warnings"])


def test_reject_empty_and_unsupported_files() -> None:
    r_empty = client.post("/extract", files={"file": ("empty.txt", b"", "text/plain")})
    assert r_empty.status_code == 400

    r_bad = client.post("/extract", files={"file": ("bad.exe", b"MZ", "application/octet-stream")})
    assert r_bad.status_code == 415
