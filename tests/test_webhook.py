import base64
import json

import pytest

from app.serverless.webhook import _body_from_event, _header


def test_header_lookup_is_case_insensitive() -> None:
    assert _header({"x-TELEGRAM-BOT-API-SECRET-TOKEN": "secret"},
                   "X-Telegram-Bot-Api-Secret-Token") == "secret"


def test_decodes_json_body() -> None:
    payload = {"update_id": 123, "message": {"text": "/start"}}
    assert _body_from_event({"body": json.dumps(payload)}) == payload


def test_decodes_base64_body() -> None:
    raw = json.dumps({"update_id": 456}).encode()
    encoded = base64.b64encode(raw).decode()
    assert _body_from_event({"body": encoded, "isBase64Encoded": True}) == {
        "update_id": 456
    }


@pytest.mark.parametrize("event", [{}, {"body": ""}, {"body": "[]"}])
def test_rejects_invalid_body(event: dict) -> None:
    with pytest.raises((ValueError, json.JSONDecodeError)):
        _body_from_event(event)


def test_webhook_module_import_does_not_require_runtime_secrets() -> None:
    # Importing the HTTP entry point must be safe during build/test collection.
    import app.serverless.webhook as webhook

    assert callable(webhook.handler)
