import asyncio
import logging
from collections.abc import Callable
from typing import Any

from app.core.llm import DRAFTING_EFFORT, LLMClient
from app.core.prompts import ANSWER_DRAFT_PROMPT
from app.schemas import EvidenceItem, EvidenceSourceType, InterviewAnswer, InterviewQuestion
from app.services.guardrails import GuardrailService
from app.services.guardrails.text import extract_evidence_ids
from app.services.rag import RAGService

logger = logging.getLogger(__name__)

# Drafts run concurrently. The cap covers a full set (7 generated + 3 standard questions), so all
# answers are drafted in one round; the SDK retries if the API asks to slow down (HTTP 429).
MAX_CONCURRENT_DRAFTS = 10
EVIDENCE_PER_QUESTION = 5

_SYSTEM_PROMPT = (
    "You are an expert interview coach. Draft short, confident, first-person interview answers "
    "in plain, easy English: short sentences, everyday words, no jargon. "
    "When resume evidence is available, make answers specific and personal. "
    "When no evidence is available, write strong general answers that demonstrate the competency — "
    "never use placeholder brackets or leave sentences incomplete."
)

# Labels of the line-based reply format requested by ANSWER_DRAFT_PROMPT.
_DRAFT_LABEL = "draft answer:"
_EVIDENCE_LABEL = "evidence used:"


class AnswerDrafter:
    """Draft interview answers using RAG and the LLM, optionally checking each with guardrails."""

    def __init__(
        self,
        rag_service: RAGService | None = None,
        llm_client: LLMClient | None = None,
        guardrails: GuardrailService | None = None,
        max_concurrency: int = MAX_CONCURRENT_DRAFTS,
    ) -> None:
        self.rag = rag_service or RAGService()
        self.llm = llm_client or LLMClient()
        self.guardrails = guardrails
        self.max_concurrency = max(1, max_concurrency)

    async def draft_answers(
        self,
        session_id: str,
        questions: list[InterviewQuestion],
        resume_text: str | None = None,
        on_drafted: Callable[[], None] | None = None,
    ) -> list[InterviewAnswer]:
        """Draft one answer per question, concurrently, returned in question order.

        ``on_drafted`` is called each time one answer is finished, in whatever order they finish.
        """
        semaphore = asyncio.Semaphore(self.max_concurrency)

        async def draft(question: InterviewQuestion) -> InterviewAnswer:
            async with semaphore:
                answer = await self._draft_answer(session_id, question, resume_text)
            if on_drafted is not None:
                on_drafted()
            return answer

        return list(await asyncio.gather(*(draft(question) for question in questions)))

    async def _draft_answer(
        self,
        session_id: str,
        question: InterviewQuestion,
        resume_text: str | None,
    ) -> InterviewAnswer:
        try:
            evidence = await self.rag.retrieve(session_id, question.question, limit=EVIDENCE_PER_QUESTION)
        except Exception:
            logger.warning("Evidence retrieval failed for question %s.", question.id, exc_info=True)
            evidence = []

        prompt = ANSWER_DRAFT_PROMPT.format(
            question=question.question,
            evidence=self.rag.format_evidence_for_prompt(evidence) or "No resume or job evidence available.",
        )
        try:
            response = await self.llm.generate(
                prompt=prompt, system_prompt=_SYSTEM_PROMPT, effort=DRAFTING_EFFORT
            )
            draft_answer, listed_ids = self._parse_response(response)
        except Exception:
            logger.warning("Drafting failed for question %s.", question.id, exc_info=True)
            draft_answer, listed_ids = "", []

        answer = self._build_answer(question, evidence, draft_answer, listed_ids)
        await self._apply_guardrails(answer, evidence, resume_text)
        return answer

    async def _apply_guardrails(
        self,
        answer: InterviewAnswer,
        evidence: list[dict[str, Any]],
        resume_text: str | None,
    ) -> None:
        if self.guardrails is None or not answer.draft_answer:
            return
        try:
            await self.guardrails.check(answer, evidence, resume_text)
        except Exception:
            logger.warning("Guardrail review failed for answer %s.", answer.id, exc_info=True)

    def _parse_response(self, response: str) -> tuple[str, list[str]]:
        """The draft and the evidence ids listed as used; a reply without labels is all draft."""
        draft_lines: list[str] = []
        evidence_ids: list[str] = []
        in_draft = False

        for raw_line in response.strip().split("\n"):
            line = raw_line.strip()
            label_line = line.lstrip("-* ").lower()
            value = line.split(":", 1)[1].strip().strip("*").strip() if ":" in line else ""

            if label_line.startswith(_DRAFT_LABEL):
                in_draft = True
                draft_lines = [value]
            elif label_line.startswith(_EVIDENCE_LABEL):
                in_draft = False
                evidence_ids = [item.strip().strip("[]") for item in value.split(",") if item.strip()]
            elif in_draft:
                draft_lines.append(line)

        draft = " ".join(line for line in draft_lines if line)
        return draft or response.strip(), evidence_ids

    def _build_answer(
        self,
        question: InterviewQuestion,
        evidence: list[dict[str, Any]],
        draft_answer: str,
        listed_ids: list[str],
    ) -> InterviewAnswer:
        # Count evidence the model listed as used and evidence it cited inline as [id].
        used_ids = set(listed_ids) | set(extract_evidence_ids(draft_answer))

        answer_id = "a" + question.id[1:] if question.id.startswith("q") else f"a_{question.id}"
        return InterviewAnswer(
            id=answer_id,
            question=question,
            draft_answer=draft_answer,
            evidence_used=[
                self._to_evidence_item(item) for item in evidence if item.get("id") in used_ids
            ],
        )

    @staticmethod
    def _to_evidence_item(item: dict[str, Any]) -> EvidenceItem:
        try:
            source_type = EvidenceSourceType(item.get("source_type", "generated"))
        except ValueError:
            source_type = EvidenceSourceType.generated

        return EvidenceItem(
            id=item["id"],
            source_type=source_type,
            source=item.get("source", "Unknown"),
            quote=item.get("quote", ""),
            relevance=item.get("relevance", ""),
            score=item.get("score"),
            metadata=item.get("metadata", {}),
        )
