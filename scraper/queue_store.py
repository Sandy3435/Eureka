"""Durable candidate queue + dedup memory backed by ``scrape_candidates``.

Works with the extended columns added by the scaling migration
(``external_id``, ``normalized_title``, ``published_at``, ``content_text``,
``source_platform``, ``score``) and degrades gracefully to the original v2
columns by storing those fields inside the existing ``meta`` jsonb.
"""

from __future__ import annotations

import datetime

import quality
import url_utils

_NEW_COLS = ("external_id", "normalized_title", "published_at", "content_text", "source_platform", "score")
_BASE_COLS = (
    "canonical_url", "url", "source", "status", "title", "attempts",
    "next_retry_at", "last_seen_at", "opportunity_id", "meta", "source_platform",
)


def _utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


class CandidateStore:
    def __init__(self, supabase, dry_run: bool = False):
        self.supabase = supabase
        self.dry_run = bool(dry_run)
        self.available = False
        self.new_columns = False
        self._attempts: dict[str, int] = {}
        if supabase is not None:
            self._detect()

    def _detect(self) -> None:
        try:
            self.supabase.table("scrape_candidates").select("canonical_url,meta").limit(1).execute()
            self.available = True
        except Exception:  # noqa: BLE001
            self.available = False
            return
        try:
            self.supabase.table("scrape_candidates").select(
                "canonical_url,external_id,normalized_title,published_at,content_text,source_platform,score"
            ).limit(1).execute()
            self.new_columns = True
        except Exception:  # noqa: BLE001
            self.new_columns = False

    # ------------------------------------------------------------------ helpers
    def _reconstruct(self, row: dict) -> dict:
        meta = dict(row.get("meta") or {})
        if self.new_columns:
            ext_id = row.get("external_id") or meta.get("_external_id") or ""
            norm_title = row.get("normalized_title") or meta.get("_normalized_title") or ""
            pub = row.get("published_at") or meta.get("_published_at") or ""
            text = row.get("content_text") or meta.get("_content_text") or ""
            platform = row.get("source_platform") or meta.get("_source_platform") or ""
            score = row.get("score") or meta.get("_score") or 0
        else:
            ext_id = meta.get("_external_id") or ""
            norm_title = meta.get("_normalized_title") or ""
            pub = meta.get("_published_at") or ""
            text = meta.get("_content_text") or ""
            platform = meta.get("_source_platform") or ""
            score = meta.get("_score") or 0
        # Keep the meta blob free of the legacy copies when reading.
        for k in ("_external_id", "_normalized_title", "_published_at", "_content_text", "_source_platform", "_score"):
            meta.pop(k, None)
        return {
            "url": str(row.get("url") or ""),
            "canonical_url": str(row.get("canonical_url") or ""),
            "source": str(row.get("source") or "unknown"),
            "platform": str(platform or ""),
            "status": str(row.get("status") or "queued"),
            "title": str(row.get("title") or ""),
            "normalized_title": str(norm_title or ""),
            "external_id": str(ext_id or ""),
            "published_at": str(pub or ""),
            "text": str(text or ""),
            "score": int(score or 0),
            "attempts": int(row.get("attempts") or 0),
            "next_retry_at": row.get("next_retry_at"),
            "last_seen_at": row.get("last_seen_at"),
            "opportunity_id": row.get("opportunity_id"),
            "meta": meta,
        }

    def _row(self, cand: dict) -> dict:
        meta = dict(cand.get("meta") or {})
        row: dict = {
            "url": str(cand.get("url") or "")[:2000],
            "canonical_url": url_utils.canonicalize_url(cand.get("url") or ""),
            "source": str(cand.get("source") or "unknown")[:80],
            "status": cand.get("status") or "queued",
            "title": str(cand.get("title") or "")[:300],
            "attempts": int(cand.get("attempts") or 0),
        }
        if self.new_columns:
            row.update({
                "external_id": str(cand.get("external_id") or "")[:200],
                "normalized_title": str(cand.get("normalized_title") or url_utils.normalize_title(cand.get("title") or ""))[:300],
                "published_at": cand.get("published_at") or None,
                "content_text": str(cand.get("text") or cand.get("content_text") or ""),
                "source_platform": str(cand.get("platform") or "")[:80],
                "score": int(cand.get("score") or 0),
            })
            # Remove duplicate key from meta not needed; keep extra metadata.
            row["meta"] = meta
        else:
            meta["_external_id"] = str(cand.get("external_id") or "")[:200]
            meta["_normalized_title"] = str(cand.get("normalized_title") or url_utils.normalize_title(cand.get("title") or ""))[:300]
            meta["_published_at"] = cand.get("published_at") or ""
            meta["_content_text"] = str(cand.get("text") or cand.get("content_text") or "")
            meta["_source_platform"] = str(cand.get("platform") or "")[:80]
            meta["_score"] = int(cand.get("score") or 0)
            row["meta"] = meta
        return row

    def _select_cols(self) -> str:
        cols = [
            "canonical_url", "url", "source", "status", "title", "attempts",
            "next_retry_at", "last_seen_at", "opportunity_id", "meta",
        ]
        if self.new_columns:
            cols += list(_NEW_COLS)
        return ",".join(dict.fromkeys(cols))

    # --------------------------------------------------------------- read paths
    def load_history(self, days: int = 200, limit: int = 12000) -> dict[str, dict]:
        if not self.available or self.supabase is None:
            return {}
        cutoff = (_utcnow() - datetime.timedelta(days=days)).isoformat()
        page_size = 1000
        out: dict[str, dict] = {}
        try:
            offset = 0
            while offset < limit:
                end = min(limit, offset + page_size) - 1
                query = (
                    self.supabase.table("scrape_candidates")
                    .select(self._select_cols())
                    .gte("last_seen_at", cutoff)
                    .order("last_seen_at", desc=True)
                )
                if hasattr(query, "range"):
                    res = query.range(offset, end).execute()
                else:
                    res = query.limit(limit).execute()
                batch = res.data or []
                for row in batch:
                    rec = self._reconstruct(row)
                    key = rec.get("canonical_url")
                    if key and key not in out:
                        out[key] = rec
                        self._attempts[key] = max(self._attempts.get(key, 0), int(rec.get("attempts") or 0))
                if not hasattr(query, "range") or len(batch) < (end - offset + 1):
                    break
                offset += len(batch)
        except Exception:
            if not out:
                return {}
        return out

    def load_queue(self, limit: int = 500) -> list[dict]:
        if not self.available or self.supabase is None:
            return []
        now = _utcnow().isoformat()
        try:
            query = (
                self.supabase.table("scrape_candidates")
                .select(self._select_cols())
                .eq("status", "queued")
                .order("attempts", desc=False)
            )
            if self.new_columns:
                query = query.order("score", desc=True)
            res = query.order("last_seen_at", desc=False).limit(limit).execute()
        except Exception:
            return []
        out: list[dict] = []
        for row in (res.data or []):
            rec = self._reconstruct(row)
            nxt = rec.get("next_retry_at")
            if nxt and str(nxt) > now:
                continue
            if not rec.get("url"):
                continue
            out.append(rec)
        return out

    def load_pending_audit(self, limit: int = 300) -> list[dict]:
        """Approved candidates flagged for the deferred Groq second-brain audit."""
        if not self.available or self.supabase is None:
            return []
        try:
            res = (
                self.supabase.table("scrape_candidates")
                .select(self._select_cols() + ",updated_at")
                .eq("status", "approved")
                .order("updated_at", desc=True)
                .limit(max(limit * 3, 300))
                .execute()
            )
        except Exception:
            return []
        out: list[dict] = []
        for row in (res.data or []):
            rec = self._reconstruct(row)
            meta = rec.get("meta") or {}
            if meta.get("needs_audit") and not meta.get("audited"):
                rec["updated_at"] = row.get("updated_at")
                out.append(rec)
                if len(out) >= limit:
                    break
        return out

    def load_audited_drafts(self, limit: int = 300) -> list[dict]:
        """Previously approved-by-auditor candidates whose opportunities are
        still drafts (for the one-time policy reconsideration pass)."""
        if not self.available or self.supabase is None:
            return []
        try:
            res = (
                self.supabase.table("scrape_candidates")
                .select(self._select_cols() + ",updated_at")
                .eq("status", "approved")
                .order("updated_at", desc=True)
                .limit(max(limit * 4, 1000))
                .execute()
            )
        except Exception:
            return []
        out: list[dict] = []
        for row in (res.data or []):
            rec = self._reconstruct(row)
            meta = rec.get("meta") or {}
            if str(meta.get("audit_verdict") or "").upper() == "APPROVED" and meta.get("audited"):
                rec["updated_at"] = row.get("updated_at")
                out.append(rec)
                if len(out) >= limit:
                    break
        return out

    # -------------------------------------------------------------- write paths
    def enqueue(self, cand: dict) -> bool:
        if self.dry_run or self.supabase is None or not self.available:
            return True
        row = self._row({**cand, "status": "queued", "attempts": 0})
        now = _utcnow().isoformat()
        row["last_seen_at"] = now
        row["updated_at"] = now
        if not row.get("canonical_url"):
            return False
        try:
            self._upsert(row, ignore_duplicates=True)
            self._attempts[row["canonical_url"]] = 0
            return True
        except Exception:
            return False

    def _upsert(self, row: dict, ignore_duplicates: bool = False):
        table = self.supabase.table("scrape_candidates")
        if ignore_duplicates:
            try:
                return table.upsert(row, on_conflict="canonical_url", ignore_duplicates=True).execute()
            except TypeError:
                pass
            except Exception as exc:
                msg = str(exc).lower()
                if "duplicate key" in msg or "23505" in msg:
                    return None
                raise
        try:
            return self.supabase.table("scrape_candidates").upsert(row, on_conflict="canonical_url").execute()
        except Exception as exc:
            msg = str(exc).lower()
            if not self.new_columns and any(c in msg for c in _NEW_COLS):
                raise
            if any(c in msg for c in _NEW_COLS) and self.new_columns:
                # Schema cache/columns missing: retry as legacy row.
                self.new_columns = False
                legacy = {k: v for k, v in row.items() if k not in _NEW_COLS}
                legacy["meta"] = {**(row.get("meta") or {})}
                return self.supabase.table("scrape_candidates").upsert(legacy, on_conflict="canonical_url").execute()
            raise

    def mark(
        self,
        cand: dict,
        status: str,
        *,
        stage: str = "",
        kind: str = "",
        reason: str = "",
        title: str = "",
        opportunity_id: str | None = None,
        meta: dict | None = None,
        content_text: str | None = None,
    ) -> None:
        if self.dry_run or self.supabase is None or not self.available:
            return
        url = str(cand.get("url") or "")
        canonical = url_utils.canonicalize_url(url)
        if not canonical:
            return
        now = _utcnow()
        attempts = int(self._attempts.get(canonical, cand.get("attempts") or 0))
        if status != "queued":
            attempts += 1
            self._attempts[canonical] = attempts
        delay = quality.candidate_retry_delay_seconds(status, stage, kind)
        next_retry = (now + datetime.timedelta(seconds=delay)).isoformat() if status != "queued" else None
        row: dict = {
            "url": url[:2000],
            "canonical_url": canonical,
            "source": str(cand.get("source") or "unknown")[:80],
            "status": status,
            "title": str(title or cand.get("title") or "")[:300],
            "attempts": attempts,
            "last_seen_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "last_attempted_at": now.isoformat() if status != "queued" else None,
            "next_retry_at": next_retry,
            "opportunity_id": opportunity_id,
        }
        meta_out = meta if meta is not None else cand.get("meta")
        if self.new_columns:
            row["source_platform"] = str(cand.get("platform") or "")[:80]
            row["meta"] = dict(meta_out or {})
            if content_text is not None:
                row["content_text"] = content_text
            row["normalized_title"] = url_utils.normalize_title(title or cand.get("title") or "")[:300]
        else:
            m = dict(meta_out or {})
            # Keep legacy fallback fields inside meta when the new columns are
            # unavailable so history/dedup does not lose candidate metadata.
            if content_text is not None:
                m["_content_text"] = content_text
            elif cand.get("text"):
                m.setdefault("_content_text", cand.get("text"))
            m.setdefault("_external_id", str(cand.get("external_id") or "")[:200])
            m.setdefault("_normalized_title", url_utils.normalize_title(title or cand.get("title") or "")[:300])
            m.setdefault("_published_at", cand.get("published_at") or "")
            m.setdefault("_source_platform", str(cand.get("platform") or "")[:80])
            m.setdefault("_score", int(cand.get("score") or 0))
            row["meta"] = m
        try:
            self._upsert(row)
        except Exception:
            pass

    def patch_meta(self, url: str, source: str, meta: dict) -> None:
        if self.dry_run or self.supabase is None or not self.available:
            return
        canonical = url_utils.canonicalize_url(url)
        if not canonical:
            return
        try:
            # Merge with any existing meta blob (important in legacy fallback mode
            # where candidate text/ids live inside meta._* keys).
            cur = (
                self.supabase.table("scrape_candidates")
                .select("meta")
                .eq("canonical_url", canonical)
                .limit(1)
                .execute()
            )
            existing_meta = {}
            if cur.data:
                existing_meta = dict(cur.data[0].get("meta") or {})
            merged = {**existing_meta, **(meta or {})}
            row = {
                "url": url[:2000],
                "canonical_url": canonical,
                "source": (source or "unknown")[:80],
                "meta": merged,
                "updated_at": _utcnow().isoformat(),
            }
            self._upsert(row)
        except Exception:
            pass

    def record_run(self, stats: dict) -> None:
        if self.dry_run or self.supabase is None:
            return
        try:
            self.supabase.table("scrape_runs").insert(stats).execute()
        except Exception:
            pass
