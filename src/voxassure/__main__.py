"""Allow `python -m voxassure ...`."""

import sys

from voxassure.cli import main

if __name__ == "__main__":
    sys.exit(main())
