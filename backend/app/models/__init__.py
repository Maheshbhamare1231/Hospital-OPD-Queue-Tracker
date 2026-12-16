
from app.models.clinic import Clinic
from app.models.user import User
from app.models.patient import Patient
from app.models.doctor import Doctor
from app.models.appointment import Appointment
from app.models.queue_entry import QueueEntry
from app.models.otp_verification import OTPVerification

__all__ = [
    "Clinic",
    "User",
    "Patient",
    "Doctor",
    "Appointment",
    "QueueEntry",
    "OTPVerification",
]
