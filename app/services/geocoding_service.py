"""Serverless-friendly city lookup via the Open-Meteo geocoding API."""
import asyncio
import json
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class CityResult:
    geoname_id: int
    name: str
    country_code: str
    admin1: str
    latitude: float
    longitude: float
    timezone: str


def _search_sync(term: str) -> list[CityResult]:
    query = urlencode({"name": term, "count": 8, "language": "en", "format": "json"})
    request = Request(
        f"https://geocoding-api.open-meteo.com/v1/search?{query}",
        headers={"User-Agent": "CatchTheSun/1.0 (Telegram bot)"},
    )
    with urlopen(request, timeout=8) as response:
        payload = json.loads(response.read().decode("utf-8"))
    results = []
    for item in payload.get("results", []):
        timezone = item.get("timezone")
        if not timezone:
            continue
        results.append(CityResult(
            geoname_id=int(item["id"]),
            name=item["name"],
            country_code=item.get("country_code", ""),
            admin1=item.get("admin1", ""),
            latitude=float(item["latitude"]),
            longitude=float(item["longitude"]),
            timezone=timezone,
        ))
    return results


async def search_cities(term: str) -> list[CityResult]:
    """Look up up to eight city matches without blocking the event loop."""
    if len(term.strip()) < 2:
        return []
    return await asyncio.to_thread(_search_sync, term.strip())
