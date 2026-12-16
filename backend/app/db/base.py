from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# Register all database models
from app.models.clinic import Clinic
from app.models.user import User
from app.models.patient import Patient
from app.models.doctor import Doctor
from app.models.appointment import Appointment
from app.models.queue_entry import QueueEntry