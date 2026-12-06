"""Pydantic 请求体模型。响应主要由 serializers 显式构造 DTO，避免保密字段外泄。"""
from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str
    password: str


class ClockAdvanceIn(BaseModel):
    days: int = 0
    hours: int = 0
    to: str | None = None


class ManuscriptCreateIn(BaseModel):
    title: str = Field(min_length=2, max_length=256)
    direction: str = Field(min_length=2, max_length=128)
    abstract: str = ""
    content: str = Field(min_length=10)
    figures: list[dict] = []
    author_real_name: str | None = None
    author_institution: str | None = None
    corresponding_email: str | None = None


class AnonymityFixIn(BaseModel):
    content: str = Field(min_length=10)
    figures: list[dict] | None = None
    note: str = ""


class AnonymityReviewIn(BaseModel):
    decision: str = Field(pattern="^(pass|return)$")
    comment: str = ""


class InviteIn(BaseModel):
    reviewer_id: int
    deadline_days: int | None = None
    note: str = ""


class AssignmentActionIn(BaseModel):
    reason: str = ""


class ReportIn(BaseModel):
    confidential_note: str = ""
    reviewer_recommendation: str = ""   # accept/minor_revise/major_revise/reject/""
    public_summary: str
    points: list[dict] = []              # [{code?, content}]


class SupplementIn(BaseModel):
    public_text: str = ""
    confidential_note: str = ""


class ReleaseIn(BaseModel):
    editor_note: str = ""


class RecommendationIn(BaseModel):
    recommendation: str = Field(pattern="^(accept|revise|reject)$")
    rationale: str = ""


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(accept|minor_revise|major_revise|reject)$")
    letter: str = Field(min_length=1)
    requirements: list[str] = []


class AssignEditorIn(BaseModel):
    editor_id: int


class PrepDraftIn(BaseModel):
    title: str | None = None
    body: str = ""
    linked_refs: list[str] = []
    note: str = ""


class ResponseItemIn(BaseModel):
    requirement_id: int
    reply: str = ""
    resolution: str = "draft"          # changed / not_adopted / draft
    change_location: str = ""


class ResponsesSaveIn(BaseModel):
    responses: list[ResponseItemIn]


class RevisionSubmitIn(BaseModel):
    content: str = Field(min_length=10)
    figures: list[dict] = []
    change_summary: str = ""


class WithdrawIn(BaseModel):
    reason: str = ""


class ResetIn(BaseModel):
    confirm: bool = False
