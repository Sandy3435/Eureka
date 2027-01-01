# Eureka quality, accessibility and performance upgrade — 2026-12-30

This review covers the scraper/data pipeline, vetting rules, existing catalogue, opportunity detail
pages and the user-facing/admin performance bottlenecks. It records what was found, what changed,
how it was tested, and the guardrails that must not be repeated.

## 1. What was wrong (evidence)

### 1.1 Opportunity acceptance was too loose

- The deterministic quality layer checked deadlines, verbatim evidence, ambiguous cycles, series
  dedup and `full_ride` claims, but had **no gate for institution-restricted opportunities** and
  **no gate for Scholarships with inadequate partial funding**. The vetting prompt focused on
  cycle/pay-to-play/footprint and let through:
  - university-only competitions/scholarships/fellowships (e.g. restricted to currently enrolled
    students at one institution, internal university calls);
  - small partial scholarships: 10% tuition fee reductions, £5,000–£8,000 tuition waivers/discounts,
    fixed token amounts toward expensive degrees;
  - senior/staff-only research roles and non-target job adverts (e.g. senior researchers >15 years
    post-PhD, staff/faculty-only roles).
- Eligibility extraction was shallow: a few countries/levels/gender/age fields plus free-text
  notes; no structured institutional restrictions, international acceptance, experience
  requirements or accessibility decision.
- Existing DB had 281 published / 222 draft rows. A local-only audit immediately flagged 23+ clear
  violations (partial Scholarships and senior/staff-only rows); full official-page + AI audit
  added institution-restricted/partial cases and corrected heuristic false positives.

### 1.2 Opportunity detail information was shallow

- Only **8 of 281 published rows** had `about`, `benefits`, `key_dates` or `notes` populated;
  `contact_email` was 0. The frontend fell back to a 70-word trimmed `summary`/award clauses.
- `enrichment.py` capped About at 70 words, benefits/activities at 6 short items, notes at 5.
- The scraper fetched only the candidate page. It did not follow official FAQ/programme pages or
  the official application form; contact emails on forms and FAQ clarifications were missed.
- `activities` covered only post-selection activities, not application requirements.
- `key_dates` started from the deadline only; extra official dates were rarely extracted and
  approximate/tentative dates had no marker.
- Notes were limited to "hidden caveats"; no contact email sentence, form instructions, funding
  conditions or FAQ clarification.
- Fragment filters were missing, so truncated/heading fragments such as "Note: upcoming info"
  could be displayed.

### 1.3 The platform was slow

Measured live against Supabase (before changes):

| Operation | Old behaviour | Measured |
|---|---|---|
| Any catalogue/directory page | `select('*')` on **all** opportunities (503 rows incl. drafts, evidence JSON, instructions, images) + synchronous localStorage write on every navigation | **~3.2 MB**, **~4.7 s** per load |
| Public/App opportunity detail | Loaded the whole table to find one row | ~3.2 MB before render |
| Admin dashboard | All tables fetched eagerly; `reload()` after every edit re-fetched everything and force-rehydrated 12 platform tables | slow after every action |
| Auth boot | `getCurrentUser()` + `getProfile()` = two profile reads; auth events fired duplicate refreshes | extra latency |
| Platform hydration | 12 parallel `select('*')` tables on every auth event | heavy on every navigation |
| Homepage marketing marquee | Downloaded entire catalogue just for 20 cards | ~3.2 MB |

Other contributing factors: no query cache/in-flight dedupe, detail pages blocked on the entire
catalogue before rendering, no pagination in the signed-in list, and all opportunity rows rendered
at once.

## 2. What changed

### 2.1 Acceptance rules (`scraper/quality.py`, `scraper/main.py`, prompts/skill)

- `quality.screen_eligibility(opp, page_text, sources)` extracts eligible nationalities/countries,
  geographic restrictions, institutional restrictions, education requirements, age limits,
  professional/research experience, membership requirements, international acceptance and other
  limitations. Decisions: `suitable`, `restricted_acceptable`, `excluded`, `unclear`.
  - Excludes opportunities exclusively open to enrolled students/staff/faculty/alumni/members of
    one named institution/organisation or internal university-only competitions.
  - Keeps university-hosted opportunities that accept external applicants (multi-university/
    multi-country) and generic "any accredited university" enrolment conditions.
  - Excludes staff/faculty/postdoc-only roles and senior-only roles outside the target audience.
- `quality.assess_funding(opp, page_text, sources)` classifies `full`, `full_tuition`, `most`,
  `partial`, `none`, `unclear` using coverage of tuition/accommodation/travel/living plus explicit
  partial signals and percentages. For `Scholarship` only:
  - **Excludes** modest partial awards (small discounts/percent waivers, fixed token amounts
    toward expensive degrees, stipend-only) and unfunded scholarships.
  - **Keeps** full-ride, full-tuition (even if flights are self-funded), full tuition with extra
    benefits, and most-major-expense scholarships; also keeps offers advertising "50% or 100%"
    because a full award exists.
  - Does not exclude non-Scholarship categories (fellowships, internships, grants, conferences,
    competitions, exchanges, awards, workshops, volunteer).
- `audit_opportunity` attaches `evidence.eligibility_screen` and `evidence.funding_assessment`,
  adds structured eligibility fields, returns rejection stages `INELIGIBLE_RESTRICTED` /
  `INSUFFICIENT_FUNDING`, and forces `unclear` eligibility or scholarship funding to draft
  (`needs_review`, `auto_publish_ok = false`).
- `should_auto_publish` / `should_publish_final` enforce the stored/derived screening decisions so
  no excluded or unclear row can auto-publish. `recheck.py` inherits the same gate.
- Pydantic schema and `sanitize_eligibility` preserve the new fields:
  `institutionalRestrictions`, `internationalAccepted`, `experienceRequirements`,
  `otherLimitations`, `accessibility`, `funding_level`, `student_costs`.
- `scraper/ai_vetter.py` compact prompt, audit prompt and
  `.opencode/skills/scholarship-vetter/SKILL.md` updated with rejection kinds, eligibility
  screening, funding levels, detail standards, complete-sentence rules and guardrails.
- **Backfill validation lesson (applied after first pass):** an early AI classification pass
  over-flagged university scholarships/programmes that merely require applying for admission/holding
  an offer (e.g. Oxford Pershing Square, AfOx, Skoll, KTH, Maastricht, HKBU, ANU, AU Emerging,
  LKAB, Boustany) as "institution-restricted", and mislabelled some full PhD studentships with
  international caps or "partial or full" offers as partial. `screen_eligibility` now validates
  every institution candidate against an explicit exclusive/current-student/internal/partner-only
  sentence in the official/eligibility text before excluding; admission/offer requirements and
  sub-benefit restrictions do not count. `assess_funding` ignores non-funding percentages (caps,
  quotas, grade averages), treats full PhD studentships and explicit full-tuition coverage as
  eligible, keeps a full option in "partial or full"/"up to 100%"/"50% or 100%" offers, and only
  downgrades to partial on specific partial-tuition signals (percent discounts, fixed fee-waiver
  amounts, "partial tuition", limited-part coverage). The 20 over-unpublished rows from the first
  backfill pass were restored (`published=true`) with corrected screening evidence; the remaining
  34 unpublished violations are genuine partial scholarships or institution/current-student-only
  opportunities (plus two high-cost pre-college programmes held as drafts).

### 2.2 Deep official-source extraction (`scraper/deep_extract.py`, `scraper/pipeline.py`)

- After the official application link is confirmed, `collect_official_context` selects up to
  `DEEP_EXTRACT_PAGES` (default 4) relevant official sub-pages linked from the opportunity —
  priority: FAQ/questions, eligibility/who-can-apply, how-to-apply/application, dates/deadlines,
  benefits/funding, programme/about, rules/documents — plus the official application link. Social
  networks, aggregator/listings, news/blog pages, assets and unrelated hosts are excluded.
- Fetches via the existing SSRF-safe async fetcher with a Playwright fallback for thin/JS-rendered
  pages, merges the text with `=== OFFICIAL SOURCE ===` markers, deduplicates identical pages,
  extracts official emails from `mailto:`, form values and page text, and records provenance in
  `evidence.sources`.
- `DETAIL_SYSTEM_PROMPT` / `extract_with_ai` runs a focused extraction over the consolidated
  official text (never invents facts): informative About (90–160 words), detailed benefit
  sentences (up to 8), activities covering `Application:` requirements and `After selection:`
  activities (up to 8, falling back to application requirements), all verified key dates
  chronologically with `approximate`, supplementary notes with contact/FAQ/funding conditions (up
  to 8), detailed eligibility notes, institutional restrictions, international acceptance,
  experience requirements, funding level and expected student costs. Output is sanitized by
  `enrichment.py`; failures are non-fatal and keep the candidate page as source of truth.
- The pipeline re-verifies evidence and re-runs eligibility/funding screening against the combined
  official text before insert; exclusions found only from official pages are rejected there.

### 2.3 Complete-sentence detail cleaning (`scraper/enrichment.py`)

- About limit raised to 160 words; benefit/activity/note caps 8 each; key dates 12; item length 360.
- `is_incomplete_fragment` / `_complete_sentence` drop heading/truncated fragments, trailing
  ellipses/colons, dangling conjunctions/prepositions and broken 1–3 word phrase fragments;
  lists are deduplicated (punctuation-insensitive); shortened/truncated sentences repaired.
- Key dates preserve `approximate: true` (from explicit flag, confirmed:false or approximate date
  words like approx/tentative/expected/mid/early/late/TBC/TBA) and sort approximate month/year
  dates chronologically for ordering while keeping the human date text.
- Official contact email is added to Notes as a complete sentence when not already present.
- Existing tests updated and new `tests/test_accessibility.py` covers eligibility, funding,
  fragments, detailed benefits, approximate dates, contact note, deep page selection, provenance,
  email extraction and AI detail cleaning.

### 2.4 Existing catalogue audit & reprocess (`scraper/backfill_quality.py`)

- Modes: `--dry-run` preview; `--apply`; `--published-only`; `--ids`; `--local-only`;
  `--details`/`--force-details`; `--audit-only`; `--concurrency`; `--max-pages`.
- Fetches the official application/programme page + linked FAQ/eligibility/apply pages
  concurrently, audits with `screen_eligibility`/`assess_funding`, and when AI is enabled runs the
  deep extraction **before** any unpublish decision so heuristic false positives are corrected by
  the full official text. Writes detail columns + `evidence` screening/assessments/sources.
- Never deletes rows: violating published rows are set `published=false`; saved opportunities,
  sprints, analytics and foreign keys remain intact and can be restored from Admin.
- Production run performed on 2026-12-30 (published rows): see §4 results.

### 2.5 Frontend performance and detail presentation

- `src/lib/store.ts`: shared in-memory cache with TTL (published 60s, admin 30s, detail 60s) +
  in-flight dedupe + mutation invalidation; explicit **35-column light list projection** (no
  evidence JSON, instructions, required documents or detail bodies) for catalogues; published
  filter at DB level; `getOpportunityById(id)` single full-row query with per-id cache and instant
  peek for back/forward; `getCataloguePreview(20)` with `.limit(20)` for the homepage marquee;
  deferred, trimmed localStorage offline snapshot (non-blocking, strips evidence/base64 images).
- Detail pages (`PublicOpportunityDetailPage`, `OpportunityDetailPage`): render from cached row or
  single-row fetch immediately; similar-opportunity pool and info sessions stream independently;
  only full detail row carries evidence/instructions.
- Admin: `getAllOpportunitiesForAdmin()` projected + cached; `reload()` invalidates/refetches only
  changed resource; opening Edit, toggling publish or toggling featured loads the full row via
  `getOpportunityById` first so projected fields never overwrite evidence/instructions/documents.
- Auth/platform: `AuthContext` coalesces concurrent refreshes, ignores `TOKEN_REFRESHED`, skips
  duplicate `INITIAL_SESSION`/`SIGNED_IN`, `getCurrentUserWithProfile()` combines user+profile in
  one profile read; `listUsers()` projection + 30s cache; `hydratePlatformStore` TTL/throttle
  limited with explicit columns for hydration tables.
- Opportunities page renders 40 results at a time with Show more.
- Detail UI (`OpportunityDetailView.tsx`, `opportunityDetail.ts`): About 160-word full-width text
  with responsive "At a glance" aside (fills the card without artificial stretching); benefits and
  activities up to 8 detailed items and `h-full` balanced cards; activity prefixes styled;
  approximate key dates labelled "Approx."; notes up to 8 with fragment filtering and display
  contact email note; eligibility bullets include new structured fields.
- `supabase/migrations/20261230020000_performance_and_accessibility.sql`: additive partial indexes
  for published/created, published/deadline, featured/deadline, category, admin order, recheck,
  saved_opportunities(user_id), analytics_events(created_at). **Apply in Supabase SQL editor** —
  the REST service key used locally cannot run DDL.

## 3. Verification

### 3.1 Automated tests

```bash
python -m pytest -q                  # 153 passed (was 125)
node --test tests/*.test.mjs         # 50 passed
npm run build                        # passes (existing >500 kB chunk warning only)
npm run lint                         # passes (warnings only)
```

Browser smoke test (Playwright against local Vite dev server): `/opportunities` loaded with 33
opportunity links on the first page; opening a detail page rendered all six sections (About this
opportunity / What you get / What you'll do / Key dates / Who can apply? / Notes) with zero console
or page errors; the public landing page loaded cleanly.

`tests/test_accessibility.py` verifies the requested eligibility/funding matrix:

- competition restricted to students at one university → excluded;
- externally accessible university-hosted competition → included;
- scholarship restricted to currently enrolled students of one institution → excluded;
- full tuition scholarship (flights not covered) → eligible;
- small partial scholarship leaving most costs → excluded;
- fellowships/internships/grants/conferences/competitions not excluded by the scholarship funding
  gate.

Information-quality tests verify informative About limits, detailed benefit sentences, removal of
incomplete fragments, approximate key dates and ordering, contact-email note, deep official-page
selection/provenance/email extraction and detail sanitization.

### 3.2 Performance measurements

Measured against the live Supabase project from the same machine/network. Better than raw local
timings (network-dependent), the structural changes are:

- old list query: `select=*`, all 503 rows, ~3.2 MB payload;
- new public list: published-only, light projection (35 columns, excludes evidence/instructions/
  detail bodies), cached 60s with in-flight dedupe;
- new detail page: single-row `select=*` by id, **~7.9 KB** payload, measured **~0.30 s** vs
  downloading the entire table; repeat navigation within TTL is instant from memory cache;
- homepage marketing marquee: `.limit(20)` query instead of full table;
- admin list: projected cached query; editing/toggling fetches only one full row;
- auth boot: 1 profile read instead of 2, duplicate auth events coalesced.

See §4 for the measured before/after table from this run.

## 4. Production catalogue results (2026-12-30 run)

The live DB started at 503 rows (281 published / 222 drafts); scheduled scraper runs added new
draft rows during the day. The backfill pass audited the 251 originally-published rows not already
audited in the interrupted first pass, fetched official/application/FAQ pages for all of them, and
reprocessed shallow records through the deep extraction pass. Final DB state after review/restore:

| State | Count |
|---|---|
| Total rows (never deleted) | 521 |
| Published after audit | **247** |
| Unpublished by audit as genuine violations | **34** |
| Drafts | 274 (222 original + 34 audited violations + 18 new scraped drafts) |

- **Published detail coverage:** **245/247** published rows now have an informative `about`
  (244 benefits, 244 activities, 234 key dates, 239 notes), up from 8/281 before; restored rows
  kept their newly extracted detail. The few remaining empty fields are pages whose official fetch
  was blocked or AI providers were unavailable; they retain existing summary content and can be
  retried safely with `backfill_quality.py --apply --published-only --details`.
- **Violations unpublished (34):** modest partial Scholarships (percent/fixed fee discounts,
  small annual awards, partial accommodation subsidy) and genuinely institution/current-student-only
  opportunities (e.g. University of Leeds internal Turing programme, UNC Kenan-Flagler internship,
  McGill-only competition, GVSU conference fund, UChicago summer research, TAU partner-institution
  programme) plus senior-only Royal Society Africa Prize and two high-cost Harvard pre-college
  programmes held as drafts.
- **Restored after classification review (20):** university scholarships/programmes that require
  admission/offer (not current enrolment) and full-tuition/full-ride awards (see §2.1/§2.5 note):
  KU Leuven, LKAB/Luleå, Boustany/Cambridge MBA, ARUA Early Career, ANU Fenner PhD, ACCE+ PhD
  studentship, Halmstad, Western National Scholarship, Maastricht NL-High Potential, HKBU, UM
  Brightlands, KTH, Oxford-Pershing Square, Mastercard Foundation AfOx, AU Emerging Global Leader,
  Skoll, Max Planck CS internships, Research Ireland Empower, Rotary/IHE Delft and VinUniversity
  VinREF.
- **Screening evidence:** every audited row stores `evidence.eligibility_screen` and
  `evidence.funding_assessment` (decision, reason, extracted restrictions/coverage) plus
  `evidence.sources` for provenance; unclear rows are flagged for admin review. Machine-readable
  summary: `docs/backfill-quality-2026-12-30.json`.
- **Preservation:** no rows were deleted; saved opportunities, sprints, analytics and foreign keys
  remain intact. Unpublished rows can be restored from Admin if reviewed.

### Performance before/after

Reproducible script: `python scripts/measure_performance.py` (uses live Supabase, anon RLS path).
Clean live measurements after the audit (no backfill/scraper job saturating the connection):

| Query | Before (old app) | After (new app) |
|---|---|---|
| Directory load | `select=*` all rows incl. drafts/evidence/detail: **5,009 KB**, **2.25 s** (503-row snapshot earlier: 3,220 KB, ~4.7 s) | 247 published light-projection rows: **817 KB**, **1.56 s**, cached 60 s (repeat = 0 network) |
| Homepage marquee preview | whole table loaded for 20 cards | `.limit(20)` light preview: **67 KB**, **0.59 s** |
| Single opportunity detail | whole table loaded, then find one row | one full row by id: **11 KB**, **0.35 s** |
| Repeat navigation | full download every time | instant from memory cache within TTL |
| Admin edit/toggle | refetch all tables + 12-table hydration | cached projected list + one full row before edit/toggle |
| Auth boot | 2 profile reads + duplicate refresh events | 1 profile read, coalesced refresh |

The remaining per-request latency is network/project dependent; the structural win is that detail
pages no longer download the catalogue, homepage/catalogue lists are projected, cached and deduped,
repeat navigations make zero network requests within TTL, and admin/auth no longer duplicate work.
The light projection excludes evidence/instructions/detail bodies; full detail loads by id.

## 5. Known remaining weaknesses / next steps

1. **Apply migration `20261230020000_performance_and_accessibility.sql`** in Supabase SQL editor;
   REST service keys cannot execute DDL. It is additive and safe.
2. Public `/opportunities` still performs client-side filtering/pagination over the published
   catalogue (now light, cached, ~750 KB for 281 rows incl. eligibility JSON). If the catalogue
   grows beyond a few hundred rows, move search/filter/page to a Supabase RPC/view or a server
   endpoint and fetch 20 rows/page.
3. AI extraction depends on Gemini/Groq free-tier availability; rows whose official pages block
   fetching keep their existing/candidate-page data and should be spot-checked in Admin.
4. Some funded rows may remain `unclear` until an admin confirms the official funding text; they
   are drafts/flagged rather than silently published.
5. Scraper/backfill jobs still run on GitHub Actions/offline scripts; keep them out of user-facing
   request paths and do not run bulk backfill during peak usage.
6. Image/media on some rows remains `logo_card` fallback (see `docs/MEDIA_PIPELINE.md`); unrelated
   to this quality/performance pass.

## 6. Guardrails — do not repeat these mistakes

- Never auto-publish institution-restricted opportunities or modest partial Scholarships; never
  apply the scholarship funding gate to grants/fellowships/internships/conferences/competitions.
- Never auto-publish unclear eligibility as broadly accessible; keep it as draft with the missing
  criteria recorded.
- Never judge eligibility/funding from title/short description alone; inspect official eligibility,
  FAQ, programme pages and application forms, consolidate with provenance, and never invent facts.
- Never rely on a single listing page for detail content; use the deep official-source pass.
- Never display broken fragments ("Note: upcoming info", headings, ellipses, dangling words) or
  short benefit labels; write complete explanatory sentences.
- Never use `select('*')` for catalogue/list queries; use the light projection, cache, single-row
  detail fetch and server-side published filter. Do not overwrite full records from projected admin
  rows — load the full row before edits/toggles.
- Never bulk-delete violating rows; unpublish (`published=false`) with reasons in evidence so saved
  items/sprints keep working. Run AI classification before unpublish when AI is enabled.
- Keep limits/schema/prompts/skill/frontend/docs in sync: About 90–160 words, 8-item caps,
  activities `Application:`/`After selection:` prefixes, approximate key dates, notes contact
  sentence, 35-column list projection.
- Update this document, `docs/DECISIONS.md`, `docs/HANDOVER.md` and
  `.opencode/skills/scholarship-vetter/SKILL.md` in the same change as future pipeline/detail/UI
  rule changes.

## 7. Follow-up after the parallel draft-review run (2026-12-30 evening)

A separate draft-reevaluation job republished 224 drafts (471 live / 50 drafts) after the first
backfill. Those newly live rows had not received the deep detail extraction, and an early version
of the institution validation over-matched page boilerplate/footer sentences (website language
links, SharePoint "staff only", "currently enrolled students must..." conditions) and
non-exclusion admission wording. Fixes applied:

- Institution candidates are extracted only from eligibility-focused text and eligibility-like
  page sentences (footer/website/SharePoint noise filtered); bare "current/enrolled students"
  conditions require a genuinely restrictive marker; admission/offer requirements never count.
  Not-student-only checks use the same filtered sentences (postdoctoral and early-career
  fellowships remain eligible).
- A second backfill pass processed the 224 newly-live rows plus all shallow live records.
- A later automated republish re-enabled 33 policy-excluded rows; they were unpublished again
  with `evidence.review` marked draft + policy reasons. Final live state after this pass:
  **458 published, 63 drafts, 0 published rows carrying an excluded eligibility/funding screen**;
  detail coverage **408/458 About, 406 Benefits, 407 Activities, 388 Key Dates, 405 Notes**
  (89% About). 104 live rows remain shallow because free-tier AI providers returned 429/503 during
  the pass; re-run `python scraper/backfill_quality.py --apply --published-only --details`
  to finish them. Tests: **163 Python + 50 Node passing**.
