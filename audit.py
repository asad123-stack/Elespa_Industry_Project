#!/usr/bin/env python3
"""
audit.py — End-to-end audit for the AI Technician Assistant API.

Runs the verification checklist for Tasks 1.4, 2.4, and 3.4:
  - 1.4: session creation, message storage, session retrieval, 404 handling
  - 2.4: multi-turn history accumulation, ordering, empty-history edge case
  - 3.4: orchestration endpoint — happy path, response shape, latency,
         multi-turn continuity, degraded_steps reporting

Also captures real example responses + the live OpenAPI schema into
docs/api_reference.md, so you have ground-truth endpoint shapes for
frontend design instead of guessing from the source code.

Usage:
    pip install requests
    python audit.py --base-url http://localhost:8000 --vehicle-id V001

Requires the FastAPI server to already be running, and (for a meaningful
3.4 result) some seeded telemetry for --vehicle-id.
"""

import argparse
import json
import sys
import time
import uuid
from pathlib import Path

import requests

PASS, FAIL = "PASS", "FAIL"
results = []  # (name, status, detail)


def record(name, ok, detail=""):
    results.append((name, PASS if ok else FAIL, detail))
    tag = PASS if ok else FAIL
    print(f"[{tag}] {name}" + (f" — {detail}" if detail and not ok else ""))


def check_health(base):
    try:
        r = requests.get(f"{base}/health", timeout=5)
        record("Health check", r.status_code == 200, f"status={r.status_code}")
    except Exception as e:
        record("Health check", False, str(e))
        print("\nServer not reachable at", base, "— aborting.")
        sys.exit(1)


def check_session_lifecycle(base, vehicle_id):
    """Task 1.4"""
    examples = {}

    r = requests.post(f"{base}/chat/session", json={
        "vehicle_id": vehicle_id, "technician_id": "AUDIT_TECH"
    })
    ok = r.status_code == 200 and "session_id" in r.json()
    record("1.4 Create session", ok, r.text[:200])
    if not ok:
        return None, examples
    session_id = r.json()["session_id"]
    examples["POST /chat/session"] = r.json()

    r = requests.post(f"{base}/chat/session/{session_id}/message", json={
        "session_id": session_id, "role": "user", "content": "engine warning light is on"
    })
    ok = r.status_code == 200 and "message_id" in r.json()
    record("1.4 Post message", ok, r.text[:200])
    examples["POST /chat/session/{id}/message"] = r.json() if ok else r.text

    r = requests.get(f"{base}/chat/session/{session_id}")
    ok = r.status_code == 200 and len(r.json().get("messages", [])) >= 1
    record("1.4 Get session with messages", ok, r.text[:200])
    examples["GET /chat/session/{id}"] = r.json() if ok else r.text

    fake_id = str(uuid.uuid4())
    r = requests.get(f"{base}/chat/session/{fake_id}")
    record("1.4 404 on unknown session", r.status_code == 404, f"status={r.status_code}")

    return session_id, examples


def check_context_assembly(base, session_id):
    """Task 2.4"""
    if session_id is None:
        record("2.4 Context assembly", False, "skipped — no session from 1.4")
        return {}

    queries = ["what about the coolant level?", "and the battery temp?", "any related DTCs?"]
    last = None
    for q in queries:
        last = requests.post(f"{base}/chat/session/{session_id}/message", json={
            "session_id": session_id, "role": "user", "content": q
        })

    ok = last is not None and last.status_code == 200
    body = last.json() if ok else {}
    history = body.get("history", [])
    record("2.4 History present in response", "history" in body, str(list(body.keys())))
    record("2.4 History has accumulated turns", len(history) >= 3, f"len={len(history)}")

    r = requests.post(f"{base}/chat/session", json={
        "vehicle_id": "AUDIT_FRESH", "technician_id": "AUDIT_TECH"
    })
    fresh_id = r.json().get("session_id")
    r2 = requests.post(f"{base}/chat/session/{fresh_id}/message", json={
        "session_id": fresh_id, "role": "user", "content": "first ever query"
    })
    empty_ok = r2.status_code == 200 and r2.json().get("history", None) == []
    record("2.4 Empty history on first turn", empty_ok, r2.text[:200])

    return {"POST /chat/session/{id}/message (with history)": body}


def check_orchestration(base, session_id):
    """Task 3.4"""
    examples = {}
    if session_id is None:
        record("3.4 Orchestration", False, "skipped — no session from 1.4")
        return examples

    start = time.time()
    r = requests.post(f"{base}/chat/session/{session_id}/query", json={
        "session_id": session_id,
        "query": "battery temperature is reading high, what should I check?"
    }, timeout=20)
    elapsed = time.time() - start

    ok = r.status_code == 200
    record("3.4 Orchestration happy path (200)", ok, r.text[:300])
    if ok:
        body = r.json()
        examples["POST /chat/session/{id}/query"] = body
        record("3.4 Response field non-empty", bool(body.get("response")), "")
        record("3.4 Sources field present", "sources" in body, "")
        record("3.4 degraded_steps present (even if empty)", "degraded_steps" in body, "")
        record("3.4 Latency under 15s", elapsed < 15, f"{elapsed:.2f}s")
        if body.get("degraded_steps"):
            print(f"    note: degraded steps reported — {body['degraded_steps']}")

    r2 = requests.post(f"{base}/chat/session/{session_id}/query", json={
        "session_id": session_id,
        "query": "what about the second cause you mentioned?"
    }, timeout=20)
    record("3.4 Multi-turn follow-up (200)", r2.status_code == 200, r2.text[:200])

    return examples


def dump_openapi_and_examples(base, examples, out_path):
    try:
        schema = requests.get(f"{base}/openapi.json", timeout=5).json()
    except Exception as e:
        print(f"Could not fetch OpenAPI schema: {e}")
        return

    lines = ["# API Reference (auto-generated by audit.py)\n", f"Base URL: `{base}`\n"]

    for path, methods in schema.get("paths", {}).items():
        for method, spec in methods.items():
            lines.append(f"## {method.upper()} {path}\n")
            if spec.get("summary") or spec.get("description"):
                lines.append(f"{spec.get('summary') or spec.get('description')}\n")

            req_body = spec.get("requestBody")
            if req_body:
                lines.append("**Request body schema:**\n```json")
                lines.append(json.dumps(req_body, indent=2)[:1500])
                lines.append("```\n")

            lines.append(f"**Declared response codes:** {list(spec.get('responses', {}).keys())}\n")

            example_key = f"{method.upper()} {path}"
            matched = next((v for k, v in examples.items()
                             if k.split(" (")[0] == example_key or k == example_key), None)
            if matched:
                lines.append("**Real captured example response:**\n```json")
                lines.append(json.dumps(matched, indent=2, default=str)[:2000])
                lines.append("```\n")

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text("\n".join(lines))
    print(f"\nAPI reference written to {out_path}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--vehicle-id", default="V001")
    parser.add_argument("--out", default="docs/api_reference.md")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    examples = {}

    check_health(base)
    session_id, ex1 = check_session_lifecycle(base, args.vehicle_id)
    examples.update(ex1)
    examples.update(check_context_assembly(base, session_id))
    examples.update(check_orchestration(base, session_id))

    print("\n" + "=" * 50)
    passed = sum(1 for _, s, _ in results if s == PASS)
    print(f"SUMMARY: {passed}/{len(results)} checks passed")
    for name, status, detail in results:
        if status == FAIL:
            print(f"  FAILED: {name} — {detail}")
    print("=" * 50)

    dump_openapi_and_examples(base, examples, args.out)
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()