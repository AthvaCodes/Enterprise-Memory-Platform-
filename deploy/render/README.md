# Deploy MEMORY to Render

The root `render.yaml` defines a free FastAPI web service and a free static frontend. The frontend URL and backend API URL are linked automatically. On the first Blueprint setup, Render asks for the Qdrant Cloud URL/key and Gemini API key; enter them as Render environment values, not in Git.

## Deploy

1. Commit and push the project, including `render.yaml`, to the GitHub repository connected to Render.
2. In Render, choose **New → Blueprint**, select that repository, and deploy the Blueprint.
3. Enter the requested values:
   - `QDRANT_URL`: the HTTPS endpoint shown for your Qdrant Cloud cluster.
   - `QDRANT_API_KEY`: that cluster's API key.
   - `GEMINI_API_KEY`: your Gemini API key. If you prefer local AI, change `LLM_PROVIDER` to `local` in the backend service instead.
   - `DEMO_PASSWORD`: choose a private password for the seeded prototype accounts.
4. Wait for both services to finish deploying. Copy the `memory-web` URL, then open the `memory-api` service's **Environment** page and add `CORS_ORIGINS` with that exact frontend origin (for example, `https://memory-web.onrender.com`). Save and redeploy the backend.
5. Open the frontend URL. Check the backend at `<memory-api URL>/health`.

Render generates `SECRET_KEY`; the Blueprint wires the frontend API URL to the backend URL. Set the backend CORS origin after the first deploy to avoid a circular dependency between the two Render services. Render uses a separate `company_memory_render` Qdrant collection so local and hosted vectors are isolated.

The seeded executive login is `ceo@memory.ai`; use the `DEMO_PASSWORD` you supplied during Blueprint setup. Seeded accounts share that password.

## Production data and reminders

The API refuses to start with SQLite when `ENVIRONMENT=production`. Before deploying this Blueprint, configure:

- `DATABASE_URL`: a durable PostgreSQL connection string (Render's internal URL when the database is in the same region). The app accepts `postgres://` and `postgresql://` and uses psycopg 3.
- `QDRANT_MODE=remote`, `QDRANT_URL`, and `QDRANT_API_KEY`: the Qdrant Cloud cluster and its database API key.
- `SMTP_FROM_EMAIL` and either `SENDGRID_API_KEY` or `SMTP_HOST` plus SMTP credentials. SendGrid uses HTTPS; SMTP can be blocked on free hosting plans.

The Blueprint deliberately asks you to provide PostgreSQL and Qdrant credentials instead of silently creating paid resources. Back up and migrate any existing SQLite database and uploaded files before switching `DATABASE_URL`; `create_all` creates missing tables but does not copy existing data. To transfer from a local checkout, run from `backend` with `SOURCE_DATABASE_URL=sqlite:///./data/memory.db` and the target PostgreSQL `DATABASE_URL`, then run `python -m app.services.migrate_sqlite_to_postgres`. The command refuses to write into a non-empty target, preserves row IDs, and copies locally available document originals into local upload storage.

The API runs an in-process reminder dispatcher and persists reminders in PostgreSQL. For reliable reminders while the Render web service is idle, keep the API on an always-on plan or create an optional Render Cron Job from this repo that runs `python -m app.services.reminder_job` every minute. Cron jobs are billed separately and have a minimum monthly charge; the free API can sleep after 15 minutes idle. See [Render free service limits](https://render.com/docs/free) and [Cron Job billing](https://render.com/docs/cronjobs).

Uploaded document originals use local filesystem storage; extracted text and operational records use PostgreSQL; vectors use Qdrant Cloud. Render's default filesystem is ephemeral, so uploaded originals may be lost during redeploy unless you configure a persistent disk for the backend and point `UPLOAD_DIR` to its mount path. Document deletion removes its database record, local file, and vector index. Retention controls in **Security & Audit** let compliance admins preview and apply age-based document deletion and meeting-note redaction.

Do not commit `backend/.env` or paste API keys into the frontend service. Manage secrets in the Render backend service environment settings.
