"""
Auralis — Location Router + WebSockets
POST /api/location/update
GET  /api/location/me
WS   /api/location/ws/{token}
"""

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime
from typing import Optional
from database import get_db
from models.models import User, UserLocation
from auth_utils import get_current_user, create_token
from jose import jwt, JWTError
from config import settings

router = APIRouter()

# Active WebSocket connections {user_id: WebSocket}
_connections: dict = {}


# ── Schemas ────────────────────────────────────────────────────────────────────
class LocationIn(BaseModel):
    latitude:  float
    longitude: float
    accuracy:  Optional[float] = None


# ── UPDATE LOCATION (REST) ─────────────────────────────────────────────────────
@router.post("/update", summary="Update my GPS location")
def update_location(
    data: LocationIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loc = db.query(UserLocation).filter(UserLocation.user_id == current_user.id).first()
    if loc:
        loc.latitude   = data.latitude
        loc.longitude  = data.longitude
        loc.accuracy   = data.accuracy
        loc.updated_at = datetime.utcnow()
    else:
        loc = UserLocation(
            user_id   = current_user.id,
            latitude  = data.latitude,
            longitude = data.longitude,
            accuracy  = data.accuracy,
        )
        db.add(loc)
    db.commit()
    db.refresh(loc)
    return {"message": "📍 Location updated", "location": loc.to_dict()}


# ── GET MY LOCATION ────────────────────────────────────────────────────────────
@router.get("/me", summary="Get my last known location")
def get_my_location(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    loc = db.query(UserLocation).filter(UserLocation.user_id == current_user.id).first()
    if not loc:
        return {"message": "No location recorded yet"}
    return loc.to_dict()


# ── WEBSOCKET — Real-time location ────────────────────────────────────────────
@router.websocket("/ws/{token}")
async def websocket_location(websocket: WebSocket, token: str, db: Session = Depends(get_db)):
    """
    Connect with JWT token in URL.
    Send: {"latitude": 13.08, "longitude": 80.27}
    Receive: location broadcasts from contacts sharing with you
    """
    # Validate token
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id = int(payload.get("sub"))
        user    = db.query(User).filter(User.id == user_id).first()
        if not user:
            await websocket.close(code=4001)
            return
    except (JWTError, ValueError):
        await websocket.close(code=4001)
        return

    await websocket.accept()
    _connections[user_id] = websocket
    await websocket.send_json({"event": "connected", "message": "🛡️ Auralis real-time connected!"})

    try:
        while True:
            data = await websocket.receive_json()

            # Update location in DB
            lat = data.get("latitude")
            lng = data.get("longitude")
            if lat and lng:
                loc = db.query(UserLocation).filter(UserLocation.user_id == user_id).first()
                if loc:
                    loc.latitude   = lat
                    loc.longitude  = lng
                    loc.updated_at = datetime.utcnow()
                else:
                    loc = UserLocation(user_id=user_id, latitude=lat, longitude=lng)
                    db.add(loc)
                db.commit()

            # Broadcast to all active connections (for location sharing)
            if data.get("share") and data.get("share_with"):
                target_id = data["share_with"]
                if target_id in _connections:
                    await _connections[target_id].send_json({
                        "event":     "location_update",
                        "user_id":   user_id,
                        "user_name": user.name,
                        "latitude":  lat,
                        "longitude": lng,
                        "timestamp": datetime.utcnow().isoformat(),
                    })

    except WebSocketDisconnect:
        _connections.pop(user_id, None)
        print(f"📴 User {user_id} disconnected from WebSocket")


# ── Broadcast SOS to nearby WebSocket connections ─────────────────────────────
async def broadcast_sos(alert_type: str, user_name: str, lat: float, lng: float, nearby_ids: list):
    """Called by nearby router to push SOS to connected users."""
    for uid in nearby_ids:
        ws = _connections.get(uid)
        if ws:
            try:
                await ws.send_json({
                    "event":      "nearby_sos",
                    "alert_type": alert_type,
                    "user_name":  "Someone nearby",
                    "latitude":   lat,
                    "longitude":  lng,
                    "message":    f"🚨 Someone nearby needs help!",
                    "maps":       f"https://maps.google.com/?q={lat},{lng}",
                })
            except Exception:
                _connections.pop(uid, None)
