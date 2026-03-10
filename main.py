"""
╔═══════════════════════════════════════════════════════╗
║           AURALIS SAFETY APP — BACKEND                ║
║           FastAPI + SQLite + WebSockets               ║
║                                                       ║
║  Docs →  http://localhost:8000/docs                   ║
╚═══════════════════════════════════════════════════════╝
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from database import init_db
from routers import auth, alerts, location, nearby, places


# ── Startup / Shutdown ─────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🛡️  Auralis backend starting...")
    init_db()
    print("✅  Database ready")
    print("🚀  Server live at http://localhost:8000")
    print("📖  API Docs at http://localhost:8000/docs")
    yield
    print("🛑  Auralis backend shutting down...")


# ── App ────────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Auralis Safety App API",
    description="""
## 🛡️ Auralis — Safety Reimagined

Full backend for the Auralis Safety App.

### Features
- 👤 **Auth** — Register, Login, Profile, Emergency Contacts
- 🚨 **SOS Alerts** — Auto-detect & dispatch with 10s cancel window
- 📍 **Live Location** — Real-time WebSocket location sharing
- 👥 **Nearby Users** — Find & alert Auralis users within 500m
- 🏥 **Places** — Locate nearest police stations & hospitals
    """,
    version="2.0.0",
    lifespan=lifespan,
)

# ── CORS (allow React Native / Web app) ───────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(auth.router,     prefix="/api/auth",     tags=["🔐 Auth"])
app.include_router(alerts.router,   prefix="/api/alerts",   tags=["🚨 SOS Alerts"])
app.include_router(location.router, prefix="/api/location", tags=["📍 Location"])
app.include_router(nearby.router,   prefix="/api/nearby",   tags=["👥 Nearby"])
app.include_router(places.router,   prefix="/api/places",   tags=["🏥 Places"])


# ── Health Check ───────────────────────────────────────────────────────────────
@app.get("/", tags=["✅ Health"])
def root():
    return {
        "status":  "🛡️ Auralis backend is live!",
        "version": "2.0.0",
        "docs":    "http://localhost:8000/docs",
    }


@app.get("/health", tags=["✅ Health"])
def health():
    return {"status": "ok"}


# ── Run ────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
