import asyncio
import gzip
import json
import shutil
import traceback
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import time

import aiofiles
import aiohttp
from sqlalchemy import delete

from tmdb_service.episode_groups import RateLimiter, attach_episode_groups, series_url
from tmdb_service.globals import db, global_config, tmdb_logger
from tmdb_service.models.movies import Movie
from tmdb_service.models.series import Series
from tmdb_service.models.service_metadata import get_metadata, set_metadata
from tmdb_service.notifications import update_media_release_webhook_async
from tmdb_service.tmdb_task_utils import (
    delete_items_from_db,
    extract_id_from_tmdb_url,
    get_tmdb_api_headers,
    insert_movie,
    insert_series,
)

RETRY_KEY_MOVIES = "changes_sync_retry_movies"
RETRY_KEY_SERIES = "changes_sync_retry_series"
MAX_RETRY_IDS = 50_000
DOCUMENTED_MAX_PAGE = 500


def _retry_delay(error: Exception, attempt: int) -> float:
    """Return a bounded exponential delay, honoring Retry-After when supplied."""
    headers = getattr(error, "headers", None)
    retry_after = headers.get("Retry-After") if headers else None
    if retry_after:
        try:
            return max(0.0, float(retry_after))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(retry_after)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                tmdb_logger.warning(
                    f"Ignoring invalid Retry-After header: {retry_after!r}."
                )

    return min(2**attempt, 60)


def format_url_with_date(input_str: str) -> str:
    """
    Format TMDB dataset URL with a time delta of 1 day, this prevents
    issues where data sets aren't available due to time issues
    """
    now = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(days=1)
    return input_str.format(
        month=str(now.month).zfill(2), day=str(now.day).zfill(2), year=str(now.year)
    )


def decompress_gz(gz_path: Path, json_path: Path) -> None:
    """Decompress the gz to the appropriate path"""
    with gzip.open(gz_path, "rb") as s_file, open(json_path, "wb") as d_file:
        shutil.copyfileobj(s_file, d_file, 65536)


async def download_and_extract(url: str, gz_path: Path, json_path: Path) -> Path:
    """Asynchronously download datasets from TMDB"""
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            response.raise_for_status()
            if response.status == 200:
                async with aiofiles.open(gz_path, "wb") as f:
                    async for chunk in response.content.iter_chunked(65536):
                        await f.write(chunk)

                # gzip and shutil are sync, so we'll use a thread pool
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, decompress_gz, gz_path, json_path)

                return json_path

            raise Exception("Unable to download TMDB JSON IDs")


async def get_movies_id_url(gz_path: Path, json_path: Path) -> Path:
    """Download TMDB dataset"""
    url = format_url_with_date(
        "http://files.tmdb.org/p/exports/movie_ids_{month}_{day}_{year}.json.gz"
    )
    return await download_and_extract(url, gz_path, json_path)


async def get_series_id_url(gz_path: Path, json_path: Path) -> Path:
    """Download TMDB dataset"""
    url = format_url_with_date(
        "http://files.tmdb.org/p/exports/tv_series_ids_{month}_{day}_{year}.json.gz"
    )
    return await download_and_extract(url, gz_path, json_path)


async def download_tmdb_ids(temp_dir: Path) -> tuple[Path, Path]:
    """Define paths to temp datasets, removes old, downloads new and cleans up after"""
    # paths
    movie_gz = temp_dir / "movie.gz"
    movie_json = temp_dir / "movie_ids.json"
    series_gz = temp_dir / "series.gz"
    series_json = temp_dir / "series_ids.json"

    # movies
    movie_ids = await get_movies_id_url(movie_gz, movie_json)

    # series
    series_ids = await get_series_id_url(series_gz, series_json)

    # clean up gzs
    for item in (movie_gz, series_gz):
        item.unlink()

    return movie_ids, series_ids


def get_movie_urls(ids) -> list[str]:
    """Return list of URLs"""
    return [
        f"https://api.themoviedb.org/3/movie/{tmdb_id}?append_to_response=alternative_titles,credits,"
        f"external_ids,keywords,release_dates,videos"
        for tmdb_id in ids
    ]


def get_series_urls(ids) -> list[str]:
    """Return list of URLs"""
    return [series_url(tmdb_id) for tmdb_id in ids]


async def fetch_tmdb(
    session: aiohttp.ClientSession,
    url: str,
    headers: dict,
) -> dict | None | bool:
    """Fetch TMDB API results"""
    MAX_RETRIES = 10

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            async with session.get(url, headers=headers) as resp:
                if resp.status == 404:
                    tmdb_logger.debug(f"404 Not Found for {url}, skipping retries.")
                    return False
                resp.raise_for_status()
                return await resp.json()
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            if attempt == MAX_RETRIES:
                tmdb_logger.warning(f"Failed to get data from TMDB API ({url} - {e}) ")
                return None
            retry_delay = _retry_delay(e, attempt)
            tmdb_logger.warning(
                f"Retry {attempt}/{MAX_RETRIES} for {url} due to client or timeout "
                f"error; waiting {retry_delay:.1f} seconds."
            )
            await asyncio.sleep(retry_delay)


async def fetch_and_process(
    urls,
    rate_limit,
    max_connections,
    log_prefix,
    process_batch_fn,
    item_type: str,
) -> list[int]:
    semaphore = asyncio.Semaphore(max_connections)
    headers = get_tmdb_api_headers()
    connector = aiohttp.TCPConnector(limit=max_connections)
    # One budget for every request, episode-group requests included.
    limiter = RateLimiter(rate_limit)

    async def limited_fetch(url: str):
        async with semaphore:
            await limiter.wait()
            return await fetch_tmdb(session, url, headers)

    async def fetch_with_semaphore(url_for_task: str):
        api_result = await limited_fetch(url_for_task)
        if item_type == "series" and isinstance(api_result, dict):
            failed_groups = await attach_episode_groups(api_result, limited_fetch)
            if failed_groups:
                tmdb_logger.warning(
                    f"{log_prefix}: {failed_groups} episode group(s) of series "
                    f"{api_result.get('id')} could not be fetched; stored without them."
                )
        return url_for_task, api_result

    results_batch = []
    ids_to_delete = []
    failed_ids: list[int] = []
    total_processed_for_ingest = 0
    exceptions = 0

    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [fetch_with_semaphore(url) for url in urls]
        for i, coro_task in enumerate(asyncio.as_completed(tasks), 1):
            original_url, result_data = await coro_task

            if result_data is False:  # false indicates 404 not found
                item_id = extract_id_from_tmdb_url(original_url)
                if item_id:
                    ids_to_delete.append(item_id)
            elif isinstance(result_data, dict):
                results_batch.append(result_data)
            # result_data is None (other error) or unexpected type
            else:
                exceptions += 1
                item_id = extract_id_from_tmdb_url(original_url)
                if item_id:
                    failed_ids.append(item_id)
                if result_data is not None:
                    tmdb_logger.warning(
                        f"Unexpected result type from fetch_tmdb for {original_url}: {type(result_data)}."
                    )

            if len(results_batch) >= global_config.TMDB_BATCH_INSERT:
                tmdb_logger.info(
                    f"{log_prefix}: inserting batch of {len(results_batch)}."
                )
                failed_ids.extend(process_batch_fn(results_batch))
                total_processed_for_ingest += len(results_batch)
                tmdb_logger.info(
                    f"{log_prefix}: inserted {total_processed_for_ingest}/"
                    f"{len(urls) - len(ids_to_delete) - exceptions}."
                )
                results_batch = []

            if i % 1000 == 0:
                tmdb_logger.info(
                    f"{log_prefix}: progress {i}/{len(urls)} requests completed."
                )

        # insert any remaining results
        if results_batch:
            failed_ids.extend(process_batch_fn(results_batch))
            total_processed_for_ingest += len(results_batch)
            tmdb_logger.info(
                f"{log_prefix} Inserted {total_processed_for_ingest}/{len(urls) - len(ids_to_delete) - exceptions}."
            )

        # perform deletions after all fetches are done
        if ids_to_delete:
            tmdb_logger.info(
                f"{log_prefix}: Attempting to delete {len(ids_to_delete)} "
                f"{item_type}(s) if they exist in the database due to 404 responses."
            )
            delete_items_from_db(ids_to_delete, item_type)

    tmdb_logger.debug(
        f"{log_prefix} {exceptions} exceptions out of {len(urls)} requests. "
        f"{len(ids_to_delete)} items marked for deletion."
    )
    return failed_ids


async def ingest_single_movie(movie_id: int) -> None:
    """Fetch a single movie from TMDB API and add to the database"""
    url = (
        f"https://api.themoviedb.org/3/movie/{movie_id}?append_to_response=alternative_titles,credits,"
        f"external_ids,keywords,release_dates,videos"
    )
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=get_tmdb_api_headers()) as response:
            response.raise_for_status()
            data = await response.json()
            insert_movie(data)


async def ingest_single_series(series_id: int):
    """Fetch a single series from TMDB API and add to the database"""
    headers = get_tmdb_api_headers()
    async with aiohttp.ClientSession() as session:
        async with session.get(series_url(series_id), headers=headers) as response:
            response.raise_for_status()
            data = await response.json()
        failed_groups = await attach_episode_groups(
            data, lambda url: fetch_tmdb(session, url, headers)
        )
        if failed_groups:
            tmdb_logger.warning(
                f"{failed_groups} episode group(s) of series {series_id} could not "
                "be fetched; stored without them."
            )
        insert_series(data)


def add_movies(movies_data: Sequence[dict]) -> list[int]:
    """Add fetched TMDB API data and return IDs that failed to insert."""
    failed: list[int] = []
    for movie in movies_data:
        try:
            insert_movie(movie)
        except Exception as e:
            movie_id = movie.get("id")
            if movie_id is not None:
                failed.append(movie_id)
            msg = f"{e}\n{traceback.format_exc()}"
            tmdb_logger.error(msg)
    return failed


def add_series(series_data: Sequence[dict]) -> list[int]:
    """Add fetched TMDB API data and return IDs that failed to insert."""
    failed: list[int] = []
    for series in series_data:
        try:
            insert_series(series)
        except Exception as e:
            series_id = series.get("id")
            if series_id is not None:
                failed.append(series_id)
            msg = f"{e}\n{traceback.format_exc()}"
            tmdb_logger.error(msg)
    return failed


async def update_missing_ids():
    temp_dir = global_config.temp_working_dir / "tmdb_temp_missing"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir()

    # download latest datasets
    movie_ids_path, series_ids_path = await download_tmdb_ids(temp_dir)

    # load all IDs from DB
    with db() as session:
        db_movie_ids = set(r[0] for r in session.query(Movie.id).all())
        db_series_ids = set(r[0] for r in session.query(Series.id).all())

    # find missing movie IDs
    missing_movie_ids = []
    with open(movie_ids_path, "r", encoding="utf-8") as f:
        for line in f:
            data = json.loads(line)
            if data.get("adult") is True:
                continue
            if data["id"] not in db_movie_ids:
                missing_movie_ids.append(data["id"])

    # find missing series IDs
    missing_series_ids = []
    with open(series_ids_path, "r", encoding="utf-8") as f:
        for line in f:
            data = json.loads(line)
            if data.get("adult") is True:
                continue
            if data["id"] not in db_series_ids:
                missing_series_ids.append(data["id"])

    tmdb_logger.info(
        f"Missing movies: {len(missing_movie_ids)}, missing series: {len(missing_series_ids)}"
    )

    # ingest only missing IDs
    if missing_movie_ids:
        movie_urls = get_movie_urls(missing_movie_ids)
        await fetch_and_process(
            movie_urls,
            rate_limit=global_config.TMDB_RATE_LIMIT
            * global_config.TMDB_MAX_CONNECTIONS,
            max_connections=global_config.TMDB_MAX_CONNECTIONS,
            log_prefix="Missing movies",
            process_batch_fn=add_movies,
            item_type="movie",
        )

    if missing_series_ids:
        series_urls = get_series_urls(missing_series_ids)
        await fetch_and_process(
            series_urls,
            rate_limit=global_config.TMDB_RATE_LIMIT
            * global_config.TMDB_MAX_CONNECTIONS,
            max_connections=global_config.TMDB_MAX_CONNECTIONS,
            log_prefix="Missing series",
            process_batch_fn=add_series,
            item_type="series",
        )


async def prune_deleted_records():
    """
    Downloads latest TMDB ID lists and deletes local records
    (Movies, Series) that are no longer present in the exports.
    """
    start_time = time()
    tmdb_logger.info("Starting pruning of deleted TMDB records...")
    temp_dir = global_config.temp_working_dir / "tmdb_temp_prune"
    if temp_dir.exists():
        shutil.rmtree(temp_dir)
    temp_dir.mkdir()

    try:
        # 1. Download latest ID lists
        tmdb_logger.info("Downloading latest TMDB ID export files...")
        movie_ids_path, series_ids_path = await download_tmdb_ids(temp_dir)
        if not movie_ids_path or not series_ids_path:
            raise RuntimeError(
                "Failed to download one or both ID files; aborting prune."
            )

        # 2. Load all IDs from TMDB export files into sets
        tmdb_logger.info("Loading IDs from TMDB export files...")
        tmdb_movie_ids = set()
        tmdb_series_ids = set()

        try:
            with open(movie_ids_path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        data = json.loads(line)
                        # No adult filter needed here, we want all valid IDs from the export
                        tmdb_movie_ids.add(data["id"])
                    except (json.JSONDecodeError, KeyError):
                        tmdb_logger.warning(
                            f"Skipping invalid line in movie ID file: {line.strip()}"
                        )
                        continue
            tmdb_logger.info(
                f"Loaded {len(tmdb_movie_ids)} movie IDs from TMDB export."
            )

            with open(series_ids_path, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        data = json.loads(line)
                        tmdb_series_ids.add(data["id"])
                    except (json.JSONDecodeError, KeyError):
                        tmdb_logger.warning(
                            f"Skipping invalid line in series ID file: {line.strip()}"
                        )
                        continue
            tmdb_logger.info(
                f"Loaded {len(tmdb_series_ids)} series IDs from TMDB export."
            )

        except Exception as e:
            tmdb_logger.error(f"Error reading ID export files: {e}")
            raise  # Re-raise to abort if files can't be read

        # 3. Load all IDs from local database tables into sets
        tmdb_logger.info("Loading IDs from local database...")
        local_movie_ids = set()
        local_series_ids = set()
        try:
            with db() as session:
                local_movie_ids = set(r[0] for r in session.query(Movie.id).all())
                tmdb_logger.info(
                    f"Found {len(local_movie_ids)} movie IDs in local database."
                )
                local_series_ids = set(r[0] for r in session.query(Series.id).all())
                tmdb_logger.info(
                    f"Found {len(local_series_ids)} series IDs in local database."
                )
        except Exception as e:
            tmdb_logger.error(f"Error querying local database IDs: {e}")
            raise  # Re-raise to abort if DB query fails

        # 4. Find IDs to delete (present locally, but not in TMDB exports)
        movie_ids_to_delete = local_movie_ids - tmdb_movie_ids
        series_ids_to_delete = local_series_ids - tmdb_series_ids

        tmdb_logger.info(f"Found {len(movie_ids_to_delete)} movies to prune.")
        tmdb_logger.info(f"Found {len(series_ids_to_delete)} series to prune.")

        # 5. Perform deletions (using bulk delete for efficiency)
        if movie_ids_to_delete:
            tmdb_logger.info("Deleting movies...")
            # Convert set to list for potential chunking if needed, though usually fine
            movie_ids_list = list(movie_ids_to_delete)
            try:
                with db() as session:
                    # Use SQLAlchemy Core delete for bulk operation
                    stmt = delete(Movie).where(Movie.id.in_(movie_ids_list))
                    result = session.execute(stmt)
                    session.commit()
                    tmdb_logger.info(f"Deleted {result.rowcount} movies.")
            except Exception as e:
                tmdb_logger.error(f"Error deleting movies: {e}")
                raise

        if series_ids_to_delete:
            tmdb_logger.info("Deleting series...")
            series_ids_list = list(series_ids_to_delete)
            try:
                with db() as session:
                    stmt = delete(Series).where(Series.id.in_(series_ids_list))
                    result = session.execute(stmt)
                    session.commit()
                    tmdb_logger.info(f"Deleted {result.rowcount} series.")
            except Exception as e:
                tmdb_logger.error(f"Error deleting series: {e}")
                raise

    except Exception as e:
        tmdb_logger.error(f"Error during prune operation: {e}")
        tmdb_logger.error(traceback.format_exc())
        raise
    finally:
        # Clean up temp directory
        shutil.rmtree(temp_dir)
        tmdb_logger.debug(f"Cleaned up temp directory {temp_dir}")

    end_time = time()
    tmdb_logger.info(
        f"Pruning completed: Elapsed time = {end_time - start_time:.2f} seconds"
    )


async def fetch_all_tmdb_changes(endpoint: str, day: str) -> tuple[list[dict], int]:
    """
    Fetch the IDs changed on one UTC day (YYYY-MM-DD).

    Returns the results and how many more TMDB reported but would not serve.
    """
    url = f"https://api.themoviedb.org/3/{endpoint}?start_date={day}&end_date={day}"
    headers = get_tmdb_api_headers()

    max_attempts = 6
    attempt = 1
    results = []
    page = 1
    total_pages = 1
    total_results = 0

    async with aiohttp.ClientSession() as session:
        while page <= total_pages:
            try:
                async with session.get(f"{url}&page={page}", headers=headers) as resp:
                    # TMDB documents a 500-page cap but serves 1000 here (December
                    # 2026), so page until it refuses instead of assuming either.
                    if resp.status == 400 and page > DOCUMENTED_MAX_PAGE:
                        return results, max(0, total_results - len(results))
                    resp.raise_for_status()
                    data = await resp.json()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                status = getattr(e, "status", None)
                rejected = status is not None and 400 <= status < 500 and status != 429
                if rejected or attempt == max_attempts:
                    raise
                delay = _retry_delay(e, attempt)
                tmdb_logger.warning(
                    f"Retry {attempt}/{max_attempts - 1} for {endpoint} {day} page "
                    f"{page} ({e}); waiting {delay:.1f} seconds."
                )
                await asyncio.sleep(delay)
                attempt += 1
                continue
            attempt = 1
            results.extend(data.get("results", []))
            total_pages = data.get("total_pages", 1)
            total_results = data.get("total_results", 0)
            page += 1

    return results, 0


async def process_tmdb_changes_sync():
    """Sync only changed movies and series from TMDB."""
    # Get the last sync time and failures from the previous run.
    with db() as session:
        last_sync = get_metadata(session, "last_changes_sync")
        retry_movies = json.loads(get_metadata(session, RETRY_KEY_MOVIES) or "[]")
        retry_series = json.loads(get_metadata(session, RETRY_KEY_SERIES) or "[]")

    if last_sync:
        start_date = datetime.fromisoformat(last_sync)
        # ensure we don't query more than 14 days (TMDB API limit)
        earliest_allowed = datetime.now(timezone.utc) - timedelta(days=14)
        if start_date < earliest_allowed:
            warning = (
                f"Last sync was {start_date}, more than 14 days ago. "
                "Using the 14-day lookback limit; a full sweep is required to fill "
                "the older gap."
            )
            tmdb_logger.warning(warning)
            await update_media_release_webhook_async(
                f"**TMDB Service data gap:** {warning}"
            )
            start_date = earliest_allowed
    else:
        # first run: look back 14 days (max allowed by TMDB)
        start_date = datetime.now(timezone.utc) - timedelta(days=14)
        tmdb_logger.info("No previous sync found, using 14-day look back.")

    end_date = datetime.now(timezone.utc)

    all_movie_ids = []
    all_series_ids = []
    gaps: list[str] = []

    # TMDB treats end_date as inclusive and caps the pages per query, so query each
    # calendar day on its own.
    current_day = start_date.date()
    while current_day <= end_date.date():
        day = current_day.isoformat()
        tmdb_logger.info(f"Syncing changes for {day}")

        movie_changes, missed_movies = await fetch_all_tmdb_changes(
            "movie/changes", day
        )
        day_movie_ids = [
            item["id"] for item in movie_changes if item.get("adult") is not True
        ]
        all_movie_ids.extend(day_movie_ids)

        series_changes, missed_series = await fetch_all_tmdb_changes("tv/changes", day)
        day_series_ids = [
            item["id"] for item in series_changes if item.get("adult") is not True
        ]
        all_series_ids.extend(day_series_ids)

        tmdb_logger.info(
            f"{day}: {len(day_movie_ids)} movies, {len(day_series_ids)} series"
        )
        # Retrying cannot reach these, so report them rather than block every later day.
        for missed, label in ((missed_movies, "movie"), (missed_series, "series")):
            if missed:
                gaps.append(f"{missed} {label} changes on {day}")
                tmdb_logger.warning(
                    f"{day}: TMDB's page limit hides {missed} {label} changes."
                )

        current_day += timedelta(days=1)

    # Deduplicate IDs and fold in failures carried over from the previous run.
    movie_ids = list(set(all_movie_ids) | set(retry_movies))
    series_ids = list(set(all_series_ids) | set(retry_series))

    tmdb_logger.info(
        f"Total unique changes: {len(movie_ids)} movies, {len(series_ids)} series "
        f"({len(retry_movies)} movie / {len(retry_series)} series retries carried over)."
    )

    # fetch and update changed movies
    failed_movies: list[int] = []
    if movie_ids:
        movie_urls = get_movie_urls(movie_ids)
        failed_movies = await fetch_and_process(
            movie_urls,
            rate_limit=global_config.TMDB_RATE_LIMIT
            * global_config.TMDB_MAX_CONNECTIONS,
            max_connections=global_config.TMDB_MAX_CONNECTIONS,
            log_prefix="Changes sync movies",
            process_batch_fn=add_movies,
            item_type="movie",
        )

    # fetch and update changed series
    failed_series: list[int] = []
    if series_ids:
        series_urls = get_series_urls(series_ids)
        failed_series = await fetch_and_process(
            series_urls,
            rate_limit=global_config.TMDB_RATE_LIMIT
            * global_config.TMDB_MAX_CONNECTIONS,
            max_connections=global_config.TMDB_MAX_CONNECTIONS,
            log_prefix="Changes sync series",
            process_batch_fn=add_series,
            item_type="series",
        )

    if failed_movies or failed_series:
        tmdb_logger.warning(
            f"Changes sync: {len(failed_movies)} movies and {len(failed_series)} series "
            f"failed and will be retried on the next run."
        )

    if len(failed_movies) > MAX_RETRY_IDS or len(failed_series) > MAX_RETRY_IDS:
        tmdb_logger.error(
            f"Changes sync retry backlog exceeded the {MAX_RETRY_IDS}-ID limit; "
            f"the next full sweep must recover the truncated failures."
        )

    # Advance to the end of the window actually queried and persist retry backlogs in
    # the same transaction.
    with db() as session:
        set_metadata(session, "last_changes_sync", end_date.isoformat())
        set_metadata(
            session, RETRY_KEY_MOVIES, json.dumps(failed_movies[:MAX_RETRY_IDS])
        )
        set_metadata(
            session, RETRY_KEY_SERIES, json.dumps(failed_series[:MAX_RETRY_IDS])
        )
        session.commit()
    tmdb_logger.info("Changes sync metadata timestamp updated.")

    if gaps:
        warning = (
            f"TMDB's page limit hid {', '.join(gaps)}. "
            "A full sweep is required to refresh them."
        )
        tmdb_logger.warning(warning)
        await update_media_release_webhook_async(
            f"**TMDB Service data gap:** {warning}"
        )
