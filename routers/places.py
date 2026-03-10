"""
Auralis — Places Router
GET  /api/places/police
GET  /api/places/hospitals
POST /api/places/alert
"""

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from auth_utils import get_current_user
from models.models import User
from config import settings

router = APIRouter()

PLACES_URL  = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"


def _search(lat: float, lng: float, place_type: str, keyword: str = "", radius: int = 3000) -> list:
    if not settings.GOOGLE_MAPS_KEY:
        # Return mock data if no API key
        return [{
            "place_id": "mock_001",
            "name":     f"Nearest {place_type.title()}",
            "address":  "Anna Nagar, Chennai",
            "latitude": lat + 0.002,
            "longitude": lng + 0.002,
            "distance": "~300m",
            "maps_link": f"https://maps.google.com/?q={lat},{lng}",
            "mock": True,
        }]
    try:
        params = {"location": f"{lat},{lng}", "radius": radius,
                  "type": place_type, "key": settings.GOOGLE_MAPS_KEY}
        if keyword:
            params["keyword"] = keyword
        resp    = requests.get(PLACES_URL, params=params, timeout=10)
        results = resp.json().get("results", [])
        places  = []
        for r in results[:5]:
            loc = r["geometry"]["location"]
            places.append({
                "place_id":  r.get("place_id"),
                "name":      r.get("name"),
                "address":   r.get("vicinity"),
                "latitude":  loc["lat"],
                "longitude": loc["lng"],
                "rating":    r.get("rating"),
                "open_now":  r.get("opening_hours", {}).get("open_now"),
                "maps_link": f"https://maps.google.com/?place_id={r.get('place_id')}",
            })
        return places
    except Exception as e:
        return []


def _get_phone(place_id: str) -> str:
    if not settings.GOOGLE_MAPS_KEY or not place_id:
        return None
    try:
        resp = requests.get(DETAILS_URL,
            params={"place_id": place_id, "fields": "formatted_phone_number",
                    "key": settings.GOOGLE_MAPS_KEY}, timeout=8)
        return resp.json().get("result", {}).get("formatted_phone_number")
    except Exception:
        return None


# ── FIND POLICE ────────────────────────────────────────────────────────────────
@router.get("/police", summary="Find nearest police stations")
def find_police(
    latitude: float,
    longitude: float,
    current_user: User = Depends(get_current_user),
):
    stations = _search(latitude, longitude, "police", radius=5000)
    return {
        "count":            len(stations),
        "stations":         stations,
        "emergency_number": "100",
    }


# ── FIND HOSPITALS ─────────────────────────────────────────────────────────────
@router.get("/hospitals", summary="Find nearest hospitals")
def find_hospitals(
    latitude: float,
    longitude: float,
    current_user: User = Depends(get_current_user),
):
    hospitals = _search(latitude, longitude, "hospital", radius=3000)
    return {
        "count":            len(hospitals),
        "hospitals":        hospitals,
        "emergency_number": "108",
    }


# ── ALERT AUTHORITY ────────────────────────────────────────────────────────────
class AlertAuthorityIn(BaseModel):
    type:       str    # hospital | police
    latitude:   float
    longitude:  float
    alert_type: str = "emergency"

@router.post("/alert", summary="Alert nearest hospital or police station")
def alert_authority(
    data: AlertAuthorityIn,
    current_user: User = Depends(get_current_user),
):
    places = _search(data.latitude, data.longitude,
                     "hospital" if data.type == "hospital" else "police",
                     radius=3000 if data.type == "hospital" else 5000)

    emergency_num = "108" if data.type == "hospital" else "100"

    if not places:
        return {"message": "No nearby authority found. Call emergency number.", "emergency_number": emergency_num}

    nearest = places[0]
    phone   = _get_phone(nearest.get("place_id"))

    sms_result = None
    if phone:
        from services.dispatcher import send_sms
        sms_result = send_sms(phone,
            f"🚨 AURALIS EMERGENCY\n"
            f"Type: {data.alert_type.upper()}\n"
            f"Person: {current_user.name}\n"
            f"Blood: {current_user.blood_type} | Allergies: {current_user.allergies}\n"
            f"Location: https://maps.google.com/?q={data.latitude},{data.longitude}\n"
            f"PLEASE RESPOND IMMEDIATELY"
        )

    return {
        "message":          f"✅ Nearest {data.type} located",
        "nearest":          nearest,
        "phone":            phone,
        "sms_sent":         sms_result,
        "emergency_number": emergency_num,
    }
