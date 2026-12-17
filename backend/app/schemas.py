from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from .models import ParcelStatus

class ParcelCreate(BaseModel):
    tracking_number: str = Field(min_length=1, max_length=100)
    sender_name: str = Field(min_length=1, max_length=255)
    receiver_name: str = Field(min_length=1, max_length=255)
    destination: str = Field(min_length=1, max_length=500)

class StatusUpdate(BaseModel):
    status: ParcelStatus

class ParcelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    tracking_number: str
    sender_name: str
    receiver_name: str
    destination: str
    status: ParcelStatus
    created_at: datetime
    updated_at: datetime

class ParcelPage(BaseModel):
    items: list[ParcelRead]
    total: int
    page: int
    page_size: int
