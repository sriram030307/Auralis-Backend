"""
Auralis — SOS Alerts Router
POST /api/alerts/sos
POST /api/alerts/cancel/{id}
GET  /api/alerts/history
POST /api/alerts/checkin
PUT  /api/alerts/checkin/{id}/safe
"""

import threading
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from database import get_db
from models.models import User, SOSAlert, CheckIn
from auth_utils import get_current_user
from services.dispatcher import dispatch_to_contact, send_sms, build_messages
from services.geocoder import reverse_geocode
from config import settings

router = APIRouter()

# Active cancel windows {alert_id: threading.Event}
_cancel_events: dict = {}


# ── Schemas ────────────────────────────────────────────────────────────────────
class SOSIn(BaseModel):
    alert_type: str   # fall | accident | sound | harassment
    latitude:   float
    longitude:  float

class CheckInIn(BaseModel):
    destination:      str
    duration_minutes: int


# ── TRIGGER SOS ────────────────────────────────────────────────────────────────
@router.post("/sos", status_code=201, summary="Trigger SOS alert (10s cancel window)")
def trigger_sos(
    data: SOSIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    valid = ["fall", "accident", "sound", "harassment"]
    if data.alert_type not in valid:
        raise HTTPException(400, f"alert_type must be one of {valid}")

    alert = SOSAlert(
        user_id    = current_user.id,
        alert_type = data.alert_type,
        latitude   = data.latitude,
        longitude  = data.longitude,
        status     = "active",
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)

    # Start cancel window in background
    cancel_event = threading.Event()
    _cancel_events[alert.id] = cancel_event

    thread = threading.Thread(
        target=_fire_alert,
        args=(alert.id, current_user.id, cancel_event),
        daemon=True,
    )
    thread.start()

    return {
        "message":       "🚨 SOS triggered!",
        "alert_id":      alert.id,
        "cancel_window": settings.SOS_CANCEL_SECONDS,
        "status":        "active",
        "tip":           f"POST /api/alerts/cancel/{alert.id} within {settings.SOS_CANCEL_SECONDS}s to cancel",
    }


def _fire_alert(alert_id: int, user_id: int, cancel_event: threading.Event):
    """Background thread — waits for cancel window then fires all alerts."""
    from database import SessionLocal
    cancelled = cancel_event.wait(timeout=settings.SOS_CANCEL_SECONDS)
    if cancelled:
        return

    db = SessionLocal()
    try:
        alert = db.query(SOSAlert).filter(SOSAlert.id == alert_id).first()
        user  = db.query(User).filter(User.id == user_id).first()
        if not alert or alert.status != "active":
            return

        # Reverse geocode location
        address      = reverse_geocode(alert.latitude, alert.longitude)
        alert.address = address

        # Alert all emergency contacts
        alerted = 0
        for contact in user.contacts:
            dispatch_to_contact(contact, user.name, alert.alert_type,
                                alert.latitude, alert.longitude, address)
            alerted += 1

        alert.contacts_alerted = alerted
        alert.status           = "resolved"
        db.commit()
        print(f"✅ Alert {alert_id} fired — {alerted} contacts notified")

    finally:
        db.close()
        _cancel_events.pop(alert_id, None)


# ── CANCEL ALERT ───────────────────────────────────────────────────────────────
@router.post("/cancel/{alert_id}", summary="Cancel SOS — I'm safe!")
def cancel_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(SOSAlert).filter(
        SOSAlert.id == alert_id,
        SOSAlert.user_id == current_user.id
    ).first()
    if not alert:
        raise HTTPException(404, "Alert not found")
    if alert.status != "active":
        raise HTTPException(400, "Alert is no longer active")

    cancel_event = _cancel_events.get(alert_id)
    if cancel_event:
        cancel_event.set()

    alert.status       = "cancelled"
    alert.cancelled_at = datetime.utcnow()
    db.commit()

    return {"message": "✅ Alert cancelled — stay safe!", "alert_id": alert_id}


# ── ALERT HISTORY ──────────────────────────────────────────────────────────────
@router.get("/history", summary="Get my SOS alert history")
def alert_history(
    page: int = 1,
    per_page: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total  = db.query(SOSAlert).filter(SOSAlert.user_id == current_user.id).count()
    alerts = (db.query(SOSAlert)
              .filter(SOSAlert.user_id == current_user.id)
              .order_by(SOSAlert.created_at.desc())
              .offset((page - 1) * per_page)
              .limit(per_page)
              .all())
    return {
        "total":  total,
        "page":   page,
        "alerts": [a.to_dict() for a in alerts],
    }


# ── START CHECK-IN ─────────────────────────────────────────────────────────────
@router.post("/checkin", status_code=201, summary="Start a safe check-in timer")
def start_checkin(
    data: CheckInIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    expires_at = datetime.utcnow() + timedelta(minutes=data.duration_minutes)
    checkin    = CheckIn(
        user_id          = current_user.id,
        destination      = data.destination,
        duration_minutes = data.duration_minutes,
        expires_at       = expires_at,
        status           = "active",
    )
    db.add(checkin)
    db.commit()
    db.refresh(checkin)

    # Schedule missed alert in background
    thread = threading.Thread(
        target=_check_missed,
        args=(checkin.id, current_user.id, data.duration_minutes),
        daemon=True,
    )
    thread.start()

    return {"message": f"⏱️ Check-in started — {data.destination}", "checkin": checkin.to_dict()}


def _check_missed(checkin_id: int, user_id: int, minutes: int):
    import time
    time.sleep(minutes * 60)
    from database import SessionLocal
    db = SessionLocal()
    try:
        checkin = db.query(CheckIn).filter(CheckIn.id == checkin_id).first()
        if checkin and checkin.status == "active":
            checkin.status = "missed"
            db.commit()
            user = db.query(User).filter(User.id == user_id).first()
            for contact in user.contacts:
                send_sms(contact.phone,
                    f"⚠️ {user.name} missed their check-in at {checkin.destination}!\n"
                    f"They were expected to arrive by now. Please check on them.\n"
                    f"— Auralis Safety App"
                )
    finally:
        db.close()


# ── MARK SAFE ──────────────────────────────────────────────────────────────────
@router.put("/checkin/{checkin_id}/safe", summary="Mark check-in as safe")
def mark_safe(
    checkin_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    checkin = db.query(CheckIn).filter(
        CheckIn.id == checkin_id,
        CheckIn.user_id == current_user.id
    ).first()
    if not checkin:
        raise HTTPException(404, "Check-in not found")
    if checkin.status != "active":
        raise HTTPException(400, "Check-in is no longer active")

    checkin.status        = "safe"
    checkin.checked_in_at = datetime.utcnow()
    db.commit()

    # Notify contacts of safe arrival
    for contact in current_user.contacts:
        send_sms(contact.phone,
            f"✅ {current_user.name} has arrived safely at {checkin.destination}! — Auralis"
        )

    return {"message": f"✅ Checked in safely at {checkin.destination}!"}
