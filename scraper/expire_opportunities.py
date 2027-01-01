"""Scheduled expiry cleanup: mark past-deadline opportunities as expired.

Run daily from GitHub Actions (`.github/workflows/expire.yml`) or manually:

    python scraper/expire_opportunities.py

The public catalogue also filters expired rows at query time; this job keeps
the stored status/draft_reason columns accurate for the Admin dashboard.
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import main  # noqa: E402


def main_entry() -> int:
    supabase = main.get_supabase()
    if supabase is None:
        print("SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY missing")
        return 1
    main.cleanup(supabase)
    return 0


if __name__ == "__main__":
    raise SystemExit(main_entry())
