"""Find points from different videos that say the same thing.

This uses simple word matching instead of the AI. The small local model
matched unrelated points, which made the counts in the report wrong.
Word matching can miss repeats that use different words, but it is fast
and you can see exactly why two points were merged.
"""

import re

# Words that say nothing about the topic of a point
SKIP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "can", "for", "from", "has",
    "have", "in", "is", "it", "its", "more", "of", "on", "or", "the", "to", "too",
    "very", "with", "than", "that", "this", "iphone", "phone",
}
# Words that flip the meaning: both points must agree on these
NEGATIONS = {"no", "not", "lack", "lacks", "without", "missing", "doesn't", "don't", "isn't"}
# Share of words two points must have in common (0 to 1)
NEEDED = 0.6


def words(point):
    found = set(re.findall(r"[a-z0-9']+", point.lower())) - SKIP_WORDS
    # Treat "camera" and "cameras" as the same word
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found}


def same(first, second):
    a, b = words(first), words(second)
    if not a or not b:
        return first.strip().lower() == second.strip().lower()
    negations = {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in NEGATIONS}
    if bool(a & negations) != bool(b & negations):
        return False
    return len(a & b) / len(a | b) >= NEEDED


def group_points(points):
    """Return lists of positions, for example [[0, 3], [1], [2]]."""
    groups = []
    for i, point in enumerate(points):
        for group in groups:
            # Compare with the first point only, so groups cannot drift
            if same(points[group[0]], point):
                group.append(i)
                break
        else:
            groups.append([i])
    return groups
