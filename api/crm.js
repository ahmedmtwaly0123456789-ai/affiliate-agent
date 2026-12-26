import { handleCrmB2b } from "./lib/crm-b2b.js";

export default async function handler(req, res) {
  return handleCrmB2b(req, res, "crm");
}
