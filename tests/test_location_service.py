from app.services.location_service import timezone_for_coordinates


def test_resolves_timezone_for_tallinn() -> None:
    assert timezone_for_coordinates(59.437, 24.7536) == "Europe/Tallinn"
