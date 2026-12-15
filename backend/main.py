
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Hospital OPD Queue Tracker API",
    description="Patient booking and OPD queue management system",
    version="1.0.0"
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
        "service": "Hospital OPD Queue Tracker"
    }
