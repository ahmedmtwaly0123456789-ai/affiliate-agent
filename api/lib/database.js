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
  try {
    return await sql.query(query, params);
  } catch (error) {
    throw new DatabaseError("Database query failed", { cause: error });
  }
}
