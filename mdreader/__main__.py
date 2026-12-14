"""Allow running mdreader with `python -m mdreader`."""

import sys

from .main import main

if __name__ == "__main__":
    sys.exit(main())