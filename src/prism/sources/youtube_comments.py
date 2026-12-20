"""YouTube comments, using the free youtube-comment-downloader library.

No API key needed. It is unofficial, so it can stop working if YouTube changes
its pages. Author names are not saved.
"""

import re
from itertools import islice

from prism import config
from prism.models import Review


class CommentsError(Exception):
    """Comments could not be downloaded."""


def is_relevant(text, product):
    """Is this comment about the product, and not just "great video"?

    It must mention a product word (see config.COMMENT_KEYWORDS) or the name
    of the product. Some useful comments may be missed; add words if so.
    """
    lower = text.lower()
    # English words must match from their start, so "ram" does not match "program"
    words = set(re.findall(r"[a-z0-9]+", lower))
    # The headings for this kind of product are useful words too
    topic_words = [w for topic in config.TOPICS for w in topic.split()
                   if w not in ("and", "other")]
    for keyword in config.COMMENT_KEYWORDS + topic_words:
        if keyword.isascii():
            if any(word == keyword or (len(keyword) > 3 and word.startswith(keyword))
                   for word in words):
                return True
        elif keyword in lower:  # Hindi
            return True
    return product.lower() in lower


def clean_comments(comments, product):
    """Keep relevant comments. Drop short ones, links (usually spam) and repeats."""
    seen = set()
    for comment in comments:
        text = " ".join(comment.split())  # remove line breaks and extra spaces
        lower = text.lower()
        if len(text.split()) < config.MIN_COMMENT_WORDS or lower in seen:
            continue
        if "http" in lower or "www." in lower or not is_relevant(text, product):
            continue
        seen.add(lower)
        yield text[: config.MAX_COMMENT_CHARS]


def download(video_id):
    """Yield the text of the comments, most popular first."""
    # Imported here, so the rest of the app still works without the library
    from youtube_comment_downloader import SORT_BY_POPULAR, YoutubeCommentDownloader

    url = f"https://www.youtube.com/watch?v={video_id}"
    for comment in YoutubeCommentDownloader().get_comments_from_url(url, sort_by=SORT_BY_POPULAR):
        yield comment["text"]


def fetch_comments(video_id, product):
    """Return the relevant comments of a video as a Review, or None."""
    try:
        # Look at a limited number, and stop when we have enough good ones
        raw = islice(download(video_id), config.COMMENTS_TO_CHECK)
        comments = list(islice(clean_comments(raw, product), config.MAX_COMMENTS))
    except ImportError:
        raise CommentsError("library missing, run: .venv/bin/python -m pip install -r requirements.txt")
    except Exception as error:  # the library can fail in many ways
        raise CommentsError(str(error))

    if not comments:
        return None
    return Review(
        id=f"{video_id}_comments",
        source_type="youtube_comments",
        url=f"https://www.youtube.com/watch?v={video_id}",
        language="mixed",
        text="\n".join(comments),
    )
