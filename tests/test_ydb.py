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


class FakePool:
    def __init__(self):
        self.query = None
        self.parameters = None

    async def execute_with_retries(self, query, parameters):
        self.query = query
        self.parameters = parameters
        return []


@pytest.mark.asyncio
async def test_execute_binds_parameters_from_declarations() -> None:
    import ydb

    pool = FakePool()
    await ydb_database.execute(
        pool,
        "DECLARE $telegram_id AS Int64; DECLARE $name AS Utf8;",
        {"$telegram_id": 42, "$name": "Tallinn"},
    )
    assert pool.parameters["$telegram_id"] == (42, ydb.PrimitiveType.Int64)
    assert pool.parameters["$name"] == ("Tallinn", ydb.PrimitiveType.Utf8)


@pytest.mark.asyncio
async def test_execute_rejects_undeclared_parameter() -> None:
    pool = FakePool()
    with pytest.raises(ValueError, match="Missing YQL DECLARE"):
        await ydb_database.execute(pool, "SELECT 1;", {"$unexpected": 1})
