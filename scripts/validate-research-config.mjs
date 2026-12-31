import fs from "node:fs";
const registry = JSON.parse(fs.readFileSync(new URL("../satellite/models/registry.json", import.meta.url), "utf8"));
if (!Array.isArray(registry.models) || registry.models.length < 3) throw new Error("Expected at least three candidate foundation models.");
for (const model of registry.models) {
  if (!model.id || !model.repository || !model.status) throw new Error("Invalid model registry entry.");
  if (model.status === "candidate") continue;
  if (model.status === "feature_extractor_implemented_not_run" && model.inference_script) continue;
  throw new Error("Only candidate or explicitly implemented-but-not-run model statuses are allowed.");
}
console.log("Research configuration is valid.");
