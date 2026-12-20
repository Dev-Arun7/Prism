"""Run with:  python -m unittest discover tests

These tests do not use the internet or the AI model.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from prism import categories, config, fact_check, grouping, main, report, storage
from prism.ai import summarizer
from prism.models import Review
from prism.sources import websites, youtube, youtube_comments, youtube_search


def fake_ask(prompt, schema, repeat_penalty=1.0):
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

    def test_comments(self):
        texts = ["Great video bro I like all your videos so much",
                 "Battery drains very fast after one month of use",
                 "Battery drains very fast after one month of use",
                 "please make a program about your studio next week",
                 "iska camera raat me bilkul bekar hai yaar",
                 "buy cheap phones now at www.spam.example today friends"]
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(config, "DATA_DIR", Path(folder)), \
             mock.patch.object(config, "USE_COMMENTS", True), \
             mock.patch.object(youtube_comments, "download", return_value=iter(texts)) as got, \
             mock.patch("builtins.print"):
            video = Review("one", "youtube", "u", "en", "text")
            found = main.collect_comments([video], "Test Phone")
            again = main.collect_comments([video], "Test Phone")  # uses the saved file
        self.assertEqual(found[0].text.splitlines(), [texts[1], texts[4]])
        self.assertEqual(again, found)
        self.assertEqual(got.call_count, 1)

        analysis = {"pros": [], "cons": [{"text": "Drains fast", "topic": "battery"}],
                    "issues": [], "alternatives": []}
        with mock.patch.object(summarizer, "ask", side_effect=fake_ask), \
             mock.patch("builtins.print"):
            text = report.build_report("Phone", [video], [analysis], [analysis])
        self.assertIn("## What users say (YouTube comments)", text)

    def test_one_bad_part_does_not_lose_the_video(self):
        good = {"pros": [{"text": "Nice", "topic": "other"}], "cons": [],
                "issues": [], "alternatives": []}
        bad = summarizer.BadAnswer("cut off")
        video = Review("one", "youtube", "u", "en", "a " * 6000)  # 3 parts
        with mock.patch.object(summarizer, "ask", side_effect=[good, bad, bad, good]), \
             mock.patch("builtins.print"):
            result = summarizer.analyse(video, "Phone")
        self.assertEqual(len(result["pros"]), 2)

    def test_fact_check(self):
        source = "Running iOS 27, 3,000 nits, 15 minutes. Better than the Fold 8. A20 Pro inside."
        texts = ["iOS 27 is smooth", "3000 nits", "iOS 15 has Siri", "48MP camera", "No mention of issues"]
        analysis = {
            "pros": [{"text": x, "topic": "other"} for x in texts], "cons": [], "issues": [],
            "alternatives": ["Samsung Galaxy Z Fold 8", "Pixel 6", "A20 Pro", "iPhone Max"],
        }
        result = fact_check.clean(analysis, source, "iPhone 18 Pro")
        self.assertEqual([p["text"] for p in result["pros"]], texts[:2])
        self.assertEqual(result["alternatives"], ["Samsung Galaxy Z Fold 8"])

    def test_drop_not_mentioned(self):
        text = ("It is expensive. The price was not mentioned in any video. "
                "One didn't mention any issues. They didn't see any mention of it. The screen is not bright.")
        self.assertEqual(fact_check.drop_not_mentioned(text),
                         "It is expensive. The screen is not bright.")
        real = "He mentioned the screen is not bright. No complaints were mentioned twice."
        self.assertEqual(fact_check.drop_not_mentioned(real), real)

    def test_articles(self):
        results = [
            {"title": "Keychron K2 review", "href": "https://a.example/k2"},
            {"title": "Keychron K2 review again", "href": "https://a.example/other"},
            {"title": "Keychron K2 review", "href": "https://www.amazon.in/k2"},
            {"title": "Best chairs", "href": "https://b.example/chairs"},
            {"title": "Keychron K2 long term", "href": "https://c.example/k2"},
        ]
        useful = [r["href"] for r in results if websites.is_useful(r, "Keychron K2")]
        self.assertEqual(useful, [results[0]["href"], results[1]["href"], results[4]["href"]])

        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(config, "DATA_DIR", Path(folder)), \
             mock.patch.object(websites, "allowed", side_effect=lambda url: "c." not in url), \
             mock.patch.object(websites, "download", return_value="Good keys. " * 2000), \
             mock.patch("builtins.print"):
            got = main.collect_articles(["https://c.example/k2", "https://a.example/k2"], 2)
        self.assertEqual([a.url for a in got], ["https://a.example/k2"])
        self.assertEqual(len(got[0].text), config.MAX_ARTICLE_CHARS)
        text = None
        analysis = {"pros": [], "cons": [], "issues": [], "alternatives": []}
        with mock.patch("builtins.print"):
            text = report.build_report("Keychron K2", got, [analysis])
        self.assertIn("0 video review(s) and 1 article(s)", text)

    def test_category(self):
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(config, "DATA_DIR", Path(folder)), \
             mock.patch.object(config, "TOPICS", config.TOPICS), \
             mock.patch.object(summarizer, "ask", return_value={"category": "car"}) as asked, \
             mock.patch("builtins.print"):
            categories.use_category("Tata Tiago")
            categories.use_category("Tata Tiago")
            self.assertIn("mileage", config.TOPICS)
        self.assertEqual(asked.call_count, 1)

    def test_unfinished_paragraph(self):
        cut = {"paragraph": "They praised it as"}
        done = {"paragraph": "They liked it."}
        with mock.patch.object(summarizer, "ask", side_effect=[cut, done, cut, cut]):
            self.assertEqual(summarizer.write("Phone", "task", "notes"), "They liked it.")
            with self.assertRaises(summarizer.BadAnswer):
                summarizer.write("Phone", "task", "notes")

    def test_read_input(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input.txt"
            path.write_text("# note\nProduct : Tata Tiago\nvideos: 5\nhttps://youtu.be/one\n")
            self.assertEqual(main.read_input(path),
                             ("Tata Tiago", 5, 2, ["https://youtu.be/one"]))

    def test_title_matching(self):
        match = youtube_search.title_matches
        self.assertTrue(match("Apple iPhone 18 Pro Review!", "iphone 18 pro"))
        self.assertFalse(match("iPhone 18 Pro Max review", "iphone 18 pro"))
        self.assertFalse(match("iPhone 18 review", "iphone 18 pro"))
        self.assertTrue(match("New Tiago 2026 review", "Tata Tiago"))
        self.assertFalse(match("Tata Tiago EV review", "Tata Tiago"))
        self.assertFalse(match("Tata Tigor review", "Tata Tiago"))

    def test_search_picks_videos_and_reuses_them(self):
        def video(number, title="Tata Tiago review", seconds=600):
            return {"id": f"v{number}", "title": title, "duration": seconds, "channel": f"c{number}"}

        results = [video(0, "Tata Tiago unboxing"), video(1, seconds=40), video(2),
                   video(3), video(4), video(5)]

        def fetch(video_id):
            if video_id == "v2":
                raise RuntimeError("no captions")
            return Review(video_id, "youtube", f"https://youtu.be/{video_id}", "en", "text")

        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(config, "DATA_DIR", Path(folder)), \
             mock.patch.object(youtube_search, "search", return_value=results) as searched, \
             mock.patch.object(youtube, "fetch_review", side_effect=fetch), \
             mock.patch("builtins.print"):
            first = main.search_reviews("Tata Tiago", 2, False)
            calls = searched.call_count
            again = main.search_reviews("Tata Tiago", 2, False)
        self.assertEqual([r.id for r in first], ["v3", "v4"])
        self.assertEqual(again, first)
        self.assertEqual(searched.call_count, calls)

    def test_full_run_and_reuse(self):
        def fetch(video_id):
            if video_id == "bad":
                raise RuntimeError("no captions")
            return Review(video_id, "youtube", f"url-{video_id}", "hi", "अच्छा Other Phone")

        with tempfile.TemporaryDirectory() as folder:
            links = Path(folder) / "input.txt"
            links.write_text("# note\nproduct: Test Phone\nhttps://youtu.be/one\n"
                             "https://youtu.be/bad\nhttps://youtu.be/two\n")
            with mock.patch.object(config, "DATA_DIR", Path(folder)), \
                 mock.patch.object(config, "INPUT_FILE", links), \
                 mock.patch.object(config, "USE_COMMENTS", False), \
                 mock.patch.object(config, "ARTICLE_COUNT", 0), \
                 mock.patch.object(categories, "use_category"), \
                 mock.patch.object(youtube, "fetch_review", side_effect=fetch) as fetched, \
                 mock.patch.object(summarizer, "ask", side_effect=fake_ask) as asked, \
                 mock.patch("builtins.print"):
                main.main([])
                main.main([])
                text = next((Path(folder) / "reports").glob("test_phone_*.md")).read_text()
                self.assertEqual(storage.load_review("one").text, "अच्छा Other Phone")

        self.assertIn("## Battery (2 of 2 sources)", text)
        self.assertIn("## Verdict\n\nPeople liked it.", text)
        self.assertIn("## Other (2 of 2 sources)", text)  # unknown topic
        self.assertIn("- Other Phone (sources 1, 2)", text)
        self.assertNotIn("- test phone", text)
        # Second run downloads only the failed video and does not re-analyse
        self.assertEqual(fetched.call_count, 4)
        # 2 videos analysed once, then 2 topics + 1 verdict written on each run
        self.assertEqual(asked.call_count, 2 + 3 + 3)


if __name__ == "__main__":
    unittest.main()
