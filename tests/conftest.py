import os
import sys

# Unit tests must stay offline and deterministic: never call Gemini vision for
# photo/logo classification unless a test explicitly enables it (MEDIA_VISION=1).
os.environ.setdefault("MEDIA_VISION", "0")
os.environ.setdefault("MEDIA_FLAT_GUARD", "0")

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scraper"))
