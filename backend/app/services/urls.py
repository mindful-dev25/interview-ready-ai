"""Small helpers for URLs that come from users."""

import re

_HAS_SCHEME = re.compile(r"^https?://", re.IGNORECASE)


def normalize_job_url(raw: str) -> str:
    """Trim the URL and add https:// when the scheme was left out."""
    url = raw.strip()
    if url and not _HAS_SCHEME.match(url):
        url = f"https://{url}"
    return url
