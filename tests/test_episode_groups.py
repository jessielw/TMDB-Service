import asyncio
import importlib
import logging
import os
import sys
from pathlib import Path
from time import monotonic
from types import ModuleType, SimpleNamespace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from tests.test_migrations import isolated_database_uri, migrate_uri  # noqa: F401
from tmdb_service.episode_groups import (
    DETAILS_KEY,
    EPISODE_GROUP_URL,
    GROUP_FIELDNAMES,
    PART_FIELDNAMES,
    RateLimiter,
    attach_episode_groups,
    episode_group_rows,
    group_ids,
    series_url,
)

FRIEREN = 209867


def episodes(season, first, last, aired="2023-09-29"):
    # TMDB lists a part's episodes with an `order`; shuffled on purpose.
    eps = [
        {
            "season_number": season,
            "episode_number": n,
            "order": i,
            "air_date": aired if n != first + 1 else "2023-09-01",
        }
        for i, n in enumerate(range(first, last + 1))
    ]
    return list(reversed(eps))


SEASONS_GROUP = {
    "id": "64aaa0000000000000000006",
    "name": "Seasons",
    "description": "",
    "type": 6,
    "episode_count": 38,
    "group_count": 2,
    "network": {"id": 98, "name": "TV Tokyo"},
    "groups": [
        {
            "id": "64aaa0000000000000000061",
            "name": "Season 1",
            "order": 1,
            "locked": True,
            "episodes": episodes(1, 1, 28),
        },
        {
            "id": "64aaa0000000000000000062",
            "name": "Season 2",
            "order": 2,
            "locked": True,
            "episodes": episodes(1, 29, 38),
        },
    ],
}

ARCS_GROUP = {
    "id": "64aaa0000000000000000005",
    "name": "Story Arcs",
    "type": 5,
    "episode_count": 0,
    "group_count": 1,
    "network": None,
    "groups": [{"id": "64aaa0000000000000000051", "name": "Empty", "order": 0}],
}


def test_series_url_appends_episode_groups():
    assert series_url(1399).startswith("https://api.themoviedb.org/3/tv/1399?")
    assert "episode_groups" in series_url(1399).split("append_to_response=")[1]


def test_group_rows_use_release_style_parts():
    groups, parts = episode_group_rows(FRIEREN, [SEASONS_GROUP, ARCS_GROUP])
    assert groups[0] == {
        "id": SEASONS_GROUP["id"],
        "name": "Seasons",
        "description": "",
        "type": 6,
        "episode_count": 38,
        "group_count": 2,
        "network_id": 98,
        "series_id": FRIEREN,
    }
    assert groups[1]["network_id"] is None
    assert [list(g) for g in groups] == [GROUP_FIELDNAMES] * 2
    by_name = {p["name"]: p for p in parts}
    # Season 2 of this ordering is S1E29-S1E38 in TMDB's default numbering.
    assert by_name["Season 2"] == {
        "id": "64aaa0000000000000000062",
        "name": "Season 2",
        "part_order": 2,
        "locked": True,
        "episode_count": 10,
        "first_season_number": 1,
        "first_episode_number": 29,
        "last_season_number": 1,
        "last_episode_number": 38,
        "air_date": "2023-09-01",
        "group_id": SEASONS_GROUP["id"],
    }
    assert by_name["Season 1"]["episode_count"] == 28
    assert by_name["Empty"]["episode_count"] == 0
    assert by_name["Empty"]["first_episode_number"] is None
    assert all(list(p) == PART_FIELDNAMES for p in parts)


def test_group_rows_keep_the_first_of_duplicate_ids():
    renamed = {**SEASONS_GROUP, "name": "Seasons (copy)"}
    groups, parts = episode_group_rows(FRIEREN, [SEASONS_GROUP, renamed])
    assert [g["name"] for g in groups] == ["Seasons"]
    assert len(parts) == 2


def test_group_ids_from_series_response():
    data = {"episode_groups": {"results": [{"id": "a"}, {"id": "b"}, {"id": "a"}]}}
    assert group_ids(data) == ["a", "b"]
    assert group_ids({}) == []
    assert group_ids({"episode_groups": None}) == []


def test_attach_keeps_fetched_groups_and_counts_failures():
    data = {
        "episode_groups": {"results": [{"id": "ok"}, {"id": "gone"}, {"id": "down"}]}
    }
    answers = {"ok": {"id": "ok", "groups": []}, "gone": False, "down": None}
    asked = []

    async def fetch(url):
        asked.append(url)
        return answers[url.rsplit("/", 1)[1]]

    failed = asyncio.run(attach_episode_groups(data, fetch))
    assert failed == 1  # a 404 is not a failure
    assert data[DETAILS_KEY] == [{"id": "ok", "groups": []}]
    assert asked == [EPISODE_GROUP_URL.format(i) for i in ("ok", "gone", "down")]


def test_attach_without_groups_makes_no_requests():
    async def fetch(url):
        raise AssertionError("no request expected")

    data = {"episode_groups": {"results": []}}
    assert asyncio.run(attach_episode_groups(data, fetch)) == 0
    assert data[DETAILS_KEY] == []


def test_rate_limiter_spaces_concurrent_callers():
    limiter = RateLimiter(rate=20)
    starts = []

    async def call():
        await limiter.wait()
        starts.append(monotonic())

    async def main():
        await asyncio.gather(*(call() for _ in range(6)))

    asyncio.run(main())
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    assert min(gaps) >= 0.04  # 1 / 20 s, with timer slack


SERVICE_MODULES = (
    "tmdb_service.tasks",
    "tmdb_service.tmdb_task_utils",
    "tmdb_service.notifications",
    "tmdb_service.tmdb_to_csv.series",
    "tmdb_service.tmdb_to_csv.movies",
)


@pytest.fixture
def fake_globals(monkeypatch):
    """Import service modules without a configured service (Config needs Docker)."""
    fake = ModuleType("tmdb_service.globals")
    fake.global_config = SimpleNamespace(  # type: ignore[reportAttributeAccessIssue]
        TMDB_READ_ACCESS_TOKEN="unused",
        TMDB_RATE_LIMIT=1,
        TMDB_MAX_CONNECTIONS=1,
        TMDB_BATCH_INSERT=1,
        DATABASE_URI="postgresql://unused",
    )
    fake.tmdb_logger = logging.getLogger("tmdb.episode-group-tests")  # type: ignore[reportAttributeAccessIssue]
    fake.db = None  # type: ignore[reportAttributeAccessIssue]
    # Modules bound to the real globals are swapped out for the test and
    # restored afterwards (monkeypatch undoes after this fixture's teardown).
    for name in SERVICE_MODULES:
        if name in sys.modules:
            monkeypatch.delitem(sys.modules, name)
    monkeypatch.setitem(sys.modules, "tmdb_service.globals", fake)
    yield fake
    for name in SERVICE_MODULES:
        sys.modules.pop(name, None)


def test_sweep_writes_and_copies_the_same_columns(fake_globals):
    series_csv = importlib.import_module("tmdb_service.tmdb_to_csv.series")
    copies = {
        table: columns
        for table, columns, _ in series_csv.get_series_copy_commands(Path("base"))
    }
    for table in ("series_episode_groups", "series_episode_group_parts"):
        assert copies[f"staging_{table}"] == series_csv.SERIES_FIELDNAMES[table]
        assert table in series_csv.get_series_dedup_sets()
        assert table in series_csv.get_series_csvs(Path("b"))
    # Groups load before their parts (the staging foreign key needs them).
    order = list(copies)
    assert order.index("staging_series_episode_groups") < order.index(
        "staging_series_episode_group_parts"
    )
    assert order.index("staging_series") < order.index("staging_series_episode_groups")


requires_db = pytest.mark.skipif(
    not os.environ.get("TMDB_TEST_DATABASE_URI"),
    reason="TMDB_TEST_DATABASE_URI is required for PostgreSQL tests",
)


@requires_db
def test_insert_series_replaces_episode_groups(
    monkeypatch,
    fake_globals,
    isolated_database_uri,  # noqa: F811
):
    migrate_uri(monkeypatch, isolated_database_uri)
    engine = create_engine(isolated_database_uri)
    fake_globals.db = sessionmaker(bind=engine)
    utils = importlib.import_module("tmdb_service.tmdb_task_utils")

    def stored():
        with engine.connect() as c:
            groups = c.execute(
                text(
                    "SELECT id, name, series_id FROM series_episode_groups ORDER BY id"
                )
            ).all()
            parts = c.execute(
                text(
                    "SELECT name, first_episode_number, last_episode_number, "
                    "air_date::date::text, group_id "
                    "FROM series_episode_group_parts ORDER BY part_order, name"
                )
            ).all()
        return groups, parts

    try:
        series = {"id": FRIEREN, "name": "Frieren", "seasons": []}
        utils.insert_series({**series, DETAILS_KEY: [SEASONS_GROUP, ARCS_GROUP]})
        groups, parts = stored()
        assert [(g.name, g.series_id) for g in groups] == [
            ("Story Arcs", FRIEREN),
            ("Seasons", FRIEREN),
        ]
        assert ("Season 2", 29, 38, "2023-09-01", SEASONS_GROUP["id"]) in parts
        assert len(parts) == 3

        # A re-fetch replaces them: the arcs group is gone, a part changed.
        changed = {
            **SEASONS_GROUP,
            "groups": [
                SEASONS_GROUP["groups"][0],
                {**SEASONS_GROUP["groups"][1], "episodes": episodes(1, 29, 40)},
            ],
        }
        utils.insert_series({**series, DETAILS_KEY: [changed]})
        groups, parts = stored()
        assert [g.name for g in groups] == ["Seasons"]
        assert [(p.name, p.last_episode_number) for p in parts] == [
            ("Season 1", 28),
            ("Season 2", 40),
        ]

        # Data without fetched groups leaves them alone.
        utils.insert_series(series)
        assert stored()[0] == groups

        # Deleting the series removes its groups and their parts.
        utils.delete_items_from_db([FRIEREN], "series")
        assert stored() == ([], [])
    finally:
        engine.dispose()
