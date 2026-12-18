# SUPPORT-X AI

A customer support platform foundation with a responsive, dark navy and blue
customer website and a FastAPI backend. The frontend and backend are separate
applications; browser requests use the API, while provider credentials belong
on the server.

## Project structure

```text
frontend/
  index.html              Customer home
  login.html              Customer login
  register.html           Customer registration
  help.html               Help Center
  chat.html               AI Chat availability
  track-ticket.html       Ticket tracking preview
  css/styles.css          Shared responsive design system
  js/app.mjs              Shared navigation, API status, and form behavior
  tests/                  Node.js and Python frontend tests
backend/
  app/
    api/                  Authentication, customer profile, and chat routes
    core/                 Runtime configuration
    db/                   SQLAlchemy base and sessions
    models/               Users, profiles, token revocations, conversations
    schemas/              Validated API request/response types
    services/             Gemini client and knowledge retrieval seam
    security/             Argon2 password hashing and JWT handling
    main.py               FastAPI app and CORS configuration
  migrations/             Alembic environment and versioned schema
  tests/                  Backend API and model tests
  alembic.ini             Migration configuration
  requirements.txt        Python dependencies
.env.example              Safe environment variable template
```

## Run locally

Use Python 3.11 or newer and Node.js 18 or newer. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp .env.example .env
# Set DATABASE_URL and JWT_SECRET_KEY in .env before proceeding.
# Set GEMINI_API_KEY before using chat; GEMINI_MODEL defaults to gemini-2.5-flash.
alembic -c backend/alembic.ini upgrade head
uvicorn backend.app.main:app --env-file .env --reload
```

In another terminal, serve the static frontend:

```bash
python -m http.server 5173 --directory frontend
```

Open <http://localhost:5173>. The frontend checks the API at
<http://localhost:8000/api/v1/health>; the interactive API documentation is at
<http://localhost:8000/docs>. Each page's `support-x-api-base-url` meta tag
sets the API base URL for that environment. Keep the API's
`SUPPORT_X_CORS_ORIGINS` setting limited to explicit trusted origins in
production; do not use `*`.

### Database and authentication configuration

Provision a PostgreSQL database and set `DATABASE_URL` to a
`postgresql+psycopg://...` connection URL. Set `JWT_SECRET_KEY` to a unique
random value of at least 32 bytes (for example, generate one with
`openssl rand -hex 32`). Do not commit `.env` or use the example file's blank
values in production. Run Alembic migrations before starting the API.

Customer passwords are stored as Argon2id hashes. Login issues short-lived
JWT bearer access tokens (15 minutes by default). The frontend keeps the
access token in per-tab `sessionStorage`, uses it only for authenticated
profile requests, and calls the logout endpoint to revoke it. Configure HTTPS
and an appropriate Content Security Policy when deploying; browser storage is
accessible to same-origin JavaScript.

### Gemini chat configuration

Set `GEMINI_API_KEY` on the backend only. `GEMINI_MODEL` defaults to
`gemini-2.5-flash`; `GEMINI_TIMEOUT_SECONDS` defaults to 20. The customer chat
calls authenticated `POST /api/v1/chat`, with a customer-owned conversation
history loaded from PostgreSQL. `GET /api/v1/chat/{conversation_id}` only
returns conversations belonging to the authenticated customer. The most
recent 10 messages are used as model context.

Conversation messages are stored in the database to support context and
history; they are not written to application logs. Apply database encryption,
access controls, retention limits, and backups appropriate to your privacy
requirements. The rate limiter is process-local (10 messages per minute per
customer); production deployments with multiple workers should use a shared
rate-limit store such as Redis. A knowledge-retrieval service seam exists, but
there is no knowledge base or RAG source configured yet. Gemini is instructed
not to guess company-specific information without approved context.

## Run tests

With the virtual environment active:

```bash
python -m unittest discover -s backend/tests -v
python -m unittest discover -s frontend/tests -p 'test_*.py' -v
node --test frontend/tests/app.test.mjs
```

Backend API tests use an isolated in-memory SQLite database and do not require
PostgreSQL credentials or a live Gemini API key. Gemini calls are mocked in
automated tests. The frontend JavaScript tests use Node's built-in test runner.

## Current functionality and limitations

- The Home, Login, Registration, Help Center, AI Chat, and Ticket Tracking
  pages share responsive navigation, styling, and status behavior.
- `POST /api/v1/auth/register` creates a customer and profile.
- `POST /api/v1/auth/login` issues a signed access token.
- `POST /api/v1/auth/logout` revokes the presented access token.
- `GET /api/v1/customers/me` returns only the authenticated customer's profile.
- `POST /api/v1/chat` sends an authenticated customer message to Gemini,
  maintains a customer-owned database conversation, and returns a real model
  response or a clear service error (never a fallback answer).
- `GET /api/v1/chat/{conversation_id}` loads only the signed-in customer's
  conversation history.
- Login, registration, and profile access use the configured PostgreSQL
  database. The health endpoint remains independent of database availability.
- Help articles and ticket lookup are not implemented. Help/ticket pages do
  not display fabricated content.
- A real Gemini API key, enabled Gemini API access, PostgreSQL service, and
  migrations are required to use chat outside mocked tests. Live Gemini
  connectivity was not verified in this environment.
- Chat history is persisted as plaintext message content in PostgreSQL (not
  logs); database encryption and retention policies are deployment concerns.
- Per-process rate limiting does not coordinate across multiple API workers.

Next, implement the knowledge-base, ticket, and AI services before enabling
the customer actions that depend on them.
