"""Data schemas and type definitions for knowledge base documents, chunks, and metadata."""

from typing import Optional, Literal
from pydantic import BaseModel, Field

DocType = Literal["owner_manual", "dtc", "service_manual"]

Subsystem = Literal[
    "battery",
    "motor",
    "controller",
    "charger",
    "brakes",
    "electrical",
    "chassis",
    "safety",
    "general",
]

ContentType = Literal[
    "warning",
    "caution",
    "procedure",
    "spec",
    "maintenance",
    "fault_signal",
    "fault_code",
    "reference",
]

DataOrigin = Literal["real", "synthetic"]


class ChunkMetadata(BaseModel):
    """Metadata attributes associated with an ingested knowledge base chunk."""

    source: str = Field(..., description="Source file path or identifier (e.g., data/raw/2025-450S-QSG.pdf)")
    doc_type: DocType = Field(..., description="Document type classification")
    section: str = Field(..., description="Section title or heading context")
    page: Optional[int] = Field(default=None, description="Originating document page number (1-indexed)")
    subsystem: Subsystem = Field(..., description="Vehicle subsystem classification")
    content_type: ContentType = Field(..., description="Semantic purpose or category of chunk content")
    pro_only: bool = Field(default=False, description="Whether the feature requires Pro subscription/hardware")
    vehicle_model: str = Field(..., description="Target vehicle model name (e.g., Ather 450S)")
    data_origin: DataOrigin = Field(default="real", description="Origin flag indicating real or synthetic data")
    dtc_code: Optional[str] = Field(default=None, description="Associated Diagnostic Trouble Code (e.g., P0A80, ELE-001) if applicable")
    related_telemetry: Optional[str] = Field(default=None, description="Comma-separated telemetry signals relevant to this chunk")


class Chunk(BaseModel):
    """Pydantic model representing a semantic text chunk and its metadata."""

    chunk_id: str = Field(
        ...,
        description="Deterministic unique chunk identifier (e.g., ather450s_p27_03)",
        examples=["ather450s_p27_03"],
    )
    text: str = Field(..., description="Extracted and normalized text content of the chunk")
    metadata: ChunkMetadata = Field(..., description="Structured metadata attributes")
