"""Shared service instances for the API layer, injected via FastAPI ``Depends``.

Each getter is cached so the whole app shares one instance. Tests can swap any of
them with ``app.dependency_overrides[get_x] = lambda: fake``.
"""

from functools import lru_cache

from app.core.llm import LLMClient
from app.core.rate_limiter import RateLimiter
from app.core.usage_limit import DailyLimit, UsageLedger
from app.services.analysis_pipeline import AnalysisPipeline
from app.services.answer_drafter import AnswerDrafter
from app.services.answer_reviser import AnswerReviser
from app.services.company_research import CompanyResearchService
from app.services.guardrails import GuardrailService
from app.services.job_scraper import JobScraper
from app.services.question_generator import QuestionGenerator
from app.services.rag import RAGService
from app.services.report_generator import ReportGenerator
from app.config import settings
from app.services.resume_parser import ResumeParser
from app.storage.session_store import SessionStore


@lru_cache
def get_llm_client() -> LLMClient:
    """The main model, for the final report and answer revisions. One shared client per model,
    so calls reuse its pooled connection."""
    return LLMClient()


@lru_cache
def get_drafting_llm_client() -> LLMClient:
    """A faster model for writing interview questions and drafting answers."""
    return LLMClient(model=settings.claude_drafting_model)


@lru_cache
def get_extraction_llm_client() -> LLMClient:
    """The fastest model, for reading the job posting, resume and company details."""
    return LLMClient(model=settings.claude_extraction_model)


def all_llm_clients() -> list[LLMClient]:
    return [get_llm_client(), get_drafting_llm_client(), get_extraction_llm_client()]


@lru_cache
def get_usage_ledger() -> UsageLedger:
    """Guests' recent uses, saved to a file so a restart does not reset the daily limits."""
    return UsageLedger(path=settings.usage_store_path)


@lru_cache
def get_analysis_limit() -> DailyLimit:
    """Analyses a guest IP may start per day, across the plain and streaming endpoints."""
    return DailyLimit(get_usage_ledger(), "analyses", settings.guest_daily_analyses)


@lru_cache
def get_revision_limit() -> DailyLimit:
    """Answer revisions and final reports a guest IP may ask Claude for per day."""
    return DailyLimit(get_usage_ledger(), "revisions", settings.guest_daily_revisions)


@lru_cache
def get_sign_in_limiter() -> RateLimiter:
    """Failed sign-ins per IP: 5 in 15 minutes, so the password cannot be guessed by trying many."""
    return RateLimiter(limit=5, window_seconds=15 * 60)


@lru_cache
def get_session_store() -> SessionStore:
    return SessionStore()


@lru_cache
def get_rag_service() -> RAGService:
    return RAGService()


@lru_cache
def get_guardrail_service() -> GuardrailService:
    """Its LLM is used only for rewrite suggestions, which the app does not ask for."""
    return GuardrailService(llm_client=get_llm_client())


@lru_cache
def get_answer_reviser() -> AnswerReviser:
    return AnswerReviser(llm_client=get_llm_client())


@lru_cache
def get_report_generator() -> ReportGenerator:
    return ReportGenerator(llm_client=get_llm_client())


@lru_cache
def get_analysis_pipeline() -> AnalysisPipeline:
    extraction_llm = get_extraction_llm_client()
    drafting_llm = get_drafting_llm_client()
    rag_service = get_rag_service()
    return AnalysisPipeline(
        job_scraper=JobScraper(llm_client=extraction_llm),
        resume_parser=ResumeParser(llm_client=extraction_llm),
        company_research_service=CompanyResearchService(llm_client=extraction_llm),
        rag_service=rag_service,
        question_generator=QuestionGenerator(llm_client=drafting_llm),
        answer_drafter=AnswerDrafter(
            rag_service=rag_service,
            llm_client=drafting_llm,
            guardrails=get_guardrail_service(),
        ),
    )
