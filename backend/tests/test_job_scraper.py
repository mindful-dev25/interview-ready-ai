import asyncio
import json

import httpx
import pytest
from fakes import FakeLLM

from app.core.limits import MAX_JOB_TEXT_CHARS
from app.services import job_scraper
from app.services.job_scraper import JobFetchError, JobScraper

JOB_JSON = json.dumps(
    {
        "title": "Software Engineer",
        "company": "Example Corp",
        "location": "Remote",
        "responsibilities": ["Build and maintain APIs."],
        "required_skills": ["Python", "APIs"],
        "preferred_skills": ["RAG", "AI"],
        "keywords": ["software", "engineering", "cloud"],
    }
)

JOB_HTML = (
    "<html><body><h1>Software Engineer</h1>"
    "<p>Join our team building software products used by thousands of customers every day. "
    "You will design, build and maintain APIs, work closely with product managers, "
    "and help shape our engineering practices.</p></body></html>"
)
JOB_TEXT = "Example Corp is hiring a Software Engineer.\n\n" + "You will build and maintain cloud APIs. " * 5
PASTE_HINT = "Paste the job description into the box under the URL and analyze again."


def scraper_with_page(html: str = JOB_HTML) -> JobScraper:
    async def fake_fetch_html(url: str) -> str:
        return html

    scraper = JobScraper(llm_client=FakeLLM())
    scraper._fetch_html = fake_fetch_html
    return scraper


def scraper_with_response(response: httpx.Response) -> JobScraper:
    """A scraper whose every HTTP request gets this response."""
    return JobScraper(llm_client=FakeLLM(), transport=httpx.MockTransport(lambda request: response))


def test_fetch_text_returns_the_readable_text_of_the_page():
    text = asyncio.run(scraper_with_page().fetch_text("http://example.com/careers/software-engineer"))

    assert text.startswith("Software Engineer Join our team")
    assert "<p>" not in text


def test_fetch_text_cuts_a_very_long_page():
    page = JOB_HTML.replace("</body>", "<p>" + "More text. " * MAX_JOB_TEXT_CHARS + "</p></body>")

    text = asyncio.run(scraper_with_page(page).fetch_text("http://example.com/careers/software-engineer"))

    assert text.startswith("Software Engineer Join our team")
    assert len(text) == MAX_JOB_TEXT_CHARS


def test_fetch_text_stops_when_the_site_refuses_automated_access():
    scraper = scraper_with_response(httpx.Response(406))

    with pytest.raises(JobFetchError) as error:
        asyncio.run(scraper.fetch_text("https://jobs.example.com/1"))

    assert str(error.value) == f"The job site refused automated access (HTTP 406). {PASTE_HINT}"


def test_fetch_text_stops_when_the_page_is_missing():
    scraper = scraper_with_response(httpx.Response(404))

    with pytest.raises(JobFetchError) as error:
        asyncio.run(scraper.fetch_text("https://jobs.example.com/missing"))

    assert str(error.value) == f"Failed to fetch job posting: HTTP 404. {PASTE_HINT}"


def test_fetch_text_decodes_the_page_with_its_declared_charset():
    response = httpx.Response(
        200, headers={"Content-Type": "text/html; charset=latin-1"}, content=f"<p>Café {JOB_TEXT}</p>".encode("latin-1")
    )

    assert asyncio.run(scraper_with_response(response).fetch_text("https://jobs.example.com/1")).startswith("Café")


def test_fetch_text_stops_when_the_page_is_too_large(monkeypatch):
    monkeypatch.setattr(job_scraper, "MAX_PAGE_BYTES", 100)

    with pytest.raises(JobFetchError, match="too large to read"):
        asyncio.run(scraper_with_response(httpx.Response(200, text=JOB_HTML)).fetch_text("https://jobs.example.com/1"))


def test_fetch_text_stops_when_the_page_takes_too_long(monkeypatch):
    async def never_answer(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(60)
        raise AssertionError("the fetch should have been cancelled")

    monkeypatch.setattr(job_scraper, "MAX_FETCH_SECONDS", 0.01)
    scraper = JobScraper(llm_client=FakeLLM(), transport=httpx.MockTransport(never_answer))

    with pytest.raises(JobFetchError, match="took too long to load"):
        asyncio.run(scraper.fetch_text("https://jobs.example.com/1"))


@pytest.mark.parametrize("url", ["http://127.0.0.1:8000/api/health", "http://localhost:8000/", "http://[::1]/"])
def test_fetch_text_refuses_internal_addresses(url):
    with pytest.raises(JobFetchError) as error:
        asyncio.run(JobScraper(llm_client=FakeLLM()).fetch_text(url))

    assert str(error.value) == f"The job URL does not lead to a public website. {PASTE_HINT}"


def test_fetch_text_stops_when_the_page_has_too_little_text():
    scraper = scraper_with_page("<html><body><p>Please sign in to continue.</p></body></html>")

    with pytest.raises(JobFetchError, match="too little readable text") as error:
        asyncio.run(scraper.fetch_text("http://example.com/job"))

    assert str(error.value).endswith(PASTE_HINT)


def test_parse_text_returns_normalized_job_description():
    llm = FakeLLM(JOB_JSON)

    result = asyncio.run(JobScraper(llm_client=llm).parse_text(JOB_TEXT, "http://example.com/job"))

    assert result["title"] == "Software Engineer"
    assert result["company"] == "Example Corp"
    assert result["location"] == "Remote"
    assert "Build and maintain APIs." in result["responsibilities"]
    assert result["warning"] is None
    assert "\n" not in result["raw_text"]
    assert "Source: http://example.com/job" in llm.prompts[0]


def test_parse_text_marks_pasted_text_that_has_no_url():
    llm = FakeLLM(JOB_JSON)

    asyncio.run(JobScraper(llm_client=llm).parse_text(JOB_TEXT))

    assert "Source: pasted by the user" in llm.prompts[0]


def test_parse_text_accepts_json_wrapped_in_a_code_fence():
    result = asyncio.run(JobScraper(llm_client=FakeLLM(f"```json\n{JOB_JSON}\n```")).parse_text(JOB_TEXT))

    assert result["title"] == "Software Engineer"


def test_parse_text_falls_back_with_warning_when_llm_reply_is_not_json():
    result = asyncio.run(JobScraper(llm_client=FakeLLM("Sorry, I cannot help with that.")).parse_text(JOB_TEXT))

    assert result["title"] == ""
    assert result["raw_text"].startswith("Example Corp is hiring")
    assert result["warning"]


def test_parse_text_warns_when_the_description_is_too_short():
    llm = FakeLLM(JOB_JSON)

    result = asyncio.run(JobScraper(llm_client=llm).parse_text("Software Engineer, remote"))

    assert result["title"] == ""
    assert "too short" in result["warning"]
    assert llm.prompts == []


def test_long_text_is_truncated_in_the_prompt():
    llm = FakeLLM(JOB_JSON)

    result = asyncio.run(JobScraper(llm_client=llm).parse_text("engineering " * 5000))

    assert len(llm.prompts[0]) < 13_000
    assert len(result["raw_text"]) > 50_000
