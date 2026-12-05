"""Orchestrate the diagnostic conversation workflow without making it brittle."""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.domain import TelemetryLog
from app.reasoning.assembly import assemble_diagnostic_context
from app.reasoning.response_generation import generate_technician_response
from app.kb.retrieval.search import search
from app.services import conversation

logger = logging.getLogger(__name__)
PIPELINE_TIMEOUT_SECONDS = 120
MAX_CONTEXT_CHARS = 12000


def _telemetry_snapshot(db: Session, vehicle_id: UUID) -> dict[str, Any]:
    """Return the latest telemetry in the shape consumed by the reasoning layer."""
    telemetry = (
        db.query(TelemetryLog)
        .filter(TelemetryLog.vehicle_id == vehicle_id)
        .order_by(TelemetryLog.timestamp.desc())
        .first()
    )
    if telemetry is None:
        raise LookupError("No telemetry record found for this vehicle")
    return {
        "log_id": telemetry.log_id,
        "timestamp": telemetry.timestamp,
        "active_dtcs": telemetry.active_dtcs or [],
        "health_scores": {
            "battery": telemetry.battery_health_score,
            "motor": telemetry.motor_health_score,
            "controller": telemetry.controller_health_score,
        },
        "rul_estimate_hours": telemetry.rul_estimate_hours,
        "raw_telemetry": telemetry.raw_telemetry,
    }


def _assemble_with_history(
    query: str,
    telemetry: dict[str, Any],
    retrieved_docs: list[dict[str, Any]],
    history: list[dict[str, str]],
) -> str:
    """Use the existing deterministic assembler and include prior turns."""
    diagnostic_context = assemble_diagnostic_context(
        query,
        telemetry,
        retrieved_documents=retrieved_docs,
    )
    max_context_chars = int(
        os.getenv("DIAGNOSTIC_MAX_CONTEXT_CHARS", str(MAX_CONTEXT_CHARS))
    )
    if max_context_chars <= 0:
        raise ValueError("DIAGNOSTIC_MAX_CONTEXT_CHARS must be greater than zero.")
    if not history:
        return _bound_context(diagnostic_context, max_context_chars)
    history_text = "\n".join(
        f"{turn['role'].title()}: {turn['content'][:4000]}" for turn in history
    )
    context = f"Conversation History\n{history_text[-4000:]}\n\n{diagnostic_context}"
    return _bound_context(context, max_context_chars)


def _bound_context(context: str, maximum: int) -> str:
    if len(context) <= maximum:
        return context
    marker = "\n\n[Diagnostic context truncated for local model performance]\n\n"
    available = max(0, maximum - len(marker))
    if not available:
        return context[:maximum]
    beginning = available // 2
    return context[:beginning] + marker + context[-(available - beginning):]


async def _run_retrieval_reasoning_generation(
    query: str,
    telemetry: dict[str, Any],
    history: list[dict[str, str]],
    session_id: UUID,
) -> tuple[list[dict[str, Any]], str, list[str]]:
    """Run retrieval, assembly, and generation with per-step degradation."""
    degraded_steps: list[str] = []
    logger.info("vector retrieval started session_id=%s", session_id)
    try:
        retrieved_docs = await asyncio.to_thread(search, query, 5)
    except Exception:
        logger.exception("vector retrieval failed session_id=%s", session_id)
        retrieved_docs = []
        degraded_steps.append("retrieval")

    logger.info("context assembly started session_id=%s", session_id)
    try:
        unified_context = await asyncio.to_thread(
            _assemble_with_history, query, telemetry, retrieved_docs, history
        )
    except Exception:
        logger.exception("context assembly failed session_id=%s", session_id)
        unified_context = query
        degraded_steps.append("context_assembly")

    logger.info("response generation started session_id=%s", session_id)
    try:
        ai_response = await asyncio.to_thread(
            generate_technician_response, unified_context
        )
    except Exception:
        logger.exception("response generation failed session_id=%s", session_id)
        ai_response = (
            "Diagnostic response generation was unavailable. "
            "Please verify telemetry and consult qualified service personnel."
        )
        degraded_steps.append("response_generation")
    return retrieved_docs, ai_response, degraded_steps


async def handle_technician_query(
    db: Session,
    session_id: UUID,
    query: str,
) -> dict[str, Any]:
    """Execute the diagnostic workflow and return a graceful result."""
    degraded_steps: list[str] = []
    logger.info("conversation context started session_id=%s", session_id)
    try:
        context = conversation.build_conversation_context(db, session_id, query)
    except Exception:
        logger.exception("conversation context failed session_id=%s", session_id)
        raise

    session = conversation.get_session(db, session_id)
    if session is None:
        raise LookupError("Chat session not found")

    logger.info("telemetry lookup started session_id=%s", session_id)
    try:
        telemetry = _telemetry_snapshot(db, session.vehicle_id)
        logger.info("subsystem health evaluated session_id=%s", session_id)
        logger.info("predictive maintenance evaluated session_id=%s", session_id)
    except Exception:
        logger.exception("telemetry lookup failed session_id=%s", session_id)
        telemetry = {}
        degraded_steps.append("telemetry")

    logger.info("retrieval/reasoning/generation started session_id=%s", session_id)
    retrieved_docs: list[dict[str, Any]] = []
    ai_response = (
        "Diagnostic response generation was unavailable. "
        "Please verify telemetry and consult qualified service personnel."
    )
    try:
        retrieved_docs, ai_response, pipeline_degraded = await asyncio.wait_for(
            _run_retrieval_reasoning_generation(
                query, telemetry, context["history"], session_id
            ),
            timeout=PIPELINE_TIMEOUT_SECONDS,
        )
        degraded_steps.extend(pipeline_degraded)
    except asyncio.TimeoutError:
        logger.exception("diagnostic pipeline timed out session_id=%s", session_id)
        degraded_steps.append("retrieval_reasoning_generation_timeout")
    except Exception:
        logger.exception("diagnostic pipeline failed session_id=%s", session_id)
        degraded_steps.append("retrieval_reasoning_generation")

    logger.info("conversation persistence started session_id=%s", session_id)
    try:
        conversation.add_message(db, session_id, "user", query)
        conversation.add_message(db, session_id, "assistant", ai_response)
    except Exception:
        logger.exception("conversation persistence failed session_id=%s", session_id)
        degraded_steps.append("conversation_persistence")

    logger.info("conversation response ready session_id=%s", session_id)
    return {
        "session_id": session_id,
        "response": ai_response,
        "sources": [doc.get("metadata", {}) for doc in retrieved_docs],
        "degraded_steps": degraded_steps,
    }
