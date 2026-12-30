# ClaimFinder — Reference projects and Egypt monetization feasibility

**Research date:** 2026-12-30  
**Scope:** architecture/product reuse and whether an Egypt-based owner can receive lawful affiliate commissions.  
**Status:** research only. No affiliate account has been opened, no offer has been joined, no payout has been received, and monetization remains disabled.

## Executive decision

1. Reuse product patterns from established unclaimed-property portals; do not copy their proprietary product code.
2. Do not port CKAN or add a standalone search engine yet. ClaimFinder is a small Node.js/Vercel + Neon/PostgreSQL application with a curated source directory. The existing stack is sufficient for the current 19-source catalogue.
3. Keep affiliate monetization disabled until an actual Egyptian publisher account is accepted by a network, its payout screen offers a method usable from Egypt, and a small payment is successfully received in the owner's own Egyptian bank account.
4. The strongest large-network candidate to test first is **CJ Affiliate + Payoneer**, but public materials confirm global Payoneer payouts, not a guaranteed acceptance decision for every Egyptian applicant. Treat it as **promising / pending account-level confirmation**, not confirmed.
5. **eBay Partner Network (EPN)** is not approved as a launch dependency. Its participating-site list does not include Egypt, but that list is not the same thing as a publisher-residency list. EPN itself says some countries are unsupported where it cannot reliably pay by wire or PayPal. Egypt-specific publisher eligibility and payout must be confirmed directly before investing time.
6. Awin is also **unconfirmed**: its tax-residency availability can restrict signup, and payment methods depend on the bank location and currency.
7. Newer networks that advertise Egypt payouts (for example NetAffil and AffiLayer) are leads for due diligence only. Their own marketing pages are not independent evidence of payment reliability; do not build the business model around them before a verified first payout.

## Product references: what to learn, not what to clone

| Reference | Useful product pattern | Limitation / lesson for ClaimFinder |
|---|---|---|
| MissingMoney / NAUPA | One search entry point over participating US state programmes; explain that official searching is free; direct users to official claim paths. | Coverage is participating jurisdictions, not a universal worldwide database. No evidence here that its proprietary platform code is open source. |
| Bank of Canada Unclaimed Properties Office | Official search flow, clear privacy/security boundaries, claim-status and authority-owned claim process. | It is an official national service for defined asset classes, not a general international registry. |
| FundsFinderNB | Simple name/company search, free public lookup, then hand-off to the government claim process. | Province-specific. Do not imply coverage outside New Brunswick. |
| USA.gov Unclaimed Money | Explain the fragmented landscape and route users by asset type and government authority. | A directory/guide rather than a single complete database. |

### Patterns to implement in ClaimFinder

- Start with **country → asset type → responsible authority**, not a single misleading universal search box.
- Display the authority, official URL, exact asset classes, jurisdiction, eligibility limits, last review date, and whether the user must search on the official site.
- Keep a clear hand-off: the user enters personal details only on the authority's official website.
- State that a possible match is not proof of ownership and that only the authority decides entitlement.
- Explain when no central register exists and link to the correct separate official channels.
- Keep the public source catalogue and append-only verification history; do not ingest personal records.

## Open-source reuse review

### 1. CKAN — useful concepts, not a suitable code import

Repository: https://github.com/ckan/ckan  
License: GNU AGPL-3.0-or-later (see https://github.com/ckan/ckan/blob/master/LICENSE.txt).  
CKAN is a mature open-data catalogue with metadata, APIs, dataset/resource records, and PostgreSQL/Solr infrastructure.

**Decision:** do not import CKAN into ClaimFinder. It is a Python application with a different deployment and operational model, and AGPL obligations need deliberate review. Borrow its metadata vocabulary and catalogue UX concepts only. ClaimFinder does not need a second application stack or Solr for 19 curated links.

### 2. Meilisearch — technically capable, premature for current scale

Repository: https://github.com/meilisearch/meilisearch  
License: mixed. Community Edition code is MIT (with OpenLDAP-licensed dependency considerations); Enterprise Edition is BUSL-1.1. See https://github.com/meilisearch/meilisearch/blob/main/LICENSE and https://github.com/meilisearch/meilisearch/blob/main/LICENSE-MIT.

**Decision:** do not add it now. It would introduce another service to host, secure, monitor, and pay for if the free tier changes. Reconsider only if source discovery/search becomes large enough to justify a separate index. Do not assume every file in the repository is MIT.

### 3. Typesense — not selected

Repository: https://github.com/typesense/typesense  
License shown by GitHub: GPL-3.0.  
It is a fast typo-tolerant search engine, but it adds an independent server and a GPL compliance review. It is unnecessary for the present catalogue.

### 4. Existing PostgreSQL/Neon — selected for now

ClaimFinder already uses Neon/PostgreSQL. Keep source metadata, jurisdiction filters, source-review status, and audit events there. Use PostgreSQL's built-in text-search capabilities and indexed normalized fields before adding a new search service. This keeps the deployment cloud-native and avoids another vendor, secret, and operational dependency.

### No reusable unclaimed-property application code confirmed

The reference services above are useful operating/product models, but this review did not establish that their production application code is open source. Do not scrape, copy, reverse-engineer, or reuse their proprietary code or data. The safe reuse is the public UX pattern and the independently verified official source links.

## Egypt: commission eligibility and payout assessment

### Payoneer payout rail

Payoneer publicly describes withdrawals to local bank accounts in 190+ countries/territories and publishes a success story for a business in Egypt. This is strong evidence that Payoneer operates with Egyptian businesses, but it does **not** guarantee that every individual account, currency, or affiliate-network integration will be approved. The account's own withdrawal screen, current KYC review, bank acceptance, and fees remain decisive.

Official references:
- Payoneer local bank withdrawal overview: https://www.payoneer.com/withdraw-funds/
- Payoneer receiving accounts: https://www.payoneer.com/receiving-accounts/
- Payoneer Egypt customer example: https://www.payoneer.com/ar/success-stories/

### Affiliate networks

| Network | What official/public evidence confirms | Egypt decision |
|---|---|---|
| CJ Affiliate | Free publisher signup; global advertiser marketplace; payments in 150+ currencies through direct deposit or Payoneer. | **First candidate to test, not yet confirmed.** Public pages do not guarantee Egyptian publisher approval or the exact Egypt payout route. Confirm country acceptance and Payoneer/bank payout inside the account before joining offers. |
| eBay Partner Network | Its agreement lists participating eBay sites in selected markets; its help centre says some countries cannot be supported because reliable wire/PayPal commission payments are unavailable. | **Do not depend on it yet.** Egypt publisher eligibility is not proven by the participating-site list. Obtain explicit confirmation from EPN support or the live signup flow. |
| Awin | International payments can use Payoneer; Awin says tax-residency lists may exclude regions and payment options vary by bank location/currency. | **Unconfirmed.** Check that Egypt is accepted as tax residence during signup and that Payoneer/international wire appears for the actual account. |
| NetAffil | Its own Egypt page advertises local bank transfer and Payoneer. Its publisher page says it is onboarding initial campaigns. | **Experimental only.** Verify legal entity, advertiser quality, terms, conversion attribution, and a real withdrawal before relying on it. |
| AffiLayer | Its own Egypt page advertises USDT TRC20 or bank transfer and says applications are manually reviewed. | **Experimental only.** Verify the operator, terms, payout proof, bank/crypto compliance, and actual offer availability. Do not assume the marketing page guarantees payment. |

Relevant sources:
- CJ publisher/payment information: https://www.cj.com/publisher
- CJ free publisher signup/support: https://www.cj.com/support
- EPN country availability explanation: https://partnerhelp.ebay.com/helpcenter/s/article/countries-available-as-a-program-in-EPN
- EPN network agreement: https://partnernetwork.ebay.com/page/network-agreement
- Awin signup and tax-residency caveat: https://success.awin.com/articles/en_US/Knowledge/How-to-Solve-Sign-Up-Issues
- Awin international payments / Payoneer: https://success.awin.com/s/article/what-are-the-available-payment-methods?language=en_US
- NetAffil Egypt claim (self-published): https://netaffil.com/payouts/egypt
- AffiLayer Egypt claim (self-published): https://affilayer.com/geo/eg

### Required proof before enabling commissions

All checks below must pass; a website saying "worldwide" is not enough:

1. Signup explicitly accepts Egypt as the publisher's real country and tax residence. Do not use a false address or another person's account.
2. The network approves the actual ClaimFinder website and business model.
3. At least one advertiser's programme accepts the target visitor countries and permits ClaimFinder's exact traffic/content method.
4. The payment dashboard explicitly offers Payoneer or a bank-transfer method available to the Egyptian account.
5. KYC is completed using the owner's real identity and matching bank details.
6. A payable commission reaches the Egyptian bank account; record gross commission, network fees, Payoneer fees, FX conversion, intermediary bank charges, and net EGP received.
7. Obtain tax/accounting advice on the appropriate Egyptian treatment before material revenue begins.

## ClaimFinder-specific monetization guardrails

- Never charge people to search or to submit an official claim.
- Never sell personal search data, identity information, or leads to claim-recovery companies.
- Never promise recovery, ownership, or a guaranteed match.
- Avoid referral partners that charge consumers a percentage of recovered assets or request identity documents through ClaimFinder.
- If an affiliate model is later approved, use only clearly disclosed, relevant, non-claim-service referrals; keep official search and claim links prominent and independent of commission.
- Do not activate tracking pixels/cookies or share personal search inputs with affiliate networks without a separate privacy/legal review and consent where required.

## Implementation sequence

1. Keep monetization off.
2. Test CJ publisher signup from Egypt using the real country and the real ClaimFinder URL; do not fabricate any application information.
3. Inspect the payout methods shown after approval/onboarding. If Payoneer is offered, complete KYC and confirm withdrawal to the owner's Egyptian bank.
4. In parallel, ask CJ support to confirm Egypt publisher residency and Payoneer payouts in writing; ask EPN/Awin only if CJ fails.
5. Test one small, permitted commission and reconcile the net amount received.
6. Only after all proof is recorded, prepare a separate monetization proposal for review. Do not add affiliate links automatically.

**Current status:** payment infrastructure looks plausible for Egypt via Payoneer, but no affiliate network's end-to-end Egyptian commission receipt has been proven yet. Therefore ClaimFinder remains non-monetized.
