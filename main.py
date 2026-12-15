

from youtube_transcript_api import YouTubeTranscriptApi
from urllib.parse import urlparse, parse_qs

def get_video_id(url):
    parsed_url = urlparse(url)

    if parsed_url.hostname == "youtu.be":
        return parsed_url.path.lstrip("/")

    if parsed_url.path == "/watch":
        return parse_qs(parsed_url.query).get("v", [None])[0]

    if parsed_url.path.startswith(("/shorts/", "/embed/")):
        return parsed_url.path.split("/")[2]

    return None


def generate_transcript(video_id):
    api = YouTubeTranscriptApi()

    try:
        transcript = api.fetch(video_id)

        for item in transcript:
            print(item.text)

    except Exception as e:
        print(f"Error: {e}")


def main():
    # url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    url = "https://www.youtube.com/watch?v=wpYtqkAafGM"
    video_id = get_video_id(url)
    if video_id:
        generate_transcript(video_id)
    else:
        print("Invalid YouTube URL")
        return
    print("Done...!")


if __name__ == "__main__":
    main()
