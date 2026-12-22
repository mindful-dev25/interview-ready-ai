"""Pull the readable text out of a web page, leaving out menus, footers and pop-ups."""

import re

from bs4 import BeautifulSoup, Comment, Tag

_WHITESPACE = re.compile(r"\s+")
# Never part of the readable text. Form controls are dropped here, not whole forms: see _MIN_FORM_WORDS.
_NOISE_TAGS = [
    "script", "style", "noscript", "template", "iframe", "svg", "nav",
    "button", "input", "select", "textarea",
]  # fmt: skip

_NOISE_ATTRIBUTES = ["class", "id", "role", "aria-label"]
_CAMEL_CASE_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
# Whole words only, so "unavailable" is not taken for "nav". "header" is left out because names like
# "job-header" usually hold the job title; real site headers are caught by their <header> or <nav> tag.
_NOISE_WORDS = re.compile(
    r"(?<![a-z])"
    r"(nav|navbar|navigation|footer|contentinfo|banner|adverts?|advertisement|promos?|cookies?|popup|modal)"
    r"(?![a-z])"
)
# Names such as "has-cookie-banner" describe a wrapper around the banner, not the banner itself.
_STATE_PREFIXES = ("has-", "with-", "no-")
# An element holding one of these is, or wraps, the page's main content, whatever it is called.
_MAIN_CONTENT_TAGS = ["h1", "main", "article"]
# Some sites wrap the whole page in one form. Shorter forms are sign-in, search or newsletter boxes.
_MIN_FORM_WORDS = 100


def extract_readable_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()
    for element in soup.find_all(_NOISE_TAGS):
        element.decompose()
    # Innermost first, so a sign-in box inside a page-wide form is judged on its own.
    for form in reversed(soup.find_all("form")):
        if len(form.get_text(separator=" ").split()) < _MIN_FORM_WORDS:
            form.decompose()

    for element in soup.find_all(_is_noise):
        element.decompose()

    body = soup.body or soup
    return _WHITESPACE.sub(" ", body.get_text(separator=" ", strip=True)).strip()


def _is_noise(element: Tag) -> bool:
    if element.name in ("html", "body", *_MAIN_CONTENT_TAGS) or element.find(_MAIN_CONTENT_TAGS):
        return False
    if element.name in ("header", "footer"):
        # Inside the main content they belong to it, for example a header with the job title.
        return element.find_parent(["main", "article"]) is None
    return any(_has_noise_name(element.get(attribute)) for attribute in _NOISE_ATTRIBUTES)


def _has_noise_name(value: str | list[str] | None) -> bool:
    raw_names = value if isinstance(value, list) else [value or ""]
    names = [_CAMEL_CASE_BOUNDARY.sub("-", name).lower() for name in raw_names]
    return any(_NOISE_WORDS.search(name) for name in names if not name.startswith(_STATE_PREFIXES))
