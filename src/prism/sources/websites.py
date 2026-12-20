"""Find and read review articles on websites.

Uses two free libraries: ddgs (web search) and trafilatura (gets the article
text out of a page). Sites that do not allow programs are skipped.
"""

import hashlib
import time
import urllib.robotparser
from itertools import zip_longest
from urllib.parse import urlparse

from prism import config
from prism.models import Review
from prism.sources.youtube_search import title_matches


SEARCH_TRIES = 3


class WebsiteError(Exception):
    """A search or a page did not work."""


def site_of(url):
    return (urlparse(url).hostname or "").removeprefix("www.")


def is_useful(result, product):
    """Should we try this search result?"""
    url, title = result.get("href", ""), result.get("title", "")
    site = site_of(url)
    return (
        url.startswith("http")
        and not any(site == s or site.endswith("." + s) for s in config.SKIP_SITES)
        and title_matches(title, product)
        and not any(word in title.lower() for word in config.SKIP_TITLES)
    )


def find_articles(product):
    """Return links to possible review articles, one per website."""
    try:
        from ddgs import DDGS
    except ImportError:
        raise WebsiteError("library missing, run: .venv/bin/python -m pip install -r requirements.txt")

    results, problems = [], []
    for attempt in range(SEARCH_TRIES):
        if attempt:
            time.sleep(10)  # search engines often refuse quick repeated searches
        lists = []
        for search_words in config.ARTICLE_SEARCH_WORDS:
            for engine in config.SEARCH_ENGINES:  # one may fail while another works
                try:
                    found = DDGS(timeout=10).text(
                        f"{product} {search_words}", backend=engine,
                        max_results=config.SEARCH_RESULTS,
                    )
                except Exception as error:  # the library can fail in many ways
                    problems.append(f"{engine}: {error}")
                    continue
                # Some engines give their own redirect links, which we cannot open
                found = [r for r in found if r.get("href", "").startswith("http")]
                if found:
                    lists.append(found)
                    break
        # Take one from each search in turn, so experts and owners are both read
        results = [r for group in zip_longest(*lists) for r in group if r]
        if results:
            break
    if not results:
        raise WebsiteError("; ".join(problems) or "no usable results")

    links, sites = [], set()
    for result in results:
        if is_useful(result, product) and site_of(result["href"]) not in sites:
            sites.add(site_of(result["href"]))
            links.append(result["href"])
    return links


def allowed(url):
    """Does the site's robots.txt let programs read this page?"""
    parts = urlparse(url)
    robots = urllib.robotparser.RobotFileParser(f"{parts.scheme}://{parts.netloc}/robots.txt")
    try:
        robots.read()
    except (OSError, ValueError):
        return True  # no readable rules
    return robots.can_fetch("*", url)


def download(url):
    """Return the article text of a page, without menus, adverts or comments."""
    import trafilatura

    page = trafilatura.fetch_url(url)
    return trafilatura.extract(page, include_comments=False) if page else None


def article_id(url):
    return "web_" + hashlib.sha1(url.encode()).hexdigest()[:12]


def fetch_article(url):
    """Return the article as a Review. Raises WebsiteError if it cannot."""
    if not allowed(url):
        raise WebsiteError("the site does not allow programs to read it")
    try:
        text = download(url)
    except Exception as error:
        raise WebsiteError(str(error))
    if not text or len(text) < config.MIN_ARTICLE_CHARS:
        raise WebsiteError("could not get enough article text")

    hindi_letters = sum("\u0900" <= c <= "\u097f" for c in text)
    return Review(
        id=article_id(url),
        source_type="website",
        url=url,
        language="hi" if hindi_letters > len(text) / 4 else "en",
        text=text[: config.MAX_ARTICLE_CHARS],
    )
