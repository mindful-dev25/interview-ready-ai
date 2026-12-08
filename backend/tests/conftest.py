"""Fixtures shared by the API tests: the real app wired to fake services, with nothing on the network."""

import pytest
from fastapi.testclient import TestClient
from fakes import (
    DRAFT_REPLY,
    FakeCompanyResearch,
    FakeLLM,
    FakeQuestionGenerator,
    FakeResumeParser,
    FakeScraper,
    ReviserThatApprovesAnotherAnswerMeanwhile,
)

from app.api.dependencies import (
    get_analysis_limit,
    get_analysis_pipeline,
    get_answer_reviser,
    get_llm_client,
    get_report_generator,
    get_revision_limit,
    get_session_store,
    get_sign_in_limiter,
    get_usage_ledger,
)
from app.config import settings
from app.core.rate_limiter import RateLimiter
from app.core.usage_limit import DailyLimit, UsageLedger
from app.main import app
from app.services.analysis_pipeline import AnalysisPipeline
from app.services.answer_drafter import AnswerDrafter
from app.services.guardrails import GuardrailService
from app.services.rag import RAGService
from app.services.report_generator import ReportGenerator
from app.storage.session_store import SessionStore
from app.storage.vector_store import VectorStore


@pytest.fixture
def scraper() -> FakeScraper:
    return FakeScraper()


@pytest.fixture
def reviser(tmp_path) -> ReviserThatApprovesAnotherAnswerMeanwhile:
    return ReviserThatApprovesAnotherAnswerMeanwhile(SessionStore(path=str(tmp_path / "sessions")))


@pytest.fixture
def usage_ledger() -> UsageLedger:
    # A fresh ledger per test, kept in memory, so uses by earlier tests do not count.
    return UsageLedger()


@pytest.fixture
def analysis_limit(usage_ledger) -> DailyLimit:
    # High enough that only the tests about the limit reach it; they lower it.
    return DailyLimit(usage_ledger, "analyses", 100)


@pytest.fixture
def revision_limit(usage_ledger) -> DailyLimit:
    return DailyLimit(usage_ledger, "revisions", 100)


@pytest.fixture
def sign_in_limiter() -> RateLimiter:
    return RateLimiter(limit=5, window_seconds=15 * 60)


@pytest.fixture
def client(
    tmp_path, monkeypatch, scraper, reviser, usage_ledger, analysis_limit, revision_limit, sign_in_limiter
) -> TestClient:
    # The API tests run as a guest with no app password, even when backend/.env sets one.
    monkeypatch.setattr(settings, "app_password", "")
    rag = RAGService(VectorStore(persist_dir=str(tmp_path / "index")))
    llm = FakeLLM(DRAFT_REPLY)
    pipeline = AnalysisPipeline(
        job_scraper=scraper,
        resume_parser=FakeResumeParser(),
        company_research_service=FakeCompanyResearch(),
        rag_service=rag,
        question_generator=FakeQuestionGenerator(),
        answer_drafter=AnswerDrafter(
            rag_service=rag, llm_client=llm, guardrails=GuardrailService(llm_client=llm)
        ),
    )
    report_generator = ReportGenerator(llm_client=FakeLLM("# Final report"))

    overrides = {
        get_session_store: lambda: reviser.store,
        get_analysis_pipeline: lambda: pipeline,
        get_usage_ledger: lambda: usage_ledger,
        get_analysis_limit: lambda: analysis_limit,
        get_revision_limit: lambda: revision_limit,
        get_sign_in_limiter: lambda: sign_in_limiter,
        get_llm_client: lambda: llm,
        get_answer_reviser: lambda: reviser,
        get_report_generator: lambda: report_generator,
    }
    for dependency, provider in overrides.items():
        monkeypatch.setitem(app.dependency_overrides, dependency, provider)
    return TestClient(app)
