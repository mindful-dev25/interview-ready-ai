import asyncio

from app.schemas import AnalysisRequest
from app.services.analysis_pipeline import AnalysisPipeline
from app.services.answer_drafter import AnswerDrafter
from app.services.rag import RAGService
from app.storage.vector_store import VectorStore
from tests.fakes import (
    DRAFT_REPLY,
    JOB_PAGE_TEXT,
    RESUME_TEXT,
    FakeCompanyResearch,
    FakeLLM,
    FakeQuestionGenerator,
    FakeResumeParser,
    FakeScraper,
)

LONG_JOB_TEXT = " ".join([JOB_PAGE_TEXT] * 3)


class Barrier:
    """Lets each caller through only once ``parties`` callers are waiting, so steps run one
    after another would never all arrive and the test would time out instead of passing."""

    def __init__(self, parties: int) -> None:
        self.parties = parties
        self.arrived = 0
        self.all_here = asyncio.Event()

    async def wait(self) -> None:
        self.arrived += 1
        if self.arrived == self.parties:
            self.all_here.set()
        await asyncio.wait_for(self.all_here.wait(), timeout=2)


def pipeline_with(tmp_path, scraper, resume_parser, research) -> AnalysisPipeline:
    rag = RAGService(VectorStore(persist_dir=str(tmp_path / "index")))
    return AnalysisPipeline(
        job_scraper=scraper,
        resume_parser=resume_parser,
        company_research_service=research,
        rag_service=rag,
        question_generator=FakeQuestionGenerator(),
        answer_drafter=AnswerDrafter(rag_service=rag, llm_client=FakeLLM(DRAFT_REPLY)),
    )


def test_job_research_and_resume_are_processed_at_the_same_time(tmp_path):
    barrier = Barrier(3)

    class Scraper(FakeScraper):
        async def parse_text(self, job_text, job_url=""):
            await barrier.wait()
            return await super().parse_text(job_text, job_url)

    class ResumeParser(FakeResumeParser):
        async def parse_text(self, resume_text):
            await barrier.wait()
            return await super().parse_text(resume_text)

    class Research(FakeCompanyResearch):
        async def research(self, company_name, job_page_text):
            await barrier.wait()
            return await super().research(company_name, job_page_text)

    pipeline = pipeline_with(tmp_path, Scraper(), ResumeParser(), Research())
    request = AnalysisRequest(job_text=LONG_JOB_TEXT, resume_text=RESUME_TEXT)

    state = asyncio.run(pipeline.run("s1", request))

    assert barrier.arrived == 3
    # The research ran before the company was known; the parsed job's name is used.
    assert state.company_research.company_name == "Example Corp"
    assert state.company_research.summary == "Builds developer tools."


def test_research_without_a_company_in_the_posting_or_the_research_is_dropped(tmp_path):
    class Scraper(FakeScraper):
        async def parse_text(self, job_text, job_url=""):
            return {**await super().parse_text(job_text, job_url), "company": ""}

    class Research(FakeCompanyResearch):
        async def research(self, company_name, job_page_text):
            return {"company_name": "", "summary": "Something vague."}

    pipeline = pipeline_with(tmp_path, Scraper(), FakeResumeParser(), Research())
    request = AnalysisRequest(job_text=LONG_JOB_TEXT, resume_text=RESUME_TEXT)

    state = asyncio.run(pipeline.run("s1", request))

    assert state.company_research.company_name is None
    assert state.company_research.summary is None
