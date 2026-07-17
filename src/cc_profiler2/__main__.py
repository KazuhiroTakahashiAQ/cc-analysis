"""`python -m cc_profiler2` エントリポイント。"""

from __future__ import annotations

import sys

from cc_profiler2.cli import main

if __name__ == "__main__":
    sys.exit(main())
