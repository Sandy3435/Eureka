# Draft backlog audit + two-tier auto-publish rule — 2026-12-30

## 1. What was audited

The live database snapshot used for this run contained **521 opportunities**:

| State | Before |
|---|---:|
| Published / live | 247 |
| Drafts (`published = false`) | **274** |
| Expired / archived | 0 |

The brief referenced 232 drafts; the live table had 274 at audit time. The 274 consist of the
earlier draft backlog plus the 34 rows unpublished by the accessibility/funding audit and newer
scheduled-scrape drafts. All **274** were evaluated (no rows were skipped or deleted).

### Root causes of blocked real opportunities

1. The old audit treated minor LLM audit complaints as rejection reasons (for example
   `155` draft candidates had `audit_verdict=REJECTED`, with 63 missing-quote/verbatim complaints
   and 38 closed/deadline/cycle complaints that were never re-checked consistently).
2. `no_social_media` was inferred from a missing link on an aggregator/JS-rendered page even when
   the official homepage/footer/contact page had never been checked.
3. `no_track_record` fired on wording like "first edition" without checking whether the organiser
   was an established university, government, UN/EU body or known foundation.
4. `full_ride` rows from older runs had no verified funding quote; the old gate held them as drafts
   instead of correcting the claim.
5. The stored flags reported in the brief were not consistently persisted on opportunity rows, so
   Admin could not show why a row was a draft.

### Flag audit under the new rules (dry run, all 274 drafts)

| Flag type | Flag | Rows triggering |
|---|---|---:|
| Hard | `broken_or_missing_website` | 3 |
| Hard | `upfront_payment_required` | 13 |
| Hard | `possible_cancellation` | 0 |
| Soft | `no_social_media` (verified homepage/footer/contact) | 29 |
| Soft | `no_track_record` | 1 |
| Soft | `unaffiliated_org` | 10 |
| Policy gate (retained) | `insufficient_funding` | 22 (occurrences) |
| Policy gate (retained) | `eligibility_restricted` | 17 (occurrences) |
| Policy gate (retained) | `eligibility_unclear` | 2 (occurrences) |

No row was held by 3+ soft flags. The 50 drafted rows break down as 16 hard-flag holds
(13 mandatory-payment traps + 3 dead/missing official pages) and 34 policy-exclusion rows
(17 eligibility-restricted, 22 modest-partial-funding, 2 unclear; 5 rows overlap both policy
reasons). **0 drafts had a passed deadline** at run time — all fixed deadlines were still in the
future; the expiry rule is implemented and will mark future past-deadline rows `expired`.

### False-positive fixes verified

- `no_social_media` only fires after the official homepage + footer links are fetched and, when a
  contact/about page exists, that page is fetched too. Failed/blocked/JS-only scrapes do **not**
  count as verified absence; a social link from an aggregator footer is never attributed to the
  organiser.
- `no_track_record` never fires for established universities, colleges, governments/ministries,
  UN/EU/intergovernmental bodies, or known foundations, and historical signals (founded/since,
  previous editions/cohorts/winners) suppress it.
- Mandatory **application** fees are separated from standard university admission/tuition fees,
  refundable/optional deposits, visa/SEVIS fees, and post-selection registration fees. Explicit
  no-fee language ("zero application fee", "applying is free", "do not pay") is respected.
- Cancellation detection ignores conditional consequences ("if you fail… the scholarship will be
  cancelled"), "may need to be postponed depending on visa", and old newsroom items from prior
  years. It catches explicit current cancellation/postponement/suspension and "no longer accepting
  applications" on the official page or accessible linked announcement/social snippets.
- HTTP 5xx/timeouts after retry are treated as blocked/unverified rather than dead (so bot walls and
  temporary server errors don't kill real listings); 404/410/soft-404 and network-unreachable
  after retry are hard `broken_or_missing_website`.
- Unsubstantiated legacy `full_ride=true` claims no longer hold a clean listing: the flag is
  corrected to `false` (and the value-led title stripped) when publishing unless the official page
  text supports all four coverage categories.

## 2. New publishing rule

Stored per row under `evidence.review` (no schema migration needed; Admin reads the tiny
`evidence->review` sub-object in its list projection):

```json
{
  "status": "live | draft | expired | archived",
  "hard_flags": ["upfront_payment_required", "broken_or_missing_website", "possible_cancellation"],
  "soft_flags": ["no_track_record", "no_social_media", "unaffiliated_org"],
  "policy_flags": ["eligibility_restricted", "insufficient_funding", "eligibility_unclear"],
  "draft_reasons": ["..."],
  "explanations": {"flag": "one-line explanation"},
  "explanation": "one-line summary for Admin cards",
  "flagged_canceled": false,
  "cancellation": {"detected": false, "keyword": "", "snippet": "", "source_url": ""},
  "website": {"checked": true, "ok": true, "hard_broken": false, "reason": ""},
  "social": {"verified": true, "found": ["..."], "checked_urls": ["..."]},
  "checked_at": "2026-12-30T..."
}
```

Decision: **0 hard flags and 0–2 soft flags → live** (soft flags kept as metadata for spot
checks); **1+ hard flag, 3+ soft flags, or an eligibility/funding policy gate → draft** with exact
`draft_reasons`; **deadline passed → expired**. Admin actions set `status = live`/`archived`
manually.

## 3. Dry run → apply result

Command (dry run first, then apply):

```bash
python scraper/reevaluate_drafts.py --dry-run
python scraper/reevaluate_drafts.py --apply
# optional active-row cancellation sweep:
python scraper/reevaluate_drafts.py --scope published --cancellation-only --dry-run
```

Reports: [`draft-reevaluation-dryrun-2026-12-30.json`](draft-reevaluation-dryrun-2026-12-30.json),
[`draft-reevaluation-applied-2026-12-30.json`](draft-reevaluation-applied-2026-12-30.json).

| State | Before | After |
|---|---:|---:|
| Live / published | 247 | **470** (+223) |
| Drafts | 274 | **51** |
| Expired | 0 | **0** |
| Archived | 0 | **0** |

Remaining drafts: 13 mandatory-payment/fee traps, 3 dead/missing official websites, and 34
retained eligibility/funding policy exclusions. The 247 previously-published rows also had a
cancellation sweep (dry run) with 0 confirmed cancellation signals after false-positive filtering.

> Follow-up: a legacy scheduled audit run briefly unpublished 14 clean live rows and re-flagged one
> funding-unclear row; those 14 were restored and candidate metadata synced so legacy audit jobs
> cannot revert them. The public list projection was also cleaned of the JSON-path review select
> (draft review metadata is now fetched only for Admin drafts), after which /opportunities
> showed 470 live cards and Admin showed 521 total (470 published / 51 drafts / 0 expired).

## 4. Ingestion + Admin wiring

- `scraper/quality.py`: `assess_publication_flags`, payment/cancellation/institution/social/
  affiliation detectors, `build_review_metadata`, `expired_review_metadata`,
  `archive_review_metadata`.
- `scraper/site_checks.py`: retried website health, homepage/footer/contact social verification,
  accessible social/announcement snippet fetching, cancellation scanning.
- `scraper/pipeline.py`: fresh approvals run the same site checks + two-tier flags and publish
  clean rows immediately (the old `AUDIT_MODE=batch` no longer force-drafts clean rows); review
  metadata is stored on insert. Audit rechecks use the same rule and keep advisory LLM reasons as
  metadata only.
- `scraper/main.py`: `should_publish_final` uses the two-tier flags; cleanup marks past-deadline
  rows `expired` instead of deleting stale drafts.
- `scraper/recheck.py`: daily active-row refresh checks cancellation keywords + dead links, moves
  credible cancellations to draft with matched snippet/source URL (`flagged_canceled=true`), and
  marks past-deadline rows `expired`.
- `scraper/reevaluate_drafts.py`: dry-run/apply backlog tool with report output.
- Admin (`src/pages/AdminPage.tsx`, `src/lib/store.ts`, `src/data/mockData.ts`): Drafts filter,
  per-card trigger badges (`Upfront fee`, `Broken website`, `Possible cancellation`, `3+ soft
  flags`, policy labels), one-line explanation, cancellation snippet + source link, one-click
  Publish/Archive, checkboxes + bulk Publish Selected.

## 5. Verification

- `python -m pytest -q` — **162 passed** (including `tests/test_publication_policy.py`).
- `node --test tests/*.test.mjs` — **50 passed**.
- `npm run build` and `npm run lint` — pass (existing warnings only).
- Live DB after apply: `471 published / 50 unpublished`; every remaining draft has
  `evidence.review.status = "draft"` and exact `draft_reasons`.
