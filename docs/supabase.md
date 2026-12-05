# Supabase setup

Supabase is used as the PostgreSQL database for this FastAPI service. The
application connects through SQLAlchemy; no Supabase SDK is required.

## Configure local development

1. Create a Supabase project and open **Project Settings -> Database ->
   Connection string**.
2. Copy the **Session pooler** URI for the application. The direct `db.<project-ref>.supabase.co`
   hostname may resolve only over IPv6 or fail on some local DNS networks; the
   session pooler is the recommended runtime connection. Use the direct URI for
   migrations when it is available.
3. Create the local environment file:

```powershell
Copy-Item .env.example .env
```

4. Replace `DATABASE_URL` in `.env` with the copied URI. Keep
   `sslmode=require` in the query string. URL-encode special characters in the
   database password (`@` becomes `%40`, `#` becomes `%23`, and so on).
5. Set a private `API_KEY` and configure `OPENROUTER_API_KEY` and
   `OPENROUTER_MODEL` if external AI response generation is enabled. The
   OpenRouter key belongs only in the backend `.env`.

Never commit `.env`, database passwords, Supabase keys, or production API keys.

## Apply the schema

From the repository root with the virtual environment active:

```powershell
alembic upgrade head
alembic current
```

Confirm these tables in Supabase's Table Editor:

```text
vehicles
telemetry_logs
chat_sessions
chat_messages
alembic_version
```

## Run and verify the API

The FastAPI application is in the repository-level `main.py`:

```powershell
uvicorn main:app --reload
```

Check the database connection:

```powershell
$headers = @{ "X-API-Key" = $env:API_KEY }
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -Headers $headers
```

The response should report `"database": "healthy"`.

## Deployment

Set `DATABASE_URL`, `API_KEY`, `OPENROUTER_API_KEY`, and `OPENROUTER_MODEL` as
secrets/configuration in the hosting provider. Run `alembic upgrade head` as a
release/migration step, then start the service with:

```powershell
uvicorn main:app --host 0.0.0.0 --port 8000
```

Do not expose `DATABASE_URL` or a Supabase service-role key to a frontend.
