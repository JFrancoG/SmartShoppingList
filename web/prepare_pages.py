"""Create an isolated Pages rehearsal in a new directory. No deployment."""
import sys
from pathlib import Path
from shutil import copyfile

from build import HERE, build


def prepare(target):
    target.mkdir()
    build(target, hosted=True)
    for name in ("_headers", "404.html"):
        copyfile(HERE / "pages" / name, target / name)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 web/prepare_pages.py NEW_DIRECTORY")
    prepare(Path(sys.argv[1]))
