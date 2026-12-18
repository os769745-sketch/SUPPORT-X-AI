from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[str, Field(min_length=1, max_length=3000)]
    conversation_id: UUID | None = None

    @field_validator("message", mode="before")
    @classmethod
    def trim_message(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ChatResponse(BaseModel):
    conversation_id: UUID
    reply: Annotated[str, Field(min_length=1, max_length=8000)]


class ChatMessageResponse(BaseModel):
    role: str
    content: str


class ChatHistoryResponse(BaseModel):
    conversation_id: UUID
    messages: list[ChatMessageResponse]
