# Catalogue audit fixes — 2026-12-31

## Root causes found

1. **Aggregator flyers/branding copied into records**
   - `worldopportunitieshub.com` (and `studentcompetitions.com`, `scholarsbee.com`) were missing from the
     aggregator/list blocklists. The Human Rights Essay Award row stored the aggregator page as
     `application_link`, extracted its `content_img` (a Hult Prize 2027 flyer hosted on an aggregator
     Vercel Blob URL), and stored the aggregator's favicon as the organiser logo.
   - `enrichment.apply_detail_enrichment` accepted listing/source images as a `"listing"` fallback, and
     `webfetch`/`media` extracted generic `og:image`/`twitter:image`/JSON-LD share cards and related/sidebar
     images. `media.py` also fell back to third-party Google/DuckDuckGo favicon proxies and generated
     logo-card SVGs when no verified official image existed.

2. **`"Official Provider"` placeholder**
   - The frontend `organizerLabel()` fallback returned the literal `"Official Provider"` (and the public
     detail JSON-LD emitted it too). The scraper had no provider validation/gate; 44 published rows had
     blank `organizer`.

3. **Duplicates across aggregators**
   - `main._organizer_conflict` blocked fuzzy title dedup whenever provider names differed, and
     `normalize_program_key` includes organizer tokens. Aggregators label the same programme differently
     (`YouthX` vs `Unicorn Next`), so the Challenge/Competition pair was inserted twice.

4. **Truncated descriptions**
   - `OpportunityIn._text` Pydantic validator truncated **both `summary` and `instructions` to 300 chars**,
     cutting mid-sentence before the later 1200-char cap could apply. `sanitize_about` truncated at a word
     cap, and frontend `limitWords` appended `…` / sliced explicit `about` text.

5. **Slow detail/list loads**
   - Detail page had a third-party `https://www.google.com/s2/favicons?...` logo fallback in
     `organizerLogo()`; a blocked/slow external request could hang the browser load event (44.55 s).
     No image fail-fast timeout existed. Public list downloaded the whole published catalogue (100s of
     rows / 1.2 MB) with no DB-side limit, and detail/list had no persisted detail cache or hover
     prefetch. Missing indexes migration may not have been applied.

## Fixes applied

- **Media/aggregator policy**: expanded `url_utils.AGGREGATOR_DOMAINS` +
  `MEDIA_BLOCKED_HOSTS`/`is_blocked_media_url`; pipeline now treats aggregator pages strictly as
  discovery (resolves outbound official links, discards aggregator text/media); media resolver rejects
  `og:image`/generic share cards, sidebar/related images, blocked hosts and non-official domains; no
  Google/DuckDuckGo favicon fallback; no generated logo-card image when no verified official image
  exists (leaves image null for the Eureka placeholder card; verified official-domain logo only).
  `enrichment.sanitize_image_url` rejects blocked hosts; `apply_detail_enrichment` discards aggregator
  media. Backfill/cleanup paths no longer fetch/use aggregator listing text or assets.
- **Provider**: new provider sanitizer/extractor in `enrichment.py` (`Official Provider`/generic names
  rejected; real provider derived from official `og:site_name`/page title/`organized by` text);
  AI prompts updated; `main.validate_opportunity` sanitizes organizer; quality gate hard-flag
  `missing_provider`; frontend no longer emits the placeholder; JSON-LD omits provider if unknown.
- **Dedup**: canonical title tokens ignore case/punctuation/years/word order/event-type words; canonical
  URL + token-indexed fuzzy matching ignores provider mislabels while keeping distinct institutions/tracks
  apart; unique `dedup_key` index verified in migration. One-time dedupe script merges/deletes 3 live
  duplicate groups (including YouthX) keeping the official/most complete record.
- **Complete descriptions**: removed the 300-char validator bug; added `sanitize_summary`,
  `complete_sentence_text` and `is_incomplete_description`; pipeline/quality gate `truncated_description`
  (and `missing_description`) hold rows as draft; frontend no longer adds ellipsis cuts to descriptions.
- **Status/expiry**: new migration `20261231000000_catalogue_audit_fixes.sql` adds `status`/`draft_reason`
  columns, syncs them, adds indexes (`status`, `published/deadline`, `deadline_date`, `created_at`,
  trigram title/organizer) and unique `dedup_key`; scraper writes status/reason; public queries filter
  `published/status = published` + `deadline >= today` (rolling retained); scheduled daily
  `.github/workflows/expire.yml` calls `scraper/expire_opportunities.py`.
- **Performance**: list query light projection + `.limit(60)` + explicit DB range pagination helper;
  detail/row caches persisted in sessionStorage (5 min) + hover/focus prefetch; image/logo components
  fail fast with timeouts to branded fallbacks; auth/admin unchanged design.
- **Admin**: added title/organizer/source URL search + filters Published, Draft, Expired, Possible
  Duplicates, Invalid/Missing Provider, Missing/Flagged Image, Short/Truncated Description.
- **One-time cleanup**: `scripts/cleanup_catalogue.py` (dry-run by default, `--apply`) clears existing
  aggregator/blocked/generated media, deduplicates/merges rows and drafts/expires invalid records.
  Applied to the live catalogue on 2026-12-31.

## Verification (live after cleanup)

- 559 rows → 420 published, 139 draft/expired; 0 published rows missing provider, aggregator app URL,
  truncated description, expired deadline, missing non-rolling deadline or blocked media URL.
- Example fixes: Human Rights Essay Award 2027 image/logo cleared + drafted (`missing_official_url`);
  YouthX duplicate merged keeping official `unicornnext.com` record.
- Tests: 173 Python + 50 Node passing; build/lint pass.
