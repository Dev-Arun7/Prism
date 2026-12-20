"""All settings in one place. Change things here, not inside the other files."""

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[2]


def load_env_file(path):
    """Read KEY=value lines from the .env file, if there is one."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            # A value already set in your terminal wins over the file
            os.environ.setdefault(key.strip(), value.strip())


load_env_file(PROJECT_DIR / ".env")

# Files and folders
INPUT_FILE = PROJECT_DIR / "input.txt"
DATA_DIR = PROJECT_DIR / "data"

# Searching YouTube for review videos
VIDEO_COUNT = 3               # default; change with --videos
SEARCH_RESULTS = 20           # results to look through for each search
SEARCH_WORDS = ["review", "review hindi"]
MIN_VIDEO_MINUTES = 3         # skips Shorts
MAX_VIDEO_MINUTES = 30        # long videos are very slow to read
SKIP_TITLES = [
    "unboxing", "drop test", "water test", "sand test", "scratch test",
    "durability test", "teardown", "leak", "rumor", "rumour", "concept",
]
MODEL_VARIANTS = ["pro", "max", "plus", "ultra", "mini", "lite", "fe", "ev", "nrg"]

# Words that show a name is a part (such as a chip) and not a rival product
NOT_PRODUCTS = r"a\d\d|snapdragon|bionic|dimensity|chip|processor|ios|android"

# Review articles on websites
ARTICLE_COUNT = 2             # set to 0 to skip websites
ARTICLE_SEARCH_WORDS = ["review", "user reviews"]
SEARCH_ENGINES = ["yahoo", "yandex"]  # these give direct links to the pages
MIN_ARTICLE_CHARS = 1500      # shorter pages are usually not real reviews
MAX_ARTICLE_CHARS = 10000     # longer articles are cut, to save time
SKIP_SITES = ["youtube.com", "youtu.be", "facebook.com", "instagram.com", "x.com",
              "twitter.com", "reddit.com", "quora.com", "amazon.in", "amazon.com",
              "flipkart.com", "wikipedia.org", "bing.com", "trustpilot.com"]

# Transcript languages, in order of preference
LANGUAGES = ["en-US", "en-IN", "en-GB", "en", "hi"]

# YouTube comments (set to False to skip them)
USE_COMMENTS = True
COMMENTS_TO_CHECK = 300  # how many to look through per video
MAX_COMMENTS = 40        # per video; more gives better evidence but is slower
MIN_COMMENT_WORDS = 6    # shorter ones are usually "nice video"
MAX_COMMENT_CHARS = 500  # cut very long comments

# A comment is kept only if it has one of these words (English, Hinglish, Hindi)
# or the product name. Add words for other kinds of product.
COMMENT_KEYWORDS = """
battery backup charge charging charger drain camera photo video-quality selfie zoom
display screen crease hinge fold folding brightness performance processor chip gaming
game heat heating hot lag hang speed ram storage software update ios android bug app
apps design weight heavy light thick thin size hand build durable durability scratch
water dust price cost expensive cheap worth money value speaker sound mic network
signal sim warranty service repair problem issue defect broke broken damage quality
bought buy buying using used upgrade switched
mileage engine drive driving comfort safety suspension boot seat gear clutch brake
kharab accha acha achha bekar mehenga mehnga sasta paisa garam kharida liya
बैटरी कैमरा स्क्रीन डिस्प्ले कीमत दाम महंगा सस्ता खराब अच्छा बेकार गर्म खरीद फोन
""".split()

# Headings used in the report, for each kind of product. Add your own kinds or
# headings here. Every list should end with "other".
CATEGORY_TOPICS = {
    "phone": ["battery", "camera", "display", "performance", "software",
              "design and comfort", "durability", "price", "other"],
    "laptop": ["performance", "display", "battery", "keyboard and trackpad",
               "design and comfort", "heat and noise", "price", "other"],
    "car": ["engine and performance", "mileage", "driving and ride", "comfort and space",
            "features", "safety", "service and reliability", "price", "other"],
    "bike": ["engine and performance", "mileage", "riding and handling", "comfort",
             "features", "service and reliability", "price", "other"],
    "camera": ["image quality", "video", "autofocus", "lenses", "battery",
               "handling and design", "price", "other"],
    "keyboard": ["typing feel", "build quality", "noise", "connectivity", "battery",
                 "software and keys", "price", "other"],
    "audio": ["sound quality", "noise cancelling", "comfort", "battery",
              "microphone", "connectivity", "price", "other"],
    "other": ["performance", "build quality", "ease of use", "features",
              "reliability", "price", "other"],
}
# Set automatically for each product (see categories.py)
TOPICS = CATEGORY_TOPICS["phone"]
CATEGORY = "phone"
# Report layout
MAX_POINTS = 4        # most good and bad points under each heading
MAX_BULLET_WORDS = 25
VERDICT_SENTENCES = 5
MAX_NOTES = 12        # most points given to the AI for one heading

# AI (Ollama)
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "localhost:11434")
if not OLLAMA_HOST.startswith("http"):
    OLLAMA_HOST = "http://" + OLLAMA_HOST
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")

# The model that writes the final report. It reads much less text than the
# first step, so a bigger model can be used here without waiting very long
WRITE_MODEL = os.environ.get("WRITE_MODEL", OLLAMA_MODEL)

# Asking questions
ASK_MODEL = os.environ.get("ASK_MODEL", OLLAMA_MODEL)  # writes the answer (small = quick)
SEARCH_MODEL = os.environ.get("SEARCH_MODEL", "bge-m3")  # matches English and Hindi
ASK_VIDEOS = 5          # videos collected at the start
ASK_EXTRA_VIDEOS = 2    # added when a question is not covered
PASSAGE_CHARS = 700     # size of each passage
ASK_PASSAGES = 5        # passages given to the model (fewer = quicker)
KEEP_LOADED = "30m"     # keep the model in memory between questions

# How much text the model can hold at once (in tokens)
CONTEXT_SIZE = 8192
# Long transcripts are cut into pieces of this many characters,
# small enough to fit in CONTEXT_SIZE even for Hindi text
CHUNK_CHARS = 3000
# Comments are many separate opinions, so the model reads fewer at a time
COMMENT_CHUNK_CHARS = 1500
# Longest wait for one answer from the model (slow machines need a lot)
TIMEOUT_SECONDS = 1800
