"""Pydantic v2 schemas for structured document extraction."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field


class SchemaType(str, Enum):
    """Supported target extraction schemas."""

    INVOICE = "invoice"
    RESUME = "resume"
    GENERAL = "general"


class LineItem(BaseModel):
    """Single billed line item on an invoice or receipt."""

    description: str = Field(..., description="Item or service description.")
    quantity: float | None = Field(default=None, description="Quantity if present.")
    unit_price: float | None = Field(default=None, description="Unit price if present.")
    amount: float | None = Field(default=None, description="Line total amount.")


class InvoiceData(BaseModel):
    """Structured fields extracted from an invoice or receipt."""

    vendor_name: str | None = Field(default=None, description="Issuer or vendor name.")
    invoice_number: str | None = Field(default=None, description="Invoice ID or number.")
    invoice_date: str | None = Field(default=None, description="Date string as found.")
    currency: str | None = Field(default=None, description="3-letter currency code or symbol.")
    total_amount: float | None = Field(default=None, description="Grand total amount.")
    line_items: list[LineItem] = Field(default_factory=list, description="Extracted line items.")


class ResumeData(BaseModel):
    """Structured fields extracted from a candidate resume."""

    full_name: str | None = Field(default=None, description="Candidate full name.")
    email: str | None = Field(default=None, description="Primary email address.")
    phone: str | None = Field(default=None, description="Phone number if present.")
    skills: list[str] = Field(default_factory=list, description="Detected technical skills.")
    links: list[str] = Field(default_factory=list, description="Profile or portfolio URLs.")
    summary: str | None = Field(default=None, description="Short profile summary.")


class GeneralDocumentData(BaseModel):
    """Structured fields for general unstructured documents."""

    title: str | None = Field(default=None, description="Inferred document title.")
    key_entities: list[str] = Field(default_factory=list, description="Emails, URLs, or dates found.")
    key_points: list[str] = Field(default_factory=list, description="Top extracted bullet/summary lines.")
    word_count: int = Field(default=0, description="Total word count.")


SCHEMA_MODELS: dict[SchemaType, type[BaseModel]] = {
    SchemaType.INVOICE: InvoiceData,
    SchemaType.RESUME: ResumeData,
    SchemaType.GENERAL: GeneralDocumentData,
}


class ExtractionResponse(BaseModel):
    """API response envelope returned by POST /extract."""

    schema_type: SchemaType
    mode: Literal["heuristic", "gemini"]
    filename: str
    char_count: int
    data: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
