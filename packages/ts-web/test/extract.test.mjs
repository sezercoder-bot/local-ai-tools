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

test("htmlToCleanText handles comments, br tags, entities, truncation, and invalid args", () => {
  const html = `<!-- secret comment --><div>Line 1<br/>Line 2 &amp;lt;tag&amp;gt; &#65; &#x42;</div>`;
  const result = htmlToCleanText(html, 20);
  assert.doesNotMatch(result.text, /secret/);
  assert.equal(result.truncated, true);
  assert.equal(result.text.length, 20);

  const full = htmlToCleanText(html, 200);
  assert.equal(full.text, "Line 1\nLine 2 &lt;tag&gt; A B");

  assert.throws(() => htmlToCleanText(123), TypeError);
  assert.throws(() => htmlToCleanText("<p>x</p>", 0), RangeError);
  assert.throws(() => htmlToCleanText("<p>x</p>", Number.NaN), RangeError);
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

test("extractLinks ignores comments, scripts, dangerous schemes, and enforces limit", () => {
  const html = `
    <!-- <a href="/commented">Hidden</a> -->
    <script>const x = '<a href="/scripted">Scripted</a>';</script>
    <a href="  JavaScript:alert(1)">XSS</a>
    <a href="data:text/html,hi">Data</a>
    <a href="#section">Anchor</a>
    <a href="/search?a=1&amp;b=2">Search</a>
    <a href="/second">Second</a>
  `;
  const links = extractLinks(html, "https://local.test", 1);
  assert.equal(links.length, 1);
  assert.equal(links[0].url, "https://local.test/search?a=1&b=2");

  assert.equal(extractLinks('<a href="/a">A</a>', "not a valid base url").length, 0);
  assert.throws(() => extractLinks(null), TypeError);
  assert.throws(() => extractLinks("", "", -1), RangeError);
});

test("chunkTextForContext splits long text with overlap", () => {
  const text = "A".repeat(250);
  const chunks = chunkTextForContext(text, 100, 20);
  assert.equal(chunks.length, 3);
  assert.equal(chunks[0].end, 100);
  assert.equal(chunks[1].start, 80);
});

test("chunkTextForContext validates bounds and handles whitespace", () => {
  assert.deepEqual(chunkTextForContext("   \n\t  ", 100, 10), []);
  // Overlap larger than half of chunkChars is capped safely to avoid infinite loops.
  const chunks = chunkTextForContext("ABCDEFGHIJ", 4, 99);
  assert.equal(chunks[0].end, 4);
  assert.equal(chunks[1].start, 2);

  assert.throws(() => chunkTextForContext(42), TypeError);
  assert.throws(() => chunkTextForContext("abc", 0), RangeError);
  assert.throws(() => chunkTextForContext("abc", Number.NaN), RangeError);
  assert.throws(() => chunkTextForContext("abc", Number.POSITIVE_INFINITY), RangeError);
  assert.throws(() => chunkTextForContext("abc", 10, Number.NaN), RangeError);
});
