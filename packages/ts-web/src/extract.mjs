/**
 * Local-model friendly HTML cleaner, link extractor, and overlapping context chunker.
 * Zero external dependencies — serves as the lightweight Node/TS web layer.
 */

export function htmlToCleanText(html, maxChars = 4000) {
  if (typeof html !== "string") {
    throw new TypeError("html must be a string");
  }
  if (!Number.isFinite(maxChars) || maxChars <= 0) {
    throw new RangeError("maxChars must be a positive finite number");
  }
  const safeMax = Math.floor(maxChars);
  const withoutComments = html.replace(/<!--[\s\S]*?-->/g, " ");
  const titleMatch = withoutComments.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
  const title = titleMatch ? decodeEntities(titleMatch[1]).replace(/\s+/g, " ").trim() : "";

  const stripped = withoutComments
    .replace(/<(script|style|noscript|svg|nav|footer|title)[^>]*>[\s\S]*?<\/\1>/gi, " ")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/(p|div|h[1-6]|li|tr|section|article)>/gi, "\n")
    .replace(/<[^>]+>/g, " ");

  const text = decodeEntities(stripped)
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean)
    .join("\n");

  const truncated = text.length > safeMax;
  return {
    title,
    text: truncated ? text.slice(0, safeMax) : text,
    totalChars: text.length,
    truncated,
  };
}

export function extractLinks(html, baseUrl = "", limit = 30) {
  if (typeof html !== "string") {
    throw new TypeError("html must be a string");
  }
  if (!Number.isFinite(limit) || limit < 0) {
    throw new RangeError("limit must be a non-negative finite number");
  }
  const safeLimit = Math.floor(limit);
  const cleanedHtml = html
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(/<(script|style|noscript)[^>]*>[\s\S]*?<\/\1>/gi, " ");
  const seen = new Set();
  const links = [];
  const regex = /<a\b[^>]*href=["']([^"']+)["'][^>]*>([\s\S]*?)<\/a>/gi;
  let match;
  while ((match = regex.exec(cleanedHtml)) !== null && links.length < safeLimit) {
    const rawHref = decodeEntities(match[1]).trim();
    if (!rawHref || rawHref.startsWith("#")) continue;
    if (/^(javascript|mailto|data):/i.test(rawHref)) continue;
    let url = rawHref;
    if (baseUrl) {
      try {
        url = new URL(rawHref, baseUrl).toString();
      } catch {
        continue;
      }
    }
    if (seen.has(url)) continue;
    seen.add(url);
    const text = decodeEntities(match[2].replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim();
    links.push({ text: text.slice(0, 120), url });
  }
  return links;
}

export function chunkTextForContext(text, chunkChars = 1500, overlapChars = 150) {
  if (typeof text !== "string") {
    throw new TypeError("text must be a string");
  }
  if (!Number.isFinite(chunkChars) || chunkChars <= 0) {
    throw new RangeError("chunkChars must be a positive finite number");
  }
  if (!Number.isFinite(overlapChars)) {
    throw new RangeError("overlapChars must be a finite number");
  }
  const safeChunk = Math.max(1, Math.floor(chunkChars));
  const safeOverlap = Math.max(0, Math.min(Math.floor(overlapChars), Math.floor(safeChunk / 2)));
  const cleaned = text.trim();
  if (!cleaned) return [];
  const chunks = [];
  let start = 0;
  let index = 1;
  while (start < cleaned.length) {
    const end = Math.min(cleaned.length, start + safeChunk);
    chunks.push({ index, start, end, text: cleaned.slice(start, end) });
    if (end >= cleaned.length) break;
    start = end - safeOverlap;
    index += 1;
  }
  return chunks;
}

const NAMED_ENTITIES = {
  nbsp: " ",
  amp: "&",
  lt: "<",
  gt: ">",
  quot: '"',
  apos: "'",
};

function decodeEntities(value) {
  return value.replace(/&(#x[0-9a-fA-F]+|#\d+|[a-zA-Z]+);/g, (full, entity) => {
    if (entity.startsWith("#x") || entity.startsWith("#X")) {
      const cp = Number.parseInt(entity.slice(2), 16);
      return Number.isFinite(cp) && cp >= 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : full;
    }
    if (entity.startsWith("#")) {
      const cp = Number.parseInt(entity.slice(1), 10);
      return Number.isFinite(cp) && cp >= 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : full;
    }
    const named = NAMED_ENTITIES[entity.toLowerCase()];
    return named !== undefined ? named : full;
  });
}
