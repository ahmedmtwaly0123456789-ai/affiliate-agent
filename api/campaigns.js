import { handleCampaigns } from "./lib/affiliate-campaigns.js";

export default async function handler(req, res) {
  return handleCampaigns(req, res);
}
