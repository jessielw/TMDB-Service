"""TMDB episode groups: other orderings of a series' episodes.

A series' `/tv/{id}` response (with `episode_groups` appended) lists only group
summaries. Each group's parts and episodes come from one extra request,
`/tv/episode_group/{id}`, so only series that have groups (roughly a tenth)
cost more requests.

Groups are stored as metadata only: a group (DVD order, production order,
story arcs, the "Seasons" a release follows, ...) and its parts with their
episode range in TMDB's default numbering. Nothing here changes `series_seasons`.

This module imports no service globals, so the parsing and fetching can be
tested without a configured service.
"""

import asyncio
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any

SERIES_APPEND = "alternative_titles,credits,external_ids,keywords,videos,episode_groups"
EPISODE_GROUP_URL = "https://api.themoviedb.org/3/tv/episode_group/{}"

# The key the fetched group details are stored under in a series' API data.
DETAILS_KEY = "episode_group_details"

GROUP_FIELDNAMES = [
    "id",
    "name",
    "description",
    "type",
    "episode_count",
    "group_count",
    "network_id",
    "series_id",
]
PART_FIELDNAMES = [
    "id",
    "name",
    "part_order",
    "locked",
    "episode_count",
    "first_season_number",
    "first_episode_number",
    "last_season_number",
    "last_episode_number",
    "air_date",
    "group_id",
]


def series_url(series_id: int) -> str:
    return f"https://api.themoviedb.org/3/tv/{series_id}?append_to_response={SERIES_APPEND}"


class RateLimiter:
    """Spaces request starts `1 / rate` seconds apart across every caller.

    Each caller reserves the next free slot when it is about to send, so
    extra requests (episode groups) share the same budget as the series
    requests instead of bursting past it.
    """

    def __init__(self, rate: float) -> None:
        self.interval = 1 / rate
        self._next = monotonic()

    async def wait(self) -> None:
        now = monotonic()
        start = max(now, self._next)
        self._next = start + self.interval
        if start > now:
            await asyncio.sleep(start - now)


def group_ids(series_data: dict) -> list[str]:
    """IDs of the groups listed in a `/tv/{id}` response, in TMDB's order."""
    results = (series_data.get("episode_groups") or {}).get("results") or []
    return list(dict.fromkeys(g["id"] for g in results if g.get("id")))


async def attach_episode_groups(
    series_data: dict,
    fetch: Callable[[str], Awaitable[dict | None | bool]],
) -> int:
    """Fetch every listed group's details into `series_data[DETAILS_KEY]`.

    `fetch(url)` returns the JSON, False for a 404, or None after failed
    retries. A group that can't be fetched is left out (the series itself is
    still stored). Returns the number of groups that failed for other reasons
    than a 404.
    """
    details: list[dict] = []
    failed = 0
    for group_id in group_ids(series_data):
        result = await fetch(EPISODE_GROUP_URL.format(group_id))
        if isinstance(result, dict):
            details.append(result)
        elif result is None:
            failed += 1
    series_data[DETAILS_KEY] = details
    return failed


def _order(episode: dict) -> tuple[bool, float]:
    # TMDB orders are usually ints, but can be fractional (e.g. 108.5).
    order = episode.get("order")
    numeric = isinstance(order, (int, float)) and not isinstance(order, bool)
    return (not numeric, order if numeric else 0)


def episode_group_rows(
    series_id: int, details: list[dict]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Rows for `series_episode_groups` and `series_episode_group_parts`.

    A part's first and last episode are its lowest and highest `order`, in
    TMDB's default numbering (Frieren's "Seasons" group: Season 2 runs from
    S1E29 to S1E38). Its `air_date` is the earliest air date among its
    episodes. Duplicate group or part IDs keep the first.
    """
    groups: dict[str, dict[str, Any]] = {}
    parts: dict[str, dict[str, Any]] = {}
    for group in details:
        gid = group.get("id")
        if not gid or gid in groups:
            continue
        groups[gid] = {
            "id": gid,
            "name": group.get("name"),
            "description": group.get("description"),
            "type": group.get("type"),
            "episode_count": group.get("episode_count"),
            "group_count": group.get("group_count"),
            "network_id": (group.get("network") or {}).get("id"),
            "series_id": series_id,
        }
        for part in group.get("groups") or []:
            pid = part.get("id")
            if not pid or pid in parts:
                continue
            episodes = sorted(part.get("episodes") or [], key=_order)
            first = episodes[0] if episodes else {}
            last = episodes[-1] if episodes else {}
            aired = [e["air_date"] for e in episodes if e.get("air_date")]
            parts[pid] = {
                "id": pid,
                "name": part.get("name"),
                "part_order": part.get("order"),
                "locked": part.get("locked"),
                "episode_count": len(episodes),
                "first_season_number": first.get("season_number"),
                "first_episode_number": first.get("episode_number"),
                "last_season_number": last.get("season_number"),
                "last_episode_number": last.get("episode_number"),
                "air_date": min(aired) if aired else None,
                "group_id": gid,
            }
    return list(groups.values()), list(parts.values())
