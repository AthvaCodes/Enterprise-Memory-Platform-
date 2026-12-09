"""One-time transfer of a local SQLite database into the configured PostgreSQL database.

Run from ``backend`` with SOURCE_DATABASE_URL and DATABASE_URL set. This script
refuses to write into a non-empty target database.
"""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.core.database import Base, engine as target_engine
from app.models import db_models  # noqa: F401 - register all tables on Base
from app.services.storage import store_upload


def migrate() -> dict[str, int]:
    source_url = os.environ.get("SOURCE_DATABASE_URL", "")
    if not source_url.startswith("sqlite:"):
        raise RuntimeError("SOURCE_DATABASE_URL must point to the local SQLite database.")
    if target_engine.dialect.name != "postgresql":
        raise RuntimeError("DATABASE_URL must point to PostgreSQL.")

    source_engine = create_engine(source_url)
    source_inspector = inspect(source_engine)
    target_inspector = inspect(target_engine)
    with target_engine.connect() as check:
        for table in Base.metadata.sorted_tables:
            if target_inspector.has_table(table.name) and check.execute(text(f'SELECT COUNT(*) FROM "{table.name}"')).scalar_one():
                raise RuntimeError("Target database is not empty; migration stopped to avoid overwriting data.")

    Base.metadata.create_all(target_engine)
    storage_migrated = 0
    storage_missing = 0
    counts: dict[str, int] = {}
    with source_engine.connect() as source, target_engine.begin() as target:
        for table in Base.metadata.sorted_tables:
            if not source_inspector.has_table(table.name):
                counts[table.name] = 0
                continue
            source_columns = {column["name"] for column in source_inspector.get_columns(table.name)}
            rows = [dict(row) for row in source.execute(table.select()).mappings().all()]
            if table.name == "documents":
                for row in rows:
                    old_path = row.get("storage_path") or ""
                    if not old_path:
                        continue
                    local_path = Path(old_path)
                    if not local_path.is_file():
                        storage_missing += 1
                        continue
                    row["storage_path"] = store_upload(row.get("filename") or local_path.name, local_path.read_bytes())
                    storage_migrated += 1
            rows = [{key: value for key, value in row.items() if key in source_columns and key in table.c} for row in rows]
            if rows:
                target.execute(table.insert(), rows)
            counts[table.name] = len(rows)

    with target_engine.begin() as target:
        for table in Base.metadata.sorted_tables:
            if "id" in table.c and target_engine.dialect.name == "postgresql":
                target.execute(
                    text(f"SELECT setval(pg_get_serial_sequence(:table_name, 'id'), COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table.name}"),
                    {"table_name": table.name},
                )
    counts["uploaded_files_copied_to_local_storage"] = storage_migrated
    counts["uploaded_files_missing_from_local_disk"] = storage_missing
    return counts


if __name__ == "__main__":
    results = migrate()
    for name, count in results.items():
        print(f"{name}: {count}")
