"""Guests' daily allowance: how often one IP address may use Claude in a rolling 24 hours.

Signed-in users have no limit. Each use is reserved before the Claude work starts, so several
requests sent at once cannot all slip past the limit, and released again if that work fails:
only successful uses count. A use frees up exactly 24 hours after it was made.

The times of recent uses are kept in memory and copied to a JSON file after each change, so a
restart or deploy does not hand every guest a fresh allowance. This suits the single server
process the app runs; several processes would each keep their own counts.
"""

import json
import logging
import os
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.schemas import UsageAllowance

logger = logging.getLogger(__name__)

WINDOW = timedelta(hours=24)

Clock = Callable[[], datetime]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UsageLedger:
    """The times of recent uses, per kind of use and per IP address, optionally saved to a file."""

    def __init__(self, path: str | None = None, clock: Clock = _utc_now) -> None:
        self.path = Path(path) if path else None
        self.clock = clock
        self._uses: dict[str, dict[str, list[datetime]]] = self._read()

    def recent(self, kind: str, key: str) -> list[datetime]:
        """Uses of this kind by this key within the last 24 hours, oldest first."""
        cutoff = self.clock() - WINDOW
        uses = [used for used in self._uses.get(kind, {}).get(key, []) if used > cutoff]
        return sorted(uses)

    def add(self, kind: str, key: str, used_at: datetime) -> None:
        self._set(kind, key, [*self.recent(kind, key), used_at])

    def remove(self, kind: str, key: str, used_at: datetime) -> None:
        uses = self.recent(kind, key)
        if used_at in uses:
            uses.remove(used_at)
        self._set(kind, key, uses)

    def _set(self, kind: str, key: str, uses: list[datetime]) -> None:
        by_key = self._uses.setdefault(kind, {})
        if uses:
            by_key[key] = uses
        else:
            by_key.pop(key, None)
        self._forget_expired()
        self._write()

    def _forget_expired(self) -> None:
        # Keys whose uses have all expired are dropped, so the table and the file stay small.
        cutoff = self.clock() - WINDOW
        for by_key in self._uses.values():
            for key in [key for key, uses in by_key.items() if all(used <= cutoff for used in uses)]:
                del by_key[key]

    def _read(self) -> dict[str, dict[str, list[datetime]]]:
        if not self.path or not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return {
                str(kind): {str(key): [datetime.fromisoformat(used) for used in uses] for key, uses in by_key.items()}
                for kind, by_key in raw.items()
            }
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            logger.warning("Could not read guest usage from %s, so it starts empty: %s", self.path, exc)
            return {}

    def _write(self) -> None:
        if not self.path:
            return
        payload = {
            kind: {key: [used.isoformat() for used in uses] for key, uses in by_key.items()}
            for kind, by_key in self._uses.items()
        }
        tmp_path = self.path.with_suffix(f"{self.path.suffix}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
            os.replace(tmp_path, self.path)
        except OSError as exc:
            # The counts in memory still apply; only a restart before the next good write would lose them.
            logger.warning("Could not save guest usage to %s: %s", self.path, exc)


class Use:
    """One reserved use. Release it if the work it was reserved for failed, so it does not count."""

    def __init__(self, ledger: UsageLedger, kind: str, key: str, used_at: datetime) -> None:
        self._ledger = ledger
        self._kind = kind
        self._key = key
        self._used_at = used_at
        self._released = False

    def release(self) -> None:
        if not self._released:
            self._released = True
            self._ledger.remove(self._kind, self._key, self._used_at)


class DailyLimit:
    """At most ``limit`` uses of one kind per key (a guest's IP address) in a rolling 24 hours."""

    def __init__(self, ledger: UsageLedger, kind: str, limit: int) -> None:
        self.ledger = ledger
        self.kind = kind
        self.limit = max(0, limit)

    def status(self, key: str) -> UsageAllowance:
        uses = self.ledger.recent(self.kind, key)
        remaining = max(0, self.limit - len(uses))
        next_available_at = None
        if remaining == 0 and uses:
            # Full: the oldest use that still counts against the limit is the first to expire.
            next_available_at = uses[len(uses) - self.limit] + WINDOW if self.limit else None
        return UsageAllowance(limit=self.limit, remaining=remaining, next_available_at=next_available_at)

    def reserve(self, key: str) -> Use | None:
        """Record a use now if one is left, and return it; return None when the limit is reached."""
        if len(self.ledger.recent(self.kind, key)) >= self.limit:
            return None
        used_at = self.ledger.clock()
        self.ledger.add(self.kind, key, used_at)
        return Use(self.ledger, self.kind, key, used_at)
