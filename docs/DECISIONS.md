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
