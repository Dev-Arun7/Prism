"""Combine the results of all reviews into one report."""

from prism import config, fact_check
from prism.ai import summarizer
from prism.grouping import group_points

# Each icon shows one or more kinds of points. The AI often lists the same thing
# as both a dislike and a problem, so those two are shown together
SECTIONS = {"👍": ["pros"], "👎": ["cons", "issues"]}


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
    """Return [(name, [video numbers])] for the other products mentioned."""

    def simple(name):  # "Galaxy Z-Fold 8" and "galaxy z fold 8" are the same
        return "".join(c for c in name.lower() if c.isalnum())

    found = {}  # simple name -> (name to show, set of video numbers)
    for video_number, analysis in enumerate(analyses, start=1):
        for name in analysis["alternatives"]:
            key = simple(name)
            if key and key != simple(product):
                found.setdefault(key, (name, set()))[1].add(video_number)

    items = [(name, sorted(videos)) for name, videos in found.values()]
    return sorted(items, key=lambda item: -len(item[1]))


def make_notes(analyses, topic):
    """The points about one topic as text for the AI, with how many videos said each."""
    lines = []
    for icon, categories in SECTIONS.items():
        word = "Liked" if icon == "👍" else "Disliked"
        for point, mentioned_by in combine(analyses, categories, topic)[:config.MAX_POINTS]:
            lines.append(f"{word} ({len(mentioned_by)} source(s)): {point}")
    return "\n".join(lines)


def describe(product, task, notes):
    """Ask the AI for a paragraph. If that fails, show the notes themselves."""
    listed = "\n".join(f"- {line}" for line in notes.splitlines())
    try:
        paragraph = fact_check.drop_not_mentioned(summarizer.write(product, task, notes))
    except summarizer.AIError as error:
        print(f"    could not write a paragraph, listing the points: {error}")
        return listed
    source = fact_check.normalise(f"{product} {notes}")
    if not paragraph:
        return listed
    if not fact_check.numbers_are_real(fact_check.normalise(paragraph), source):
        print("    the paragraph had a made-up number, listing the points instead")
        return listed
    return paragraph


def users_section(product, comment_analyses):
    """What people said in the comments, kept apart from the reviewers."""
    notes = "\n".join(
        make_notes(comment_analyses, topic)
        for topic in config.TOPICS
        if videos_about(comment_analyses, topic)
    )
    if not notes:
        return []
    print("    writing what users say...", flush=True)
    task = ("These notes come from viewer comments, not reviewers. Write 3 to 5 "
            "sentences about what commenters like, dislike and complain about.")
    return ["## What users say (YouTube comments)", "",
            describe(product, task, notes[:config.CHUNK_CHARS]), ""]


def build_report(product, reviews, analyses, comment_analyses=()):
    """Create the report as Markdown text."""
    total = len(reviews)
    articles = sum(review.source_type == "website" for review in reviews)
    based_on = f"Based on {total - articles} video review(s) and {articles} article(s)."
    lines = [f"# {product}", "", based_on, ""]

    # Most discussed topics first, "other" always last
    topics = sorted(
        config.TOPICS,
        key=lambda topic: (topic == "other", -len(videos_about(analyses, topic))),
    )
    sections, all_notes = [], []
    for topic in topics:
        mentioned = videos_about(analyses, topic)
        if not mentioned:
            continue
        print(f"    writing about {topic}...", flush=True)
        notes = make_notes(analyses, topic)
        all_notes.append(f"About {topic}:\n{notes}")
        task = f"Write 2 to 4 sentences about this part of it: {topic}."
        sections += [f"## {topic.capitalize()} ({len(mentioned)} of {total} sources)", "",
                     describe(product, task, notes), ""]

    if all_notes:
        print("    writing the verdict...", flush=True)
        task = ("Write a verdict of 3 to 5 sentences: the main strengths, the main "
                "drawbacks, and who it may or may not suit.")
        # A shorter version of the notes, so they fit in the model's memory
        short = "\n".join(all_notes)[:config.CHUNK_CHARS]
        lines += ["## Verdict", "", describe(product, task, short), ""]
    lines += sections
    if comment_analyses:
        lines += users_section(product, comment_analyses)

    alternatives = find_alternatives(analyses, product)
    if alternatives:
        lines += ["## Alternatives mentioned by reviewers", "",
                  "Products they compared it with. This is not a recommendation.", ""]
        for name, mentioned_by in alternatives:
            label = "source" if len(mentioned_by) == 1 else "sources"
            numbers = ", ".join(str(n) for n in mentioned_by)
            lines.append(f"- {name} ({label} {numbers})")
        lines.append("")

    lines += ["## Sources", ""]
    for number, review in enumerate(reviews, start=1):
        lines.append(f"{number}. {review.url} ({review.language})")
    lines += ["", "*Written with a local AI model, which can make mistakes. Check the sources.*", ""]
    return "\n".join(lines)
