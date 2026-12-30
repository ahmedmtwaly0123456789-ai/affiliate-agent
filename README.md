# ClaimFinder

ClaimFinder is a privacy-first guide for people who want to search official sources for potentially unclaimed money and assets.

## Initial coverage
- United States — state unclaimed-property programs and selected federal agency resources.
- Australia — ASIC/Moneysmart and separately verified government channels.
- Canada — Bank of Canada and separately verified provincial registries.
- United Kingdom — My Lost Account, Pension Tracing Service and Bona Vacantia estate guidance.
- New Zealand — Inland Revenue unclaimed-money search.
- Singapore — Government unclaimed-monies register (link-out only; reuse of register content requires written permission).
- France — Ciclade dormant-assets service.
- South Africa — GEPF-specific unclaimed resignation-benefit guidance (not a national registry).

The current source directory is `data/claimfinder/sources.json`; the read-only API is `GET /api/claimfinder/sources`.

## Safety principles
- Searches are initiated by the user on the official authority's website.
- No bulk personal-record collection, scraping, lead generation, or unsolicited outreach.
- No identity documents, bank credentials, passwords, or claim submissions are collected.
- A potential match is not proof of ownership. The authority decides entitlement.
- No fees are charged for official searches or claims. Monetization is disabled pending legal review and confirmation of lawful payment options from Egypt.

## Database
ClaimFinder uses the existing Neon `DATABASE_URL` through a separate PostgreSQL schema named `claimfinder`. Its first table stores only public source metadata. The migration is additive and does not alter or delete legacy tables or records.

Run checks:
```sh
npm ci
npm run check
npm run test:node
```

Run the ClaimFinder database migration from GitHub Actions using the repository secret `DATABASE_URL`, or run `npm run db:migrate:claimfinder` in an environment where that variable is securely configured.

## Deployment
The existing Vercel project and its environment variables are intentionally retained. Production changes must be reviewed and merged deliberately; this branch does not modify production until merged and deployed.

The expanded directory contains 19 sources across eight countries. `verified` confirms source identity and described scope only; it does not establish entitlement, exhaustive coverage, or permission for automation.
