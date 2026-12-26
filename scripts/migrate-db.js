import fs from "node:fs";
import { neon } from "@neondatabase/serverless";

const databaseUrl = String(process.env.DATABASE_URL || "").trim();
if (!databaseUrl) {
  console.error("DATABASE_URL is required");
  process.exit(1);
}

const schema = fs.readFileSync(new URL("../db/schema.sql", import.meta.url), "utf8");
const sql = neon(databaseUrl);

try {
  await sql.query(schema);
  console.log("CRM/B2B database schema applied.");
} catch (error) {
  console.error("Database migration failed:", error);
  process.exit(1);
}
