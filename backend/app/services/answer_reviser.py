from app.core.llm import LLMClient
from app.core.prompts import REVISION_PROMPT, SYSTEM_PROMPT
from app.schemas import InterviewAnswer


class AnswerReviser:
    """Rewrite an answer, including the user's own edits to it, according to the reviewer's notes."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def revise(self, answer: InterviewAnswer, reviewer_notes: str) -> str:
        prompt = REVISION_PROMPT.format(
            question=answer.question.question,
            current_answer=answer.current_text,
            reviewer_notes=reviewer_notes,
        )
        return await self.llm.generate(prompt, system_prompt=SYSTEM_PROMPT)
