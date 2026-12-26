import { handleGo } from "./lib/affiliate-campaigns.js";

export default async function handler(req, res) {
  return handleGo(req, res);
}
