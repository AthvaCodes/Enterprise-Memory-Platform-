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

## Persistence note

Qdrant Cloud persists the vector index. The current app still stores operational records in SQLite and uploads on the backend filesystem. Render's free web service has an ephemeral filesystem, so those records and uploaded files can be lost on redeploy or instance replacement. This Blueprint does not add paid storage or change the database architecture; use it for a prototype until durable SQL and file storage are configured.

Do not commit `backend/.env` or paste API keys into the frontend service. Manage secrets in the Render backend service environment settings.
