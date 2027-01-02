"""Discovery / vetting / audit orchestration for the Eureka scraper.

Split stage design:
  discover -> cheap async adapters (WordPress REST, JSON/Next.js API, sitemap,
              RSS, HTML) + optional search -> dedup in memory/queue -> scrape_candidates
  vet      -> pull queued candidates in batches -> async fetch (stored text first)
              -> dedup after fetch -> batch LLM vet (5-10/call) -> quality gates
              -> Supabase insert (opportunities + info_sessions)
  audit    -> separate Groq second-brain batch pass over draft approvals, then
              publish if the existing auto-publish gates still pass

`--dry-run` performs all reads/vetting but writes NOTHING to Supabase and
prints exact throughput stats: discovered, deduped, vetted, approved, rejected,
elapsed_s (plus per-source metrics).
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import os
import re
import sys
import threading
import time
from collections import Counter
from urllib.parse import urlparse

from dotenv import load_dotenv

SCRAPER_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRAPER_DIR)
PLATFORMS_FILE = os.path.join(SCRAPER_DIR, "platforms.json")
load_dotenv(os.path.join(ROOT_DIR, ".env"))
load_dotenv(os.path.join(SCRAPER_DIR, ".env"), override=True)

import main as core  # noqa: E402
import quality  # noqa: E402
import url_utils  # noqa: E402
import content  # noqa: E402
import webfetch  # noqa: E402
import enrichment  # noqa: E402
import deep_extract  # noqa: E402
import media as media_pipeline  # noqa: E402
import site_checks  # noqa: E402
import browser  # noqa: E402
from ai_vetter import Vetter, VetterUnavailable  # noqa: E402
from http_client import AsyncFetcher  # noqa: E402
from queue_store import CandidateStore  # noqa: E402
from source_state import SourceStateStore  # noqa: E402
from adapters.base import AdapterContext, AdapterResult, Candidate, SourceSpec  # noqa: E402
from adapters import registry  # noqa: E402

try:
    from rapidfuzz import fuzz as _rf_fuzz, process as _rf_process
except Exception:  # noqa: BLE001
    _rf_fuzz = None
    _rf_process = None

MAX_RUN_SECONDS = int(os.getenv("MAX_RUN_SECONDS", "900"))
DISCOVERY_MAX_SECONDS = int(os.getenv("DISCOVERY_MAX_SECONDS", "300"))
VET_MAX_SECONDS = int(os.getenv("VET_MAX_SECONDS", "900"))
FETCH_BATCH_SIZE = max(1, int(os.getenv("FETCH_BATCH_SIZE", "15")))
ENRICH_CONCURRENCY = max(1, int(os.getenv("ENRICH_CONCURRENCY", "4")))
MAX_NEW_CANDIDATES = int(os.getenv("MAX_NEW_CANDIDATES", "1500"))
MAX_QUEUE_LOAD = int(os.getenv("MAX_QUEUE_LOAD", "600"))
MAX_SOURCES_PER_RUN = int(os.getenv("MAX_SOURCES_PER_RUN", "80"))
MAX_QUERIES_PER_RUN = int(os.getenv("MAX_QUERIES_PER_RUN", "60"))
MAX_SITEMAPS_PER_RUN = int(os.getenv("MAX_SITEMAPS_PER_RUN", "20"))
MAX_SITEMAP_URLS = int(os.getenv("MAX_SITEMAP_URLS", "200"))
MAX_FEED_ENTRIES = int(os.getenv("MAX_FEED_ENTRIES", "100"))
SEARCH_INTERVAL_SECONDS = int(os.getenv("SEARCH_INTERVAL_SECONDS", "3600"))
AUDIT_MODE = os.getenv("AUDIT_MODE", "batch").strip().lower()  # batch | hot | off
AUTO_AUDIT_LIMIT = int(os.getenv("AUTO_AUDIT_LIMIT", "120"))
MANAGED_FALLBACK = os.getenv("ENABLE_MANAGED_FALLBACK", "1") != "0"
SOURCE_CONCURRENCY = int(os.getenv("DOMAIN_CONCURRENCY", "3"))
DOMAIN_MIN_DELAY = float(os.getenv("DOMAIN_MIN_DELAY", "0.35"))
MEDIA_ENABLED = os.getenv("MEDIA_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
MEDIA_ON_INGEST = os.getenv("MEDIA_ON_INGEST", "1").strip().lower() not in ("0", "false", "no", "off")
MEDIA_TIMEOUT_S = float(os.getenv("MEDIA_TIMEOUT_S", "60"))
DROP_FAILED_DRAFTS = os.getenv("DROP_FAILED_DRAFTS", "0").strip().lower() in ("1", "true", "yes", "on")
TRIAGE_ENABLED = os.getenv("TRIAGE_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
DEEP_EXTRACT_ENABLED = os.getenv("DEEP_EXTRACT_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
DEEP_EXTRACT_PAGES = int(os.getenv("DEEP_EXTRACT_PAGES", "4"))
DEEP_EXTRACT_AI = os.getenv("DEEP_EXTRACT_AI", "1").strip().lower() not in ("0", "false", "no", "off")
DEEP_EXTRACT_TIMEOUT_S = float(os.getenv("DEEP_EXTRACT_TIMEOUT_S", "45"))
SITE_CHECK_ENABLED = os.getenv("SITE_CHECK_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off")
SITE_CHECK_TIMEOUT_S = float(os.getenv("SITE_CHECK_TIMEOUT_S", "35"))

_MEDIA_RESOLVER = None
_MEDIA_RESOLVER_LOCK = threading.Lock()


def _resolve_media_sync(opp: dict, inspection: dict):
    """Resolve official image/logo for a freshly vetted opportunity."""
    global _MEDIA_RESOLVER
    if _MEDIA_RESOLVER is None:
        with _MEDIA_RESOLVER_LOCK:
            if _MEDIA_RESOLVER is None:
                _MEDIA_RESOLVER = media_pipeline.build_resolver_from_env(dry_run=False)
    official_url = str(opp.get("application_link") or "")
    final_url = str((inspection or {}).get("final_url") or official_url)
    off_host = media_pipeline._host(official_url)
    final_host = media_pipeline._host(final_url)
    # Only hand over scraper-extracted assets when they came from the same
    # official organiser domain (never an aggregator listing page).
    page_assets = None
    if off_host and final_host and (final_host == off_host or media_pipeline._same_site(final_host, off_host)):
        page_assets = {
            "image": (inspection or {}).get("image") or "",
            "image_alt": (inspection or {}).get("image_alt") or "",
            "logo": (inspection or {}).get("logo") or "",
        }
    return _MEDIA_RESOLVER.resolve(opp, page_assets=page_assets)

_ADAPTER_BATCH_LIMITS = {
    "sitemap": ("max_items", MAX_SITEMAP_URLS),
    "rss": ("max_items", MAX_FEED_ENTRIES),
    "feed": ("max_items", MAX_FEED_ENTRIES),
}


# ----------------------------------------------------------------- dedup index
class DedupIndex:
    """Existing-opportunity index: canonical URL + program key + fuzzy title."""

    def __init__(self, rows: list[dict] | None = None):
        self.urls: set[str] = set()
        self.program_keys: set[str] = set()
        self.titles: list[tuple[str, str, str, str, str]] = []
        self._title_norms: list[str] = []
        for row in rows or []:
            self.add_row(row)

    def add_row(self, row: dict) -> None:
        url = str(row.get("application_link") or "")
        nu = url_utils.normalize_url(url)
        if nu:
            self.urls.add(nu)
        title = str(row.get("title") or "")
        organizer = str(row.get("organizer") or "")
        if title:
            nt = url_utils.normalize_title_for_dedup(title)
            self._title_norms.append(nt)
            self.titles.append((nt, title, organizer, str(row.get("id") or ""), url))
            pk = str(row.get("program_key") or "").strip() or quality.normalize_program_key(title, organizer)
            if pk:
                self.program_keys.add(pk)
        key = str(row.get("dedup_key") or "")
        if key:
            self.urls.add(url_utils.normalize_url(key))

    def match(self, title: str, url: str, organizer: str = "", strict: bool = False) -> dict | None:
        nu = url_utils.normalize_url(url)
        if nu and nu in self.urls:
            return {"reason": "url", "id": None}
        if title:
            pk = quality.normalize_program_key(title, organizer)
            if pk and pk in self.program_keys:
                return {"reason": "program_key", "id": None}
            nt = url_utils.normalize_title_for_dedup(title)
            if nt:
                for norm, t, org, rid, rurl in self.titles:
                    shared = url_utils.dedup_title_tokens(title) & url_utils.dedup_title_tokens(t)
                    conflict = core._organizer_conflict({"organizer": org}, organizer)
                    if norm == nt and (len(shared) >= 2 or not conflict):
                        return {"reason": "title_exact", "id": rid or None}
                    if core._titles_duplicate(title, t, strict=strict) and (len(shared) >= 2 or not conflict):
                        return {"reason": "title_fuzzy", "id": rid or None}
        return None


class DiscoveryDedup:
    """Pre-fetch dedup for discovery: URL, native external id, normalized/fuzzy title."""

    def __init__(self, existing: list[dict], history: dict[str, dict]):
        self.existing_index = DedupIndex(existing)
        self.history = history or {}
        self.run_urls: set[str] = set()
        self.run_norm: set[str] = set()
        self.run_external: set[str] = set()
        self.run_titles: DedupIndex = DedupIndex([])
        self.history_external: set[str] = set()
        self.history_titles = DedupIndex([])
        for rec in (history or {}).values():
            if not rec:
                continue
            if quality.candidate_skip_reason(rec):
                ext = str(rec.get("external_id") or "")
                if ext:
                    self.history_external.add(ext)
                if rec.get("title"):
                    try:
                        self.history_titles.add_row({
                            "title": rec.get("title"),
                            "organizer": (rec.get("meta") or {}).get("organizer") or "",
                            "application_link": rec.get("url") or rec.get("canonical_url") or "",
                        })
                    except Exception:  # noqa: BLE001
                        pass

    def check(self, cand: Candidate, allow_existing: bool = False) -> str | None:
        ck = cand.canonical_url
        nu = url_utils.normalize_url(cand.url)
        if ck in self.run_urls or nu in self.run_norm:
            return "url_run"
        if not allow_existing:
            if nu and nu in self.existing_index.urls:
                return "url_existing"
            if ck in self.history:
                rec = self.history.get(ck) or {}
                skip = quality.candidate_skip_reason(rec)
                if skip:
                    return f"history:{skip}"[:80]
            ext = str(cand.external_id or "")
            if ext and ext in self.history_external:
                return "external_id"
            if ext and ext in self.run_external:
                return "external_id_run"
            organizer = str((cand.meta or {}).get("organizer") or "")
            if cand.title:
                m = self.run_titles.match(cand.title, "", organizer, strict=True)
                if m:
                    return f"title_run:{m['reason']}"
                m2 = self.history_titles.match(cand.title, "", organizer, strict=True)
                if m2:
                    return f"title_history:{m2['reason']}"
                m3 = self.existing_index.match(cand.title, "", organizer, strict=True)
                if m3 and m3["reason"].startswith("title"):
                    return f"title_existing:{m3['reason']}"
        return None

    def add(self, cand: Candidate) -> None:
        self.run_urls.add(cand.canonical_url)
        self.run_norm.add(url_utils.normalize_url(cand.url))
        if cand.external_id:
            self.run_external.add(str(cand.external_id))
        if cand.title:
            self.run_titles.add_row({
                "title": cand.title,
                "organizer": (cand.meta or {}).get("organizer") or "",
                "application_link": cand.url,
            })


# ------------------------------------------------------------------- helpers
def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _apply_source_limits(spec: SourceSpec) -> SourceSpec:
    key = spec.adapter
    if key in _ADAPTER_BATCH_LIMITS:
        attr, cap = _ADAPTER_BATCH_LIMITS[key]
        spec.max_items = min(int(spec.max_items or cap), cap)
    if key in ("wordpress", "wp"):
        spec.max_items = min(int(spec.max_items or 150), int(os.getenv("MAX_WP_ITEMS_PER_SOURCE", "200")))
    if key in ("json_api", "json", "next_data"):
        spec.max_items = min(int(spec.max_items or 250), int(os.getenv("MAX_API_ITEMS_PER_SOURCE", "300")))
    return spec


def _candidate_from_row(row: dict) -> Candidate:
    return Candidate(
        url=str(row.get("url") or ""),
        source=str(row.get("source") or "unknown"),
        platform=str(row.get("platform") or ""),
        title=str(row.get("title") or ""),
        text=str(row.get("text") or ""),
        published_at=str(row.get("published_at") or ""),
        external_id=str(row.get("external_id") or ""),
        score=float(row.get("score") or 0),
        meta=dict(row.get("meta") or {}),
    )


def _ensure_metric(source_metrics: dict, key: str, *, adapter: str = "", url: str = "") -> dict:
    if key not in source_metrics:
        source_metrics[key] = {
            "source": key,
            "adapter": adapter,
            "url": url,
            "fetched": 0,
            "candidates": 0,
            "new_after_dedup": 0,
            "deduped": 0,
            "approved": 0,
            "rejected": 0,
            "errors": 0,
            "filtered_out": 0,
            "duration_s": 0.0,
        }
    return source_metrics[key]


def _record_stage(stats: dict, stage: str) -> None:
    stages = stats.setdefault("_stages", Counter())
    stages[stage or "UNKNOWN"] += 1


def _merge_candidate_meta(cand: dict, patch: dict) -> dict:
    meta = dict(cand.get("meta") or {})
    meta.update(patch)
    cand["meta"] = meta
    return meta


# ------------------------------------------------------------- search discovery
async def _discover_search(
    args, state: SourceStateStore, supabase, source_metrics: dict, stats: dict,
    max_queries: int,
) -> list[Candidate]:
    if args.no_search:
        return []
    search_key = "search:queries"
    if not state.is_due(search_key, SEARCH_INTERVAL_SECONDS, force=args.force_sources):
        core.log("Source A (search): not due yet (state-based schedule)")
        return []
    now_utc = _utcnow()
    target_year = str(now_utc.year + (1 if now_utc.month >= 9 else 0))
    queries = [q.replace("2027", target_year) if target_year != "2027" else q
               for q in core.read_lines(core.QUERIES_FILE)]
    if supabase is not None:
        try:
            pq = core.generate_profile_queries(supabase)
            if pq:
                core.log(f"Generated {len(pq)} query(ies) from user profiles")
                queries = pq + queries
        except Exception:  # noqa: BLE001
            pass
    if not queries:
        return []
    st = state.get(search_key)
    cursor = st.get("cursor") if isinstance(st.get("cursor"), dict) else {}
    try:
        start = int(cursor.get("query_index") or 0) % len(queries)
    except Exception:  # noqa: BLE001
        start = 0
    ordered = queries[start:] + queries[:start]
    selected = ordered[:max(1, min(max_queries, len(queries)))]
    metric = _ensure_metric(source_metrics, "search", adapter="search", url="queries.txt")
    t0 = time.monotonic()
    # Profile queries are already at the front if generated; the saved index is
    # relative to the static query list, so only advance it by the number of
    # static queries consumed.
    static_count = len(core.read_lines(core.QUERIES_FILE))
    sem = asyncio.Semaphore(3)

    def _one(q: str):
        try:
            urls = core.tinyfish_search(q)
            if not urls:
                urls = core.ddg_search(q)
            return q, urls
        except Exception as exc:  # noqa: BLE001
            return q, []

    async def _run(q: str):
        async with sem:
            try:
                return await asyncio.wait_for(asyncio.to_thread(_one, q), 45.0)
            except Exception:  # noqa: BLE001
                return q, []

    results = await asyncio.gather(*(_run(q) for q in selected))
    out: list[Candidate] = []
    for q, urls in results:
        for u in urls or []:
            if not u or not str(u).startswith("http"):
                continue
            if not url_utils.is_discoverable_url(u):
                metric["filtered_out"] += 1
                continue
            out.append(Candidate(
                url=u,
                source="search",
                platform="search",
                title="",
                text="",
                meta={"query": q, "content_complete": False, "needs_js": False},
            ))
        metric["candidates"] += len(urls or [])
    metric["fetched"] = len(results)
    metric["duration_s"] = round(time.monotonic() - t0, 2)
    # Advance query cursor through static list (profile queries are ephemeral).
    next_index = (start + min(len(selected), static_count)) % max(1, static_count)
    state.record(
        search_key, status="ok", metrics=metric,
        cursor={"query_index": next_index},
        interval_seconds=SEARCH_INTERVAL_SECONDS,
    )
    core.log(f"Source A (search): {len(selected)} queries -> {len(out)} candidate URL(s)")
    return out


# ------------------------------------------------------------- discovery stage
async def run_discovery(
    args, supabase, store: CandidateStore, state: SourceStateStore,
    existing: list[dict], history: dict[str, dict], fetcher: AsyncFetcher,
    source_metrics: dict, stats: dict, deadline: float,
) -> list[dict]:
    dedup = DiscoveryDedup(existing, history)
    platform_file = args.platforms_file or PLATFORMS_FILE
    specs = registry.build_source_specs(
        platform_file, core.FEEDS_FILE, core.SITEMAPS_FILE, core.SOURCES_FILE
    )
    if args.source:
        pats = [p.lower() for p in args.source]
        specs = [s for s in specs if any(p in s.id.lower() or p in s.url.lower() for p in pats)]
        if not specs:
            core.log(f"WARNING: --source filter matched no specs: {args.source}")
    specs = [_apply_source_limits(s) for s in specs if s.enabled]
    due: list[SourceSpec] = []
    for s in specs:
        if state.is_due(s.url, s.interval_seconds, force=args.force_sources):
            due.append(s)
    due.sort(key=lambda s: (-int(s.priority or 0), str(state.get(s.url).get("last_checked_at") or "")))
    if len(due) > MAX_SOURCES_PER_RUN:
        core.log(f"Discovery: {len(due)} sources due; capping at {MAX_SOURCES_PER_RUN} highest priority")
        due = due[:MAX_SOURCES_PER_RUN]
    else:
        core.log(f"Discovery: {len(due)} of {len(specs)} source(s) due (state-based schedule)")
    for s in specs:
        m = _ensure_metric(source_metrics, s.id, adapter=s.adapter, url=s.url)
        if s not in due:
            m["skipped_not_due"] = int(m.get("skipped_not_due") or 0) + 1

    new_candidates: list[dict] = []
    max_new = MAX_NEW_CANDIDATES
    raw_emitted = 0

    async def _run_adapter(spec: SourceSpec):
        adapter = registry.get_adapter(spec.adapter)
        if adapter is None:
            return spec, AdapterResult(status="error", error=f"unknown adapter {spec.adapter}")
        ctx = AdapterContext(fetcher=fetcher, state=state, log=core.log)
        t0 = time.monotonic()
        timeout = float((spec.config.get("timeout") or spec.params.get("timeout") or 90))
        try:
            res = await asyncio.wait_for(adapter.discover(spec, ctx), timeout=timeout)
        except asyncio.TimeoutError:
            res = AdapterResult(status="error", error=f"timeout after {timeout:.0f}s")
        except Exception as exc:  # noqa: BLE001
            res = AdapterResult(status="error", error=str(exc)[:300])
        res.meta = dict(res.meta or {})
        res.meta.setdefault("duration_s", round(time.monotonic() - t0, 2))
        return spec, res

    adapter_runs: list[tuple[SourceSpec, AdapterResult]] = []
    if due:
        remaining = max(1.0, deadline - time.monotonic())
        try:
            adapter_runs = await asyncio.wait_for(
                asyncio.gather(*(_run_adapter(s) for s in due)), timeout=min(remaining, 120.0)
            )
        except asyncio.TimeoutError:
            core.log("Discovery: adapter gather timed out; processing completed results not available")
            adapter_runs = []
        except Exception as exc:  # noqa: BLE001
            core.log(f"Discovery: unexpected adapter error {str(exc)[:120]}")
            adapter_runs = []

    for spec, res in adapter_runs:
        metric = _ensure_metric(source_metrics, spec.id, adapter=spec.adapter, url=spec.url)
        metric["fetched"] = int(res.fetched or 0)
        metric["candidates"] = len(res.candidates or [])
        metric["duration_s"] = float((res.meta or {}).get("duration_s") or 0.0)
        if res.status == "error" or res.error:
            metric["errors"] += 1
            core.log(f"  [{spec.id}] ERROR {str(res.error)[:120]}")
        else:
            core.log(
                f"  [{spec.id}] {spec.adapter}: fetched={res.fetched} candidates={len(res.candidates)} "
                f"status={res.status} ({metric['duration_s']:.1f}s)"
            )
        for cand in res.candidates or []:
            raw_emitted += 1
            stats["discovered"] += 1
            if not cand.url or not str(cand.url).startswith("http"):
                metric["filtered_out"] += 1
                continue
            allow_existing = bool((cand.meta or {}).get("recheck_existing"))
            # Trust adapter-filtered types; search already filtered. For html links
            # (non-page/post) apply the relaxed program/opportunity filter.
            if not allow_existing and (cand.meta or {}).get("candidate_kind") not in ("post", "page") \
                    and spec.adapter in ("html", "web"):
                if not url_utils.is_discoverable_url(cand.url, cand.title):
                    metric["filtered_out"] += 1
                    continue
            reason = dedup.check(cand, allow_existing=allow_existing)
            if reason:
                stats["deduped"] += 1
                metric["deduped"] += 1
                stats.setdefault("_dedup_reasons", Counter())[reason] += 1
                continue
            if len(new_candidates) >= max_new:
                core.log(f"Discovery: MAX_NEW_CANDIDATES ({max_new}) reached; remaining candidates left for next run")
                break
            row = cand.to_row()
            row["canonical_url"] = cand.canonical_url
            row["normalized_title"] = url_utils.normalize_title(cand.title)
            row["token_canonical"] = cand.canonical_url
            dedup.add(cand)
            store.enqueue(row)
            new_candidates.append(row)
            metric["new_after_dedup"] += 1
            stats["enqueued"] += 1
        state.record(
            spec.url,
            etag=res.etag,
            last_modified=res.last_modified,
            status=res.status,
            error=res.error,
            metrics=metric,
            cursor=res.cursor or None,
            interval_seconds=spec.interval_seconds,
            checked_at=_utcnow(),
        )
        if res.status == "error":
            stats["errors"] += 1

    # Search queries (cheap sync search wrapped in threads) if time remains.
    if not args.no_search and time.monotonic() < deadline:
        try:
            search_cands = await asyncio.wait_for(
                _discover_search(args, state, supabase, source_metrics, stats, MAX_QUERIES_PER_RUN),
                timeout=max(5.0, min(deadline - time.monotonic(), 90.0)),
            )
        except Exception as exc:  # noqa: BLE001
            core.log(f"Source A (search) skipped/failed: {str(exc)[:100]}")
            search_cands = []
        metric = _ensure_metric(source_metrics, "search", adapter="search")
        for cand in search_cands:
            stats["discovered"] += 1
            reason = dedup.check(cand)
            if reason:
                stats["deduped"] += 1
                metric["deduped"] += 1
                continue
            if len(new_candidates) >= max_new:
                break
            row = cand.to_row()
            row["canonical_url"] = cand.canonical_url
            row["normalized_title"] = ""
            dedup.add(cand)
            store.enqueue(row)
            new_candidates.append(row)
            metric["new_after_dedup"] += 1
            stats["enqueued"] += 1

    core.log(
        f"Discovery done: discovered={stats['discovered']} deduped={stats['deduped']} "
        f"new={len(new_candidates)}"
    )
    return new_candidates


# ------------------------------------------------------------- fetch for vetting
async def fetch_candidate_page(fetcher: AsyncFetcher, cand: dict) -> dict:
    url = str(cand.get("url") or "")
    meta = dict(cand.get("meta") or {})
    title = str(cand.get("title") or "")
    stored = content.clean_page_text(str(cand.get("text") or ""))
    meta_links = [u for u in (meta.get("page_links") or []) if isinstance(u, str)]
    if stored and len(stored) >= 250 and meta.get("content_complete"):
        return {
            "url": url, "title": title, "text": stored, "links": meta_links,
            "site_name": meta.get("site_name") or "",
            "image": "", "image_alt": "", "logo": "",
            "from_stored": True, "error": None,
        }
    if meta.get("needs_js"):
        r = await asyncio.to_thread(browser.render, url)
        if not r.get("error") and len(r.get("text") or "") >= 100:
            return {
                "url": r.get("url") or url, "title": r.get("title") or title,
                "text": content.clean_page_text(r.get("text") or ""),
                "links": list(dict.fromkeys((r.get("links") or []) + meta_links)),
                "link_pairs": r.get("link_pairs") or [],
                "site_name": r.get("site_name") or "",
                "image": r.get("image") or "", "image_alt": r.get("image_alt") or "",
                "logo": r.get("logo") or "",
                "from_stored": False, "error": None,
            }
    page = None
    r = await fetcher.fetch(
        url,
        headers={"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"},
        max_bytes=3_000_000,
    )
    if not r.get("error") and r.get("content") and (r.get("status") or 0) < 400:
        try:
            final_url = r.get("url") or url
            body = r.get("content") or b""
            extracted = await asyncio.to_thread(webfetch.extract_from_html, body, final_url)
            text = content.clean_page_text(extracted.get("text") or "")
            if text and len(text) >= 120 and not webfetch.looks_blocked(text, r.get("status")):
                links = list(dict.fromkeys((extracted.get("links") or []) + meta_links))
                link_pairs = await asyncio.to_thread(content.extract_links_with_text, body, final_url)
                page = {
                    "url": final_url, "title": extracted.get("title") or title,
                    "text": text, "links": links, "link_pairs": link_pairs,
                    "site_name": extracted.get("site_name") or "",
                    "image": extracted.get("image") or "",
                    "image_alt": extracted.get("image_alt") or "",
                    "logo": extracted.get("logo") or "",
                    "from_stored": False, "error": None,
                }
        except Exception:  # noqa: BLE001
            page = None
    if page is None and MANAGED_FALLBACK:
        skip_fallback = (
            r.get("status") in (404, 410)
            or r.get("error") in ("robots_disallowed", "unsafe URL")
        )
        if not skip_fallback:
            try:
                fallback = await asyncio.wait_for(asyncio.to_thread(core.scrape, url), 35.0)
            except Exception as exc:  # noqa: BLE001
                fallback = {"error": str(exc)[:100]}
            if fallback and not fallback.get("error") and len(fallback.get("text") or "") >= 100:
                text = content.clean_page_text(fallback.get("text") or "")
                page = {
                    "url": fallback.get("url") or url,
                    "title": fallback.get("title") or title,
                    "text": text,
                    "links": list(dict.fromkeys((fallback.get("links") or []) + meta_links)),
                    "site_name": fallback.get("site_name") or "",
                    "image": fallback.get("image") or "",
                    "image_alt": fallback.get("image_alt") or "",
                    "logo": fallback.get("logo") or "",
                    "from_stored": False, "error": None,
                }
    if page is None and stored and len(stored) >= 120:
        page = {
            "url": url, "title": title, "text": stored, "links": meta_links,
            "site_name": meta.get("site_name") or "",
            "image": "", "image_alt": "", "logo": "",
            "from_stored": True, "error": None,
        }
    if page is None:
        return {
            "url": url, "title": title, "text": "", "links": meta_links,
            "site_name": meta.get("site_name") or "",
            "image": "", "image_alt": "", "logo": "",
            "from_stored": False,
            "error": str(r.get("error") or ("thin content" if r.get("status") else "fetch failed"))[:200],
        }
    return page


async def _inspect_app_link(app_link: str) -> dict:
    last_err = "inspect empty"
    for attempt in range(2):
        try:
            res = await asyncio.wait_for(
                asyncio.to_thread(webfetch.inspect_url, app_link, core.UA), 20.0
            )
            if isinstance(res, dict):
                res.setdefault("image", "")
                res.setdefault("image_alt", "")
                res.setdefault("logo", "")
                return res
            last_err = "inspect empty"
        except Exception as exc:  # noqa: BLE001
            last_err = f"inspect timeout/error: {str(exc)[:80]}"
        if attempt == 0:
            await asyncio.sleep(1.0)
    # Fail closed: never treat an unreachable/errored application link as healthy.
    return {
        "ok": False, "final_url": app_link, "error": last_err,
        "image": "", "image_alt": "", "logo": "",
    }


# ----------------------------------------------------------------- vetting stage
async def run_vetting(
    args, supabase, store: CandidateStore, state: SourceStateStore,
    existing: list[dict], new_candidates: list[dict], vetter: Vetter,
    fetcher: AsyncFetcher, source_metrics: dict, stats: dict, deadline: float,
) -> None:
    limit = args.limit
    if limit == 0:
        stats["stop_reason"] = "target_reached"
        return
    queue: list[dict] = []
    queue_norm: set[str] = set()
    if store.available and not args.ignore_queue:
        for rec in store.load_queue(limit=MAX_QUEUE_LOAD):
            ck = url_utils.canonicalize_url(rec.get("url") or "")
            if rec.get("url") and ck not in queue_norm:
                queue_norm.add(ck)
                queue.append(rec)
        if queue:
            core.log(f"Vetting: loaded {len(queue)} persisted queued candidate(s)")
    for row in new_candidates:
        ck = url_utils.canonicalize_url(row.get("url") or "")
        if not ck or ck in queue_norm:
            continue
        queue_norm.add(ck)
        queue.append(dict(row))
    if not queue:
        core.log("Vetting: no candidates in queue")
        stats["stop_reason"] = "queue_exhausted"
        return
    db_index = DedupIndex(existing)
    run_seen_urls: set[str] = set()
    run_seen_titles: list[tuple[str, str]] = []
    processed_urls: set[str] = set()
    rejected_log: list[dict] = []
    safety_cap = int(os.getenv("VET_CANDIDATE_CAP", str(max(300, (limit or 100) * 4))))
    approved_this_run = 0
    vetted_since_check = 0
    cooldown_waits = 0
    idx = 0

    async def _queue_unpacked(urls: list[str], parent: dict, kind: str) -> int:
        added = 0
        parent_url = str(parent.get("url") or "")
        parent_meta = parent.get("meta") or {}
        for u in urls or []:
            if not u or not str(u).startswith("http"):
                continue
            if url_utils.host_of(u) and any(b in url_utils.host_of(u) for b in url_utils.BLOCKED_DOMAINS):
                continue
            if url_utils.is_known_hub(u):
                continue
            ck = url_utils.canonicalize_url(u)
            if not ck or ck in queue_norm or ck in processed_urls:
                continue
            if url_utils.normalize_url(u) in db_index.urls:
                stats["deduped"] += 1
                continue
            if kind != "official_link" and (
                not url_utils.is_discoverable_url(u) and not url_utils.is_program_url(u)
            ):
                continue
            if kind == "official_link" and (
                url_utils.is_aggregator(u) or url_utils.is_known_hub(u)
                or not url_utils.host_of(u)
            ):
                continue
            row = {
                "url": u, "source": parent.get("source") or "hub",
                "platform": parent.get("platform") or "hub", "title": "", "text": "",
                "published_at": "", "external_id": "", "score": 0,
                "meta": {
                    "listing_url": parent_url,
                    "unpacked_from": parent_url,
                    "content_complete": False,
                    "needs_js": False,
                    "candidate_kind": kind,
                },
                "canonical_url": ck,
            }
            queue_norm.add(ck)
            queue.append(row)
            processed_urls.discard(ck)
            store.enqueue(row)
            stats["unpacked_links"] = int(stats.get("unpacked_links") or 0) + 1
            m = _ensure_metric(source_metrics, str(row["source"]), adapter=str(row["platform"]))
            m["new_after_dedup"] = int(m.get("new_after_dedup") or 0) + 1
            added += 1
        return added

    async def _mark(cand: dict, status: str, **kw) -> None:
        store.mark(cand, status, **kw)

    def _reject(cand: dict, url: str, stage: str, reason: str, kind: str = "",
                counted: bool = True, title: str = "") -> None:
        if counted:
            stats["rejected"] += 1
        stats["errors"] = int(stats.get("errors") or 0) if stage in ("SCRAPE", "INSERT") else stats["errors"]
        _record_stage(stats, stage)
        rejected_log.append({"url": url, "stage": stage, "reason": reason})
        source_key = str(cand.get("source") or "unknown")
        m = _ensure_metric(source_metrics, source_key, adapter=str(cand.get("platform") or ""))
        if counted:
            m["rejected"] = int(m.get("rejected") or 0) + 1
        else:
            m["errors"] = int(m.get("errors") or 0) + 1
        meta = _merge_candidate_meta(cand, {})

    async def _unpack_hub(cand: dict, page: dict) -> int:
        url = str(cand.get("url") or "")
        links = list(dict.fromkeys((page.get("links") or []) + [p for p, _ in (page.get("link_pairs") or []) if p]))
        path = urlparse(url).path.lower()
        is_listing = bool(re.search(r"/(category|tag|page|archive)/|/category/?$|/feed/?$", path))
        stats["hubs_unpacked"] = int(stats.get("hubs_unpacked") or 0) + 1
        if url_utils.is_aggregator(url) and is_listing:
            posts = core.aggregator_post_links(url, links)
            return await _queue_unpacked(posts[:12], cand, "post")
        if url_utils.is_aggregator(url):
            cands = core.directory_official_links(url, links, max_links=10) \
                or core.same_domain_program_links(url, links, max_links=10)
        else:
            cands = core.same_domain_program_links(url, links, max_links=10) \
                or core.directory_official_links(url, links, max_links=10)
        return await _queue_unpacked(cands, cand, "link")

    async def _process_result(cand: dict, page: dict, result: dict | None) -> None:
        nonlocal approved_this_run
        url = str(cand.get("url") or page.get("url") or "")
        source_url = str((cand.get("meta") or {}).get("listing_url") or url)
        source_key = str(cand.get("source") or "unknown")
        metric = _ensure_metric(source_metrics, source_key, adapter=str(cand.get("platform") or ""))
        if not isinstance(result, dict):
            stats["vetted"] += 1
            stats["rejected"] += 1
            _record_stage(stats, "PARSE")
            metric["rejected"] = int(metric.get("rejected") or 0) + 1
            rejected_log.append({"url": url, "stage": "PARSE", "reason": "no valid JSON from vetter"})
            await _mark(cand, "error", stage="PARSE", reason="no valid JSON from vetter",
                        title=cand.get("title") or "", meta=_merge_candidate_meta(cand, {}))
            return
        # Vetter was called for this item.
        stats["vetted"] += 1
        if str(result.get("status") or "").upper() != "APPROVED":
            stage = result.get("stage") or "REJECTED"
            kind = result.get("kind") or ""
            reason = result.get("reason") or "unknown"
            stats["rejected"] += 1
            _record_stage(stats, stage)
            metric["rejected"] = int(metric.get("rejected") or 0) + 1
            rejected_log.append({"url": url, "stage": stage, "reason": reason})
            if kind == "DIRECTORY_HUB":
                await _unpack_hub(cand, page)
            await _mark(cand, "rejected", stage=stage, kind=kind, reason=reason,
                        title=cand.get("title") or "", meta=_merge_candidate_meta(cand, {}))
            return

        opp, schema_err = core.validate_opportunity(result.get("opportunity") or {})
        if schema_err or not opp:
            stats["rejected"] += 1
            _record_stage(stats, "SCHEMA")
            metric["rejected"] = int(metric.get("rejected") or 0) + 1
            rejected_log.append({"url": url, "stage": "SCHEMA", "reason": schema_err or "invalid opportunity"})
            core.log(f"  -> schema rejected: {schema_err}")
            await _mark(cand, "error", stage="SCHEMA", reason=schema_err or "invalid opportunity",
                        title=cand.get("title") or "", meta=_merge_candidate_meta(cand, {}))
            return
        opp["source_url"] = source_url
        opp["source_name"] = url_utils.host_of(source_url)
        page_text = page.get("text") or ""
        audit_result = quality.audit_opportunity(opp, page_text)
        opp = audit_result["opp"]
        gate = audit_result["gate"]
        # Eligibility/funding exclusions are re-checked after following the
        # organiser's official pages/app form; do not reject on a short listing
        # snippet before that deeper verification has run, EXCEPT keep the
        # rejection pending so timeouts/missing official pages enforce it.
        deferred_reject: tuple[str, str] | None = None
        if DEEP_EXTRACT_ENABLED and gate["reject_stage"] in ("INELIGIBLE_RESTRICTED", "INSUFFICIENT_FUNDING"):
            deferred_reject = (gate["reject_stage"], gate["reject_reason"] or gate["reject_stage"])
            gate = {**gate, "reject_stage": None, "reject_reason": None}
        if gate["reject_stage"]:
            stats["rejected"] += 1
            _record_stage(stats, gate["reject_stage"])
            metric["rejected"] = int(metric.get("rejected") or 0) + 1
            rejected_log.append({"url": url, "stage": gate["reject_stage"], "reason": gate["reject_reason"]})
            core.log(f"  -> cycle gate rejected: {gate['reject_reason']}")
            await _mark(cand, "rejected", stage=gate["reject_stage"],
                        kind="NOT_OPEN", reason=gate["reject_reason"],
                        title=opp.get("title"), meta=_merge_candidate_meta(cand, {}))
            return
        if gate.get("notes"):
            core.log("  -> quality notes: " + "; ".join(gate["notes"])[:180])
        dd = str(opp.get("deadline_date") or "").strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", dd) and dd < core.today_utc():
            stats["rejected"] += 1
            _record_stage(stats, "CLOSED")
            metric["rejected"] = int(metric.get("rejected") or 0) + 1
            rejected_log.append({"url": url, "stage": "CLOSED", "reason": f"deadline {dd} passed"})
            await _mark(cand, "rejected", stage="NOT_OPEN", kind="NOT_OPEN",
                        reason=f"deadline {dd} passed", title=opp.get("title"),
                        meta=_merge_candidate_meta(cand, {}))
            return
        page_links = list(dict.fromkeys((page.get("links") or []) + [p for p, _ in (page.get("link_pairs") or []) if p]))
        if url_utils.is_known_hub(opp.get("application_link") or ""):
            stats["rejected"] += 1
            _record_stage(stats, "RULE_0")
            metric["rejected"] = int(metric.get("rejected") or 0) + 1
            await _unpack_hub(cand, page)
            await _mark(cand, "rejected", stage="RULE_0", kind="DIRECTORY_HUB",
                        reason="vetted result resolves to known umbrella hub", title=opp.get("title"),
                        meta=_merge_candidate_meta(cand, {}))
            return
        app_link = opp.get("application_link") or url
        if url_utils.is_aggregator(app_link) or not str(app_link).startswith("http"):
            official = vetter.resolve_official(source_url, page_links)
            if official and not url_utils.is_aggregator(official) and not url_utils.is_known_hub(official):
                opp["application_link"] = official
                app_link = official
                core.log(f"  -> re-pointed application_link to {official[:80]}")
            else:
                stats["rejected"] += 1
                _record_stage(stats, "AGGREGATOR")
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                await _unpack_hub(cand, page)
                await _mark(cand, "rejected", stage="REJECTED", kind="DIRECTORY_HUB",
                            reason="application_link is an aggregator", title=opp.get("title"),
                            meta=_merge_candidate_meta(cand, {}))
                return
        if not core.application_link_supported(source_url, app_link, page_links):
            official = vetter.resolve_official(source_url, page_links)
            if official and not url_utils.is_aggregator(official) and not url_utils.is_known_hub(official) \
                    and core.application_link_supported(source_url, official, page_links):
                opp["application_link"] = official
                app_link = official
                core.log(f"  -> application_link not linked from source page; using {official[:80]}")
            else:
                stats["rejected"] += 1
                _record_stage(stats, "BAD_LINK")
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                await _mark(cand, "rejected", stage="BAD_LINK",
                            reason="application_link not supported by source page",
                            title=opp.get("title"), meta=_merge_candidate_meta(cand, {}))
                return
        inspection = await _inspect_app_link(app_link)
        if not inspection.get("ok"):
            official = vetter.resolve_official(source_url, page_links)
            alt_ok = False
            if official and not url_utils.is_aggregator(official) and not url_utils.is_known_hub(official) \
                    and core.application_link_supported(source_url, official, page_links):
                alt = await _inspect_app_link(official)
                if alt.get("ok"):
                    opp["application_link"] = official
                    app_link = official
                    inspection = alt
                    alt_ok = True
                    core.log(f"  -> dead application link replaced with {official[:80]}")
            if not alt_ok:
                stats["rejected"] += 1
                _record_stage(stats, "BAD_LINK")
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                rejected_log.append({"url": url, "stage": "BAD_LINK", "reason": f"dead application link: {app_link[:100]}"})
                await _mark(cand, "rejected", stage="BAD_LINK",
                            reason=f"dead application link: {inspection.get('error')}",
                            title=opp.get("title"), meta=_merge_candidate_meta(cand, {}))
                return
        final_url = str(inspection.get("final_url") or app_link)
        if final_url and final_url != app_link:
            if url_utils.is_aggregator(final_url) or url_utils.is_known_hub(final_url):
                stats["rejected"] += 1
                _record_stage(stats, "BAD_LINK")
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                await _mark(cand, "rejected", stage="BAD_LINK",
                            reason="application_link redirects to aggregator/hub", title=opp.get("title"),
                            meta=_merge_candidate_meta(cand, {}))
                return
            if url_utils.host_of(final_url) == url_utils.host_of(app_link) \
                    or core.application_link_supported(source_url, final_url, page_links):
                opp["application_link"] = final_url
        # Deep official-source pass: follow the organiser's FAQ / eligibility /
        # programme pages and the official application form, consolidate them,
        # then run a focused extraction for complete detail content. Bounded and
        # non-fatal: failures keep the candidate page as the source of truth.
        combined_text = page_text
        deep_sources: list[dict] = []
        deep_emails: list[str] = []
        if DEEP_EXTRACT_ENABLED:
            try:
                deep_ctx = await asyncio.wait_for(
                    deep_extract.collect_official_context(
                        fetcher,
                        base_url=str(page.get("url") or url),
                        base_text=page_text,
                        links=page_links,
                        link_pairs=page.get("link_pairs") or [],
                        app_url=str(opp.get("application_link") or app_link),
                        max_pages=DEEP_EXTRACT_PAGES,
                    ),
                    timeout=max(10.0, DEEP_EXTRACT_TIMEOUT_S),
                )
                deep_sources = deep_ctx.get("sources") or []
                deep_emails = deep_ctx.get("emails") or []
                combined_text = deep_ctx.get("combined_text") or page_text
                if deep_sources:
                    core.log(
                        f"  [deep] consolidated {len(deep_sources)} official page(s): "
                        + ", ".join(deep_extract._host(s.get("url", "")) for s in deep_sources[:4])
                    )
            except asyncio.TimeoutError:
                core.log("  [deep] official-page pass timed out; using listing page only")
            except Exception as exc:  # noqa: BLE001
                core.log(f"  [deep] official-page pass failed: {str(exc)[:100]}")

        if DEEP_EXTRACT_AI and combined_text and (deep_sources or deep_emails):
            try:
                ai_detail = await asyncio.wait_for(
                    asyncio.to_thread(
                        deep_extract.extract_with_ai, vetter, opp, combined_text, deep_sources
                    ),
                    timeout=max(15.0, DEEP_EXTRACT_TIMEOUT_S),
                )
                if ai_detail:
                    opp = deep_extract.merge_ai_detail(opp, ai_detail, sources=deep_sources)
                    core.log(
                        "  [deep] detail extracted: about=%d words benefits=%d activities=%d dates=%d notes=%d"
                        % (
                            len(str(opp.get("about") or "").split()),
                            len(opp.get("benefits") or []),
                            len(opp.get("activities") or []),
                            len(opp.get("key_dates") or []),
                            len(opp.get("notes") or []),
                        )
                    )
            except Exception as exc:  # noqa: BLE001
                core.log(f"  [deep] AI detail extraction skipped: {str(exc)[:100]}")
        if deep_emails and not opp.get("contact_email"):
            opp["contact_email"] = deep_emails[0]
        # Provider must be a real organisation from the verified official page,
        # never "Official Provider"/a listing-site name. If absent, derive it
        # from official site metadata/page title/text; otherwise the row is
        # held as draft (missing_provider) by the quality gate.
        if not enrichment.sanitize_provider_name(opp.get("organizer")):
            derived_provider = enrichment.extract_provider_name(
                site_name=str(page.get("site_name") or ""),
                page_title=str(page.get("title") or ""),
                page_text=combined_text or page_text,
                official_url=str(opp.get("application_link") or app_link),
                opportunity_title=str(opp.get("title") or ""),
            )
            if derived_provider:
                opp["organizer"] = derived_provider
        if deep_sources:
            ev_map = dict(opp.get("evidence") or {}) if isinstance(opp.get("evidence"), dict) else {}
            ev_map["sources"] = [
                {"url": s.get("url", ""), "title": s.get("title", "")} for s in deep_sources
            ]
            opp["evidence"] = ev_map
        if DEEP_EXTRACT_ENABLED and combined_text:
            # Re-verify evidence and eligibility/funding screening against ALL
            # official sources, not just the initial listing page.
            if not enrichment.sanitize_provider_name(opp.get("organizer")):
                derived_provider = enrichment.extract_provider_name(
                    site_name=str(page.get("site_name") or ""),
                    page_title=str(page.get("title") or ""),
                    page_text=combined_text,
                    official_url=str(opp.get("application_link") or app_link),
                    opportunity_title=str(opp.get("title") or ""),
                )
                if derived_provider:
                    opp["organizer"] = derived_provider
            audit_result = quality.audit_opportunity(opp, combined_text)
            opp = audit_result["opp"]
            gate = audit_result["gate"]
            if deferred_reject and not deep_sources:
                d_stage, d_reason = deferred_reject
                stats["rejected"] += 1
                _record_stage(stats, d_stage)
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                rejected_log.append({"url": url, "stage": d_stage, "reason": d_reason})
                core.log(f"  -> deferred screening rejected (no official sub-pages fetched): {d_reason}")
                await _mark(
                    cand, "rejected", stage=d_stage,
                    kind=d_stage, reason=d_reason,
                    title=opp.get("title"), meta=_merge_candidate_meta(cand, {}),
                )
                return
            if gate["reject_stage"]:
                stats["rejected"] += 1
                _record_stage(stats, gate["reject_stage"])
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                rejected_log.append({
                    "url": url, "stage": gate["reject_stage"], "reason": gate["reject_reason"],
                })
                core.log(f"  -> deep-screen rejected: {gate['reject_reason']}")
                await _mark(
                    cand, "rejected", stage=gate["reject_stage"],
                    kind=gate["reject_stage"], reason=gate["reject_reason"],
                    title=opp.get("title"), meta=_merge_candidate_meta(cand, {}),
                )
                return
            if gate.get("needs_review"):
                core.log("  -> held for review: " + "; ".join(gate.get("notes") or [])[:180])
            if deep_sources:
                page_text = combined_text
        # Final dedup safety net on vetted title / link / organizer.
        organizer = opp.get("organizer") or ""
        app_link = opp.get("application_link") or url
        dup = db_index.match(opp.get("title") or "", app_link, organizer)
        if dup is None and supabase is not None:
            try:
                if core.db_has_duplicate(supabase, opp.get("title") or "", app_link, organizer):
                    dup = {"reason": "db_duplicate"}
            except Exception:  # noqa: BLE001
                pass
        if dup is not None:
            stats["deduped"] += 1
            metric["deduped"] = int(metric.get("deduped") or 0) + 1
            core.log("  -> duplicate detected after vetting; skipping")
            _record_stage(stats, "DUPLICATE")
            await _mark(cand, "duplicate", stage="DUPLICATE",
                        reason=f"duplicate after vetting ({dup.get('reason')})", title=opp.get("title"),
                        meta=_merge_candidate_meta(cand, {}))
            return
        listing_url = str((cand.get("meta") or {}).get("listing_url") or "")
        # Same two-tier rule as the backlog/Admin review: website health,
        # verified social footprint, cancellation snippets and soft flags.
        site_info: dict = {}
        if SITE_CHECK_ENABLED:
            try:
                site_info = await asyncio.wait_for(
                    asyncio.to_thread(
                        site_checks.analyze_site,
                        opp,
                        source_url=source_url,
                        extra_links=list(dict.fromkeys(page_links + [listing_url])),
                        fetched_text=page_text,
                        check_social=True,
                        check_cancellation=True,
                        max_social_checks=3,
                        max_announcement_checks=2,
                        timeout=(5, 8),
                    ),
                    timeout=max(8.0, SITE_CHECK_TIMEOUT_S),
                )
            except Exception as exc:  # noqa: BLE001
                core.log(f"  [site] check failed/non-fatal: {str(exc)[:100]}")
                site_info = {}
        policy_flags = quality.assess_publication_flags(
            opp,
            page_text,
            links=page_links,
            source=str(cand.get("source") or ""),
            listing_url=listing_url,
            source_url=source_url,
            site_check=site_info,
            homepage_text=site_info.get("homepage_text") or "",
            contact_text=site_info.get("contact_text") or "",
            combined_text=site_info.get("combined_text") or page_text,
            social_check=site_info.get("social") or {},
            cancellation_hits=site_info.get("cancellation_hits") or [],
        )
        # If the old full_ride flag cannot be substantiated by the page,
        # correct it instead of blocking an otherwise clean opportunity.
        if "full_ride_unverified" in (policy_flags.get("warnings") or []):
            opp["full_ride"] = False
            opp["title"] = quality.format_value_led_title(
                str(opp.get("title") or ""), {**opp, "full_ride": False}
            )
            policy_flags = quality.assess_publication_flags(
                opp,
                page_text,
                links=page_links,
                source=str(cand.get("source") or ""),
                listing_url=listing_url,
                source_url=source_url,
                site_check=site_info,
                homepage_text=site_info.get("homepage_text") or "",
                contact_text=site_info.get("contact_text") or "",
                combined_text=site_info.get("combined_text") or page_text,
                social_check=site_info.get("social") or {},
                cancellation_hits=site_info.get("cancellation_hits") or [],
            )
        would_publish = bool(core.should_publish_final(opp, flags=policy_flags))
        needs_audit = False
        force_draft = False
        audited_now = False
        audit_verdict = None
        draft_reason_override = ""
        if AUDIT_MODE == "hot":
            priority = core.compute_priority(opp)
            if would_publish and (opp.get("full_ride") or priority >= 85):
                try:
                    audit = await asyncio.wait_for(asyncio.to_thread(
                        vetter.audit_one, source_url, page_text, opp, page_links
                    ), max(10.0, deadline - time.monotonic()))
                except Exception as exc:  # noqa: BLE001
                    core.log(f"  -> hot audit unavailable ({str(exc)[:60]}); deterministic rule applies")
                    audit = None
                if audit and audit.get("verdict") == "REJECTED":
                    # Hot audit is optional; only hold with its reason for review.
                    audited_now = True
                    audit_verdict = "REJECTED"
                    force_draft = True
                    draft_reason_override = str(audit.get("reason") or "second audit rejected")[:300]
                elif audit and audit.get("verdict") == "APPROVED":
                    audited_now = True
                    audit_verdict = "APPROVED"
                    if isinstance(audit.get("corrections"), dict):
                        opp = _apply_corrections(opp, audit["corrections"], page_text)
                    policy_flags = quality.assess_publication_flags(
                        opp,
                        page_text,
                        links=page_links,
                        source=str(cand.get("source") or ""),
                        listing_url=listing_url,
                        source_url=source_url,
                        site_check=site_info,
                        homepage_text=site_info.get("homepage_text") or "",
                        contact_text=site_info.get("contact_text") or "",
                        combined_text=site_info.get("combined_text") or page_text,
                        social_check=site_info.get("social") or {},
                        cancellation_hits=site_info.get("cancellation_hits") or [],
                        llm_signals=audit.get("skepticism"),
                    )
                    would_publish = bool(
                        core.should_publish_final(opp, flags=policy_flags, audit_verdict="APPROVED")
                    )
        # Build the Admin-visible review metadata before insert (stored in
        # evidence.review; no schema migration needed).
        review_status = "draft" if force_draft else str(policy_flags.get("status") or "draft")
        review = quality.build_review_metadata(
            policy_flags,
            status=review_status,
            reason_override=draft_reason_override or None,
        )
        if draft_reason_override and not review.get("draft_reasons"):
            review["draft_reasons"] = ["audit_hold"]
        opp_evidence = dict(opp.get("evidence") or {}) if isinstance(opp.get("evidence"), dict) else {}
        opp_evidence["review"] = review
        opp["evidence"] = opp_evidence
        signals = {
            "hard_flags": policy_flags.get("hard_flags") or [],
            "soft_flags": policy_flags.get("soft_flags") or [],
            "policy_flags": policy_flags.get("policy_flags") or [],
            "draft_reasons": review.get("draft_reasons") or [],
            "cancellation": policy_flags.get("cancellation") or {},
            "website": policy_flags.get("website") or {},
            "social": policy_flags.get("social") or {},
        }
        # Attach structured detail content + official/source media before insert
        # (also in dry-run so the enriched record is visible in simulation).
        # When the media pipeline owns pictures, do not let the legacy single-tag
        # asset heuristic write unvalidated (possibly listing-site) media URLs.
        use_legacy_assets = (not MEDIA_ENABLED) or bool(args.dry_run)
        source_assets = {
            "image": (page.get("image") or "") if use_legacy_assets else "",
            "image_alt": (page.get("image_alt") or "") if use_legacy_assets else "",
            "logo": (page.get("logo") or "") if use_legacy_assets else "",
        }
        official_assets = {
            "image": (inspection.get("image") or "") if use_legacy_assets else "",
            "image_alt": (inspection.get("image_alt") or "") if use_legacy_assets else "",
            "logo": (inspection.get("logo") or "") if use_legacy_assets else "",
        }
        opp = enrichment.apply_detail_enrichment(
            opp,
            source_assets=source_assets,
            official_assets=official_assets,
            page_text=page_text,
        )
        # Official imagery pipeline: opportunity OG/hero (headless render when
        # needed) -> host homepage -> clean logo_card (no stock/web search).
        # Runs before insert so the new row carries its picture from day one;
        # bounded timeout and never blocks/fails the insert on media errors.
        if MEDIA_ENABLED and MEDIA_ON_INGEST and not args.dry_run:
            try:
                resolution = await asyncio.wait_for(
                    asyncio.to_thread(_resolve_media_sync, opp, inspection),
                    timeout=MEDIA_TIMEOUT_S,
                )
                opp = media_pipeline.apply_media_fields(opp, resolution.fields)
                rep = resolution.report or {}
                tier = str(rep.get("tier") or rep.get("image_source") or "unknown")
                stats.setdefault("_media_tiers", Counter())[tier] += 1
                core.log(
                    f"  [media] tier={tier} source={rep.get('image_source') or '-'} "
                    f"logo={rep.get('logo_source') or '-'} "
                    f"final={rep.get('final_width')}x{rep.get('final_height')} "
                    f"{rep.get('format') or ''} {rep.get('bytes') or 0}B"
                    + (f" :: {'; '.join(rep.get('notes') or [])[:100]}" if rep.get("notes") else "")
                )
            except asyncio.TimeoutError:
                stats.setdefault("_media_tiers", Counter())["timeout"] += 1
                opp = media_pipeline.apply_media_fields(opp, {
                    "image_url": "", "image_source": "", "image_alt": "",
                    "image_status": "fallback",
                    "image_checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "image_variants": {}, "organizer_logo_url": "", "logo_source": "",
                })
                core.log(f"  [media] skipped: timeout after {MEDIA_TIMEOUT_S:.0f}s (UI fallback applies)")
            except Exception as exc:  # noqa: BLE001
                stats.setdefault("_media_tiers", Counter())["error"] += 1
                opp = media_pipeline.apply_media_fields(opp, {
                    "image_url": "", "image_source": "", "image_alt": "",
                    "image_status": "fallback",
                    "image_checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "image_variants": {}, "organizer_logo_url": "", "logo_source": "",
                })
                core.log(f"  [media] skipped: {str(exc)[:100]} (UI fallback applies)")
        # When DROP_FAILED_DRAFTS=1 (self-sustaining mode), do not insert
        # opportunities that failed publication gates into Supabase as drafts.
        if DROP_FAILED_DRAFTS and (force_draft or not would_publish):
            drop_reasons = list(review.get("draft_reasons") or [])
            if draft_reason_override and draft_reason_override not in drop_reasons:
                drop_reasons.append(draft_reason_override)
            drop_reason = ", ".join(str(r) for r in drop_reasons)[:300] or "failed publication gates"
            stats["rejected"] += 1
            metric["rejected"] = int(metric.get("rejected") or 0) + 1
            _record_stage(stats, "POLICY_HOLD")
            rejected_log.append({"url": url, "stage": "POLICY_HOLD", "reason": drop_reason[:200]})
            core.log(f"  -> dropped (no draft queue: {drop_reason[:120]}) {str(opp.get('title'))[:70]}")
            await _mark(
                cand, "rejected", stage="POLICY_HOLD", reason=drop_reason[:400],
                title=opp.get("title"), meta=_merge_candidate_meta(cand, {}),
            )
            return
        # Insert (or simulate in dry-run).
        opp_id = None
        if args.dry_run:
            opp_id = None
            published_sim = bool(would_publish) and not force_draft
            opp["published"] = published_sim
        else:
            try:
                opp_id = core.insert_opportunity(
                    supabase, opp, force_draft=force_draft, publish_decision=would_publish
                )
            except core.DuplicateOpportunity:
                stats["deduped"] += 1
                _record_stage(stats, "DUPLICATE")
                await _mark(cand, "duplicate", stage="DUPLICATE", reason="dedup key race",
                            title=opp.get("title"), meta=_merge_candidate_meta(cand, {}))
                return
            except Exception as exc:  # noqa: BLE001
                stats["errors"] = int(stats.get("errors") or 0) + 1
                metric["errors"] = int(metric.get("errors") or 0) + 1
                _record_stage(stats, "INSERT")
                rejected_log.append({"url": url, "stage": "INSERT", "reason": str(exc)[:200]})
                await _mark(cand, "error", stage="INSERT", reason=str(exc)[:400],
                            title=opp.get("title"), meta=_merge_candidate_meta(cand, {}))
                return
        n_sessions = 0
        if not args.dry_run and opp_id:
            try:
                n_sessions = core.insert_info_sessions(supabase, opp_id, result.get("info_sessions"))
            except Exception as exc:  # noqa: BLE001
                core.log(f"  -> info sessions insert failed: {str(exc)[:80]}")
        else:
            n_sessions = len(result.get("info_sessions") or []) if isinstance(result.get("info_sessions"), list) else 0
        stats["sessions_added"] += n_sessions
        stats["approved"] += 1
        approved_this_run += 1
        metric["approved"] = int(metric.get("approved") or 0) + 1
        published_now = bool(opp.get("published")) if args.dry_run else not force_draft and would_publish
        if published_now:
            stats["published"] += 1
        else:
            stats["drafts"] += 1
        draft_reasons = list(review.get("draft_reasons") or [])
        soft_flags = list(review.get("soft_flags") or [])
        hard_flags = list(review.get("hard_flags") or [])
        draft_reason = ",".join(draft_reasons) if not published_now else ""
        meta = _merge_candidate_meta(cand, {
            "needs_audit": bool(needs_audit),
            "audited": bool(audited_now or not needs_audit),
            "would_publish": bool(published_now),
            "soft_flags": soft_flags,
            "hard_flags": hard_flags,
            "draft_reasons": draft_reasons,
            "review": review,
            "skepticism": signals,
            "skepticism_score": len(soft_flags) + len(hard_flags),
            "skeptical_signals": hard_flags + soft_flags,
            "audit_verdict": audit_verdict or (cand.get("meta") or {}).get("audit_verdict"),
            "draft_reason": draft_reason,
            "approved_at": _utcnow().isoformat(),
        })
        await _mark(cand, "approved", title=opp.get("title"), opportunity_id=opp_id, meta=meta)
        row_for_index = {
            "id": opp_id or f"dry-run-{stats['approved']}",
            "title": opp.get("title"), "organizer": opp.get("organizer") or organizer,
            "application_link": opp.get("application_link") or url,
            "program_key": opp.get("program_key") or "",
            "deadline_date": opp.get("deadline_date"), "published": published_now,
        }
        existing.append(row_for_index)
        db_index.add_row(row_for_index)
        core.log(
            f"  -> {'[DRY-RUN] would add' if args.dry_run else 'ADDED'} opportunity "
            f"{opp_id or '(simulated)'} ({'published' if published_now else 'draft'}) "
            f"+{n_sessions} session(s)"
            + (f" :: {opp.get('title')[:70]}" if opp.get("title") else "")
        )

    while idx < len(queue):
        if limit is not None and approved_this_run >= limit:
            stats["stop_reason"] = "target_reached"
            break
        if idx >= safety_cap:
            stats["stop_reason"] = "safety_cap"
            core.log(f"Vetting: safety cap {safety_cap} candidates reached")
            break
        if time.monotonic() >= deadline - 5:
            stats["stop_reason"] = "time_limit"
            core.log("Vetting: time limit reached")
            break
        if not vetter.available():
            wait_s = vetter.soonest_cooldown_seconds() if hasattr(vetter, "soonest_cooldown_seconds") else None
            if (
                wait_s is not None
                and wait_s <= 90.0
                and cooldown_waits < 2
                and time.monotonic() + wait_s < deadline - 30
            ):
                cooldown_waits += 1
                sleep_s = max(1.0, min(wait_s + 1.0, 90.0))
                core.log(
                    f"Vetting: all AI models cooling down; waiting {sleep_s:.0f}s "
                    f"(retry {cooldown_waits}/2)"
                )
                await asyncio.sleep(sleep_s)
                if not vetter.available():
                    stats["stop_reason"] = "ai_cooldown"
                    core.log("Vetting: models still cooling down; leaving queue for next run")
                    break
            else:
                stats["stop_reason"] = "ai_cooldown"
                core.log("Vetting: all AI models are cooling down; leaving queue for next run")
                break
        cooldown_waits = 0
        # Collect one page-fetch batch (decoupled from LLM batch size so slow
        # pages do not starve concurrent fetching).
        raw_batch: list[dict] = []
        while len(raw_batch) < FETCH_BATCH_SIZE and idx < len(queue):
            cand = queue[idx]
            idx += 1
            nu = url_utils.normalize_url(str(cand.get("url") or ""))
            if not nu or nu in processed_urls:
                continue
            processed_urls.add(nu)
            raw_batch.append(cand)
        if not raw_batch:
            break
        t_fetch = time.monotonic()
        pages = await asyncio.gather(*(fetch_candidate_page(fetcher, c) for c in raw_batch))
        stats["pages_fetched"] = int(stats.get("pages_fetched") or 0) + sum(
            0 if p.get("from_stored") else 1 for p in pages
        )
        stats["pages_from_stored"] = int(stats.get("pages_from_stored") or 0) + sum(
            1 if p.get("from_stored") else 0 for p in pages
        )
        vet_items: list[dict] = []
        cand_pages: dict[str, tuple[dict, dict]] = {}
        for cand, page in zip(raw_batch, pages):
            url = str(cand.get("url") or "")
            source_key = str(cand.get("source") or "unknown")
            metric = _ensure_metric(source_metrics, source_key, adapter=str(cand.get("platform") or ""))
            if page.get("error") or not (page.get("text") or "").strip():
                stats["errors"] = int(stats.get("errors") or 0) + 1
                metric["errors"] = int(metric.get("errors") or 0) + 1
                _record_stage(stats, "SCRAPE")
                rejected_log.append({"url": url, "stage": "SCRAPE", "reason": str(page.get("error") or "empty")})
                await _mark(cand, "error", stage="SCRAPE", reason=str(page.get("error") or "empty"),
                            title=cand.get("title") or "", meta=_merge_candidate_meta(cand, {}))
                continue
            final_url = str(page.get("url") or url)
            title = str(page.get("title") or cand.get("title") or "")
            text = str(page.get("text") or "")
            # Aggregators are discovery-only: never use their body text,
            # images, flyers or logos. Resolve outbound official links/posts.
            if url_utils.is_aggregator(url) or url_utils.is_aggregator(final_url):
                path_low = urlparse(url).path.lower()
                is_listing = bool(re.search(
                    r"/(category|tag|page|archive)/|/category/?$|/feed/?$", path_low
                ))
                unpacked = 0
                if is_listing:
                    unpacked = await _unpack_hub(cand, page)
                    reason = f"aggregator listing unpacked into {unpacked} post link(s)"
                else:
                    all_links = list(dict.fromkeys(
                        list(page.get("links") or [])
                        + [p for p, _ in (page.get("link_pairs") or []) if p]
                    ))
                    official = url_utils.resolve_official_link(url, all_links)
                    if official:
                        unpacked = await _queue_unpacked([official], cand, "official_link")
                    reason = (
                        f"aggregator post re-queued official source ({official[:100]})"
                        if official and unpacked else
                        "aggregator post had no usable official outbound URL"
                    )
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                stats["rejected"] += 1
                _record_stage(stats, "AGGREGATOR")
                await _mark(
                    cand, "rejected", stage="AGGREGATOR", kind="DIRECTORY_HUB",
                    reason=reason[:400], title=title,
                    meta=_merge_candidate_meta(cand, {"aggregator_links_unpacked": unpacked}),
                )
                core.log(
                    f"  -> AGGREGATOR {url_utils.host_of(url)}: discarded listing content; "
                    + (f"queued {unpacked} official/link candidate(s)" if unpacked else "no official link found")
                )
                continue
            # Dedup after fetch, before any LLM call.
            nfinal = url_utils.normalize_url(final_url)
            ncur = url_utils.normalize_url(url)
            watched = bool((cand.get("meta") or {}).get("recheck_existing")) or source_key.startswith("source:") or source_key == "official"
            match = db_index.match(title, final_url, "") or db_index.match(title, url, "")
            if match is None and nfinal != ncur:
                match = db_index.match(title, final_url, "")
            if match is None and nfinal in run_seen_urls:
                match = {"reason": "url_run", "id": None}
            if match is None and title:
                nt = url_utils.normalize_title(title)
                if any(nt == nt2 for nt2, _ in run_seen_titles):
                    match = {"reason": "title_run", "id": None}
            if match is not None:
                if watched and match.get("id"):
                    try:
                        sessions = await asyncio.wait_for(
                            asyncio.to_thread(vetter.extract_sessions, url, text), 90.0
                        )
                    except Exception as exc:  # noqa: BLE001
                        core.log(f"  session extraction error: {str(exc)[:80]}")
                        sessions = []
                    n_new = 0
                    if sessions:
                        if args.dry_run:
                            n_new = len(sessions)
                        else:
                            try:
                                n_new = core.insert_new_sessions(supabase, match["id"], sessions)
                            except Exception:  # noqa: BLE001
                                n_new = 0
                    stats["sessions_added"] += n_new
                    if n_new:
                        core.log(f"  -> {n_new} new info session(s) for existing opportunity {match['id']}")
                stats["deduped"] += 1
                metric["deduped"] = int(metric.get("deduped") or 0) + 1
                _record_stage(stats, "DUPLICATE")
                await _mark(cand, "duplicate", stage="EXISTING" if watched else "DUPLICATE",
                            reason=f"existing opportunity ({match.get('reason')})", title=title,
                            meta=_merge_candidate_meta(cand, {}))
                continue
            # Hub / aggregator / roundup unpack (no LLM call).
            if url_utils.is_known_hub(final_url) or url_utils.is_known_hub(url) \
                    or url_utils.is_aggregator(final_url) or url_utils.is_aggregator(url) \
                    or core.looks_like_roundup(title, text):
                uploaded = await _unpack_hub(cand, page)
                stats["rejected"] += 1
                metric["rejected"] = int(metric.get("rejected") or 0) + 1
                _record_stage(stats, "RULE_0")
                rejected_log.append({"url": url, "stage": "RULE_0", "reason": f"hub/aggregator unpacked ({uploaded} links)"})
                await _mark(cand, "rejected", stage="RULE_0", kind="DIRECTORY_HUB",
                            reason=f"hub/aggregator unpacked into {uploaded} link(s)", title=title,
                            meta=_merge_candidate_meta(cand, {}))
                core.log(f"  -> HUB/AGGREGATOR: queued {uploaded} link(s); not vetting hub")
                continue
            if len(text.strip()) < 100:
                stats["errors"] = int(stats.get("errors") or 0) + 1
                metric["errors"] = int(metric.get("errors") or 0) + 1
                _record_stage(stats, "SCRAPE")
                await _mark(cand, "error", stage="SCRAPE", reason="thin page text",
                            title=title, meta=_merge_candidate_meta(cand, {}))
                continue
            run_seen_urls.add(normalize_url_safe(final_url))
            if title:
                run_seen_titles.append((url_utils.normalize_title(title), title))
            vid = str(len(vet_items))
            vet_items.append({"id": vid, "url": final_url, "text": text})
            cand_pages[vid] = (cand, page)
        if not vet_items:
            continue
        t_triage = time.monotonic()
        triage_dropped = 0
        if TRIAGE_ENABLED and hasattr(vetter, "triage_batch") and len(vet_items) >= 3:
            try:
                triage_map = await asyncio.to_thread(vetter.triage_batch, vet_items)
            except Exception as exc:  # noqa: BLE001
                core.log(f"  [triage] error ({str(exc)[:80]}); failing open")
                triage_map = {}
            kept_items: list[dict] = []
            for it in vet_items:
                vid = str(it["id"])
                tv = triage_map.get(vid) if isinstance(triage_map, dict) else None
                if isinstance(tv, dict) and tv.get("keep") is False:
                    cand_t, page_t = cand_pages.pop(vid)
                    t_stage = str(tv.get("stage") or "RULE_0")
                    t_kind = str(tv.get("kind") or "")
                    t_reason = str(tv.get("reason") or "filtered in stage-A triage")
                    t_url = str(cand_t.get("url") or page_t.get("url") or "")
                    t_src = str(cand_t.get("source") or "unknown")
                    t_metric = _ensure_metric(source_metrics, t_src, adapter=str(cand_t.get("platform") or ""))
                    stats["vetted"] += 1
                    stats["rejected"] += 1
                    triage_dropped += 1
                    _record_stage(stats, t_stage)
                    t_metric["rejected"] = int(t_metric.get("rejected") or 0) + 1
                    rejected_log.append({"url": t_url, "stage": t_stage, "reason": f"[triage] {t_reason}"})
                    if t_kind == "DIRECTORY_HUB":
                        await _unpack_hub(cand_t, page_t)
                    await _mark(
                        cand_t, "rejected", stage=t_stage, kind=t_kind,
                        reason=f"[triage] {t_reason}",
                        title=cand_t.get("title") or page_t.get("title") or "",
                        meta=_merge_candidate_meta(cand_t, {}),
                    )
                else:
                    kept_items.append(it)
            if triage_dropped:
                core.log(
                    f"  [triage] dropped {triage_dropped}/{len(vet_items)} obvious junk page(s) "
                    f"in {time.monotonic() - t_triage:.1f}s; advancing {len(kept_items)}"
                )
            vet_items = kept_items
        if not vet_items:
            continue
        t_vet = time.monotonic()
        try:
            results = await asyncio.to_thread(vetter.vet_batch, vet_items)
        except VetterUnavailable as exc:
            core.log(f"Vetting: AI unavailable/cooldown ({str(exc)[:80]}); stopping and leaving queue queued")
            stats["stop_reason"] = "ai_cooldown"
            break
        except Exception as exc:  # noqa: BLE001
            core.log(f"Vetting: batch error ({str(exc)[:100]}); leaving queue for next run")
            stats["errors"] = int(stats.get("errors") or 0) + 1
            stats["stop_reason"] = "ai_error"
            # Mark candidates error? No: transient batch error -> leave queued.
            break
        core.log(
            f"  [batch] fetched {len(raw_batch)} page(s) in {time.monotonic() - t_fetch:.1f}s; "
            f"vetted {len(vet_items)} in {time.monotonic() - t_vet:.1f}s"
        )
        enrich_sem = asyncio.Semaphore(ENRICH_CONCURRENCY)

        async def _run_process(cand_item: dict, page_item: dict, res_item: dict | None) -> None:
            async with enrich_sem:
                if limit is not None and approved_this_run >= limit:
                    return
                try:
                    await _process_result(cand_item, page_item, res_item)
                except Exception as exc:  # noqa: BLE001
                    stats["errors"] = int(stats.get("errors") or 0) + 1
                    core.log(
                        f"  [process] unexpected error on {str(cand_item.get('url') or '')[:80]}: "
                        f"{type(exc).__name__}: {str(exc)[:180]}"
                    )

        to_process = [
            (cand, page, results[vid])
            for vid, (cand, page) in cand_pages.items()
            if vid in results
        ]
        if to_process:
            await asyncio.gather(*(_run_process(c, p, r) for c, p, r in to_process))
        vetted_since_check += len(vet_items)
        if limit is not None and approved_this_run >= limit:
            stats["stop_reason"] = "target_reached"
            break

    stats["rejected_log"] = rejected_log[:50]
    stats["hubs_unpacked"] = int(stats.get("hubs_unpacked") or 0)
    stats["unpacked_links"] = int(stats.get("unpacked_links") or 0)


def normalize_url_safe(url: str) -> str:
    return url_utils.normalize_url(url)


def _apply_corrections(opp: dict, corrections: dict, page_text: str) -> dict:
    """Apply safe flat field corrections from the Groq auditor."""
    protected = {
        "published", "dedup_key", "program_key", "evidence", "source_url", "source_name",
        "verified_at", "last_checked_at", "next_recheck_at",
    }
    patch = {k: v for k, v in (corrections or {}).items() if k in core.OPP_COLUMNS and k not in protected}
    if not patch:
        return opp
    merged = dict(opp)
    merged.update(patch)
    try:
        new_opp, err = core.validate_opportunity(merged)
        if err or not new_opp:
            return opp
        new_opp["source_url"] = opp.get("source_url") or ""
        new_opp["source_name"] = opp.get("source_name") or ""
        new_opp["evidence"] = opp.get("evidence") or {}
        audit_result = quality.audit_opportunity(new_opp, page_text)
        if audit_result["gate"].get("reject_stage"):
            return opp
        return audit_result["opp"]
    except Exception:  # noqa: BLE001
        return opp


# ------------------------------------------------------------------ audit stage
async def run_audit(
    args, supabase, store: CandidateStore, vetter: Vetter | None, fetcher: AsyncFetcher,
    stats: dict, deadline: float,
) -> None:
    if supabase is None:
        core.log("Audit: no Supabase client configured")
        stats["stop_reason"] = "no_supabase"
        return
    if not store.available:
        core.log("Audit: scrape_candidates table not available; nothing to audit")
        stats["stop_reason"] = "no_queue_table"
        return
    limit = args.limit or 100
    pending: list[dict] = []
    if vetter is not None and vetter.available():
        pending = store.load_pending_audit(limit=limit)
    reconsider = []
    if getattr(args, "reconsider_drafts", False):
        reconsider = store.load_audited_drafts(limit=limit)
    core.log(
        f"Audit: {len(pending)} candidate(s) awaiting final LLM audit; "
        f"{len(reconsider)} previously audited draft(s) to reconsider"
    )
    if not pending and not reconsider:
        missing_ai = vetter is None or not vetter.available()
        stats["stop_reason"] = "ai_cooldown" if missing_ai else "queue_exhausted"
        if missing_ai:
            core.log("Audit: no AI provider available for pending audit")
        return
    if pending and (vetter is None or not vetter.available()):
        core.log("Audit: AI unavailable; pending rows left for next run")

    # Load corresponding opportunity rows in chunks.
    all_recs: list[tuple[str, dict]] = [("pending", r) for r in pending] + [
        ("reconsider", r) for r in reconsider
    ]
    opp_ids = list(dict.fromkeys(
        str(r.get("opportunity_id")) for _, r in all_recs if r.get("opportunity_id")
    ))
    opp_by_id: dict[str, dict] = {}
    for i in range(0, len(opp_ids), 100):
        chunk = opp_ids[i:i + 100]
        try:
            res = supabase.table("opportunities").select("*").in_("id", chunk).execute()
            for row in (res.data or []):
                opp_by_id[str(row.get("id"))] = row
        except Exception as exc:  # noqa: BLE001
            core.log(f"Audit: could not load opportunities: {str(exc)[:100]}")
            return

    seen_opps: set[str] = set()
    reconsider_work: list[tuple[dict, dict]] = []
    pending_work: list[tuple[dict, dict]] = []
    for kind, rec in all_recs:
        oid = str(rec.get("opportunity_id") or "")
        opp = opp_by_id.get(oid)
        if not oid or not opp or oid in seen_opps:
            continue
        if kind == "reconsider" and opp.get("published"):
            continue
        seen_opps.add(oid)
        (reconsider_work if kind == "reconsider" else pending_work).append((rec, opp))
    core.log(
        f"Audit: live rows — reconsider={len(reconsider_work)}, pending_llm={len(pending_work)}"
    )

    async def _get_text(rec: dict, opp: dict, *, use_stored_only: bool = False):
        meta = dict(rec.get("meta") or {})
        links = [str(u) for u in (meta.get("page_links") or []) if isinstance(u, str)]
        cand = {
            "url": rec.get("url") or opp.get("source_url") or opp.get("application_link") or "",
            "title": rec.get("title") or opp.get("title") or "",
            "text": rec.get("text") or "",
            "meta": meta,
            "platform": rec.get("platform") or "",
        }
        text = str(cand.get("text") or "")
        if text and len(text.strip()) >= 120 and (
            use_stored_only or meta.get("content_complete")
        ):
            return rec, opp, text, links
        if use_stored_only and text.strip():
            return rec, opp, text, links
        page = await fetch_candidate_page(
            fetcher, {**cand, "meta": {**meta, "content_complete": False}}
        )
        text = page.get("text") or text or ""
        if page.get("links"):
            links = list(dict.fromkeys(links + [str(u) for u in page["links"] if isinstance(u, str)]))
        return rec, opp, text, links

    def _publish_patch(opp_new: dict, opp_old: dict, now: datetime.datetime) -> dict:
        title_state = {
            **opp_old,
            **{
                k: opp_new[k]
                for k in ("award", "full_ride", "tags")
                if k in opp_new
            },
        }
        return {
            "published": True,
            "status": "published",
            "draft_reason": "",
            "title": quality.format_value_led_title(
                opp_old.get("title") or opp_new.get("title") or "", title_state
            ),
            "verified_at": now.isoformat(),
            "last_checked_at": now.isoformat(),
            "next_recheck_at": (
                now + datetime.timedelta(
                    days=7 if str(opp_new.get("deadline_status") or "").lower() == "rolling" else 14
                )
            ).isoformat(),
            "match": opp_new.get("match"),
            "eligibility": opp_new.get("eligibility"),
            "evidence": opp_new.get("evidence"),
            "deadline": opp_new.get("deadline") or opp_old.get("deadline") or "",
            "deadline_date": opp_new.get("deadline_date"),
            "deadline_status": opp_new.get("deadline_status") or opp_old.get("deadline_status") or "",
            "award": opp_new.get("award") or opp_old.get("award") or "",
            "summary": opp_new.get("summary") or opp_old.get("summary") or "",
            "full_ride": bool(opp_new.get("full_ride")),
            "fly_in": bool(opp_new.get("fly_in")),
        }

    def _apply_decision(rec: dict, opp: dict, opp_new: dict, text: str, links: list[str],
                        *, audit_verdict: str, llm_signals, audit_reason: str,
                        allow_publish: bool = True) -> None:
        now = _utcnow()
        meta = dict(rec.get("meta") or {})
        listing_url = str((rec.get("meta") or {}).get("listing_url") or "")
        source_url = str(opp_new.get("source_url") or opp.get("source_url") or "")
        try:
            site_info = site_checks.analyze_site(
                opp_new,
                source_url=source_url,
                extra_links=links,
                fetched_text=text,
                stored_text=text,
                check_social=True,
                check_cancellation=True,
                max_social_checks=3,
                max_announcement_checks=2,
                timeout=(5, 8),
            )
        except Exception:  # noqa: BLE001
            site_info = {}
        flags = quality.assess_publication_flags(
            opp_new, text, links=links, source=str(rec.get("source") or ""),
            listing_url=listing_url, source_url=source_url, site_check=site_info,
            homepage_text=site_info.get("homepage_text") or "",
            contact_text=site_info.get("contact_text") or "",
            combined_text=site_info.get("combined_text") or text,
            social_check=site_info.get("social") or {},
            cancellation_hits=site_info.get("cancellation_hits") or [],
            llm_signals=llm_signals,
        )
        if "full_ride_unverified" in (flags.get("warnings") or []):
            opp_new["full_ride"] = False
            opp_new["title"] = quality.format_value_led_title(
                str(opp_new.get("title") or ""), {**opp_new, "full_ride": False}
            )
            flags = quality.assess_publication_flags(
                opp_new, text, links=links, source=str(rec.get("source") or ""),
                listing_url=listing_url, source_url=source_url, site_check=site_info,
                homepage_text=site_info.get("homepage_text") or "",
                contact_text=site_info.get("contact_text") or "",
                combined_text=site_info.get("combined_text") or text,
                social_check=site_info.get("social") or {},
                cancellation_hits=site_info.get("cancellation_hits") or [],
            )
        opp_new["match"] = core.compute_priority(opp_new)
        can_publish = bool(
            allow_publish and core.should_publish_final(opp_new, flags=flags, audit_verdict=audit_verdict)
        )
        review = quality.build_review_metadata(
            flags, status="live" if can_publish else "draft"
        )
        opp_new["evidence"] = {
            **(opp_new.get("evidence") or {}),
            "review": review,
        }
        draft_reason = ",".join(review.get("draft_reasons") or []) if not can_publish else ""
        meta.update({
            "needs_audit": False,
            "audited": True,
            "audit_verdict": audit_verdict,
            "audit_reason": str(audit_reason or "")[:300],
            "audited_at": now.isoformat(),
            "hard_flags": review.get("hard_flags") or [],
            "soft_flags": review.get("soft_flags") or [],
            "policy_flags": review.get("policy_flags") or [],
            "draft_reasons": review.get("draft_reasons") or [],
            "review": review,
            "skepticism": flags,
            "llm_skepticism": llm_signals if isinstance(llm_signals, (dict, list)) else {},
            "skepticism_score": len(review.get("hard_flags") or []) + len(review.get("soft_flags") or []),
            "skeptical_signals": (review.get("hard_flags") or []) + (review.get("soft_flags") or []),
            "draft_reason": draft_reason,
        })
        if can_publish:
            stats["published"] = int(stats.get("published") or 0) + 1
            if not args.dry_run:
                patch = _publish_patch(opp_new, opp, now)
                try:
                    supabase.table("opportunities").update(patch).eq("id", str(rec.get("opportunity_id"))).execute()
                except Exception as exc:  # noqa: BLE001
                    core.log(f"Audit: publish update failed: {str(exc)[:80]}")
            core.log(f"Audit: APPROVED + published {str(opp_new.get('title'))[:70]}")
        else:
            if DROP_FAILED_DRAFTS:
                stats["rejected"] = int(stats.get("rejected") or 0) + 1
                archived_review = {
                    **(opp_new.get("evidence") or {}).get("review", {}),
                    "status": "archived",
                    "draft_reasons": list(review.get("draft_reasons") or ["failed_publish_gate"]),
                    "explanation": f"Auto-archived: failed publish gate ({draft_reason or 'policy'})"[:500],
                }
                opp_new["evidence"] = {
                    **(opp_new.get("evidence") or {}),
                    "review": archived_review,
                }
                if not args.dry_run:
                    try:
                        archive_patch = {
                            "published": False,
                            "status": "archived",
                            "draft_reason": draft_reason[:300],
                            "evidence": opp_new.get("evidence") or {},
                            "last_checked_at": now.isoformat(),
                        }
                        try:
                            supabase.table("opportunities").update(archive_patch).eq(
                                "id", str(rec.get("opportunity_id"))
                            ).execute()
                        except Exception:  # status/draft_reason columns may be pending migration
                            archive_patch.pop("status", None)
                            archive_patch.pop("draft_reason", None)
                            supabase.table("opportunities").update(archive_patch).eq(
                                "id", str(rec.get("opportunity_id"))
                            ).execute()
                    except Exception as exc:  # noqa: BLE001
                        core.log(f"Audit: archive update failed: {str(exc)[:80]}")
                core.log(
                    f"Audit: archived ({draft_reason}) {str(opp_new.get('title'))[:70]}"
                )
            else:
                stats["drafts"] = int(stats.get("drafts") or 0) + 1
                if not args.dry_run:
                    try:
                        draft_patch = {
                            "published": False,
                            "status": "draft",
                            "draft_reason": draft_reason[:300],
                            "evidence": opp_new.get("evidence") or {},
                            "last_checked_at": now.isoformat(),
                        }
                        try:
                            supabase.table("opportunities").update(draft_patch).eq(
                                "id", str(rec.get("opportunity_id"))
                            ).execute()
                        except Exception:  # status/draft_reason columns may be pending migration
                            draft_patch.pop("status", None)
                            draft_patch.pop("draft_reason", None)
                            supabase.table("opportunities").update(draft_patch).eq(
                                "id", str(rec.get("opportunity_id"))
                            ).execute()
                    except Exception as exc:  # noqa: BLE001
                        core.log(f"Audit: draft update failed: {str(exc)[:80]}")
                core.log(
                    f"Audit: kept draft ({draft_reason}) {str(opp_new.get('title'))[:70]}"
                )
        store.patch_meta(rec.get("url") or "", rec.get("source") or "", meta)

    audited = 0
    # 1) Reconsider previously audited APPROVED drafts under the new skepticism
    # policy (no extra LLM call needed — the final audit verdict is stored).
    idx = 0
    while idx < len(reconsider_work):
        if time.monotonic() >= deadline - 5:
            stats["stop_reason"] = "time_limit"
            break
        chunk = reconsider_work[idx:idx + 10]
        idx += len(chunk)
        texts = await asyncio.gather(*(_get_text(r, o, use_stored_only=True) for r, o in chunk))
        for rec, opp, text, links in texts:
            if not text or len(text.strip()) < 80:
                core.log(f"Audit: skipping reconsider {rec.get('url')} (no page text)")
                continue
            audited += 1
            opp_new = dict(opp)
            _apply_decision(
                rec, opp, opp_new, text, links,
                audit_verdict="APPROVED",
                llm_signals=(rec.get("meta") or {}).get("llm_skepticism"),
                audit_reason=str((rec.get("meta") or {}).get("audit_reason") or ""),
            )

    # 2) Pending rows: final Groq/Gemini audit with skepticism scoring.
    if pending_work and (vetter is None or not vetter.available()):
        if stats.get("stop_reason") == "queue_exhausted":
            stats["stop_reason"] = "ai_cooldown"
    idx = 0
    if vetter is not None and vetter.available():
        while idx < len(pending_work):
            if time.monotonic() >= deadline - 5:
                stats["stop_reason"] = "time_limit"
                break
            if not vetter.available():
                stats["stop_reason"] = "ai_cooldown"
                break
            chunk = pending_work[idx:idx + 8]
            idx += len(chunk)
            texts = await asyncio.gather(*(_get_text(r, o, use_stored_only=False) for r, o in chunk))
            audit_items = []
            item_map: dict[str, tuple[dict, dict, str, list[str]]] = {}
            for rec, opp, text, links in texts:
                if not text or len(text.strip()) < 80:
                    core.log(f"Audit: skipping {rec.get('url')} (no page text)")
                    continue
                aid = str(rec.get("opportunity_id"))
                item_map[aid] = (rec, opp, text, links)
                audit_items.append({
                    "id": aid,
                    "url": rec.get("url") or opp.get("source_url") or opp.get("application_link") or "",
                    "text": text,
                    "links": links,
                    "opportunity": opp,
                })
            if not audit_items:
                continue
            try:
                audit_results = await asyncio.to_thread(vetter.audit_batch, audit_items)
            except VetterUnavailable as exc:
                core.log(f"Audit: AI unavailable ({str(exc)[:80]}); stopping")
                stats["stop_reason"] = "ai_cooldown"
                break
            except Exception as exc:  # noqa: BLE001
                core.log(f"Audit: batch error ({str(exc)[:100]}); stopping")
                stats["stop_reason"] = "ai_error"
                break
            for aid, (rec, opp, text, links) in item_map.items():
                if aid not in audit_results:
                    continue
                result = audit_results.get(aid)
                if not result:
                    continue
                audited += 1
                now = _utcnow()
                verdict = str(result.get("verdict") or "").upper()
                meta = dict(rec.get("meta") or {})
                if verdict == "REJECTED":
                    # The LLM audit is advisory under the two-tier policy; only
                    # deterministic hard flags / 3+ soft flags / expiry hold a
                    # row. Keep its reason in metadata for spot-checking.
                    core.log(f"Audit: note REJECTED verdict ({str(result.get('reason'))[:80]}); applying two-tier rule")
                opp_new = dict(opp)
                if verdict != "REJECTED" and isinstance(result.get("corrections"), dict) and result["corrections"]:
                    opp_new = _apply_corrections(opp_new, result["corrections"], text)
                # Persist LLM skepticism in meta too (used when reconsidering).
                llm_sig = result.get("skepticism") if isinstance(result.get("skepticism"), (dict, list)) else {}
                _apply_decision(
                    rec, opp, opp_new, text, links,
                    audit_verdict="APPROVED" if verdict != "REJECTED" else "REJECTED",
                    llm_signals=llm_sig,
                    audit_reason=str(result.get("reason") or ""),
                )
    stats["audited"] = audited


# ------------------------------------------------------------------------- CLI
def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Eureka 3-in-1 opportunity scraper (scaled pipeline)")
    p.add_argument("--mode", choices=["all", "discover", "vet", "audit"], default="all",
                   help="Pipeline stage to run. 'all' = discover + vet; use separate discover/vet/audit jobs for scale.")
    p.add_argument("--discover-only", action="store_true", help="Alias for --mode discover")
    p.add_argument("--vet-only", action="store_true", help="Alias for --mode vet")
    p.add_argument("--audit-only", action="store_true", help="Alias for --mode audit")
    p.add_argument("--limit", type=int, default=None,
                   help="Target number of new opportunities/audits for vet/audit mode")
    p.add_argument("--max-seconds", type=int, default=None,
                   help=f"Hard wall-clock budget for the run (default: {MAX_RUN_SECONDS}s)")
    p.add_argument("--dry-run", action="store_true",
                   help="Do all reads/fetch/AI work but write NOTHING to Supabase or local state")
    p.add_argument("--source", action="append", default=[],
                   help="Only run source specs whose id/url contains this text (repeatable)")
    p.add_argument("--platforms-file", default=PLATFORMS_FILE, help="Path to platforms.json")
    p.add_argument("--no-search", action="store_true", help="Skip query-based search discovery")
    p.add_argument("--force-sources", action="store_true", help="Ignore last_checked_at/next_check_at schedule")
    p.add_argument("--ignore-queue", action="store_true", help="Do not load persisted queued candidates")
    p.add_argument("--reconsider-drafts", action="store_true",
                   help="Audit mode: re-evaluate previously audit-approved drafts and publish those "
                        "that pass the new skepticism policy (no extra LLM call)")
    return p


async def _async_main(args) -> int:
    mode = args.mode
    if args.discover_only:
        mode = "discover"
    elif args.vet_only:
        mode = "vet"
    elif args.audit_only:
        mode = "audit"
    args.mode = mode
    run_start = time.monotonic()
    run_started_at = _utcnow()
    max_seconds = args.max_seconds or MAX_RUN_SECONDS
    overall_deadline = run_start + max(30, max_seconds)
    core.log(
        f"Eureka scraper starting (mode={mode}, dry_run={bool(args.dry_run)}, "
        f"limit={args.limit}, max_seconds={max_seconds}, audit_mode={AUDIT_MODE})"
    )
    supabase = None
    if core.SUPABASE_URL and core.SUPABASE_SERVICE_ROLE_KEY:
        try:
            supabase = core.get_supabase()
        except SystemExit:
            supabase = None
    if supabase is None and not args.dry_run:
        core.log("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set.")
        return 1
    if supabase is None and args.dry_run:
        core.log("Dry-run: no Supabase credentials; using empty local state and in-memory queue")

    # Vetter is only needed for vet/audit (and for sessions/hot audit).
    vetter = None
    if mode in ("all", "vet", "audit"):
        if core.GEMINI_API_KEY or core.GROQ_API_KEY:
            vetter = Vetter(core.GEMINI_API_KEY, core.GROQ_API_KEY, core.GEMINI_MODEL, core.load_skill())
            core.log("Probing AI providers/models (per-model cooldowns, no permanent deletion)...")
            vetter.probe()
            core.log(
                "AI: available=" + str(vetter.available())
                + f" gemini_models={vetter.model_chain} groq_models={vetter.groq_models}"
                + f" batch_size={vetter.batch_size}"
            )
        elif mode != "discover":
            core.log("ERROR: GEMINI_API_KEY or GROQ_API_KEY must be set for vet/audit mode.")
            return 1
    if mode in ("all", "vet") and (vetter is None or not vetter.available()):
        # Do not abort permanently: models may recover after their cooldown. In
        # vet mode with no provider at all we exit cleanly; all-mode still discovers.
        if mode == "vet":
            core.log("ERROR: all AI models are cooling down or unavailable; try again after cooldown.")
            return 1

    # Cleanup only on real write runs.
    if supabase is not None and not args.dry_run and mode in ("all", "vet"):
        try:
            core.cleanup(supabase)
        except Exception as exc:  # noqa: BLE001
            core.log(f"Cleanup skipped: {str(exc)[:100]}")

    existing: list[dict] = []
    history: dict[str, dict] = {}
    store = CandidateStore(supabase, dry_run=bool(args.dry_run))
    state = SourceStateStore(supabase, dry_run=bool(args.dry_run))
    if supabase is not None:
        existing = core.load_existing(supabase)
        if store.available:
            history = store.load_history(days=200, limit=12000)
        core.log(
            f"Loaded {len(existing)} existing opportunity row(s); "
            f"{len(history)} candidate history record(s); "
            f"{0 if not store.available else 'queue table ready'}"
            f"{' (legacy columns)' if store.available and not store.new_columns else ''}"
        )
    stats: dict = {
        "mode": mode, "dry_run": bool(args.dry_run),
        "discovered": 0, "deduped": 0, "enqueued": 0, "vetted": 0,
        "approved": 0, "rejected": 0, "published": 0, "drafts": 0,
        "sessions_added": 0, "errors": 0, "hubs_unpacked": 0,
        "unpacked_links": 0, "pages_fetched": 0, "pages_from_stored": 0,
        "audited": 0, "stop_reason": "queue_exhausted",
        "_stages": Counter(), "_dedup_reasons": Counter(),
    }
    source_metrics: dict[str, dict] = {}

    fetcher = AsyncFetcher(
        max_per_host=SOURCE_CONCURRENCY, min_delay=DOMAIN_MIN_DELAY,
        prefer_curl=True, check_robots=True,
    )
    try:
        new_candidates: list[dict] = []
        if mode in ("all", "discover"):
            disc_budget = DISCOVERY_MAX_SECONDS if mode == "all" else max_seconds
            if args.max_seconds:
                disc_budget = min(disc_budget, args.max_seconds) if mode == "all" else args.max_seconds
            disc_deadline = min(overall_deadline, time.monotonic() + max(20, disc_budget))
            new_candidates = await run_discovery(
                args, supabase, store, state, existing, history, fetcher,
                source_metrics, stats, disc_deadline,
            )
            if mode == "all":
                # Stats/reset: discovery stats stay, vetting stats accumulate.
                pass
        if mode in ("all", "vet"):
            if mode == "vet" and vetter is None:
                vetter = Vetter(core.GEMINI_API_KEY, core.GROQ_API_KEY, core.GEMINI_MODEL, core.load_skill())
                vetter.probe()
            vet_budget = VET_MAX_SECONDS if mode == "all" else max_seconds
            if args.max_seconds and mode != "all":
                vet_budget = args.max_seconds
            vet_deadline = min(overall_deadline, time.monotonic() + max(20, vet_budget))
            if mode == "all":
                vet_deadline = min(overall_deadline, vet_deadline)
            if vetter is None or not vetter.available():
                core.log("Vetting skipped: all AI models cooling down; discovered candidates remain queued.")
                stats["stop_reason"] = "ai_cooldown"
            else:
                vetter.deadline = vet_deadline
                await run_vetting(
                    args, supabase, store, state, existing, new_candidates, vetter,
                    fetcher, source_metrics, stats, vet_deadline,
                )
        if mode == "audit":
            if vetter is not None:
                vetter.deadline = overall_deadline
            await run_audit(args, supabase, store, vetter, fetcher, stats, overall_deadline)
    finally:
        await fetcher.close()
        try:
            browser.close()
        except Exception:  # noqa: BLE001
            pass

    elapsed = round(time.monotonic() - run_start, 2)
    stats["elapsed_s"] = elapsed
    stages = dict(stats.pop("_stages", Counter()))
    dedup_reasons = dict(stats.pop("_dedup_reasons", Counter()))
    media_tiers = dict(stats.pop("_media_tiers", Counter()))
    rejected_log = stats.pop("rejected_log", [])
    status = "ok"
    if stats["approved"] == 0 and mode in ("all", "vet"):
        status = "empty"
    if stats.get("stop_reason") == "time_limit":
        status = "timeout"
    if stats.get("stop_reason") in ("ai_cooldown", "ai_error"):
        status = "error" if stats["approved"] == 0 else "ok"
    if mode == "audit" and stats.get("audited", 0) == 0:
        status = "empty" if not stats["rejected"] else "ok"
    stats["status"] = status
    stats["dup_reasons"] = dedup_reasons

    core.log("=" * 64)
    core.log("RUN SUMMARY")
    core.log(f"  Mode / dry-run:          {mode} / {bool(args.dry_run)}")
    core.log(f"  Discovered:              {stats['discovered']}")
    core.log(f"  Deduped:                 {stats['deduped']}")
    core.log(f"  Enqueued new:            {stats['enqueued']}")
    core.log(f"  Vetted:                  {stats['vetted']}")
    core.log(f"  Approved:                {stats['approved']} (published={stats['published']}, drafts={stats['drafts']})")
    core.log(f"  Rejected (vet/gate):     {stats['rejected']}")
    core.log(f"  Errors:                  {stats['errors']}")
    core.log(f"  Hubs unpacked/links:     {stats['hubs_unpacked']} / {stats['unpacked_links']}")
    core.log(f"  Pages fetched/stored:    {stats['pages_fetched']} / {stats['pages_from_stored']}")
    core.log(f"  New info sessions:       {stats['sessions_added']}")
    if mode == "audit":
        core.log(f"  Audited:                 {stats.get('audited', 0)}")
    core.log(f"  Rejected by stage:       {json.dumps(stages)}")
    core.log(f"  Image tiers won:         {json.dumps(media_tiers)}")
    core.log(f"  Stop reason:             {stats['stop_reason']}")
    core.log(f"  Elapsed:                 {elapsed}s")
    # Per-source table (only rows that did any work or had errors).
    active_sources = {
        k: v for k, v in source_metrics.items()
        if v.get("fetched") or v.get("candidates") or v.get("new_after_dedup")
        or v.get("approved") or v.get("rejected") or v.get("errors") or v.get("deduped")
    }
    if active_sources:
        core.log("  Per-source metrics:")
        for k, m in sorted(active_sources.items(), key=lambda kv: -(kv[1].get("approved") or 0)):
            core.log(
                f"    - {k}: fetched={m.get('fetched')} new={m.get('new_after_dedup')} "
                f"deduped={m.get('deduped')} approved={m.get('approved')} "
                f"rejected={m.get('rejected')} errors={m.get('errors')}"
            )
    for r in rejected_log[:12]:
        core.log(f"    reject [{r.get('stage')}] {str(r.get('reason'))[:90]} :: {str(r.get('url'))[:70]}")
    core.log("Done.")

    machine = {
        "status": status,
        "mode": mode,
        "dry_run": bool(args.dry_run),
        "discovered": stats["discovered"],
        "deduped": stats["deduped"],
        "enqueued": stats["enqueued"],
        "vetted": stats["vetted"],
        "approved": stats["approved"],
        "rejected": stats["rejected"],
        "published": stats["published"],
        "drafts": stats["drafts"],
        "audited": stats.get("audited", 0),
        "errors": stats["errors"],
        "elapsed_s": elapsed,
        "duration_seconds": int(elapsed),
        "target": args.limit,
        "stop_reason": stats["stop_reason"],
        "rejected_by_stage": stages,
        "dedup_reasons": dedup_reasons,
        "media_tiers": media_tiers,
        "per_source": {
            k: {
                "fetched": v.get("fetched", 0),
                "new_after_dedup": v.get("new_after_dedup", 0),
                "deduped": v.get("deduped", 0),
                "approved": v.get("approved", 0),
                "rejected": v.get("rejected", 0),
                "errors": v.get("errors", 0),
            }
            for k, v in source_metrics.items()
        },
        "gemini_models": getattr(vetter, "model_chain", []),
        "groq_models": getattr(vetter, "groq_models", []),
    }
    # Keep the backward-compatible `added` key used by the GitHub alert script.
    machine["added"] = stats["approved"]
    core.log("RUN_STATUS " + json.dumps(machine))
    if active_sources:
        core.log("SOURCE_METRICS " + json.dumps(machine["per_source"]))

    if supabase is not None and not args.dry_run:
        store.record_run({
            "started_at": run_started_at.isoformat(),
            "finished_at": _utcnow().isoformat(),
            "duration_seconds": int(elapsed),
            "target": args.limit,
            "discovered": stats["discovered"],
            "vetted": stats["vetted"],
            "added": stats["approved"],
            "sessions_added": stats["sessions_added"],
            "rejected": stats["rejected"],
            "rejected_by_stage": stages,
            "gemini_model": (getattr(vetter, "model_chain", [""])[0] if vetter else ""),
            "fetch_mode": f"async(managed_fallback={MANAGED_FALLBACK})",
            "stop_reason": stats["stop_reason"],
            "status": status,
            "notes": (
                f"mode={mode};deduped={stats['deduped']};enqueued={stats['enqueued']};"
                f"elapsed_s={elapsed};audit_mode={AUDIT_MODE}"
            ),
        })
    if status in ("empty", "timeout", "error") and not args.dry_run:
        core.send_alert(
            f"Eureka scraper ({mode}): {status.upper()} — approved {stats['approved']} "
            f"(discovered {stats['discovered']}, deduped {stats['deduped']}, vetted {stats['vetted']}, "
            f"rejected {stats['rejected']}, stopped: {stats['stop_reason']}, {elapsed}s)."
        )
    return 0


def cli(argv: list[str] | None = None) -> None:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    try:
        rc = asyncio.run(_async_main(args))
    except KeyboardInterrupt:
        rc = 130
    if rc:
        sys.exit(rc)
