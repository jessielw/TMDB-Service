import re
from pathlib import Path


def test_revision_ids_fit_alembic_version_column():
    """alembic_version.version_num is varchar(32)."""
    versions = Path(__file__).parents[1] / "tmdb_service" / "migrations" / "versions"
    for path in versions.glob("*.py"):
        match = re.search(r'^revision = "([^"]+)"', path.read_text(), re.M)
        if match:
            assert len(match.group(1)) <= 32, path.name
