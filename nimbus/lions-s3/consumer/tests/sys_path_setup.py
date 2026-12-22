import sys
from pathlib import Path

CONSUMER_DIRECTORY = Path(__file__).resolve().parent.parent

for package_directory in ("lambda", "notifier"):
    sys.path.insert(0, str(CONSUMER_DIRECTORY / package_directory))
