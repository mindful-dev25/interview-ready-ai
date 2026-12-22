import pytest

from app.services.page_text import extract_readable_text

JOB = "<p>" + "You will build and maintain cloud APIs. " * 20 + "</p>"


def test_leaves_out_markup_menus_and_popups():
    text = extract_readable_text(f"""
        <html><head><script>console.log('x')</script></head><body>
          <!-- a comment --><header>Site header</header><nav>Menu</nav>
          <div class="top-nav">Top menu</div><div id="cookieBanner">Accept cookies</div>
          <div role="navigation">Side menu</div><div class="modal">Subscribe</div>
          <div><h1>Software Engineer</h1>{JOB}<button>Apply</button></div>
          <div class="main-footer-links">Links</div><footer>Copyright</footer>
        </body></html>
    """)

    assert text.startswith("Software Engineer You will build")
    assert text.endswith("cloud APIs.")


@pytest.mark.parametrize(
    "page",
    [
        f'<body class="has-header nav-open">{JOB}</body>',
        f'<body><div class="page has-cookie-banner">{JOB}</div></body>',
        f'<body><div class="unavailable-dates">{JOB}</div></body>',
        f'<body><div class="modal"><h1>Engineer</h1>{JOB}</div></body>',
        f'<body><div id="touch-nav-wrapper"><main>{JOB}</main></div></body>',
        f"<body><form>{JOB}</form></body>",
    ],
)
def test_keeps_content_whose_wrapper_has_a_menu_like_name(page):
    assert "build and maintain cloud APIs" in extract_readable_text(page)


@pytest.mark.parametrize(
    "header",
    [
        "<header><h1>Staff Engineer</h1></header>",
        '<div class="job-header"><h2>Staff Engineer</h2></div>',
        "<article><header><h2>Staff Engineer</h2></header></article>",
    ],
)
def test_keeps_a_job_title_in_a_header(header):
    assert extract_readable_text(f"<body>{header}{JOB}</body>").startswith("Staff Engineer")


def test_leaves_out_a_short_form_inside_a_page_wide_form():
    page = f"<body><form>{JOB}<form><label>Email</label> Sign in to continue <input></form></form></body>"

    text = extract_readable_text(page)

    assert "cloud APIs" in text
    assert "Sign in" not in text
