# SUPPORT-X AI

A customer support platform foundation with a responsive, dark navy and blue
customer website and a FastAPI backend. The frontend and backend are separate
applications; browser requests use the API, while provider credentials belong
on the server.

## Project structure

```text
frontend/
  index.html              Customer home
  login.html              Login preview
  register.html           Registration preview
  help.html               Help Center
  chat.html               AI Chat availability
  track-ticket.html       Ticket tracking preview
  css/styles.css          Shared responsive design system
  js/app.mjs              Shared navigation, API status, and form behavior
  tests/                  Node.js and Python frontend tests
backend/
  app/main.py             FastAPI health endpoint and local CORS configuration
  tests/                  Backend tests
  requirements.txt        Python dependencies
.env.example              Local API CORS configuration example
```

## Run locally

Use Python 3.11 or newer and Node.js 18 or newer. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp .env.example .env
uvicorn app.main:app --app-dir backend --env-file .env --reload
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

## Run tests

With the virtual environment active:

```bash
python -m unittest discover -s backend/tests -v
python -m unittest discover -s frontend/tests -p 'test_*.py' -v
node --test frontend/tests/app.test.mjs
```

The Python tests use only the standard library apart from the existing backend
dependencies; the frontend JavaScript tests use Node's built-in test runner.

## Current functionality and limitations

- The Home, Login, Registration, Help Center, AI Chat, and Ticket Tracking
  pages share responsive navigation, styling, and status behavior.
- The only implemented backend API is `GET /api/v1/health`. Pages report
  whether that API is reachable.
- Login, registration, knowledge articles, AI chat, and ticket lookup are
  clearly marked as not connected. Forms do not send or store customer data;
  chat does not generate sample replies, and ticket/help pages do not show
  fabricated records or company guidance.
- Gemini, database persistence, account authentication, ticket APIs, and
  customer support content are not part of this milestone.

Next, implement and secure the corresponding backend services before enabling
the customer actions that depend on them.
