"""Run with:  python -m unittest discover tests

These tests do not use the internet or the AI model.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from prism import config, grouping, main, report, storage
from prism.ai import summarizer
from prism.models import Review
from prism.sources import youtube


def fake_ask(prompt, schema):
    if "paragraph" in schema["properties"]:
        return {"paragraph": "People liked it."}
    return {
        "alternatives": ["Other Phone", "other-phone", "test phone", " "],
        "pros": [{"text": "Good battery", "topic": "battery"}],
        "cons": [{"text": "Costly", "topic": "nonsense"}],
        "issues": [{"text": "costly", "topic": "other"}, {"text": " ", "topic": "other"}],
    }


class PrismTests(unittest.TestCase):
    def test_video_ids(self):
        for url in [
            "https://www.youtube.com/watch?v=abc_-123&t=5",
            "https://youtu.be/abc_-123?si=x",
            "https://youtube.com/shorts/abc_-123",
            "https://m.youtube.com/live/abc_-123",
        ]:
            self.assertEqual(youtube.get_video_id(url), "abc_-123", url)
        for url in ["hello", "https://example.com/watch?v=abc",
                    "https://youtube.com/watch?v=../x", "https://youtu.be/"]:
            self.assertIsNone(youtube.get_video_id(url), url)

    def test_split_text(self):
        chunks = summarizer.split_text("one two three four", 8)
        self.assertEqual(chunks, ["one two", "three", "four"])

    def test_grouping(self):
        points = ["Good camera", "Random reboots", "good cameras", "Not a good camera"]
        self.assertEqual(grouping.group_points(points), [[0, 2], [1], [3]])

    def test_points_are_listed_if_writing_fails(self):
        with mock.patch.object(summarizer, "ask", side_effect=summarizer.BadAnswer("x")), \
             mock.patch("builtins.print"):
            text = report.describe("Phone", "task", "Liked (1 video(s)): Good screen")
        self.assertEqual(text, "- Liked (1 video(s)): Good screen")

    def test_full_run_and_reuse(self):
        def fetch(video_id):
            if video_id == "bad":
                raise RuntimeError("no captions")
            return Review(video_id, "youtube", f"url-{video_id}", "hi", "अच्छा फोन")

        with tempfile.TemporaryDirectory() as folder:
            links = Path(folder) / "links.txt"
            links.write_text("# note\nproduct: Test Phone\nhttps://youtu.be/one\n"
                             "https://youtu.be/bad\nhttps://youtu.be/two\n")
            with mock.patch.object(config, "DATA_DIR", Path(folder)), \
                 mock.patch.object(config, "LINKS_FILE", links), \
                 mock.patch.object(youtube, "fetch_review", side_effect=fetch) as fetched, \
                 mock.patch.object(summarizer, "ask", side_effect=fake_ask) as asked, \
                 mock.patch("builtins.print"):
                main.main()
                main.main()
                text = next((Path(folder) / "reports").glob("test_phone_*.md")).read_text()
                self.assertEqual(storage.load_review("one").text, "अच्छा फोन")

        self.assertIn("## Battery (2 of 2 videos)", text)
        self.assertIn("## Verdict\n\nPeople liked it.", text)
        self.assertIn("## Other (2 of 2 videos)", text)  # unknown topic
        self.assertIn("- Other Phone (videos 1, 2)", text)
        self.assertNotIn("- test phone", text)
        # Second run downloads only the failed video and does not re-analyse
        self.assertEqual(fetched.call_count, 4)
        # 2 videos analysed once, then 2 topics + 1 verdict written on each run
        self.assertEqual(asked.call_count, 2 + 3 + 3)


if __name__ == "__main__":
    unittest.main()
