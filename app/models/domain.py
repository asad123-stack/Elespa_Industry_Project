from sqlalchemy import Column, String, Integer, ForeignKey, DateTime, Float, Numeric, Text, ARRAY, Boolean, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship, synonym
import uuid
from datetime import datetime, timezone
from .database import Base

class Vehicle(Base):
    __tablename__ = "vehicles"

    vehicle_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vin = Column(String(17), unique=True, nullable=False)
    model_name = Column(String(50), nullable=False)
    manufacture_year = Column(Integer, nullable=False)
    powertrain_type = Column(String(30), nullable=False)
    revision = Column(String(30), nullable=True)
    firmware = Column(String(50), nullable=True)
    battery_config = Column(String(30), nullable=True)
    motor_type = Column(String(80), nullable=True)

    # Relationships
    telemetry_logs = relationship("TelemetryLog", back_populates="vehicle")
    chat_sessions = relationship("ChatSession", back_populates="vehicle")

class TelemetryLog(Base):
    __tablename__ = "telemetry_logs"

    log_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vehicle_id = Column(UUID(as_uuid=True), ForeignKey("vehicles.vehicle_id"))
    timestamp = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    active_dtcs = Column(ARRAY(Text), nullable=True)
    battery_health_score = Column(Numeric(5, 2), nullable=True)
    motor_health_score = Column(Numeric(5, 2), nullable=True)
    controller_health_score = Column(Numeric(5, 2), nullable=True)
    rul_estimate_hours = Column(Numeric(8, 2), nullable=True)
    raw_telemetry = Column(JSONB, nullable=False)
    __table_args__ = (Index("ix_telemetry_logs_vehicle_timestamp", "vehicle_id", "timestamp"),)

    # relationships
    vehicle = relationship("Vehicle", back_populates="telemetry_logs")

class ChatSession(Base):
    __tablename__ = "chat_sessions"

    session_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    technician_id = Column(String(50), nullable=False)
    vehicle_id = Column(UUID(as_uuid=True), ForeignKey("vehicles.vehicle_id"))
    started_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    active_dtc = Column(String(10), nullable=True)
    created_at = synonym("started_at")

    # relationships
    vehicle = relationship("Vehicle", back_populates="chat_sessions")
    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    message_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), ForeignKey("chat_sessions.session_id", ondelete="CASCADE"))
    sender = Column(String(10), nullable=False) # 'technician' or 'assistant'
    content = Column(Text, nullable=False)
    retrieved_chunk_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=True)
    telemetry_snapshot_id = Column(UUID(as_uuid=True), ForeignKey("telemetry_logs.log_id"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    role = synonym("sender")

    # relationships
    session = relationship("ChatSession", back_populates="messages")


class VehicleState(Base):
    __tablename__ = "vehicle_states"

    vehicle_id = Column(UUID(as_uuid=True), ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"), primary_key=True)
    packets_received = Column(Integer, nullable=False, default=0)
    packets_dropped = Column(Integer, nullable=False, default=0)
    last_sequence = Column(Integer, nullable=True)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    first_seen_session_at = Column(DateTime(timezone=True), nullable=True)
    ingest_rate_hz = Column(Float, nullable=True)
    jitter_ms = Column(Float, nullable=True)
    previous_interval_s = Column(Float, nullable=True)


class VehicleComponent(Base):
    __tablename__ = "vehicle_components"

    vehicle_id = Column(UUID(as_uuid=True), ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"), primary_key=True)
    component_id = Column(String(50), primary_key=True)
    name = Column(String(100), nullable=False)
    component_type = Column(String(50), nullable=False)
    thermal_max_c = Column(Float, nullable=True)
    disassembly_steps = Column(ARRAY(Text), nullable=False, default=list)
    torque_nm = Column(Float, nullable=True)


class DtcRecord(Base):
    __tablename__ = "dtc_records"

    dtc_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    vehicle_id = Column(UUID(as_uuid=True), ForeignKey("vehicles.vehicle_id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(20), nullable=False)
    severity = Column(String(20), nullable=False, default="ADVISORY")
    source = Column(String(80), nullable=True)
    description = Column(Text, nullable=True)
    detail = Column(Text, nullable=True)
    component_id = Column(String(50), nullable=True)
    first_seen = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    last_seen = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    active = Column(Boolean, nullable=False, default=True, index=True)
    __table_args__ = (Index("ix_dtc_records_vehicle_active", "vehicle_id", "active"),)
    