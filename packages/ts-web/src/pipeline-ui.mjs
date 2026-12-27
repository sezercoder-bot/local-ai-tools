/**
 * Bilingual (EN / TR) Pipeline Builder helpers, client/server DAG validation,
 * sample templates, and execution trace formatting for Local AI Tools Playground v2.
 * Zero external dependencies.
 */

const STEP_ID_RE = /^[A-Za-z_][A-Za-z0-9_-]*$/;
const PLACEHOLDER_RE = /\{\{\s*([^{}]+?)\s*\}\}/g;
const DIRECT_STEP_REF_RE = /\bsteps\.([A-Za-z_][A-Za-z0-9_-]*)\b/g;

export const I18N = {
  en: {
    title: "Local AI Tools — Interactive Playground v2",
    tabTools: "Tools Explorer",
    tabPipeline: "Pipeline Builder",
    tabTraces: "Trace Viewer",
    search: "Filter tools...",
    args: "JSON Arguments",
    run: "Run Tool",
    out: "Output",
    pipelineTemplates: "Sample Pipelines",
    loadSample: "Load Template",
    pipelineName: "Pipeline Name",
    pipelineDesc: "Description",
    pipelineVars: "Variables (JSON)",
    stepsHeading: "Pipeline Steps (Visual Editor)",
    addStep: "+ Add Step",
    rawJson: "Pipeline JSON Spec",
    dagPreview: "DAG Execution Waves",
    validateBtn: "Validate / Dry-Run",
    runPipelineBtn: "Run Pipeline",
    stepId: "Step ID",
    stepTool: "Tool",
    stepDeps: "Depends On (comma-separated)",
    stepWhen: "Condition (when)",
    stepArgs: "Arguments (JSON)",
    stepContinue: "Continue on error",
    removeStep: "Remove",
    moveUp: "Up",
    moveDown: "Down",
    traceHistory: "Execution Traces",
    refreshTraces: "Refresh",
    clearTraces: "Clear",
    noTraces: "No traces yet. Run a tool or pipeline to inspect latency and step outputs.",
    statusOk: "OK",
    statusError: "ERROR",
    statusSkipped: "SKIPPED",
    statusPlanned: "PLANNED",
    totalLatency: "Total Latency",
    succeeded: "Succeeded",
    failed: "Failed",
    skipped: "Skipped",
    planned: "Planned",
    waveLabel: "Wave",
    stepTimeline: "Step Execution Waterfall",
    resolvedArgs: "Resolved Args",
    stepOutput: "Step Output",
    validDag: "Valid DAG",
    invalidDag: "Validation Error",
    cycleDetected: "Cycle detected",
    interpolationHint: "Tip: Use {{steps.<id>.output.<field>}} or {{vars.<key>}} in args and 'when'.",
  },
  tr: {
    title: "Local AI Tools — Etkileşimli Oyun Alanı v2",
    tabTools: "Araç Gezgini",
    tabPipeline: "Pipeline Oluşturucu",
    tabTraces: "İzleme Görüntüleyici",
    search: "Araç filtrele...",
    args: "JSON Argümanları",
    run: "Aracı Çalıştır",
    out: "Çıktı",
    pipelineTemplates: "Hazır Pipeline Şablonları",
    loadSample: "Şablonu Yükle",
    pipelineName: "Pipeline Adı",
    pipelineDesc: "Açıklama",
    pipelineVars: "Değişkenler (JSON)",
    stepsHeading: "Pipeline Adımları (Görsel Düzenleyici)",
    addStep: "+ Adım Ekle",
    rawJson: "Pipeline JSON Tanımı",
    dagPreview: "DAG Çalışma Dalgaları",
    validateBtn: "Doğrula / Dry-Run",
    runPipelineBtn: "Pipeline Çalıştır",
    stepId: "Adım Kimliği (ID)",
    stepTool: "Araç",
    stepDeps: "Bağımlılıklar (virgülle)",
    stepWhen: "Koşul (when)",
    stepArgs: "Argümanlar (JSON)",
    stepContinue: "Hatada devam et",
    removeStep: "Sil",
    moveUp: "Yukarı",
    moveDown: "Aşağı",
    traceHistory: "Çalışma İzleri",
    refreshTraces: "Yenile",
    clearTraces: "Temizle",
    noTraces: "Henüz iz yok. Gecikme ve adım çıktılarını görmek için bir araç veya pipeline çalıştırın.",
    statusOk: "BAŞARILI",
    statusError: "HATA",
    statusSkipped: "ATLANDI",
    statusPlanned: "PLANLANDI",
    totalLatency: "Toplam Gecikme",
    succeeded: "Başarılı",
    failed: "Hatalı",
    skipped: "Atlanan",
    planned: "Planlanan",
    waveLabel: "Dalga",
    stepTimeline: "Adım Çalışma Zaman Çizelgesi",
    resolvedArgs: "Çözümlenen Argümanlar",
    stepOutput: "Adım Çıktısı",
    validDag: "Geçerli DAG",
    invalidDag: "Doğrulama Hatası",
    cycleDetected: "Döngü tespit edildi",
    interpolationHint: "İpucu: Argüman ve 'when' içinde {{steps.<id>.output.<alan>}} veya {{vars.<anahtar>}} kullanın.",
  },
};

export const SAMPLE_PIPELINES = [
  {
    id: "repo-health-audit",
    title: {
      en: "Repo Health & Token Budget Audit",
      tr: "Depo Sağlığı ve Token Bütçe Denetimi",
    },
    description: {
      en: "Scans workspace tree, estimates README token budget, hashes README, and computes remaining context.",
      tr: "Çalışma alanı ağacını tarar, README token bütçesini ölçer, SHA-256 özetini alır ve kalan bağlamı hesaplar.",
    },
    spec: {
      name: "repo-health-audit",
      description: "Inspect workspace tree, check README token budget, and compute remaining context tokens.",
      vars: { target_doc: "README.md", context_window: 8192 },
      steps: [
        {
          id: "tree",
          tool: "repo_tree",
          description: "List top-level files",
          args: { max_depth: 2, limit: 30 },
        },
        {
          id: "budget",
          tool: "prompt_budget",
          description: "Estimate README token usage",
          depends_on: ["tree"],
          when: "{{steps.tree.output.count}} > 0",
          args: { path: "{{vars.target_doc}}", context_window: "{{vars.context_window}}" },
        },
        {
          id: "hash_doc",
          tool: "hash_file",
          description: "Compute SHA-256 fingerprint",
          depends_on: ["tree"],
          args: { path: "{{vars.target_doc}}", algorithm: "sha256" },
        },
        {
          id: "remaining",
          tool: "safe_calc",
          description: "Compute remaining context window",
          depends_on: ["budget"],
          when: "{{steps.budget.output.fits_comfortably}} == true",
          args: { expression: "{{vars.context_window}} - {{steps.budget.output.estimated_tokens}}" },
        },
      ],
    },
  },
  {
    id: "docs-and-outline",
    title: {
      en: "Docs Search & Outline Pipeline",
      tr: "Doküman Arama ve Başlık Özeti",
    },
    description: {
      en: "Searches local Markdown docs, extracts README table of contents, and reads the opening lines.",
      tr: "Yerel Markdown dokümanlarında arama yapar, README içindekiler tablosunu çıkarır ve ilk satırları okur.",
    },
    spec: {
      name: "docs-and-outline",
      description: "Search local docs, inspect TOC, and read header excerpt.",
      vars: { query: "MCP", doc: "README.md" },
      steps: [
        {
          id: "docs",
          tool: "local_docs_index",
          args: { query: "{{vars.query}}", limit: 3 },
        },
        {
          id: "toc",
          tool: "markdown_toc",
          depends_on: ["docs"],
          args: { path: "{{vars.doc}}" },
        },
        {
          id: "preview",
          tool: "doc_read",
          depends_on: ["toc"],
          when: "{{steps.toc.output.count}} > 0",
          args: { path: "{{vars.doc}}", max_lines: 12 },
        },
      ],
    },
  },
  {
    id: "conditional-branch-demo",
    title: {
      en: "Conditional Branching Demo",
      tr: "Koşullu Dallanma Demosu",
    },
    description: {
      en: "Demonstrates variable interpolation plus both taken and skipped conditional branches.",
      tr: "Değişken yerleştirme ile hem çalışan hem atlanan koşullu dalları gösterir.",
    },
    spec: {
      name: "conditional-branch-demo",
      description: "Compute base expression, run matching branch, skip non-matching branch.",
      vars: { base: 21 },
      steps: [
        {
          id: "calc_base",
          tool: "safe_calc",
          args: { expression: "{{vars.base}} * 2" },
        },
        {
          id: "taken_branch",
          tool: "safe_calc",
          depends_on: ["calc_base"],
          when: "{{steps.calc_base.output.result}} == 42",
          args: { expression: "{{steps.calc_base.output.result}} + 8" },
        },
        {
          id: "skipped_branch",
          tool: "safe_calc",
          depends_on: ["calc_base"],
          when: "{{steps.calc_base.output.result}} > 100",
          args: { expression: "{{steps.calc_base.output.result}} * 10" },
        },
      ],
    },
  },
];

function extractPlaceholders(value, out = []) {
  if (typeof value === "string") {
    PLACEHOLDER_RE.lastIndex = 0;
    let m;
    while ((m = PLACEHOLDER_RE.exec(value)) !== null) {
      out.push(m[1].trim());
    }
  } else if (Array.isArray(value)) {
    for (const item of value) extractPlaceholders(item, out);
  } else if (value && typeof value === "object") {
    for (const v of Object.values(value)) extractPlaceholders(v, out);
  }
  return out;
}

function findCycle(nodeIds, depsMap) {
  const state = new Map();
  const stack = [];

  function dfs(node) {
    state.set(node, 1);
    stack.push(node);
    for (const dep of depsMap.get(node) || []) {
      const s = state.get(dep) || 0;
      if (s === 1) {
        const idx = stack.indexOf(dep);
        return [...stack.slice(idx), dep];
      }
      if (s === 0) {
        const found = dfs(dep);
        if (found) return found;
      }
    }
    stack.pop();
    state.set(node, 2);
    return null;
  }

  for (const id of nodeIds) {
    if ((state.get(id) || 0) === 0) {
      const found = dfs(id);
      if (found) return found;
    }
  }
  return [];
}

/**
 * Validate a pipeline draft object, compute dependencies, DAG wave levels, and detect cycles.
 * @param {unknown} spec
 * @param {Iterable<string> | null} [knownTools]
 */
export function validatePipelineDraft(spec, knownTools = null) {
  const errors = [];
  if (!spec || typeof spec !== "object" || Array.isArray(spec)) {
    return {
      valid: false,
      errors: ["Pipeline specification must be a JSON object."],
      cycle: null,
      executionOrder: [],
      levels: [],
      dependencies: {},
    };
  }

  const toolSet = knownTools ? new Set(knownTools) : null;
  const rawSteps = spec.steps;
  if (!Array.isArray(rawSteps) || rawSteps.length === 0) {
    return {
      valid: false,
      errors: ["Pipeline 'steps' must be a non-empty array."],
      cycle: null,
      executionOrder: [],
      levels: [],
      dependencies: {},
    };
  }

  const stepMap = new Map();
  const orderIndex = new Map();

  rawSteps.forEach((step, idx) => {
    if (!step || typeof step !== "object" || Array.isArray(step)) {
      errors.push(`Step at index ${idx} must be an object.`);
      return;
    }
    const id = typeof step.id === "string" ? step.id.trim() : "";
    if (!id || !STEP_ID_RE.test(id)) {
      errors.push(`Step at index ${idx} has invalid id: ${JSON.stringify(step.id)}.`);
      return;
    }
    if (stepMap.has(id)) {
      errors.push(`Duplicate step id: '${id}'.`);
      return;
    }
    const tool = typeof step.tool === "string" ? step.tool.trim() : "";
    if (!tool) {
      errors.push(`Step '${id}' must define a non-empty 'tool'.`);
    } else if (toolSet && !toolSet.has(tool)) {
      errors.push(`Step '${id}' references unknown tool '${tool}'.`);
    }
    if (step.args !== undefined && (step.args === null || typeof step.args !== "object" || Array.isArray(step.args))) {
      errors.push(`Step '${id}' field 'args' must be a JSON object.`);
    }
    if (step.depends_on !== undefined && !Array.isArray(step.depends_on)) {
      errors.push(`Step '${id}' field 'depends_on' must be an array of step IDs.`);
    }
    stepMap.set(id, step);
    orderIndex.set(id, idx);
  });

  const depsMap = new Map();
  for (const [sid, step] of stepMap.entries()) {
    const depList = [];
    const seen = new Set();
    const addDep = (depId, source) => {
      if (depId === sid) {
        errors.push(`Step '${sid}' cannot depend on itself (${source}).`);
        return;
      }
      if (!stepMap.has(depId)) {
        errors.push(`Step '${sid}' references unknown step '${depId}' (${source}).`);
        return;
      }
      if (!seen.has(depId)) {
        seen.add(depId);
        depList.push(depId);
      }
    };

    if (Array.isArray(step.depends_on)) {
      for (const rawDep of step.depends_on) {
        if (typeof rawDep !== "string" || !rawDep.trim()) {
          errors.push(`Step '${sid}' has invalid depends_on entry.`);
        } else {
          addDep(rawDep.trim(), "depends_on");
        }
      }
    }

    for (const expr of extractPlaceholders(step.args || {})) {
      if (expr.startsWith("steps.")) {
        const refId = expr.split(".")[1]?.split("[")[0] || "";
        if (refId) addDep(refId, `{{${expr}}}`);
      } else if (!expr.startsWith("vars.")) {
        errors.push(`Step '${sid}' uses unsupported interpolation namespace in '{{${expr}}}'.`);
      }
    }

    if (typeof step.when === "string") {
      for (const expr of extractPlaceholders(step.when)) {
        if (expr.startsWith("steps.")) {
          const refId = expr.split(".")[1]?.split("[")[0] || "";
          if (refId) addDep(refId, `when {{${expr}}}`);
        }
      }
      const stripped = step.when.replace(PLACEHOLDER_RE, " ");
      DIRECT_STEP_REF_RE.lastIndex = 0;
      let m;
      while ((m = DIRECT_STEP_REF_RE.exec(stripped)) !== null) {
        addDep(m[1], `when steps.${m[1]}`);
      }
    }
    depsMap.set(sid, depList);
  }

  if (errors.length > 0) {
    return {
      valid: false,
      errors,
      cycle: null,
      executionOrder: [],
      levels: [],
      dependencies: Object.fromEntries(depsMap),
    };
  }

  const inDegree = new Map();
  const dependents = new Map();
  for (const sid of stepMap.keys()) {
    inDegree.set(sid, (depsMap.get(sid) || []).length);
    dependents.set(sid, []);
  }
  for (const [sid, deps] of depsMap.entries()) {
    for (const dep of deps) dependents.get(dep).push(sid);
  }

  let currentWave = [...inDegree.entries()]
    .filter(([, deg]) => deg === 0)
    .map(([id]) => id)
    .sort((a, b) => orderIndex.get(a) - orderIndex.get(b));

  const executionOrder = [];
  const levels = [];
  while (currentWave.length > 0) {
    levels.push(currentWave);
    const nextWave = [];
    for (const sid of currentWave) {
      executionOrder.push(sid);
      for (const nxt of dependents.get(sid)) {
        const nextDeg = inDegree.get(nxt) - 1;
        inDegree.set(nxt, nextDeg);
        if (nextDeg === 0) nextWave.push(nxt);
      }
    }
    currentWave = nextWave.sort((a, b) => orderIndex.get(a) - orderIndex.get(b));
  }

  if (executionOrder.length !== stepMap.size) {
    const cycle = findCycle([...stepMap.keys()], depsMap);
    const desc = cycle.length > 0 ? cycle.join(" -> ") : "unknown";
    return {
      valid: false,
      errors: [`Cycle detected in pipeline DAG: ${desc}`],
      cycle,
      executionOrder: [],
      levels: [],
      dependencies: Object.fromEntries(depsMap),
    };
  }

  return {
    valid: true,
    errors: [],
    cycle: null,
    executionOrder,
    levels,
    dependencies: Object.fromEntries(depsMap),
  };
}

export function formatDurationMs(ms) {
  const value = Number(ms);
  if (!Number.isFinite(value) || value < 0) return "0.00 ms";
  if (value >= 1000) return `${(value / 1000).toFixed(2)} s`;
  return `${value.toFixed(2)} ms`;
}

/**
 * Convert a pipeline or single-tool execution trace into a localized, waterfall-ready summary.
 * @param {Record<string, any>} trace
 * @param {"en" | "tr"} [lang="en"]
 */
export function buildTraceSummary(trace, lang = "en") {
  const dict = I18N[lang] || I18N.en;
  const rawSteps = Array.isArray(trace?.steps) ? trace.steps : [];
  const latencies = rawSteps.map((s) => (Number.isFinite(Number(s?.latency_ms)) ? Number(s.latency_ms) : 0));
  const maxStepLatencyMs = Math.max(0.001, ...latencies);
  const totalLatencyMs = Number.isFinite(Number(trace?.total_latency_ms))
    ? Number(trace.total_latency_ms)
    : latencies.reduce((acc, n) => acc + n, 0);

  const labelForStatus = (status) => {
    switch (status) {
      case "ok":
        return dict.statusOk;
      case "error":
        return dict.statusError;
      case "skipped":
        return dict.statusSkipped;
      case "planned":
        return dict.statusPlanned;
      default:
        return String(status || "").toUpperCase();
    }
  };

  const steps = rawSteps.map((s) => {
    const lat = Number.isFinite(Number(s?.latency_ms)) ? Number(s.latency_ms) : 0;
    const widthPct = s?.status === "skipped" || s?.status === "planned"
      ? 0
      : Math.max(4, Math.min(100, Math.round((lat / maxStepLatencyMs) * 100)));
    return {
      id: String(s?.id || ""),
      tool: String(s?.tool || ""),
      level: Number.isInteger(s?.level) ? s.level : 0,
      dependsOn: Array.isArray(s?.depends_on) ? s.depends_on : [],
      status: String(s?.status || "unknown"),
      statusLabel: labelForStatus(s?.status),
      latencyMs: lat,
      latencyLabel: formatDurationMs(lat),
      widthPct,
      when: s?.when ?? null,
      conditionResult: s?.condition_result ?? null,
      skipReason: s?.skip_reason || null,
      error: s?.error || null,
      resolvedArgs: s?.resolved_args ?? s?.args ?? null,
      output: s?.output ?? null,
    };
  });

  const summary = trace?.summary || {
    total: steps.length,
    succeeded: steps.filter((s) => s.status === "ok").length,
    failed: steps.filter((s) => s.status === "error").length,
    skipped: steps.filter((s) => s.status === "skipped").length,
    planned: steps.filter((s) => s.status === "planned").length,
  };

  const overallStatus = trace?.dry_run ? "planned" : trace?.ok ? "ok" : "error";

  return {
    traceId: trace?.trace_id || null,
    kind: trace?.kind || "pipeline",
    pipeline: String(trace?.pipeline || "unnamed-pipeline"),
    description: String(trace?.description || ""),
    dryRun: Boolean(trace?.dry_run),
    status: overallStatus,
    statusLabel: labelForStatus(overallStatus),
    totalLatencyMs,
    totalLatencyLabel: formatDurationMs(totalLatencyMs),
    levels: Array.isArray(trace?.levels) ? trace.levels : [],
    counts: summary,
    steps,
  };
}
