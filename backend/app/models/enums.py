
from enum import Enum


class OTPPurpose(str, Enum):
    PATIENT_REGISTRATION = "patient_registration"
    PATIENT_LOGIN = "patient_login"
    APPOINTMENT_TRACKING = "appointment_tracking"
