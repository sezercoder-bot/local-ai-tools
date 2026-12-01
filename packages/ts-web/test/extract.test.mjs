import test from "node:test";
import assert from "node:assert/strict";
import { chunkTextForContext, extractLinks, htmlToCleanText } from "../src/extract.mjs";

test("htmlToCleanText strips scripts and caps output", () => {
  const html = `
    <html>
      <head><title>Local &amp; Fast</title><style>body{color:red}</style></head>
      <body>
        <script>alert("noise")</script>
        <h1>Hello World</h1>
        <p>Clean paragraph for small models.</p>
      </body>
    </html>
  `;
  const result = htmlToCleanText(html, 50);
  assert.equal(result.title, "Local & Fast");
  assert.match(result.text, /Hello World/);
  assert.doesNotMatch(result.text, /alert/);
  assert.equal(result.truncated, false);
});

test("extractLinks resolves relative URLs and deduplicates", () => {
  const html = `
    <a href="/docs">Docs</a>
    <a href="/docs">Duplicate</a>
    <a href="mailto:test@example.com">Ignore</a>
    <a href="https://example.org/api">API</a>
  `;
  const links = extractLinks(html, "https://local.test/home");
  assert.equal(links.length, 2);
  assert.equal(links[0].url, "https://local.test/docs");
  assert.equal(links[1].url, "https://example.org/api");
});

test("chunkTextForContext splits long text with overlap", () => {
  const text = "A".repeat(250);
  const chunks = chunkTextForContext(text, 100, 20);
  assert.equal(chunks.length, 3);
  assert.equal(chunks[0].end, 100);
  assert.equal(chunks[1].start, 80);
});
