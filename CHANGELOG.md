# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.5.5] - 2026-12-22

### Fixed

- Changes sync failed on every run once a day exceeded 500 pages of changes, which
  also blocked every later day. It now reads as many pages as TMDB serves (currently
  1000). If a day still has more, the sync completes and reports the number of
  missed changes in the log and by webhook; a full sweep refreshes them.
- Changes sync queried two calendar days per request because TMDB's `end_date` is
  inclusive. Each day is now queried once, on its own.
- A rate limit (429), server error or dropped connection while listing changes is now
  retried instead of failing the whole sync.

## [1.5.4] - 2026-12-15

### Fixed

- Migration `0006` failed with `StringDataRightTruncation`: its revision ID
  (35 characters) did not fit Alembic's `alembic_version.version_num`
  (`varchar(32)`). Renamed to `0006_part_order_float`. The failed run rolled
  back, so the database is still at `0005` and upgrades cleanly.

## [1.5.3] - 2026-12-15

### Fixed

- Migrations crashed with `ModuleNotFoundError: No module named 'psycopg'`.
  SQLAlchemy 2.1 made psycopg 3 the default driver for `postgresql://`; the
  service uses psycopg2, so a bare `postgresql://` / `postgres://`
  `DATABASE_URI` is now pinned to `postgresql+psycopg2://` for SQLAlchemy.
  No config change needed.

## [1.5.2] - 2026-12-15

### Changed

- Updated backend dependencies.

### Fixed

- Full sweep failed with `InvalidTextRepresentation` when TMDB returned a
  fractional episode group part order (`108.5`).
  `series_episode_group_parts.part_order` and its staging column are now
  `double precision`, and episode sorting within a part accepts fractional
  orders. Migration `0006_part_order_float`.

## [1.5.1] - 2026-12-04

### Fixed

- Full sweep failed with `StringDataRightTruncation` when a series listed many
  origin countries (one has 14, 82 characters as stored). `series.origin_country`
  and its staging column are now unbounded `varchar`. Migration
  `0005_series_origin_country_text`.

## [1.5.0] - 2026-12-03

### Added

- Episode groups: every series request appends `episode_groups`, and each listed
  group is fetched from `/tv/episode_group/{id}` (only series that have groups cost
  extra requests). Stored in the new tables `series_episode_groups` and
  `series_episode_group_parts` (a part's episode count, first and last episode in
  TMDB's default numbering, and earliest air date), by both the full sweep and the
  per-series jobs. Migration `0004_episode_groups`.

### Changed

- Series requests share one rate limiter with their episode-group requests, so
  `TMDB_RATE_LIMIT` still bounds the total request rate.

## [1.4.0] - 2026-09-15

### Changed

- Queries are sped up significantly.

## [1.3.0] - 2026-09-14

### Added

- Alembic schema versioning with serialized automatic container migrations.
- Configurable API documentation exposure, trusted proxy handling, and per-IP rate
  limiting.

### Changed

- The API now fails closed when its key is missing or insecure.
- API and webhook errors no longer expose internal exception details.
- Database schema creation is no longer available as an API or queued CLI job.

## [1.2.0] - 2026-09-14

### Added

- Durable job dispatch.

### Changed

- Global job collisions are dropped rather than deferred.
- Updated all dependencies.

### Fixed

- Service not running at all in some scenarios.
- Cron-fired full sweep dies immediately on a type error.
- Rows silently could go stale.
- The changes-sync watermark was advancing over failed items.
- Chunking was disabled on some high volume points.
- A full sweep that refuses to promote still reported success.
- A transient fetch failure during a full sweep deletes the movie.
- The job queue is dropped on every worker start.
- The full sweep leaked its working directory on failure.
- Deleting a movie behaved differently before and after a full sweep.
-

## [1.1.0] - 2025-11-26

### Added

- Rest API, this can be used for one offs or full control via automation instead of the CRON schedule.
- CLI arg `test_webhook`.

### Fixed

- Issue where external ids would sometimes cause the ingestion for an id to fail.
- **Changes sync** is handled intelligently, it will go as far back as 14 days if needed but will also only pull the last 24 hours if it's been ran sooner.

### Changed

- Some small logging changes.
- Updated numerous dependencies.
