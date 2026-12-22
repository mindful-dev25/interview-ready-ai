import asyncio

import pytest
from fakes import FakeLLM

from app.services.guardrails import GuardrailService
from app.services.guardrails.text import (
    extract_evidence_ids,
    has_assertion,
    split_sentences,
    strip_citations,
)

UNCITED_CLAIM = "I led a team that built a new billing platform for our enterprise customers."
RESUME_EVIDENCE = [{"id": "evidence-1", "source_type": "resume", "quote": "Built the API gateway."}]


def review(service: GuardrailService, answer: str, **kwargs):
    return asyncio.run(service.review_answer(answer, **kwargs))


def test_uncited_personal_claim_is_flagged_and_rewritten():
    service = GuardrailService(llm_client=FakeLLM("A safer answer."))

    result = review(service, UNCITED_CLAIM, evidence=[])

    assert not result["truthfulness_result"].passed
    assert result["citation_result"].missing_citation_claims == [UNCITED_CLAIM]
    assert result["suggested_safe_rewrite"] == "A safer answer."


def test_rewrite_can_be_skipped_to_avoid_the_llm_call():
    llm = FakeLLM("A safer answer.")

    result = review(GuardrailService(llm_client=llm), UNCITED_CLAIM, evidence=[], suggest_rewrite=False)

    assert not result["truthfulness_result"].passed
    assert result["suggested_safe_rewrite"] is None
    assert llm.prompts == []


def test_answer_citing_resume_evidence_passes():
    llm = FakeLLM()
    answer = "During the migration I built the API gateway [evidence-1]."

    result = review(GuardrailService(llm_client=llm), answer, evidence=RESUME_EVIDENCE)

    assert result["truthfulness_result"].passed
    assert result["citation_result"].passed
    assert result["citation_result"].cited_evidence_ids == ["evidence-1"]
    assert result["suggested_safe_rewrite"] is None
    assert llm.prompts == []


def test_sensitive_information_is_flagged():
    result = review(
        GuardrailService(llm_client=FakeLLM()),
        "You can reach me at jane@example.com any time.",
        evidence=[],
        suggest_rewrite=False,
    )

    explanations = [claim.explanation for claim in result["truthfulness_result"].claims]
    assert any("sensitive" in explanation for explanation in explanations)


def test_resume_check_is_skipped_when_no_resume_was_provided():
    result = review(
        GuardrailService(llm_client=FakeLLM()), UNCITED_CLAIM, evidence=[], suggest_rewrite=False
    )

    explanations = [claim.explanation for claim in result["truthfulness_result"].claims]
    assert not any("resume" in explanation for explanation in explanations)


def test_citation_lists_in_one_bracket_are_split_into_ids():
    text = "I cut costs [evidence-a]. I tracked quality [evidence-b, evidence-c; evidence-a]."

    assert extract_evidence_ids(text) == ["evidence-a", "evidence-b", "evidence-c"]


RESUME = "Support agent. Worked with customers for 5 years. Managed a team of 4 and built the returns process."
JOB_EVIDENCE = [{"id": "evidence-job", "source_type": "job_description", "quote": "Lead a team."}]


def resume_claims(answer: str) -> list[str]:
    """The sentences flagged as not supported by RESUME, for an answer that cites the job posting."""
    result = review(
        GuardrailService(llm_client=FakeLLM()),
        answer,
        evidence=JOB_EVIDENCE,
        resume_text=RESUME,
        suggest_rewrite=False,
    )
    return [c.claim for c in result["truthfulness_result"].claims if "resume evidence" in c.explanation]


@pytest.mark.parametrize(
    "claim",
    [
        # Shares only everyday words ("with", "team") with the resume.
        "I built rockets for NASA with a team of astronauts [evidence-job].",
        # True except for the number.
        "I managed a team of 40 support agents [evidence-job].",
    ],
)
def test_an_invented_claim_is_flagged_although_it_cites_the_job_posting(claim):
    assert resume_claims(claim) == [claim]


@pytest.mark.parametrize(
    "claim",
    [
        "I built the process for customer returns [evidence-job].",
        "I managed a support team of 4 [evidence-job].",
    ],
)
def test_a_claim_that_matches_the_resume_is_not_flagged(claim):
    assert resume_claims(claim) == []


def test_a_claim_verb_inside_another_word_is_not_a_claim():
    assert has_assertion("I led the team.")
    assert has_assertion("We rebuilt the site.")
    assert not has_assertion("I called and scheduled customers.")


def test_only_evidence_ids_count_as_citations():
    text = "I use [React, Vue] and arr[0] on .NET [evidence-a][evidence-b, evidence-c]."

    assert extract_evidence_ids(text) == ["evidence-a", "evidence-b", "evidence-c"]
    assert strip_citations(text) == "I use [React, Vue] and arr[0] on .NET."


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I built it [evidence-a]. It works.", ["I built it [evidence-a].", "It works."]),
        ("I built it. [evidence-a] It works.", ["I built it. [evidence-a]", "It works."]),
        ("I built it.[evidence-a] It works.", ["I built it.[evidence-a]", "It works."]),
        ("Did it work? [evidence-a][evidence-b]. Yes!", ["Did it work? [evidence-a][evidence-b].", "Yes!"]),
        ("I built it.\n\n[evidence-a] It works.", ["I built it.", "[evidence-a] It works."]),
        ("I used .NET 8.0 and Node.js... It works", ["I used .NET 8.0 and Node.js...", "It works"]),
        ("I built it. [React, Vue] helped.", ["I built it.", "[React, Vue] helped."]),
        ("  ", []),
    ],
)
def test_a_citation_after_the_full_stop_stays_with_its_sentence(text, expected):
    assert split_sentences(text) == expected


def test_a_citation_after_the_full_stop_does_not_cover_the_next_sentence():
    answer = "During the migration I built the API gateway. [evidence-1] I managed 40 astronauts."

    result = review(GuardrailService(llm_client=FakeLLM()), answer, evidence=RESUME_EVIDENCE, suggest_rewrite=False)

    assert result["citation_result"].missing_citation_claims == ["I managed 40 astronauts."]
