/**
 * Local-model friendly HTML cleaner, link extractor, and overlapping context chunker.
 * Zero external dependencies — serves as the lightweight Node/TS web layer.
 */

export function htmlToCleanText(html, maxChars = 4000) {
  if (typeof html !== "string") {
    throw new TypeError("html must be a string");
  }
  const titleMatch = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
  const title = titleMatch ? decodeEntities(titleMatch[1]).replace(/\s+/g, " ").trim() : "";

  const stripped = html
    .replace(/<(script|style|noscript|svg|nav|footer|title)[^>]*>[\s\S]*?<\/\1>/gi, " ")
    .replace(/<\/(p|div|h[1-6]|li|tr|section|article|br)>/gi, "\n")
    .replace(/<[^>]+>/g, " ");

  const text = decodeEntities(stripped)
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean)
    .join("\n");

  const truncated = text.length > maxChars;
  return {
    title,
    text: truncated ? text.slice(0, maxChars) : text,
    totalChars: text.length,
    truncated,
  };
}

export function extractLinks(html, baseUrl = "", limit = 30) {
  if (typeof html !== "string") {
    throw new TypeError("html must be a string");
  }
  const seen = new Set();
  const links = [];
  const regex = /<a\b[^>]*href=["']([^"'#]+)["'][^>]*>([\s\S]*?)<\/a>/gi;
  let match;
  while ((match = regex.exec(html)) !== null && links.length < limit) {
    const rawHref = match[1].trim();
    if (/^(javascript|mailto):/i.test(rawHref)) continue;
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
  if (chunkChars <= 0) throw new RangeError("chunkChars must be positive");
  const safeOverlap = Math.max(0, Math.min(overlapChars, Math.floor(chunkChars / 2)));
  const cleaned = text.trim();
  if (!cleaned) return [];
  const chunks = [];
  let start = 0;
  let index = 1;
  while (start < cleaned.length) {
    const end = Math.min(cleaned.length, start + chunkChars);
    chunks.push({ index, start, end, text: cleaned.slice(start, end) });
    if (end >= cleaned.length) break;
    start = end - safeOverlap;
    index += 1;
  }
  return chunks;
}

function decodeEntities(value) {
  return value
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'");
}
