from pydantic import BaseModel, Field, field_validator
from typing import List, Literal, Optional
from datetime import datetime, timezone
from uuid import UUID

# Telemetry sub-models

class TelemetryData(BaseModel):
    pack_voltage: float = Field(ge=0, le=1000)
    battery_temp_c: float = Field(ge=-50, le=200)
    motor_rpm: int = Field(ge=0, le=100000)
    inverter_temp_c: float = Field(ge=-50, le=300)

class HealthScores(BaseModel):
    battery_health: float = Field(ge=0, le=100)
    motor_health: float = Field(ge=0, le=100)
    controller_health: float = Field(ge=0, le=100)

class PredictiveMaintenance(BaseModel):
    rul_hours: float = Field(ge=0)
    failure_prediction: str


class BatteryCell(BaseModel):
    index: int = Field(ge=1)
    voltage_v: float = Field(ge=0, le=10)
    temp_c: float = Field(ge=-50, le=200)
    status: Optional[str] = None


class BatteryTelemetry(BaseModel):
    pack_voltage_v: Optional[float] = Field(default=None, ge=0, le=1000)
    soc_pct: Optional[float] = Field(default=None, ge=0, le=100)
    cells: List[BatteryCell] = Field(default_factory=list)

    @field_validator("cells")
    @classmethod
    def cell_indexes_must_be_unique(cls, value: List[BatteryCell]) -> List[BatteryCell]:
        indexes = [cell.index for cell in value]
        if len(indexes) != len(set(indexes)):
            raise ValueError("cell indexes must be unique within a battery sample")
        return value


class DriveTelemetry(BaseModel):
    current_a: Optional[float] = Field(default=None, ge=-1000, le=1000)
    rpm: Optional[int] = Field(default=None, ge=0, le=100000)
    pwm_khz: Optional[float] = Field(default=None, ge=0, le=1000)
    phase_amplitude_a: Optional[float] = Field(default=None, ge=0, le=1000)
    electrical_hz: Optional[float] = Field(default=None, ge=0, le=10000)
    sync_status: Optional[str] = None


class ComponentTelemetry(BaseModel):
    id: str = Field(min_length=1, max_length=50)
    temp_c: Optional[float] = Field(default=None, ge=-50, le=300)
    impedance_mohm: Optional[float] = Field(default=None, ge=0, le=1000000)
    status: Optional[str] = None


class DtcTelemetry(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    severity: Literal["CRITICAL", "WARNING", "ADVISORY"] = "ADVISORY"
    source: Optional[str] = None
    description: Optional[str] = None
    detail: Optional[str] = None
    component_id: Optional[str] = None


# Main telemetry ingest contract
class TelemetryIngestRequest(BaseModel):
    # Validate incoming JSON payloads from the Vehicle Health and Predictive Maintenance systems.
    vehicle_id: UUID
    vin: str = Field(..., min_length=17, max_length=17, description="17-character Vehicle Identification Number")
    timestamp: datetime
    telemetry: TelemetryData
    health_scores: HealthScores
    predictive_maintenance: PredictiveMaintenance
    active_dtcs: List[str] = Field(default_factory=list, description="List of active Diagnostic Trouble Codes")
    seq: Optional[int] = Field(default=None, ge=0)
    battery: Optional[BatteryTelemetry] = None
    drive: Optional[DriveTelemetry] = None
    components: List[ComponentTelemetry] = Field(default_factory=list)
    dtc_details: List[DtcTelemetry] = Field(default_factory=list)
    data_origin: Optional[Literal["real", "simulated"]] = None
    model: Optional[str] = Field(default=None, max_length=50)
    revision: Optional[str] = Field(default=None, max_length=30)
    firmware: Optional[str] = Field(default=None, max_length=50)
    battery_config: Optional[str] = Field(default=None, max_length=30)
    motor_type: Optional[str] = Field(default=None, max_length=80)

    @field_validator("timestamp")
    @classmethod
    def timestamp_must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must include a UTC offset")
        return value.astimezone(timezone.utc)

# Conversation management contracts

class ChatSessionCreate(BaseModel):
    # initialize a new diagnostic chat session
    technician_id: str
    vehicle_id: str
    active_dtc: Optional[str] = None


class ChatMessageCreate(BaseModel):
    """Payload for persisting a message in a conversation session."""

    session_id: UUID
    role: Literal["user", "assistant"]
    content: str


class ChatSessionResponse(BaseModel):
    """Public representation of a conversation session."""

    session_id: UUID
    vehicle_id: str
    technician_id: str
    created_at: datetime


class ChatMessageResponse(BaseModel):
    """Public representation of a persisted conversation message."""

    message_id: UUID
    session_id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class ConversationContextResponse(BaseModel):
    """Conversation history and the query awaiting diagnostic reasoning."""

    session_id: UUID
    history: List[dict[str, Literal["user", "assistant"] | str]]
    current_query: str


class ChatMessage(BaseModel):
    # indiidual messages within a session
    sender: str = Field(..., pattern="^(technician|assistant)$", description="Must be either 'techinician' or 'assistant'")
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ChatQueryRequest(BaseModel):
    # payload sent by technician when asking a question
    session_id: UUID
    query: str


class TechnicianQueryRequest(BaseModel):
    """Payload for the path-scoped technician query endpoint."""

    query: str