"""
Auralis — Database Models
Tables: User, EmergencyContact, UserLocation, SOSAlert, CheckIn
"""

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from database import Base
import bcrypt


# ─── USER ──────────────────────────────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"

    id            = Column(Integer, primary_key=True, index=True)
    name          = Column(String(120), nullable=False)
    phone         = Column(String(20),  unique=True, nullable=False, index=True)
    email         = Column(String(120), unique=True, nullable=True)
    password_hash = Column(String(256), nullable=False)
    avatar        = Column(String(10),  default="👤")
    age           = Column(Integer,     nullable=True)
    blood_type    = Column(String(5),   default="O+")
    allergies     = Column(String(200), default="None")
    medical_notes = Column(Text,        default="")
    safe_word     = Column(String(50),  nullable=True)
    fcm_token     = Column(String(256), nullable=True)
    is_active     = Column(Boolean,     default=True)
    created_at    = Column(DateTime,    default=datetime.utcnow)

    # Relationships
    contacts   = relationship("EmergencyContact", back_populates="user", cascade="all, delete-orphan")
    location   = relationship("UserLocation",     back_populates="user", uselist=False, cascade="all, delete-orphan")
    sos_alerts = relationship("SOSAlert",         back_populates="user")
    checkins   = relationship("CheckIn",          back_populates="user")

    def set_password(self, password: str):
        salt = bcrypt.gensalt()
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

    def verify_password(self, password: str) -> bool:
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))

    def to_dict(self):
        return {
            "id":           self.id,
            "name":         self.name,
            "phone":        self.phone,
            "email":        self.email,
            "avatar":       self.avatar,
            "age":          self.age,
            "blood_type":   self.blood_type,
            "allergies":    self.allergies,
            "medical_notes":self.medical_notes,
            "safe_word":    self.safe_word,
            "created_at":   self.created_at.isoformat(),
        }


# ─── EMERGENCY CONTACT ─────────────────────────────────────────────────────────
class EmergencyContact(Base):
    __tablename__ = "emergency_contacts"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False)
    name       = Column(String(120), nullable=False)
    phone      = Column(String(20),  nullable=False)
    email      = Column(String(120), nullable=True)
    relation   = Column(String(50),  nullable=False)
    priority   = Column(Integer,     default=1)
    created_at = Column(DateTime,    default=datetime.utcnow)

    user = relationship("User", back_populates="contacts")

    def to_dict(self):
        return {
            "id":       self.id,
            "name":     self.name,
            "phone":    self.phone,
            "email":    self.email,
            "relation": self.relation,
            "priority": self.priority,
        }


# ─── USER LOCATION ─────────────────────────────────────────────────────────────
class UserLocation(Base):
    __tablename__ = "user_locations"

    id         = Column(Integer, primary_key=True, index=True)
    user_id    = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    latitude   = Column(Float,   nullable=False, default=0.0)
    longitude  = Column(Float,   nullable=False, default=0.0)
    accuracy   = Column(Float,   nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="location")

    def to_dict(self):
        return {
            "user_id":    self.user_id,
            "latitude":   self.latitude,
            "longitude":  self.longitude,
            "accuracy":   self.accuracy,
            "updated_at": self.updated_at.isoformat(),
        }


# ─── SOS ALERT ─────────────────────────────────────────────────────────────────
class SOSAlert(Base):
    __tablename__ = "sos_alerts"

    id                = Column(Integer, primary_key=True, index=True)
    user_id           = Column(Integer, ForeignKey("users.id"), nullable=False)
    alert_type        = Column(String(30), nullable=False)   # fall|accident|sound|harassment
    latitude          = Column(Float,    nullable=False)
    longitude         = Column(Float,    nullable=False)
    address           = Column(String(300), nullable=True)
    status            = Column(String(20),  default="active")  # active|cancelled|resolved
    contacts_alerted  = Column(Integer,  default=0)
    nearby_alerted    = Column(Integer,  default=0)
    police_notified   = Column(Boolean,  default=False)
    hospital_notified = Column(Boolean,  default=False)
    cancelled_at      = Column(DateTime, nullable=True)
    created_at        = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="sos_alerts")

    def to_dict(self):
        return {
            "id":               self.id,
            "alert_type":       self.alert_type,
            "latitude":         self.latitude,
            "longitude":        self.longitude,
            "address":          self.address,
            "status":           self.status,
            "contacts_alerted": self.contacts_alerted,
            "nearby_alerted":   self.nearby_alerted,
            "police_notified":  self.police_notified,
            "hospital_notified":self.hospital_notified,
            "created_at":       self.created_at.isoformat(),
        }


# ─── CHECK-IN ──────────────────────────────────────────────────────────────────
class CheckIn(Base):
    __tablename__ = "checkins"

    id               = Column(Integer, primary_key=True, index=True)
    user_id          = Column(Integer, ForeignKey("users.id"), nullable=False)
    destination      = Column(String(100), nullable=False)
    duration_minutes = Column(Integer,     nullable=False)
    status           = Column(String(20),  default="active")  # active|safe|missed
    expires_at       = Column(DateTime,    nullable=False)
    checked_in_at    = Column(DateTime,    nullable=True)
    created_at       = Column(DateTime,    default=datetime.utcnow)

    user = relationship("User", back_populates="checkins")

    def to_dict(self):
        return {
            "id":               self.id,
            "destination":      self.destination,
            "duration_minutes": self.duration_minutes,
            "status":           self.status,
            "expires_at":       self.expires_at.isoformat(),
            "created_at":       self.created_at.isoformat(),
        }
