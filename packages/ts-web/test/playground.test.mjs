import test from "node:test";
import assert from "node:assert/strict";
import { createPlaygroundServer } from "../src/playground.mjs";

async function withServer(fn) {
  const server = createPlaygroundServer();
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  const baseUrl = `http://127.0.0.1:${port}`;
  try {
    await fn(baseUrl);
  } finally {
    await new Promise((resolve) => server.close(resolve));
  }
}

test("playground serves UI, lists tools, and executes tools with object or string args", async () => {
  await withServer(async (baseUrl) => {
    const htmlRes = await fetch(`${baseUrl}/`);
    assert.equal(htmlRes.status, 200);
    const html = await htmlRes.text();
    assert.match(html, /Local AI Tools/);
    assert.doesNotMatch(html, /div\.innerHTML/);

    const toolsRes = await fetch(`${baseUrl}/api/tools`);
    assert.equal(toolsRes.status, 200);
    const tools = await toolsRes.json();
    assert.ok(Array.isArray(tools) && tools.length === 40);

    // Object args payload (previously broken as "[object Object]")
    const objRes = await fetch(`${baseUrl}/api/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "safe_calc", args: { expression: "6 * 7" } }),
    });
    assert.equal(objRes.status, 200);
    const objData = await objRes.json();
    assert.equal(objData.ok, true);
    assert.equal(objData.result, 42);

    // Stringified JSON args payload (used by the HTML UI)
    const strRes = await fetch(`${baseUrl}/api/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "safe_calc", args: '{"expression": "2 + 3"}' }),
    });
    assert.equal(strRes.status, 200);
    const strData = await strRes.json();
    assert.equal(strData.ok, true);
    assert.equal(strData.result, 5);
  });
});

test("playground validates malformed JSON, missing name, invalid args, 404, and payload limit", async () => {
  await withServer(async (baseUrl) => {
    const badJson = await fetch(`${baseUrl}/api/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{broken",
    });
    assert.equal(badJson.status, 400);

    const missingName = await fetch(`${baseUrl}/api/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ args: {} }),
    });
    assert.equal(missingName.status, 400);

    const badArgs = await fetch(`${baseUrl}/api/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "safe_calc", args: [1, 2] }),
    });
    assert.equal(badArgs.status, 400);

    const notFound = await fetch(`${baseUrl}/nope`);
    assert.equal(notFound.status, 404);

    const tooLarge = await fetch(`${baseUrl}/api/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "a".repeat(1_100_000),
    });
    assert.equal(tooLarge.status, 413);
  });
});
