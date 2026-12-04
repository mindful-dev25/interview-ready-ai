"""End-to-end analysis pipeline: job posting + resume -> reviewed-ready interview prep."""

import asyncio
import logging
from typing import Any

from app.schemas import (
    AnalysisRequest,
    AnalysisStatus,
    CompanyResearch,
    HumanReviewStatus,
    InterviewAnswer,
    InterviewQuestion,
    JobRequirements,
    SessionState,
)
from app.services.analysis_progress import ProgressCallback, ProgressReporter
from app.services.answer_drafter import AnswerDrafter
from app.services.company_research import CompanyResearchService
from app.services.context_documents import build_context_documents
from app.services.default_questions import fallback_questions, wrap_with_standard_questions
from app.services.job_scraper import MIN_JOB_TEXT_WORDS, JobScraper
from app.services.question_generator import QuestionGenerator
from app.services.rag import RAGService
from app.services.resume_parser import ResumeParser
from app.services.urls import normalize_job_url, safe_url

logger = logging.getLogger(__name__)


class AnalysisPipeline:
    """Orchestrates scraping, parsing, research, indexing, question generation and drafting.

    A job page that cannot be read stops the run before any LLM call is made.
    Every later step degrades gracefully: a failed step is logged and replaced by a
    generic fallback, and user-relevant fallbacks are reported in ``metadata["warnings"]``.
    """

    def __init__(
        self,
        job_scraper: JobScraper,
        resume_parser: ResumeParser,
        company_research_service: CompanyResearchService,
        rag_service: RAGService,
        question_generator: QuestionGenerator,
        answer_drafter: AnswerDrafter,
    ) -> None:
        self.job_scraper = job_scraper
        self.resume_parser = resume_parser
        self.company_research_service = company_research_service
        self.rag_service = rag_service
        self.question_generator = question_generator
        self.answer_drafter = answer_drafter

    async def run(
        self, session_id: str, request: AnalysisRequest, on_progress: ProgressCallback | None = None
    ) -> SessionState:
        job_url = normalize_job_url(request.job_url)
        job_text = (request.job_text or "").strip()
        if not job_url and not job_text:
            raise ValueError("A job URL or a pasted job description is required.")

        progress = ProgressReporter(on_progress)
        progress.start()

        # Pasted text wins over the URL: the user supplies it when the page cannot be fetched.
        # Otherwise the page is read first, so an unreadable one raises here, before any LLM call.
        job_text = job_text or await self.job_scraper.fetch_text(job_url)

        async def parse_job() -> dict[str, Any]:
            job_data = await self.job_scraper.parse_text(job_text, job_url)
            progress.finish("job")
            return job_data

        async def research_company() -> CompanyResearch | None:
            research = await self._research_company(job_text)
            progress.finish("research")
            return research

        async def parse_resume() -> tuple[dict[str, Any], str | None]:
            parsed = await self._parse_resume(request.resume_text)
            progress.finish("resume")
            return parsed

        # Parsing the job, researching the company and parsing the resume all read only the raw
        # text, so the three LLM calls run at the same time instead of one after another.
        job_data, research, (resume_data, resume_warning) = await asyncio.gather(
            parse_job(), research_company(), parse_resume()
        )
        company_research = self._merge_company(job_data, research)
        job_requirements = self._build_job_requirements(job_url, job_data)

        async def generate_questions() -> list[InterviewQuestion]:
            questions = await self._generate_questions(resume_data, job_requirements, company_research)
            progress.finish("questions")
            return questions

        # Question writing does not use the evidence index, so indexing runs alongside it.
        _, questions = await asyncio.gather(
            self._index_context(session_id, request.resume_text, job_data, job_requirements, company_research),
            generate_questions(),
        )
        answers = await self._draft_answers(session_id, questions, request.resume_text, progress)

        return SessionState(
            session_id=session_id,
            status=AnalysisStatus.needs_review,
            request=request,
            job_requirements=job_requirements,
            company_research=company_research,
            questions=questions,
            answers=answers,
            metadata={
                "job_url": job_url,
                "has_resume_text": bool(request.resume_text),
                "company": job_requirements.company,
                "role": job_requirements.title,
                # Shown to the user: steps that fell back to generic behavior.
                "warnings": [w for w in (job_data.get("warning"), resume_warning) if w],
            },
        )

    @staticmethod
    def _build_job_requirements(job_url: str, job_data: dict[str, Any]) -> JobRequirements:
        return JobRequirements(
            source_url=job_url,
            title=job_data.get("title") or None,
            company=job_data.get("company") or None,
            location=job_data.get("location") or None,
            responsibilities=job_data.get("responsibilities", []),
            required_skills=job_data.get("required_skills", []),
            preferred_skills=job_data.get("preferred_skills", []),
            keywords=job_data.get("keywords", []),
            raw_text=job_data.get("raw_text"),
        )

    async def _parse_resume(self, resume_text: str | None) -> tuple[dict[str, Any], str | None]:
        """Return the structured resume and, if parsing fell back, a warning for the user."""
        if not resume_text or not resume_text.strip():
            return {}, None
        try:
            return await self.resume_parser.parse_text(resume_text), None
        except ValueError as exc:
            # Raised for resumes that are too short or unstructured; the message is user-facing.
            return {}, str(exc)
        except Exception:
            logger.warning("Resume parsing failed; continuing without structured resume data.", exc_info=True)
            return {}, "The resume could not be analyzed in detail, so questions may be less tailored."

    async def _research_company(self, job_text: str) -> CompanyResearch | None:
        """Research the hiring company from the posting text; None if it is too short or this fails.

        Runs before the job is parsed, so the company name is not known yet and the model finds it.
        """
        if len(job_text.split()) < MIN_JOB_TEXT_WORDS:
            return None
        try:
            research_data = await self.company_research_service.research(None, job_text)
            return CompanyResearch(
                company_name=research_data.get("company_name") or None,
                website=safe_url(research_data.get("website", "")),
                summary=research_data.get("summary") or None,
                products=research_data.get("products", []),
                values=research_data.get("values", []),
                recent_highlights=research_data.get("recent_highlights", []),
                interview_signals=research_data.get("interview_signals", []),
            )
        except Exception:
            logger.warning("Company research failed.", exc_info=True)
            return None

    @staticmethod
    def _merge_company(job_data: dict[str, Any], research: CompanyResearch | None) -> CompanyResearch:
        """Combine the research with the company name from the parsed job.

        Without a company in the job posting, research is used only if it found a company name,
        so a posting that names no employer gets no invented company details.
        """
        job_company = job_data.get("company") or None
        if research is None:
            return CompanyResearch(company_name=job_company)
        if job_company:
            # The parsed job's name wins so the report shows one consistent company name.
            return research.model_copy(update={"company_name": job_company})
        return research if research.company_name else CompanyResearch(company_name=None)

    async def _index_context(
        self,
        session_id: str,
        resume_text: str | None,
        job_data: dict[str, Any],
        job_requirements: JobRequirements,
        company_research: CompanyResearch,
    ) -> None:
        documents = build_context_documents(resume_text, job_data, job_requirements, company_research)
        if not documents:
            return
        try:
            await self.rag_service.index_context(session_id, documents)
        except Exception:
            logger.warning("Indexing context failed; answers will be drafted without evidence.", exc_info=True)

    async def _generate_questions(
        self,
        resume_data: dict[str, Any],
        job_requirements: JobRequirements,
        company_research: CompanyResearch,
    ) -> list[InterviewQuestion]:
        job_req_dict = {
            "title": job_requirements.title,
            "company": job_requirements.company,
            "responsibilities": job_requirements.responsibilities,
            "required_skills": job_requirements.required_skills,
            "preferred_skills": job_requirements.preferred_skills,
            "keywords": job_requirements.keywords,
        }
        company_dict = {
            "company_name": company_research.company_name,
            "summary": company_research.summary,
            "values": company_research.values,
        }

        try:
            generated = await self.question_generator.generate_questions(
                resume_data=resume_data,
                job_requirements=job_req_dict,
                company_research=company_dict,
            )
        except Exception:
            logger.warning("Question generation failed; using fallback questions.", exc_info=True)
            generated = fallback_questions()

        return wrap_with_standard_questions(generated)

    async def _draft_answers(
        self,
        session_id: str,
        questions: list[InterviewQuestion],
        resume_text: str | None,
        progress: ProgressReporter,
    ) -> list[InterviewAnswer]:
        progress.expect_drafts(len(questions))
        try:
            return await self.answer_drafter.draft_answers(
                session_id, questions, resume_text=resume_text, on_drafted=progress.draft_finished
            )
        except Exception:
            logger.warning("Answer drafting failed; returning empty drafts.", exc_info=True)
            return [
                InterviewAnswer(
                    id=f"a{i + 1}",
                    question=question,
                    draft_answer="",
                    evidence_used=[],
                    human_status=HumanReviewStatus.pending,
                )
                for i, question in enumerate(questions)
            ]
