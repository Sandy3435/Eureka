# Glow Up Channel (UP) teardown — 2026-12-26

**Scope.** What follows is based on UP's public pages (`/`, `/opportunities`, detail pages, `/work-with-us`, `/about`, `/jobs`, `/events`, `/resources`, `/playlists`, `/search`, `/signup`), its public `sitemap.xml` and `robots.txt`, and the JavaScript chunks served to every visitor on 2026-12-26. No private source code, admin endpoints or user data were accessed. "Engineering behind it" is inferred from observable product behaviour and constants in the public client bundle; treat it as a strong reconstruction, not an internal architecture doc.

---

## 1. Scale snapshot (public evidence)

| Signal | Observed value |
|---|---|
| Active members claimed on homepage | 10,000+ (22,000+ wider community) |
| Opportunities shared to date claimed | 7,500+ |
| Indexable URLs in `sitemap.xml` | **1,278**: 516 jobs, 397 opportunities, 182 playlists, 131 events, 46 resources, plus static pages |
| `lastmod` range in sitemap | 2026-09-01 → 2026-12-25 |
| Publishing pattern | Strongly **batch-driven**: 433 URLs last modified on 2026-12-18, 268 on 2026-12-05, 172 on 2026-12-17, 88 on 2026-12-21, 67 on 2026-12-19 |
| Stack visible from the client | Next.js (App Router/RSC), custom REST API on Google Cloud Run (`up-backend-…europe-west1.run.app`), JWT access/refresh sessions, Cloudinary media, push notifications, installable PWA/manifest, multi-language UI |
| Content mix | Opportunities, jobs, events, resources — all in one feed and one save/playlist system |

**Takeaway:** UP is not a scraper that trickles rows into a database. It is a multi-vertical content hub with batch ingestion/curation, a unified recommendation feed, and institutional distribution. The 7,500 "shared" figure includes years of jobs, events and resources, not just scholarships.

---

## 2. Product architecture

### 2.1 Four content verticals, one identity

UP exposes four primary objects: **opportunities** (scholarships, fellowships, grants, accelerators, training), **jobs** (internships, graduate roles, remote roles), **events** (conferences, workshops, meetups, webinars), and **resources** (courses, guides, tools). Each has its own listing page and detail page, but they share:

- one account and profile;
- one save/bookmark system;
- one feed (`For you`) that mixes all four;
- one engagement/analytics model.

This gives UP many more reasons to be visited than a scholarship-only site: a student can find a fully funded master's, a remote internship, a Lagos meetup and a free course in the same session.

### 2.2 Playlists instead of plain bookmarks

Saving an item adds it to a **playlist**. Playlists can be private, shared with collaborators, or published to the community. They can mix opportunities, jobs, events and resources. The client exposes endpoints for `my`, `shared`, `public`, `invited`, and `saved` playlists.

Why this matters:

- A plain bookmark is a dead end. A playlist is a plan ("Scholarship Season: 4 deadlines this month").
- Public/collaborative playlists create user-generated collections and shareable SEO pages — 182 playlist URLs are already in the sitemap.
- The **UP Creators Program** pays creators whose public playlists draw viewers. That turns curation into a growth loop.

### 2.3 Other retention surfaces

- **Gifts**: free resources pushed by the UP team to every member (same gifts for everyone), with a "new gift waiting" nudge.
- **Locked In sessions**: focus/accountability sessions referenced in signup.
- **Deadline alerts**: push notifications plus WhatsApp capture during onboarding; settings allow one alert per day at most, leading with the best opportunity closing soon in the user's country.
- **Location-aware onboarding**: the browser asks for location to show jobs/events/scholarships in the user's country and city first and "hide ones you can't apply for". Only approximate area is saved and it can be turned off.
- **Micro-commitment onboarding**: instead of one long form, UP asks small questions with a visible payoff, e.g. education level ("Hides what you can't apply for"), one skill ("Job matches by skill"), one goal ("Picks that match your goal"), WhatsApp number ("Reminders where you actually look"), and "how did you find UP?".

---

## 3. Content model (inferred from rendered payloads)

UP's item schema is much richer than Eureka's current `opportunities` row. From detail-page RSC payloads:

```jsonc
{
  "_id": "…",
  "title": "Xiamen University Scholarship 2027 (International Students)",
  "description": "…Who can apply… What you get… How to apply…",
  "url": "http://application.xmu.edu.cn/",
  "category": "scholarship",
  "type": "scholarship",
  "provider": "Xiamen University",
  "location": {
    "country": "China", "countryCode": "CN", "province": null, "city": null,
    "isRemote": false, "remoteCountries": [], "coordinates": {"lat": 35.86, "lng": 104.2},
    "precision": "country", "places": []
  },
  "requirements": {
    "educationLevel": "Bachelor's degree", "careerStage": null, "skills": [],
    "experience": null, "ageRange": null, "citizenship": null,
    "Eligible_participants": null, "other": "…verbatim eligibility…"
  },
  "pricing": {
    "isPaid": true, "amount": null, "currency": "USD", "amountUsd": null,
    "fxRate": null, "fxAsOf": null, "period": null,
    "benefits": ["First class: tuition plus a stipend…"]
  },
  "dates": {"applicationDeadline": "2027-04-30T15:59:00.000Z", "startDate": null},
  "status": "active", "isValid": true, "isExpired": false,
  "engagement": {"viewCount": 1, "shareCount": 0, "clickCount": 0}
}
```

Key design choices:

1. **Normalized location** includes coordinates, precision level, remote flag and which countries a remote role accepts. This powers both eligibility filtering and proximity ranking.
2. **Requirements are structured**, with a verbatim `other`/eligibility field rendered on the page under "Eligibility — verbatim from the source". Users see the exact source language, not only a model summary.
3. **Pricing/funding is structured** (paid/free, amount, currency, USD conversion, FX timestamp, benefits), not a free-text "award" string.
4. **Freshness is first-class**: `status`, `isValid`, `isExpired`, `publishedAt`, `updatedAt`.
5. **Engagement counters live on the listing**, enabling popularity signals and provider-facing analytics.
6. **Every listing has a report link** (`/feedback/new?type=listing_report…`), giving a human feedback loop when a deadline or link is wrong.
7. **Applications go to the original source**; the login link carries an `intent=apply:opportunity:<id>` callback so UP can attribute intent/clicks without acting as an application intermediary.

The rendered content is also deliberately concise and skimmable: About → Who can apply → What you get → How to apply → Eligibility (verbatim) → Requirements → Important dates → Location, plus JSON-LD structured data for search engines.

---

## 4. Matching, ranking and feed engineering

### 4.1 Unified recommendation API

The authenticated `For you` feed calls `POST /api/recommended/unified` with a `normalizedUser` object:

```jsonc
{
  "interests": [], "industrySectors": [], "skills": [], "aspirations": [],
  "country": null, "province": null, "city": null,
  "careerStage": null, "dateOfBirth": null
}
```

plus `includeOpportunities`, `includeEvents`, `includeJobs`, `includeResources`, `minScore`, `limit` (15 guest / 20 signed-in), `lastId` cursor, `feedSeed`, and optionally `country`. The backend returns content items with a **score** and **reason labels**. The UI has i18n strings for reasons such as: matches your interests, matches your interest in `{tag}`, in your city, in your country, near you, remote/anyone, closing soon, just posted, popular right now, in your language, "you started this".

So the "NLP-powered algorithm" claim is modest in implementation: a **structured feature-matching + recency + proximity + popularity ranker**, not an opaque LLM deciding eligibility. The NLP work is mostly on the input side: query understanding, synonym/typo correction, vocabulary/tag expansion and multilingual keyword extraction.

### 4.2 Hub ranking: weighted deadline lottery (public client constants)

On public listing pages (where there is no profile), UP does not show a static "newest first" list. The client computes weights and draws a weighted random order seeded per session:

```text
timePressure(deadline, now):
  halfLifeDays = 14 (hubs) / 21 (feed)
  bias = 1.3
  undatedWeight = 0.15 (hubs) / 0.12 (feed)
  expiredWeight = 0.0001 (hubs) / 0.00005 (feed)
  if no deadline: return undatedWeight
  days = (deadline - now) / 86400000
  if days <= 0: return expiredWeight
  return max(undatedWeight, (2 ** (-days / halfLifeDays)) ** bias)

weight(item) = timePressure(item.deadline, now)
               * exp((clamp(item.score, 0, 100) - 50) / 15)
```

Items are drawn without replacement in proportion to weight. The page copy explains the intent: "Your best matches and the ones closing soonest are most likely near the top, and the order changes on every visit — so weaker matches still get their turn."

This is a deliberate **exploration/exploitation** mechanism for a cold-start catalogue: every listing gets non-zero exposure, deadline urgency dominates, and no single session sees the same fixed order.

### 4.3 Promoted/sponsored inventory is capped and blended probabilistically

Promoted items have their own weighted pool. For the first 3 slots they are not forced; after that the probability an ordinary item is skipped (i.e. a promoted item is drawn) is:

```text
p = max(0.9 * (1 - slotIndex / 12), 0.2), for slotIndex >= 3
```

Hard caps in the top 10 slots: at most **6 promoted** items and **5 extreme-promoted** items. Extreme promotions can lead slot 0 via a seeded rotation. Promoted weight = promotion weight × (0.4 + 0.6 × sqrt(timePressure)). This prevents the feed from becoming an ad wall while keeping paid placement valuable.

### 4.4 Proximity scoring

When location is available, the client exposes a proximity function used for matching/explanation:

| Tier | Score |
|---|---|
| Same city (<40 km) | 1.00 (distance-decayed) |
| Same region / <300 km | 0.85 |
| Same country | 0.70 |
| Remote | 0.65 |
| Same sub-region | 0.45 |
| Same continent | 0.30 |
| Unknown location | 0.35 |
| Elsewhere | 0.10 (floor `max(0.10, distance_decay(km, 2500))` for same-continent fallback) |

Location is not just a filter; it is a soft ranking feature with a continuous distance component. The location prompt also promises to hide things the user cannot apply for — so there is a hard eligibility filter plus a soft proximity score.

### 4.5 Engagement instrumentation and privacy

The client has a batched engagement pipeline:

- `view`, `share`, `playlist_add` events posted to `/api/recommended/engagement` (batched, deduplicated, only for signed-in users).
- Deduplicated content metrics (`recordFeedContentView` → `/api/metrics/<type>/<id>/view`, etc.) with device/anon IDs.
- Traffic/impression beacons; user-activity visit tracking.
- Location analytics for providers/partners: views, clicks and applications by country/state/city over 7/30/90 days, with places below a minimum population grouped as "Other" so no one can be identified.
- Fired analytics events include `listing_viewed`, `listing_shared`, `playlist_item_added`.

This closes the loop: ranking improves from behaviour, and partners get "verified engagement data" (the homepage explicitly sells this).

### 4.6 Search

Search (`/search`, `/opportunities?q=`) uses query understanding on the client (typo correction, synonym expansion, weighted keyword/BM25-style scoring) and server search across all four content types. It is not the core of the product; the feed and playlists are.

---

## 5. Supply-side engine and distribution

### 5.1 How the catalogue likely reaches thousands of rows

Observed patterns strongly suggest a **batch content operation**, not one-at-a-time scraping:

- Sitemap `lastmod` clusters on a handful of dates (433 on 18 Dec, 268 on 5 Dec, 172 on 17 Dec, 88 on 21 Dec). A nightly scraper adding 2 rows/day cannot produce that shape.
- Descriptions are consistently reformatted into "About / Who can apply / What you get / How to apply / Eligibility — verbatim from the source / Requirements / Important dates / Location". This is a standardized extraction template applied in bulk.
- 516 jobs and 131 events sit alongside 397 opportunities. Jobs and events are easy to source from structured feeds/ATS/event APIs and can be ingested in bulk; many opportunities likely come from partners, official listings and aggregated feeds.
- The client calls only the public app API; ingestion happens server-side (endpoints under `/api/opportunities`, `/api/jobs`, `/api/events`, provider onboarding, admin users/review, payments).

Likely supply stack (inferred):
1. **Structured/bulk sources first** — partner submissions, ATS/job feeds, event feeds, official APIs, RSS/XML, spreadsheets.
2. **Editorial/partner review** — consistent templates and verbatim source eligibility; provider onboarding; report/feedback loop.
3. **LLM-assisted normalization** — convert source text into the rich schema above, likely with deterministic validation.
4. **Incremental refresh** — `isExpired`, `status`, deadline dates, revalidation of rolling listings.
5. **Batch publishing** — many rows go live together; low per-row marginal cost.

### 5.2 Distribution and monetization

- **Institutional partnerships**: Nile University (career hub), Wema Bank, Lagos State Ministry of Science & Technology, World Trade Center Abuja, Zedcrest, MicroTech Africa. UP positions itself as the "opportunity engine" embedded in universities/employers, not just a destination site.
- **Free listings** for genuinely free opportunities; paid **promotion/placement** and partnership packages for organisations.
- **Creators Program**: creators earn from public playlists that draw viewers.
- **Provider tools**: post an opportunity free; "Founder Batch" upgrades; paid promotion; courses/guides with a 15% revenue share; provider onboarding/payments endpoints exist.
- **Acquisition**: SEO (1,278 sitemap URLs, JSON-LD, public detail pages even though Apply requires sign-in), TikTok/Instagram/WhatsApp community, partner institutions, referral/rewards, public playlists.

---

## 6. What makes UP work at scale (and what Eureka should copy)

| Lever | UP's mechanism | Eureka today | What to copy / improve |
|---|---|---|---|
| **Structured taxonomy** | location (lat/lng/precision/remote), requirements, pricing, dates, status, engagement | opportunities have free-text award/deadline + partial camelCase eligibility; no location/evidence/provenance | Adopt a typed, evidence-backed opportunity schema (first pass added in migration `20261226000000`) |
| **Supply throughput** | batch ingestion, official/partner sources, standardized extraction | 49 runs: 47 timeouts, ~2.6 adds/run, 129 adds total; 72 discovered, 63 pages processed/run | Separate **discovery queue** from **processing workers**; durable queue + rejection memory; prefer official/bulk adapters; don't re-vet hubs |
| **Verification as a feature** | "Eligibility — verbatim from the source", report link, status/isExpired | LLM-only eligibility extraction, no verbatim evidence shown, 7 published rows had ambiguous deadlines, 1 dead link, 1 blog link | Keep evidence quotes in DB; show source-verbatim eligibility on detail pages; add "Report listing"; hard cycle/deadline gates |
| **Freshness** | `isExpired`, status active, expiry evaluated; rolling listings refreshed | 11 published rows had no machine deadline; 5 of those still published after cleanup; no re-verification of rolling rows | Daily link/deadline recheck, auto-expire/demote; rolling rows need periodic revalidation; keep rolling out of auto-publish |
| **Ranking** | seeded weighted deadline lottery, score × urgency, promoted caps, proximity tiers | client-side verdict sort + internal score; no diversity, no seeded exploration, no proximity/engagement | Add a server-side ranking layer after eligibility: urgency + fit + freshness + diversity, seeded per session; never show "match %" for unknown eligibility |
| **Honest matching** | "100% match" labels on public pages; hides "can't apply" by location; NLP claim | eligibility-first Eligible / Check / Not eligible with reasons; unknown never treated as open | **Keep Eureka's verdict model** — it is more defensible than a fake percentage; borrow UP's reason chips, "why this", location awareness, and profile depth (skills/goals/aspirations) |
| **Profile depth** | interests, industry sectors, skills, aspirations, country/city, career stage, DOB | stage, countries, major, interests, birth year, gender | Add skills, career goals, mobility/relocation preferences, degree field taxonomy; make onboarding micro-commitment style with visible payoff |
| **Unified save surface** | private/shared/public playlists mixing all content | single saved-opportunities list | Turn saved items into **application playlists / trackers** with collaborators and deadlines; add public playlists as SEO + community growth |
| **Content breadth** | opportunities + jobs + events + resources | opportunities + courses/resources + sprints + info sessions + services; no jobs/events catalogue at scale | Don't blindly chase jobs; own the **application-to-outcome** loop (sprints, mentors, winning samples). Add "events/info sessions" as a first-class vertical because Eureka already has live sessions |
| **Distribution** | university/bank/government partners, creators, referrals | student-only destination; no partner/creator loop | Partner with African universities/career centres and scholarship bodies; let mentors/selected students publish playlists/winning samples; referral/rewards |
| **Instrumentation** | view/share/click/apply intent, batched events, provider analytics | almost no product analytics; no outbound click/apply tracking | Track view → save → apply-click → outcome; use it to rank and prove impact to partners |
| **SEO & public surface** | SSR, sitemap, JSON-LD, public detail pages, playlists | Vite SPA behind auth; no indexable opportunity pages/sitemap | Add public, indexable opportunity/playlist/landing pages (with Apply gated), sitemap + JSON-LD, canonical URLs |
| **Monetization** | promoted listings capped at 6/10, partners, creators, paid courses | services/sprints, no promoted supply | If adding promoted listings, copy the **cap + probabilistic blend** and clearly label them; never let paid listings outrank ineligible ones |

---

## 7. What not to copy

1. **"100% match" labels and opaque match percentages.** UP renders `100% match` on public cards even for signed-out users. Eureka's eligibility-first verdicts and unknown-as-`Check eligibility` are stronger trust positioning. Keep them and show the source quote.
2. **Hiding all "can't apply" items silently.** UP hides by location; Eureka should still let users inspect why something is not eligible (and revisit after profile changes). A "Not eligible — here's why" reason is useful, not noise.
3. **Breadth for its own sake.** 516 jobs and 131 events are useful to UP's growth loop, but Eureka's differentiated wedge is guided application completion, sprints, mentorship and outcome data. Adding jobs without a guidance loop would dilute the product.
4. **Batch publishing without evidence.** UP's own page still says "Applications are open" for a 2026 scholarship whose deadline was 2 August 2026 (observed on the Brandtech listing). A stale page is the fastest way to lose trust; Eureka's new gates exist precisely to prevent this.
5. **Paid placement that overrides eligibility.** If Eureka ever sells promotion, keep it candidate-set-only (eligible/check only), capped, labelled, and never above the eligibility verdict.
