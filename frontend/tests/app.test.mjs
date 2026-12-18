import test from "node:test";
import assert from "node:assert/strict";

import { checkApiHealth, getIntegrationMessage } from "../js/app.mjs";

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

test("unimplemented customer features explicitly say nothing was sent or saved", () => {
  for (const feature of ["login", "registration", "AI chat", "ticket tracking"]) {
    assert.match(getIntegrationMessage(feature), /not connected yet/);
    assert.match(getIntegrationMessage(feature), /Nothing was sent or saved/);
  }
});
