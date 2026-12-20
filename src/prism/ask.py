"""Ask questions about a product, answered from the collected reviews.

No summary is needed first, so this is much quicker than making a report:
  1. download transcripts, comments and articles
  2. cut them into short passages
  3. find the passages closest in meaning to the question
  4. let the AI answer from those passages only
"""

import math

from prism import categories, config, fact_check, main, storage
from prism.ai import summarizer
from prism.sources import youtube_search


def collect(product, videos=None):
    """Get the sources for a product (saved ones are reused)."""
    categories.use_category(product)
    print("Getting transcripts and articles")
    reviews = main.search_reviews(product, videos or config.ASK_VIDEOS, False)
    if config.ARTICLE_COUNT:
        reviews += main.search_articles(product, config.ARTICLE_COUNT, False)
    reviews += main.collect_comments(
        [r for r in reviews if r.source_type == "youtube"], product
    )
    prepare(reviews)
    print(f"Ready: {len(reviews)} sources. Ask your question.")
    return reviews


def passages(review):
    return summarizer.split_text(review.text, config.PASSAGE_CHARS)


def vectors(review):
    """The "meaning numbers" of every passage of one source, saved for next time."""
    texts = passages(review)
    saved = storage.load_vectors(review.id)
    if saved and saved["model"] == config.SEARCH_MODEL and len(saved["vectors"]) == len(texts):
        return saved["vectors"]
    found = []
    for start in range(0, len(texts), 8):
        found += summarizer.embed(texts[start:start + 8])
    storage.save_vectors(review.id, {"model": config.SEARCH_MODEL, "vectors": found})
    return found


def prepare(reviews):
    for number, review in enumerate(reviews, start=1):
        print(f"  Indexing source {number} of {len(reviews)}...", flush=True)
        vectors(review)


def similarity(a, b):
    size = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / size if size else 0


def find_passages(question, reviews):
    """Return [(review, text)], the passages most likely to hold the answer."""
    target = summarizer.embed([question])[0]
    scored = []
    for review in reviews:
        for text, vector in zip(passages(review), vectors(review)):
            scored.append((similarity(target, vector), review, text))
    scored.sort(key=lambda item: item[0], reverse=True)

    chosen, per_source = [], {}
    for _, review, text in scored:
        # A few from each source, so one long video cannot fill the list
        if per_source.get(review.id, 0) < 2:
            per_source[review.id] = per_source.get(review.id, 0) + 1
            chosen.append((review, text))
        if len(chosen) == config.ASK_PASSAGES:
            break
    return chosen


def answer_from(product, question, chosen):
    """Return (answer, [links]), or None if the passages do not say."""
    if not chosen:
        return None
    reply = summarizer.answer(product, question, [
        f"({'viewer comments' if r.source_type == 'youtube_comments' else 'review'}) {text}"
        for r, text in chosen
    ])
    text = str(reply.get("answer", "")).strip()
    used = [n for n in reply.get("used", []) if 1 <= n <= len(chosen)]
    if not reply.get("found") or not text or not used:
        return None

    source = fact_check.normalise(
        " ".join([product, question] + [passage for _, passage in chosen])
    )
    if not fact_check.numbers_are_real(fact_check.normalise(text), source):
        text += " (Please check the numbers in this answer against the sources.)"
    links = list(dict.fromkeys(chosen[n - 1][0].url for n in used))
    return text, links


def more_videos(product, question, reviews):
    """Search YouTube for the question itself and add up to two new videos."""
    try:
        videos = youtube_search.find_videos(product, [question, f"{question} hindi"])
    except youtube_search.SearchError as error:
        print(f"  Search failed: {error}")
        return []
    known = {review.id for review in reviews}
    links = [f"https://www.youtube.com/watch?v={v['id']}" for v in videos if v["id"] not in known]
    new = main.collect_reviews(links, config.ASK_EXTRA_VIDEOS)
    new += main.collect_comments(new, product)
    prepare(new)
    return new


NOT_FOUND = "I could not find this in the reviews I collected."


def ask(product, question, reviews):
    """Answer one question from the sources already collected."""
    print("Looking for the answer...")
    return answer_from(product, question, find_passages(question, reviews)) or (NOT_FOUND, [])


def search_more(product, question, reviews):
    """Look for videos about the question itself, then try to answer again.
    The new sources are added to `reviews`."""
    print("Searching for more videos...")
    new = more_videos(product, question, reviews)
    reviews += new
    result = None
    if new:
        print("Looking for the answer...")
        result = answer_from(product, question, find_passages(question, new))
    return result or (NOT_FOUND, [])
