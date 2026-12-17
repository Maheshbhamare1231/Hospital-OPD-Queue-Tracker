
from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.queue_entry import QueueStatus


class QueueEntryResponse(BaseModel):
    queue_entry_id: UUID
    appointment_id: UUID
    patient_id: UUID
    patient_name: str
    doctor_id: UUID
    doctor_name: str
    token_number: int
    queue_date: date
    status: QueueStatus
    estimated_wait_minutes: int
    scheduled_at: datetime
    checked_in_at: datetime | None
    called_at: datetime | None
    consultation_started_at: datetime | None
    completed_at: datetime | None


class QueueListResponse(BaseModel):
    queue_date: date
    doctor_id: UUID | None
    doctor_name: str | None
    total_patients: int
    waiting: int
    called: int
    in_consultation: int
    completed: int
    skipped: int
    cancelled: int
    entries: list[QueueEntryResponse]


class QueueStatusUpdateRequest(BaseModel):
    status: QueueStatus


class QueueActionResponse(BaseModel):
    message: str
    entry: QueueEntryResponse
