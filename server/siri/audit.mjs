// Append-only audit log for every Siri gateway request.
//
// One JSON object per line. Never records the bearer token, the Shopify token,
// or any customer address/email/phone: only the request shape and its outcome.

import { appendFile, mkdir } from "node:fs/promises";
import { dirname } from "node:path";

const AUDIT_PATH = process.env.SIRI_AUDIT_LOG_PATH || "data/audit/siri-audit.jsonl";
const REDACTED_KEYS = new Set([
  "authorization",
  "token",
  "access_token",
  "shopify_token",
  "cookie",
  "email",
  "phone",
  "address",
]);

const redact = (value, depth = 0) => {
  if (depth > 4 || value === null || value === undefined) return value;
  if (Array.isArray(value)) return value.slice(0, 20).map((item) => redact(item, depth + 1));
  if (typeof value === "object") {
    const out = {};
    for (const [key, inner] of Object.entries(value)) {
      out[key] = REDACTED_KEYS.has(key.toLowerCase()) ? "[redacted]" : redact(inner, depth + 1);
    }
    return out;
  }
  if (typeof value === "string" && value.length > 300) return `${value.slice(0, 300)}…`;
  return value;
};

/**
 * Writes one audit entry. Never throws: a failed audit write must not turn a
 * successful read into an error, but it is reported on stderr.
 */
export async function recordAudit(entry) {
  const record = {
    at: new Date().toISOString(),
    ...redact(entry),
  };
  try {
    await mkdir(dirname(AUDIT_PATH), { recursive: true });
    await appendFile(AUDIT_PATH, `${JSON.stringify(record)}\n`, "utf8");
    return record;
  } catch (error) {
    console.error(`[siri-audit] write failed: ${error instanceof Error ? error.message : "unknown"}`);
    return record;
  }
}

export const auditLogPath = () => AUDIT_PATH;
