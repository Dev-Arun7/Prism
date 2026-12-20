"""Find review videos for a product, using the free yt-dlp library (no API key)."""

import re
from itertools import zip_longest

from prism import config


class SearchError(Exception):
    """The search did not work."""


def title_matches(title, product):
    """Is the video really about this product?

    The brand (first word) may be left out, so "Tiago review" matches
    "Tata Tiago". Other models are rejected, so "iPhone 18 Pro Max" does not
    match "iPhone 18 Pro".
    """
    words = re.findall(r"[a-z0-9]+", product.lower())
    if not words:
        return False
    brand, model = (words[0], words[1:]) if len(words) > 1 else ("", words)
    pattern = r"(?<![a-z0-9])" + r"[\W_]*".join(model) + r"(?![a-z0-9])"
    if brand:
        pattern = rf"(?:{brand}[\W_]*)?" + pattern
    other_models = [w for w in config.MODEL_VARIANTS if w not in words]
    if other_models:
        pattern += rf"(?![\W_]*(?:{'|'.join(other_models)})(?![a-z]))"
    return re.search(pattern, title.lower()) is not None


def is_useful(video, product):
    title = (video.get("title") or "").lower()
    seconds = video.get("duration") or 0
    return (
        config.MIN_VIDEO_MINUTES * 60 <= seconds <= config.MAX_VIDEO_MINUTES * 60
        and title_matches(title, product)
        and not any(word in title for word in config.SKIP_TITLES)
    )


def search(query):
    """Return raw search results from YouTube."""
    from yt_dlp import YoutubeDL

    options = {"quiet": True, "no_warnings": True, "extract_flat": True}
    with YoutubeDL(options) as downloader:
        found = downloader.extract_info(f"ytsearch{config.SEARCH_RESULTS}:{query}", download=False)
    return found.get("entries") or []


def find_videos(product, search_words=None):
    """Return possible review videos, best first, English and Hindi mixed."""
    try:
        results = [search(f"{product} {words}") for words in search_words or config.SEARCH_WORDS]
    except ImportError:
        raise SearchError("library missing, run: .venv/bin/python -m pip install -r requirements.txt")
    except Exception as error:  # the library can fail in many ways
        raise SearchError(str(error))

    videos, ids, channels = [], set(), set()
    later = []  # second videos from a channel, used only if we run short
    # Take one result from each search in turn
    for group in zip_longest(*results):
        for video in group:
            if not video or video.get("id") in ids or not is_useful(video, product):
                continue
            ids.add(video["id"])
            channel = video.get("channel") or video["id"]
            (later if channel in channels else videos).append(video)
            channels.add(channel)
    return videos + later
