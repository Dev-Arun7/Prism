"""Combine the results of all reviews into one report."""

import re

from prism import config, fact_check
from prism.ai import summarizer
from prism.grouping import group_points, words

# Each side shows one or more kinds of points. The AI often lists the same thing
# as both a dislike and a problem, so those two are shown together
SECTIONS = {"good": ["pros"], "bad": ["cons", "issues"]}


def combine(analyses, categories, topic):
    """Return [(point, [video numbers])], most mentioned first.

    A video is counted once per point, even if it repeats itself.
    """
    points, videos, places = [], [], []
    for video_number, analysis in enumerate(analyses, start=1):
        same_topic = [
            p["text"]
            for category in categories
            for p in analysis[category]
            if p["topic"] == topic
        ]
        for place, point in enumerate(same_topic):
            points.append(point)
            videos.append(video_number)
            places.append(place)  # position in that video's list

    combined = []
    for group in group_points(points):
        mentioned_by = sorted({videos[i] for i in group})
        combined.append((points[group[0]], mentioned_by, places[group[0]]))

    # Most videos first. Ties take turns between videos, so one long video
    # cannot fill the whole list
    combined.sort(key=lambda item: (-len(item[1]), item[2]))
    return [(point, mentioned_by) for point, mentioned_by, _ in combined]


def videos_about(analyses, topic):
    """Return the numbers of the videos that say something about a topic."""
    return [
        number
        for number, analysis in enumerate(analyses, start=1)
        if any(combine([analysis], categories, topic) for categories in SECTIONS.values())
    ]


def find_alternatives(analyses, product):
    """Return [(name, [source numbers])] for the other products mentioned."""

    def simple(name):  # "Apple iPhone 17 Pro" and "iphone-17 pro" are the same
        name = name.lower()
        for brand in ("apple ", "samsung ", "google ", "tata ", "maruti "):
            name = name.removeprefix(brand)
        name = re.sub(r"(\w) \1$", r"\1", name)  # a doubled letter, as in "WagonR R"
        return "".join(c for c in name if c.isalnum())

    found = {}  # simple name -> (name to show, set of source numbers)
    for number, analysis in enumerate(analyses, start=1):
        for names in analysis["alternatives"]:
            for name in names.replace(",", "/").split("/"):
                key = simple(name)
                # Very long "names" are descriptions, not products
                if key and key != simple(product) and len(name.split()) <= 5:
                    found.setdefault(key, (name.strip(), set()))[1].add(number)

    items = [(name, sorted(numbers)) for name, numbers in found.values()]
    return sorted(items, key=lambda item: -len(item[1]))


def sources_for(bullet, notes):
    """Which sources said this? `notes` is [(point, [source numbers])].

    A bullet the AI wrote must share enough words with a real point, otherwise
    it returns nothing and the bullet is thrown away.
    """
    found, said = set(), words(bullet)
    for point, numbers in notes:
        shared = said & words(point)
        smaller = min(len(said), len(words(point)))
        if smaller and len(shared) / smaller >= 0.5:
            found.update(numbers)
    return sorted(found)


def merge_repeats(bullets):
    """Join bullets that mostly use the same words, keeping all their sources."""
    merged = []
    for text, numbers in bullets:
        for index, (other, other_numbers) in enumerate(merged):
            smaller = min(len(words(text)), len(words(other)))
            if smaller and len(words(text) & words(other)) / smaller >= 0.6:
                merged[index] = (other, sorted(set(numbers) | set(other_numbers)))
                break
        else:
            merged.append((text, numbers))
    return merged


def tidy(text, product):
    """Clean one bullet. Returns "" if it cannot be shown."""
    headings = "|".join(re.escape(t) for t in config.TOPICS + ["good", "bad"])
    text = re.sub(rf"^({headings})( \([^)]*\))?\s*:\s*", "", text, flags=re.IGNORECASE)
    text = text.replace(f" ({product})", "")
    if re.search(r"[\u0900-\u097f]", text):  # still in Hindi
        text = summarizer.translate(text)
    if text[1:2].isupper():  # keep names like "iOS" as they are
        return text
    return text[:1].upper() + text[1:]


def summarise_topic(product, topic, good, bad):
    """Return ([(bullet, sources)], [(bullet, sources)]) for good and bad points."""
    good, bad = good[: config.MAX_NOTES], bad[: config.MAX_NOTES]
    try:
        answer = summarizer.digest(product, topic, [p for p, _ in good], [p for p, _ in bad])
    except summarizer.AIError as error:
        print(f"    could not merge the points, showing them as they are: {error}")
        answer = {}

    result = []
    for side, notes in (("good", good), ("bad", bad)):
        allowed = fact_check.normalise(product + " " + " ".join(p for p, _ in notes))
        bullets, seen = [], set()
        for bullet in answer.get(side, []):
            bullet = " ".join(str(bullet).split()).lstrip("-• ")
            numbers = sources_for(bullet, notes)
            if (numbers and bullet.lower() not in seen
                    and len(bullet.split()) <= config.MAX_BULLET_WORDS
                    and fact_check.numbers_are_real(fact_check.normalise(bullet), allowed)
                    and not fact_check.is_junk(bullet, product)):
                seen.add(bullet.lower())
                bullets.append((bullet, numbers))
        # Never lose a whole side just because the AI's wording failed the checks
        shown = merge_repeats(bullets or notes)[: config.MAX_POINTS]
        shown = [(tidy(text, product), numbers) for text, numbers in shown]
        result.append([item for item in shown if item[0]])
    good_points, bad_points = result
    # Drop plain prices, and anything already listed as a good point
    praised = {frozenset(words(text)) for text, _ in good_points}
    bad_points = [
        (text, numbers) for text, numbers in bad_points
        if not fact_check.is_just_a_price(text) and frozenset(words(text)) not in praised
    ]
    return good_points, bad_points


def bullet_lines(good, bad):
    lines = []
    for icon, bullets in (("✅", good), ("❌", bad)):
        for text, numbers in bullets:
            label = ", ".join(str(n) for n in numbers)
            lines.append(f"- {icon} {text.rstrip('.')} [{label}]")
    return lines


def summarise(product, analyses):
    """Return [(topic, number of sources, good, bad)], most discussed first."""
    topics = sorted(
        config.TOPICS,
        key=lambda topic: (topic == "other", -len(videos_about(analyses, topic))),
    )
    sections = []
    for topic in topics:
        mentioned = videos_about(analyses, topic)
        if not mentioned:
            continue
        print(f"    writing about {topic}...", flush=True)
        good, bad = summarise_topic(
            product, topic,
            combine(analyses, SECTIONS["good"], topic),
            combine(analyses, SECTIONS["bad"], topic),
        )
        if good or bad:
            sections.append((topic, len(mentioned), good, bad))
    return sections


def write_verdict(product, sections):
    """A short paragraph in everyday language, or nothing if the AI fails."""
    notes = "\n".join(
        f"{word} ({topic}): {text}"
        for topic, _, good, bad in sections if topic != "other"
        for word, bullets in (("Good", good[:2]), ("Bad", bad[:2]))
        for text, _ in bullets
    )[: config.CHUNK_CHARS]
    if not notes:
        return ""
    print("    writing the verdict...", flush=True)
    task = ("Write a verdict of 3 or 4 short sentences: the main strengths, the main "
            "drawbacks, and who it suits.")
    try:
        verdict = fact_check.drop_not_mentioned(summarizer.write(product, task, notes))
    except summarizer.AIError as error:
        print(f"    no verdict: {error}")
        return ""
    allowed = fact_check.normalise(f"{product} {notes}")
    sentences = re.split(r"(?<=[.!?]) +", verdict)
    checked = [
        s for s in sentences
        if fact_check.numbers_are_real(fact_check.normalise(s), allowed)
        and not fact_check.compares_with_itself(s, product)
    ]
    return " ".join(checked[: config.VERDICT_SENTENCES])


def build_report(product, reviews, analyses, comment_analyses=()):
    """Create the report as Markdown text."""
    total = len(reviews)
    articles = sum(review.source_type == "website" for review in reviews)
    lines = [f"# {product}", "",
             f"Based on {total - articles} video review(s) and {articles} article(s). "
             "Numbers like [1, 3] show which sources said it.", ""]

    sections = summarise(product, analyses)
    verdict = write_verdict(product, sections)
    if verdict:
        lines += ["## Verdict", "", verdict, ""]
    for topic, mentioned, good, bad in sections:
        lines += [f"## {topic.capitalize()} ({mentioned} of {total} sources)", ""]
        lines += bullet_lines(good, bad) + [""]

    if comment_analyses:
        lines += users_section(product, comment_analyses)

    found = find_alternatives(analyses, product)
    if found:
        chosen = summarizer.pick_products(product, [name for name, _ in found])
        found = [item for item in found if item[0] in chosen]
    if found:
        lines += ["## Alternatives mentioned by reviewers", "",
                  "Products they compared it with. This is not a recommendation.", ""]
        for name, numbers in found:
            lines.append(f"- {name} [{', '.join(str(n) for n in numbers)}]")
        lines.append("")

    lines += ["## Sources", ""]
    for number, review in enumerate(reviews, start=1):
        lines.append(f"{number}. {review.url} ({review.language})")
    lines += ["", "*Written with a local AI model, which can make mistakes. Check the sources.*", ""]
    return "\n".join(lines)


def users_section(product, comment_analyses):
    """What people said in the comments, kept apart from the reviewers."""
    merged = {}
    for side, categories in SECTIONS.items():
        items = []
        for topic in config.TOPICS:
            items += combine(comment_analyses, categories, topic)
        merged[side] = sorted(items, key=lambda item: -len(item[1]))
    if not merged["good"] and not merged["bad"]:
        return []
    print("    writing what users say...", flush=True)
    good, bad = summarise_topic(product, "what owners and viewers say in comments",
                                merged["good"], merged["bad"])
    # The numbers here are videos whose comments said it
    return ["## What people say in YouTube comments", ""] + bullet_lines(good, bad) + [""]
