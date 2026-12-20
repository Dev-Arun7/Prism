"""Remove details the AI made up, by looking for them in the original text.

This is plain code with no AI. It only checks numbers, versions and product
names, so other kinds of mistakes can still get through.
"""

import re

from prism import config


def normalise(text):
    """Lower case, one space between words, and "3,000" written as "3000"."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text.lower())
    return " " + " ".join(re.findall(r"[a-z]+\d*|\d+(?:\.\d+)?", text)) + " "


def numbers_are_real(point, source):
    """Every number in `point` must be in `source`. Both must be normalised."""
    for number in re.findall(r"\d+(?:\.\d+)?", point):
        if not re.search(rf"(?<![\d.]){re.escape(number)}(?![\d])", source):
            return False
    # For versions the number alone is not enough: "iOS 15" must appear as such
    for word, number in re.findall(r"\b(ios|android) (\d+)", point):
        if not re.search(rf"\b{word} {number}\b", source):
            return False
    return True


def is_real_alternative(name, source, product):
    words = normalise(name).split()
    if not words or any(re.fullmatch(config.NOT_PRODUCTS, word) for word in words):
        return False
    # "iPhone Max" or the product itself is not an alternative
    if set(words) <= set(normalise(product).split()) | set(config.MODEL_VARIANTS):
        return False
    # People often drop the brand, so look for the last two words of the name
    return f" {' '.join(words[-2:])} " in source


def says_nothing(point):
    """Catch empty points such as "No mention of issues"."""
    return re.search(r"\bno mention\b|\b(not|none|nothing) (was )?mentioned\b", point.lower())


def clean(analysis, source_text, product):
    """Return a copy of one analysis without the invented parts."""
    source = normalise(source_text)
    allowed = source + normalise(product)
    result = {
        category: [
            point for point in analysis[category]
            if not says_nothing(point["text"])
            and numbers_are_real(normalise(point["text"]), allowed)
        ]
        for category in ("pros", "cons", "issues")
    }
    result["alternatives"] = [
        name for name in analysis["alternatives"]
        if is_real_alternative(name, source, product)
    ]
    return result


def drop_not_mentioned(paragraph):
    """Remove sentences like "there was no mention of the price".

    The small model writes these even when the notes do talk about it.
    """
    sentences = re.split(r"(?<=[.!?]) +", paragraph)
    # Only these exact wordings, so real opinions containing "not" are kept
    nothing = (
        r"\bno (\w+ )?mention\b"                      # "no specific mention of"
        r"|(\bnot|n't) (\w+ )?mentioned\b"             # "wasn't mentioned"
        r"|(\bnot|n't) (\w+ )?mention (any|anything)\b"  # "didn't mention any"
        r"|(\bnot|n't) \w+ any mention\b"            # "didn't see any mention"
    )
    return " ".join(s for s in sentences if not re.search(nothing, s.lower()))
