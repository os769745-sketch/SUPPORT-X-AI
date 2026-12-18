# SUPPORT-X AI

An AI-powered customer support platform. The repository is being built as a
GitHub-first project, with a light customer portal and dark agent/admin
workspaces.

## Architecture

```text
frontend/       Static customer, agent, and admin experiences
backend/        FastAPI application and API tests
database/       Database migrations (planned)
docs/           Product and architecture notes
```

The frontend and backend are separate applications. The browser calls the API;
provider credentials and business integrations will remain on the server.

## Current milestone

The initial foundation includes a responsive customer landing page, a FastAPI
health endpoint, and a browser-to-API connection check. Authentication,
database persistence, AI responses, tickets, and staff dashboards are not
implemented yet.

## Run locally

Use Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp .env.example .env
uvicorn app.main:app --app-dir backend --env-file .env --reload
```

In a second terminal, serve the frontend:

```bash
python -m http.server 5173 --directory frontend
```

Open <http://localhost:5173>. The API runs at <http://localhost:8000>, and its
interactive API documentation is at <http://localhost:8000/docs>.

The API allows local development origins by default. Set
`SUPPORT_X_CORS_ORIGINS` to a comma-separated list of explicit origins when
running in another environment; do not use `*` in production.

## Run tests

```bash
python -m unittest discover -s backend/tests -v
```

## Planned milestones

1. Project foundation and API connectivity
2. Customer registration and authentication
3. PostgreSQL models and migrations
4. Support conversations and ticket workflow
5. Knowledge base and grounded AI responses
6. Live chat and agent workspace
7. Admin controls, permissions, and analytics
8. Security review, production configuration, and deployment

AI answers must be grounded in approved company knowledge. When relevant
information is unavailable, the system should avoid guessing and offer human
support. External order status must only be shown after a verified business
integration is implemented.
