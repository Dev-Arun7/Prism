"""The common shape of a review.

Every source (YouTube now, websites later) returns a Review, so the rest
of the program does not care where the text came from.
"""

from dataclasses import dataclass


@dataclass
class Review:
    id: str           # unique name, also used as the file name
    source_type: str  # for example "youtube"
    url: str
    language: str     # for example "en" or "hi"
    text: str
