from typing import Any

from app.core.llm import EXTRACTION_EFFORT, LLMClient
from app.core.llm_json import coerce_str_list, coerce_text, parse_json_response
from app.core.prompts import truncate_for_prompt

_SYSTEM_PROMPT = (
    "You are a company research assistant. Extract only factual information from the provided text. "
    "Do not add external knowledge or assumptions. Return valid JSON only."
)
_LIST_FIELDS = ("values", "recent_highlights")


class CompanyResearchService:
    """Extract company research from job posting text."""

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def research(self, company_name: str | None, job_page_text: str) -> dict[str, Any]:
        """Extract company facts from the posting.

        ``company_name`` may be empty: the model then names the hiring company itself, which lets
        this run at the same time as job parsing instead of waiting for it.
        """
        company_name = (company_name or "").strip()
        if not job_page_text or not job_page_text.strip():
            return self._empty_research(company_name)

        response = await self.llm.generate(
            prompt=self._build_prompt(company_name, job_page_text),
            system_prompt=_SYSTEM_PROMPT,
            effort=EXTRACTION_EFFORT,
        )
        parsed = parse_json_response(response, expect=dict, context="researching company")

        return {
            "company_name": coerce_text(parsed.get("company_name")) or company_name,
            "summary": coerce_text(parsed.get("summary")),
            **{field: coerce_str_list(parsed.get(field)) for field in _LIST_FIELDS},
        }

    def _build_prompt(self, company_name: str, job_page_text: str) -> str:
        subject = f"'{company_name}'" if company_name else "the hiring company (name it in company_name)"
        return (
            f"Extract company research for {subject} from the following job posting text. "
            "Return only valid JSON with the fields: company_name, summary, values, recent_highlights. "
            "Use strings for company_name and summary. Use arrays for values and recent_highlights. "
            "Only include information explicitly mentioned in the text. "
            "If a field is not mentioned, return an empty string or empty array. "
            "Do not invent facts or make assumptions. Mark uncertain information with '(uncertain)'.\n\n"
            f"Job posting text:\n{truncate_for_prompt(job_page_text.strip())}"
        )

    def _empty_research(self, company_name: str) -> dict[str, Any]:
        return {
            "company_name": company_name,
            "summary": "",
            **{field: [] for field in _LIST_FIELDS},
        }
