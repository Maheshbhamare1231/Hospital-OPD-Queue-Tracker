
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.otp import router as otp_router
from app.api.routes.patients import router as patients_router
from app.api.routes.staff import router as staff_router
from app.api.routes.appointments import router as appointments_router
from app.api.routes.queue import router as queue_router


app = FastAPI(
    title="Hospital OPD Queue Tracker API",
    description="Patient booking and OPD queue management system",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {
        "message": "Hospital OPD Queue Tracker API is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Hospital OPD Queue Tracker",
    }


app.include_router(otp_router)
app.include_router(patients_router)
app.include_router(auth_router)
app.include_router(staff_router)
app.include_router(appointments_router)
app.include_router(queue_router)