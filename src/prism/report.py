"""Combine the results of all reviews into one report."""

from prism import config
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


def build_report(product, reviews, analyses):
    """Create the report as Markdown text."""
    total = len(reviews)
    lines = [f"# {product}", "", f"Based on {total} video review(s).",
             "👍 liked, 👎 disliked or had problems with", ""]

    # Most discussed topics first, "other" always last
    topics = sorted(
        config.TOPICS,
        key=lambda topic: (topic == "other", -len(videos_about(analyses, topic))),
    )
    for topic in topics:
        mentioned = videos_about(analyses, topic)
        if not mentioned:
            continue
        lines += [f"## {topic.capitalize()} ({len(mentioned)} of {total} videos)", ""]
        for icon, categories in SECTIONS.items():
            items = combine(analyses, categories, topic)
            for point, mentioned_by in items[:config.MAX_POINTS]:
                label = "video" if len(mentioned_by) == 1 else "videos"
                numbers = ", ".join(str(n) for n in mentioned_by)
                lines.append(f"- {icon} {point} ({label} {numbers})")
            hidden = len(items) - config.MAX_POINTS
            if hidden > 0:
                lines.append(f"- {icon} *and {hidden} more*")
        lines.append("")

    lines += ["## Videos", ""]
    for number, review in enumerate(reviews, start=1):
        lines.append(f"{number}. {review.url} ({review.language})")
    lines += ["", "*Written with a local AI model, which can make mistakes. Check the videos.*", ""]
    return "\n".join(lines)
