"""What this machine has asked of Cesium ion, and what is left of the month's budget.

Cesium ion counts Google Photorealistic 3D Tiles as "root tiles": 1,000 a month on the free
Community plan. For an asset like this one, which ion hands out as an address on Google's own
server, the one request ion can count is GET /v1/assets/<id>/endpoint. CesiumJS makes it when
a tileset is loaded, and the token check before a claim made it too. So that is what this
ledger counts, every time this machine makes it with a yes from ion.

Everything here is an estimate from this machine's own count. Cesium ion's own usage page at
https://ion.cesium.com is the authority: another machine, a browser tab or another program on
the same account spends from the same quota and is not in this ledger.

The ledger keeps counts and times, never the token. A yes from ion is remembered as a
fingerprint (a salted SHA-256, cut short) so that a new token is asked about again; the
token cannot be read back from it.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from rutor import config
from rutor.errors import RutorError, bad_input

DEFAULT_MONTHLY = 1000
# A yes from ion stands this long. A render that ion lets through renews it; a refusal ends it.
YES_HOURS = 24
WARN_AT = (0.50, 0.75, 0.90, 0.95)
# Ledger lines kept: about a year of a busy builder. Older lines are dropped when it is written.
MAX_LINES = 20000


def ledger_path() -> Path:
    return config.home() / "cesium-ledger.jsonl"


def settings_path() -> Path:
    return config.home() / "cesium-quota.json"


def yes_path() -> Path:
    return config.home() / "cesium-yes.json"


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc)


def _iso(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(text: object) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


# ---- the budget


def settings() -> dict[str, int | None]:
    """The monthly and daily budgets in metered requests. None: no daily budget."""
    try:
        found = json.loads(settings_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    if not isinstance(found, dict):
        found = {}
    monthly = found.get("monthly")
    daily = found.get("daily")
    return {
        "monthly": monthly if isinstance(monthly, int) and not isinstance(monthly, bool) and monthly >= 0 else DEFAULT_MONTHLY,
        "daily": daily if isinstance(daily, int) and not isinstance(daily, bool) and daily >= 0 else None,
    }


def set_budget(monthly: int | None = None, daily: int | None = None, clear_daily: bool = False) -> dict[str, int | None]:
    current = settings()
    if monthly is not None:
        if monthly < 0:
            raise bad_input("the monthly budget is 0 or more")
        current["monthly"] = monthly
    if daily is not None:
        if daily < 0:
            raise bad_input("the daily budget is 0 or more")
        current["daily"] = daily
    if clear_daily:
        current["daily"] = None
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current) + "\n", encoding="utf-8")
    return current


# ---- the ledger


def record(kind: str, now: datetime | None = None, **fields: object) -> None:
    """One line: what was asked of Cesium ion, or what a render run did.

    kind is "check" (the token check), "render" (a render run) or "refused" (ion said no).
    Counts only: endpoint, images, failed, restarts, renewals, ms, uptime_ms, bytes.
    """
    line: dict[str, object] = {"at": _iso(_now(now)), "kind": kind}
    for key, value in fields.items():
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            continue
        line[key] = value
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, sort_keys=True) + "\n")
    _trim(path)


def _trim(path: Path) -> None:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    if len(lines) > MAX_LINES:
        path.write_text("\n".join(lines[-MAX_LINES:]) + "\n", encoding="utf-8")


def _lines() -> list[dict[str, object]]:
    try:
        text = ledger_path().read_text(encoding="utf-8")
    except OSError:
        return []
    found = []
    for raw in text.splitlines():
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict) and _parse(line.get("at")) is not None:
            found.append(line)
    return found


def _number(line: dict[str, object], key: str) -> float:
    value = line.get(key, 0)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def month_start(now: datetime) -> datetime:
    """The quota month is counted as the calendar month in UTC: Cesium ion's own reset day may
    differ by account, which is one more reason this is an estimate."""
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def usage(now: datetime | None = None) -> dict[str, object]:
    """Today's and this month's counts, the budget left and how long it lasts at this pace."""
    now = _now(now)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = month_start(now)
    budget = settings()
    totals: dict[str, dict[str, float]] = {"today": {}, "month": {}}
    first_this_month: datetime | None = None
    for line in _lines():
        at = _parse(line.get("at"))
        assert at is not None
        for span, since in (("today", day), ("month", month)):
            if at < since or at > now:
                continue
            bucket = totals[span]
            for key in ("endpoint", "images", "failed", "restarts", "renewals", "ms", "uptime_ms", "bytes"):
                bucket[key] = bucket.get(key, 0.0) + _number(line, key)
            kind = line.get("kind")
            if kind == "check":
                bucket["checks"] = bucket.get("checks", 0.0) + _number(line, "endpoint")
            if kind == "render":
                bucket["runs"] = bucket.get("runs", 0.0) + 1
            if kind == "refused":
                bucket["refusals"] = bucket.get("refusals", 0.0) + 1
        if at >= month and (first_this_month is None or at < first_this_month):
            first_this_month = at

    def whole(span: str, key: str) -> int:
        return int(totals[span].get(key, 0.0))

    used = whole("month", "endpoint")
    monthly = budget["monthly"] or 0
    left = max(0, monthly - used)
    images = whole("month", "images")
    elapsed_days = max((now - month).total_seconds() / 86400.0, 1 / 24)
    per_day = used / elapsed_days
    next_month = (month + timedelta(days=32)).replace(day=1)
    days_to_reset = (next_month - now).total_seconds() / 86400.0
    days_left = (left / per_day) if per_day > 0 else None
    return {
        "estimate": True,
        "month_start": _iso(month),
        "images_today": whole("today", "images"),
        "images_month": images,
        "requests_today": whole("today", "endpoint"),
        "requests_month": used,
        "checks_month": whole("month", "checks"),
        "refusals_month": whole("month", "refusals"),
        "failed_month": whole("month", "failed"),
        "restarts_month": whole("month", "restarts"),
        "renewals_month": whole("month", "renewals"),
        "runs_month": whole("month", "runs"),
        "budget_month": monthly,
        "budget_day": budget["daily"],
        "left_month": left,
        "used_share": (used / monthly) if monthly else 1.0,
        "images_per_request": (images / used) if used else None,
        "average_ms": (whole("month", "ms") / images) if images else None,
        "worker_uptime_s": int(totals["month"].get("uptime_ms", 0.0) / 1000),
        "megabytes_month": round(totals["month"].get("bytes", 0.0) / 1e6, 1),
        "requests_per_day": round(per_day, 1),
        "days_until_used_up": round(days_left, 1) if days_left is not None else None,
        "lasts_the_month": days_left is None or days_left >= days_to_reset,
        "first_this_month": _iso(first_this_month) if first_this_month else None,
    }


def warning(found: dict[str, object]) -> str | None:
    """The highest of 50, 75, 90 and 95 % the month's estimate has passed, as one line."""
    share = found.get("used_share")
    if not isinstance(share, float):
        return None
    passed = [mark for mark in WARN_AT if share >= mark]
    if not passed:
        return None
    return (
        f"quota: about {share:.0%} of this month's {found['budget_month']} Cesium ion requests used "
        f"(passed {passed[-1]:.0%}; this machine's estimate, ion.cesium.com has the real count)"
    )


def left(now: datetime | None = None) -> int:
    """Metered requests this machine may still make today and this month: the smaller budget."""
    found = usage(now)
    month_left = int(found["left_month"])  # type: ignore[arg-type]
    daily = found["budget_day"]
    if isinstance(daily, int):
        return max(0, min(month_left, daily - int(found["requests_today"])))  # type: ignore[arg-type]
    return month_left


def gate(cost: int = 1, now: datetime | None = None) -> int:
    """Refuse before a metered request when the budget would not cover it. Returns what is left.

    Exit 6, like a high power price: nothing is lost, the lock is kept, try again later.
    """
    remaining = left(now)
    if remaining < cost:
        found = usage(now)
        raise RutorError(
            6,
            f"the Cesium ion budget on this machine is used up: {found['requests_month']} of "
            f"{found['budget_month']} requests this month"
            + (f", {found['requests_today']} of {found['budget_day']} today" if found["budget_day"] is not None else "")
            + ". Nothing was asked of Cesium ion. It counts again next month (or tomorrow, for a daily budget); "
            "rutor quota --monthly N changes the budget if your Cesium plan allows more",
        )
    return remaining


# ---- a yes from Cesium ion, so that a working token is not asked about again and again


def fingerprint(token: str) -> str:
    return hashlib.sha256(("rutor cesium yes\0" + token.strip()).encode("utf-8")).hexdigest()[:16]


def yes_fresh(token: str, now: datetime | None = None) -> bool:
    try:
        found = json.loads(yes_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(found, dict) or found.get("fingerprint") != fingerprint(token):
        return False
    at = _parse(found.get("at"))
    current = _now(now)
    return at is not None and timedelta(0) <= current - at < timedelta(hours=YES_HOURS)


def remember_yes(token: str, now: datetime | None = None) -> None:
    path = yes_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"fingerprint": fingerprint(token), "at": _iso(_now(now))}) + "\n", encoding="utf-8")


def forget_yes() -> None:
    try:
        os.remove(yes_path())
    except OSError:
        pass
