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
LINKS_FILE = PROJECT_DIR / "links.txt"
DATA_DIR = PROJECT_DIR / "data"

# Transcript languages, in order of preference
LANGUAGES = ["en-US", "en-IN", "en-GB", "en", "hi"]

# Headings used in the report. Change these for other products (for a car,
# you might add "mileage"). Keep "other" for everything else.
TOPICS = [
    "battery", "camera", "display", "performance", "software",
    "design and comfort", "durability", "price", "other",
]
# Most pros, cons and problems to show under each heading
MAX_POINTS = 5

# AI (Ollama)
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "localhost:11434")
if not OLLAMA_HOST.startswith("http"):
    OLLAMA_HOST = "http://" + OLLAMA_HOST
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")

# How much text the model can hold at once (in tokens)
CONTEXT_SIZE = 8192
# Long transcripts are cut into pieces of this many characters,
# small enough to fit in CONTEXT_SIZE even for Hindi text
CHUNK_CHARS = 5000
# Longest wait for one answer from the model (slow machines need a lot)
TIMEOUT_SECONDS = 1800
