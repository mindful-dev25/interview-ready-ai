import asyncio
import json

import pytest
from fakes import FakeLLM

from app.services.default_questions import fallback_questions, wrap_with_standard_questions
from app.services.question_generator import QUESTION_COUNT, QuestionGenerator


def generate(reply: list):
    generator = QuestionGenerator(llm_client=FakeLLM(json.dumps(reply)))
    return asyncio.run(generator.generate_questions(resume_data={}, job_requirements={}, company_research={}))


def test_questions_are_read_from_a_list_of_texts():
    questions = generate([" Why Python? ", "", *(f"Question {n}?" for n in range(10))])

    assert questions[0].question == "Why Python?"
    assert len(questions) == QUESTION_COUNT


def test_too_few_questions_are_refused_so_the_fallback_is_used():
    with pytest.raises(ValueError):
        generate(["Only one?", {"question": "Wrong shape?"}])


def test_standard_questions_go_around_the_others_and_all_are_numbered_in_order():
    questions = wrap_with_standard_questions(fallback_questions())

    assert [question.id for question in questions] == [f"q{n}" for n in range(1, 11)]
    assert questions[0].question == "Tell me about yourself."
    assert questions[-1].question == "What questions do you have for us?"
