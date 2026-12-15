"""SQLAlchemy URL helper.

SQLAlchemy 2.1 made psycopg (v3) the default driver for `postgresql://`.
This service is built on psycopg2 (COPY via `copy_expert`, the job queue),
so a bare scheme is pinned to psycopg2. An explicit driver is left alone.
"""


def sqlalchemy_url(uri: str) -> str:
    uri = uri.strip()
    for scheme in ("postgresql://", "postgres://"):
        if uri.startswith(scheme):
            return "postgresql+psycopg2://" + uri[len(scheme) :]
    return uri
