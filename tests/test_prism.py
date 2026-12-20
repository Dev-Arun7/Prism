"""Run with:  python -m unittest discover tests

These tests do not use the internet or the AI model.
"""

import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from prism import categories, config, fact_check, grouping, main, report, storage
from prism.ai import summarizer
from prism.models import Review
from prism.sources import websites, youtube, youtube_comments, youtube_search
from prism import ask, web


def fake_ask(prompt, schema, repeat_penalty=1.0, model=None):
    if "paragraph" in schema["properties"]:
        return {"paragraph": "People liked it."}
    if "good" in schema["properties"]:
        return {"good": ["The battery is good", "Amazing hologram projector"], "bad": []}
    if "products" in schema["properties"]:
        return {"products": schema["properties"]["products"]["items"]["enum"]}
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
        self.assertIn("## What people say in YouTube comments", text)

    def test_one_bad_part_does_not_lose_the_video(self):
        good = {"pros": [{"text": "Nice", "topic": "other"}], "cons": [],
                "issues": [], "alternatives": []}
        bad = summarizer.BadAnswer("cut off")
        video = Review("one", "youtube", "u", "en", "a " * 4000)  # 3 parts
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
             mock.patch.object(config, "CATEGORY", config.CATEGORY), \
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

    def test_bullets_must_come_from_real_points(self):
        notes = [("Good battery life", [1, 2]), ("Better than the 17 Pro", [2])]
        answer = {"good": ["Battery life is good", "Flying camera", "Better than the 18 Pro"],
                  "bad": []}
        with mock.patch.object(summarizer, "ask", return_value=answer):
            good, bad = report.summarise_topic("iPhone 18 Pro", "battery", notes, [])
        self.assertEqual(good, [("Battery life is good", [1, 2])])
        self.assertEqual(bad, [])
        with mock.patch.object(summarizer, "ask", side_effect=summarizer.BadAnswer("x")), \
             mock.patch("builtins.print"):
            good, _ = report.summarise_topic("iPhone 18 Pro", "battery", notes, [])
        self.assertEqual(good, notes)

    def test_empty_points_and_repeats(self):
        for text in ["things they like", "Things ran into", "Price: No specific mention of price"]:
            self.assertTrue(fact_check.says_nothing(text), text)
        self.assertFalse(fact_check.says_nothing("Things look sharp on the screen"))
        bullets = [("Price is higher", [1]), ("Higher price than before", [2]), ("Heavy", [3])]
        self.assertEqual(report.merge_repeats(bullets),
                         [("Price is higher", [1, 2]), ("Heavy", [3])])

    def test_empty_answer_tries_other_wording(self):
        empty = {"pros": [], "cons": [], "issues": [], "alternatives": []}
        full = dict(empty, pros=[{"text": "Nice", "topic": "other"}])
        with mock.patch.object(summarizer, "ask", side_effect=[empty, full]) as asked, \
             mock.patch("builtins.print"):
            result = summarizer.analyse(Review("a", "youtube", "u", "en", "text"), "Phone")
        self.assertEqual(len(result["pros"]), 1)
        self.assertEqual(asked.call_count, 2)

    def test_junk_points(self):
        for text in ["What is criticised", "It may be in English, Hindi or a mix",
                     "The car has had issues with the price in the past",
                     "No issues with service and reliability since new"]:
            with mock.patch.object(config, "TOPICS", config.CATEGORY_TOPICS["car"]):
                self.assertTrue(fact_check.is_junk(text, "Tata Tiago"), text)
        for text in ["The clutch had issues at 50000 km", "Battery drain issues", "Good mileage"]:
            self.assertFalse(fact_check.is_junk(text, "Tata Tiago"), text)
        self.assertTrue(fact_check.is_junk("No specific issues mentioned", "Tata Tiago"))
        self.assertEqual(report.tidy("iOS 27 is stable", "Phone"), "iOS 27 is stable")
        names = [{"alternatives": ["Wagon R"]}, {"alternatives": ["WagonR R"]}]
        self.assertEqual(report.find_alternatives(names, "Tata Tiago"), [("Wagon R", [1, 2])])
        self.assertTrue(fact_check.is_just_a_price("The K2 is priced at $69"))
        self.assertFalse(fact_check.is_just_a_price("Priced at $1200, which is steep"))

    def test_tidy(self):
        with mock.patch.object(summarizer, "translate", return_value="battery is small"):
            self.assertEqual(report.tidy("price: cheap (Phone)", "Phone"), "Cheap")
            self.assertEqual(report.tidy("बैटरी छोटी है", "Phone"), "Battery is small")

    def test_ask_and_search_more(self):
        def embed(texts):
            return [[t.count("battery"), t.count("boot"), 1] for t in texts]

        first = Review("a", "youtube", "url-a", "en", "the battery lasts long")
        extra = Review("b", "youtube", "url-b", "en", "the boot is small")
        replies = [{"found": True, "answer": "It lasts long.", "used": [1, 9]},
                   {"found": False, "answer": "", "used": []},
                   {"found": True, "answer": "The boot is 900 litres.", "used": [1]}]
        sources = [first]
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(config, "DATA_DIR", Path(folder)), \
             mock.patch.object(summarizer, "embed", side_effect=embed), \
             mock.patch.object(summarizer, "answer", side_effect=replies), \
             mock.patch.object(ask, "more_videos", return_value=[extra]) as more, \
             mock.patch("builtins.print"):
            self.assertEqual(ask.ask("Car", "battery?", sources), ("It lasts long.", ["url-a"]))
            self.assertEqual(ask.ask("Car", "boot?", sources), (ask.NOT_FOUND, []))
            more.assert_not_called()
            text, links = ask.search_more("Car", "boot?", sources)
        self.assertEqual(links, ["url-b"])
        self.assertIn("check the numbers", text)
        self.assertEqual(len(sources), 2)

    def test_ask_page(self):
        server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"

        def post_and_wait(path, form):
            urllib.request.urlopen(base + path, form)
            while web.job["running"]:
                time.sleep(0.01)
            return urllib.request.urlopen(base + "/ask").read().decode()

        review = Review("a", "youtube", "https://youtu.be/a", "en", "text")
        with mock.patch.object(ask, "collect", return_value=[review]), \
             mock.patch.object(ask, "ask", return_value=("Yes <b>", [review.url])):
            post_and_wait("/ask/product", b"product=Keychron+K2")
            shown = post_and_wait("/ask/question", b"question=Is+it+good%3F")
        with mock.patch.object(ask, "ask", return_value=(ask.NOT_FOUND, [])), \
             mock.patch.object(ask, "search_more", return_value=("Found it", [review.url])):
            missing = post_and_wait("/ask/question", b"question=Boot%3F")
            found = post_and_wait("/ask/more", b"question=Boot%3F")
        with mock.patch.object(ask, "ask", side_effect=RuntimeError("no model")), \
             mock.patch("builtins.print"):
            failed = post_and_wait("/ask/question", b"question=Again")
        status = urllib.request.urlopen(base + "/status").read().decode()
        server.shutdown()
        server.server_close()
        self.assertIn("Is it good?", shown)
        self.assertIn("Yes &lt;b&gt;", shown)
        self.assertIn('href="https://youtu.be/a"', shown)
        self.assertIn("Search more videos", missing)
        self.assertNotIn("Search more videos", found)
        self.assertIn("Something went wrong: no model", failed)
        self.assertIn('"running": false', status)
        web.job.update(running=True, kind="collect", product="Car",
                       log=["  Getting videos", "  Getting articles", "  Article ready: x.com"])
        self.assertEqual(web.current_stage(), (1, "Loading articles"))
        shown = web.ask_page()
        self.assertIn('class="active">Articles', shown)
        self.assertNotIn("<form", shown)
        web.job["running"] = False

    def test_web_page(self):
        shown = web.to_html("# A <script>\n- one https://a.example/x\n- two\n\ntext")
        self.assertNotIn("<script>", shown)
        self.assertIn('<a href="https://a.example/x"', shown)
        self.assertEqual(shown.count("<ul>"), 1)

        server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(config, "DATA_DIR", Path(folder)), \
             mock.patch.object(web, "start_job") as started:
            self.assertIn(b"Research a product", urllib.request.urlopen(base).read())
            for path, headers in [("/report?name=../x", {}), ("/", {"Host": "evil.example"})]:
                with self.assertRaises(urllib.error.HTTPError):
                    urllib.request.urlopen(urllib.request.Request(base + path, headers=headers))
            form = b"product=Tata+Tiago&videos=99&articles=1"
            with self.assertRaises(urllib.error.HTTPError):  # sent by another website
                urllib.request.urlopen(urllib.request.Request(
                    base + "/start", form, {"Origin": "http://evil.example"}))
            urllib.request.urlopen(base + "/start", form)
        server.shutdown()
        server.server_close()
        started.assert_called_once_with("Tata Tiago", 6, 1)

    def test_compares_with_itself(self):
        check = fact_check.compares_with_itself
        self.assertTrue(check("Small upgrade over the 18 Pro", "iPhone 18 Pro"))
        self.assertFalse(check("Smaller than the 18 Pro Max", "iPhone 18 Pro"))
        self.assertFalse(check("Better than the 17 Pro", "iPhone 18 Pro"))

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
        self.assertIn("✅ The battery is good [1, 2]", text)
        self.assertNotIn("hologram", text)
        self.assertIn("## Other (2 of 2 sources)", text)  # unknown topic
        self.assertIn("- Other Phone [1, 2]", text)
        self.assertNotIn("- test phone", text)
        # Second run downloads only the failed video and does not re-analyse
        self.assertEqual(fetched.call_count, 4)
        # Each video is read only once, even though the app ran twice
        analysed = [c for c in asked.call_args_list if "pros" in c.args[1]["properties"]]
        self.assertEqual(len(analysed), 2)

if __name__ == "__main__":
    unittest.main()
