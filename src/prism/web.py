"""A small web page for Prism. Run with:  python web.py

It uses only Python's built-in web server, and only your own computer can
open it. One report is made at a time, because the AI model is slow.
"""

import builtins
import html
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from prism import config, main

PORT = 8000
LOCAL_NAMES = {"localhost", "127.0.0.1"}

# What the report being made is doing right now
job = {"running": False, "product": "", "log": [], "report": ""}
lock = threading.Lock()


def run_job(product, videos, articles):
    """Make a report in the background, keeping the progress messages."""
    real_print = builtins.print

    def remember(*values, **options):
        job["log"].append(" ".join(str(v) for v in values))
        real_print(*values, **options)

    builtins.print = remember
    try:
        path = main.main([product, "--videos", str(videos), "--articles", str(articles)])
        job["report"] = path.name if path else ""
    except Exception as error:  # show the problem on the page
        job["log"].append(f"Something went wrong: {error}")
    finally:
        builtins.print = real_print
        job["running"] = False


def start_job(product, videos, articles):
    """Start a report, unless one is already being made."""
    with lock:
        if job["running"]:
            return False
        job.update(running=True, product=product, log=[], report="")
    threading.Thread(target=run_job, args=(product, videos, articles), daemon=True).start()
    return True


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


def page(body, refresh=False):
    refresh_tag = '<meta http-equiv="refresh" content="5">' if refresh else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">{refresh_tag}
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prism</title>
<style>
 body {{ font-family: system-ui, sans-serif; line-height: 1.55; max-width: 46rem;
        margin: 2rem auto; padding: 0 1rem; color: #1c1c1e; background: #fff; }}
 input, button {{ font: inherit; padding: .45rem .6rem; }}
 input[type=number] {{ width: 4rem; }}
 h2 {{ margin-top: 1.8rem; border-bottom: 1px solid #ddd; }}
 li {{ margin: .25rem 0; overflow-wrap: anywhere; }}
 pre {{ background: #f4f4f5; padding: .8rem; white-space: pre-wrap; }}
 @media (prefers-color-scheme: dark) {{
   body {{ color: #eee; background: #161618; }} a {{ color: #8ab4f8; }}
   pre {{ background: #242428; }} h2 {{ border-color: #444; }} }}
</style></head><body>
<p><a href="/"><strong>Prism</strong></a></p>
{body}
</body></html>"""


def reports_folder():
    return config.DATA_DIR / "reports"


def home_page():
    body = """<h1>Research a product</h1>
<form method="post" action="/start">
 <p><input name="product" size="32" maxlength="80" required placeholder="for example: Tata Tiago"></p>
 <p>Videos <input type="number" name="videos" value="3" min="1" max="6">
    Articles <input type="number" name="articles" value="2" min="0" max="5"></p>
 <button>Make report</button>
</form>
<p>A new product can take 30 minutes or more on a slow computer.</p>"""
    if job["running"]:
        body += f'<p><a href="/progress">Working on {html.escape(job["product"])}…</a></p>'
    saved = sorted(reports_folder().glob("*.md"), key=lambda p: -p.stat().st_mtime)
    if saved:
        body += "<h2>Saved reports</h2><ul>" + "".join(
            f'<li><a href="/report?name={quote(p.name)}">{html.escape(p.stem)}</a></li>'
            for p in saved) + "</ul>"
    return page(body)


def progress_page():
    log = html.escape("\n".join(job["log"][-25:])) or "Starting…"
    title = html.escape(job["product"])
    if job["running"]:
        return page(f"<h1>Working on {title}</h1><p>This page updates by itself.</p>"
                    f"<pre>{log}</pre>", refresh=True)
    link = (f'<p><a href="/report?name={quote(job["report"])}">Open the report</a></p>'
            if job["report"] else "<p>No report was made. The messages below say why.</p>")
    return page(f"<h1>Finished: {title}</h1>{link}<pre>{log}</pre>")


def report_page(name):
    """Show a saved report. Only files inside the reports folder can be opened."""
    for path in reports_folder().glob("*.md"):
        if path.name == name:
            return page(to_html(path.read_text(encoding="utf-8")))
    return None


class Handler(BaseHTTPRequestHandler):
    def send_page(self, content, status=200):
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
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
        if url.path == "/progress":
            return self.send_page(progress_page())
        if url.path == "/report":
            content = report_page(parse_qs(url.query).get("name", [""])[0])
            if content:
                return self.send_page(content)
        self.send_page(page("<p>Page not found.</p>"), 404)

    def do_POST(self):
        if not self.is_local() or self.path != "/start":
            return self.send_page(page("Not allowed"), 403)
        size = min(int(self.headers.get("Content-Length", 0)), 10_000)
        form = parse_qs(self.rfile.read(size).decode("utf-8"))
        value = lambda key: form.get(key, [""])[0].strip()
        product = " ".join(value("product").split())[:80].lstrip("- ")
        if not product:
            return self.send_page(home_page(), 400)
        start_job(product, number(value("videos"), 3, 1, 6), number(value("articles"), 2, 0, 5))
        self.send_response(303)  # go to the progress page
        self.send_header("Location", "/progress")
        self.end_headers()

    def log_message(self, *args):
        pass  # keep the terminal for progress messages


def serve():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Open http://localhost:{PORT}  (press Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped")
