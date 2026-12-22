"""Vocabularies, regexes and small text helpers shared by the guardrail checks."""

import re

SENSITIVE_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b\d{3}-\d{2}-\d{4}\b",  # SSN
        r"\b\d{3}[ .-]?\d{2}[ .-]?\d{4}\b",  # SSN alternate
        r"\b\d{3}[ .-]?\d{3}[ .-]?\d{4}\b",  # phone number
        r"\b\w+@\w+\.\w+\b",  # email
        r"\b\$\d+[\d,]*\b",  # salary
        r"\b(salary|compensation|pay|bank account|credit card)\b",
        r"\b(confidential|proprietary|secret|private data)\b",
    )
]

EXAGGERATION_TERMS = [
    "senior",
    "lead",
    "principal",
    "expert",
    "architect",
    "owned",
    "directed",
    "managed a team",
    "head of",
    "drove",
    "pioneered",
    "championed",
]

# Phrases that signal the answer includes a concrete example.
EXAMPLE_TRIGGERS = [
    "for example",
    "for instance",
    "during",
    "while",
    "when",
    "as part of",
    "in a project",
    "on a project",
    "with a team",
    "resulting in",
    "resulted in",
    "improved",
    "reduced",
    "increased",
    "delivered",
    "launched",
    "built",
]

# Verbs that turn a sentence into a factual claim about past work.
ASSERTION_TERMS = [
    "led",
    "built",
    "rebuilt",
    "designed",
    "redesigned",
    "developed",
    "owned",
    "implemented",
    "managed",
    "improved",
    "delivered",
    "reduced",
    "increased",
    "created",
]

# Words that say nothing about what a claim is about. Shorter words are left out by length.
_COMMON_WORDS = frozenset(
    "about after also been before both could does doing each from have having into just made make many more most "
    "much only other over some such than that their them then there these they this those through used using very "
    "well were what when where which while will with within work worked working would your".split()
)
_MIN_DISTINCTIVE_WORD_LENGTH = 4
# Long enough to tell words apart, short enough that "supported" matches "supporting".
_STEM_LENGTH = 5

# Only evidence ids, as in ``[evidence-1a2b]`` or ``[evidence-1a2b, evidence-3c4d]``: other bracketed text, such
# as "[React, Vue]", is part of the answer. The frontend's EVIDENCE_ID in lib/answers.ts follows the same shape.
_EVIDENCE_ID = r"evidence[-_]\w+"
_CITATION_RE = re.compile(rf"\[\s*({_EVIDENCE_ID}(?:\s*[,;]\s*{_EVIDENCE_ID})*)\s*\]", re.IGNORECASE)
_SPACE_BEFORE_CITATION_RE = re.compile(rf"[ \t]*{_CITATION_RE.pattern}", re.IGNORECASE)
_ASSERTION_RE = re.compile(rf"\b({'|'.join(ASSERTION_TERMS)})\b")
_PERSONAL_REFERENCE_RE = re.compile(r"\b(i|my|we|our|me)\b")
# A citation right after the full stop, as in "I built it. [evidence-1a2b]", belongs to the sentence before it.
_SENTENCE_END_RE = re.compile(rf"[.!?](?:[ \t]*{_CITATION_RE.pattern})*[.!?]*(?=\s|$)", re.IGNORECASE)
_WORD_RE = re.compile(r"\w+")


def split_sentences(text: str) -> list[str]:
    """Split into sentences, each with the citations that follow it."""
    ends = [match.end() for match in _SENTENCE_END_RE.finditer(text)]
    sentences = (text[start:end].strip() for start, end in zip([0, *ends], [*ends, len(text)]))
    return [sentence for sentence in sentences if sentence]


def extract_evidence_ids(text: str) -> list[str]:
    """Return the unique ids cited in the text as ``[id]`` or ``[id1, id2]``, in first-seen order."""
    ids = (
        evidence_id.strip()
        for match in _CITATION_RE.finditer(text)
        for evidence_id in re.split(r"[,;]", match.group(1))
    )
    return list(dict.fromkeys(evidence_id for evidence_id in ids if evidence_id))


def strip_citations(text: str) -> str:
    """Drop the citations, each with the space before it, and leave the rest of the text exactly as it is."""
    return _SPACE_BEFORE_CITATION_RE.sub("", text)


def has_citation(text: str) -> bool:
    return bool(_CITATION_RE.search(text))


def has_personal_reference(text: str) -> bool:
    return bool(_PERSONAL_REFERENCE_RE.search(text.lower()))


def has_assertion(text: str) -> bool:
    return bool(_ASSERTION_RE.search(text.lower()))


def word_stems(text: str) -> set[str]:
    return {_stem(word) for word in _WORD_RE.findall(text.lower())}


def is_backed_by(claim: str, known_stems: set[str]) -> bool:
    """Whether a text with these word stems mentions what the claim is about.

    At least half of the claim's distinctive words have to appear, and all of its numbers, since a
    made-up figure in an otherwise true sentence is the easiest invention to miss.
    """
    words = set(_WORD_RE.findall(strip_citations(claim).lower()))
    numbers = {word for word in words if word[0].isdigit()}
    distinctive = {
        _stem(word)
        for word in words - numbers - _COMMON_WORDS - set(ASSERTION_TERMS)
        if len(word) >= _MIN_DISTINCTIVE_WORD_LENGTH
    }
    if not numbers <= known_stems:
        return False
    return bool(distinctive) and 2 * len(distinctive & known_stems) >= len(distinctive)


def _stem(word: str) -> str:
    return word if word[0].isdigit() else word[:_STEM_LENGTH]
