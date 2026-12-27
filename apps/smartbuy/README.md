# SmartBuy AI — isolated affiliate-first workspace

This directory is a separate application boundary. It does not import Smart Tutor modules, share its database, or reuse its secrets.

## Product rules carried into this scaffold

- Affiliate-first revenue; commerce intelligence is a later capability.
- Initial market: United States. Initial product category: laptops.
- A lead is qualified only when all gates pass: intent score >= 60, explicit purchase intent, budget present, product identified, permitted contact channel, and not expired.
- Score weights: buying clarity 30, product/specification clarity 20, budget 20, timing 15, permitted contact channel 15.
- No affiliate link in the first reply. Disclose affiliate relationships next to every affiliate link.
- No external publishing without explicit human approval. Maximum five external publishing decisions per day.
- If the operator is absent for seven days, collection and analysis may continue, but publishing remains off and approval items must not accumulate.
- Never sell buyer data, make unsupported personal-experience claims, or automate against a platform without documented permission.

## Runtime boundary

The first adapter is a Cloudflare Worker with D1. The Worker only accepts direct intake and stores a minimized qualification record as `pending_review`; it does not publish, message prospects, create affiliate links, or call social platforms. Platform connectors, affiliate-network payout checks, and AI agents are deliberately not enabled until their permission, payout, and safety checks are implemented.

## Local validation

The Worker is dependency-free JavaScript. Configure a real D1 database ID in `wrangler.toml`, apply `db/schema.sql`, and set `SMARTBUY_ENV=development` only for local testing. Do not deploy this scaffold as production before adding authentication, rate limiting, retention controls, and operator approval workflows.

## Deferred gates before revenue operations

1. Verify affiliate-network eligibility for an Egyptian resident and verify withdrawal/payment route net of fees.
2. Record a permission registry entry for every discovery, analytics, publishing, and tracking integration.
3. Implement durable approval decisions, daily publish caps, seven-day operator inactivity pause, audit trail, and idempotency.
4. Add evidence-backed product validation and attribution; do not treat a trend signal as proof of purchase intent.
5. Add provider adapters only after official API terms and commercial-use permission are reviewed.
