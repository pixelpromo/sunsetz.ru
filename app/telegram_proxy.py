"""aiogram session for the tg.pixelplus.ru Telegram Bot API gateway.

The gateway is an HTTP API adapter, not a SOCKS/HTTP CONNECT proxy.
"""
from __future__ import annotations

import json
from collections.abc import AsyncGenerator
from typing import Any, cast

from aiohttp import ClientError, ClientSession, ClientTimeout
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import TelegramMethod
from aiogram.methods.base import TelegramType

PROXY_URL = "http://tg.pixelplus.ru/sendMessage.php"
PROXY_TIMEOUT = 35


class PixelplusTelegramSession(BaseSession):
    """Send Bot API JSON calls through tg.pixelplus.ru."""

    def __init__(self, proxy_key: str, timeout: float = PROXY_TIMEOUT) -> None:
        if not proxy_key:
            raise ValueError("TG_PROXY_KEY must not be empty")
        super().__init__(timeout=timeout)
        self.proxy_key = proxy_key
        self._http: ClientSession | None = None

    async def _client(self) -> ClientSession:
        if self._http is None or self._http.closed:
            self._http = ClientSession(timeout=ClientTimeout(total=self.timeout))
        return self._http

    async def make_request(
        self,
        bot: Bot,
        method: TelegramMethod[TelegramType],
        timeout: int | None = None,
    ) -> TelegramType:
        files: dict[str, Any] = {}
        params: dict[str, Any] = {}
        for key, value in method.model_dump(warnings=False).items():
            prepared = self.prepare_value(value, bot=bot, files=files)
            if prepared is not None:
                params[key] = prepared
        if files:
            raise TelegramNetworkError(
                method=method,
                message="tg.pixelplus.ru gateway does not support file uploads",
            )

        headers = {
            "Content-Type": "application/json",
            "X-Api-Key": self.proxy_key,
            "X-Bot-Token": bot.token,
            "X-Tg-Method": method.__api_method__,
        }
        client = await self._client()
        try:
            async with client.post(
                PROXY_URL,
                headers=headers,
                data=self.json_dumps(params).encode("utf-8"),
                timeout=ClientTimeout(total=timeout or self.timeout),
            ) as response:
                raw = await response.text()
                status = response.status
        except (ClientError, TimeoutError) as exc:
            raise TelegramNetworkError(
                method=method,
                message=f"tg.pixelplus.ru request failed: {type(exc).__name__}",
            ) from exc

        try:
            envelope = self.json_loads(raw)
        except (TypeError, ValueError) as exc:
            raise TelegramNetworkError(
                method=method,
                message=f"tg.pixelplus.ru returned non-JSON response (HTTP {status})",
            ) from exc

        if not isinstance(envelope, dict) or "success" not in envelope:
            raise TelegramNetworkError(
                method=method,
                message=f"Unexpected tg.pixelplus.ru response (HTTP {status})",
            )

        telegram_result = envelope.get("data")
        if isinstance(telegram_result, dict) and "ok" in telegram_result:
            checked = self.check_response(
                bot=bot,
                method=method,
                status_code=200,
                content=self.json_dumps(telegram_result),
            )
            return cast(TelegramType, checked.result)

        message = str(envelope.get("message") or "Unknown proxy error")
        raise TelegramNetworkError(
            method=method,
            message=f"tg.pixelplus.ru rejected {method.__api_method__}: {message[:500]}",
        )

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes, None]:
        # The supplied gateway explicitly supports JSON Bot API methods only;
        # it does not provide Telegram file download/upload endpoints.
        raise NotImplementedError("File transfer is not supported by tg.pixelplus.ru")

    async def close(self) -> None:
        if self._http is not None and not self._http.closed:
            await self._http.close()
