import test from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import {
  I18N,
  SAMPLE_PIPELINES,
  buildTraceSummary,
  formatDurationMs,
  validatePipelineDraft,
} from "../src/pipeline-ui.mjs";
import { createPlaygroundServer } from "../src/playground.mjs";

async function withServer(fn) {
  const server = createPlaygroundServer();
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address();
  const baseUrl = `http://127.0.0.1:${port}`;
  try {
    await fn(baseUrl);
  } finally {
    server.closeAllConnections?.();
    await new Promise((resolve) => server.close(resolve));
  }
}

test("I18N has complete EN/TR parity and all sample pipelines validate cleanly", () => {
  const enKeys = Object.keys(I18N.en).sort();
  const trKeys = Object.keys(I18N.tr).sort();
  assert.deepEqual(trKeys, enKeys);
  assert.notEqual(I18N.en.tabPipeline, I18N.tr.tabPipeline);
  assert.notEqual(I18N.en.tabTraces, I18N.tr.tabTraces);

  assert.ok(SAMPLE_PIPELINES.length >= 3);
  for (const sample of SAMPLE_PIPELINES) {
    assert.ok(sample.title.en && sample.title.tr);
    const check = validatePipelineDraft(sample.spec);
    assert.equal(check.valid, true, `Sample '${sample.id}' failed validation: ${check.errors.join(", ")}`);
    assert.ok(check.levels.length >= 2);
  }
});

test("validatePipelineDraft resolves implicit/explicit DAG waves and detects cycles", () => {
  const spec = {
    name: "wave-test",
    steps: [
      { id: "c", tool: "safe_calc", args: { expression: "{{steps.a.output.result}} + {{steps.b.output.result}}" } },
      { id: "a", tool: "safe_calc", args: { expression: "1 + 1" } },
      { id: "b", tool: "safe_calc", args: { expression: "2 + 2" } },
    ],
  };
  const valid = validatePipelineDraft(spec, ["safe_calc"]);
  assert.equal(valid.valid, true);
  assert.deepEqual(valid.levels, [["a", "b"], ["c"]]);
  assert.deepEqual(valid.executionOrder, ["a", "b", "c"]);

  // Cycle detection
  const cyclic = validatePipelineDraft({
    steps: [
      { id: "s1", tool: "safe_calc", depends_on: ["s2"], args: {} },
      { id: "s2", tool: "safe_calc", depends_on: ["s3"], args: {} },
      { id: "s3", tool: "safe_calc", depends_on: ["s1"], args: {} },
    ],
  });
  assert.equal(cyclic.valid, false);
  assert.ok(Array.isArray(cyclic.cycle) && cyclic.cycle.length >= 4);
  assert.equal(cyclic.cycle[0], cyclic.cycle[cyclic.cycle.length - 1]);

  // Unknown tool, duplicate ID, self-dependency, bad namespace
  assert.equal(validatePipelineDraft({ steps: [{ id: "a", tool: "unknown_tool" }] }, ["safe_calc"]).valid, false);
  assert.equal(validatePipelineDraft({ steps: [{ id: "a", tool: "safe_calc" }, { id: "a", tool: "safe_calc" }] }).valid, false);
  assert.equal(validatePipelineDraft({ steps: [{ id: "a", tool: "safe_calc", depends_on: ["a"] }] }).valid, false);
  assert.equal(validatePipelineDraft({ steps: [{ id: "a", tool: "safe_calc", args: { x: "{{env.SECRET}}" } }] }).valid, false);
});

test("buildTraceSummary formats waterfall widths and bilingual EN/TR labels", () => {
  const rawTrace = {
    trace_id: "tr-1",
    ok: true,
    dry_run: false,
    pipeline: "demo",
    total_latency_ms: 15.0,
    levels: [["s1"], ["s2", "s3"]],
    summary: { total: 3, succeeded: 2, failed: 0, skipped: 1 },
    steps: [
      { id: "s1", tool: "safe_calc", level: 0, status: "ok", latency_ms: 10.0, depends_on: [] },
      { id: "s2", tool: "safe_calc", level: 1, status: "ok", latency_ms: 5.0, depends_on: ["s1"] },
      { id: "s3", tool: "safe_calc", level: 1, status: "skipped", latency_ms: 0.0, depends_on: ["s1"], skip_reason: "condition not met" },
    ],
  };

  const en = buildTraceSummary(rawTrace, "en");
  assert.equal(en.statusLabel, "OK");
  assert.equal(en.steps[0].widthPct, 100);
  assert.equal(en.steps[1].widthPct, 50);
  assert.equal(en.steps[2].widthPct, 0);
  assert.equal(en.steps[2].statusLabel, "SKIPPED");

  const tr = buildTraceSummary(rawTrace, "tr");
  assert.equal(tr.statusLabel, "BAŞARILI");
  assert.equal(tr.steps[2].statusLabel, "ATLANDI");

  assert.equal(formatDurationMs(4.25), "4.25 ms");
  assert.equal(formatDurationMs(1250), "1.25 s");
});

test("playground v2 serves bilingual Pipeline Builder + Trace Viewer APIs end-to-end", async () => {
  await withServer(async (baseUrl) => {
    // HTML contains v2 UI tabs and bilingual toggle without unsafe div.innerHTML
    const htmlRes = await fetch(`${baseUrl}/`);
    assert.equal(htmlRes.status, 200);
    const html = await htmlRes.text();
    assert.match(html, /Pipeline Builder/);
    assert.match(html, /Trace Viewer/);
    assert.match(html, /Pipeline Oluşturucu/);
    assert.match(html, /İzleme Görüntüleyici/);
    assert.doesNotMatch(html, /div\.innerHTML/);
    const scriptMatch = html.match(/<script>([\s\S]*?)<\/script>/);
    assert.ok(scriptMatch, "expected inline <script> tag in Playground HTML");
    assert.doesNotThrow(() => new vm.Script(scriptMatch[1]), "inline Playground JS must parse cleanly");

    // Samples endpoint
    const samplesRes = await fetch(`${baseUrl}/api/pipelines/samples`);
    assert.equal(samplesRes.status, 200);
    const samplesJson = await samplesRes.json();
    assert.equal(samplesJson.ok, true);
    assert.ok(samplesJson.samples.length >= 3);

    // Validate a valid pipeline
    const demoSpec = SAMPLE_PIPELINES.find((s) => s.id === "conditional-branch-demo").spec;
    const valRes = await fetch(`${baseUrl}/api/pipeline/validate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pipeline: demoSpec }),
    });
    assert.equal(valRes.status, 200);
    const valData = await valRes.json();
    assert.equal(valData.ok, true);
    assert.equal(valData.dry_run, true);
    assert.deepEqual(valData.levels, [["calc_base"], ["taken_branch", "skipped_branch"]]);

    // Reject a cyclic pipeline with 400
    const cycRes = await fetch(`${baseUrl}/api/pipeline/validate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pipeline: {
          steps: [
            { id: "a", tool: "safe_calc", depends_on: ["b"], args: { expression: "1" } },
            { id: "b", tool: "safe_calc", depends_on: ["a"], args: { expression: "2" } },
          ],
        },
      }),
    });
    assert.equal(cycRes.status, 400);
    const cycData = await cycRes.json();
    assert.equal(cycData.valid, false);
    assert.ok(Array.isArray(cycData.cycle));

    // Reject unknown tool via Python registry validation (400)
    const badToolRes = await fetch(`${baseUrl}/api/pipeline/validate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pipeline: { steps: [{ id: "a", tool: "nonexistent_tool", args: {} }] },
      }),
    });
    assert.equal(badToolRes.status, 400);

    // Execute the conditional pipeline and inspect structured trace
    const runRes = await fetch(`${baseUrl}/api/pipeline/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pipeline: demoSpec }),
    });
    assert.equal(runRes.status, 200);
    const runData = await runRes.json();
    assert.equal(runData.ok, true);
    assert.ok(runData.trace_id);
    assert.deepEqual(runData.summary, { total: 3, succeeded: 2, failed: 0, skipped: 1 });
    const byId = Object.fromEntries(runData.steps.map((s) => [s.id, s]));
    assert.equal(byId.calc_base.output.result, 42);
    assert.equal(byId.taken_branch.output.result, 50);
    assert.equal(byId.skipped_branch.status, "skipped");

    // Single tool call also records into trace viewer history
    const callRes = await fetch(`${baseUrl}/api/call`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: "safe_calc", args: { expression: "7 * 8" } }),
    });
    assert.equal(callRes.status, 200);
    const callData = await callRes.json();
    assert.equal(callData.result, 56);

    const tracesRes = await fetch(`${baseUrl}/api/traces`);
    assert.equal(tracesRes.status, 200);
    const tracesData = await tracesRes.json();
    assert.equal(tracesData.count, 2);
    assert.equal(tracesData.traces[0].kind, "tool");
    assert.equal(tracesData.traces[1].kind, "pipeline");

    // Clear traces
    const delRes = await fetch(`${baseUrl}/api/traces`, { method: "DELETE" });
    assert.equal(delRes.status, 200);
    const delData = await delRes.json();
    assert.equal(delData.cleared, 2);

    const afterClear = await (await fetch(`${baseUrl}/api/traces`)).json();
    assert.equal(afterClear.count, 0);
  });
});
