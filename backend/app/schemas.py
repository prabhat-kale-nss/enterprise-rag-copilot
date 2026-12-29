"""Pydantic request and response models. Every response carries request_id."""

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import settings

Status = Literal["Answered", "Not in knowledge base", "Pending review", "Refused"]
AccessLevel = Literal["All staff", "Department", "Managers only"]


class Strict(BaseModel):
    """Unknown fields (such as a forged role or company) are rejected."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Response(BaseModel):
    request_id: str


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(Response):
    error: ErrorDetail


class HealthResponse(Response):
    status: Literal["alive", "ready", "not ready"]
    checks: dict[str, str] = {}


class LoginRequest(Strict):
    user_id: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=100)


class UserInfo(BaseModel):
    user_id: str
    name: str
    company: str
    department: str | None
    role: str


class LoginResponse(Response):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserInfo


class ChatRequest(Strict):
    question: str = Field(min_length=3, max_length=settings.max_question_chars)


class Citation(BaseModel):
    number: int
    doc_id: str
    title: str
    section: str
    version: str
    chunk_id: str
    excerpt: str


class ChatResponse(Response):
    status: Status
    answer: str
    citations: list[Citation] = []


class ConversationItem(ChatResponse):
    question: str
    created_at: str
    rating: str | None = None


class ConversationList(Response):
    items: list[ConversationItem]


class FeedbackRequest(Strict):
    request_id: str = Field(min_length=5, max_length=60)
    rating: Literal["helpful", "not helpful"]
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(Response):
    feedback_id: str
    answer_request_id: str
    message: str


class DocumentItem(BaseModel):
    doc_id: str
    company: str
    department: str
    title: str
    version: str
    effective_from: date
    superseded_on: date | None
    access_level: AccessLevel
    format: str
    uploaded_by: str
    uploaded_at: str
    chunk_count: int
    can_manage: bool = False


class DocumentList(Response):
    items: list[DocumentItem]


class DocumentResult(Response):
    result: Literal["created", "updated", "unchanged", "deleted"]
    doc_id: str
    title: str
    version: str
    chunks: int
    embeddings_created: int


class ReviewItem(BaseModel):
    review_id: str
    answer_request_id: str
    question: str
    asked_by: str
    reason: str
    draft_answer: str
    citations: list[Citation]
    decision: str | None
    final_answer: str | None
    reviewer_id: str | None
    created_at: str
    decided_at: str | None


class ReviewList(Response):
    items: list[ReviewItem]


class ReviewDecision(Strict):
    decision: Literal["approve", "edit", "reject"]
    final_answer: str | None = Field(default=None, max_length=4000)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("final_answer")
    @classmethod
    def not_blank(cls, value):
        if value is not None and not value.strip():
            raise ValueError("final_answer cannot be blank")
        return value


class ReviewResult(Response):
    review_id: str
    decision: Literal["Approved", "Edited", "Rejected"]
    final_answer: str


class AuditList(Response):
    items: list[dict[str, Any]]


class MonitoringResponse(Response):
    company: str
    metrics: dict[str, Any]
    recent_requests: list[dict[str, Any]]
    negative_feedback: list[dict[str, Any]]
    security_events: list[dict[str, Any]]


class TraceResponse(Response):
    trace: dict[str, Any]