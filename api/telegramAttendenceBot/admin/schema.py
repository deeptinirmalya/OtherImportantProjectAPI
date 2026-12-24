import json
import enum

from pydantic import BaseModel, Field, field_validator

from db.models.telegramAttendenceBot.base import RequestType


class AnswerStatus(str, enum.Enum):
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"

class LoginSchema(BaseModel):
    username: str = Field(
        ..., 
        min_length=3, 
        max_length=50, 
        description="The user's username or email address."
    )
    
    password: str = Field(
        ..., 
        max_length=128, 
        description="The user's password."
    )

    remember_me: bool = Field(
        default=False, 
        description="Whether to keep the user logged in after the session expires."
    )

class AnswerRequestSchema(BaseModel):
    chat_or_user_id: int = Field(..., gt=0, description="Telegram user/chat ID")
    request_id: int = Field(..., gt=0, description="Telegram user/chat ID")
    status: AnswerStatus
    data: list[dict] | None = Field(
        default=None,
        description="Cycle test or semester result rows",
    )
    description: str | None = Field(
        default=None,
        max_length=280,
        description="Description for mobile number or address requests",
    )
    failure_msg: str | None = Field(
        default=None,
        max_length=280,
        description="Failure or rejection reason",
    )

    @field_validator("data")
    @classmethod
    def validate_data(cls, value: list[dict] | None):
        if value is not None:
            if not value:
                raise ValueError("Data cannot be empty")
            for row in value:
                if not isinstance(row, dict) or not row:
                    raise ValueError("Each data item must be a non-empty object")
                serialized_row = json.dumps(row, ensure_ascii=False)
                if len(serialized_row) > 280:
                    raise ValueError("Each data item is too large")
        return value