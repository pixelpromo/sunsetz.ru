from types import SimpleNamespace

import pytest

from app.database import ydb as ydb_database


@pytest.mark.asyncio
async def test_ydb_pool_requires_endpoint_and_database(monkeypatch) -> None:
    monkeypatch.setattr(
        ydb_database,
        "get_settings",
        lambda: SimpleNamespace(ydb_endpoint=None, ydb_database=None),
    )

    with pytest.raises(RuntimeError, match="YDB_ENDPOINT and YDB_DATABASE"):
        async with ydb_database.ydb_pool():
            pass
