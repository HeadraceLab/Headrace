"""
python -m headrace: the headrace command (headrace.cli.main), exiting with its return value
"""

import sys

from headrace.cli import main

if __name__ == "__main__":
    sys.exit(main())
