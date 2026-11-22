from timezonefinder import TimezoneFinder

_finder = TimezoneFinder()


def timezone_for_coordinates(latitude: float, longitude: float) -> str:
    timezone = _finder.timezone_at(lat=latitude, lng=longitude)
    if timezone is None:
        raise ValueError("Could not determine timezone for these coordinates")
    return timezone
