"""Run Prism with:  python main.py "product name"

This file only starts the app. The real code is in src/prism/.
"""

import sys
from pathlib import Path

# Let Python find the "prism" package inside the src folder
sys.path.insert(0, str(Path(__file__).parent / "src"))

from prism.main import main

if __name__ == "__main__":
    main()
