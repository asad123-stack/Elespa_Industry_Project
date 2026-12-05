# Backend & Database Handoff (Dev 2)

### Summary of Completed Work

* **Database & Schemas:** Defined PostgreSQL schemas using SQLAlchemy (`vehicles`, `telemetry_logs`, `chat_sessions`, `chat_messages`) and configured migrations using Alembic.


* **Telemetry Interpretation API:** Built `/telemetry/ingest` to handle live vehicle metrics, DTCs, health scores, and predictive maintenance data, along with automatic synthetic vehicle initialization.


* **Context Bridge for RAG (Dev 3 Support):** Built `GET /telemetry/{vehicle_id}/latest` to provide the current vehicle state to the Diagnostic Reasoning Module.


* **Conversation Management APIs (Dev 4 Support):** Implemented session initialization (`POST /chat/sessions`), chat history fetching (`GET /chat/sessions/{session_id}/messages`), and message persistence (`POST /chat/messages`).


* **System Interface Security & Health:** Added header-based API Key authentication (`X-API-Key`) and connected `/health` directly to active PostgreSQL database pings.


* **Data Seeding Script:** Created `seed_telemetry.py` to continuously publish live, synthetic CAN Bus and DTC payloads.



---

### Quick Start & Setup

From the repository root in PowerShell, configure `.env` and
`frontend\.env` from their example files, then start the app with:

```powershell
.\start.ps1
```

The script installs missing dependencies, applies database migrations, and
opens separate windows for the API and frontend. Use `.\start.ps1 -WithTelemetry`
to also launch the optional synthetic telemetry simulator. The database in
`.env` must be reachable before startup.

1. **Environment Configuration (`.env`)**
```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/ai_assistant
API_KEY=elespa-test-key-2026

```


2. **Run Migrations**
```bash
alembic upgrade head

```


3. **Start the API Server**
```bash
uvicorn main:app --reload

```


*Swagger Docs available at `http://localhost:8000/docs*`
4. **Stream Synthetic Telemetry (Optional)**
```bash
python seed_telemetry.py

```



---

### Key API Endpoints Reference

> **Authentication Header required for all endpoints:** `X-API-Key: elespa-test-key-2026`

| Method | Endpoint | For Owner | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | All | Pings PostgreSQL and verifies API status.

 |
| `POST` | `/telemetry/ingest` | Integrations | Accepts sensor logs, DTCs, and health scores.

 |
| `GET` | `/telemetry/{vehicle_id}/latest` | **Dev 3** | Fetches the most recent telemetry snapshot for prompt context.

 |
| `POST` | `/chat/sessions` | **Dev 4** | Initializes a diagnostic chat session for a vehicle.

 |
| `GET` | `/chat/sessions/{session_id}/messages` | **Dev 4** | Retrieves full chat context array for multi-turn prompt building.

 |
| `POST` | `/chat/messages` | **Dev 4** | Saves technician questions and LLM responses to PostgreSQL.

 |