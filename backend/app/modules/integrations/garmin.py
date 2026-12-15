"""Garmin Connect, read through the community client.

Why this and not Garmin's official API: the official Health API needs partner
approval, which is an account this project cannot create. Endurain does the same
thing the same way — it signs in to the user's own Garmin Connect account with the
MIT-licensed `garminconnect` client, MFA included — so Garmin is not gated behind
a developer programme at all. Recorded as a substitution in
`docs/media/README.md`'s sibling note, `docs/SUBSTITUTIONS.md`.

What this module will not do: keep his Garmin password. The client caches Garmin's
own session tokens under the data directory (the same thing the phone app does),
and the password is read from the environment for the length of one run.

Nothing here runs on a schedule yet: the CLI in `app/scripts/garmin_import.py`
pulls the activities he has and feeds them through the same importer the web
upload uses, so a Garmin file lands with the same laps, streams and sets as a file
he dragged in by hand.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class GarminUnavailable(RuntimeError):
    """The client is not installed, or Garmin refused the sign-in."""


def _client_module() -> Any:
    try:
        import garminconnect  # noqa: PLC0415  (optional dependency, imported on use)
    except ImportError as exc:  # pragma: no cover - depends on the install
        raise GarminUnavailable(
            "garminconnect is not installed: pip install 'garminconnect>=0.2.19'"
        ) from exc
    return garminconnect


def token_dir() -> Path:
    """Where Garmin's own session tokens are kept between runs."""

    path = Path(get_settings().data_dir) / "garmin"
    path.mkdir(parents=True, exist_ok=True)
    return path


def client(email: str, password: str, mfa: str | None = None) -> Any:
    """A signed-in Garmin client, reusing a cached session when one is still good."""

    module = _client_module()
    tokens = token_dir()
    garmin = module.Garmin(email, password)

    # A cached session first: Garmin rate-limits repeated sign-ins, and a cached
    # session is also what keeps an MFA code from being needed every run.
    try:
        garmin.garth.load(str(tokens))
        garmin.login()
        return garmin
    except Exception:  # noqa: BLE001 - any failure here just means "sign in again"
        pass

    try:
        garmin.login(mfa_code=mfa) if mfa else garmin.login()
    except Exception as exc:  # noqa: BLE001 - the client raises its own types
        raise GarminUnavailable(f"Garmin refused the sign-in: {exc}") from exc

    try:
        garmin.garth.dump(str(tokens))
    except Exception:  # noqa: BLE001 - a session that cannot be cached still works now
        logger.warning("garmin: signed in but could not cache the session")
    return garmin


def activities(garmin: Any, since: date, until: date | None = None) -> list[dict[str, Any]]:
    """The activities Garmin lists between two dates, newest first."""

    end = until or date.today()
    rows = garmin.get_activities_by_date(since.isoformat(), end.isoformat()) or []
    return sorted(rows, key=lambda row: row.get("startTimeLocal") or "", reverse=True)


def activity_file(garmin: Any, activity_id: int | str) -> tuple[bytes, str]:
    """One activity as bytes, and the extension they are in.

    The original FIT is asked for first: it carries the most (sets, laps, streams,
    and the device's own numbers). Garmin does not serve an original for every
    activity — an activity recorded on the phone or synced from another service has
    none — so TCX is the fallback.
    """

    module = _client_module()
    formats = getattr(module.Garmin, "ActivityDownloadFormat", None)
    for name, extension in (("ORIGINAL", "fit"), ("TCX", "tcx")):
        kind = getattr(formats, name, None) if formats else None
        if kind is None:
            continue
        try:
            data = garmin.download_activity(activity_id, dl_fmt=kind)
        except Exception:  # noqa: BLE001 - try the next format
            continue
        if data:
            return data, extension
    raise GarminUnavailable(f"Garmin served no file for activity {activity_id}")


def default_since(days: int = 30) -> date:
    """The window a first run asks for when no start is given."""

    return date.today() - timedelta(days=days)
