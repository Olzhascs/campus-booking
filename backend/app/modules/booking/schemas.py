"""Pydantic-схемы = строгая валидация входных данных."""
from typing import Optional

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class BookingCreate(BaseModel):
    room_id: int = Field(gt=0)
    start_time: AwareDatetime          # обязательно с часовым поясом
    end_time: AwareDatetime
    purpose: Optional[str] = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def check_times(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class BookingUpdate(BaseModel):
    start_time: Optional[AwareDatetime] = None
    end_time: Optional[AwareDatetime] = None
    purpose: Optional[str] = Field(default=None, max_length=200)
