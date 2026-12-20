"""Remove details the AI made up, by looking for them in the original text.

This is plain code with no AI. It only checks numbers, versions and product
names, so other kinds of mistakes can still get through.
"""

import re

from prism import config
from prism.ai import summarizer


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
    """Catch empty points such as "No mention of issues" or "things they like".

    The second kind is the model copying words from its own instructions.
    """
    point = point.lower().strip(" -.")
    return re.search(
        r"^no (specific |major )?(issues?|problems?|complaints?) (were |are )?(mentioned|noted|reported)\b|"
        r"\bnot discussed\b|\bno (specific )?mention\b|\b(not|none|nothing) (specifically |was )?mentioned\b"
        r"|^things (they|ran|that)\b|^(faults|problems) (they|or problems)\b"
        r"|^(pros|cons|issues|none|n/a)$",
        point,
    )


def compares_with_itself(point, product):
    """Catch mistakes like "better than the 18 Pro" in a report on the 18 Pro."""
    words = normalise(product).split()
    if not any(c.isdigit() for c in product):
        return False
    model = " ".join(words[1:] if len(words) > 1 else words)
    other = "|".join(config.MODEL_VARIANTS)
    return re.search(
        rf"\b(than|over|from|compared to|compared with|upgrade over) (the )?(\w+ )?{model}\b(?! ({other})\b)",
        normalise(point),
    )


def copies_instructions(point):
    """Catch points such as "What is criticised", taken from our own prompts."""
    point = normalise(point)
    if len(point.split()) < 3:
        return False
    prompts = (summarizer.transcript_prompt("", "") + summarizer.simple_prompt("", "")
               + summarizer.comments_prompt("", ""))
    return point in normalise(prompts)


# Words that carry no information in a sentence like "had issues with price in the past"
FILLER = set(
    "car product phone keyboard model models some any issue issues problem problems "
    "had has have no not since new past was were it its the".split()
)


def is_vague(point):
    """Catch sentences that only say there were "issues" with a heading."""
    said = set(normalise(point).split())
    topic_words = {word for topic in config.TOPICS for word in topic.split()}
    return bool(said & {"issue", "issues", "problem", "problems"}) and not (
        said - FILLER - topic_words - {"with", "in", "of", "and", "there", "been"}
    )


def is_junk(point, product):
    """True for points that must not appear in a report."""
    return bool(
        says_nothing(point) or copies_instructions(point) or is_vague(point)
        or compares_with_itself(point, product)
    )


def is_just_a_price(point):
    """ "Priced at $69" is a fact, not a drawback."""
    point = point.lower()
    return bool(
        re.search(r"\b(priced at|costs? (around|about)?|price is)\b *[$₹€]?\s?[\d,]+", point)
        and not re.search(r"expensive|high|steep|increase|more than|costly|overpriced", point)
    )


def clean(analysis, source_text, product):
    """Return a copy of one analysis without the invented parts."""
    source = normalise(source_text)
    allowed = source + normalise(product)
    result = {
        category: [
            point for point in analysis[category]
            if not is_junk(point["text"], product)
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
