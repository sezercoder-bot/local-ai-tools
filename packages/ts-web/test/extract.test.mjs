import test from "node:test";
import assert from "node:assert/strict";
import { htmlToCleanText } from "../src/extract.mjs";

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
