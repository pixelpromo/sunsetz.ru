"""HTTP entry point for Yandex Cloud Functions Telegram webhook.

Configure the function entry point as: app.serverless.webhook.handler
"""
import asyncio
import base64
import json
import logging
import socket
import ssl
import hmac
from collections.abc import Mapping
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.types import Update

from app.config.settings import get_settings
from app.database.ydb import execute as ydb_execute, ydb_pool
from app.telegram_proxy import PixelplusTelegramSession

logger = logging.getLogger(__name__)
TELEGRAM_HTTP_TIMEOUT = 8
WEBHOOK_PROCESS_TIMEOUT = 40


def _header(headers: Mapping[str, Any], name: str) -> str | None:
    wanted = name.lower()
    for key, value in headers.items():
        if key.lower() == wanted and isinstance(value, str):
            return value
    return None


def _body_from_event(event: Mapping[str, Any]) -> dict[str, Any]:
    body = event.get("body")
    if not isinstance(body, str):
        raise ValueError("Request body is missing")
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body, validate=True).decode("utf-8")
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise ValueError("Telegram update must be a JSON object")
    return payload


def _diagnostic_from_event(event: Mapping[str, Any]) -> str | None:
    """Read health-check selector from Yandex HTTPS and console event variants."""
    for key in ("queryStringParameters", "params"):
        values = event.get(key)
        if isinstance(values, Mapping):
            value = values.get("check")
            if isinstance(value, str):
                return value.lower()

    multi = event.get("multiValueQueryStringParameters")
    if isinstance(multi, Mapping):
        values = multi.get("check")
        if isinstance(values, list) and values and isinstance(values[-1], str):
            return values[-1].lower()

    path = event.get("path")
    if isinstance(path, str):
        normalized = path.rstrip("/")
        if normalized in ("/_health", "/_health/ydb"):
            return "ydb"
        if normalized in ("/_telegram_health", "/_health/telegram"):
            return "telegram"
    return None


async def _check_ydb() -> None:
    async with ydb_pool() as pool:
        await ydb_execute(pool, "SELECT 1 AS ok;")


def _network_error_details(exc: BaseException) -> str:
    """Return safe transport diagnostics without exposing request URLs or secrets."""
    parts: list[str] = []
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen and len(parts) < 5:
        seen.add(id(current))
        name = type(current).__name__
        errno = getattr(current, "errno", None)
        os_error = getattr(current, "os_error", None)
        if errno is None and os_error is not None:
            errno = getattr(os_error, "errno", None)
        detail = f"{name}(errno={errno})" if errno is not None else name
        parts.append(detail)
        current = current.__cause__ or current.__context__
    return " <- ".join(parts)


async def _probe_telegram_transport() -> str:
    """Check DNS, TCP, TLS and HTTPS separately without using the bot token."""
    host = "api.telegram.org"
    port = 443
    phase_timeout = 15
    loop = asyncio.get_running_loop()

    try:
        infos = await asyncio.wait_for(
            loop.getaddrinfo(host, port, family=socket.AF_INET, type=socket.SOCK_STREAM),
            timeout=phase_timeout,
        )
    except Exception as exc:
        raise RuntimeError(
            f"DNS phase failed for {host}: {_network_error_details(exc)}"
        ) from exc

    candidates: list[tuple[int, str]] = []
    for family, _socktype, _proto, _canonname, sockaddr in infos:
        address = sockaddr[0]
        if address not in [item[1] for item in candidates]:
            candidates.append((family, address))
        if len(candidates) == 2:
            break
    if not candidates:
        raise RuntimeError(f"DNS phase returned no IPv4 addresses for {host}")

    failures: list[str] = []
    for family, address in candidates:
        writer = None
        phase = "TCP"
        try:
            try:
                _reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(address, port, family=family),
                    timeout=phase_timeout,
                )
            except Exception as exc:
                raise RuntimeError(f"TCP phase failed for {address}:{port}: {_network_error_details(exc)}") from exc

            phase = "TLS"
            try:
                await asyncio.wait_for(
                    writer.start_tls(
                        ssl.create_default_context(),
                        server_hostname=host,
                        ssl_handshake_timeout=phase_timeout,
                    ),
                    timeout=phase_timeout + 1,
                )
            except Exception as exc:
                raise RuntimeError(f"TLS phase failed for {host} ({address}): {_network_error_details(exc)}") from exc

            phase = "HTTPS"
            try:
                writer.write(
                    f"GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode("ascii")
                )
                await asyncio.wait_for(writer.drain(), timeout=5)
                status_line = await asyncio.wait_for(_reader.readline(), timeout=5)
                if not status_line:
                    raise RuntimeError("TLS connected, but the server sent no HTTP status")
                status = status_line.decode("ascii", errors="replace").strip()
                return f"HTTPS transport OK ({status})"
            except Exception as exc:
                raise RuntimeError(f"HTTPS phase failed for {host}: {_network_error_details(exc)}") from exc
        except Exception as exc:
            failures.append(str(exc))
        finally:
            if writer is not None:
                writer.close()
                try:
                    await asyncio.wait_for(writer.wait_closed(), timeout=1)
                except Exception:
                    pass

    raise RuntimeError("; ".join(failures))


async def _check_telegram() -> None:
    settings = get_settings()
    if settings.tg_proxy_key:
        logger.info("Telegram connectivity check is using tg.pixelplus.ru gateway")
        session = PixelplusTelegramSession(settings.tg_proxy_key.get_secret_value(), timeout=35)
    else:
        transport_result = await _probe_telegram_transport()
        logger.info("Telegram transport probe: %s", transport_result)
        session = AiohttpSession(timeout=TELEGRAM_HTTP_TIMEOUT)
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    try:
        await bot.get_me()
    finally:
        await bot.session.close()


async def _process_update(payload: dict[str, Any]) -> None:
    # Import handlers only at invocation time: importing their database layer at
    # module import would require runtime secrets during test collection.
    from app.handlers.location import router as location_router
    from app.handlers.menu import router as menu_router
    from app.handlers.notifications import router as notifications_router
    from app.handlers.settings import router as settings_router
    from app.handlers.start import router as start_router

    settings = get_settings()
    session = (
        PixelplusTelegramSession(settings.tg_proxy_key.get_secret_value(), timeout=35)
        if settings.tg_proxy_key
        else AiohttpSession(timeout=TELEGRAM_HTTP_TIMEOUT)
    )
    bot = Bot(
        token=settings.bot_token.get_secret_value(),
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher()
    for router in (start_router, menu_router, notifications_router, settings_router, location_router):
        dispatcher.include_router(router)
    try:
        update = Update.model_validate(payload)
        await dispatcher.feed_update(bot, update)
    finally:
        await bot.session.close()


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Yandex Cloud Functions HTTP handler."""
    del context
    if not isinstance(event, Mapping):
        return {"statusCode": 400, "body": "Invalid request event"}

    diagnostic = _diagnostic_from_event(event)
    if diagnostic == "ydb":
        try:
            asyncio.run(_check_ydb())
        except Exception:
            logger.exception("YDB health check failed")
            return {"statusCode": 503, "body": "YDB unavailable"}
        return {"statusCode": 200, "body": "YDB OK"}

    if diagnostic == "telegram":
        try:
            asyncio.run(_check_telegram())
        except Exception as exc:
            logger.exception("Telegram Bot API connectivity check failed")
            # Preserve the safe, explicit diagnostic raised by our transport probe.
            # The previous formatter discarded exception messages and returned only
            # "RuntimeError", making Cloud Function failures impossible to diagnose
            # when the console log viewer is unavailable.
            details = str(exc)[:500] if isinstance(exc, RuntimeError) else _network_error_details(exc)
            return {"statusCode": 503, "body": f"Telegram Bot API unavailable: {details}"}
        return {"statusCode": 200, "body": "Telegram Bot API OK"}

    settings = get_settings()
    expected_secret = (
        settings.webhook_secret.get_secret_value() if settings.webhook_secret else None
    )
    if not expected_secret:
        logger.error("WEBHOOK_SECRET is not configured")
        return {"statusCode": 503, "body": "Webhook is not configured"}

    headers = event.get("headers") or {}
    if not isinstance(headers, Mapping):
        return {"statusCode": 400, "body": "Invalid headers"}
    supplied_secret = _header(headers, "X-Telegram-Bot-Api-Secret-Token")
    if supplied_secret is None or not hmac.compare_digest(supplied_secret, expected_secret):
        return {"statusCode": 403, "body": "Forbidden"}

    try:
        payload = _body_from_event(event)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return {"statusCode": 400, "body": "Invalid Telegram update"}

    try:
        asyncio.run(asyncio.wait_for(_process_update(payload), timeout=WEBHOOK_PROCESS_TIMEOUT))
    except TimeoutError:
        logger.exception("Telegram update processing exceeded 40 seconds")
        return {"statusCode": 504, "body": "Update processing timed out"}
    except Exception:
        logger.exception("Failed to process Telegram update")
        return {"statusCode": 500, "body": "Update processing failed"}
    return {"statusCode": 200, "body": "OK"}
