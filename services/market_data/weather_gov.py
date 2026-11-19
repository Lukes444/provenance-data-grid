"""Weather.gov (US NWS) adapter — higher-quality US weather data.

Two-step lookup: /points/{lat},{lon} to get grid reference, then
/gridpoints/{office}/{x},{y}/forecast for the actual forecast.

Free, no key needed, must include User-Agent header.
"""

from core.http_client import get_client

WEATHER_GOV_BASE = "https://api.weather.gov"
WEATHER_GOV_HEADERS = {
    "User-Agent": "(Fleet, fleet@neprovenance.com)",
    "Accept": "application/geo+json",
}


async def fetch_weather_gov(lat: float, lon: float) -> dict | None:
    """Fetch current conditions + 7-day forecast from Weather.gov.

    Returns None if the location is outside US coverage.
    """
    client = await get_client()

    # Step 1: Get grid reference
    resp = await client.get(
        f"{WEATHER_GOV_BASE}/points/{lat:.4f},{lon:.4f}",
        headers=WEATHER_GOV_HEADERS,
    )

    if resp.status_code == 404:
        return None  # Outside US
    resp.raise_for_status()

    points = resp.json()
    props = points.get("properties", {})
    forecast_url = props.get("forecast")
    forecast_hourly_url = props.get("forecastHourly")
    observation_stations_url = props.get("observationStations")
    grid_id = props.get("gridId")
    grid_x = props.get("gridX")
    grid_y = props.get("gridY")
    city = props.get("relativeLocation", {}).get("properties", {}).get("city")
    state = props.get("relativeLocation", {}).get("properties", {}).get("state")

    result = {
        "coordinates": {"lat": lat, "lon": lon},
        "location": {"city": city, "state": state},
        "grid": {"office": grid_id, "x": grid_x, "y": grid_y},
    }

    # Step 2: Get forecast
    if forecast_url:
        try:
            resp = await client.get(forecast_url, headers=WEATHER_GOV_HEADERS)
            resp.raise_for_status()
            forecast = resp.json()
            periods = forecast.get("properties", {}).get("periods", [])

            result["forecast"] = [
                {
                    "name": p.get("name"),
                    "temperature": p.get("temperature"),
                    "temperature_unit": p.get("temperatureUnit"),
                    "wind_speed": p.get("windSpeed"),
                    "wind_direction": p.get("windDirection"),
                    "short_forecast": p.get("shortForecast"),
                    "detailed_forecast": p.get("detailedForecast"),
                    "is_daytime": p.get("isDaytime"),
                }
                for p in periods[:8]  # Next 4 days (day+night)
            ]
        except Exception:
            result["forecast"] = None

    # Step 3: Get current observation from nearest station
    if observation_stations_url:
        try:
            resp = await client.get(observation_stations_url, headers=WEATHER_GOV_HEADERS)
            resp.raise_for_status()
            stations = resp.json()
            station_list = stations.get("features", [])

            if station_list:
                station_id = station_list[0].get("properties", {}).get("stationIdentifier")
                obs_resp = await client.get(
                    f"{WEATHER_GOV_BASE}/stations/{station_id}/observations/latest",
                    headers=WEATHER_GOV_HEADERS,
                )
                obs_resp.raise_for_status()
                obs = obs_resp.json().get("properties", {})

                result["current"] = {
                    "station": station_id,
                    "temperature_c": obs.get("temperature", {}).get("value"),
                    "temperature_f": round(obs.get("temperature", {}).get("value", 0) * 9/5 + 32, 1) if obs.get("temperature", {}).get("value") is not None else None,
                    "humidity_pct": obs.get("relativeHumidity", {}).get("value"),
                    "wind_speed_kmh": obs.get("windSpeed", {}).get("value"),
                    "wind_direction_deg": obs.get("windDirection", {}).get("value"),
                    "description": obs.get("textDescription"),
                    "timestamp": obs.get("timestamp"),
                }
        except Exception:
            result["current"] = None

    return result
