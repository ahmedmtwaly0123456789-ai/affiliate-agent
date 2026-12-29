import { neon } from "@neondatabase/serverless";

export class DatabaseError extends Error {
  constructor(message, { cause } = {}) {
    super(message, cause ? { cause } : undefined);
    this.name = "DatabaseError";
  }
}

export function getDatabaseUrl() {
  return String(process.env.DATABASE_URL || "").trim();
}

export function createDatabaseClient() {
  const databaseUrl = getDatabaseUrl();
  if (!databaseUrl) {
    throw new DatabaseError("DATABASE_URL is not configured");
  }
  return neon(databaseUrl);
}

export async function databaseQuery(query, params = []) {
  const sql = createDatabaseClient();
  const retryable = new Set(["40P01", "40001"]);
  for (let attempt = 0; attempt < 4; attempt += 1) {
    try {
      return await sql.query(query, params);
    } catch (error) {
      const code = error?.code || error?.cause?.code;
      if (attempt < 3 && retryable.has(String(code))) {
        await new Promise((resolve) => setTimeout(resolve, 10 + Math.random() * 40 * (2 ** attempt)));
        continue;
      }
      throw new DatabaseError("Database query failed", { cause: error });
    }
  }
}

/** Normalize Neon HTTP row arrays and node-postgres-style fullResults. */
export function queryRows(result) {
  if (Array.isArray(result)) return result;
  return Array.isArray(result?.rows) ? result.rows : [];
}
