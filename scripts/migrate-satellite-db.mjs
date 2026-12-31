import { neon } from "@neondatabase/serverless";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) throw new Error("DATABASE_URL is required.");
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const sqlText = fs.readFileSync(path.join(root, "db/satellite/schema.sql"), "utf8");
const sql = neon(databaseUrl);
for (const statement of sqlText.split(";").map((item) => item.trim()).filter(Boolean)) {
  await sql.query(statement);
}
const result = await sql.query("SELECT to_regnamespace('satellite_research') IS NOT NULL AS ready");
if (!result?.[0]?.ready) throw new Error("satellite_research schema was not created.");
console.log("Satellite research schema migration completed:", JSON.stringify(result));
