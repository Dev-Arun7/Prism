"""How the web page looks: the style, the frame around each page, and the
loading bar. web.py decides what goes on each page."""

import html

STYLE = """
 :root { --bg:#f6f6f8; --card:#fff; --text:#1c1c1e; --soft:#6b6b73; --line:#e4e4ea;
         --accent:#5b5bd6; --bubble:#ececfd; }
 @media (prefers-color-scheme: dark) {
   :root { --bg:#121214; --card:#1c1c20; --text:#ececef; --soft:#9a9aa4; --line:#2e2e35;
           --accent:#8b8bf5; --bubble:#2a2a4a; } }
 * { box-sizing: border-box; }
 body { font-family: system-ui, sans-serif; line-height: 1.6; margin: 0;
        padding: 0 1rem 8rem; background: var(--bg); color: var(--text); }
 main, header { max-width: 46rem; margin: 0 auto; }
 header { display: flex; justify-content: space-between; align-items: center; padding: 1.2rem 0; }
 header a { text-decoration: none; color: var(--soft); margin-left: 1rem; }
 header .logo { margin: 0; font-weight: 700; font-size: 1.25rem; color: var(--accent); }
 header a.here { color: var(--text); font-weight: 600; }
 a { color: var(--accent); }
 h1 { font-size: 1.6rem; margin: .5rem 0 1rem; }
 h2 { font-size: 1.1rem; margin: 1.6rem 0 .4rem; }
 .card { background: var(--card); border: 1px solid var(--line); border-radius: 14px;
         padding: 1.2rem 1.4rem; margin-bottom: 1rem; }
 .row { display: flex; gap: .6rem; flex-wrap: wrap; }
 input, button { font: inherit; border-radius: 10px; border: 1px solid var(--line);
                 padding: .6rem .8rem; background: var(--card); color: var(--text); }
 input[type=text] { flex: 1; min-width: 12rem; }
 input[type=number] { width: 4.5rem; }
 input:focus { outline: 2px solid var(--accent); }
 button { background: var(--accent); border-color: var(--accent); color: #fff;
          font-weight: 600; cursor: pointer; }
 button:disabled, input:disabled { opacity: .5; cursor: default; }
 .soft { color: var(--soft); font-size: .9rem; }
 .notice { border-left: 4px solid #e5a000; }
 .question { background: var(--bubble); border-radius: 14px 14px 4px 14px;
             padding: .6rem 1rem; margin: 1.2rem 0 .6rem auto; width: fit-content; max-width: 85%; }
 ul { padding-left: 1.2rem; }
 li { margin: .3rem 0; overflow-wrap: anywhere; }
 .center { text-align: center; }
 .loader { position: fixed; left: 1rem; right: 1rem; bottom: 1rem; max-width: 46rem;
           margin: 0 auto; background: var(--card); border: 1px solid var(--line);
           border-radius: 14px; padding: 1rem 1.3rem; box-shadow: 0 8px 30px rgba(0,0,0,.18); }
 .now { display: flex; align-items: center; gap: .8rem; font-weight: 600; }
 .spinner { width: 22px; height: 22px; border-radius: 50%; border: 3px solid var(--line);
            border-top-color: var(--accent); animation: spin .8s linear infinite; }
 .track { height: 6px; background: var(--line); border-radius: 3px; margin: .8rem 0 .4rem; }
 #bar { height: 100%; background: var(--accent); border-radius: 3px; transition: width .6s; }
 .stages { display: flex; justify-content: space-between; font-size: .8rem; color: var(--soft); }
 .stages .active { color: var(--accent); font-weight: 600; }
 .stages .done::before { content: "✓ "; }
 @keyframes spin { to { transform: rotate(360deg); } }
"""

# Asks the server every 2 seconds what is happening, and moves on when it is done
SCRIPT = """
 window.scrollTo(0, document.body.scrollHeight);
 const stages = document.querySelectorAll(".stages span");
 setInterval(async () => {
   const status = await (await fetch("/status")).json();
   if (!status.running) { location.replace(status.go); return; }
   document.getElementById("label").textContent = status.label + "…";
   stages.forEach((item, i) => item.className =
     i < status.stage ? "done" : i === status.stage ? "active" : "");
   const bar = document.getElementById("bar");
   if (bar) bar.style.width = (status.stage + 0.5) / stages.length * 100 + "%";
 }, 2000);
"""


def loader(names, stage, label):
    """The loading box at the bottom: a spinning circle and, when there are
    several stages, a progress bar with their names."""
    progress = ""
    if names:
        marks = "".join(
            f'<span class="{"done" if i < stage else "active" if i == stage else ""}">{name}</span>'
            for i, name in enumerate(names))
        progress = (f'<div class="track"><div id="bar" style="width:{(stage + 0.5) / len(names):.0%}">'
                    f'</div></div><div class="stages">{marks}</div>')
    return f"""<div class="loader" role="status">
 <div class="now"><div class="spinner"></div><span id="label">{html.escape(label)}…</span></div>
 {progress}
</div>
<noscript><meta http-equiv="refresh" content="5"></noscript>
<script>{SCRIPT}</script>"""


def page(body, here=""):
    """Put the body inside the frame every page shares."""
    def link(name, url):
        return f'<a href="{url}" class="{"here" if here == url else ""}">{name}</a>'

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Prism</title>
<style>{STYLE}</style></head><body>
<header><a href="/" class="logo">◆ Prism</a><nav>{link("Report", "/")}{link("Ask", "/ask")}</nav></header>
<main>
{body}
</main>
</body></html>"""
