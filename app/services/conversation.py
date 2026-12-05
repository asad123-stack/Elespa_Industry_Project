"""Database service functions for conversation sessions and messages."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.domain import ChatMessage, ChatSession, Vehicle


def create_session(db: Session, vehicle_id: str, technician_id: str) -> ChatSession:
    """Create a session using either a vehicle UUID or stored VIN."""
    identifier = vehicle_id.strip()
    try:
        parsed_vehicle_id = UUID(identifier)
    except ValueError:
        parsed_vehicle_id = None

    if parsed_vehicle_id is not None:
        vehicle = (
            db.query(Vehicle)
            .filter(Vehicle.vehicle_id == parsed_vehicle_id)
            .first()
        )
    else:
        vehicle = db.query(Vehicle).filter(Vehicle.vin == identifier).first()

    if vehicle is None:
        raise LookupError(
            "Vehicle not found. Ingest telemetry first and use the vehicle_id "
            "returned by /telemetry/ingest or the exact stored VIN."
        )

    session = ChatSession(
        vehicle_id=vehicle.vehicle_id,
        technician_id=technician_id,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def add_message(
    db: Session,
    session_id: UUID,
    role: str,
    content: str,
) -> ChatMessage:
    """Persist a message in an existing conversation session."""
    message = ChatMessage(
        session_id=session_id,
        sender=role,
        content=content,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def get_session(db: Session, session_id: UUID) -> ChatSession | None:
    """Return a conversation session by ID, or None when it does not exist."""
    return (
        db.query(ChatSession)
        .filter(ChatSession.session_id == session_id)
        .first()
    )


def get_chat_history(
    db: Session,
    session_id: UUID,
    max_turns: int = 10,
) -> list[dict[str, str]]:
    """Return the newest messages in chronological order for a session."""
    if get_session(db, session_id) is None:
        raise LookupError("Chat session not found")
    if max_turns <= 0:
        return []

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(desc(ChatMessage.created_at), desc(ChatMessage.message_id))
        .limit(max_turns)
        .all()
    )
    return [
        {
            "role": "user" if message.sender == "technician" else message.sender,
            "content": message.content,
        }
        for message in reversed(messages)
    ]


def build_conversation_context(
    db: Session,
    session_id: UUID,
    new_query: str,
) -> dict:
    """Build the DB-backed context contract for diagnostic reasoning."""
    history = get_chat_history(db, session_id)
    return {
        "session_id": session_id,
        "history": history,
        "current_query": new_query,
    }
