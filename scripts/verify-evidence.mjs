// Reads evidence/*.json and fails when the recorded run cannot support a
// "all green" claim. Offline: reads no secret, calls no endpoint.
//
// Usage: node scripts/verify-evidence.mjs [file]

import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname } from "node:path";

const ALLOWED = new Set(["pass", "not_run"]);
const EVIDENCE_PATH = process.argv[2] ?? "evidence/ci-run-2026-11-08.json";
const OUT = "dist/evidence-verification.json";

const evidence = JSON.parse(await readFile(EVIDENCE_PATH, "utf8"));
const problems = [];
const warnings = [];

if (!Array.isArray(evidence.suites) || evidence.suites.length === 0) {
  problems.push("EVIDENCE_MISSING: no suites recorded");
}

const seen = new Set();
for (const suite of evidence.suites ?? []) {
  if (!suite?.name) problems.push("SUITE_UNNAMED");
  else if (seen.has(suite.name)) problems.push(`SUITE_DUPLICATED: ${suite.name}`);
  else seen.add(suite.name);
  if (!ALLOWED.has(suite?.status)) problems.push(`SUITE_STATUS_UNKNOWN: ${suite?.name} -> ${suite?.status}`);
  // A skipped suite is allowed, but it can never be counted as green.
  if (suite?.status === "not_run" && !suite?.note) warnings.push(`NOT_RUN_UNEXPLAINED: ${suite.name}`);
}

const passed = (evidence.suites ?? []).filter((suite) => suite.status === "pass").length;
const notRun = (evidence.suites ?? []).filter((suite) => suite.status === "not_run").length;
if (passed === 0) problems.push("NO_PASSING_SUITES");

if (evidence.versionSkew && evidence.versionSkew.severity !== "low") {
  warnings.push(`VERSION_SKEW(${evidence.versionSkew.severity}): ${evidence.versionSkew.where} -- ${evidence.versionSkew.detail}`);
}

let manifest = null;
try {
  manifest = JSON.parse(await readFile("dist/build-manifest.json", "utf8"));
} catch {
  // build evidence is optional here: verify-evidence is also run before build.
}
if (manifest) {
  if (manifest.gate !== "CLOSED") problems.push("BUILD_GATE_NOT_CLOSED");
  if (manifest.productsApi !== "503 DATA_INTAKE_LOCKED") problems.push("PRODUCTS_API_LOCK_MISSING");
}

const report = {
  checkedAt: new Date().toISOString(),
  evidence: EVIDENCE_PATH,
  suites: seen.size,
  passed,
  notRun,
  // Never report green while any suite did not run.
  allGreen: problems.length === 0 && notRun === 0,
  buildEvidenceChecked: Boolean(manifest),
  problems,
  warnings
};

await mkdir(dirname(OUT), { recursive: true });
await writeFile(OUT, JSON.stringify(report, null, 2), "utf8");

console.log(JSON.stringify(report, null, 2));
if (problems.length > 0) process.exitCode = 1;
