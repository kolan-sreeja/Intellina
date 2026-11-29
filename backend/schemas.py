from datetime import date
from typing import Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str = Field(min_length=1)


class QuizGenerateRequest(BaseModel):
    topic_ids: Optional[list[int]] = None  # None => complete diagnostic
    questions_per_topic: int = Field(default=2, ge=2, le=3)


class AnswerIn(BaseModel):
    question_id: int
    answer: str = ""


class QuizSubmitRequest(BaseModel):
    attempt_id: int
    answers: list[AnswerIn]


class RevisionRequest(BaseModel):
    days_remaining: int = Field(ge=1, le=365)
    hours_per_day: float = Field(ge=0.5, le=16)
    start_date: Optional[date] = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
