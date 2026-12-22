"""Fixed interview questions that bookend generated ones, plus a fallback set."""

from app.schemas import InterviewQuestion

_OPENING_QUESTIONS = ("Tell me about yourself.", "Why are you interested in this role?")
_CLOSING_QUESTION = "What questions do you have for us?"
_FALLBACK_QUESTIONS = (
    "Tell me about a time you solved a challenging technical problem.",
    "How do you prioritize tasks when facing multiple deadlines?",
    "Describe a project you're most proud of.",
    "How do you handle feedback and code review?",
    "Tell me about a time you disagreed with a team decision.",
    "How do you approach learning a new codebase or technology?",
    "Describe a time you delivered under tight constraints.",
)


def _numbered(texts: list[str]) -> list[InterviewQuestion]:
    return [InterviewQuestion(id=f"q{number}", question=text) for number, text in enumerate(texts, start=1)]


def fallback_questions() -> list[InterviewQuestion]:
    """Generic questions used when LLM question generation fails."""
    return _numbered(list(_FALLBACK_QUESTIONS))


def wrap_with_standard_questions(generated: list[InterviewQuestion]) -> list[InterviewQuestion]:
    """Bookend the generated questions with the standard opener and closer, and number them all in order."""
    return _numbered([*_OPENING_QUESTIONS, *(question.question for question in generated), _CLOSING_QUESTION])
