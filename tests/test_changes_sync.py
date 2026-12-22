import asyncio
import importlib
import json
import logging
import sys
from datetime import datetime, timedelta, timezone
from types import ModuleType, SimpleNamespace

import aiohttp
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from tmdb_service.models.service_metadata import (
    ServiceMetadata,
    get_metadata,
    set_metadata,
)


@pytest.fixture
def tasks(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool)
    ServiceMetadata.__table__.create(engine)
    fake = ModuleType("tmdb_service.globals")
    fake.db = sessionmaker(bind=engine)
    fake.tmdb_logger = logging.getLogger("test-changes-sync")
    fake.global_config = SimpleNamespace(
        TMDB_READ_ACCESS_TOKEN="token",
        TMDB_RATE_LIMIT=1,
        TMDB_MAX_CONNECTIONS=1,
        WEBHOOK_ENABLED=False,
    )
    names = (
        "tmdb_service.tasks",
        "tmdb_service.tmdb_task_utils",
        "tmdb_service.notifications",
    )
    for name in names:
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.setitem(sys.modules, "tmdb_service.globals", fake)
    yield importlib.import_module("tmdb_service.tasks")
    for name in names:
        sys.modules.pop(name, None)
    engine.dispose()


def fake_tmdb(monkeypatch, tasks, total_pages, served_pages, failures=()):
    """Stand in for TMDB, refusing pages past `served_pages` with a 400."""
    failures = list(failures)

    class Response:
        def __init__(self, url):
            self.page = int(url.rsplit("page=", 1)[1])
            self.status = 200 if self.page <= served_pages else 400
            if failures:
                self.status = failures.pop(0)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        def raise_for_status(self):
            if self.status >= 400:
                request = SimpleNamespace(real_url="https://tmdb.test")
                raise aiohttp.ClientResponseError(request, (), status=self.status)

        async def json(self):
            return {
                "results": [{"id": self.page}],
                "total_pages": total_pages,
                "total_results": total_pages,
            }

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        def get(self, url, headers):
            return Response(url)

    monkeypatch.setattr(tasks.aiohttp, "ClientSession", Session)


@pytest.mark.parametrize(
    "total,served,missed", [(3, 1000, 0), (738, 1000, 0), (1704, 1000, 704)]
)
def test_fetch_reads_every_page_tmdb_serves(monkeypatch, tasks, total, served, missed):
    fake_tmdb(monkeypatch, tasks, total, served)
    results, gap = asyncio.run(
        tasks.fetch_all_tmdb_changes("movie/changes", "2026-12-20")
    )
    assert len(results) == min(total, served)
    assert gap == missed


def test_fetch_still_fails_on_other_bad_requests(monkeypatch, tasks):
    fake_tmdb(monkeypatch, tasks, total_pages=5, served_pages=2)
    with pytest.raises(aiohttp.ClientResponseError):
        asyncio.run(tasks.fetch_all_tmdb_changes("movie/changes", "2026-12-20"))


def test_fetch_retries_rate_limits_then_gives_up(monkeypatch, tasks):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(tasks.asyncio, "sleep", sleep)
    fake_tmdb(monkeypatch, tasks, 3, 1000, failures=[429, 503])
    results, gap = asyncio.run(
        tasks.fetch_all_tmdb_changes("movie/changes", "2026-12-20")
    )
    assert [r["id"] for r in results] == [1, 2, 3]
    assert (gap, waits) == (0, [2, 4])

    fake_tmdb(monkeypatch, tasks, 3, 1000, failures=[429] * 6)
    with pytest.raises(aiohttp.ClientResponseError):
        asyncio.run(tasks.fetch_all_tmdb_changes("movie/changes", "2026-12-20"))


def test_sync_queries_each_day_once_and_advances_past_a_gap(monkeypatch, tasks):
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=2)
    days = [(start + timedelta(days=n)).date().isoformat() for n in range(3)]
    with tasks.db() as session:
        set_metadata(session, "last_changes_sync", start.isoformat())
        session.commit()

    queried, processed, webhooks = [], {}, []

    async def fetch(endpoint, day):
        queried.append((endpoint, day))
        item_id = days.index(day) + 1
        missed = 70325 if (endpoint, day) == ("movie/changes", days[1]) else 0
        return [{"id": item_id}, {"id": 99, "adult": True}], missed

    async def process(urls, item_type, **_):
        processed[item_type] = len(urls)
        return [7] if item_type == "movie" else []

    async def webhook(message):
        webhooks.append(message)

    monkeypatch.setattr(tasks, "fetch_all_tmdb_changes", fetch)
    monkeypatch.setattr(tasks, "fetch_and_process", process)
    monkeypatch.setattr(tasks, "update_media_release_webhook_async", webhook)
    asyncio.run(tasks.process_tmdb_changes_sync())

    assert queried == [(e, d) for d in days for e in ("movie/changes", "tv/changes")]
    assert processed == {"movie": 3, "series": 3}
    assert len(webhooks) == 1
    assert f"70325 movie changes on {days[1]}" in webhooks[0]
    with tasks.db() as session:
        assert datetime.fromisoformat(get_metadata(session, "last_changes_sync")) >= now
        assert json.loads(get_metadata(session, tasks.RETRY_KEY_MOVIES)) == [7]
