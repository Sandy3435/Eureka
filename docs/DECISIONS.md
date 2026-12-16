# Eureka decision log

Short architecture/product decisions made during the 2026-12-07/08 review. Keep
this file updated when a decision changes; link the relevant PR/commit when one
exists.

## D-001 — Supabase is the source of truth when configured

**Decision:** In production, opportunities, sprints, live sessions, saved items,
bookings, and notifications come from Supabase. Demo seeds are only used when
Supabase is not configured (or as an offline fallback).

**Exception:** Courses and services keep the evergreen starter catalogue merged
in so the Resource Hub and Services are not blank on a fresh project. As soon as
real rows exist, they are shown alongside the starter items; edited seeds are
tracked through the id map so they do not appear twice.

**Why:** fictional opportunities with old deadlines and fictional dated sprints
damaged trust; blank course/service pages also looked broken.

## D-002 — Roles are server-owned; access codes are hashed

**Decision:** Signup always creates `student`. `profiles.role` is never writable
by browser clients. Admin promotion goes through `admin_set_role` (admin-only),
and users redeem codes through `redeem_access_code`. Codes are SHA-256 hashes in
`public.access_codes`; plaintext codes are never committed or bundled.

**Why:** the old client sent `role` in signup metadata and accepted public
`EUREKA-ADMIN-2026` / `EUREKA-MENTOR-2026` strings. That was instant privilege
escalation.

## D-003 — RLS boundaries

**Decision:**
- Public/unauthenticated can read published opportunities, courses, services and
  their info sessions.
- Drafts are admin-only.
- A user reads/updates only their own profile and progress.
- Mentors read only their own bookings/sprints and the enrollments they mentor;
  they do not get blanket access to student profiles.
- Admins can read everything and write catalogue/admin tables.
- `scrape_runs` and `sourcing` are admin-only.

**Why:** the anon key is public; the database must enforce access, not the React
router.

## D-004 — Sprint capacity is atomic; counts are aggregate

**Decision:** `sprint_enrollments` inserts take an advisory lock and check
capacity in a trigger. Students see their own enrollment rows; counts come from
`public.sprint_enrollment_counts()` rather than exposing every student id.

**Why:** client-only capacity checks can be raced, and enrollment rows are
personal data.

## D-005 — Cross-user notifications are trigger-owned

**Decision:** browsers may write their own notifications or admins may write
any; booking and reply notifications are created by database triggers.

**Why:** prevents notification spam/impersonation from a browser session.

## D-006 — Deadlines have a machine-readable source

**Decision:** `deadline_date` (ISO `YYYY-MM-DD`) is the source for countdowns and
expiry checks. The human `deadline` string is display copy. The admin form edits
both, and the client recomputes `days_left` on read.

**Why:** the old `days_left` was frozen at insert time and became wrong daily.

## D-007 — Scraper treats web content as hostile

**Decision:** all fetches reject non-HTTP(S), non-80/443, private, loopback,
link-local, reserved, multicast and metadata targets, including after redirects.
AI prompts delimit page text and explicitly mark it untrusted.

**Why:** the scraper follows links from arbitrary pages; this closes SSRF and
reduces prompt-injection risk.

## D-008 — Vercel uses SPA rewrites; auth has password recovery

**Decision:** `vercel.json` rewrites app routes to `index.html`, so direct links
such as `/login`, `/opportunities/:id` and `/reset-password` work. The login page
offers a Supabase password-reset email, and `/reset-password` updates the
password.

**Why:** direct `/login` returned Vercel 404, and there was no recovery path for
locked-out users.

## D-009 — Brand and storage keys are Eureka-only

**Decision:** package name, docs, SQL aliases and localStorage keys use Eureka.
`src/lib/legacyStorage.ts` copies old `gsp_*` keys to `eureka_*` once so existing
demo data survives.

**Why:** remove the old GSP identity without breaking local sessions.

## D-010 — CI gates both stacks

**Decision:** CI runs Python tests and a frontend `npm ci`, `npm run lint`,
`npm run build`.

**Why:** a broken frontend could previously merge because only pytest ran.

## D-011 — Student-facing visual system applies to admin/mentor too

**Decision:** admin and mentor surfaces use the same hairline cards, 8–12px
radii, 40px inputs and no card shadows as the student surfaces.

**Why:** the product should feel like one application, not two design systems.

## D-012 — A production build must not silently become a demo

**Decision:** if `import.meta.env.PROD` is true and Supabase variables are
missing, the app renders a configuration screen instead of the login form.
`VITE_ALLOW_MOCK_MODE=true` is an explicit opt-in for an offline demo.

**Why:** a new Vercel project was deployed without env vars and showed “No
account found with that email” for every real Supabase account. Misconfiguration
must look like misconfiguration, not like a password problem.

## D-013 — Navigation is a persistent grouped sidebar

**Decision:** desktop and tablet (≥768px) use one always-expanded 264px sidebar
with a brand row, a top destination, an “Explore” group and a footer
(notifications, account, sign out). It never expands or collapses on hover.
Phones (<768px) keep the drawer, which uses the same structure with 44px rows, a
focus trap, scroll lock and Escape to close. Home, detail and catalogue grids
move to `lg`, and the detail rail and Home two-column agenda start at `xl`, so
the wider sidebar never squeezes them.

**Why:** the hover-expanding rail animated its width while `justify` switched
instantly, so icons snapped to the centre and labels clipped on every hover and
click — the glitch users reported. A permanent panel removes the moving target
and gives the app a stable navigation hierarchy. Search lives on the catalogue
page, not in the nav.

## D-014 — Empty env vars count as missing

**Decision:** Supabase URL/key fall back unless the value is truthy
(`url || placeholder`). An env var that exists but is empty is treated as
unconfigured.

**Why:** `??` treats `VITE_SUPABASE_URL=""` as present and `createClient`
throws, blanking the whole app. Vercel projects often define keys with empty
values; that must behave like a missing configuration screen, not a crash.

## D-015 — A public landing sits in front of login

**Decision:** signed-out visitors get a marketing page at `/`; the app shell and
its routes only render for authenticated users. `/login`, `/signup` and
`/reset-password` are public; any other guest URL falls back to `/`. The landing
uses a clear white base, a three-panel photographic hero, one pastel gradient
statement band with tilted photo tiles, and a black footer with white text.
Photography is licensed stock (credits in `public/landing/CREDITS.md`).

**Why:** the product previously opened on a login form, with no explanation of
what Eureka is. The landing explains the offer before asking for an account, and
the white base plus one colour band keeps the marketing surface distinct from the
quieter in-app system without inventing a second design language.

## D-016 — Eligibility-first matching for African students

**Decision:** Eureka is primarily for low-income African students. US-admissions
concepts (first-gen, URM, FAFSA/CSS Profile, SAT/ACT, US states, GPA gates) are
removed from profiles, matching, admin forms, seeds and scraper prompts.
Matching returns an eligibility verdict (Eligible / Check eligibility / Not
eligible) with reasons, never a misleading percentage. Unknown eligibility is a
first-class state: missing data is never treated as open to everyone. Profile
uses canonical country pickers (African countries first) plus optional birth
year and gender.

**Why:** the previous score displayed high "matches" for incomplete profiles and
missing eligibility data, and the product language assumed a US audience.

## D-017 — The sprint workspace is the guidance core

**Decision:** Sprints are application-based cohorts. Admins group opportunities
into a sprint and define editable milestones (default: eligibility check, essay
deliverable, documents & submission, outcome received). Students apply choosing
a target opportunity; admins accept/decline up to capacity. Accepted students
work in a workspace with deliverables, live sessions and mentors. A sprint stays
active until the student reports their outcome; a daily job follows up about two
weeks after the sprint ends. Selected students can share their essay as an
unpublished sample; admins review before publishing it in the Resource Hub.

**Why:** guidance needs a shared loop from application to outcome, and outcomes
plus winning samples are how Eureka learns what works.
