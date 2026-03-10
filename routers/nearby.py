"""
Auralis — Nearby Users Router
GET  /api/nearby/users
POST /api/nearby/alert
"""

import math
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from database import get_db
from models.models import User, UserLocation, SOSAlert
from auth_utils import get_current_user
from config import settings

router = APIRouter()


# ── Haversine Distance ─────────────────────────────────────────────────────────
def haversine(lat1, lon1, lat2, lon2) -> float:
    """Returns distance in metres between two GPS points."""
    R    = 6_371_000
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a    = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlam/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ── Schemas ────────────────────────────────────────────────────────────────────
class NearbyAlertIn(BaseModel):
    alert_id:  int
    latitude:  float
    longitude: float


# ── GET NEARBY USERS ───────────────────────────────────────────────────────────
@router.get("/users", summary="Find Auralis users within 500m")
def get_nearby_users(
    radius: float = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    radius = radius or settings.NEARBY_RADIUS_M

    my_loc = db.query(UserLocation).filter(UserLocation.user_id == current_user.id).first()
    if not my_loc:
        raise HTTPException(400, "Your location is not set. Call /api/location/update first.")

    # Only users active in the last 5 minutes
    cutoff   = datetime.utcnow() - timedelta(minutes=5)
    all_locs = (db.query(UserLocation)
                .filter(UserLocation.user_id != current_user.id)
                .filter(UserLocation.updated_at >= cutoff)
                .all())

    nearby = []
    for loc in all_locs:
        dist = haversine(my_loc.latitude, my_loc.longitude, loc.latitude, loc.longitude)
        if dist <= radius:
            user = db.query(User).filter(User.id == loc.user_id, User.is_active == True).first()
            if user:
                nearby.append({
                    "user_id":  user.id,
                    "name":     "Anonymous User",  # Privacy
                    "distance": round(dist),
                    "latitude": round(loc.latitude, 3),   # Approximate
                    "longitude": round(loc.longitude, 3),
                })

    nearby.sort(key=lambda x: x["distance"])

    return {
        "count":        len(nearby),
        "radius_m":     radius,
        "nearby_users": nearby,
    }


# ── ALERT NEARBY USERS ─────────────────────────────────────────────────────────
@router.post("/alert", summary="Alert all Auralis users within 500m of an SOS")
def alert_nearby(
    data: NearbyAlertIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(SOSAlert).filter(
        SOSAlert.id == data.alert_id,
        SOSAlert.user_id == current_user.id
    ).first()
    if not alert:
        raise HTTPException(404, "Alert not found")

    cutoff   = datetime.utcnow() - timedelta(minutes=5)
    all_locs = (db.query(UserLocation)
                .filter(UserLocation.user_id != current_user.id)
                .filter(UserLocation.updated_at >= cutoff)
                .all())

    alerted_count = 0
    nearby_ids    = []

    for loc in all_locs:
        dist = haversine(data.latitude, data.longitude, loc.latitude, loc.longitude)
        if dist <= settings.NEARBY_RADIUS_M:
            nearby_user = db.query(User).filter(User.id == loc.user_id).first()
            if nearby_user and nearby_user.is_active:
                nearby_ids.append(nearby_user.id)
                # Send push if FCM token available
                if nearby_user.fcm_token:
                    from services.dispatcher import send_push
                    send_push(
                        nearby_user.fcm_token,
                        "🚨 Someone Nearby Needs Help!",
                        f"Emergency {alert.alert_type} detected {round(dist)}m away",
                        data={"lat": str(data.latitude), "lng": str(data.longitude)},
                    )
                alerted_count += 1

    alert.nearby_alerted = alerted_count
    db.commit()

    return {
        "message":        f"🔔 {alerted_count} nearby users alerted",
        "nearby_alerted": alerted_count,
        "radius_m":       settings.NEARBY_RADIUS_M,
    }
