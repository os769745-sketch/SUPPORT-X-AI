import test from "node:test";
import assert from "node:assert/strict";

import {
  checkApiHealth,
  formatApiError,
  requestApi,
} from "../js/app.mjs";

test("health check reports a successful API response", async () => {
  let requestedUrl;
  const result = await checkApiHealth(
    async (url) => {
      requestedUrl = url;
      return {
        ok: true,
        json: async () => ({ status: "ok", service: "support-x-api" }),
      };
    },
    "http://localhost:8000/",
  );

  assert.equal(requestedUrl, "http://localhost:8000/api/v1/health");
  assert.deepEqual(result, { state: "success", message: "API connected" });
});

test("health check exposes unavailable HTTP and unexpected API responses", async () => {
  const unavailable = await checkApiHealth(
    async () => ({ ok: false, status: 503 }),
    "http://localhost:8000",
  );
  const unexpected = await checkApiHealth(
    async () => ({ ok: true, json: async () => ({ status: "degraded" }) }),
    "http://localhost:8000",
  );

  assert.equal(unavailable.state, "error");
  assert.match(unavailable.error.message, /503/);
  assert.equal(unexpected.state, "error");
  assert.match(unexpected.error.message, /unexpected response/);
});

test("health check reports network failures without claiming the API is ready", async () => {
  const result = await checkApiHealth(
    async () => {
      throw new TypeError("fetch failed");
    },
    "http://localhost:8000",
  );

  assert.equal(result.state, "error");
  assert.equal(result.message, "API unavailable");
  assert.match(result.error.message, /fetch failed/);
});

test("API error responses show useful validation details without HTML rendering", () => {
  assert.equal(
    formatApiError(
      { detail: [{ loc: ["body", "email"], msg: "Invalid email address" }] },
      "fallback",
    ),
    "email: Invalid email address",
  );
  assert.equal(
    formatApiError({ detail: "An account already exists." }, "fallback"),
    "An account already exists.",
  );
  assert.equal(formatApiError({}, "fallback"), "fallback");
});

test("authenticated API requests include bearer tokens and handle logout responses", async () => {
  let captured;
  const result = await requestApi(
    async (url, options) => {
      captured = { url, options };
      return { ok: true, status: 204 };
    },
    "http://localhost:8000/",
    "/api/v1/auth/logout",
    {
      method: "POST",
      headers: { Authorization: "Bearer test-token" },
    },
  );

  assert.equal(result, null);
  assert.equal(captured.url, "http://localhost:8000/api/v1/auth/logout");
  assert.equal(captured.options.headers.Authorization, "Bearer test-token");
  assert.equal(captured.options.headers.Accept, "application/json");
});

test("API requests replace server errors with a safe customer message", async () => {
  await assert.rejects(
    requestApi(
      async () => ({
        ok: false,
        status: 500,
        json: async () => ({ detail: "database password leaked" }),
      }),
      "http://localhost:8000",
      "/api/v1/auth/login",
    ),
    (error) => {
      assert.equal(error.status, 500);
      assert.match(error.message, /could not complete/);
      assert.doesNotMatch(error.message, /database password/);
      return true;
    },
  );
});

test("API requests preserve retry delay headers without exposing backend stack details", async () => {
  await assert.rejects(
    requestApi(
      async () => ({
        ok: false,
        status: 503,
        headers: { get: (name) => (name === "Retry-After" ? "5" : null) },
        json: async () => ({ detail: "Gemini could not complete the request." }),
      }),
      "http://localhost:8000",
      "/api/v1/chat",
    ),
    (error) => {
      assert.equal(error.status, 503);
      assert.equal(error.retryAfter, 5);
      assert.match(error.message, /could not complete/);
      assert.doesNotMatch(error.message, /Gemini/);
      return true;
    },
  );
});
