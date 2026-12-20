"""A small web page for Prism. Run with:  python web.py

It uses only Python's built-in web server, and only your own computer can
open it. One report is made at a time, because the AI model is slow.
"""

import builtins
import html
import re
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from prism import ask, config, main
from prism.web_page import loader, page

PORT = 8000
LOCAL_NAMES = {"localhost", "127.0.0.1"}

# What is being worked on right now
job = {"running": False, "kind": "", "product": "", "question": "",
       "log": [], "report": "", "error": "", "started": 0.0}
lock = threading.Lock()
# The product being asked about, its sources, and the questions so far
chat = {"product": "", "reviews": [], "history": []}

# The stages shown on the loading bar:
# (short name, what to say, message that starts the stage)
FETCH = [
    ("Videos", "Loading videos", "Getting videos"),
    ("Articles", "Loading articles", "Getting articles"),
    ("Comments", "Loading comments", "Getting comments"),
]
STAGES = {
    "collect": FETCH + [("Finishing", "Almost ready", "Indexing source")],
    "report": FETCH + [("Reading", "Reading the reviews", "Step 2:"),
                       ("Report", "Writing your report", "Step 3:")],
}


def current_stage():
    """Return (stage number, what to say) for the work being done now."""
    if job["kind"] == "question":
        for line in reversed(job["log"]):
            if "Looking for the answer" in line:
                break
            if "Searching for more videos" in line:
                return 0, "Looking for more videos"
        return 0, "Finding your answer"
    stages = STAGES.get(job["kind"], FETCH)
    number_now = 0
    for line in job["log"]:
        for index, (_, _, marker) in enumerate(stages):
            if marker in line:
                number_now = max(number_now, index)
    return number_now, stages[number_now][1]


def run_job(work):
    """Do some slow work in the background, keeping the progress messages."""
    real_print = builtins.print

    def remember(*values, **options):
        job["log"].append(" ".join(str(v) for v in values))
        real_print(*values, **options)

    builtins.print = remember
    try:
        work()
    except Exception as error:  # show the problem on the page
        job["error"] = f"Something went wrong: {error}"
        real_print(job["error"])
    finally:
        builtins.print = real_print
        job["running"] = False


def start(kind, product, work, question=""):
    """Start some work, unless something else is already running."""
    with lock:
        if job["running"]:
            return False
        job.update(running=True, kind=kind, product=product, question=question,
                   log=[], report="", error="", started=time.time())
    threading.Thread(target=run_job, args=(work,), daemon=True).start()
    return True


def start_job(product, videos, articles):
    """Start making a report."""
    def work():
        path = main.main([product, "--videos", str(videos), "--articles", str(articles)])
        if path:
            job["report"] = path.name
        else:  # the last message says why
            job["error"] = job["log"][-1].strip() if job["log"] else "No report was made."

    return start("report", product, work)


def start_collect(product):
    """Get the sources for asking questions."""
    def work():
        chat.update(product=product, reviews=[], history=[])
        chat["reviews"] = ask.collect(product)
        if not chat["reviews"]:
            job["error"] = "I found no reviews for that. Check the spelling and try again."

    return start("collect", product, work)


def start_question(question, search=False):
    """Answer a question; with search=True, look for more videos first."""
    def work():
        answer = ask.search_more if search else ask.ask
        text, links = answer(chat["product"], question, chat["reviews"])
        if search:  # replace the earlier "not found" answer
            chat["history"] = [h for h in chat["history"] if h[0] != question]
        chat["history"].append((question, text, links))

    return start("question", chat["product"], work, question)


def status():
    """What the loading bar asks for every few seconds."""
    if job["kind"] != "report":
        go = "/ask"
    else:
        go = f"/report?name={quote(job['report'])}" if job["report"] else "/"
    stage, label = current_stage()
    return {"running": job["running"], "stage": stage, "label": label, "go": go}


def loading_bar():
    names = [name for name, _, _ in STAGES.get(job["kind"], [])]
    return loader(names, *current_stage())


def waiting_page(title, note, here):
    """While reviews are being fetched, show only that and the loading bar."""
    return page(f'<div class="card center"><h1>{html.escape(title)}</h1>'
                f'<p class="soft">{note}</p></div>{loading_bar()}', here)


def notice(kinds):
    """Show what went wrong with the last piece of work, if anything."""
    if job["running"] or not job["error"] or job["kind"] not in kinds:
        return ""
    return f'<div class="card notice">{html.escape(job["error"])}</div>'


def source_link(url):
    """A short, clickable name for a source, such as "youtube.com 1"."""
    name = urlparse(url).netloc.removeprefix("www.") or url
    if not url.startswith(("http://", "https://")):
        return html.escape(name)
    return (f'<a href="{html.escape(url)}" title="{html.escape(url)}" '
            f'target="_blank" rel="noreferrer">{html.escape(name)}</a>')


def ask_page():
    if job["running"] and job["kind"] == "collect":
        return waiting_page(job["product"], "Collecting reviews. This takes a minute or two.", "/ask")
    off = " disabled" if job["running"] else ""
    body = f"""<div class="card"><h1>Ask about a product</h1>
<form method="post" action="/ask/product" class="row">
 <input type="text" name="product" maxlength="80" required{off}
   placeholder="Product name, for example: Tata Tiago">
 <button{off}>Collect reviews</button>
</form></div>""" + notice(["collect", "question"])

    if chat["reviews"]:
        product = html.escape(chat["product"])
        body += (f"<h2>{product}</h2><p class=\"soft\">{len(chat['reviews'])} sources ready. "
                 "Ask anything about it.</p>")
        for question, text, links in chat["history"]:
            body += f'<div class="question">{html.escape(question)}</div><div class="card">'
            body += f"{html.escape(text)}"
            if links:
                body += '<p class="soft">From: ' + " · ".join(map(source_link, links)) + "</p>"
            else:
                body += f"""<form method="post" action="/ask/more">
 <input type="hidden" name="question" value="{html.escape(question)}">
 <p><button{off}>Search more videos</button>
 <span class="soft">This takes a few minutes.</span></p></form>"""
            body += "</div>"
        if job["running"] and job["kind"] == "question":
            body += f'<div class="question">{html.escape(job["question"])}</div>'
        body += f"""<form method="post" action="/ask/question" class="row">
 <input type="text" name="question" maxlength="200" required autofocus{off}
   placeholder="For example: Does it heat up?">
 <button{off}>Ask</button>
</form>"""
    if job["running"]:
        body += loading_bar()
    return page(body, "/ask")


def number(value, default, lowest, highest):
    """Read a number from the form and keep it in a sensible range."""
    return min(max(int(value), lowest), highest) if value.isdigit() else default


def inline(text):
    """Make links clickable and *text* slanted. The text is escaped first,
    because it comes from websites and must not run as code."""
    text = html.escape(text)
    text = re.sub(r"(https?://[^\s<]+)", r'<a href="\1" target="_blank" rel="noreferrer">\1</a>', text)
    return re.sub(r"^\*(.+)\*$", r"<em>\1</em>", text)


def to_html(report):
    """Turn the simple Markdown of our reports into HTML."""
    out, open_list = [], ""
    for line in report.splitlines():
        kind = "ul" if line.startswith("- ") else "ol" if re.match(r"\d+\. ", line) else ""
        if kind != open_list:
            if open_list:
                out.append(f"</{open_list}>")
            if kind:
                out.append(f"<{kind}>")
            open_list = kind
        if kind:
            out.append(f"<li>{inline(line.split(' ', 1)[1])}</li>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line:
            out.append(f"<p>{inline(line)}</p>")
    if open_list:
        out.append(f"</{open_list}>")
    return "\n".join(out)


def reports_folder():
    return config.DATA_DIR / "reports"


def home_page():
    if job["running"] and job["kind"] == "report":
        return waiting_page(job["product"], "Making your report. A new product can take "
                            "30 minutes or more.", "/")
    off = " disabled" if job["running"] else ""
    body = f"""<div class="card"><h1>Research a product</h1>
<form method="post" action="/start">
 <div class="row"><input type="text" name="product" maxlength="80" required{off}
   placeholder="Product name, for example: Tata Tiago">
 <button{off}>Make report</button></div>
 <p class="soft">Videos <input type="number" name="videos" value="3" min="1" max="6"{off}>
  &nbsp; Articles <input type="number" name="articles" value="2" min="0" max="5"{off}></p>
</form>
<p class="soft">A full report for a new product can take 30 minutes or more.
 For a quick answer, use <a href="/ask">Ask</a>.</p></div>""" + notice(["report"])
    saved = sorted(reports_folder().glob("*.md"), key=lambda p: -p.stat().st_mtime)
    if saved:
        body += '<div class="card"><h2>Saved reports</h2><ul>' + "".join(
            f'<li><a href="/report?name={quote(p.name)}">{html.escape(p.stem)}</a></li>'
            for p in saved) + "</ul></div>"
    if job["running"]:
        body += loading_bar()
    return page(body, "/")


def report_page(name):
    """Show a saved report. Only files inside the reports folder can be opened."""
    for path in reports_folder().glob("*.md"):
        if path.name == name:
            return page(f'<div class="card">{to_html(path.read_text(encoding="utf-8"))}</div>')
    return None


class Handler(BaseHTTPRequestHandler):
    def send_page(self, content, status=200, kind="text/html"):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def is_local(self):
        """Refuse requests that other websites try to send through your browser."""
        host = self.headers.get("Host", "").split(":")[0]
        origin = self.headers.get("Origin")
        return host in LOCAL_NAMES and (not origin or urlparse(origin).hostname in LOCAL_NAMES)

    def do_GET(self):
        if not self.is_local():
            return self.send_page(page("Not allowed"), 403)
        url = urlparse(self.path)
        if url.path == "/":
            return self.send_page(home_page())
        if url.path == "/status":
            return self.send_page(json.dumps(status()), kind="application/json")
        if url.path == "/ask":
            return self.send_page(ask_page())
        if url.path == "/report":
            content = report_page(parse_qs(url.query).get("name", [""])[0])
            if content:
                return self.send_page(content)
        self.send_page(page("<p>Page not found.</p>"), 404)

    def redirect(self, location):
        self.send_response(303)
        self.send_header("Location", location)
        self.end_headers()

    def do_POST(self):
        if not self.is_local() or self.path not in ("/start", "/ask/product", "/ask/question", "/ask/more"):
            return self.send_page(page("Not allowed"), 403)
        size = min(int(self.headers.get("Content-Length", 0)), 10_000)
        form = parse_qs(self.rfile.read(size).decode("utf-8"))
        value = lambda key: " ".join(form.get(key, [""])[0].split())
        product = value("product")[:80].lstrip("- ")

        if self.path in ("/ask/question", "/ask/more"):
            question = value("question")[:200]
            if not question or not chat["reviews"]:
                return self.redirect("/ask")
            start_question(question, search=self.path == "/ask/more")
            return self.redirect("/ask")
        elif not product:
            return self.send_page(home_page(), 400)
        elif self.path == "/ask/product":
            start_collect(product)
            return self.redirect("/ask")
        else:
            start_job(product, number(value("videos"), 3, 1, 6),
                      number(value("articles"), 2, 0, 5))
        self.redirect("/")  # which shows the loading bar

    def log_message(self, *args):
        pass  # keep the terminal for progress messages


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Open http://localhost:{PORT}  (press Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped")
