import { mkdir, readFile, writeFile } from "node:fs/promises";

const required = [
  "package.json",
  "config/markets.json",
  "config/catalog.schema.json",
  "server/index.mjs",
  "server/siri/index.mjs",
  "server/siri/shopify-readonly.mjs",
  "server/siri/report.mjs",
  "server/siri/audit.mjs",
  "config/storefront-cosmetics.json",
  "config/brand-identity.json",
  "config/reference-catalog.json",
  "config/auth-identity.json",
  "config/empire-unified-registry.json",
  "public/auth.html",
  "public/reference-catalog.html",
  "public/pmcosmetics-logo.svg",
  "public/index.html",
  "public/catalog-search.mjs",
];

for (const file of required) {
  await readFile(file);
}

const packageJson = JSON.parse(await readFile("package.json", "utf8"));
const server = await readFile("server/index.mjs", "utf8");

if (!server.includes('app.get("/api/health"')) {
  throw new Error("Active server health route is missing");
}
if (!server.includes('app.get("/api/products"')) {
  throw new Error("Active products API route is missing");
}
if (!server.includes("DATA_INTAKE_LOCKED")) {
  throw new Error("Active products API lock is missing");
}
if (!server.includes('app.use("/api/siri", siriGateway)')) {
  throw new Error("Read-only Siri gateway is not mounted");
}

await mkdir("dist", { recursive: true });
await writeFile(
  "dist/build-manifest.json",
  JSON.stringify(
    {
      name: packageJson.name,
      version: packageJson.version,
      gate: "CLOSED",
      productsApi: "503 DATA_INTAKE_LOCKED",
      source: "empire-unification",
      generatedAt: new Date().toISOString(),
    },
    null,
    2,
  ) + "\n",
);
console.log(`Build completed: ${packageJson.name} (Gate CLOSED)`);
