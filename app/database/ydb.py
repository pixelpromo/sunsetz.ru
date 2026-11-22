"""Small async YDB connection boundary for serverless invocations.

The driver and session pool live only for the duration of one function invocation.
Credentials are resolved by the official SDK from the runtime environment.
"""
from collections.abc import AsyncIterator
import re
from contextlib import asynccontextmanager
from typing import Any

import ydb

from app.config.settings import get_settings


@asynccontextmanager
async def ydb_pool() -> AsyncIterator[Any]:
    """Open an invocation-scoped YDB driver and query session pool."""
    settings = get_settings()
    if not settings.ydb_endpoint or not settings.ydb_database:
        raise RuntimeError("YDB_ENDPOINT and YDB_DATABASE must be configured")

    config = ydb.DriverConfig(
        settings.ydb_endpoint,
        settings.ydb_database,
        credentials=ydb.credentials_from_env_variables(),
        root_certificates=ydb.load_ydb_root_certificate(),
    )
    async with ydb.aio.Driver(config) as driver:
        try:
            await driver.wait(timeout=10)
        except TimeoutError as exc:
            raise ConnectionError(
                "Could not connect to YDB: " + driver.discovery_debug_details()
            ) from exc
        async with ydb.aio.QuerySessionPool(driver) as pool:
            yield pool


async def execute(pool: Any, query: str, parameters: dict[str, Any] | None = None) -> list[Any]:
    """Execute YQL with values typed from its DECLARE statements."""
    declared = {
        name: type_name
        for name, type_name in re.findall(
            r"DECLARE\s+(\$[A-Za-z_][A-Za-z0-9_]*)\s+AS\s+(Int64|Int32|Double|Bool|Utf8|Timestamp)\s*;",
            query,
            flags=re.IGNORECASE,
        )
    }
    typed: dict[str, Any] = {}
    for name, value in (parameters or {}).items():
        if isinstance(value, tuple):
            typed[name] = value
            continue
        type_name = declared.get(name)
        if type_name is None:
            raise ValueError(f"Missing YQL DECLARE type for parameter {name}")
        primitive = getattr(ydb.PrimitiveType, type_name.capitalize())
        typed[name] = (value, primitive)
    return await pool.execute_with_retries(query, typed)
