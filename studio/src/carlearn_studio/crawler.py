"""Bounded Microsoft Learn crawler, with catalog discovery and HTML fallback."""

import logging
import re
import time
from dataclasses import dataclass, replace
from typing import Protocol
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup, Tag
from pydantic import BaseModel, ConfigDict, Field

from carlearn_studio import __version__
from carlearn_studio.allowlist import is_allowed_url

LOG = logging.getLogger(__name__)
ORIGIN = "https://learn.microsoft.com"
MAX_SOURCE = 18000
PART_LIMIT = 12000
_BLOCK = re.compile(r"^(h[1-6]|p|li|pre|blockquote|dt|dd|tr|figcaption)$")
_BREAK, _HEADING = "\x00", "\x01"


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/") + "/", "", ""))


def _content_root(html: str) -> Tag:
    soup = BeautifulSoup(html, "html.parser")
    for element in soup.select("script,style,nav,header,footer,[hidden],[aria-hidden=true],.display-none"):
        element.decompose()
    root = soup.select_one("main,article,#main,.content") or soup
    return root


def clean_html(html: str) -> str:
    return _content_root(html).get_text(" ", strip=True)


def source_blocks(html: str) -> list[tuple[bool, str]]:
    """Visible text as (is_heading, text) blocks in document order, with the same words as clean_html."""
    root = _content_root(html)
    for element in root.find_all(_BLOCK):
        element.insert_before(_HEADING if element.name[0] == "h" else _BREAK)
        element.insert_after(_BREAK)
    blocks: list[tuple[bool, str]] = []
    heading = False
    for chunk in re.split(f"([{_BREAK}{_HEADING}])", root.get_text(" ", strip=True)):
        if chunk in (_BREAK, _HEADING):
            heading = chunk == _HEADING
            continue
        text = " ".join(chunk.split())
        if text:
            blocks.append((heading, text))
            heading = False
    return blocks


def _pieces(text: str, limit: int) -> list[str]:
    if len(text) <= limit:
        return [text]
    result: list[str] = []
    for sentence in re.split(r"(?<=[.!?:;])\s+", text):
        while len(sentence) > limit:
            cut = sentence.rfind(" ", 0, limit + 1)
            cut = cut if cut > 0 else limit
            result.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if sentence:
            result.append(sentence)
    return result


def split_source(html: str, limit: int = PART_LIMIT) -> list[str]:
    """Split a long unit losslessly at headings, then paragraphs, then sentences; every part is <= limit."""
    sections: list[list[str]] = []
    for heading, text in source_blocks(html):
        if heading or not sections:
            sections.append([])
        sections[-1].append(text)
    units: list[str] = []
    for section in sections:
        joined = " ".join(section)
        if len(joined) <= limit:
            units.append(joined)
        else:
            units.extend(piece for block in section for piece in _pieces(block, limit))
    parts: list[str] = []
    for unit in units:
        if parts and len(parts[-1]) + 1 + len(unit) <= limit:
            parts[-1] += " " + unit
        else:
            parts.append(unit)
    if " ".join(parts).split() != clean_html(html).split():
        raise ValueError("Learn unit could not be split without losing content")
    return parts


class CatalogItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    uid: str
    title: str = ""
    url: str = ""
    modules: list[str] = Field(default_factory=list)
    units: list[str] = Field(default_factory=list)
    study_guide: list[dict[str, str]] = Field(default_factory=list)


class LearnCatalog(BaseModel):
    model_config = ConfigDict(extra="ignore")
    certifications: list[CatalogItem] = Field(default_factory=list)
    courses: list[CatalogItem] = Field(default_factory=list)
    learningPaths: list[CatalogItem] = Field(default_factory=list)  # noqa: N815
    modules: list[CatalogItem] = Field(default_factory=list)


@dataclass(frozen=True)
class UnitSource:
    url: str
    title: str
    text: str
    skill_weight: float = 0
    skill_domain: str = ""
    part: int = 1
    parts: int = 1


@dataclass(frozen=True)
class CourseSource:
    url: str
    title: str
    skills: str
    units: list[UnitSource]


class SourceAdapter(Protocol):
    def crawl(self, url: str) -> CourseSource: ...


def prioritize_units(units: list[UnitSource], domains: list[tuple[str, float]]) -> list[UnitSource]:
    """Keep unit dependencies within modules; order modules by matched exam weight."""
    ignored = {"micro", "copil", "verwa", "under", "using", "grund", "manag"}

    def keywords(text: str) -> set[str]:
        return {word[:5] for word in re.findall(r"[^\W\d_]{5,}", text.casefold())} - ignored

    grouped: dict[str, list[UnitSource]] = {}
    for unit in units:
        module = unit.url.rstrip("/").rsplit("/", 1)[0]
        grouped.setdefault(module, []).append(unit)
    ranked: list[tuple[float, list[UnitSource]]] = []
    for module_units in grouped.values():
        titles = keywords(" ".join(unit.title for unit in module_units))
        content = keywords(" ".join(unit.title + " " + unit.text for unit in module_units))
        matches = [
            (
                (3 * len(titles & keywords(title)) + len(content & keywords(title))) / max(1, len(keywords(title))),
                title,
                weight,
            )
            for title, weight in domains
        ]
        match = max(matches, key=lambda item: item[0], default=(0, "", 0))
        title, weight = (match[1], match[2]) if match[0] > 0 else ("", 0)
        ranked.append((weight, [replace(unit, skill_weight=weight, skill_domain=title) for unit in module_units]))
    return [unit for _, module in sorted(ranked, key=lambda item: -item[0]) for unit in module]


class LearnCrawler:
    def __init__(
        self, client: httpx.Client, *, language: str = "de", interval: float = 1.0, max_pages: int = 500
    ) -> None:
        self.client = client
        self.interval = max(interval, 0.0)
        self.max_pages = max_pages
        self.pages = 0
        self.last_request = 0.0
        self.robots: RobotFileParser | None = None
        self.cache: dict[str, str] = {}
        self.locale = "de-de" if language == "de" else "en-us"

    def _request(self, url: str, *, max_bytes: int = 48_000_000) -> str:
        for _ in range(6):
            if not is_allowed_url(url):
                raise ValueError(f"Blocked Learn URL or redirect: {url}")
            wait = self.interval - (time.monotonic() - self.last_request)
            if wait > 0:
                time.sleep(wait)
            self.last_request = time.monotonic()
            with self.client.stream(
                "GET", url, follow_redirects=False, headers={"User-Agent": f"CarLearnStudio/{__version__}"}
            ) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    if self.robots is not None and not self.robots.can_fetch("CarLearnStudio", url):
                        raise ValueError(f"robots.txt blocks redirect: {url}")
                    continue
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > max_bytes:
                        raise ValueError("Learn response exceeds size limit")
                return data.decode("utf-8")
        raise ValueError("Too many Learn redirects")

    def fetch(self, url: str) -> str:
        if not is_allowed_url(url):
            raise ValueError(f"URL not allowed: {url}")
        if self.robots is None:
            robots = RobotFileParser()
            robots.parse(self._request(ORIGIN + "/robots.txt", max_bytes=100_000).splitlines())
            self.robots = robots
            self.interval = max(self.interval, float(robots.crawl_delay("CarLearnStudio") or 0))
        if not self.robots.can_fetch("CarLearnStudio", url):
            raise ValueError(f"robots.txt blocks URL: {url}")
        if url not in self.cache:
            self.pages += 1
            if self.pages > self.max_pages:
                raise ValueError("Course exceeds crawler page limit")
            self.cache[url] = self._request(url)
        return self.cache[url]

    def catalog(self) -> dict[str, CatalogItem]:
        try:
            raw = self.fetch(ORIGIN + "/api/catalog?locale=" + self.locale)
            groups = LearnCatalog.model_validate_json(raw)
        except (httpx.HTTPError, ValueError) as error:
            LOG.warning("Learn Catalog unavailable; using HTML fallback: %s", error)
            return {}
        return {
            item.uid: item
            for items in (groups.certifications, groups.courses, groups.learningPaths, groups.modules)
            for item in items
        }

    def crawl(self, url: str) -> CourseSource:
        url = canonical_url(url)
        parts = urlsplit(url)
        path = re.sub(r"^/[a-z]{2,3}-[a-z]{2}/", f"/{self.locale}/", parts.path, flags=re.IGNORECASE)
        if path == parts.path and not re.match(r"^/[a-z]{2,3}-[a-z]{2}/", parts.path, re.IGNORECASE):
            path = "/" + self.locale + parts.path
        url = urlunsplit((parts.scheme, parts.netloc, path, "", ""))
        training = re.fullmatch(r"/[a-z]{2,3}-[a-z]{2}/training/modules/[^/]+/(?:([^/]+)/)?", path)
        if "/training/modules/" in path and training is None:
            raise ValueError("Invalid Learn module or unit URL")
        html = self.fetch(url)
        soup = BeautifulSoup(html, "html.parser")
        title = (soup.h1 or soup.title or soup).get_text(" ", strip=True)
        if training is not None:
            training_unit_urls = (
                [url]
                if training[1] is not None
                else [
                    link
                    for link in self._links(html, url, path)
                    if re.fullmatch(re.escape(path) + r"[^/]+/", urlsplit(link).path)
                ]
            )
            if not training_unit_urls:
                raise ValueError("No Learn units found in module")
            return CourseSource(
                url, title, "", [part for unit_url in training_unit_urls for part in self._unit(unit_url)]
            )
        catalog = self.catalog()
        seeds = [item.uid for item in catalog.values() if item.url and canonical_url(item.url) == url]
        seeds.extend(str(tag["data-learn-uid"]) for tag in soup.select("[data-learn-uid]"))
        queue = list(dict.fromkeys(seeds))
        module_urls: list[str] = []
        seen: set[str] = set()
        while queue:
            uid = queue.pop(0)
            if uid in seen:
                continue
            seen.add(uid)
            item = catalog.get(uid)
            if item is None:
                LOG.warning("Catalog relationship missing: %s", uid)
                continue
            queue.extend(x["uid"] for x in item.study_guide if "uid" in x)
            queue.extend(item.modules)
            if item.units and item.url:
                module_urls.append(canonical_url(item.url))
        if not module_urls:
            queue_urls = self._links(html, url, "/training/")
            seen_urls: set[str] = set()
            while queue_urls:
                link = queue_urls.pop(0)
                if link in seen_urls:
                    continue
                seen_urls.add(link)
                if "/training/modules/" in link:
                    module_urls.append(link)
                else:
                    queue_urls.extend(self._links(self.fetch(link), link, "/training/"))
        unit_urls: list[str] = []
        for module_url in dict.fromkeys(module_urls):
            module_html = self.fetch(module_url)
            links = self._links(module_html, module_url, urlsplit(module_url).path.rstrip("/") + "/")
            unit_urls.extend(link for link in links if link != module_url)
        units = [part for unit_url in dict.fromkeys(unit_urls) for part in self._unit(unit_url)]
        if not units:
            raise ValueError("No Learn units found; certification page cannot be treated as a complete course")
        skills = ""
        domains: list[tuple[str, float]] = []
        exam = re.search(r"course\.([a-z]+-\d+)t", " ".join(seeds), re.IGNORECASE)
        guide_links = self._links(html, url, "/credentials/certifications/resources/study-guides/")
        if exam:
            guide_links.append(
                ORIGIN + f"/{self.locale}/credentials/certifications/resources/study-guides/" + exam[1].lower()
            )
        for guide in dict.fromkeys(guide_links):
            guide_html = self.fetch(guide)
            skills += clean_html(guide_html) + "\n"
            for heading in BeautifulSoup(guide_html, "html.parser").select("h2,h3"):
                match = re.search(
                    r"^(.*?)\((\d{1,2})\s*[-\u2013\u2014]\s*(\d{1,2})\s*%\)", heading.get_text(" ", strip=True)
                )
                if match:
                    domains.append((match[1].strip(), (int(match[2]) + int(match[3])) / 2))
        if len(skills) > MAX_SOURCE:
            raise ValueError("Skills measured exceed source limit")
        return CourseSource(url, title, skills, prioritize_units(units, domains))

    def _unit(self, url: str) -> list[UnitSource]:
        html = self.fetch(url)
        soup = BeautifulSoup(html, "html.parser")
        title = (soup.h1 or soup.title or soup).get_text(strip=True)
        text = clean_html(html)
        if not text:
            raise ValueError(f"Empty Learn unit: {url}")
        if len(text) <= MAX_SOURCE:
            return [UnitSource(url, title, text)]
        parts = split_source(html)
        label = "Teil" if self.locale.startswith("de") else "Part"
        LOG.info("Learn unit split into %d parts (%d characters): %s", len(parts), len(text), url)
        return [
            UnitSource(url, f"{title} ({label} {index}/{len(parts)})", part, part=index, parts=len(parts))
            for index, part in enumerate(parts, start=1)
        ]

    @staticmethod
    def _links(html: str, base: str, path: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        links = [urljoin(base, str(a["href"])) for a in soup.select("a[href]")]
        return list(dict.fromkeys(canonical_url(link) for link in links if is_allowed_url(link) and path in link))
