import json

import httpx
import pytest

from learnontheroad_studio.crawler import (
    MAX_SOURCE,
    CourseIdentity,
    LearnCrawler,
    UnitSource,
    clean_html,
    page_identity,
    prioritize_units,
    split_source,
)
from learnontheroad_studio.language import detect_language

BASE = "https://learn.microsoft.com"
CERT = BASE + "/de-de/credentials/certifications/test/"
MODULE = BASE + "/de-de/training/modules/test/"
UNIT = MODULE + "1-introduction/"


@pytest.mark.parametrize("input_url", [CERT, BASE + "/credentials/certifications/test/"])
def test_catalog_discovers_units_and_removes_hidden_content(input_url: str) -> None:
    catalog = {
        "certifications": [{"uid": "cert", "url": CERT, "study_guide": [{"uid": "path"}]}],
        "learningPaths": [{"uid": "path", "modules": ["module"]}],
        "modules": [{"uid": "module", "url": MODULE, "units": ["unit"]}],
        "levels": [{"id": "beginner"}],
    }
    pages = {
        "/robots.txt": "User-agent: *\n",
        "/api/catalog": json.dumps(catalog),
        "/de-de/credentials/certifications/test/": "<h1>Test</h1>",
        "/de-de/training/modules/test/": f'<a href="{UNIT}">Unit</a>',
        "/de-de/training/modules/test/1-introduction/": (
            "<main><h1>Unit</h1><p>Real content</p><script>attack</script><p hidden>secret</p></main>"
        ),
    }
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=pages[r.url.path]))) as client:
        result = LearnCrawler(client, interval=0).crawl(input_url)
    assert len(result.units) == 1
    assert result.units[0].text == "Unit Real content"


@pytest.mark.parametrize("input_url", [UNIT, UNIT.rstrip("/"), UNIT + "?source=test#content"])
def test_single_unit_never_expands_to_module_or_certification(input_url: str) -> None:
    requested: list[str] = []
    pages = {
        "/robots.txt": "User-agent: *\n",
        httpx.URL(UNIT).path: (
            f"<main><h1>Introduction</h1><p>Only this lesson.</p><script>attack</script></main>"
            f'<nav><a href="{MODULE}">Module</a><a href="{MODULE}2-next/">Next</a>'
            f'<a href="{CERT}">Certification</a></nav>'
        ),
    }

    def respond(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        return httpx.Response(200, text=pages[request.url.path])

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        result = LearnCrawler(client, interval=0).crawl(input_url)
    assert result.url == UNIT
    assert result.title == "Introduction"
    assert result.skills == ""
    assert result.units == [UnitSource(UNIT, "Introduction", "Introduction Only this lesson.")]
    assert requested == ["/robots.txt", httpx.URL(UNIT).path]


def test_module_crawls_only_its_direct_units_in_order() -> None:
    next_unit = MODULE + "2-next/"
    pages = {
        "/robots.txt": "User-agent: *\n",
        httpx.URL(MODULE).path: (
            f'<h1>Module</h1><a href="{UNIT}">First</a><a href="{next_unit}">Second</a>'
            f'<a href="{UNIT}#content">Duplicate</a><a href="{CERT}">Certification</a>'
            f'<a href="{BASE}/de-de/training/modules/other/1/">Other module</a>'
            f'<a href="{next_unit}nested/">Not a unit</a>'
        ),
        httpx.URL(UNIT).path: "<main><h1>First</h1><p>One</p></main>",
        httpx.URL(next_unit).path: "<main><h1>Second</h1><p>Two</p></main>",
    }
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=pages[r.url.path]))) as client:
        result = LearnCrawler(client, interval=0).crawl(MODULE)
    assert result.title == "Module"
    assert [unit.url for unit in result.units] == [UNIT, next_unit]


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("https://evil.example/de-de/training/modules/test/1/", "not allowed"),
        (MODULE + "1-introduction/nested/", "Invalid Learn module or unit URL"),
        (MODULE, "No Learn units found in module"),
        (UNIT, "Empty Learn unit"),
    ],
)
def test_invalid_or_empty_training_source_fails_without_certification_fallback(url: str, message: str) -> None:
    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\n")
        assert str(request.url) == url
        return httpx.Response(200, text=f'<nav><a href="{CERT}">Certification</a></nav>')

    with (
        httpx.Client(transport=httpx.MockTransport(respond)) as client,
        pytest.raises(ValueError, match=message),
    ):
        LearnCrawler(client, interval=0).crawl(url)


def test_redirect_rechecked_before_fetch() -> None:
    requested: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *")
        return httpx.Response(302, headers={"location": "https://evil.example/"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client, pytest.raises(ValueError, match="Blocked"):
        LearnCrawler(client, interval=0).fetch(CERT)
    assert not any("evil" in url for url in requested)


def test_robots_blocks_page() -> None:
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, text="User-agent: *\nDisallow: /de-de/"))
        ) as client,
        pytest.raises(ValueError, match="robots"),
    ):
        LearnCrawler(client, interval=0).fetch(CERT)


@pytest.mark.parametrize(("url", "language"), [(CERT, "de"), (BASE + "/en-us/x", "en"), (BASE + "/training/x", None)])
def test_language_detection(url: str, language: str | None) -> None:
    assert detect_language(url) == language


def test_cleans_markup_and_navigation() -> None:
    assert clean_html("<nav>skip</nav><main><p>Keep</p><style>skip</style></main>") == "Keep"


def test_weighted_domains_order_modules_but_preserve_unit_dependencies() -> None:
    units = [
        UnitSource(BASE + "/de-de/training/modules/agents/1/", "Agents", "Business agents"),
        UnitSource(BASE + "/de-de/training/modules/prompts/1/", "Prompt introduction", "Prompt engineering"),
        UnitSource(BASE + "/de-de/training/modules/prompts/2/", "Prompt detail", "Effective prompts"),
    ]
    result = prioritize_units(units, [("Agents", 20), ("Prompt engineering", 30)])
    assert [unit.url for unit in result] == [units[1].url, units[2].url, units[0].url]
    assert result[0].skill_weight == 30
    assert result[0].skill_domain == "Prompt engineering"


def _long_unit() -> str:
    sections = "".join(
        f"<h2>Section {s}</h2>" + "".join(f"<p>Paragraph {s}.{p} " + "word " * 50 + "end.</p>" for p in range(6))
        for s in range(5)
    )
    return f"<main><h1>Long unit</h1>{sections}<ul><li>Item " + "x " * 9000 + "</li></ul></main>"


def test_split_source_is_lossless_bounded_and_starts_parts_at_headings() -> None:
    html = _long_unit()
    parts = split_source(html, limit=4000)
    assert len(parts) > 1
    assert all(len(part) <= 4000 for part in parts)
    assert " ".join(parts).split() == clean_html(html).split()
    assert parts[1].startswith("Section")


def test_oversized_unit_becomes_ordered_parts_with_titles() -> None:
    html = _long_unit()
    assert len(clean_html(html)) > MAX_SOURCE
    pages = {"/robots.txt": "User-agent: *\n", httpx.URL(UNIT).path: html}
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=pages[r.url.path]))) as client:
        result = LearnCrawler(client, interval=0).crawl(UNIT)
    count = len(result.units)
    assert count > 1
    assert [(unit.url, unit.part, unit.parts) for unit in result.units] == [
        (UNIT, i, count) for i in range(1, count + 1)
    ]
    assert result.units[0].title == f"Long unit (Teil 1/{count})"
    assert all(len(unit.text) <= MAX_SOURCE for unit in result.units)
    assert " ".join(unit.text for unit in result.units).split() == clean_html(html).split()


GH200 = (
    '<html><head><meta name="short_title" content="GitHub Actions"><title>Zertifizierung</title></head>'
    "<body><h1>GitHub Certified: GitHub Actions</h1>"
    '<a href="https://x/?examUid=exam.GH-200&amp;a=1">Schedule</a>'
    '<a href="https://x/?examUid=exam.gh-200">Again</a></body></html>'
)


def test_page_identity_reads_official_title_and_single_exam_code() -> None:
    assert page_identity(GH200, certification=True) == CourseIdentity("GH-200", "GitHub Actions")
    assert page_identity(GH200, certification=False) == CourseIdentity(None, "GitHub Actions")


def test_page_identity_stays_neutral_for_multiple_exams_and_falls_back_to_heading() -> None:
    html = "<h1>  Two   Exams </h1>examUid=exam.AZ-104 examUid=exam.AZ-305"
    assert page_identity(html, certification=True) == CourseIdentity(None, "Two Exams")
