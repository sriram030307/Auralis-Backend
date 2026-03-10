"""
Auralis — Alert Dispatcher
Sends SMS (Twilio), Push (Firebase), Email (Resend)
"""

import requests
import json
import resend
from config import settings


# ── SMS via Twilio ─────────────────────────────────────────────────────────────
def send_sms(to: str, message: str) -> dict:
    try:
        # Remove +91 prefix if present for Fast2SMS
        number = to.replace("+91", "").replace("+", "")
        resp = requests.post(
            "https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": settings.FAST2SMS_KEY},
            json={
                "route":   "q",
                "message": message,
                "numbers": number,
            },
            timeout=10,
        )
        result = resp.json()
        print(f"[SMS] {result}")
        if result.get("return"):
            return {"success": True}
        return {"success": False, "error": result.get("message")}
    except Exception as e:
        print(f"[SMS ERROR] {e}")
        return {"success": False, "error": str(e)}


# ── Push via Firebase ──────────────────────────────────────────────────────────
def send_push(fcm_token: str, title: str, body: str, data: dict = None) -> dict:
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging

        # Initialize only once
        if not firebase_admin._apps:
            cred = credentials.Certificate(settings.FIREBASE_KEY_PATH)
            firebase_admin.initialize_app(cred)

        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            token=fcm_token,
            data={k: str(v) for k, v in (data or {}).items()},
            android=messaging.AndroidConfig(priority="high"),
            apns=messaging.APNSConfig(
                headers={"apns-priority": "10"}
            ),
        )
        response = messaging.send(message)
        print(f"[PUSH] Sent: {response}")
        return {"success": True, "message_id": response}
    except Exception as e:
        print(f"[PUSH ERROR] {e}")
        return {"success": False, "error": str(e)}


# ── Email via Resend ───────────────────────────────────────────────────────────
def send_email(to: str, subject: str, html: str) -> dict:
    if not settings.RESEND_KEY:
        print(f"[EMAIL MOCK] To: {to} | {subject}")
        return {"success": True, "mock": True}
    try:
        resend.api_key = settings.RESEND_KEY
        resend.Emails.send({
            "from":    settings.RESEND_FROM,
            "to":      to,
            "subject": subject,
            "html":    html,
        })
        return {"success": True}
    except Exception as e:
        print(f"[EMAIL ERROR] {e}")
        return {"success": False, "error": str(e)}


# ── Build Messages ─────────────────────────────────────────────────────────────
def build_messages(user_name: str, alert_type: str, lat: float, lng: float, address: str = "") -> dict:
    maps   = f"https://maps.google.com/?q={lat},{lng}"
    loc    = address or f"{lat:.5f}, {lng:.5f}"
    titles = {
        "fall":       f"🚨 FALL DETECTED — {user_name} may have fallen!",
        "accident":   f"🚗 CRASH DETECTED — {user_name} may be in an accident!",
        "sound":      f"😱 DISTRESS DETECTED — {user_name}'s Auralis detected a scream!",
        "harassment": f"🆘 HARASSMENT ALERT — {user_name} may be in danger!",
    }
    headline = titles.get(alert_type, f"🆘 EMERGENCY — {user_name} needs help!")

    sms = (
        f"{headline}\n"
        f"📍 {loc}\n"
        f"🗺️ {maps}\n"
        f"⚡ Sent by Auralis Safety App"
    )

    email_html = f"""
    <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;
                background:#0A0A0F;color:#EEEEF8;padding:30px;border-radius:16px;">
      <div style="text-align:center;margin-bottom:24px;">
        <div style="font-size:48px;">🛡️</div>
        <h1 style="color:#FF3B5C;margin:8px 0;">AURALIS EMERGENCY ALERT</h1>
      </div>
      <div style="background:#1A1A2E;padding:20px;border-radius:12px;
                  margin-bottom:20px;border-left:4px solid #FF3B5C;">
        <p style="font-size:18px;font-weight:bold;margin:0 0 8px;">{headline}</p>
        <p style="color:#7070A0;margin:0;">Auto-detected by Auralis Safety System</p>
      </div>
      <div style="background:#1A1A2E;padding:20px;border-radius:12px;margin-bottom:20px;">
        <h3 style="color:#00D9B0;margin:0 0 12px;">📍 Live Location</h3>
        <p style="margin:0 0 12px;">{loc}</p>
        <a href="{maps}" style="display:inline-block;background:#FF3B5C;color:#fff;
           padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:bold;">
          View on Map →
        </a>
      </div>
      <p style="color:#7070A0;font-size:12px;text-align:center;">
        Sent automatically by Auralis. {user_name} can cancel via the app if this is a false alarm.
      </p>
    </div>
    """

    return {
        "sms":        sms,
        "email_html": email_html,
        "push_title": f"🚨 {alert_type.upper()} DETECTED",
        "push_body":  f"{user_name} needs help! Tap to see live location.",
        "maps":       maps,
    }


# ── Dispatch to One Contact ────────────────────────────────────────────────────
def dispatch_to_contact(contact, user_name: str, alert_type: str,
                         lat: float, lng: float, address: str = ""):
    msgs = build_messages(user_name, alert_type, lat, lng, address)
    send_sms(contact.phone, msgs["sms"])
    if contact.email:
        send_email(contact.email, f"🚨 Auralis Emergency — {user_name}", msgs["email_html"])
