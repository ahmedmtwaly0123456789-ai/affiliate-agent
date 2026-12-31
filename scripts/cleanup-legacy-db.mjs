import { neon } from "@neondatabase/serverless";

const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) throw new Error("DATABASE_URL is required.");
const sql = neon(databaseUrl);

// Remove only explicitly named legacy application schemas. Never drop public or the database itself.
const legacySchemas = ["claimfinder", "smart_tutor", "smarttutor", "smart_tutor_db", "smarttutor_db"];
const before = await sql.query("SELECT schema_name FROM information_schema.schemata WHERE schema_name NOT IN ('pg_catalog','information_schema','pg_toast') ORDER BY schema_name");
const existing = new Set((before || []).map((row) => row.schema_name));
for (const schema of legacySchemas) {
  if (existing.has(schema)) {
    await sql.query(`DROP SCHEMA IF EXISTS "${schema}" CASCADE`);
    console.log("Removed legacy schema:", schema);
  }
}
const remaining = await sql.query(`
  SELECT table_schema, table_name
  FROM information_schema.tables
  WHERE table_schema NOT IN ('pg_catalog','information_schema','pg_toast')
  ORDER BY table_schema, table_name
`);
console.log("Remaining user tables after targeted cleanup:", JSON.stringify(remaining));
console.log("Safety: public schema and unrelated tables were not dropped.");
