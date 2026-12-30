# ClaimFinder — Foundation and safety specification

**Status:** research foundation only. This branch does not replace Smart Tutor and does not change production.

## Product boundary
ClaimFinder helps an individual perform their own search for potentially unclaimed assets using official sources. It explains what each source covers, helps the user navigate official search pages, and records source provenance. It does not claim that a match is legally theirs.

## Initial countries
- United States: state programs and selected federal agency resources.
- Australia: ASIC/Moneysmart, plus separately verified ATO and state/territory paths.
- Canada: Bank of Canada federal bank-balance service plus separately verified provincial registries.
- United Kingdom: My Lost Account for personal bank/building-society/NS&I tracing, plus separately researched schemes for other asset types.

The source catalogue is `data/claimfinder/sources.json`. Entries are link-out only until their terms, privacy conditions, technical access, and current official status are reviewed.

## Non-negotiable safety rules
1. User-initiated searches only. No bulk harvesting, scraping, republishing, lead generation, or unsolicited contact using personal records.
2. Never ask for or store passwords, bank logins, government portal credentials, full payment-card details, or identity-document images.
3. Do not submit a claim, act as an agent, or represent the user to an authority.
4. No fees for searches or official claims. Monetization remains disabled pending country-by-country legal review and a verified lawful payment path from Egypt.
5. Do not treat name similarity as proof of ownership. Show the official source, match limitations, and next steps; the source authority decides entitlement.
6. Do not automate a source until its published terms explicitly permit the exact access pattern. A public webpage is not blanket permission to scrape or use its data commercially.
7. Do not persist personal search inputs or result records by default. If a later feature needs accounts/history, obtain explicit consent and complete a privacy/security review first.

## First implementation sequence
1. Keep Smart Tutor production unchanged; all ClaimFinder work stays on this branch.
2. Maintain a reviewed source registry with country, authority, asset classes, official URL, access type, restrictions, and review date.
3. Build a source directory and guided checklist before attempting any direct integration.
4. Add only user-driven integrations after terms and technical interfaces are verified.
5. Add tests that reject unapproved automation, bulk collection, and personal-data persistence.
6. Run repository checks and open a reviewable pull request. Do not merge or deploy without approval.

## Current technical findings
- Existing app is a Vercel Node.js ES module project with a single API handler and Neon-backed curriculum storage.
- The existing production app identifies itself as Smart Tutor. ClaimFinder must be isolated behind a separate route/prefix and separate UI entry until a deliberate product decision is made.
- No production environment variables, secrets, Neon schema, or Vercel settings are changed by this foundation work.

## Known source limitations
- US: there is no single federal government-wide unclaimed-assets database; state programs are distinct. MissingMoney covers participating states, not necessarily every state or federal asset.
- Australia: Moneysmart/ASIC is a public search for defined categories; superannuation and state-held categories have separate channels. The ASIC register terms limit use to searching/claiming and require privacy compliance.
- Canada: Bank of Canada search covers defined federal bank balances and selected other services; it is not a complete national registry. Some provincial registries are separate.
- UK: My Lost Account is an application-based tracing service for personal accounts, not a public bulk-search database; it excludes business and foreign accounts.

## Acceptance criteria for the first public version
- No credentials or identity documents requested.
- Every listed source has an official URL and an explicit coverage limitation.
- No automated scraping or bulk data storage.
- No result is described as confirmed ownership.
- All search and claim actions are clearly handed off to the official authority.
- Monetization and claim-agent functionality remain off.
