from enum import Enum
from datetime import datetime, timezone
from typing import Annotated, Any

from pydantic import BaseModel, Field, HttpUrl, StringConstraints

from app.core.limits import (
    MAX_ANSWER_CHARS,
    MAX_JOB_TEXT_CHARS,
    MAX_JOB_URL_CHARS,
    MAX_RESUME_CHARS,
    MAX_REVIEWER_NOTES_CHARS,
    MAX_SHORT_FIELD_CHARS,
)

ShortText = Annotated[str, StringConstraints(max_length=MAX_SHORT_FIELD_CHARS)]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AnalysisStatus(str, Enum):
    queued = "queued"
    running = "running"
    needs_review = "needs_review"
    complete = "complete"
    failed = "failed"


class HumanReviewStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    edited = "edited"
    needs_revision = "needs_revision"


class ReviewAction(str, Enum):
    approve = "approve"
    edit = "edit"
    request_revision = "request_revision"


class EvidenceSourceType(str, Enum):
    resume = "resume"
    job_description = "job_description"
    company_research = "company_research"
    generated = "generated"


class HealthResponse(BaseModel):
    status: str
    app_name: str


class UsageAllowance(BaseModel):
    """A guest's daily allowance of one kind of use."""

    limit: int
    remaining: int
    # When the next use frees up, if none is left now.
    next_available_at: datetime | None = None


class UsageStatus(BaseModel):
    # True for a signed-in user, who has no limits; the allowances are then left out.
    unlimited: bool
    analyses: UsageAllowance | None = None
    # Answer revisions and final reports together.
    revisions: UsageAllowance | None = None


class AuthStatusResponse(BaseModel):
    # True when APP_PASSWORD is set, so signing in is possible. Signing in is never required.
    sign_in_available: bool
    # True when the request carries a valid session cookie.
    signed_in: bool = False
    usage: UsageStatus


class PasswordSignInRequest(BaseModel):
    password: str = Field(max_length=1000)


class AnalyzeRequestMetadata(BaseModel):
    user_id: ShortText | None = None
    target_role: ShortText | None = None
    target_company: ShortText | None = None
    notes: str | None = Field(default=None, max_length=MAX_REVIEWER_NOTES_CHARS)
    tags: list[ShortText] = Field(default_factory=list, max_length=50)


class AnalyzeRequest(BaseModel):
    """An analysis request as stored with its session. Requests are received as ``AnalysisRequest``."""

    job_url: str = ""
    # Job description pasted by the user. When present it is used instead of fetching job_url,
    # for sites that block automated access or need a login.
    job_text: str | None = None
    resume_text: str | None = None
    resume_filename: str | None = None
    metadata: AnalyzeRequestMetadata = Field(default_factory=AnalyzeRequestMetadata)


class AnalysisRequest(AnalyzeRequest):
    """An analysis request as received, with size limits.

    They are not on ``AnalyzeRequest``, so sessions saved before the limits existed still load.
    """

    job_url: str = Field(default="", max_length=MAX_JOB_URL_CHARS)
    job_text: str | None = Field(default=None, max_length=MAX_JOB_TEXT_CHARS)
    resume_text: str | None = Field(default=None, max_length=MAX_RESUME_CHARS)
    resume_filename: ShortText | None = None


class ResumeTextResponse(BaseModel):
    """Text extracted from an uploaded resume file."""

    text: str
    filename: str | None = None
    page_count: int


class EvidenceItem(BaseModel):
    id: str
    source_type: EvidenceSourceType
    source: str
    quote: str
    relevance: str
    source_url: HttpUrl | None = None
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class JobRequirements(BaseModel):
    source_url: str
    title: str | None = None
    company: str | None = None
    location: str | None = None
    employment_type: str | None = None
    seniority: str | None = None
    summary: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    raw_text: str | None = None


class CompanyResearch(BaseModel):
    company_name: str | None = None
    website: HttpUrl | None = None
    summary: str | None = None
    products: list[str] = Field(default_factory=list)
    values: list[str] = Field(default_factory=list)
    recent_highlights: list[str] = Field(default_factory=list)
    interview_signals: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)


class InterviewQuestion(BaseModel):
    id: str
    question: str
    category: str | None = None
    difficulty: str | None = None
    rationale: str | None = None
    related_requirements: list[str] = Field(default_factory=list)


class GuardrailClaim(BaseModel):
    claim: str
    supported: bool = False
    evidence_ids: list[str] = Field(default_factory=list)
    explanation: str | None = None
    severity: str = "medium"
    suggested_fix: str | None = None


class TruthfulnessGuardrailResult(BaseModel):
    passed: bool = False
    score: float | None = None
    summary: str | None = None
    claims: list[GuardrailClaim] = Field(default_factory=list)
    unsupported_claims: list[GuardrailClaim] = Field(default_factory=list)


class CitationGuardrailResult(BaseModel):
    passed: bool = False
    summary: str | None = None
    cited_evidence_ids: list[str] = Field(default_factory=list)
    missing_citation_claims: list[str] = Field(default_factory=list)
    weak_citation_notes: list[str] = Field(default_factory=list)


class InterviewAnswer(BaseModel):
    id: str
    question: InterviewQuestion
    draft_answer: str = ""
    final_answer: str | None = None
    evidence_used: list[EvidenceItem] = Field(default_factory=list)
    truthfulness_guardrail: TruthfulnessGuardrailResult = Field(
        default_factory=TruthfulnessGuardrailResult
    )
    citation_guardrail: CitationGuardrailResult = Field(default_factory=CitationGuardrailResult)
    human_status: HumanReviewStatus = HumanReviewStatus.pending
    suggested_safe_rewrite: str | None = None
    reviewer_notes: list[str] = Field(default_factory=list)

    @property
    def current_text(self) -> str:
        """The answer as the user sees it: their final text if there is one, otherwise the AI draft."""
        return self.final_answer if self.final_answer and self.final_answer.strip() else self.draft_answer


class FinalReportResponse(BaseModel):
    session_id: str
    status: AnalysisStatus
    message: str
    report_markdown: str = ""
    approved_answers: list[InterviewAnswer] = Field(default_factory=list)
    outstanding_reviews: list[str] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=utc_now)
    # Layout version of report_markdown; reports saved before versioning count as 0.
    format_version: int = 0


class SessionState(BaseModel):
    session_id: str
    status: AnalysisStatus = AnalysisStatus.queued
    request: AnalyzeRequest | None = None
    job_requirements: JobRequirements | None = None
    company_research: CompanyResearch | None = None
    questions: list[InterviewQuestion] = Field(default_factory=list)
    answers: list[InterviewAnswer] = Field(default_factory=list)
    final_report: FinalReportResponse | None = None
    error_message: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AnalyzeResponse(BaseModel):
    session_id: str
    status: AnalysisStatus
    message: str
    questions: list[InterviewQuestion] = Field(default_factory=list)
    answers: list[InterviewAnswer] = Field(default_factory=list)
    next_action: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReviewActionRequest(BaseModel):
    session_id: ShortText
    answer_id: ShortText
    action: ReviewAction
    edited_answer: str | None = Field(default=None, max_length=MAX_ANSWER_CHARS)
    reviewer_notes: str | None = Field(default=None, max_length=MAX_REVIEWER_NOTES_CHARS)


class ReviewActionResponse(BaseModel):
    session_id: str
    answer_id: str
    human_status: HumanReviewStatus
    message: str
    answer: InterviewAnswer | None = None
    # Overall session status after this action, so clients need not derive it.
    session_status: AnalysisStatus | None = None


class RevisionRequest(BaseModel):
    session_id: ShortText
    answer_id: ShortText
    reviewer_notes: str = Field(max_length=MAX_REVIEWER_NOTES_CHARS)


class RevisionResponse(BaseModel):
    session_id: str
    answer_id: str
    human_status: HumanReviewStatus
    message: str
    answer: InterviewAnswer
    session_status: AnalysisStatus | None = None


AnalysisResponse = AnalyzeResponse
