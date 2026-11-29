import assert from "node:assert/strict";
import test from "node:test";
import { api, errorMessage, getSessionId } from "./api.js";

test("session id is a UUID and stays the same", () => {
  assert.match(getSessionId(), /^[0-9a-f-]{36}$/);
  assert.equal(getSessionId(), getSessionId());
});

test("server error text is shown, otherwise the status code", () => {
  assert.equal(errorMessage(415, { detail: "Only PDF files are accepted." }), "Only PDF files are accepted.");
  assert.equal(errorMessage(500, null), "Request failed (500).");
});

test("ask sends the session header and selected documents", async () => {
  let sent;
  globalThis.fetch = async (url, options) => {
    sent = { url, options };
    return new Response(JSON.stringify({ found: false }), { status: 200 });
  };
  await api.ask("hi", ["abc"]);
  assert.ok(sent.url.endsWith("/api/chat"));
  assert.equal(sent.options.headers["X-Session-Id"], getSessionId());
  assert.deepEqual(JSON.parse(sent.options.body), { question: "hi", document_ids: ["abc"] });
});

test("network failure gives a readable message", async () => {
  globalThis.fetch = async () => {
    throw new TypeError("fetch failed");
  };
  await assert.rejects(api.listDocuments(), /Cannot reach the server/);
});
