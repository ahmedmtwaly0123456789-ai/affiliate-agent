import { handleLinks } from "./lib/affiliate-campaigns.js";

export default async function handler(req, res) {
  return handleLinks(req, res);
}
