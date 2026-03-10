"""
Auralis — Auth Router
POST /api/auth/register
POST /api/auth/login
GET  /api/auth/profile
PUT  /api/auth/profile
GET  /api/auth/contacts
POST /api/auth/contacts
DELETE /api/auth/contacts/{id}
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
from database import get_db
from models.models import User, EmergencyContact
from auth_utils import create_token, get_current_user

router = APIRouter()


# ── Pydantic Schemas ───────────────────────────────────────────────────────────
class ContactIn(BaseModel):
    name:     str
    phone:    str
    email:    Optional[str] = None
    relation: str = "Contact"
    priority: int = 1

class RegisterIn(BaseModel):
    name:       str
    phone:      str
    password:   str
    email:      Optional[str]  = None
    avatar:     Optional[str]  = "👤"
    age:        Optional[int]  = None
    blood_type: Optional[str]  = "O+"
    allergies:  Optional[str]  = "None"
    safe_word:  Optional[str]  = None
    fcm_token:  Optional[str]  = None
    contacts:   List[ContactIn] = []

class LoginIn(BaseModel):
    phone:     str
    password:  str
    fcm_token: Optional[str] = None

class ProfileUpdateIn(BaseModel):
    name:          Optional[str] = None
    email:         Optional[str] = None
    avatar:        Optional[str] = None
    age:           Optional[int] = None
    blood_type:    Optional[str] = None
    allergies:     Optional[str] = None
    medical_notes: Optional[str] = None
    safe_word:     Optional[str] = None
    fcm_token:     Optional[str] = None


# ── REGISTER ───────────────────────────────────────────────────────────────────
@router.post("/register", status_code=201, summary="Register a new user")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    # Check duplicate phone
    if db.query(User).filter(User.phone == data.phone).first():
        raise HTTPException(status_code=409, detail="Phone number already registered")

    user = User(
        name       = data.name,
        phone      = data.phone,
        email      = data.email,
        avatar     = data.avatar,
        age        = data.age,
        blood_type = data.blood_type,
        allergies  = data.allergies,
        safe_word  = data.safe_word,
        fcm_token  = data.fcm_token,
    )
    user.set_password(data.password)
    db.add(user)
    db.flush()

    # Add emergency contacts
    for c in data.contacts:
        contact = EmergencyContact(
            user_id  = user.id,
            name     = c.name,
            phone    = c.phone,
            email    = c.email,
            relation = c.relation,
            priority = c.priority,
        )
        db.add(contact)

    db.commit()
    db.refresh(user)

    return {
        "message":      "Registration successful! 🛡️",
        "user":         user.to_dict(),
        "access_token": create_token(user.id),
        "token_type":   "bearer",
    }


# ── LOGIN ──────────────────────────────────────────────────────────────────────
@router.post("/login", summary="Login and get access token")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.phone == data.phone).first()
    if not user or not user.verify_password(data.password):
        raise HTTPException(status_code=401, detail="Invalid phone or password")

    if data.fcm_token:
        user.fcm_token = data.fcm_token
        db.commit()

    return {
        "message":      "Login successful! 👋",
        "user":         user.to_dict(),
        "access_token": create_token(user.id),
        "token_type":   "bearer",
    }


# ── GET PROFILE ────────────────────────────────────────────────────────────────
@router.get("/profile", summary="Get my profile and contacts")
def get_profile(current_user: User = Depends(get_current_user)):
    profile           = current_user.to_dict()
    profile["contacts"] = [c.to_dict() for c in current_user.contacts]
    return profile


# ── UPDATE PROFILE ─────────────────────────────────────────────────────────────
@router.put("/profile", summary="Update my profile")
def update_profile(
    data: ProfileUpdateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field, value in data.dict(exclude_none=True).items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return {"message": "Profile updated ✅", "user": current_user.to_dict()}


# ── GET CONTACTS ───────────────────────────────────────────────────────────────
@router.get("/contacts", summary="List emergency contacts")
def get_contacts(current_user: User = Depends(get_current_user)):
    return [c.to_dict() for c in current_user.contacts]


# ── ADD CONTACT ────────────────────────────────────────────────────────────────
@router.post("/contacts", status_code=201, summary="Add emergency contact")
def add_contact(
    data: ContactIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contact = EmergencyContact(
        user_id  = current_user.id,
        name     = data.name,
        phone    = data.phone,
        email    = data.email,
        relation = data.relation,
        priority = data.priority,
    )
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return {"message": "Contact added ✅", "contact": contact.to_dict()}


# ── DELETE CONTACT ─────────────────────────────────────────────────────────────
@router.delete("/contacts/{contact_id}", summary="Remove emergency contact")
def delete_contact(
    contact_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contact = db.query(EmergencyContact).filter(
        EmergencyContact.id == contact_id,
        EmergencyContact.user_id == current_user.id
    ).first()
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    db.delete(contact)
    db.commit()
    return {"message": "Contact removed ✅"}
