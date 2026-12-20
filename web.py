"""Start the web page with:  python web.py"""

import sys
from pathlib import Path

# Let Python find the "prism" package inside the src folder
sys.path.insert(0, str(Path(__file__).parent / "src"))

from prism.web import serve

if __name__ == "__main__":
    serve()
