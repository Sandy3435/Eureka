"""Send sprint outcome follow-up notifications.

Calls the `sprint_outcome_followups()` database function, which finds accepted
sprint members who have not reported an outcome and whose follow-up date has
passed (about 10-15 days after the sprint ends), inserts a notification asking
"Have you heard back?" and marks the follow-up as sent.

Run daily from GitHub Actions or manually:

    python scraper/followups.py
"""

from __future__ import annotations

import os
import sys

from dotenv import load_dotenv
from supabase import create_client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))


def main() -> int:
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url or not key:
        print("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required.")
        return 1
    client = create_client(url, key)
    try:
        res = client.rpc("sprint_outcome_followups").execute()
        sent = res.data if res.data is not None else 0
        print(f"outcome_followups sent={sent}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"outcome_followups failed: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
