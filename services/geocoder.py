"""Auralis — Reverse Geocoder (GPS → Address)"""
import requests
from config import settings


def reverse_geocode(lat: float, lng: float) -> str:
    if not settings.GOOGLE_MAPS_KEY:
        return f"{lat:.4f}, {lng:.4f}"
    try:
        resp = requests.get(
            "https://maps.googleapis.com/maps/api/geocode/json",
            params={"latlng": f"{lat},{lng}", "key": settings.GOOGLE_MAPS_KEY},
            timeout=8,
        )
        results = resp.json().get("results", [])
        if results:
            return results[0].get("formatted_address", f"{lat:.4f}, {lng:.4f}")
    except Exception:
        pass
    return f"{lat:.4f}, {lng:.4f}"
