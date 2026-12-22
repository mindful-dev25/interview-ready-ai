import json
from typing import Any

from app.core.llm import QUESTION_EFFORT, LLMClient
from app.core.llm_json import parse_json_response
from app.schemas import InterviewQuestion

QUESTION_COUNT = 7
MIN_VALID_QUESTIONS = 3

_SYSTEM_PROMPT = (
    "You are an interview question generator. Create tailored, specific questions based on the provided data. "
    "Return valid JSON only, no extra text."
)


class QuestionGenerator:
    """Generate tailored interview questions using the LLM."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def generate_questions(
        self,
        resume_data: dict[str, Any],
        job_requirements: dict[str, Any],
        company_research: dict[str, Any],
        skill_gaps: list[str] | None = None,
    ) -> list[InterviewQuestion]:
        prompt = self._build_prompt(resume_data, job_requirements, company_research, skill_gaps or [])
        response = await self.llm.generate(prompt=prompt, system_prompt=_SYSTEM_PROMPT, effort=QUESTION_EFFORT)
        parsed = parse_json_response(response, expect=list, context="generating questions")
        return self._normalize_questions(parsed)

    def _build_prompt(
        self,
        resume_data: dict[str, Any],
        job_requirements: dict[str, Any],
        company_research: dict[str, Any],
        skill_gaps: list[str],
    ) -> str:
        return (
            f"Generate exactly {QUESTION_COUNT} tailored interview questions based on the provided resume, "
            "job requirements, company research, and skill gaps. "
            f"Return only valid JSON: an array of {QUESTION_COUNT} strings, each the full text of one question. "
            "Cover a mix of behavioral, technical, project deep dive, role-specific, company motivation and "
            "weakness or gap handling questions, from easy to hard. "
            "Write each one as the interviewer would say it, with no number, category or difficulty label in front. "
            "Each question must be tailored to the candidate's resume strengths and to a requirement in the job posting. "
            "Do not include generic questions; make them specific.\n\n"
            f"Resume Data: {json.dumps(resume_data)}\n\n"
            f"Job Requirements: {json.dumps(job_requirements)}\n\n"
            f"Company Research: {json.dumps(company_research)}\n\n"
            f"Skill Gaps: {json.dumps(skill_gaps)}"
        )

    def _normalize_questions(self, parsed: list[Any]) -> list[InterviewQuestion]:
        texts = [item.strip() for item in parsed if isinstance(item, str) and item.strip()]
        if len(texts) < MIN_VALID_QUESTIONS:
            raise ValueError(f"Generated fewer than {MIN_VALID_QUESTIONS} valid questions.")
        return [
            InterviewQuestion(id=f"q{number}", question=text)
            for number, text in enumerate(texts[:QUESTION_COUNT], start=1)
        ]
