"""Everything about YouTube."""

from urllib.parse import parse_qs, urlparse

from youtube_transcript_api import YouTubeTranscriptApi

from prism import config
from prism.models import Review


def get_video_id(url):
    """Get the video ID from a YouTube link, or None if it is not one."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").removeprefix("www.").removeprefix("m.")
    parts = parsed.path.strip("/").split("/")
    video_id = None

    if host == "youtu.be":
        video_id = parts[0]
    elif host == "youtube.com":
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [None])[0]
        elif len(parts) > 1 and parts[0] in ("shorts", "embed", "live"):
            video_id = parts[1]

    # IDs only contain letters, numbers, - and _ (this keeps file names safe)
    if video_id and video_id.replace("-", "").replace("_", "").isalnum():
        return video_id
    return None


def fetch_review(video_id):
    """Download the transcript of one video. Raises an error if it cannot."""
    transcript = YouTubeTranscriptApi().fetch(video_id, languages=config.LANGUAGES)
    return Review(
        id=video_id,
        source_type="youtube",
        url=f"https://www.youtube.com/watch?v={video_id}",
        language=transcript.language_code,
        text=" ".join(item.text for item in transcript),
    )
